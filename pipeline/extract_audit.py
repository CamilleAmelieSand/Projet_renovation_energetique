"""Extraction nationale ADEME → Parquet local puis Google Cloud Storage. Lancer : python Extraction_Audit.py"""
import argparse  # Lire les options du terminal.

import shutil
import subprocess

import pandas as pd
import tempfile  # Isoler les fichiers intermédiaires de chaque exécution.
import unicodedata  # Décomposer les caractères accentués.
from functools import lru_cache  # Réutiliser le classement des résumés identiques.
from pathlib import Path  # Construire des chemins compatibles Windows et Linux.
from urllib.parse import urlparse  # Suivre les curseurs API et lire les URI S3.



# Adresse de la collection qui fournit les profils et les résumés.
API = "https://data.ademe.fr/data-fair/api/v1/datasets/audit-opendata"
# Instantané DuckDB utilisé pour vérifier les étapes et leurs lots.
SOURCE_SQL = "https://s3.fr-par.scw.cloud/prod-dpe-opendata/audit/audit.duckdb"
# Identifiants publics, date et libellés de classement de chaque étape.
INDEX = ["n_audit", "id_etape", "date_etablissement_audit", "travaux_realises",
         "categorie_scenario", "etape_travaux"]
# Champs descriptifs conservés pour chacun des deux états du logement.
profil = """methode_application_dpe surface_habitable_logement surface_habitable_immeuble
nb_appartement classe_bilan_dpe zone_climatique type_installation_chauffage_n1
type_energie_principale_chauffage n_region_ban n_departement_ban code_insee_ban nom_commune_ban
typologie_logement position_logement_dans_immeuble n_etage_appart nb_niveau_logement
nb_niveau_immeuble hauteur_sous_plafond protection_solaire_exterieure logement_traversant
presence_brasseur isolation_toiture""".split()
# Construire les noms des huit coefficients de déperdition en W/K.
pertes = ["deperdition_"+p for p in
          "mur plancher_haut plancher_bas baie_vitree porte pont_thermique renouvellement_air enveloppe".split()]
# Investissement ponctuel puis trois totaux annuels pour les différences avant/après.
mesures = ["cout_travaux","cout_5_usages","conso_5_usages","emission_ges_5_usages"]

# Assembler la liste demandée dans le paramètre select de l’API.
CHAMPS = INDEX + profil + pertes + mesures
# Libellé exact du scénario principal en plusieurs étapes.
MULTI = 'scénario multi étapes "principal"'
# Libellé exact du scénario principal en une étape.
MONO = 'scénario en une étape "principal"'

# Cache persistant : les fichiers mensuels sont conservés entre les exécutions GitHub Actions.
CACHE_GCS = "gs://bucket-projet-rncp-renov-2026/data/cache/extraction_ademe"


def synchroniser_cache(cache, sens):
    """Synchroniser le cache local avec son équivalent persistant dans GCS."""
    gcloud = shutil.which("gcloud")
    if gcloud is None:
        raise RuntimeError("Google Cloud CLI introuvable : impossible de synchroniser le cache GCS.")

    cache.mkdir(parents=True, exist_ok=True)

    if sens == "telecharger":
        source, destination = CACHE_GCS, str(cache)
        description = "Téléchargement du cache GCS"
    elif sens == "envoyer":
        source, destination = str(cache), CACHE_GCS
        description = "Sauvegarde du cache dans GCS"
    else:
        raise ValueError("Le sens doit être 'telecharger' ou 'envoyer'.")

    print(f"{description} : {source} → {destination}", flush=True)

    commande = [gcloud, "storage", "rsync", source, destination, "--recursive"]
    resultat = subprocess.run(commande, capture_output=True, text=True)

    if resultat.returncode != 0:
        message = (resultat.stderr or resultat.stdout or "").strip()

        # Au tout premier lancement, le préfixe GCS n'existe pas encore.
        # C'est normal : le cache local démarre vide et sera envoyé à la fin.
        cache_absent = (
            sens == "telecharger"
            and "did not find existing container" in message.lower()
        )
        if cache_absent:
            print(
                "Aucun cache distant pour le moment. "
                "L'extraction va créer le cache, qui sera envoyé dans GCP à la fin.",
                flush=True
            )
            return

        raise subprocess.CalledProcessError(
            resultat.returncode, commande, output=resultat.stdout, stderr=resultat.stderr
        )

    if resultat.stdout:
        print(resultat.stdout, end="", flush=True)
    print(f"{description} terminé.", flush=True)



def normaliser(s):
    """Ignorer la casse, les accents et les variantes d’apostrophe."""
    # Décomposer par exemple « é » en lettre et accent.
    s = unicodedata.normalize("NFKD", str(s).replace("’", "'").casefold())
    # Supprimer les accents isolés et uniformiser les espaces.
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split())

# Chaque entrée associe un texte de travaux à la famille exportée et au lot SQL attendu.
regles = {
    "Isolation des murs": ("Isolation des murs", 1),
    "Isolation des planchers bas": ("Isolation des planchers bas", 2),
    "Isolation de la toiture": ("Isolation de la toiture", 3),
    "Remplacement des menuiseries extérieures": ("Remplacement des menuiseries", 4),
    "Remplacement du système de chauffage": ("Remplacement du chauffage", 5),
    "Remplacement du système de production d’eau chaude sanitaire": ("Remplacement de l’ECS", 6),
    "Remplacement du système de refroidissement": ("Remplacement du refroidissement", 7),
    "Installation d’un système de refroidissement": ("Installation du refroidissement", 7),
    "Remplacement du système de ventilation": ("Remplacement de la ventilation", 8),
    "Installation d’un système de ventilation": ("Installation de ventilation", 8),
}

# Normaliser aussi les clés du dictionnaire pour comparer sous la même forme.
REGLES = {normaliser(k): v for k, v in regles.items()}

@lru_cache(maxsize=8192)
def classer(texte):
    """Une mention répétée compte une fois ; un mélange avec « autre » est écarté."""
    # Découper à la virgule ; un ensemble élimine les doublons.
    termes = {normaliser(x) for x in texte.split(",") if x.strip()}
    # Accepter exactement une mention connue. Une mention inconnue donne None.
    return REGLES.get(next(iter(termes))) if len(termes) == 1 else None

def fichier_national(session, cache, url):
    """Télécharger le CSV national en continu et conserver la copie complète."""
    from hashlib import sha256
    from tqdm import tqdm
    # Le nom du cache dépend de l'URL ; --cache permet de changer de millésime.
    cache.mkdir(parents=True, exist_ok=True)
    prefixe = "national-" + sha256(url.encode()).hexdigest()[:12]
    for suffixe in (".csv.gz", ".csv", ".parquet"):
        fichier = cache / (prefixe + suffixe)
        if fichier.is_file():
            print("Copie nationale réutilisée :", fichier, flush=True)
            return fichier
    with session.get(url, stream=True, timeout=(15, 120),
                     headers={"Accept-Encoding": "identity"}) as reponse:
        if not reponse.ok:
            raise RuntimeError(f"Export national indisponible (HTTP {reponse.status_code}). "
                               "Utiliser --url-national avec le lien de téléchargement direct "
                               "ou --fichier-national avec le fichier enrichi local.")
        # Lire la représentation brute pour préserver un éventuel CSV gzip.
        taille = int(reponse.headers.get("Content-Length", 0)) or None
        tmp = cache / (prefixe + ".part")
        with tmp.open("wb") as flux, tqdm(total=taille, desc="Fichier national",
                unit="o", unit_scale=True, dynamic_ncols=True) as barre:
            for bloc in reponse.raw.stream(1024 * 1024, decode_content=False):
                flux.write(bloc)
                barre.update(len(bloc))
        if taille is not None and tmp.stat().st_size != taille:
            raise ValueError("Téléchargement incomplet.")
        with tmp.open("rb") as flux:
            debut = flux.read(256)
        if debut.startswith(b"PAR1"):
            suffixe = ".parquet"
        elif debut.startswith(bytes.fromhex("1f8b")):
            suffixe = ".csv.gz"
        elif debut.lstrip().startswith((b"<", b"{", b"[", b"PK")) or not debut:
            raise ValueError("Réponse inattendue. Fournir le CSV national avec --fichier-national.")
        else:
            suffixe = ".csv"
        fichier = cache / (prefixe + suffixe)
        tmp.replace(fichier)
        return fichier


def collecte_mensuelle(cache):
    """Réunir des mois disjoints. Seuls les mois entièrement reçus sont réutilisés."""
    import calendar
    import time
    import csv
    import json
    from hashlib import sha256
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from urllib.parse import urljoin
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    from tqdm import tqdm

    scenarios = " OR ".join(json.dumps(s, ensure_ascii=False) for s in (MONO, MULTI, "état initial"))
    signature = sha256(repr((scenarios, CHAMPS)).encode()).hexdigest()[:12]
    dossier = cache / ("mois-v1-" + signature)
    dossier.mkdir(parents=True, exist_ok=True)

    def mois(an, m):
        """Suivre le curseur officiel jusqu’à la dernière page du mois."""
        periode = f"{an}-{m:02d}"
        dest = dossier / (periode + ".csv")
        if dest.exists():
            return
        fin = calendar.monthrange(an, m)[1]
        qs = (f"date_etablissement_audit:[{periode}-01 TO {periode}-{fin}] "
              f"AND categorie_scenario:({scenarios})")
        url = API + "/lines"
        params = {"qs": qs, "select": ",".join(CHAMPS), "size": 2000}
        tmp = dest.with_suffix(".part")
        with requests.Session() as session, tmp.open("w", encoding="utf-8", newline="") as flux:
            # Respecter les délais du serveur lors des erreurs transitoires.
            session.mount("https://", HTTPAdapter(max_retries=Retry(total=4, backoff_factor=1,
                status_forcelist=[429, 500, 502, 503, 504])))
            writer = csv.DictWriter(flux, fieldnames=CHAMPS, extrasaction="ignore")
            writer.writeheader()
            nb, attendu = 0, None
            while url:
                # Lire entièrement la page avant d'écrire la moindre ligne.
                # Si le serveur coupe le corps HTTP, redemander le même curseur.
                for tentative in range(1, 6):
                    try:
                        with session.get(url, params=params, timeout=(15, 120)) as r:
                            if params and params["size"] > 500 and r.status_code == 400:
                                params["size"] = 500
                                continue
                            r.raise_for_status()
                            page = r.json()
                            url_page = r.url
                        break
                    except (requests.exceptions.ChunkedEncodingError,
                            requests.exceptions.ConnectionError, requests.exceptions.Timeout,
                            requests.exceptions.JSONDecodeError) as erreur:
                        if tentative == 5:
                            raise RuntimeError(f"{periode} : page interrompue après 5 essais "
                                               f"({nb:,} lignes déjà lues).") from erreur
                        delai = 2 ** tentative
                        tqdm.write(f"{periode} : page interrompue après {nb:,} lignes. "
                                   f"Nouvel essai dans {delai} s.")
                        time.sleep(delai)
                if attendu is None:
                    attendu = int(page["total"])
                for ligne in page["results"]:
                    if isinstance(ligne.get("travaux_realises"), list):
                        ligne["travaux_realises"] = ", ".join(ligne["travaux_realises"])
                    writer.writerow(ligne)
                nb += len(page["results"])
                url = urljoin(url_page, page["next"]) if page.get("next") else None
                params = None
            if nb != attendu:
                raise ValueError(f"{periode} : {nb} états reçus pour {attendu} annoncés.")
        tmp.replace(dest)
        tqdm.write(f"{periode} : {nb:,} états mis en cache")

    periodes = [(an, m) for an in range(2023, 2027) for m in range(1, 13)]
    restants = [(an, m) for an, m in periodes if not (dossier / f"{an}-{m:02d}.csv").is_file()]
    print(f"Cache : {48 - len(restants)}/48 mois complets. À récupérer :",
          ", ".join(f"{an}-{m:02d}" for an, m in restants) or "aucun", flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        taches = [pool.submit(mois, an, m) for an, m in restants]
        for tache in tqdm(as_completed(taches), total=48, initial=48-len(restants), desc="API", unit=" mois"):
            tache.result()
    return dossier


def charger_profils(db, fichier):
    """Projeter les champs utiles et classer seulement les textes distincts."""
    # Un Parquet permet de lire les colonnes utiles directement. En CSV,
    # all_varchar préserve notamment les codes de communes avec zéro initial.
    if fichier.is_dir():
        # Le cache est écrit par csv.DictWriter. Les fichiers des mois vides
        # ne contiennent que l’en-tête : ne pas en déduire le dialecte des autres mois.
        import csv
        chemins = sorted(fichier.glob("*.csv"))
        for chemin in chemins:
            with chemin.open(encoding="utf-8-sig", newline="") as flux:
                if next(csv.reader(flux), None) != CHAMPS:
                    raise ValueError(f"En-tête du cache inattendu : {chemin}")
        schema = ", ".join(f"'{nom}': 'VARCHAR'" for nom in CHAMPS)
        motif = str(fichier / "*.csv").replace("'", "''")
        db.execute(f"""CREATE TEMP VIEW national AS
            SELECT * FROM read_csv('{motif}', auto_detect=false, header=true,
                delim=',', quote='"', escape='"', columns={{{schema}}})
        """)
    elif fichier.suffix.lower() == ".parquet":
        db.read_parquet(str(fichier)).create_view("national")
    else:
        db.read_csv(str(fichier), all_varchar=True, header=True).create_view("national")
    manquants = set(CHAMPS) - set(db.table("national").columns)
    if manquants:
        raise ValueError(f"Champs absents du fichier national : {sorted(manquants)}. "
                         "Utiliser le fichier ADEME enrichi avec les noms techniques.")
    champs = ", ".join(f'CAST("{c}" AS VARCHAR) AS "{c}"' for c in CHAMPS)
    db.execute("CREATE TABLE profils AS SELECT " + champs + """
        FROM national WHERE categorie_scenario IN (?, ?, 'état initial')
          AND try_cast(date_etablissement_audit AS DATE)
              BETWEEN DATE '2023-01-01' AND DATE '2026-12-31'
    """, [MONO, MULTI])
    # Un libellé identique sur 100 000 états ne nécessite qu'un appel Python.
    db.execute("CREATE TABLE familles(texte VARCHAR, categorie_geste VARCHAR, lot_attendu INTEGER)")
    correspondances = []
    for (texte,) in db.sql("SELECT DISTINCT travaux_realises FROM profils WHERE travaux_realises IS NOT NULL").fetchall():
        geste = classer(texte)
        if geste:
            correspondances.append((texte, *geste))
    if not correspondances:
        raise ValueError("Aucun résumé reconnu dans le fichier national.")
    db.executemany("INSERT INTO familles VALUES (?, ?, ?)", correspondances)
    # Conserver aussi les étapes mixtes et initiales comme états précédents.
    db.execute("""CREATE VIEW api AS SELECT p.*, f.categorie_geste, f.lot_attendu
                  FROM profils p LEFT JOIN familles f ON f.texte=p.travaux_realises""")
    db.execute("CREATE UNIQUE INDEX etape_unique ON profils(id_etape)")


def extraire(db, source, etats, destination):
    """Apparier une arrivée à son précédent immédiat et corroborer son lot."""
    from tqdm import tqdm
    # Ces jalons comptent des opérations SQL terminées ; leurs durées varient.
    with tqdm(total=6, desc="SQL · importer les états", unit=" étapes", dynamic_ncols=True, disable=True) as barre:
        _traiter_sql(db, source, etats, destination, barre)


def _traiter_sql(db, source, etats, destination, barre):
    """Construire les transitions et avancer la barre après chaque opération aboutie."""
    charger_profils(db, etats)
    # Ouvrir le dump en lecture seule et protéger les apostrophes du chemin.
    db.execute("ATTACH '" + source.replace("'", "''") + "' AS ademe (READ_ONLY)")
    barre.update(1)
    barre.set_description("SQL · reconstituer les parcours")
    # Calculer LAG sur TOUS les états du scénario, avant de filtrer les lots.
    # Les étapes complémentaires ne peuvent pas devenir des prédécesseurs.
    db.execute("""
        CREATE TEMP TABLE transitions AS
        -- Isoler les états du scénario multi-étapes principal.
        WITH multi AS (
            SELECT id, audit_id, enum_etape_id AS code,
                   -- Traduire les codes en rang chronologique : la finale (2) vient en dernier.
                   CASE enum_etape_id WHEN 1 THEN 1 WHEN 3 THEN 2 WHEN 4 THEN 3
                                      WHEN 5 THEN 4 WHEN 2 THEN 5 END AS rang
            FROM ademe.main.audit_logement WHERE enum_scenario_id = 1
        -- Contrôler la chronologie complète de chaque audit.
        ), valides AS (
            SELECT audit_id FROM multi GROUP BY audit_id
            -- Exiger des rangs uniques et la présence de la première étape et de la finale.
            HAVING count(*) = count(DISTINCT rang) AND min(rang)=1 AND max(rang)=5
               -- Écarter les trous dans les rangs précédant la finale.
               AND max(rang) FILTER (WHERE code<>2)=count(*)-1
        -- Reconstituer la chaîne avant le filtre sur la nature des travaux.
        ), chaine AS (
            SELECT id, audit_id, code,
                   -- Prendre l’état immédiatement précédent dans le même audit.
                   lag(id) OVER (PARTITION BY audit_id ORDER BY rang) AS precedent
            FROM multi
        )
        SELECT c.id, c.precedent, c.code, 'Étape ultérieure' AS origine
        FROM chaine c JOIN valides USING (audit_id) WHERE c.precedent IS NOT NULL
        -- Ajouter les débuts de scénario qui prennent leur départ à l’état initial.
        UNION ALL
        SELECT id, NULL, enum_etape_id,
               CASE enum_scenario_id WHEN 1 THEN 'Première étape' ELSE 'Une étape' END
        FROM ademe.main.audit_logement
        WHERE (enum_scenario_id=1 AND enum_etape_id=1)
           OR (enum_scenario_id=2 AND enum_etape_id=2)
    """)
    barre.update(1)
    barre.set_description("SQL · identifier les états initiaux")
    # L’API identifie l’état initial par le numéro public d’audit.
    # Si plusieurs états initiaux existent, aucune valeur avant n’est inventée.
    db.execute("""
        CREATE TEMP TABLE initiaux AS
        SELECT n_audit, min(id_etape) AS id_avant FROM api
        WHERE categorie_scenario='état initial' AND etape_travaux='état initial'
        GROUP BY n_audit HAVING count(*)=1
    """)
    barre.update(1)
    barre.set_description("SQL · corroborer les lots")
    db.execute("""
        CREATE TEMP TABLE selection AS
        -- Regrouper les lignes de devis par étape.
        WITH lots AS (
            SELECT etape_travaux_id, min(enum_lot_travaux_audit_id) AS lot
            FROM ademe.main.audit_travaux GROUP BY etape_travaux_id
            -- Exiger un lot renseigné pour chaque ligne de devis.
            HAVING count(*)=count(enum_lot_travaux_audit_id)
               -- Vérifier que toutes les lignes désignent la même famille.
               AND count(DISTINCT enum_lot_travaux_audit_id)=1
        )
        SELECT a.id_etape, a.n_audit, t.origine AS origine_scenario,
               -- Utiliser le précédent, ou l’état initial pour un début de parcours.
               coalesce(t.precedent::VARCHAR, i.id_avant) AS id_avant
        FROM transitions t JOIN api a ON t.id=try_cast(a.id_etape AS UUID)
        -- Comparer le code SQL et le lot attendu d’après le résumé.
        JOIN lots ON lots.etape_travaux_id=t.id AND lots.lot=try_cast(a.lot_attendu AS INTEGER)
        LEFT JOIN initiaux i ON i.n_audit=a.n_audit
        -- Vérifier également les libellés API du scénario et du rang.
        WHERE a.categorie_scenario = CASE WHEN t.origine='Une étape' THEN ? ELSE ? END
          AND a.etape_travaux=CASE t.code WHEN 1 THEN 'étape première' WHEN 2 THEN 'étape finale'
              WHEN 3 THEN 'étape intermédiaire 1' WHEN 4 THEN 'étape intermédiaire 2'
              WHEN 5 THEN 'étape intermédiaire 3' END
    """, [MONO, MULTI])
    # Faire échouer l’extraction si une même clé apparaît deux fois.
    db.execute("CREATE UNIQUE INDEX selection_unique ON selection(id_etape)")
    barre.update(1)
    barre.set_description("SQL · contrôler les gains")
    # Préparer les libellés directement sur l'état d'arrivée. Un lot peut
    # contenir plusieurs lignes de devis : agréger avant de joindre au résultat.
    db.execute("""
        CREATE TEMP TABLE solutions_ml AS
        WITH types AS (
            SELECT t.etape_travaux_id AS id,
                   list_sort(list(DISTINCT t.enum_type_travaux_id)) AS codes,
                   count(*) = count(t.enum_type_travaux_id) AS complets
            FROM ademe.main.audit_travaux t
            JOIN selection s ON t.etape_travaux_id = CAST(s.id_etape AS UUID)
            GROUP BY t.etape_travaux_id
        ), libelles AS (
            SELECT s.id_etape, a.categorie_geste, t.codes, t.complets,
                   nullif(trim(e.lib), '') AS generateur
            FROM selection s JOIN api a ON a.id_etape = s.id_etape
            LEFT JOIN types t ON t.id = CAST(s.id_etape AS UUID)
            LEFT JOIN ademe.main.audit_logement l ON l.id = CAST(s.id_etape AS UUID)
            LEFT JOIN ademe.main.audit_generateur_chauffage g
                ON g.id = l.generateur_chauffage_principal_id
            LEFT JOIN ademe.main.audit_enum_type_generateur_ch e
                ON e.id = g.enum_type_generateur_ch_id
        ), etiquettes AS (
            SELECT *,
                CASE WHEN categorie_geste = 'Remplacement du chauffage' THEN
                    CASE WHEN lower(generateur) LIKE '%hybride%' THEN 'Chauffage hybride'
                         WHEN lower(generateur) LIKE '%pac%air/eau%' THEN 'PAC air/eau'
                         WHEN lower(generateur) LIKE '%pac%air/air%' THEN 'PAC air/air'
                         WHEN lower(generateur) LIKE '%pac%eau/eau%' THEN 'PAC eau/eau'
                         WHEN lower(generateur) LIKE '%pac%géothermique%' THEN 'PAC géothermique'
                         ELSE generateur END
                END AS appareil_prevu_simple,
                CASE WHEN complets THEN
                    CASE WHEN categorie_geste IN ('Isolation des murs','Isolation de la toiture')
                              AND codes=[24] THEN 'Technique non précisée'
                         WHEN categorie_geste='Isolation des murs' THEN
                            CASE codes WHEN [0] THEN 'ITE' WHEN [1] THEN 'ITI'
                                       WHEN [0,1] THEN 'ITE + ITI' END
                         WHEN categorie_geste='Isolation de la toiture' AND len(codes)>0
                              AND list_has_all([2,3,4], codes) THEN
                            concat_ws(' + ', CASE WHEN list_contains(codes,2) THEN 'Rampants' END,
                                             CASE WHEN list_contains(codes,3) THEN 'Combles non aménagés' END,
                                             CASE WHEN list_contains(codes,4) THEN 'Toiture-terrasse' END)
                    END
                END AS technique_prevue
            FROM libelles
        )
        SELECT id_etape, appareil_prevu_simple, technique_prevue,
               CASE WHEN categorie_geste IN ('Isolation des murs','Isolation de la toiture')
                    THEN technique_prevue IS NOT NULL END AS technique_murs_toitures
        FROM etiquettes
    """)
    db.execute("CREATE UNIQUE INDEX cle_solution ON solutions_ml(id_etape)")
    # Une jointure gauche préserve les lignes dont l’état de départ manque.
    colonnes = ["a." + c for c in INDEX] + ["s.id_avant", "s.origine_scenario",
        "a.categorie_geste", "substring(a.date_etablissement_audit,1,4) AS annee_audit"]
    colonnes.extend(["m.appareil_prevu_simple", "m.technique_prevue", "m.technique_murs_toitures"])
    # Préparer les colonnes de sortie de chaque côté de la transition.
    for alias, suffixe in [("b", "avant"), ("a", "apres")]:
        # Ajouter un suffixe explicite pour chaque champ du profil.
        colonnes.extend(f"{alias}.{c} AS {c}_{suffixe}" for c in profil + pertes + mesures if c != "cout_travaux")
    # Associer les trois mesures à leurs noms de gains dans le CSV.
    for mesure, cible in zip(mesures[1:], ["economie_eur_an","economie_kwh_an","reduction_kgco2e_an"]):
        # Calculer avant moins après ; une valeur illisible produit un gain vide.
        colonnes.append(f"try_cast(b.{mesure} AS DOUBLE)-try_cast(a.{mesure} AS DOUBLE) AS {cible}")
    # Reporter le devis de l’étape une seule fois comme investissement.
    colonnes.append("a.cout_travaux AS cout_travaux_eur")
    db.execute("CREATE TEMP VIEW resultat AS SELECT " + ", ".join(colonnes) + """
        FROM selection s JOIN api a ON a.id_etape=s.id_etape
        LEFT JOIN solutions_ml m ON m.id_etape=s.id_etape
        -- Conserver la transition même si son profil précédent manque.
        LEFT JOIN api b ON b.id_etape=s.id_avant AND b.n_audit=s.n_audit
    """)
    # Compter séparément les étapes et les gains financiers renseignés.
    bilan = db.execute("""SELECT origine_scenario, count(*), count(economie_eur_an)
                          FROM resultat GROUP BY 1 ORDER BY 1""").fetchall()
    # Attendre les trois parcours avant de remplacer le CSV final.
    if len(bilan) != 3:
        raise ValueError(f"Parcours manquant avant export : {bilan}")
    #print("Parcours | étapes | gains financiers disponibles", *bilan, sep="\n")
    barre.update(1)
    barre.set_description("SQL · écrire et vérifier le Parquet")
    # DuckDB écrit directement en Parquet. Les gains calculés gardent leur type numérique.
    chemin_sql = str(destination).replace("'", "''")
    db.execute(f"COPY resultat TO '{chemin_sql}' (FORMAT PARQUET, COMPRESSION ZSTD)")
    # Relire le fichier réellement écrit avant de le déplacer à son emplacement final.
    relu = db.read_parquet(str(destination))
    if relu.columns != db.table("resultat").columns:
        raise ValueError("Le schéma relu diffère de celui de la table source.")
    relu.create_view("verification_parquet")
    bilan_relu = db.sql("""SELECT origine_scenario, count(*), count(economie_eur_an)
                            FROM verification_parquet GROUP BY 1 ORDER BY 1""").fetchall()
    if bilan_relu != bilan:
        raise ValueError("Les effectifs relus diffèrent du bilan de l’extraction.")
    total, uniques = db.execute("SELECT count(*), count(DISTINCT id_etape) FROM verification_parquet").fetchone()
    if total != uniques:
        raise ValueError("Le fichier contient une clé d’étape vide ou dupliquée.")
    barre.update(1)  # Le CSV temporaire est entièrement écrit.


def main():
    """Construire et vérifier le fichier Parquet local."""
    # Décrire les options acceptées par le programme.
    parser = argparse.ArgumentParser(description=__doc__)
    # Dossier de la copie nationale réutilisable.
    parser.add_argument("--cache", type=Path, default=Path("cache/extraction_ademe"))
    # Chemin du CSV remis au nettoyage.
    parser.add_argument("--sortie", type=Path, default=Path("df_Audit_extrait.parquet"))
    # Autoriser un dump local ou distant.
    parser.add_argument("--sql", default=SOURCE_SQL, help="URL ADEME ou chemin local du dump DuckDB")
    # Lire et valider les arguments de la commande.
    parser.add_argument("--fichier-national", type=Path,
                        help="Fichier ADEME enrichi local CSV, CSV.GZ ou Parquet")
    parser.add_argument("--url-national", default=None,
                        help="Adresse de téléchargement direct du fichier enrichi")
    args = parser.parse_args()
    if args.sortie.suffix.lower() != ".parquet":
        parser.error("--sortie doit désigner un fichier .parquet")
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    import duckdb
    # Créer le répertoire de destination si nécessaire.
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    # Récupérer d'abord les fichiers déjà mis en cache lors des précédentes exécutions.
    synchroniser_cache(args.cache, "telecharger")

    # Travailler sur le même disque pour pouvoir remplacer le CSV après succès.
    with tempfile.TemporaryDirectory(dir=args.sortie.parent) as tmp:
        # Manipuler le dossier temporaire comme un chemin.
        travail = Path(tmp)

        try:
            # Réutiliser les connexions HTTP entre les pages.
            with requests.Session() as session:
                # Retenter les erreurs transitoires avec attente progressive.
                session.mount("https://", HTTPAdapter(max_retries=Retry(total=5, backoff_factor=1,
                    status_forcelist=[429, 500, 502, 503, 504])))
                # Choisir la source locale ou récupérer le fichier national en bloc.
                if args.fichier_national:
                    etats = args.fichier_national
                elif args.url_national:
                    etats = fichier_national(session, args.cache, args.url_national)
                else:
                    print("API /lines : trois mois en parallèle, cache mensuel.", flush=True)
                    etats = collecte_mensuelle(args.cache)
        finally:
            # Sauvegarder aussi les mois terminés si l'extraction échoue en cours de route.
            # Les fichiers .part incomplets ne sont pas considérés comme des mois en cache.
            synchroniser_cache(args.cache, "envoyer")

        # Créer la base temporaire de travail sur disque.
        with duckdb.connect(str(travail / "extraction.duckdb")) as db:
            # Effectuer les jointures et écrire le résultat temporaire.
            extraire(db, args.sql, etats, travail / "extraction.parquet")
        # Publier le fichier local seulement lorsque l’extraction a réussi.
        (travail / "extraction.parquet").replace(args.sortie)
    print("Parquet local validé :", args.sortie.resolve())
    # Detection automatique de la racine
    dossier_actuel = Path.cwd()
    racine_projet = next(
       (dossier
          for dossier in [dossier_actuel, *dossier_actuel.parents]
          if (dossier / "data" / "bronze").is_dir()), None)
    if racine_projet is None:
        raise FileNotFoundError(
            "Impossible de trouver la racine du projet contenant data/bronze.")
    print("Racine du projet :", racine_projet)
    # Chemin du fichier de sortie dans bronze
    fichier_sortie = racine_projet / "data" / "bronze" / "df_Audit_extrait.parquet"
    df_audit = pd.read_parquet(args.sortie)
    print("df_audit chargé :", df_audit.shape)  
    # Chemin du fichier de sortie prévu (rappel)
    print("Fichier de sortie prévu :", fichier_sortie) 
    # Dimensions avant export
    print("Avant export :", df_audit.shape) 
    # Export Parquet (index=False : pas de colonne 0, 1, 2...)
    df_audit.to_parquet(
        fichier_sortie,
        index=False)

    # Confirmation
    print("Fichier écrit :", fichier_sortie.resolve())  # Vérification

    # Envoyer la copie finale du dossier bronze, après son écriture réussie.
    destination = "gs://bucket-projet-rncp-renov-2026/data/bronze/df_Audit_extrait.parquet"
    commande_reprise = f'gcloud storage cp "{fichier_sortie.resolve()}" "{destination}"'
    gcloud = shutil.which("gcloud")
    if gcloud is None:
        raise RuntimeError(f"Google Cloud CLI introuvable. Parquet local conservé. Après installation :\n{commande_reprise}")
    try:
        subprocess.run([gcloud, "storage", "cp", str(fichier_sortie.resolve()), destination], check=True)
    except subprocess.CalledProcessError:
        print("Parquet local conservé. Pour reprendre uniquement l’envoi :", commande_reprise)
        raise
    print("Parquet publié :", destination)

# Lancer le programme uniquement quand ce fichier est exécuté directement.
if __name__ == "__main__":
    main()