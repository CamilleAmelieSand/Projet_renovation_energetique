# # Nettoyage des données AUDIT et INSEE puis jointure avec les données INSEE

# ==============================================================
#   PLAN DU NOTEBOOK
#   NETTOYAGE AUDIT
#   Partie 0 : Chargement du fichier brut depuis gcp
#   Partie 1 : Suppression des colonnes
#   Partie 2 : Lignes doublons
#   Partie 3 : Analyse colonne par colonne
#   Partie 4 : Analyse ligne par ligne
#   NETTOYAGE INSEE 
#   Partie 5 : Chargement du fichier brut
#   Partie 6 : Quels territoires et quels indicateurs ?
#   Partie 7 : Filtre 1 : garder les communes
#   Partie 8 : Filtre 2 : garder les indicateurs utiles
#   Partie 9 : Comprendre les valeurs vides
#   Partie 10 : Passage à une ligne par commune (pivot)
#   Partie 11 : Remettre les communes perdues
#   Partie 12 : Pourquoi garder les valeurs vides ?
#   Partie 13 : Analyse du tableau final
#   JOINTURE
#   Partie 14 : Jointure des bdd audit et insee (revenus)
#   EXPORTS
#   Partie 15 : Export du dataset complet nettoye en parquet dans gcp data/silver 
# ==============================================================

import pandas as pd
import numpy as np
import gcsfs
import io
import zipfile
from IPython.display import display

# # NETTOYAGE DES DONNEES AUDIT

# ==============================================================
# PARTIE 0 — CHARGEMENT DU FICHIER BRUT DEPUIS GCP
# 0.1  Chargement
# ==============================================================

# Chemin du fichier dans Google Cloud Storage
fichier_audit = (
    "gs://bucket-projet-rncp-renov-2026/"
    "data/bronze/df_Audit_extrait.parquet"
)

# Chargement direct depuis GCP
df_audit = pd.read_parquet(fichier_audit, engine="pyarrow")

# Affichage des premières lignes
df_audit.head()

df_audit.info()

print(df_audit.columns.tolist())

# ==============================================================
# 0.2  Conversion des types de variables
# ==============================================================

# 1. Identifiants
colonnes_identifiants = [
    "n_audit",
    "id_etape",
    "code_insee_ban_avant",
    "code_insee_ban_apres", 
    "nom_commune_ban_apres",
    "n_region_ban_avant",
    "n_departement_ban_avant",
    "n_region_ban_apres",
    "n_departement_ban_apres", 
    "technique_prevue", 
    "appareil_prevu_simple", 
    "technique_murs_toitures"  
]


# 2. Dates
colonnes_dates = [
    "date_etablissement_audit"
]

# 3. Catégorielles
colonnes_categorielles = [
    "travaux_realises",
    "categorie_scenario",
    "categorie_geste",
    "methode_application_dpe_avant",
    "classe_bilan_dpe_avant",
    "zone_climatique_avant",
    "type_installation_chauffage_n1_avant",
    "type_energie_principale_chauffage_avant",
    "typologie_logement_avant",
    "position_logement_dans_immeuble_avant",
    "methode_application_dpe_apres",
    "classe_bilan_dpe_apres",
    "zone_climatique_apres",
    "type_installation_chauffage_n1_apres",
    "type_energie_principale_chauffage_apres",
    "typologie_logement_apres",
    "position_logement_dans_immeuble_apres",
]


# 5. Entiers
colonnes_entieres = [
    "nb_appartement_avant",
    "n_etage_appart_avant",
    "nb_niveau_logement_avant",
    "nb_niveau_immeuble_avant",
    "nb_appartement_apres",
    "n_etage_appart_apres",
    "nb_niveau_logement_apres",
    "nb_niveau_immeuble_apres", 
    "protection_solaire_exterieure_avant",
    "logement_traversant_avant",
    "presence_brasseur_avant",
    "isolation_toiture_avant",
    "protection_solaire_exterieure_apres",
    "logement_traversant_apres",
    "presence_brasseur_apres",
    "isolation_toiture_apres"
]

# 6. Float
colonnes_float = [
    "surface_habitable_logement_avant",
    "surface_habitable_immeuble_avant",
    "hauteur_sous_plafond_avant",
    "surface_habitable_logement_apres",
    "surface_habitable_immeuble_apres",
    "hauteur_sous_plafond_apres",
    "deperdition_mur_avant",
    "deperdition_plancher_haut_avant",
    "deperdition_plancher_bas_avant",
    "deperdition_baie_vitree_avant",
    "deperdition_porte_avant",
    "deperdition_pont_thermique_avant",
    "deperdition_renouvellement_air_avant",
    "deperdition_enveloppe_avant",
    "cout_5_usages_avant",
    "conso_5_usages_avant",
    "emission_ges_5_usages_avant",
    "deperdition_mur_apres",
    "deperdition_plancher_haut_apres",
    "deperdition_plancher_bas_apres",
    "deperdition_baie_vitree_apres",
    "deperdition_porte_apres",
    "deperdition_pont_thermique_apres",
    "deperdition_renouvellement_air_apres",
    "deperdition_enveloppe_apres",
    "cout_5_usages_apres",
    "conso_5_usages_apres",
    "emission_ges_5_usages_apres",
    "economie_eur_an",
    "economie_kwh_an",
    "reduction_kgco2e_an",
    "cout_travaux_eur"
]

# ==============================================================
# APPLICATION DES CONVERSIONS (uniquement colonnes existantes)
# ==============================================================

def convertir_colonnes(df, colonnes, conversion):
    existantes = [c for c in colonnes if c in df.columns]
    manquantes = [c for c in colonnes if c not in df.columns]

    if existantes:
        conversion(df, existantes)

    if manquantes:
        print("Colonnes absentes :", manquantes)


# Identifiants -> string
convertir_colonnes(
    df_audit,
    colonnes_identifiants,
    lambda df, cols: df.__setitem__(cols, df[cols].astype("string"))
)

# Dates -> datetime
convertir_colonnes(
    df_audit,
    colonnes_dates,
    lambda df, cols: df.__setitem__(
        cols, df[cols].apply(pd.to_datetime, errors="coerce")
    )
)

# Catégorielles -> category
convertir_colonnes(
    df_audit,
    colonnes_categorielles,
    lambda df, cols: df.__setitem__(cols, df[cols].astype("category"))
)


# Entières -> Int64
convertir_colonnes(
    df_audit,
    colonnes_entieres,
    lambda df, cols: df.__setitem__(
        cols, df[cols].apply(pd.to_numeric, errors="coerce").astype("Int64")
    )
)

# Float -> float64
convertir_colonnes(
    df_audit,
    colonnes_float,
    lambda df, cols: df.__setitem__(
        cols, df[cols].apply(pd.to_numeric, errors="coerce").astype("float64")
    )
)

# ==============================================================
# VÉRIFICATION FINALE
# ==============================================================

print("\n--- TYPES FINAUX ---")
print(df_audit.dtypes.to_string())

# ==============================================================
# PARTIE 1 — SUPPRESSION DES COLONNES
# 1.1  Colonnes sans information
# ==============================================================

# 1. Colonnes presque vides (98 % de vides) : position et typologie du logement dans l'immeuble
quasi_vides = ["position_logement_dans_immeuble_avant", "position_logement_dans_immeuble_apres",
               "typologie_logement_avant", "typologie_logement_apres"]

# 2. Suppression : drop(columns=...) retire toutes les colonnes de la liste ; on réaffecte le résultat à df_audit
df_audit = df_audit.drop(columns=quasi_vides)

# 3. Vérification : 92 - 16 colonnes supprimées
print("Dimensions :", df_audit.shape)   

# ============================================================
# 1.2  Colonnes redondantes
# ============================================================

# 1. Paires strictement identiques : combien de lignes diffèrent ?
# Deux valeurs manquantes comptent comme égales
paires_identiques = [
    ("nom_commune_ban_avant", "nom_commune_ban_apres"),
    ("code_insee_ban_avant", "code_insee_ban_apres")
]

for avant, apres in paires_identiques:

    a = df_audit[avant].astype("string")
    b = df_audit[apres].astype("string")

    memes_valeurs = (
        (a == b).fillna(False)
        | (a.isna() & b.isna())
    )

    differentes = (~memes_valeurs).sum()

    print(
        avant, "vs", apres,
        "| lignes différentes :", differentes
    )


# 2. Colonnes "après" supprimées :
# les paires ci-dessus, plus des colonnes qui ne changent pas avec les travaux
# (hauteur : on garde la valeur "avant", le logement n'est pas reconstruit)
apres_a_supprimer = [
    "nom_commune_ban_apres",
    "code_insee_ban_apres",
    "zone_climatique_apres",
    "nb_niveau_logement_apres",
    "nb_niveau_immeuble_apres",
    "nb_appartement_apres",
    "hauteur_sous_plafond_apres"
]

df_audit = df_audit.drop(columns=apres_a_supprimer)


# 3. La colonne "avant" qui reste prend le nom court
df_audit = df_audit.rename(columns={
    "nom_commune_ban_avant": "nom_commune_ban",
    "code_insee_ban_avant": "code_insee_ban",
    "zone_climatique_avant": "zone_climatique",
    "nb_niveau_logement_avant": "nb_niveau_logement",
    "nb_niveau_immeuble_avant": "nb_niveau_immeuble",
    "nb_appartement_avant": "nb_appartement",
    "hauteur_sous_plafond_avant": "hauteur_sous_plafond"
})


# 4. Vérification : 8 colonnes de moins, et tous les noms de colonnes sont différents
print("Dimensions :", df_audit.shape)                   
print("Noms uniques ?", df_audit.columns.is_unique)      # attendu : True

# ==============================================================
# PARTIE 2 — LIGNES DOUBLONS
# 2.1  Écrire les valeurs de la même façon avant de comparer les lignes
#      (sinon deux copies d'une même ligne ne sont pas reconnues comme identiques)
# ==============================================================

# ----- a) Hauteur sous plafond : valeurs en centimètres et valeurs impossibles -----
# 1. Les hauteurs entre 200 et 400 sont en centimètres (ex. 250) : on divise par 100
en_cm = df_audit["hauteur_sous_plafond"].between(200, 400)
print("Hauteurs en cm :", en_cm.sum())                                  
df_audit.loc[en_cm, "hauteur_sous_plafond"] = df_audit.loc[en_cm, "hauteur_sous_plafond"] / 100

# 2. Les hauteurs hors de 1,5 - 6 m deviennent vides (mask met NaN là où la condition est vraie)
hors_seuils = (df_audit["hauteur_sous_plafond"] < 1.5) | (df_audit["hauteur_sous_plafond"] > 6.0)
print("Hauteurs hors de 1,5 - 6 m :", hors_seuils.sum())                
df_audit["hauteur_sous_plafond"] = df_audit["hauteur_sous_plafond"].mask(hors_seuils)

# 3. Arrondi à 2 décimales pour retirer le bruit numérique (2.15000009536743 devient 2.15)
#    Sans cet arrondi, deux copies d'une même ligne pourraient avoir des hauteurs écrites un peu différemment
arrondi = df_audit["hauteur_sous_plafond"].round(2)
print("Valeurs différentes avant arrondi :", df_audit["hauteur_sous_plafond"].nunique(), "| après :", arrondi.nunique())
print("Écart maximum introduit par l'arrondi :", (df_audit["hauteur_sous_plafond"] - arrondi).abs().max())   
df_audit["hauteur_sous_plafond"] = arrondi

# ----- b) Communes "old" : un préfixe "old" a été collé devant certains codes et noms -----
# 1. On repère les codes qui commencent par "old" (na=False : les cases vides comptent comme "non")
masque_old = df_audit["code_insee_ban"].str.startswith("old", na=False)
print("Codes 'old' :", masque_old.sum())                               

# 2. On retire ce préfixe du code et du nom (le nom n'a pas toujours le préfixe : replace ne touche que s'il est là)
df_audit.loc[masque_old, "code_insee_ban"] = df_audit.loc[masque_old, "code_insee_ban"].str.replace("^old", "", regex=True)
df_audit.loc[masque_old, "nom_commune_ban"] = df_audit.loc[masque_old, "nom_commune_ban"].str.replace("^old", "", regex=True)
print("Codes 'old' restants :", df_audit["code_insee_ban"].str.startswith("old", na=False).sum())   

# ----- c) Noms de communes : un seul nom propre par code INSEE -----
# 1. Un nom est "cassé" s'il contient les caractères typiques d'un mauvais encodage (Ã, Å, Â, �)
casse = df_audit["nom_commune_ban"].str.contains("Ã|Å|Â|�", regex=True, na=False)

# 2. Pour chaque code, on prend le nom propre le plus fréquent (value_counts classe du plus fréquent au moins fréquent)
propres = df_audit[~casse & df_audit["code_insee_ban"].notna()]
reference = propres.groupby("code_insee_ban")["nom_commune_ban"].agg(lambda s: s.value_counts().index[0])

# 3. map() remplace chaque code par son nom de référence ; fillna() garde l'ancien nom si le code n'a pas de référence
df_audit["nom_commune_ban"] = df_audit["code_insee_ban"].map(reference).fillna(df_audit["nom_commune_ban"])

# 4. Corrections à la main (code INSEE -> nom correct) : noms encore cassés (19 premiers)
#    et noms écrits tout en majuscules (3 derniers)
corrections = {
    "72067": "La Chapelle-Saint-Rémy", "37201": "Rivière", "44116": "Paimbœuf",
    "35255": "Saint-Benoît-des-Ondes", "67330": "Niederrœdern", "71187": "Écuisses",
    "59551": "Saméon", "36166": "Préaux", "22201": "Plévenon", "45033": "Boësses",
    "79058": "Brûlain", "17004": "Île-d'Aix", "33259": "Lugon-et-l'Île-du-Carnay",
    "71563": "Vaux-en-Pré", "37163": "Nazelles-Négron", "37243": "Savonnières",
    "71065": "Buffières", "10118": "Les Croûtes", "17310": "Saint-André-de-Lidon",
    "11366": "Sainte-Valière", "15027": "Puycapel", "63133": "Mur-sur-Allier",
}
df_audit["nom_commune_ban"] = df_audit["code_insee_ban"].map(corrections).fillna(df_audit["nom_commune_ban"])

# 5. Vérifications : plus de nom cassé, plus de nom en majuscules, un seul nom par code
print("Noms cassés :", df_audit["nom_commune_ban"].str.contains("Ã|Å|Â|�", regex=True, na=False).sum())   # attendu : 0
print("Noms en majuscules :", df_audit["nom_commune_ban"].str.isupper().fillna(False).sum())               # attendu : 0
print("Codes avec plusieurs noms :", (df_audit.groupby("code_insee_ban")["nom_commune_ban"].nunique() > 1).sum())   # attendu : 0

# ==============================================================
# 2.2  Suppression des lignes doublons
# ==============================================================

# 1. Deux lignes jumelles (même commune, mêmes valeurs) traitées à la main : on garde A25780229590J
#    On vérifie d'abord qu'elles sont identiques partout sauf n_audit et id_avant
jumeaux = ["A25780229590J", "A25780229525W"]
deux = df_audit[df_audit["n_audit"].isin(jumeaux)]
print("Valeurs différentes par colonne (max) :", deux.drop(columns=["n_audit", "id_avant"]).nunique(dropna=False).max())   # attendu : 1 (aucune colonne ne diffère)
df_audit = df_audit[df_audit["n_audit"] != "A25780229525W"].reset_index(drop=True)
print("Lignes après les jumeaux :", len(df_audit))                                     

# 2. Colonnes comparées : toutes SAUF les deux identifiants, qui sont toujours différents
cols = [c for c in df_audit.columns if c not in ["id_avant", "n_audit"]]

# 3. On trie par n_audit : dans chaque groupe de lignes identiques, la ligne gardée sera celle du plus petit n_audit
tri = df_audit.sort_values("n_audit")

# 4. Pour chaque ligne : taille du groupe de lignes identiques auquel elle appartient (dropna=False : les cases vides comptent)
taille = tri.groupby(
    cols, observed=True, dropna=False, sort=False
)["n_audit"].transform("size")

# 5. Les copies = lignes identiques à une ligne précédente, dans des groupes de 2 à 4 lignes
#    (les groupes de plus de 4 lignes ne sont pas touchés : on les garde pour les examiner)
copies = tri[tri.duplicated(subset=cols, keep="first") & (taille <= 4)]
print(len(copies), "copies à supprimer")                                         
print(copies[["n_audit", "nom_commune_ban", "travaux_realises", "cout_travaux_eur"]].head(10))

# Afficher côte à côte les membres des petits groupes, y compris la ligne gardée.
apercu = tri.loc[taille.between(2, 4)].copy()
apercu["groupe"] = apercu.groupby(
    cols, observed=True, dropna=False, sort=False
).ngroup()

# 6. Suppression (l'ordre d'origine est conservé), puis renumérotation des lignes de 0 à n-1
df_audit = df_audit.drop(index=copies.index).reset_index(drop=True)
print("Dimensions :", df_audit.shape)                                                  

# 7. Lignes qui restent dans les gros groupes d'identiques (non supprimées)
restantes = df_audit.groupby(
    cols, observed=True, dropna=False, sort=False
)["n_audit"].transform("size").gt(1)
print("Lignes encore identiques à une autre :", restantes.sum())
                 

# ==============================================================
# PARTIE 3 — ANALYSE COLONNE PAR COLONNE
# 3.1  Identifiants et date
# ==============================================================

# 1. n_audit : "A" + 11 chiffres + 1 lettre ; id_etape : un identifiant de 36 caractères, unique pour chaque ligne
print("n_audit au bon format :", df_audit["n_audit"].str.fullmatch(r"A\d{11}[A-Z]").mean())   # attendu : 1.0
print("id_etape de 36 caractères :", (df_audit["id_etape"].str.len() == 36).mean())            # attendu : 1.0
print("id_etape tous différents ?", df_audit["id_etape"].is_unique)                            # attendu : True

# 2. Date : texte -> vraie date (format année-mois-jour) ; errors="coerce" met NaT si une date est illisible
df_audit["date_etablissement_audit"] = pd.to_datetime(df_audit["date_etablissement_audit"], format="%Y-%m-%d", errors="coerce")

# 3. Vérifications : type date, aucune date illisible, période couverte
print("Type :", df_audit["date_etablissement_audit"].dtype)                                    # attendu : datetime64
print("Dates illisibles :", df_audit["date_etablissement_audit"].isna().sum())                 # attendu : 0
print("Du", df_audit["date_etablissement_audit"].min(), "au", df_audit["date_etablissement_audit"].max())   

# ==============================================================
# 3.2  Travaux réalisés et categorie geste
# ==============================================================

# 1. travaux_realises : les 10 types de travaux, et les apostrophes sont-elles toutes du même type ?
print(df_audit["travaux_realises"].value_counts())
print("Apostrophe droite :", df_audit["travaux_realises"].str.contains("'", regex=False).sum())
print("Apostrophe typographique :", df_audit["travaux_realises"].str.contains("’", regex=False).sum())

# 2. Texte -> catégorie (le contenu ne change pas, le stockage est plus léger)
df_audit["travaux_realises"] = df_audit["travaux_realises"].astype("category")
print(df_audit["travaux_realises"].dtype, "|", df_audit["travaux_realises"].nunique(), "catégories")   # attendu : category | 10

# 3. categorie_scenario n'a que 2 valeurs : on la remplace par une colonne vrai/faux scenario_multi_id_etape
multi = df_audit["categorie_scenario"].str.contains("multi", regex=False)
print(pd.crosstab(df_audit["categorie_scenario"], multi))     # la correspondance doit être parfaite AVANT de supprimer l'ancienne
df_audit["scenario_multi_id_etape"] = multi
df_audit = df_audit.drop(columns=["categorie_scenario"])
print(df_audit["scenario_multi_id_etape"].value_counts())       # True = scénario en plusieurs étapes

# 4. mise en forme des categorie de travaux

df_audit["categorie_geste"] = np.select(
    [
        df_audit["categorie_geste"].str.contains("toiture", case=False, na=False),
        df_audit["categorie_geste"].str.contains("planchers bas", case=False, na=False),
        df_audit["categorie_geste"].str.contains("ventilation", case=False, na=False),
        df_audit["categorie_geste"].str.contains("chauffage", case=False, na=False),
        df_audit["categorie_geste"].str.contains("refroidissement", case=False, na=False),
        df_audit["categorie_geste"].str.contains("ECS", case=False, na=False),
        df_audit["categorie_geste"].str.contains("menuiseries", case=False, na=False),
        df_audit["categorie_geste"].str.contains("murs", case=False, na=False),
    ],
    [
        "Toiture",
        "Sol",
        "Ventilation",
        "Chauffage",
        "Refroidissement",
        "ECS",
        "Menuiseries extérieures",
        "Murs"
    ],
    default=None
)

pd.set_option("display.max_rows", None)

print(df_audit["categorie_geste"].value_counts(dropna=False))

# ==============================================================
# 3.3  Localisation : commune, code INSEE, zone climatique
#      (les préfixes "old" et les noms de communes ont été nettoyés en 2.1)
# ==============================================================

# 1. Les codes INSEE : 5 caractères pour tous (le zéro initial est conservé car la colonne est du texte)
print(df_audit["code_insee_ban"].str.len().value_counts(dropna=False))   # attendu : 5 pour tous, plus des vides (NaN)
print("Exemples de codes avec un zéro devant :", df_audit.loc[df_audit["code_insee_ban"].str.startswith("0", na=False), "code_insee_ban"].head(3).tolist())

# 2. Les vides : le code et le nom sont-ils vides sur les mêmes lignes ?
print("Code vide :", df_audit["code_insee_ban"].isna().sum(), "| nom vide :", df_audit["nom_commune_ban"].isna().sum())     # attendu : 500 | 500
print("Code vide mais nom présent :", (df_audit["code_insee_ban"].isna() & df_audit["nom_commune_ban"].notna()).sum())      # attendu : 0

# 3. Paris, Lyon, Marseille : le code INSEE désigne l'arrondissement ; on crée code_insee_commune = la commune entière
#    range(101, 121) donne 101, 102, ... 120 ; f"75{n}" colle "75" devant : "75101", "75102"...
paris = [f"75{n}" for n in range(101, 121)]
lyon = [f"69{n}" for n in range(381, 390)]
marseille = [f"13{n}" for n in range(201, 217)]

# 4. Dictionnaire : chaque code d'arrondissement pointe vers le code de sa commune entière
vers_commune = {**{code: "75056" for code in paris},
                **{code: "69123" for code in lyon},
                **{code: "13055" for code in marseille}}

# 5. map() remplace les codes d'arrondissements ; fillna() garde le code d'origine pour toutes les autres communes
df_audit["code_insee_commune"] = df_audit["code_insee_ban"].map(vers_commune).fillna(df_audit["code_insee_ban"])

# 6. Vérification : nombre de lignes dont le code a changé (on ignore les codes vides)
a_change = (df_audit["code_insee_commune"] != df_audit["code_insee_ban"]) & df_audit["code_insee_ban"].notna()
print("Lignes d'arrondissements regroupées :", a_change.sum())

# 7. zone_climatique : texte -> catégorie (8 zones)
df_audit["zone_climatique"] = df_audit["zone_climatique"].astype("category")
print(df_audit["zone_climatique"].dtype, "|", df_audit["zone_climatique"].nunique(), "zones")   # attendu : category | 8

# ==============================================================
# 3.4  Type de logement (maison / appartement / immeuble)
# ==============================================================

# 1. On le déduit des premiers mots de la méthode de DPE ("dpe maison individuelle", "dpe appartement ...", "dpe immeuble ...")
methode = df_audit["methode_application_dpe_avant"]
df_audit["type_logement"] = "autre"
for debut, nom in {"dpe maison": "maison", "dpe appartement": "appartement", "dpe immeuble": "immeuble"}.items():
    df_audit.loc[methode.str.startswith(debut), "type_logement"] = nom

# 2. Vérification : aucune ligne ne doit rester en "autre"
print(df_audit["type_logement"].value_counts())   # attendu : maison, appartement, immeuble, et autre = 0

# 3. Les colonnes d'immeuble sont-elles remplies surtout pour les immeubles ? (part de lignes renseignées par type)
print(df_audit["nb_appartement"].notna().groupby(df_audit["type_logement"]).mean().round(3))   # attendu : immeuble = 1.0

# 4. Texte -> catégorie
df_audit["type_logement"] = df_audit["type_logement"].astype("category")
print(df_audit["type_logement"].dtype)   # attendu : category

# ==============================================================
# 3.5  Hauteur sous plafond (les corrections et l'arrondi sont faits en 2.1, avant la comparaison des lignes)
# ==============================================================

# 1. Résumé de la colonne : minimum, quartiles, maximum
print(df_audit["hauteur_sous_plafond"].describe())

# 2. Hauteurs vides (les valeurs impossibles de 2.1 sont devenues vides) et hauteurs hors de 2 à 4 m (plausibles, gardées)
print("Hauteurs vides :", df_audit["hauteur_sous_plafond"].isna().sum())                                       
print("Hauteurs hors de 2 à 4 m :", ((df_audit["hauteur_sous_plafond"] < 2) | (df_audit["hauteur_sous_plafond"] > 4)).sum())   

# ==============================================================
# 3.6  Coût des travaux (cout_travaux_eur)
#      Cette étape vient AVANT les surfaces : elle utilise la surface d'origine
# ==============================================================


# 1. État de départ : coûts vides, coûts à 0 € et coûts inférieurs à 200 €
cout = df_audit["cout_travaux_eur"]
print("Coûts vides :", cout.isna().sum(), "| égaux à 0 :", (cout == 0).sum(), "| inférieurs à 200 € :", (cout < 200).sum())

# 2. Coût au m² (coût divisé par la surface du logement avant travaux ; les immeubles n'ont pas de surface : vide)
cout_m2 = df_audit["cout_travaux_eur"] / df_audit["surface_habitable_logement_avant"]

# 3. Deux règles, chacune donne True/False pour chaque ligne :
#    - sous 200 € : un chauffage à 1 € ou un mur isolé à 100 € n'a pas de sens (les 0 € sont inclus)
#    - au-dessus de 2000 €/m² : coût démesuré pour un logement (| veut dire "ou")
trop_bas = df_audit["cout_travaux_eur"] < 200
trop_haut_m2 = cout_m2 > 2000
print("Sous 500 € :", trop_bas.sum(), "| au-dessus de 2000 €/m² :", trop_haut_m2.sum())

# 4. mask() remplace par NaN les lignes où la condition est vraie ; les lignes sont conservées, seul le coût devient vide
df_audit["cout_travaux_eur"] = df_audit["cout_travaux_eur"].mask(trop_bas | trop_haut_m2)

# 5. Vérification : plus aucun coût sous 200 €, nombre de coûts vides et plus grand coût restant
print("Coûts vides après :", df_audit["cout_travaux_eur"].isna().sum())
print("Plus petit coût :", df_audit["cout_travaux_eur"].min(), "| plus grand coût :", df_audit["cout_travaux_eur"].max())

# 1. Surfaces avant et après travaux : valeurs renseignées
avant = df_audit["surface_habitable_logement_avant"]
apres = df_audit["surface_habitable_logement_apres"]

print("Surfaces renseignées avant :", avant.notna().sum(), "| après :", apres.notna().sum())

# 2. Drapeau d'incohérence : True si l'écart dépasse 15 %
ecart_pct = (apres - avant) / avant * 100
df_audit["surface_incoherente"] = ecart_pct.abs() > 15

print(df_audit["surface_incoherente"].value_counts(dropna=False))

# 3. Suppression des lignes où surface_incoherente == True
nb_incoherentes = df_audit["surface_incoherente"].sum()

df_audit = df_audit[df_audit["surface_incoherente"] == False].copy()

print("Lignes incohérentes supprimées :", nb_incoherentes)

# 4. Deux règles sur la surface "avant" :
#    moins de 9 m² ou plus de 1000 m²
trop_petite = df_audit["surface_habitable_logement_avant"] < 9
trop_grande = df_audit["surface_habitable_logement_avant"] > 1000

print("Trop petites :", trop_petite.sum(), "| trop grandes :", trop_grande.sum())

# 5. Mise à NaN des surfaces avant et après pour les mêmes lignes
df_audit["surface_habitable_logement_avant"] = df_audit["surface_habitable_logement_avant"].mask(
    trop_petite | trop_grande
)

df_audit["surface_habitable_logement_apres"] = df_audit["surface_habitable_logement_apres"].mask(
    trop_petite | trop_grande
)

# 6. Suppression de la colonne temporaire
df_audit = df_audit.drop(columns="surface_incoherente")

# 7. Vérification finale
print(
    "Renseignées avant :", df_audit["surface_habitable_logement_avant"].notna().sum(),
    "| après :", df_audit["surface_habitable_logement_apres"].notna().sum()
)

print(
    "Min :", df_audit["surface_habitable_logement_avant"].min(),
    "| Max :", df_audit["surface_habitable_logement_avant"].max()
)

# ==============================================================
# 3.8  Colonnes texte "avant / après" -> catégories
# ==============================================================

# 1. Trois paires de colonnes texte : méthode de DPE, type d'installation de chauffage, énergie de chauffage
paires_texte = [("methode_application_dpe_avant", "methode_application_dpe_apres"),
                ("type_installation_chauffage_n1_avant", "type_installation_chauffage_n1_apres"),
                ("type_energie_principale_chauffage_avant", "type_energie_principale_chauffage_apres")]

# 2. Pour chaque paire : UNE liste de catégories commune à "avant" et "après" (nécessaire pour les comparer entre elles)
for avant, apres in paires_texte:
    categories = sorted(set(df_audit[avant].dropna()) | set(df_audit[apres].dropna()))   # | réunit les valeurs des deux colonnes
    type_categorie = pd.CategoricalDtype(categories=categories)
    vides_avant = df_audit[[avant, apres]].isna().sum().sum()
    df_audit[avant] = df_audit[avant].astype(type_categorie)
    df_audit[apres] = df_audit[apres].astype(type_categorie)
    # Vérification : aucune valeur perdue dans la conversion (attendu : False), et nombre de catégories
    print(avant, "| catégories :", len(categories), "| valeurs perdues ?", df_audit[[avant, apres]].isna().sum().sum() != vides_avant)
    # attendu : 17 catégories pour la méthode, 4 pour le type d'installation, 12 pour l'énergie

# 3. Lignes où la méthode de DPE change entre avant et après (elle ne devrait presque jamais changer)
print("Méthode différente :", (df_audit["methode_application_dpe_avant"] != df_audit["methode_application_dpe_apres"]).sum())

# 4. Classes DPE : catégories ORDONNÉES de la meilleure (A) à la pire (G), les mêmes pour avant et après
type_dpe = pd.CategoricalDtype(categories=list("ABCDEFG"), ordered=True)
df_audit["classe_bilan_dpe_avant"] = df_audit["classe_bilan_dpe_avant"].astype(type_dpe)
df_audit["classe_bilan_dpe_apres"] = df_audit["classe_bilan_dpe_apres"].astype(type_dpe)

# 5. Vérifications : aucune classe perdue, effectifs par classe (sort=False garde l'ordre A à G), audits qui s'améliorent
print(df_audit[["classe_bilan_dpe_avant", "classe_bilan_dpe_apres"]].isna().sum())                  # attendu : 0 et 0
print(df_audit["classe_bilan_dpe_avant"].value_counts(sort=False))
print(df_audit["classe_bilan_dpe_apres"].value_counts(sort=False))
print("Lignes où la classe s'améliore :", (df_audit["classe_bilan_dpe_apres"] < df_audit["classe_bilan_dpe_avant"]).sum())

# ==============================================================
# 3.9  Indicateurs 0/1 -> vrai/faux
# ==============================================================

# 1. Les 8 indicateurs (4 "avant" + 4 "après")
indicateurs = ["protection_solaire_exterieure_avant", "logement_traversant_avant",
               "presence_brasseur_avant", "isolation_toiture_avant",
               "protection_solaire_exterieure_apres", "logement_traversant_apres",
               "presence_brasseur_apres", "isolation_toiture_apres"]

# 2. Vérification AVANT : 2 valeurs possibles et aucun vide pour chaque colonne
print(df_audit[indicateurs].nunique())      # attendu : 2 partout
print(df_audit[indicateurs].isna().sum())   # attendu : 0 partout

# 3. Conversion 0/1 -> False/True ; le nombre de 1 d'origine doit être égal au nombre de True
nb_un_avant = df_audit[indicateurs].sum()
df_audit[indicateurs] = df_audit[indicateurs].astype(bool)

# 4. Vérification APRÈS : type booléen et mêmes effectifs
print(df_audit[indicateurs].dtypes)
print("Mêmes effectifs ?", (df_audit[indicateurs].sum() == nb_un_avant).all())   # attendu : True

# 5. Taux de True pour chaque indicateur (en %)
#    .mean() sur des booléens = proportion de True (True = 1, False = 0)
taux_vrai = df_audit[indicateurs].mean() * 100
print(taux_vrai)   # vérification : une valeur entre 0 et 100 par indicateur

# 6. Taux de False = le complément à 100
taux_faux = 100 - taux_vrai

# On range tout dans un petit tableau pour lire facilement
bilan = pd.DataFrame({
    "% vrai": taux_vrai.round(1),   # .round(1) : 1 chiffre après la virgule
    "% faux": taux_faux.round(1)
})
print(bilan)   # vérification : le tableau doit avoir 8 lignes (une par indicateur)
print("Total vrai + faux = 100 ?", ((bilan["% vrai"] + bilan["% faux"]).round(1) == 100).all())   # attendu : True

# 7. Verdict : un indicateur est "peu utile" s'il est presque toujours vrai OU presque toujours faux
seuil = 5   # seuil en % : à ajuster selon ton avis (5 % = très déséquilibré)
peu_utile = (bilan["% vrai"] < seuil) | (bilan["% vrai"] > 100 - seuil)
#   (bilan["% vrai"] < seuil)       -> presque jamais vrai (moins de 5 %)
#   (bilan["% vrai"] > 100 - seuil) -> presque toujours vrai (plus de 95 %)
#   le symbole | veut dire "OU" (avec des colonnes, on n'écrit pas "or")

bilan["verdict"] = np.where(peu_utile, "peu utile", "à garder")
#   np.where(condition, si_vrai, si_faux) : choisit un texte ligne par ligne
print(bilan)   # vérification : la colonne "verdict" apparaît

# 8. Liste des indicateurs à examiner de plus près
a_examiner = bilan[bilan["verdict"] == "peu utile"].index.tolist()
print("Indicateurs peu utiles :", a_examiner)   # liste vide [] = tout est à garder

# ==============================================================
# 3.11  Suppression des indicateurs "presence_brasseur"
# ==============================================================

# 1. On nomme les colonnes à supprimer (une liste, pour pouvoir les réutiliser ensuite)
colonnes_a_supprimer = ["presence_brasseur_avant", "presence_brasseur_apres"]

# 2. Vérification AVANT : on note le nombre de colonnes du tableau
nb_colonnes_avant = df_audit.shape[1]   # shape = (lignes, colonnes) ; [1] = les colonnes
print("Colonnes avant :", nb_colonnes_avant)

# 3. Suppression
#    .drop(columns=...) ne modifie pas df_audit : il renvoie une copie sans ces colonnes.
#    On réécrit donc "df_audit = ..." pour garder le résultat.
df_audit = df_audit.drop(
    columns=colonnes_a_supprimer,
    errors="ignore"
)
# 4. Vérification APRÈS : il doit y avoir 2 colonnes de moins
print("Colonnes après :", df_audit.shape[1])                                  # attendu : nb_colonnes_avant - 2
print("Bien supprimées ?", not any(c in df_audit.columns for c in colonnes_a_supprimer))   # attendu : True

# 5. Mise à jour de la liste "indicateurs" (sinon les prochaines cellules plantent)
#    On garde seulement les noms qui ne sont pas dans la liste à supprimer.
indicateurs = [c for c in indicateurs if c not in colonnes_a_supprimer]
print(indicateurs)                                                      # attendu : 6 indicateurs
print("Nombre d'indicateurs :", len(indicateurs))                        # attendu : 6

# ==============================================================
# 3.11  Déperditions, coûts, consommation, émissions et économies
# ==============================================================

# 1. Émissions de GES après travaux égales à 0 : valeur suspecte (2 lignes seulement, chauffage électrique)
#    On les remplace par des valeurs vides ; les lignes sont conservées
print("Émissions égales à 0 avant :", (df_audit["emission_ges_5_usages_apres"] == 0).sum())
df_audit["emission_ges_5_usages_apres"] = df_audit["emission_ges_5_usages_apres"].mask(df_audit["emission_ges_5_usages_apres"] == 0)
print("Émissions égales à 0 après :", (df_audit["emission_ges_5_usages_apres"] == 0).sum())       # attendu : 0
print("Émissions vides :", df_audit["emission_ges_5_usages_apres"].isna().sum())

# 2. deperdition_enveloppe = somme des 6 éléments + renouvellement d'air ? (part des lignes avec moins de 1 % d'écart)
for etat in ["avant", "apres"]:
    six_elements = ["deperdition_mur_", "deperdition_plancher_haut_", "deperdition_plancher_bas_",
                    "deperdition_baie_vitree_", "deperdition_porte_", "deperdition_pont_thermique_"]
    somme_6 = df_audit[[nom + etat for nom in six_elements]].sum(axis=1)       # axis=1 : addition ligne par ligne
    somme_7 = somme_6 + df_audit["deperdition_renouvellement_air_" + etat]
    enveloppe = df_audit["deperdition_enveloppe_" + etat]
    pct_6 = round(((enveloppe - somme_6).abs() / enveloppe < 0.01).mean() * 100, 1)
    pct_7 = round(((enveloppe - somme_7).abs() / enveloppe < 0.01).mean() * 100, 1)
    print(etat, "| enveloppe = 6 éléments :", pct_6, "% | enveloppe = 6 éléments + renouvellement d'air :", pct_7, "%")   # attendu : 1.2 % puis 98.8 %

# 3. Chaque économie est-elle égale à "avant - après" ? (écart inférieur à 0.01 pour ignorer les arrondis)
paires_economies = {"economie_eur_an": ("cout_5_usages_avant", "cout_5_usages_apres"),
                    "economie_kwh_an": ("conso_5_usages_avant", "conso_5_usages_apres"),
                    "reduction_kgco2e_an": ("emission_ges_5_usages_avant", "emission_ges_5_usages_apres")}
for colonne, (avant, apres) in paires_economies.items():
    egal = ((df_audit[avant] - df_audit[apres]) - df_audit[colonne]).abs() < 0.01
    print(colonne, "= avant - après pour", round(egal.mean() * 100, 2), "% des lignes")   # attendu : environ 100 %

# ==============================================================
# 3.12  Ordre des colonnes
# ==============================================================

# 1. Les colonnes d'état, dans le même ordre pour "avant" et pour "après" (pour que les deux blocs se répondent)
etat = ["classe_bilan_dpe", "type_installation_chauffage_n1", "type_energie_principale_chauffage",
        "protection_solaire_exterieure", "logement_traversant", "isolation_toiture",
        "deperdition_mur", "deperdition_plancher_haut", "deperdition_plancher_bas", "deperdition_baie_vitree",
        "deperdition_porte", "deperdition_pont_thermique", "deperdition_renouvellement_air", "deperdition_enveloppe",
        "cout_5_usages", "conso_5_usages", "emission_ges_5_usages"]

# 2. L'ordre complet, groupe par groupe
ordre = (["n_audit", "id_etape", "date_etablissement_audit"]                                    # identification
         + ["travaux_realises", "categorie_geste", "origine_scenario",
            "appareil_prevu_simple", "technique_prevue", "technique_murs_toitures",
            "scenario_multi_id_etape"]                                                          # travaux
         + ["code_insee_ban", "nom_commune_ban", "zone_climatique"]                             # localisation
         + ["type_logement", "methode_application_dpe_avant", "methode_application_dpe_apres",  # logement
            "surface_habitable_logement_avant", "surface_habitable_logement_apres",
            "surface_habitable_immeuble_avant", "surface_habitable_immeuble_apres",
            "nb_appartement", "nb_niveau_logement", "nb_niveau_immeuble", "hauteur_sous_plafond"]
         + [c + "_avant" for c in etat]                                                         # état avant travaux
         + [c + "_apres" for c in etat]                                                         # état après travaux
         + ["economie_eur_an", "economie_kwh_an", "reduction_kgco2e_an", "cout_travaux_eur"]    # résultats
         + ["code_insee_commune"])                                                              # commune entière (Paris, Lyon, Marseille)

# 3. Vérification AVANT : l'ordre contient exactement les colonnes du tableau (aucune oubliée, aucune en trop)
print("Colonnes oubliées :", [c for c in df_audit.columns if c not in ordre])    # attendu : []
print("Colonnes inconnues :", [c for c in ordre if c not in df_audit.columns])   # attendu : []

# 4. On réordonne : df_audit[liste] renvoie les colonnes dans l'ordre de la liste
df_audit = df_audit[ordre]

# 5. Vérification APRÈS : dimensions inchangées
print("Dimensions :", df_audit.shape)   # attendu : (34223, 62)

# ==============================================================
# PARTIE 4 — ANALYSE LIGNE PAR LIGNE
# 4.1  Communes d'outre-mer (lignes retirées : elles fausseraient la carte de la France métropolitaine)
# ==============================================================

# 1. startswith(("97", "98")) vaut True si le code commence par 97 ou 98 ; na=False : un code vide compte comme False
outre_mer = df_audit["code_insee_ban"].str.startswith(("97", "98"), na=False)
print("Lignes d'outre-mer :", outre_mer.sum())   # attendu : 3
print(df_audit.loc[outre_mer, ["code_insee_ban", "nom_commune_ban", "zone_climatique", "type_logement"]])

# 2. On garde les lignes qui ne sont PAS outre-mer (~ inverse le filtre), puis on renumérote de 0 à n-1
df_audit = df_audit[~outre_mer].reset_index(drop=True)

# 3. Vérifications : dimensions et plus aucun code outre-mer
print("Dimensions :", df_audit.shape)   # attendu : (34220, 62)
print("Codes 97 ou 98 restants :", df_audit["code_insee_ban"].str.startswith(("97", "98"), na=False).sum())   # attendu : 0

# ==============================================================
# 4.3  Bilan final
# ==============================================================

# 1. Dimensions et types
print("Dimensions :", df_audit.shape)  # attendu : (34220, 64)
print(df_audit.dtypes.astype(str).value_counts())

# 2. Valeurs vides par colonne (seulement les colonnes qui en ont),
# de la plus vide à la moins vide
vides = df_audit.isna().sum()
print(vides[vides > 0].sort_values(ascending=False))

# 3. Doublons : il ne doit plus rester de copie dans les groupes de 2 à 4 lignes identiques
cols = [c for c in df_audit.columns if c not in ["id_etape", "n_audit"]]

taille = df_audit.groupby(
    cols,
    observed=True,
    dropna=False,
    sort=False
)["n_audit"].transform("size")

print(
    "Copies restantes (groupes de 2 à 4) :",
    (df_audit.duplicated(subset=cols, keep="first") & (taille <= 4)).sum()
)  # attendu : 0

# 4. Les noms de colonnes dans l'ordre
print(df_audit.columns.tolist())

# # NETTOYAGE DES DONNEES INSEE
#
# Le projet cherche à repérer les **zones à rénover en priorité** (passoires thermiques). Il faut croiser le DPE (étiquette énergétique des logements) avec le **niveau de vie** des habitants. La jointure se fera **commune par commune**, grâce au **code INSEE**. Ce notebook prépare le côté « revenus ».
#
# À partir du fichier INSEE Filosofi 2023 (1,1 million de lignes), il produit un tableau **d'une ligne par commune** : `code_insee`, `niveau_vie_median`, `taux_pauvrete`. À chaque filtre, un **journal** affiche combien de lignes sont retirées et pourquoi.
# | **Entrée** | `DS_FILOSOFI_CC_2023_data.csv` dans `DS_FILOSOFI_SAGE_LOG_TP_NIVVIE_2023_CSV_FR.zip`|
# | **Sortie** | `df_INSEE.csv` (34 768 communes) |
#
#
# 1. **Le fichier est au format « long »** : une ligne = un indicateur pour un territoire. Il faut le transformer en une ligne par commune.
# 2. **Au niveau commune, seuls 2 indicateurs sont remplis** : le niveau de vie médian et, partiellement, le taux de pauvreté. Les 25 autres sont vides pour toutes les communes.
# 3. **Environ 11 % des communes n'ont pas de niveau de vie publié.** On les **garde** avec une valeur vide plutôt que de les supprimer (voir la section 8).
#
# L'« entonnoir » de filtrage :
# | Étape | Lignes ou communes | Effet |
# |---|---|---|
# | Fichier source | 1 123 173 lignes | |
# | Filtre 1 : communes | 938 736 lignes | 184 437 lignes retirées (intercommunalités, départements, régions...) |
# | Filtre 2 : indicateurs | 69 536 lignes | 869 200 lignes retirées (25 indicateurs vides au niveau commune) |
# | Pivot | 30 794 communes | 3 974 communes sans aucune valeur disparaissent |
# | Retour des communes | 34 768 communes | elles reviennent avec une valeur vide |

# ==============================================================
# PARTIE 5 — CHARGEMENT DU FICHIER BRUT
# ==============================================================

'''`dtype={"GEO": str}` est =indispensable= : sans lui, pandas lirait le code `01008` comme le nombre `1008`, et tous les codes de l'Ain perdraient leur zéro. *=
La jointure avec le DPE échouerait ensuite. Les codes corses (`2A028`) restent aussi en texte.

| Colonne | Signification |
|---|---|
| `GEO` | Code du territoire. Pour une commune : =code INSEE sur 5 caractères= |
| `GEO_OBJECT` | Type de territoire (`COM` commune, `EPCI`, `DEP`, `REG`...) |
| `FILOSOFI_MEASURE` | L'indicateur mesuré (27 au total) |
| `UNIT_MEASURE` | Unité : `EUR_YR` euros par an, `PT` pourcentage, `NR` ratio |
| `OBS_VALUE` | =La valeur= (souvent vide, voir section 5) |
| `CONF_STATUS`, `OBS_STATUS` | Statuts de confidentialité et d'observation (voir section 5) |
| `UNIT_MULT`, `TIME_PERIOD` | Constants ici (0 et 2023) : sans intérêt |'''


# Chemin du ZIP sur Google Cloud Storage
zip_path = (
    "gs://bucket-projet-rncp-renov-2026/"
    "data/bronze/DS_FILOSOFI_CC_2023_CSV_FR.zip"
)

# Connexion à GCP
fs = gcsfs.GCSFileSystem()

# Ouverture du ZIP depuis GCP
with fs.open(zip_path, "rb") as fichier_gcp:

    contenu_zip = io.BytesIO(fichier_gcp.read())

    with zipfile.ZipFile(contenu_zip, "r") as zip_ref:

        # Sélection explicite du CSV DATA uniquement
        fichier_data = next(
            f for f in zip_ref.namelist()
            if f.endswith("DS_FILOSOFI_CC_2023_data.csv")
        )

        print("Fichier importé :", fichier_data)

        # Lecture du CSV DATA
        with zip_ref.open(fichier_data) as fichier:
            df_insee = pd.read_csv(
                fichier,
                sep=";",
                dtype={"GEO": str}
            )

# ==============================================================
# VÉRIFICATIONS
# ==============================================================

print("Dimensions du dataframe :", df_insee.shape)
print("Colonnes :", df_insee.columns.tolist())
print(df_insee.head(3).to_string())

print(df_insee.columns.tolist())
display(df_insee.head(10))

# ==============================================================
# PARTIE 6 — QUELS TERRITOIRES ET QUELS INDICATEURS ?
# ==============================================================

'''Le fichier mélange communes (`COM`), intercommunalités (`EPCI`), départements (`DEP`), régions (`REG`), aires d'attraction, etc. 
Il contient 27 indicateurs de revenus. On regarde ce qui existe avant de filtrer : 34 768 communes distinctes.'''

# 1. Nombre de lignes par type de territoire (COM = commune, EPCI = intercommunalité, DEP = département...)
print(df_insee["GEO_OBJECT"].value_counts())

# 2. Nombre de territoires DISTINCTS par type (une même commune apparaît sur plusieurs lignes, une par indicateur)
print(df_insee.groupby("GEO_OBJECT")["GEO"].nunique())

# 3. Les indicateurs disponibles (FILOSOFI_MEASURE) avec leur unité
print(df_insee[["FILOSOFI_MEASURE", "UNIT_MEASURE"]].drop_duplicates().sort_values("FILOSOFI_MEASURE").to_string())

# ==============================================================
# PARTIE 7 — FILTRE 1 : GARDER LES COMMUNES
# ==============================================================

'''Le DPE sera rapproché commune par commune : on ne garde que les lignes `COM`. 
Le masque (`True`/`False`) sert à garder, et son inverse (`~`) permet de voir ce qu'on retire.'''

# Condition : True si la ligne concerne une commune, False sinon
masque_com = df_insee["GEO_OBJECT"] == "COM"

# Lignes gardées : celles où la condition est True (.copy() évite un avertissement plus tard)
df_com = df_insee[masque_com].copy()

# Lignes retirées : celles où la condition est False (~ signifie « pas »)
retirees = df_insee[~masque_com]

# Journal : bilan du filtre
# Journal : suivi des transformation
def journal(etape, avant, apres, raison):
    ecart = apres - avant
    mot = "ajoutées" if ecart > 0 else "retirées"
    print(f"[{etape}] {avant:>9,} -> {apres:>9,} | {mot} : {abs(ecart):>9,} | {raison}")


journal("1 communes", len(df_insee), len(df_com), "territoires qui ne sont pas des communes")

# Vérification : ce qui a été retiré, par type de territoire
print(retirees["GEO_OBJECT"].value_counts())

# Vérification : attendu 938736 lignes gardées
print(df_com.shape[0])

# ==============================================================
# PARTIE 8 — FILTRE 2 : GARDER LES INDICATEURS UTILES
# ==============================================================

'''Parmi les 27 indicateurs, 25 sont vides pour toutes les communes (déciles, quartiles, parts de revenus...) : 
l'INSEE ne les publie que pour des territoires plus grands. La cellule ci-dessous le prouve avant de les retirer.

On garde :
- `MED_SL` : niveau de vie médian en euros par an (indicateur principal) ;
- `PR_MD60` : taux de pauvreté en % (renseigné pour peu de communes).'''

# Les 2 indicateurs qu'on garde : niveau de vie médian (EUR/an) et taux de pauvreté (%)
INDICATEURS = ["MED_SL", "PR_MD60"]

# Masque : True si l'indicateur de la ligne est dans la liste
masque_ind = df_com["FILOSOFI_MEASURE"].isin(INDICATEURS)

df_ind = df_com[masque_ind].copy()     # lignes gardées
retirees = df_com[~masque_ind]         # lignes retirées

# Journal : bilan du filtre
journal("2 indicateurs", len(df_com), len(df_ind), "indicateurs non gardés")

# Preuve : combien de valeurs renseignées dans les indicateurs retirés ?
# notna() donne True si la valeur existe ; sum() compte les True
renseignees = retirees.groupby("FILOSOFI_MEASURE")["OBS_VALUE"].apply(lambda s: s.notna().sum())
print("Valeurs renseignées dans les indicateurs retirés :", renseignees.sum())
print(renseignees.sort_values(ascending=False).head(5))

# ==============================================================
# PARTIE 9 — COMPRENDRE LES VALEURS VIDES
# ==============================================================

'''Ici on ne supprime rien : on cherche pourquoi des valeurs manquent. On compte d'abord les valeurs renseignées par indicateur.'''

# True si la valeur est absente (NaN)
vides = df_ind["OBS_VALUE"].isna()

# Nombre de valeurs renseignées et de lignes totales, par indicateur
bilan = df_ind.groupby("FILOSOFI_MEASURE")["OBS_VALUE"].agg(
    lignes="size",                          # nombre de lignes (une par commune)
    renseignees=lambda s: s.notna().sum(),  # nombre de valeurs présentes
)
bilan["vides"] = bilan["lignes"] - bilan["renseignees"]
print(bilan)

# Quelques exemples de lignes SANS valeur : le code INSEE est dans la colonne GEO
print(df_ind[vides].head(5).to_string())

# Les codes INSEE ont-ils bien 5 caractères ?
print(df_ind["GEO"].str.len().value_counts())

# ==============================================================
# 9.1  Quelle est la cause ?
# ==============================================================

'''On croise l'état de la valeur (vide ou renseignée) avec les deux colonnes de statut, pour `MED_SL`.'''

# Colonne temporaire : "vide" si la valeur manque, "renseignée" sinon
df_ind["etat_valeur"] = df_ind["OBS_VALUE"].isna().map({True: "vide", False: "renseignée"})

# Tableau croisé : lignes = statut de confidentialité, colonnes = valeur vide ou non (pour MED_SL seulement)
med = df_ind[df_ind["FILOSOFI_MEASURE"] == "MED_SL"]
print(pd.crosstab(med["CONF_STATUS"], med["etat_valeur"]))

# Même chose avec le statut d'observation
print(pd.crosstab(med["OBS_STATUS"], med["etat_valeur"]))

"""| Cause | Communes | Interprétation |
|---|---|---|
| `CONF_STATUS = C` | 3 960 | toujours vide : valeur confidentielle (secret statistique, probablement des communes à très peu de ménages) |
| `OBS_STATUS = O` avec `CONF_STATUS = F` | 14 | vide sans être confidentiel : valeur manquante |

Les 30 794 valeurs renseignées ont toutes `CONF_STATUS = F` et `OBS_STATUS = A`. Ces interprétations des codes viennent du standard SDMX utilisé par l'INSEE : à confirmer dans la documentation du fichier."""

# ==============================================================
# 9.2 Les 14 communes « manquantes » sans confidentialité
# ==============================================================

# Communes dont MED_SL est vide MAIS non confidentiel (statut F, observation O)
cas_particuliers = med[(med["OBS_VALUE"].isna()) & (med["CONF_STATUS"] == "F")]

# Vérification : attendu 14 communes
print(len(cas_particuliers))
print(cas_particuliers[["GEO", "CONF_STATUS", "OBS_STATUS"]].sort_values("GEO").to_string())

# Le département (2 premiers caractères du code) : sont-elles regroupées quelque part ?
print(cas_particuliers["GEO"].str[:2].value_counts())

"""Six de ces communes sont en Meuse (55 
D'après ces codes, ce sont probablement les villages détruits en 1916 près de Verdun et jamais reconstruits, qui n'ont pas d'habitants : à vérifier avec les noms du référentiel INSEE (COG)
Sans habitants, il n'y a pas de logements, donc pas de DPE à rapprocher.
"""

# ==============================================================
# PARTIE 10 — PASSAGE A UNE LIGNE PAR PIVOT
# ==============================================================

'''Une commune occupe pour l'instant deux lignes (une par indicateur). `pivot_table` met chaque indicateur dans sa colonne.
Piège : par défaut, `pivot_table` supprime les communes dont toutes les valeurs sont vides. Le journal rend cette perte visible.'''

# Nombre de communes avant le pivot
avant = df_ind["GEO"].nunique()

# Pivot : une ligne par commune (index=GEO), une colonne par indicateur (columns=FILOSOFI_MEASURE)
revenus = df_ind.pivot_table(index="GEO", columns="FILOSOFI_MEASURE", values="OBS_VALUE").reset_index()

# Journal : combien de communes restent ?
journal("3 pivot", avant, len(revenus), "communes sans aucune valeur, supprimées par pivot_table")

# Lesquelles ont disparu ? (présentes avant, absentes après)
perdues = sorted(set(df_ind["GEO"]) - set(revenus["GEO"]))
print(len(perdues), "communes perdues ; exemples :", perdues[:10])

# Vérification : forme et début du tableau
print(revenus.shape)
print(revenus.head(3))

# ==============================================================
# PARTIE 11 — REMETTRE LES COMMUNES PERDUES
# ==============================================================

'''On repart de la liste de toutes les communes et on y rattache les revenus (`merge` avec `how="left"` : on garde toutes les communes de gauche, avec une valeur vide quand il n'y a pas de revenu). 
Le code INSEE (`GEO`) devient `code_insee` : c'est la clé de jointure avec le DPE.'''

# 1. Liste de TOUTES les communes du fichier (une ligne par code INSEE)
toutes = pd.DataFrame({"GEO": df_com["GEO"].unique()})

# 2. On rattache les revenus : how="left" garde toutes les communes de "toutes", avec NaN si pas de revenu
revenus = toutes.merge(revenus, on="GEO", how="left")

# 3. Noms de colonnes lisibles ; GEO devient code_insee, la future clé de jointure
revenus = revenus.rename(columns={"GEO": "code_insee", "MED_SL": "niveau_vie_median", "PR_MD60": "taux_pauvrete"})

# Journal : les communes reviennent
journal("4 retour", len(revenus) - len(perdues), len(revenus), "communes remises avec valeurs vides")

# Vérifications
print(revenus.shape)                                          # attendu : (34768, 3)
print(revenus["code_insee"].is_unique)                        # attendu : True (une ligne par commune)
print(revenus["code_insee"].str.len().value_counts())         # attendu : 34768 codes de 5 caractères
print(revenus.isna().sum())                                   # attendu : niveau_vie_median 3974 vides ; taux_pauvrete 29526

# ==============================================================
# PARTIE 12 — POURQUOI GARDER LES VALEURS VIDES ?
# ==============================================================

#
# 1. **On ne peut pas inventer un revenu.** Une commune sans valeur n'a ni 0 € ni une moyenne : l'INSEE ne publie pas l'information. Un vide dit honnêtement « inconnu ».
# 2. **La jointure avec le DPE reste contrôlable.** En gardant la commune, on sait qu'elle existe et que seul son revenu manque ; si on la supprime, on ne distingue plus « revenu masqué » et « code erroné ».
# 3. **La décision se prend après, et elle est visible.** On pourra exclure ces communes, leur donner la valeur de leur intercommunalité (EPCI), ou les traiter à part (par exemple `revenus.dropna(subset=["niveau_vie_median"])` avec un journal).
# 4. **Elles ne sont pas réparties au hasard** (voir plus bas) : les retirer sans le dire fausserait le ciblage.
#
# **En pratique** : `mean()`, `describe()` et `quantile()` ignorent les vides, donc les statistiques portent sur les communes renseignées. Penser à regarder combien de communes manquent dans chaque zone.

# ==============================================================
# PARTIE 13 — ANALYSE DU TABLEAU FINAL
# 13.1  Distribution des revenus
# ==============================================================

# 1. Statistiques descriptives (min, quartiles, max) ; les valeurs vides sont ignorées
print(revenus[["niveau_vie_median", "taux_pauvrete"]].describe().round(1))

# 2. Répartition du niveau de vie : 1 %, 5 %, 10 %... des communes sont en dessous de ces valeurs
print(revenus["niveau_vie_median"].quantile([0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99]).round(0))

# 3. Les extrêmes : les 8 communes les plus modestes et les 8 plus aisées
print(revenus.nsmallest(8, "niveau_vie_median"))
print(revenus.nlargest(8, "niveau_vie_median"))

'''Lecture :La moitié des communes est entre 24 090 et 27 830 € (médiane 25 780 €) : les revenus sont resserrés, et les écarts se jouent surtout dans les extrêmes. 
Les extrêmes sont souvent de petites communes (le taux de pauvreté y est vide) : à manipuler avec prudence, et à regrouper par zones plus larges ou à pondérer par le nombre de logements.'''

# ==============================================================
# 13.2  Où sont les communes sans revenu ?
# ==============================================================

# Département déduit du code INSEE : 2 premiers caractères (33, 2A, 2B...), 3 pour l'outre-mer (971, 974...)
revenus["dep"] = revenus["code_insee"].str[:2]
revenus.loc[revenus["code_insee"].str.startswith("97"), "dep"] = revenus["code_insee"].str[:3]

# Par département : nombre de communes et nombre sans niveau de vie
manq = revenus.groupby("dep").agg(
    nb_communes=("code_insee", "size"),                              # toutes les communes du département
    nb_manquants=("niveau_vie_median", lambda s: s.isna().sum()),    # celles sans revenu
)
manq["pct_manquants"] = (100 * manq["nb_manquants"] / manq["nb_communes"]).round(1)

# Vérifications : attendu 97 départements
print(manq.shape[0], "départements")
print(manq.sort_values("pct_manquants", ascending=False).head(8))   # les plus touchés
print(manq["nb_manquants"].sum())                                    # attendu : 3974

# Lien entre niveau de vie et taux de pauvreté (attendu : environ -0,72)
print(revenus[["niveau_vie_median", "taux_pauvrete"]].corr().round(2))

'''Lecture : Les manquants se concentrent dans des départements ruraux et peu denses : la Corse (plus de la moitié des communes), la Haute-Marne, les Hautes-Pyrénées, l'Ariège, la Meuse. Ce sont des zones où l'on trouve souvent des logements anciens : les exclure reviendrait à les sous-représenter dans le ciblage. 
La corrélation (-0,72) ne porte que sur les 5 242 communes qui ont les deux indicateurs.'''

# # JOINTURE DES DEUX BDD

# ==============================================================
# PARTIE 14 — JOINTURE DES BDD AUDIT ET INSEE (REVENUS) 
# ==============================================================

revenus = revenus.rename(columns={"code_insee": "code_insee_ban"})

df = pd.merge(
    df_audit,
    revenus[["code_insee_ban", "niveau_vie_median", "taux_pauvrete"]],
    on="code_insee_ban",
    how="left"
)

# Suppression explicite de la colonne code_insee_commune
df = df.drop(columns=["code_insee_commune"], errors="ignore")

print(f"Niveau de vie médian : {df['niveau_vie_median'].isna().mean() * 100:.2f}% de valeurs manquantes")
print(f"Taux de pauvreté : {df['taux_pauvrete'].isna().mean() * 100:.2f}% de valeurs manquantes")

df.head()

# # EXPORTS

# ==============================================================
# PARTIE 15 — EXPORT DU DATASET COMPLET NETTOYE EN CSV ET PARQUET DANS DATA/SILVER
# ==============================================================

# 1. Connexion à GCP
fs = gcsfs.GCSFileSystem()

# 2. Chemins des fichiers de destination dans GCP
chemin_gcp_parquet = (
    "gs://bucket-projet-rncp-renov-2026/data/silver/"
    "df_Audit_INSEE_complet.parquet"
)

# 3. On note la taille du tableau avant l'export
print("Avant export :", df.shape)

# ==============================================================
# EXPORT PARQUET DIRECTEMENT DANS GCP
# ==============================================================

with fs.open(chemin_gcp_parquet, "wb") as fichier:
    df.to_parquet(
        fichier,
        index=False
    )

# ==============================================================
# VERIFICATION DE LA PRESENCE DES FICHIERS DANS GCP
# ==============================================================

print("Parquet présent dans GCP :", fs.exists(chemin_gcp_parquet))

# ==============================================================
# AFFICHAGE DES CHEMINS GCP
# ==============================================================

print("Parquet enregistré dans GCP :", chemin_gcp_parquet)
