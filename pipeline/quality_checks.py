"""
Contrôles de qualité du dataset Silver avant son chargement dans MotherDuck
et son utilisation dans les analyses / modèles ML.

Le schéma contrôlé reprend les colonnes communiquées dans transform.py :
identifiants, dates, catégories, entiers et flottants.

Le script :
- vérifie la présence des colonnes attendues ;
- contrôle les identifiants, dates et types de données ;
- vérifie certaines règles métier ;
- mesure les valeurs manquantes ;
- détecte les valeurs atypiques avec la règle des 3 IQR ;
- compare les dimensions et tailles des fichiers Bronze et Silver ;
- écrit un rapport JSON.

Code de sortie :
    0 : aucun contrôle bloquant en échec
    1 : au moins un contrôle bloquant en échec

Usage :
    python pipeline/quality_checks.py
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import gcsfs
import numpy as np
import pandas as pd
import pyarrow.parquet as pq


BRONZE_PATH = (
    "bucket-projet-rncp-renov-2026/data/bronze/"
    "df_Audit_extrait.parquet"
)
SILVER_PATH = (
    "bucket-projet-rncp-renov-2026/data/silver/"
    "df_Audit_INSEE_complet.parquet"
)
REPORT_PATH = Path("data/quality/quality_report.json")


# -------------------------------------------------------------------
# 1. SCHÉMA ATTENDU : reprendre les noms exacts de transform.py
# -------------------------------------------------------------------

IDENTIFIER_COLUMNS = [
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
    "technique_murs_toitures",
]

DATE_COLUMNS = [
    "date_etablissement_audit",
]

CATEGORICAL_COLUMNS = [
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

INTEGER_COLUMNS = [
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
    "isolation_toiture_apres",
]

FLOAT_COLUMNS = [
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
    "cout_travaux_eur",
]

ALL_EXPECTED_COLUMNS = (
    IDENTIFIER_COLUMNS
    + DATE_COLUMNS
    + CATEGORICAL_COLUMNS
    + INTEGER_COLUMNS
    + FLOAT_COLUMNS
)

NUMERIC_COLUMNS = INTEGER_COLUMNS + FLOAT_COLUMNS

# Champs dont l'absence de valeur est généralement plus problématique.
# Les autres valeurs manquantes sont recensées dans le rapport, sans blocage
# systématique : certaines peuvent être légitimes selon l'audit / le scénario.
IDENTIFIER_COLUMNS_REQUIRED_VALUE = [
    "n_audit",
    "id_etape",
]

# Variables pour lesquelles une valeur négative n'a pas de sens dans le périmètre
# retenu. Les économies / réductions ne sont volontairement pas incluses :
# elles peuvent être négatives si la situation après travaux est moins favorable.
NON_NEGATIVE_COLUMNS = [
    *[c for c in FLOAT_COLUMNS if c.startswith("deperdition_")],
    "surface_habitable_logement_avant",
    "surface_habitable_immeuble_avant",
    "surface_habitable_logement_apres",
    "surface_habitable_immeuble_apres",
    "cout_5_usages_avant",
    "cout_5_usages_apres",
    "conso_5_usages_avant",
    "conso_5_usages_apres",
    "emission_ges_5_usages_avant",
    "emission_ges_5_usages_apres",
    "cout_travaux_eur",
]

# Variables soumises à une détection d'anomalies par la règle des 3 IQR.
ANOMALY_COLUMNS = [
    *FLOAT_COLUMNS,
]


# -------------------------------------------------------------------
# 2. OUTILS
# -------------------------------------------------------------------

def get_parquet_metadata(fs, path: str) -> dict:
    """Récupère les dimensions Parquet et la taille de l'objet dans GCS."""
    with fs.open(path, "rb") as source:
        parquet = pq.ParquetFile(source)
        metadata = parquet.metadata
        column_count = len(parquet.schema_arrow.names)

    info = fs.info(path)
    size_bytes = int(info.get("size", 0))

    return {
        "lignes": int(metadata.num_rows),
        "colonnes": int(column_count),
        "taille_octets": size_bytes,
        "taille_mo": round(size_bytes / (1024 ** 2), 3),
        "taille_go": round(size_bytes / (1024 ** 3), 6),
    }


def build_volume_comparison(before, after):
    """Construit les indicateurs comparatifs Bronze / Silver."""
    if before is None or after is None:
        return {
            "bronze": before,
            "silver": after,
            "differences": None,
        }

    return {
        "bronze": before,
        "silver": after,
        "differences": {
            "lignes": after["lignes"] - before["lignes"],
            "colonnes": after["colonnes"] - before["colonnes"],
            "taille_octets": after["taille_octets"] - before["taille_octets"],
            "taille_mo": round(after["taille_mo"] - before["taille_mo"], 3),
            "taille_go": round(after["taille_go"] - before["taille_go"], 6),
        },
    }


def save_report(
    checks,
    errors,
    warnings,
    df=None,
    dimensions_avant=None,
    dimensions_apres=None,
    missingness=None,
    anomalies=None,
):
    """Écrit le rapport JSON, y compris en cas d'échec bloquant."""
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "before": f"gs://{BRONZE_PATH}",
            "after": f"gs://{SILVER_PATH}",
        },
        "volume_comparison": build_volume_comparison(
            dimensions_avant, dimensions_apres
        ),
        "rows": None if df is None else int(len(df)),
        "columns": None if df is None else int(len(df.columns)),
        "status": "failed" if errors else "passed",
        "summary": {
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "missingness_percent": missingness or {},
        "anomalies": anomalies or {},
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Rapport Data Quality écrit : {REPORT_PATH}", flush=True)
    print(
        f"Bilan : {len(errors)} erreur(s), {len(warnings)} avertissement(s)",
        flush=True,
    )
    return 1 if errors else 0


# -------------------------------------------------------------------
# 3. CONTRÔLES
# -------------------------------------------------------------------

def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[dict] = []
    missingness: dict = {}
    anomalies: dict = {}

    def record(
        name: str,
        passed: bool,
        details: str,
        severity: str = "error",
    ) -> None:
        status = (
            "passed" if passed
            else ("warning" if severity == "warning" else "failed")
        )
        checks.append({
            "name": name,
            "status": status,
            "details": details,
        })

        if not passed:
            message = f"{name}: {details}"
            if severity == "warning":
                warnings.append(message)
            else:
                errors.append(message)

        label = "OK" if passed else (
            "AVERTISSEMENT" if severity == "warning" else "ERREUR"
        )
        print(f"[{label}] {name} — {details}", flush=True)

    print("=== CONTRÔLES DATA QUALITY — DATASET SILVER ===", flush=True)

    dimensions_avant = None
    dimensions_apres = None
    df = None

    # Lecture des fichiers Bronze et Silver dans GCS.
    try:
        fs = gcsfs.GCSFileSystem()

        bronze_exists = fs.exists(BRONZE_PATH)
        record("Présence du fichier Bronze", bronze_exists, BRONZE_PATH)
        if not bronze_exists:
            raise FileNotFoundError(f"Fichier Bronze introuvable : {BRONZE_PATH}")

        dimensions_avant = get_parquet_metadata(fs, BRONZE_PATH)
        record(
            "Dimensions et taille Bronze",
            True,
            f"{dimensions_avant['lignes']:,} lignes, "
            f"{dimensions_avant['colonnes']} colonnes, "
            f"{dimensions_avant['taille_mo']:.3f} Mo",
        )

        silver_exists = fs.exists(SILVER_PATH)
        record("Présence du fichier Silver", silver_exists, SILVER_PATH)
        if not silver_exists:
            raise FileNotFoundError(f"Fichier Silver introuvable : {SILVER_PATH}")

        dimensions_apres = get_parquet_metadata(fs, SILVER_PATH)
        with fs.open(SILVER_PATH, "rb") as source:
            df = pd.read_parquet(source, engine="pyarrow")

        record(
            "Dimensions et taille Silver",
            True,
            f"{dimensions_apres['lignes']:,} lignes, "
            f"{dimensions_apres['colonnes']} colonnes, "
            f"{dimensions_apres['taille_mo']:.3f} Mo",
        )

    except Exception as exc:
        record(
            "Lecture ou mesure Bronze/Silver",
            False,
            f"{type(exc).__name__}: {exc}",
        )
        return save_report(
            checks, errors, warnings, df,
            dimensions_avant, dimensions_apres,
        )

    record(
        "Dataset non vide",
        not df.empty,
        f"{len(df):,} lignes et {len(df.columns)} colonnes",
    )
    record(
        "Noms de colonnes uniques",
        df.columns.is_unique,
        "Aucun nom dupliqué"
        if df.columns.is_unique
        else "Des noms de colonnes sont dupliqués",
    )

    # Vérification du schéma : les noms attendus proviennent des listes fournies.
    missing_columns = sorted(set(ALL_EXPECTED_COLUMNS) - set(df.columns))
    unexpected_columns = sorted(set(df.columns) - set(ALL_EXPECTED_COLUMNS))

    record(
        "Présence des colonnes attendues",
        not missing_columns,
        "Toutes les colonnes attendues sont présentes"
        if not missing_columns
        else f"Colonnes absentes : {missing_columns}",
    )
    record(
        "Colonnes non répertoriées",
        not unexpected_columns,
        "Aucune colonne supplémentaire"
        if not unexpected_columns
        else f"Colonnes présentes dans Silver mais non listées : {unexpected_columns}",
        severity="warning",
    )

    if df.empty or missing_columns:
        if df.empty:
            record("Contrôles métier", False, "Le dataset est vide")
        return save_report(
            checks, errors, warnings, df,
            dimensions_avant, dimensions_apres,
        )

    # Identifiants : id_etape doit être un UUID unique.
    id_etape = df["id_etape"].astype("string")
    id_format_ok = id_etape.notna() & id_etape.str.fullmatch(
        r"[0-9a-fA-F-]{36}", na=False
    )
    uuid_ok = id_format_ok.copy()

    for idx in df.index[id_format_ok]:
        try:
            UUID(str(id_etape.loc[idx]))
        except (ValueError, AttributeError, TypeError):
            uuid_ok.loc[idx] = False

    record(
        "Format UUID de id_etape",
        bool(uuid_ok.all()),
        f"{int((~uuid_ok).sum())} identifiant(s) absent(s) ou invalide(s)",
    )

    duplicate_count = int(id_etape.duplicated(keep=False).sum())
    record(
        "Unicité de id_etape",
        duplicate_count == 0,
        f"{duplicate_count} ligne(s) concernée(s) par un doublon",
    )

    n_audit = df["n_audit"].astype("string")
    n_audit_ok = n_audit.notna() & n_audit.str.fullmatch(
        r"A\d{11}[A-Z]", na=False
    )
    record(
        "Format de n_audit",
        bool(n_audit_ok.all()),
        f"{int((~n_audit_ok).sum())} valeur(s) absente(s) ou hors format",
    )

    # Contrôle des codes INSEE renseignés avant et après.
    for col in ["code_insee_ban_avant", "code_insee_ban_apres"]:
        codes = df[col].astype("string").str.strip()
        present = codes.notna() & codes.ne("")
        valid = codes[present].str.fullmatch(
            r"(?:\d{3}|\d{5}|2[AB]\d{3})", na=False
        )
        record(
            f"Format des codes INSEE — {col}",
            bool(valid.all()),
            f"{int((~valid).sum())} code(s) renseigné(s) au format inattendu",
        )

    # Contrôle de la date d'audit.
    dates = pd.to_datetime(df["date_etablissement_audit"], errors="coerce")
    record(
        "Dates d'audit valides",
        bool(dates.notna().all()),
        f"{int(dates.isna().sum())} date(s) absente(s) ou illisible(s)",
    )

    # Contrôle des types numériques : les colonnes entières et flottantes
    # doivent contenir des valeurs convertibles lorsqu'elles sont renseignées.
    for col in NUMERIC_COLUMNS:
        values = pd.to_numeric(df[col], errors="coerce")
        invalid = df[col].notna() & values.isna()
        non_finite = values.notna() & ~np.isfinite(values)
        count = int((invalid | non_finite).sum())

        record(
            f"Type numérique — {col}",
            count == 0,
            f"{count} valeur(s) non numérique(s) ou non finie(s)",
        )

    # Contrôle des colonnes catégorielles : valeurs renseignées non vides.
    for col in CATEGORICAL_COLUMNS:
        values = df[col].astype("string")
        empty_values = values.notna() & values.str.strip().eq("")
        record(
            f"Valeurs catégorielles — {col}",
            not empty_values.any(),
            f"{int(empty_values.sum())} chaîne(s) vide(s)",
            severity="warning",
        )

    # Les champs identifiants principaux ne doivent pas être manquants.
    for col in IDENTIFIER_COLUMNS_REQUIRED_VALUE:
        missing_count = int(df[col].isna().sum())
        record(
            f"Complétude obligatoire — {col}",
            missing_count == 0,
            f"{missing_count} valeur(s) manquante(s)",
        )

    # Règles métier : les surfaces doivent être strictement positives.
    for col in [
        "surface_habitable_logement_avant",
        "surface_habitable_immeuble_avant",
        "surface_habitable_logement_apres",
        "surface_habitable_immeuble_apres",
    ]:
        values = pd.to_numeric(df[col], errors="coerce")
        invalid = values.notna() & (values <= 0)
        record(
            f"Surface positive — {col}",
            not invalid.any(),
            f"{int(invalid.sum())} valeur(s) nulle(s) ou négative(s)",
        )

    # Les hauteurs sous plafond ont été encadrées dans transform.py
    # entre 1,5 m et 6 m ; on contrôle cette plage sur les valeurs renseignées.
    for col in ["hauteur_sous_plafond_avant", "hauteur_sous_plafond_apres"]:
        values = pd.to_numeric(df[col], errors="coerce")
        invalid = values.notna() & ~values.between(1.5, 6.0)
        record(
            f"Plage de hauteur sous plafond — {col}",
            not invalid.any(),
            f"{int(invalid.sum())} valeur(s) hors de l'intervalle 1,5–6 m",
        )

    # Les indicateurs binaires doivent être 0 ou 1 lorsqu'ils sont renseignés.
    binary_columns = [
        "protection_solaire_exterieure_avant",
        "logement_traversant_avant",
        "presence_brasseur_avant",
        "isolation_toiture_avant",
        "protection_solaire_exterieure_apres",
        "logement_traversant_apres",
        "presence_brasseur_apres",
        "isolation_toiture_apres",
    ]
    for col in binary_columns:
        values = pd.to_numeric(df[col], errors="coerce")
        invalid = values.notna() & ~values.isin([0, 1])
        record(
            f"Valeurs binaires — {col}",
            not invalid.any(),
            f"{int(invalid.sum())} valeur(s) différente(s) de 0 ou 1",
        )

    # Les classes DPE renseignées doivent appartenir à A, B, C, D, E, F ou G.
    for col in ["classe_bilan_dpe_avant", "classe_bilan_dpe_apres"]:
        values = df[col].astype("string").str.strip().str.upper()
        present = values.notna() & values.ne("")
        invalid = present & ~values.isin(list("ABCDEFG"))
        record(
            f"Classes DPE — {col}",
            not invalid.any(),
            f"{int(invalid.sum())} classe(s) hors de A à G",
        )

    # Contrôle de non-négativité pour les variables physiques et les coûts /
    # consommations. Les gains et réductions ne sont pas forcés à être positifs.
    for col in NON_NEGATIVE_COLUMNS:
        values = pd.to_numeric(df[col], errors="coerce")
        invalid = values.notna() & (values < 0)
        record(
            f"Valeurs non négatives — {col}",
            not invalid.any(),
            f"{int(invalid.sum())} valeur(s) négative(s)",
        )

    # Taux de valeurs manquantes pour toutes les colonnes.
    # C'est un indicateur de suivi, pas un échec automatique.
    for col in ALL_EXPECTED_COLUMNS:
        rate = float(df[col].isna().mean() * 100)
        missingness[col] = round(rate, 2)

        if rate > 0:
            record(
                f"Valeurs manquantes — {col}",
                True,
                f"{rate:.2f} % de valeurs manquantes",
                severity="warning",
            )

    # Détection d'anomalies avec seuils à 3 IQR.
    # Les valeurs atypiques sont signalées mais jamais corrigées ou supprimées.
    for col in ANOMALY_COLUMNS:
        values = pd.to_numeric(df[col], errors="coerce").dropna()

        if len(values) < 4:
            anomalies[col] = {
                "outliers_iqr": 0,
                "status": "not_enough_values",
            }
            continue

        q1, q3 = values.quantile([0.25, 0.75])
        iqr = q3 - q1

        if iqr == 0:
            count = int((values != q1).sum())
        else:
            lower = q1 - 3 * iqr
            upper = q3 + 3 * iqr
            count = int(((values < lower) | (values > upper)).sum())

        anomalies[col] = {"outliers_iqr": count}
        record(
            f"Détection d'anomalies — {col}",
            count == 0,
            f"{count} valeur(s) atypique(s) selon la règle des 3 IQR ; "
            "à examiner, non supprimées",
            severity="warning",
        )

    return save_report(
        checks,
        errors,
        warnings,
        df,
        dimensions_avant,
        dimensions_apres,
        missingness,
        anomalies,
    )


if __name__ == "__main__":
    sys.exit(main())
