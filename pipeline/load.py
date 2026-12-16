# Publication du data silver de gcp dans MotherDuck (data/gold) 

# ==============================================================
#   PLAN DU NOTEBOOK
#   Partie 1 : Import du dataset silver depuis gcp 
#   Partie 2 : Publication du data silver de gcp dans MotherDuck (data/gold) 
# ==============================================================

import pandas as pd
import gcsfs
import duckdb
from dotenv import load_dotenv
import os

# ==============================================================
# PARTIE 1 — IMPORT DU DATASET SILVER DEPUIS GCP
# ==============================================================

# 1. Connexion à GCP
fs = gcsfs.GCSFileSystem()

# 2. Chemin du fichier Parquet dans GCP
chemin_gcp_parquet = (
    "bucket-projet-rncp-renov-2026/data/silver/"
    "df_Audit_INSEE_complet.parquet"
)

# 3. Chargement du dataset Silver
with fs.open(chemin_gcp_parquet, "rb") as fichier:
    df = pd.read_parquet(fichier)

# 4. Vérification du chargement
print("Dataset Silver récupéré depuis GCP")
print("Dimensions :", df.shape)
print("Nombre de doublons :", df.duplicated().sum())

print(df.head())

# ==============================================================
# PARTIE 2 — PUBLICATION DU DATA SILVER DE GCP DANS MOTHERDUCK (DATA/GOLD)
# ==============================================================
# Les cinq tables de ce schéma dédié sont reconstruites dans une transaction.

def publier_dimensions(conn, source):
    """Construire les dimensions et vérifier le grain d’une ligne par étape."""
    if source.empty or source.id_etape.isna().any() or source.id_etape.duplicated().any():
        raise ValueError("Le jeu silver doit contenir une ligne identifiable par étape.")
    etapes = source.sort_values("id_etape").reset_index(drop=True).copy()
    etapes = etapes.rename(columns={"nom_commune_ban": "nom_commune"})
    travaux = ["travaux_realises", "categorie_geste", "origine_scenario", "appareil_prevu_simple",
               "technique_prevue", "technique_murs_toitures", "scenario_multi_id_etape"]
    logement = ["type_logement", "nb_appartement", "nb_niveau_logement", "nb_niveau_immeuble",
                "hauteur_sous_plafond"] + [c for c in etapes if c.startswith((
                    "surface_habitable_", "methode_application_dpe_", "logement_traversant_",
                    "protection_solaire_exterieure_", "isolation_toiture_",
                    "type_installation_chauffage_n1_", "type_energie_principale_chauffage_"))]
    pertes = [c for c in etapes if c.startswith("deperdition_")]
    communes = ["code_insee_ban", "nom_commune", "zone_climatique", "niveau_vie_median", "taux_pauvrete"]
    dimensions = {}
    for nom, colonnes in [("commune", communes), ("logement", logement),
                          ("travaux", travaux), ("deperdition", pertes)]:
        cle = "id_" + nom
        # Une dimension logement décrit un profil mesuré, sans identifiant de bâtiment.
        dim = etapes[colonnes].drop_duplicates().copy()
        liaison = colonnes
        if nom == "commune":
            dim = dim.dropna(subset=["code_insee_ban"])
            # Une ligne par code. Préférer le profil communal le mieux renseigné.
            dim = dim.assign(remplissage=dim.notna().sum(axis=1)).sort_values(
                "remplissage", ascending=False, kind="stable").drop_duplicates("code_insee_ban").drop(columns="remplissage")
            liaison = ["code_insee_ban"]
        dim[cle] = pd.array(range(1, len(dim)+1), dtype="Int64")
        etapes = etapes.merge(dim[liaison+[cle]], on=liaison, how="left", validate="many_to_one")
        if nom == "deperdition":
            dim["libelle"] = "Profil " + dim[cle].astype(str)
        dimensions[nom] = dim

    ids = ["id_" + nom for nom in dimensions]
    mesures = [c for c in etapes if c.startswith(("classe_bilan_dpe_", "cout_5_usages_",
               "conso_5_usages_", "emission_ges_5_usages_"))]
    fait = etapes[["n_audit","id_etape","date_etablissement_audit"] + ids + mesures +
                  ["economie_eur_an","economie_kwh_an","reduction_kgco2e_an","cout_travaux_eur"]].copy()
    fait["id_renovation"] = range(1,len(fait)+1)
    tables = {**dimensions, "renovation":fait}

    def type_sql(c):
        if c == "id_etape":
            return "UUID"
        if c.startswith(("id_", "nb_")):
            return "BIGINT"
        if c.startswith(("technique_murs_toitures","scenario_multi_id_etape","logement_traversant",
                         "protection_solaire","isolation_toiture")):
            return "BOOLEAN"
        if c == "date_etablissement_audit":
            return "DATE"
        if c.startswith(("deperdition_", "surface_", "cout_", "conso_", "emission_", "economie_",
                         "reduction_", "hauteur_", "niveau_vie_", "taux_")):
            return "DOUBLE"
        return "VARCHAR"

    conn.execute("BEGIN")
    try:
        conn.execute("CREATE SCHEMA IF NOT EXISTS renov_dimensions")

        # ==========================================================
        # SUPPRESSION DES TABLES EXISTANTES
        # ==========================================================
        # Supprimer d'abord les anciennes tables de faits/dimensions
        # qui peuvent référencer d'autres tables via des clés étrangères.
        conn.execute("DROP TABLE IF EXISTS renov_dimensions.Fact_renovation")
        conn.execute("DROP TABLE IF EXISTS renov_dimensions.Dim_renovation")

        # Supprimer ensuite les dimensions restantes.
        # L'ordre inverse limite les risques liés aux dépendances.
        for nom in reversed(dimensions):
            conn.execute(f"DROP TABLE IF EXISTS renov_dimensions.Dim_{nom}")

        # ==========================================================
        # RECREATION ET CHARGEMENT
        # ==========================================================
        for nom, table in tables.items():
            prefixe = "Fact" if nom == "renovation" else "Dim"
            cible = f"renov_dimensions.{prefixe}_{nom}"
            definitions = []
            for c in table:
                definition = f'"{c}" {type_sql(c)}'
                if c == "id_"+nom:
                    definition += " PRIMARY KEY"
                elif c in ("libelle", "code_insee_ban", "id_etape"):
                    definition += " UNIQUE NOT NULL"
                elif nom == "renovation" and c in ids:
                    definition += f" REFERENCES renov_dimensions.Dim_{c[3:]}({c})"
                definitions.append(definition)
            conn.execute(f"CREATE TABLE {cible} ({', '.join(definitions)})")
            conn.register("lignes_load", table)
            try:
                conn.execute(f"INSERT INTO {cible} BY NAME SELECT * FROM lignes_load")
            finally:
                conn.unregister("lignes_load")
            total = conn.execute(f"SELECT count(*) FROM {cible}").fetchone()[0]
            if total != len(table):
                raise ValueError(f"{cible} : {total} lignes pour {len(table)} attendues")
            print(cible, total)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise

# Utiliser le même nom de base dans le notebook. Authentification par navigateur
# ou via la variable d’environnement motherduck_token, fournie hors du code.
load_dotenv(override=False)
if not os.environ.get("motherduck_token"):
    raise RuntimeError("motherduck_token introuvable : vérifie le fichier .env")
with duckdb.connect("md:") as connexion:
    connexion.execute("CREATE DATABASE IF NOT EXISTS renovations_rncp")
    connexion.execute("USE renovations_rncp")
    publier_dimensions(connexion, df)
print("Chargement MotherDuck terminé.")
