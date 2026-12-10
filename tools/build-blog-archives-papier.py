#!/usr/bin/env python3
"""Génère blog-archives-papier-agent-ia.html + carte blog.html + entrée sitemap.

Assemblage par découpe (skill alpesdata-client-sites, references/blog-articles.md §1) :
head/CSS/nav/footer repris du dernier article publié, seul le <head> SEO et le corps changent.
Corriger ICI, puis relancer : python3 tools/build-blog-archives-papier.py
"""
import re
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'blog-tokenisation-immobilier-bce.html'
OUT = ROOT / 'blog-archives-papier-agent-ia.html'

SLUG = 'blog-archives-papier-agent-ia.html'
URL = 'https://alpesdata.com/' + SLUG
TITLE = "Un bureau bien rangé, merci l'Agent Hermes"
DESC = ("Trois strates de documents, huit ans d'archives, quatre sociétés mêlées et "
        "200 dossiers de mandats. Récit d'un rangement réel : la méthode, ce que l'IA "
        "fait, ce qu'elle ne fait pas, et les règles à poser avant de scanner une page.")
DATE = '2026-12-10'
CAT = '🗂️ Archivage &amp; Numérique'
READ = '9 min'

NEW_HEAD = f"""<title>{TITLE}</title>
<meta name="description" content="{DESC}">
    <meta property="og:title" content="{TITLE}" />
    <meta property="og:description" content="{DESC}" />
    <meta property="og:type" content="article" />
    <meta property="og:url" content="{URL}" />
    <meta property="og:image" content="https://alpesdata.com/images/og-alpesdata.jpg" />
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Alpesdata — développement web, IA et dépannage à Briançon">
    <meta property="og:locale" content="fr_FR" />
    <meta property="og:site_name" content="Alpesdata" />
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:title" content="{TITLE}" />
    <meta name="twitter:description" content="{DESC}" />
    <meta name="twitter:image" content="https://alpesdata.com/images/og-alpesdata.jpg" />
    <link rel="canonical" href="{URL}" />
    <script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": "BlogPosting",
  "headline": "{TITLE}",
  "description": "{DESC}",
  "url": "{URL}",
  "mainEntityOfPage": {{"@type": "WebPage", "@id": "{URL}"}},
  "image": "https://alpesdata.com/images/og-alpesdata.jpg",
  "datePublished": "{DATE}",
  "dateModified": "{DATE}",
  "author": {{"@type": "Person", "name": "Didier Moranval-Vincent", "url": "https://alpesdata.com/"}},
  "publisher": {{"@type": "Organization", "name": "Alpesdata", "url": "https://alpesdata.com",
    "logo": {{"@type": "ImageObject", "url": "https://alpesdata.com/favicon-192.png"}}}}
}}
  </script>"""

CNIL = "https://www.cnil.fr/fr/les-durees-de-conservation-des-donnees"
DEPANNAGE = "https://alpesdata.com/depannage.html"

MOBILE_CSS = """
    <style>
/* Deux photos de chantier en miniatures côte à côte, cliquables. */
.article-page .figure-row{display:grid;grid-template-columns:repeat(2,1fr);gap:14px;margin:30px 0 4px}
.article-page .figure-row figure{margin:0}
.article-page .figure-row a{display:block;overflow:hidden;border-radius:var(--radius-sm);border:1px solid rgba(15,38,64,.12);background:var(--cream-dark)}
.article-page .figure-row img{display:block;width:100%;height:auto;aspect-ratio:3/4;object-fit:cover;transition:transform .3s ease}
.article-page .figure-row a:hover img{transform:scale(1.02)}
.article-page .figure-row figcaption{font-size:0.78rem;color:var(--text-light);line-height:1.5;margin-top:7px}
@media(max-width:560px){
  .article-page .figure-row{gap:10px}
  .article-page .figure-row figcaption{font-size:0.72rem}
}
/* Quatre chiffres clés : 2x2 plutôt qu'une rangée de 3 + une carte orpheline. */
@media(min-width:561px){.article-page .stats-grid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:560px){
  .article-page{padding:36px 16px}
  .article-page .stats-grid{grid-template-columns:1fr}
  .article-page .stat-card{padding:18px}
  .article-page .stat-card .number{font-size:1.6rem}
  .article-page .cta-box,.article-page .highlight-box,.article-page .tech-box{padding:22px}
  .article-page blockquote{padding:20px}
}
/* Filet de sécurité : si IntersectionObserver ne se déclenche pas (un bloc plus haut
   que 10x l'écran ne franchit jamais le seuil 0.1), le contenu devient visible seul. */
@keyframes fade-in-fallback{to{opacity:1;transform:none}}
.article-page .fade-in{animation:fade-in-fallback .01s linear 2.5s forwards}
    </style><noscript><style>.fade-in{opacity:1!important;transform:none!important}</style></noscript>"""

def wrap_sections(html):
    """Une div .fade-in PAR section : un seul bloc de 8 000 px ne franchit jamais
    le seuil threshold:0.1 d'IntersectionObserver sur un écran de téléphone, et le
    corps de l'article reste à opacity:0 — page vide sous le titre."""
    i = html.index('</header>') + len('</header>')
    head, rest = html[:i], html[i:]
    tail_marker = '      </div>\n    </article>'
    j = rest.rindex(tail_marker)
    body, tail = rest[:j], rest[j:]
    parts = [x.strip('\n') for x in re.split(r'(?=<h2>)', body)]
    out = [head]
    for part in parts:
        if not part.strip():
            continue
        out.append('\n        <div class="fade-in">\n' + part + '\n        </div>\n')
    out.append(tail)
    return ''.join(out)


BODY = f"""
    <article class="article-page">
      <div class="article-container">
        <a href="/blog.html" class="back-link">← Retour au blog</a>

        <header class="article-header fade-in">
          <span class="article-category">{CAT}</span>
          <h1>{TITLE}</h1>
          <div class="article-meta">
            <span>10 décembre 2026</span>
            <span>{READ} de lecture</span>
            <span>#Archivage #IA #RGPD #Immobilier #Drive</span>
          </div>
          <p style="font-size:1.1rem;color:var(--text-light);line-height:1.7">
            Ce matin, un bureau : trois strates de documents empilés sur huit ans, quatre
            sociétés mélangées, environ 200 dossiers de mandats, et — au milieu — des papiers
            de famille et des dossiers de voitures. Ce qui s'est passé ensuite n'a rien de
            magique : une chaîne de six gestes, dont un seul est vraiment de l'intelligence
            artificielle. Voici la méthode, les limites, et les règles à poser avant de
            scanner la première page.
          </p>
        </header>

          <h2>📸 Le point de départ</h2>

          <p>
            Le diagnostic tient en une photo. Des piles hétérogènes — mandats, compromis,
            actes, courriers de banque, factures — dont la seule logique de classement était
            la hauteur. Huit ans d'activité, quatre structures juridiques différentes, et un
            Drive où les fichiers arrivaient sans nom, ou avec un nom qui ne disait rien :
            <em>scan0001.pdf</em>, <em>IMG_2043.jpg</em>, <em>document(3).pdf</em>.
          </p>

          <p>
            C'est un état normal, pas une faute. Une agence qui produit des dizaines de
            dossiers par an et qui change d'outil deux fois en huit ans finit toujours par
            empiler. Le problème n'est pas le désordre en soi : c'est qu'au moment où l'on a
            besoin d'une pièce — une date de mandat, une clause de compromis, une attestation
            de financement — on ne la retrouve pas. Un dossier qu'on ne peut pas rouvrir en
            trois minutes est un dossier qui n'existe pas.
          </p>
          <div class="figure-row">
            <figure>
              <a href="/images/archives/archives-papier-01.jpg" target="_blank" rel="noopener">
                <img src="/images/archives/archives-papier-01.jpg" alt="Piles de dossiers et d'intercalaires colorés accumulés sur huit ans" loading="lazy" width="900" height="1200">
              </a>
              <figcaption>Huit ans de dossiers, quatre sociétés&nbsp;: les intercalaires colorés étaient la seule logique de classement.</figcaption>
            </figure>
            <figure>
              <a href="/images/archives/archives-papier-02.jpg" target="_blank" rel="noopener">
                <img src="/images/archives/archives-papier-02.jpg" alt="Pile de documents administratifs et de chemises mélangés" loading="lazy" width="900" height="1200">
              </a>
              <figcaption>La pile traitée&nbsp;: environ 200 dossiers de mandats, plus des papiers de famille et de véhicules mêlés.</figcaption>
            </figure>
          </div>


          <div class="stats-grid">
            <div class="stat-card"><span class="number">8 ans</span><span class="label">de documents empilés, sans logique de classement</span></div>
            <div class="stat-card"><span class="number">4</span><span class="label">sociétés aux périmètres différents dans le même Drive</span></div>
            <div class="stat-card"><span class="number">≈200</span><span class="label">dossiers de mandats immobiliers à retrouver</span></div>
            <div class="stat-card"><span class="number">5 ans</span><span class="label">conservation minimale des pièces LCB-FT (CMF, art. L561-12)</span></div>
          </div>

          <h2>🔗 La chaîne réelle : six gestes, dont un seul est de l'IA</h2>

          <p>
            Ce qui a été fait ce matin se découpe en six étapes. Les présenter dans l'ordre
            importe, parce que c'est l'ordre qui fait la différence entre un rangement et un
            déplacement de désordre.
          </p>

          <ol>
            <li><strong>Numériser à plat, en une seule passe.</strong> Un scanner à chargeur,
            300 points par pouce, PDF avec couche texte quand le logiciel la produit. Pas de
            tri préalable : trier avant de scanner, c'est trier deux fois.</li>
            <li><strong>Lire la page.</strong> Un modèle de vision regarde le document et
            répond à trois questions : de quel type de pièce s'agit-il, à quelle société se
            rattache-t-elle, quelle est la date portée sur le document.</li>
            <li><strong>Extraire la date du document, pas celle du scan.</strong> C'est le
            point que tout le monde rate à la main : la date utile est celle imprimée dans la
            pièce. Un mandat signé le 4 mars 2019 et scanné le 10 décembre 2026 doit être
            classé en 2019.</li>
            <li><strong>Renommer.</strong> La date en tête du nom, puis le type de pièce, puis
            l'identification du dossier. Le nom devient triable et lisible sans ouvrir le
            fichier.</li>
            <li><strong>Ranger.</strong> Dépôt dans le dossier Drive de la bonne société, du
            bon mandat, de la bonne année.</li>
            <li><strong>Contrôler.</strong> Un humain relit la liste des fichiers dont le
            modèle n'était pas sûr — c'est cette étape qui rend le reste acceptable.</li>
          </ol>

          <div class="tech-box">
            <h4>Le renommage en une phrase</h4>
            <p>
              Un fichier nommé <em>2019-03-04_mandat-vente_dupont-appartement-briancon.pdf</em>
              se retrouve par tri alphabétique, se lit dans un aperçu, et survit à trois
              changements d'outil. Un fichier nommé <em>scan0001.pdf</em> ne survit à rien.
            </p>
          </div>

          <h2>🧱 La règle qui décide de tout : l'arborescence d'abord</h2>

          <p>
            On ne range pas 200 dossiers dans une arborescence improvisée. La première heure
            d'un chantier comme celui-ci ne se passe pas devant le scanner, mais devant un
            tableau blanc : quelle profondeur, quels niveaux, quels noms de dossiers, et qui
            décide quand un cas ne rentre dans aucune case.
          </p>

          <p>
            L'arborescence qui tient, en pratique, est courte : <strong>société → année →
            dossier</strong>. Trois niveaux, pas cinq. Les sous-dossiers par type de pièce
            semblent élégants et deviennent ingérables dès qu'une pièce appartient à deux
            catégories — ce qui arrive tout le temps dans un dossier de vente, où le
            diagnostic, le financement et le compromis se répondent.
          </p>

          <p>
            Deuxième règle : <strong>un nom de dossier stable, décidé une fois</strong>. Si
            l'on écrit « Dupont » ici et « M. Dupont » là, on a créé deux dossiers et une
            recherche qui échoue. C'est le genre d'écart qu'un modèle repère très bien sur
            l'ensemble du lot — et qu'un humain fatigué ne voit plus au bout de la trentième
            pile.
          </p>

          <h2>🏢 Quatre sociétés, quatre périmètres</h2>

          <p>
            Empiler les papiers de quatre entités dans le même carton est une erreur de
            classement. Les fusionner dans le même Drive en est une autre, plus coûteuse :
            elle rend impossible la question la plus banale d'un contrôle, d'une cession de
            fonds de commerce ou d'un litige — <em>« montrez-moi les pièces de cette
            société-là, et seulement celles-là »</em>.
          </p>

          <p>
            Le cloisonnement se fait au niveau du dossier racine, avec des droits d'accès
            distincts. Ce n'est pas de la paranoïa : c'est la même logique que la comptabilité
            séparée. Une pièce peut concerner deux sociétés (un bail signé par la holding pour
            la filiale, par exemple) : dans ce cas on en dépose une copie dans chaque périmètre
            et on note la référence croisée dans le nom, plutôt que de la laisser dans un
            dossier « commun » qui devient le fourre-tout de l'ensemble.
          </p>

          <h2>🚫 Ce qui n'a rien à faire dans le Drive de l'entreprise</h2>

          <p>
            C'est la partie la plus délicate du chantier, et celle qu'aucun outil ne tranchera
            à votre place. Dans les piles figuraient des documents de famille et des dossiers
            de véhicules. Le réflexe naturel — « tout scanner, on triera après » — crée un
            problème que le tri ne règle pas : le fichier a été copié dans un espace
            professionnel, indexé, sauvegardé, et il y restera.
          </p>

          <p>
            Le RGPD ne demande pas de tout garder, il demande de garder ce qui a une finalité
            et pour la durée nécessaire. Un acte de naissance, un contrat de mariage, une carte
            grise n'ont aucune finalité dans un dossier de mandat. La bonne réponse est
            simple : <strong>ils ne sont pas numérisés dans le Drive de l'entreprise</strong>,
            ou ils le sont dans un espace strictement personnel, séparé, avec un accès qui ne
            croise pas celui des dossiers clients. Le coût de cette discipline est nul ; le
            coût de son absence se paie le jour où quelqu'un d'autre parcourt le Drive.
          </p>

          <h2>⏳ Combien de temps garder, et ce que la loi impose</h2>

          <p>
            Ranger n'est pas conserver indéfiniment. Trois durées reviennent dans un dossier
            immobilier, et elles ne se superposent pas :
          </p>

          <ul>
            <li><strong>Cinq ans pour les pièces de vigilance</strong> — identification du
            client, justificatifs d'origine des fonds, éléments sur la relation d'affaires :
            l'article L561-12 du Code monétaire et financier impose cinq ans à compter de la
            clôture du compte ou de la cessation de la relation d'affaires. Ces pièces-là ne
            se détruisent pas plus tôt, et se conservent dans un accès restreint.</li>
            <li><strong>Dix ans pour les registres et pièces de l'activité d'entremise</strong>
            — le décret n° 72-678 du 20 juillet 1972 (article 86) fixe à dix ans la
            conservation de plusieurs documents liés à l'exercice de la profession, dont le
            registre des mandats et des opérations.</li>
            <li><strong>Cinq ans pour la prescription de droit commun</strong> — au-delà, un
            litige sur une prestation devient en principe difficile à porter devant un
            tribunal, ce qui ne veut pas dire que la pièce soit inutile : un dossier de vente
            rouvert pour une succession ou un contentieux de voisinage arrive souvent bien
            plus tard.</li>
          </ul>

          <p>
            En pratique, la question utile n'est pas « combien de temps garder » mais
            <strong>« qui décide qu'un dossier part à la destruction, et sur quel critère
            »</strong>. Sans cette règle écrite, rien n'est jamais détruit — et un archivage
            qui ne purge rien devient, au bout de dix ans, le même désordre en numérique.
          </p>

          <h2>📄 Et le papier, on en fait quoi ?</h2>

          <p>
            Un scan n'annule pas l'original. Il le remplace pour la consultation quotidienne,
            pas pour la preuve : tant qu'une pièce peut être produite en justice ou réclamée
            par un notaire, l'original papier reste la référence, et sa conservation dans de
            bonnes conditions — à plat, à l'abri de l'humidité, dans un local fermé — fait
            partie du travail.
          </p>

          <p>
            Deux exceptions méritent d'être dites. Les actes authentiques sont conservés par
            le notaire : la minute reste chez lui, et une copie au cabinet ne remplace rien.
            Et à l'inverse, tout ce qui n'a ni valeur probante ni obligation légale — doublons,
            prospectus, courriers sans suite — part en destruction sécurisée, pas à la
            poubelle : une broyeuse ou un prestataire avec bordereau. Un carton de documents
            nominatifs posé devant la porte, c'est une fuite de données à retardement.
          </p>

          <div class="highlight-box">
            <h3>🔑 Ce qu'il faut retenir</h3>
            <ul>
              <li>L'IA ne classe pas : elle <strong>lit</strong>. Le classement vient de
              l'arborescence décidée avant, et du contrôle humain après.</li>
              <li>La date qui compte est celle du document, pas celle du scan. C'est le seul
              détail qui rend un fonds d'archives triable dans le temps.</li>
              <li>Quatre sociétés imposent quatre périmètres étanches, avec des droits
              d'accès distincts.</li>
              <li>Les papiers personnels ne se numérisent pas dans le Drive professionnel :
              la minimisation RGPD commence au scanner, pas au tri.</li>
              <li>Ranger sans règle de purge, c'est reconstruire le désordre en numérique en
              dix ans.</li>
            </ul>
          </div>

          <div class="cta-box">
            <h3>Vous avez des piles, et une date butoir ?</h3>
            <p>
              Une cession, un départ, un contrôle, un déménagement : ce sont les quatre
              moments où un fonds d'archives doit être rangé pour de bon. Nous regardons le
              volume, la structure et ce qui doit rester sur papier avant de parler d'outil.
            </p>
            <a href="/contact.html" class="btn">Parlons de votre archivage</a>
          </div>

          <p style="font-size:0.85rem;color:var(--text-light);font-style:italic">
            Sources et références&nbsp;: article L561-12 du Code monétaire et financier
            (conservation de cinq ans des pièces de vigilance)&nbsp;; décret n°&nbsp;72-678 du
            20 juillet 1972, article 86 (conservation décennale de documents liés à l'exercice
            de l'activité d'entremise immobilière)&nbsp;; article 2224 du Code civil
            (prescription de droit commun à cinq ans)&nbsp;; recommandations de la
            <a href="{CNIL}" target="_blank" rel="noopener">CNIL sur les durées de conservation</a>.
            <br>Le cas décrit est un chantier réel&nbsp;; les chiffres cités — huit ans, quatre
            sociétés, environ 200 dossiers — sont ceux du fonds traité, et l'arborescence comme
            les durées de conservation sont notre lecture de terrain, à valider avec votre
            expert-comptable ou votre avocat selon votre situation.
            <br>Cet article a été rédigé avec <strong>Hermes</strong>, l'agent open source que nous déployons pour nos clients.
          </p>
      </div>
    </article>
"""

CARD = f"""          <div class="card fade-in" style="text-align:left">
            <span style="font-size:0.8rem;color:var(--clay);font-weight:600">{CAT}</span>
            <h3 style="margin:8px 0">{TITLE}</h3>
            <p style="font-size:0.85rem">Trois strates de documents, huit ans d'archives, quatre sociétés mêlées et 200 dossiers de mandats : la chaîne réelle du rangement (scan, lecture, extraction de date, renommage, dépôt), les limites, et les trois règles à poser avant de scanner une seule page.</p>
            <p style="font-size:0.78rem;color:var(--text-light);margin-top:12px">10 décembre 2026 · {READ}</p>
            <a href="/{SLUG}" style="display:inline-block;margin-top:10px;font-size:0.85rem;color:var(--clay);font-weight:600;text-decoration:none">Lire l'article →</a>
          </div>

"""

SITEMAP = f"""  <url>
    <loc>{URL}</loc>
    <lastmod>{DATE}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.8</priority>
  </url>
"""


def main():
    src = SRC.read_text(encoding='utf-8')
    i = src.index('</nav>') + len('</nav>')
    prefix = src[:i]
    suffix = src[src.index('    <footer class="footer">'):]

    prefix2, n = re.subn(r'(?s)<title>.*?</script>', NEW_HEAD, prefix, count=1)
    assert n == 1, "bloc <head> introuvable dans l'article source"

    out = prefix2 + MOBILE_CSS + '\n\n' + wrap_sections(BODY.strip('\n')) + '\n' + suffix
    OUT.write_text(out, encoding='utf-8')

    for tag in ('div', 'article', 'p', 'ul', 'ol', 'li', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'a',
                'strong', 'em', 'table', 'thead', 'tbody', 'tr', 'td', 'th',
                'figure', 'figcaption'):
        o = len(re.findall(r'<%s[\s>]' % tag, out))
        c = len(re.findall(r'</%s>' % tag, out))
        if tag in ('td', 'th'):
            c += len(re.findall(r'<%s[^>]*/>' % tag, out))
        assert o == c, f"balise déséquilibrée {tag}: {o} ouvertes / {c} fermées"
    assert out.rstrip().endswith('</html>'), "document non fermé"

    # carte du blog (idempotent)
    blog = ROOT / 'blog.html'
    bh = blog.read_text(encoding='utf-8')
    if SLUG not in bh:
        anchor = '        <div class="grid">\n'
        assert bh.count(anchor) == 1, "point d'insertion de la carte introuvable"
        bh = bh.replace(anchor, anchor + CARD, 1)
        blog.write_text(bh, encoding='utf-8')
        print("carte ajoutée à blog.html")
    else:
        print("carte déjà présente")

    # sitemap (idempotent, en tête pour rester antéchronologique)
    sm = ROOT / 'sitemap.xml'
    sh = sm.read_text(encoding='utf-8')
    if URL not in sh:
        anchor = '  <url>\n    <loc>https://alpesdata.com/blog-tokenisation-immobilier-bce.html</loc>'
        assert sh.count(anchor) == 1, "point d'insertion du sitemap introuvable"
        sh = sh.replace(anchor, SITEMAP + anchor, 1)
        sm.write_text(sh, encoding='utf-8')
        print("entrée ajoutée au sitemap")
    else:
        print("sitemap déjà à jour")

    words = len(re.sub(r'<[^>]+>', ' ', BODY).split())
    print(f"OK {OUT.name} — {len(out)} octets, {words} mots, balises équilibrées, document fermé")


if __name__ == '__main__':
    main()
