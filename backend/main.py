"""Alpesdata — Contact Form API
Self-hosted backend for the contact form on alpesdata.com.
Sends emails via Mailjet SMTP.
"""

import os
import re
import json
import logging
import secrets
import smtplib
import urllib.parse
import urllib.request
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from html import escape as _esc
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from dotenv import load_dotenv

load_dotenv()

# ── Logging ──────────────────────────────────────────────
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("alpesdata-api")

# ── Config ───────────────────────────────────────────────
SMTP_HOST = os.getenv("SMTP_HOST", "in-v3.mailjet.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
FROM_EMAIL = os.getenv("FROM_EMAIL", "contact@alpesdata.com")
FROM_NAME = os.getenv("FROM_NAME", "Alpesdata Contact")
TO_EMAIL = os.getenv("TO_EMAIL", "info@alpesdata.com")
TO_NAME = os.getenv("TO_NAME", "Alpesdata")
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "https://alpesdata.com,https://www.alpesdata.com").split(",")

# Formulaire « demande d'étude » du site massagepro.fr — site client servi par la même API.
# Les origines autorisées sont toujours complétées ici : le paramètre ALLOWED_ORIGINS du conteneur
# ne doit pas avoir à être modifié à chaque nouveau site client.
MP_TO_EMAIL = os.getenv("MP_TO_EMAIL", "contact@massagepro.fr")
MP_TO_NAME = os.getenv("MP_TO_NAME", "Robot Masseur — massagepro.fr")

# Récapitulatif Google Sheets, rangé dans le Drive du client (dossier « Fauteuil massant »).
# Le jeton OAuth (compte Drive du client) est fourni soit en JSON dans l'environnement,
# soit par un fichier monté dans le conteneur. Le classeur est partagé avec ce compte.
GOOGLE_TOKEN_FILE = os.getenv("GOOGLE_TOKEN_FILE", "/app/google_token.json")
GOOGLE_TOKEN_JSON = os.getenv("GOOGLE_TOKEN_JSON", "")
GSHEET_ID = os.getenv("GSHEET_ID", "18SHcoJkr7z7a1S6doW7x0rnEmt81SUb-00LXCjaopCs")
GSHEET_RANGE = os.getenv("GSHEET_RANGE", "Demandes!A:H")
for _origin in ("https://massagepro.fr", "https://www.massagepro.fr"):
    if _origin not in ALLOWED_ORIGINS:
        ALLOWED_ORIGINS.append(_origin)

# Rate limiting (simple in-memory)
RATE_LIMIT_WINDOW = 60  # seconds
RATE_LIMIT_MAX = 5  # max submissions per window per IP
_rate_store: dict[str, list[float]] = {}

# ── Anti-spam (formulaire public) ────────────────────────
# Les formulaires publics servent de canal d'injection : un « prospect » y colle
# un lien vers une fausse page de partage (Dropbox/Drive imités) qui piège les
# identifiants de messagerie. Aucun message contenant un lien n'est relayé.
# Hôtes de confiance : les formulaires internes (fiche richter, joie-de-vivre,
# devis, questionnaire) construisent leur message avec l'URL de la page d'origine —
# les filtrer casserait ces envois légitimes.
TRUSTED_HOSTS = ("alpesdata.com", "massagepro.fr")

_LINK_TLDS = (
    "com|net|org|info|biz|name|fr|be|ch|lu|ca|io|co|me|tv|cc|ws|xyz|online|site|shop|"
    "store|app|dev|live|link|click|top|club|space|website|fun|icu|buzz|rest|surf|"
    "monster|pro|eu|es|it|de|uk|us|nl|pl|pt|se|ru|ua|cn|tk|pw|gq|cf|ml|ga|id|tr|br|"
    "au|in|jp|za|cf|support"
)

_URL_RE = re.compile(
    r"(?:https?://|ftp://|www\.)[^\s<>\"']+"
    r"|\b[a-z0-9][a-z0-9-]{0,62}(?:\.[a-z0-9-]{1,63})*\.(?:" + _LINK_TLDS + r")\b",
    re.IGNORECASE,
)


def _deobfuscate(text: str) -> str:
    """Neutralise les écritures de contournement courantes (hxxp, [.], (dot))."""
    t = text.lower()
    t = re.sub(r"\s*\[\s*\.\s*\]\s*", ".", t)
    t = re.sub(r"\s*\(\s*\.\s*\)\s*", ".", t)
    t = re.sub(r"\s*[\[(]\s*dot\s*[\])]\s*", ".", t)
    t = t.replace("hxxps", "https").replace("hxxp", "http")
    return t


def _contains_link(text: str) -> bool:
    """True si le texte porte une URL (hors hôtes de confiance)."""
    t = _deobfuscate(text)
    # Une adresse e-mail n'est pas un lien (les visiteurs donnent souvent la leur).
    t = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", " ", t)
    for host in TRUSTED_HOSTS:
        # On ne neutralise l'hôte que s'il n'est pas suivi d'un autre label :
        # « alpesdata.com.evil.xyz » reste détecté par le domaine qui le suit.
        t = re.sub(re.escape(host) + r"(?!\.[a-z0-9])", " ", t)
    return bool(_URL_RE.search(t))


def _single_line(value: str) -> str:
    """Interdit les retours à la ligne dans les valeurs réinjectées en en-tête MIME."""
    return re.sub(r"[\r\n\t]+", " ", value).strip()

# ── FastAPI App ──────────────────────────────────────────
app = FastAPI(
    title="Alpesdata Contact API",
    version="1.0.0",
    description="Handles contact form submissions for alpesdata.com",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["Content-Type"],
    max_age=3600,
)


# ── Models ───────────────────────────────────────────────
class ContactForm(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    email: EmailStr
    message: str = Field(..., min_length=10, max_length=5000)
    website: str = Field("", max_length=200)  # honeypot anti-robot (doit rester vide)


class HealthResponse(BaseModel):
    status: str = "ok"
    timestamp: str = ""


class SubmitResponse(BaseModel):
    success: bool = True
    message: str = "Message envoyé avec succès !"


# ── Helpers ──────────────────────────────────────────────
def _check_rate_limit(ip: str) -> bool:
    """Returns True if the IP is allowed to submit."""
    now = datetime.now().timestamp()
    if ip not in _rate_store:
        _rate_store[ip] = []
    # Remove old entries outside the window
    _rate_store[ip] = [t for t in _rate_store[ip] if now - t < RATE_LIMIT_WINDOW]
    if len(_rate_store[ip]) >= RATE_LIMIT_MAX:
        return False
    _rate_store[ip].append(now)
    return True


def _sanitize(text: str) -> str:
    """Basic input sanitization."""
    import html
    return html.escape(text.strip())


def _send_email(name: str, email: str, message: str) -> bool:
    """Send email via SMTP (Mailjet)."""
    name_clean = _sanitize(name)
    msg_clean = _sanitize(message)

    subject = f"Nouveau message de {name_clean} — Alpesdata Contact"

    html_body = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: 'Inter', Arial, sans-serif; background: #f7ebed; padding: 40px 20px;">
  <table width="100%" cellpadding="0" cellspacing="0">
    <tr><td align="center">
      <table style="max-width: 600px; background: white; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 20px rgba(0,0,0,0.08);">
        <tr>
          <td style="background: #1B395A; padding: 24px; text-align: center;">
            <h1 style="color: white; margin: 0; font-size: 1.3rem; font-weight: 600;">📬 Nouveau message</h1>
          </td>
        </tr>
        <tr>
          <td style="padding: 32px;">
            <table width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td style="padding: 8px 0; color: #666; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 1px;">Expéditeur</td>
              </tr>
              <tr>
                <td style="padding: 0 0 16px; font-size: 1.1rem; color: #1B395A; font-weight: 600;">{name_clean}</td>
              </tr>
              <tr>
                <td style="padding: 8px 0; color: #666; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 1px;">Email</td>
              </tr>
              <tr>
                <td style="padding: 0 0 16px;"><a href="mailto:{email}" style="color: #806065; font-weight: 500;">{email}</a></td>
              </tr>
              <tr>
                <td style="padding: 8px 0; color: #666; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 1px;">Message</td>
              </tr>
              <tr>
                <td style="padding: 16px; background: #f7ebed; border-radius: 8px; font-size: 0.95rem; line-height: 1.6; color: #2d2d2d; white-space: pre-wrap;">{msg_clean}</td>
              </tr>
            </table>
          </td>
        </tr>
        <tr>
          <td style="background: #0F2640; padding: 16px; text-align: center;">
            <p style="color: rgba(255,255,255,0.5); margin: 0; font-size: 0.75rem;">Alpesdata · Agence de développement web · Briançon</p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""

    msg = MIMEMultipart("alternative")
    msg["From"] = f"{FROM_NAME} <{FROM_EMAIL}>"
    msg["To"] = f"{TO_NAME} <{TO_EMAIL}>"
    msg["Subject"] = subject
    msg["Reply-To"] = f"{name_clean} <{email}>"
    msg.attach(MIMEText(f"Nom: {name_clean}\nEmail: {email}\nMessage:\n{msg_clean}", "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(FROM_EMAIL, [TO_EMAIL], msg.as_string())
        logger.info(f"Email sent successfully from {email}")
        return True
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP authentication failed — check Mailjet API keys")
        raise
    except smtplib.SMTPException as e:
        logger.error(f"SMTP error: {e}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error sending email: {e}")
        raise


# ── Routes ───────────────────────────────────────────────
@app.get("/api/health", response_model=HealthResponse)
async def health():
    return HealthResponse(timestamp=datetime.utcnow().isoformat())


@app.post("/api/contact", response_model=SubmitResponse)
async def submit_contact(form: ContactForm, request: Request):
    if request.headers.get("x-forwarded-for"):
        client_ip = request.headers["x-forwarded-for"].split(",")[0].strip()
    else:
        client_ip = request.client.host if request.client else "unknown"

    # Piège à robots : le champ caché doit rester vide. Réponse « succès » sans envoi,
    # pour ne pas signaler au robot qu'il a été filtré.
    if form.website.strip():
        logger.warning(f"Honeypot contact déclenché ({client_ip}) — message ignoré")
        return SubmitResponse()

    # Aucun lien n'est relayé : vecteur d'injection vers de fausses pages de partage.
    if _contains_link(form.name) or _contains_link(form.message):
        logger.warning(
            f"Message bloqué (lien) — {form.email} ({client_ip}) : {form.message[:160]!r}"
        )
        raise HTTPException(
            status_code=400,
            detail="Les liens ne sont pas acceptés dans ce formulaire. "
                   "Écrivez-nous à info@alpesdata.com ou appelez le 06 13 21 59 93.",
        )

    # Rate limiting
    if not _check_rate_limit(client_ip):
        logger.warning(f"Rate limit hit for {client_ip}")
        raise HTTPException(status_code=429, detail="Trop de demandes. Réessayez dans une minute.")

    # Validate
    if not form.name.strip() or not form.message.strip():
        raise HTTPException(status_code=400, detail="Tous les champs sont requis.")

    # Send
    try:
        _send_email(_single_line(form.name.strip()), form.email, form.message.strip())
        logger.info(f"Contact form submitted by {form.name} <{form.email}> ({client_ip})")
        return SubmitResponse()
    except smtplib.SMTPAuthenticationError:
        raise HTTPException(status_code=500, detail="Erreur de configuration email. Contactez l'administrateur.")
    except Exception:
        raise HTTPException(status_code=500, detail="Erreur lors de l'envoi. Réessayez plus tard.")


# ── Formulaire « demande d'étude » — massagepro.fr ───────
class EtudeForm(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    email: EmailStr
    etablissement: str = Field("", max_length=160)
    telephone: str = Field("", max_length=40)
    ville: str = Field("", max_length=120)
    message: str = Field(..., min_length=10, max_length=5000)
    consent: bool = False
    website: str = Field("", max_length=200)  # honeypot anti-robot


def _send_etude(form: "EtudeForm", client_ip: str) -> None:
    """Achemine la demande d'étude vers la boîte du client (contact@massagepro.fr)."""
    name = _sanitize(form.name)
    etab = _sanitize(form.etablissement) or "—"
    tel = _sanitize(form.telephone) or "—"
    ville = _sanitize(form.ville) or "—"
    msg_html = _sanitize(form.message)
    when = datetime.now().strftime("%d/%m/%Y à %H:%M")

    subject = f"Demande d'étude massagepro.fr — {name}" + (f" ({form.ville})" if form.ville else "")

    def row(label: str, value: str) -> str:
        return (
            f'<tr><td style="padding:6px 0;color:#6b7f8a;font-size:12px;text-transform:uppercase;'
            f'letter-spacing:.08em;width:150px;vertical-align:top">{label}</td>'
            f'<td style="padding:6px 0;color:#0e1a22;font-size:15px">{value}</td></tr>'
        )

    html_body = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"></head>
<body style="margin:0;padding:32px 16px;background:#eef2f0;font-family:Arial,Helvetica,sans-serif">
  <table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
    <table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;background:#fff;border-radius:14px;overflow:hidden">
      <tr><td style="background:#0b141b;padding:26px 30px">
        <div style="color:#7fd6c4;font-size:12px;letter-spacing:.14em;text-transform:uppercase">massagepro.fr</div>
        <div style="color:#fff;font-size:21px;font-weight:bold;margin-top:6px">Nouvelle demande d'étude d'implantation</div>
      </td></tr>
      <tr><td style="padding:26px 30px 8px">
        <table width="100%" cellpadding="0" cellspacing="0">
          {row("Contact", f"<strong>{name}</strong>")}
          {row("Établissement", etab)}
          {row("E-mail", f'<a href="mailto:{form.email}" style="color:#0a5a4e">{form.email}</a>')}
          {row("Téléphone", f'<a href="tel:{tel}" style="color:#0a5a4e">{tel}</a>' if form.telephone else "—")}
          {row("Ville", ville)}
          {row("Reçue le", when)}
        </table>
      </td></tr>
      <tr><td style="padding:10px 30px 30px">
        <div style="color:#6b7f8a;font-size:12px;text-transform:uppercase;letter-spacing:.08em;margin-bottom:8px">Message</div>
        <div style="background:#f4f8f6;border-left:3px solid #0f7d6c;border-radius:6px;padding:16px;color:#1b2b33;font-size:15px;line-height:1.6;white-space:pre-wrap">{msg_html}</div>
      </td></tr>
      <tr><td style="background:#f0f4f2;padding:16px 30px;color:#7a8f99;font-size:12px">
        Répondez directement à cet e-mail : la réponse part vers {form.email}.<br>
        Formulaire du site massagepro.fr · G.O PARTNERS SAS
      </td></tr>
    </table>
  </td></tr></table>
</body></html>"""

    text_body = (
        f"Demande d'étude d'implantation — massagepro.fr\n\n"
        f"Contact : {name}\nÉtablissement : {etab}\nE-mail : {form.email}\n"
        f"Téléphone : {tel}\nVille : {ville}\nReçue le : {when}\n\nMessage :\n{form.message}\n"
    )

    msg = MIMEMultipart("alternative")
    msg["From"] = f"massagepro.fr <{FROM_EMAIL}>"
    msg["To"] = f"{MP_TO_NAME} <{MP_TO_EMAIL}>"
    msg["Subject"] = subject
    msg["Reply-To"] = f"{name} <{form.email}>"
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
        server.starttls()
        server.login(SMTP_USER, SMTP_PASS)
        server.sendmail(FROM_EMAIL, [MP_TO_EMAIL], msg.as_string())
    logger.info(f"Demande d'étude massagepro envoyée : {form.email} ({client_ip})")


def _google_access_token() -> str:
    """Échange le refresh token du compte Google contre un access token (sans dépendance externe)."""
    if GOOGLE_TOKEN_JSON:
        cfg = json.loads(GOOGLE_TOKEN_JSON)
    else:
        with open(GOOGLE_TOKEN_FILE, encoding="utf-8") as fh:
            cfg = json.load(fh)
    data = urllib.parse.urlencode({
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "refresh_token": cfg["refresh_token"],
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)["access_token"]


def _sheet_append(row: list[str]) -> None:
    """Ajoute une ligne au récapitulatif Google Sheets (Drive du client)."""
    token = _google_access_token()
    url = ("https://sheets.googleapis.com/v4/spreadsheets/" + GSHEET_ID + "/values/"
           + urllib.parse.quote(GSHEET_RANGE) + ":append"
           + "?valueInputOption=RAW&insertDataOption=INSERT_ROWS")
    body = json.dumps({"values": [row]}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, method="POST", data=body,
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=20) as r:
        json.load(r)


@app.post("/api/contact-massagepro", response_model=SubmitResponse)
async def submit_etude(form: EtudeForm, request: Request):
    client_ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
                 or (request.client.host if request.client else "unknown"))

    # Piège à robots : le champ caché doit rester vide. On répond « succès » pour ne pas les alerter.
    if form.website.strip():
        logger.info(f"Honeypot massagepro déclenché ({client_ip}) — message ignoré")
        return SubmitResponse(message="Merci, votre demande a bien été envoyée.")

    if not form.consent:
        raise HTTPException(status_code=400, detail="Merci de cocher la case d'information sur vos données.")

    if not _check_rate_limit(client_ip):
        logger.warning(f"Rate limit massagepro pour {client_ip}")
        raise HTTPException(status_code=429, detail="Trop de demandes. Réessayez dans une minute.")

    try:
        _send_etude(form, client_ip)
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP auth failed (massagepro)")
        raise HTTPException(status_code=500, detail="Erreur de configuration e-mail. Écrivez à contact@massagepro.fr.")
    except Exception as e:
        logger.error(f"Erreur envoi demande d'étude : {e}")
        raise HTTPException(status_code=500, detail="L'envoi a échoué. Réessayez ou écrivez à contact@massagepro.fr.")

    # Traçabilité dans le récapitulatif Sheets : un échec ici ne doit pas casser la demande déjà envoyée.
    try:
        _sheet_append([
            datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y %H:%M"),
            form.name.strip(),
            form.etablissement.strip(),
            str(form.email),
            form.telephone.strip(),
            form.ville.strip(),
            form.message.strip(),
            "Nouveau",
        ])
    except Exception as e:
        logger.error(f"Google Sheet non mis à jour (demande de {form.email}) : {e}")

    return SubmitResponse(message="Merci ! Votre demande est envoyée, nous revenons vers vous sous 24 h ouvrées.")


# ── Boutique Nuki — commandes ────────────────────────────
# Le prix ne vient JAMAIS du navigateur : la page envoie des références et des
# quantités, le total est recalculé ici avant tout enregistrement ou e-mail.
NUKI_CATALOG: dict[str, tuple[str, int]] = {
    "221145": ("Smart Lock Ultra", 39900),
    "221147": ("Smart Lock Pro", 29900),
    "221148": ("Smart Lock Go", 17900),
    "220931": ("Keypad 2", 17900),
    "221197": ("Keypad 2 NFC", 19900),
    "220648": ("Door Sensor", 5900),
    "220694": ("Bridge", 9900),
    "220655": ("Opener", 18900),
    "100405": ("Fob", 5900),
    "220586": ("Power Pack", 5900),
    "221141": ("Universal Cylinder", 10900),
}
NUKI_SHIP_CENTS = int(os.getenv("NUKI_SHIP_CENTS", "1000"))
ORDER_LOG = os.getenv("ORDER_LOG", "/app/data/commandes_nuki.jsonl")
ORDER_REPLY_TO = os.getenv("ORDER_REPLY_TO", TO_EMAIL)


class OrderItem(BaseModel):
    sku: str = Field(..., min_length=1, max_length=32)
    qty: int = Field(..., ge=1, le=20)


class OrderForm(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    phone: str = Field(..., min_length=6, max_length=40)
    email: EmailStr
    address: str = Field(..., min_length=2, max_length=200)
    mode: str = Field("", max_length=80)
    note: str = Field("", max_length=1000)
    items: list[OrderItem] = Field(..., min_length=1, max_length=20)
    website: str = Field("", max_length=200)  # honeypot anti-robot


class OrderResponse(BaseModel):
    success: bool = True
    order: str = ""
    message: str = ""


def _eur(cents: int) -> str:
    return f"{cents / 100:.2f}".replace(".", ",") + " €"


def _nuki_shipping(mode: str) -> int:
    """Frais de port dus uniquement pour une expédition — retrait sur place = 0."""
    return NUKI_SHIP_CENTS if mode.strip().lower().startswith("expédition") else 0


def _log_order(record: dict) -> None:
    """Trace locale JSONL : best effort, ne bloque jamais la commande."""
    try:
        folder = os.path.dirname(ORDER_LOG)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(ORDER_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as e:
        logger.error(f"Trace locale de commande non écrite : {e}")


def _smtp_send(to_email: str, to_name: str, subject: str, text_body: str,
               html_body: str, reply_to: str | None = None) -> None:
    msg = MIMEMultipart("alternative")
    msg["From"] = f"{FROM_NAME} <{FROM_EMAIL}>"
    msg["To"] = f"{to_name} <{to_email}>" if to_name else to_email
    msg["Subject"] = subject
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
        server.starttls()
        server.login(SMTP_USER, SMTP_PASS)
        server.sendmail(FROM_EMAIL, [to_email], msg.as_string())


def _order_html(heading: str, intro: str, record: dict) -> str:
    rows = "".join(
        f'<tr><td style="padding:6px 0">{_esc(str(i["qty"]))} × {_esc(i["name"])} '
        f'<span style="color:#888;font-size:0.85rem">(réf. {_esc(i["sku"])})</span></td>'
        f'<td style="padding:6px 0;text-align:right">{_esc(_eur(i["line_total"]))}</td></tr>'
        for i in record["items"]
    )
    ship = _eur(record["shipping"]) if record["shipping"] else "—"
    note = (f'<p style="margin:12px 0 0;color:#2d2d2d"><strong>Précisions :</strong> '
            f'{_esc(record["note"])}</p>') if record["note"] else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"></head>
<body style="font-family:Inter,Arial,sans-serif;background:#f7ebed;padding:32px 16px;margin:0">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table style="max-width:600px;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 4px 20px rgba(0,0,0,.08)">
<tr><td style="background:#1B395A;padding:24px;text-align:center">
<h1 style="color:#fff;margin:0;font-size:1.25rem;font-weight:600">{_esc(heading)}</h1>
<p style="color:rgba(255,255,255,.75);margin:6px 0 0;font-size:.9rem">{_esc(record["order"])}</p></td></tr>
<tr><td style="padding:24px 28px"><p style="margin:0 0 16px;color:#2d2d2d">{_esc(intro)}</p>
<table style="width:100%;border-collapse:collapse;font-size:.95rem;color:#2d2d2d">{rows}
<tr><td style="padding:8px 0;border-top:1px solid #eee">Frais de port</td>
<td style="padding:8px 0;border-top:1px solid #eee;text-align:right">{_esc(ship)}</td></tr>
<tr><td style="padding:8px 0;font-weight:600">Total TTC</td>
<td style="padding:8px 0;text-align:right;font-weight:600">{_esc(_eur(record["total"]))}</td></tr></table>
<table style="width:100%;border-collapse:collapse;font-size:.9rem;color:#555;margin-top:16px">
<tr><td style="padding:3px 0">Client</td><td style="padding:3px 0">{_esc(record["name"])}</td></tr>
<tr><td style="padding:3px 0">Téléphone</td><td style="padding:3px 0">{_esc(record["phone"])}</td></tr>
<tr><td style="padding:3px 0">Email</td><td style="padding:3px 0">{_esc(record["email"])}</td></tr>
<tr><td style="padding:3px 0">Adresse</td><td style="padding:3px 0">{_esc(record["address"])}</td></tr>
<tr><td style="padding:3px 0">Mode</td><td style="padding:3px 0">{_esc(record["mode"] or "à définir")}</td></tr>
</table>{note}</td></tr>
<tr><td style="background:#0F2640;padding:16px;text-align:center">
<p style="color:rgba(255,255,255,.5);margin:0;font-size:.75rem">Alpesdata · Briançon · 06 13 21 59 93</p></td></tr>
</table></td></tr></table></body></html>"""


def _send_order_mails(record: dict) -> None:
    """1) la commande à la boutique (Reply-To = client), 2) l'accusé au client."""
    summary = "\n".join(f'{i["qty"]} × {i["name"]} — {_eur(i["line_total"])}' for i in record["items"])
    ship_line = _eur(record["shipping"]) if record["shipping"] else "—"
    text = (f"Commande {record['order']}\n\n{summary}\n\n"
            f"Sous-total : {_eur(record['subtotal'])}\nFrais de port : {ship_line}\n"
            f"Total TTC : {_eur(record['total'])}\n\n"
            f"Client : {record['name']}\nTéléphone : {record['phone']}\nEmail : {record['email']}\n"
            f"Adresse : {record['address']}\nMode : {record['mode'] or 'à définir'}\n")
    if record["note"]:
        text += f"Précisions : {record['note']}\n"
    _smtp_send(
        TO_EMAIL, TO_NAME,
        f"Commande {record['order']} — {record['name']} — {_eur(record['total'])}",
        text,
        _order_html("Nouvelle commande", "Commande reçue depuis alpesdata.com/nuki.html.", record),
        reply_to=f"{record['name']} <{record['email']}>",
    )

    client_text = (
        f"Bonjour {record['name']},\n\nNous avons bien reçu votre commande {record['order']} :\n\n{summary}\n\n"
        f"Total TTC : {_eur(record['total'])}\n\n"
        "Aucun paiement n'a été encaissé. Nous vérifions la disponibilité et le mode de livraison, "
        "puis nous vous envoyons un lien de paiement sécurisé sous 24 h ouvrées.\n\n"
        f"Alpesdata — 06 13 21 59 93 — {TO_EMAIL}\n"
    )
    try:
        _smtp_send(
            record["email"], record["name"],
            f"Votre commande {record['order']} — Alpesdata",
            client_text,
            _order_html("Commande reçue",
                        "Merci ! Nous revenons vers vous sous 24 h ouvrées avec un lien de paiement sécurisé.",
                        record),
            reply_to=ORDER_REPLY_TO,
        )
    except Exception as e:
        # La commande est déjà enregistrée et transmise : l'accusé ne doit pas la rendre « échouée ».
        logger.error(f"Accusé de réception non envoyé pour {record['order']} : {e}")


@app.post("/api/commande", response_model=OrderResponse)
async def submit_order(form: OrderForm, request: Request):
    if request.headers.get("x-forwarded-for"):
        client_ip = request.headers["x-forwarded-for"].split(",")[0].strip()
    else:
        client_ip = request.client.host if request.client else "unknown"

    if form.website.strip():
        logger.warning(f"Honeypot commande déclenché ({client_ip}) — commande ignorée")
        return OrderResponse(message="Commande envoyée.")

    if any(_contains_link(v) for v in (form.name, form.address, form.mode, form.note)):
        logger.warning(f"Commande bloquée (lien) — {form.email} ({client_ip})")
        raise HTTPException(
            status_code=400,
            detail="Les liens ne sont pas acceptés. Écrivez-nous à info@alpesdata.com ou appelez le 06 13 21 59 93.",
        )

    if not _check_rate_limit(client_ip):
        logger.warning(f"Rate limit commande pour {client_ip}")
        raise HTTPException(status_code=429, detail="Trop de demandes. Réessayez dans une minute.")

    items: list[dict] = []
    subtotal = 0
    for it in form.items:
        if it.sku not in NUKI_CATALOG:
            raise HTTPException(status_code=400,
                                detail="Article inconnu. Écrivez-nous à info@alpesdata.com.")
        name, price = NUKI_CATALOG[it.sku]
        items.append({"sku": it.sku, "name": name, "qty": it.qty,
                      "unit": price, "line_total": price * it.qty})
        subtotal += price * it.qty

    shipping = _nuki_shipping(form.mode)
    total = subtotal + shipping
    now = datetime.now(ZoneInfo("Europe/Paris"))
    order_ref = f"NUKI-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"

    record = {
        "order": order_ref,
        "date": now.strftime("%d/%m/%Y %H:%M"),
        "name": form.name.strip(),
        "phone": form.phone.strip(),
        "email": str(form.email),
        "address": form.address.strip(),
        "mode": form.mode.strip(),
        "note": form.note.strip(),
        "items": items,
        "subtotal": subtotal,
        "shipping": shipping,
        "total": total,
        "ip": client_ip,
    }
    _log_order(record)

    try:
        _send_order_mails(record)
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP auth failed (commande nuki)")
        raise HTTPException(status_code=500,
                            detail="Erreur de configuration e-mail. Écrivez à info@alpesdata.com.")
    except Exception as e:
        logger.error(f"Erreur envoi commande {order_ref} : {e}")
        raise HTTPException(status_code=500,
                            detail="L'envoi a échoué. Réessayez ou écrivez à info@alpesdata.com.")

    logger.info(f"Commande {order_ref} — {form.name} <{form.email}> — {_eur(total)} ({client_ip})")
    return OrderResponse(order=order_ref,
                         message=f"Commande {order_ref} envoyée. Nous confirmons sous 24 h ouvrées.")
