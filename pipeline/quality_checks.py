"""Contrôles de qualité du dataset Silver avant son chargement dans MotherDuck.

Usage : python pipeline/quality_checks.py
Le script lit le Parquet Silver dans GCS, écrit un rapport JSON local,
retourne 0 si les contrôles bloquants passent et 1 sinon.
"""

from __future__ import annotations

import json
import math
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

# Colonnes nécessaires à la construction des dimensions et de la table de faits
# dans pipeline/load.py. Les champs INSEE restent facultatifs car certaines
# communes ne disposent pas de ces indicateurs publiés.
REQUIRED_COLUMNS = [
    "n_audit", "id_etape", "date_etablissement_audit",
    "travaux_realises", "categorie_geste", "origine_scenario",
    "appareil_prevu_simple", "technique_prevue", "technique_murs_toitures",
    "scenario_multi_id_etape", "code_insee_ban", "nom_commune_ban",
    "zone_climatique", "niveau_vie_median", "taux_pauvrete",
    "type_logement", "nb_appartement", "nb_niveau_logement",
    "nb_niveau_immeuble", "hauteur_sous_plafond",
    "surface_habitable_logement_avant", "surface_habitable_logement_apres",
    "surface_habitable_immeuble_avant", "surface_habitable_immeuble_apres",
    "classe_bilan_dpe_avant", "classe_bilan_dpe_apres",
    "cout_5_usages_avant", "cout_5_usages_apres",
    "conso_5_usages_avant", "conso_5_usages_apres",
    "emission_ges_5_usages_avant", "emission_ges_5_usages_apres",
    "economie_eur_an", "economie_kwh_an", "reduction_kgco2e_an",
    "cout_travaux_eur",
]

NUMERIC_COLUMNS = [
    "niveau_vie_median", "taux_pauvrete", "surface_habitable_logement_avant",
    "surface_habitable_logement_apres", "surface_habitable_immeuble_avant",
    "surface_habitable_immeuble_apres", "hauteur_sous_plafond",
    "cout_5_usages_avant", "cout_5_usages_apres", "conso_5_usages_avant",
    "conso_5_usages_apres", "emission_ges_5_usages_avant",
    "emission_ges_5_usages_apres", "economie_eur_an", "economie_kwh_an",
    "reduction_kgco2e_an", "cout_travaux_eur",
]

# Les indicateurs INSEE peuvent être absents pour certaines communes :
# on mesure leur taux de valeurs manquantes, sans considérer ces absences
# comme une erreur bloquante.
OPTIONAL_MISSINGNESS_COLUMNS = [
    "code_insee_ban", "niveau_vie_median", "taux_pauvrete"
]


def get_parquet_dimensions(fs, path):
    """Récupérer le nombre de lignes et colonnes sans charger le dataset."""

    with fs.open(path, "rb") as fichier:
        parquet = pq.ParquetFile(fichier)
        metadata = parquet.metadata
        nombre_colonnes = len(parquet.schema_arrow.names)

    return {
        "lignes": int(metadata.num_rows),
        "colonnes": nombre_colonnes
    }


def get_file_size(fs, path):
    """Récupérer la taille physique de l'objet GCS en octets."""
    info = fs.info(path)
    size = info.get("size")
    if size is None:
        raise ValueError(f"Taille indisponible pour gs://{path}")
    size = int(size)
    return {
        "octets": size,
        "mo": round(size / 1024**2, 3),
        "go": round(size / 1024**3, 6)
    }


def build_volume_comparison(dimensions_avant, dimensions_apres,
                            taille_avant=None, taille_apres=None):
    """Construire la comparaison Bronze/Silver pour le rapport JSON."""
    def difference(before, after, key):
        if before is None or after is None:
            return None
        return after[key] - before[key]

    return {
        "before_bronze": {
            **(dimensions_avant or {}),
            "taille_fichier": taille_avant
        },
        "after_silver": {
            **(dimensions_apres or {}),
            "taille_fichier": taille_apres
        },
        "difference": {
            "lignes": difference(dimensions_avant, dimensions_apres, "lignes"),
            "colonnes": difference(dimensions_avant, dimensions_apres, "colonnes"),
            "taille_octets": (
                taille_apres["octets"] - taille_avant["octets"]
                if taille_avant is not None and taille_apres is not None
                else None
            )
        }
    }

def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[dict] = []

    def record(name: str, passed: bool, details: str, severity: str = "error") -> None:
        checks.append({
            "name": name,
            "status": "passed" if passed else ("warning" if severity == "warning" else "failed"),
            "details": details,
        })
        if not passed:
            if severity == "warning":
                warnings.append(f"{name}: {details}")
            else:
                errors.append(f"{name}: {details}")
        print(f"[{ 'OK' if passed else ('AVERTISSEMENT' if severity == 'warning' else 'ERREUR') }] {name} — {details}", flush=True)

    print("=== CONTRÔLES DATA QUALITY — DATASET SILVER ===", flush=True)
    print(f"Fichier contrôlé : gs://{SILVER_PATH}", flush=True)

    dimensions_avant = None
    dimensions_apres = None
    taille_avant = None
    taille_apres = None

    try:
        fs = gcsfs.GCSFileSystem()

        # Mesure du dataset brut avant transformation (Bronze).
        bronze_exists = fs.exists(BRONZE_PATH)
        record("Présence du fichier Bronze", bronze_exists, BRONZE_PATH)
        if not bronze_exists:
            raise FileNotFoundError(
                f"Fichier Bronze introuvable : gs://{BRONZE_PATH}"
            )

        dimensions_avant = get_parquet_dimensions(fs, BRONZE_PATH)
        taille_avant = get_file_size(fs, BRONZE_PATH)
        record("Taille du fichier Bronze", True,
               f"{taille_avant['mo']} Mo ({taille_avant['go']} Go)")
        record(
            "Dimensions du dataset Bronze",
            True,
            f"{dimensions_avant['lignes']:,} lignes et "
            f"{dimensions_avant['colonnes']} colonnes"
        )

        # Lecture du dataset transformé (Silver).
        exists = fs.exists(SILVER_PATH)
        record("Présence du fichier Silver", exists, SILVER_PATH)
        if not exists:
            raise FileNotFoundError(
                f"Fichier Silver introuvable : gs://{SILVER_PATH}"
            )

        taille_apres = get_file_size(fs, SILVER_PATH)
        record("Taille du fichier Silver", True,
               f"{taille_apres['mo']} Mo ({taille_apres['go']} Go)")

        with fs.open(SILVER_PATH, "rb") as source:
            df = pd.read_parquet(source, engine="pyarrow")

        dimensions_apres = {
            "lignes": int(len(df)),
            "colonnes": int(len(df.columns))
        }
        record(
            "Dimensions du dataset Silver",
            True,
            f"{dimensions_apres['lignes']:,} lignes et "
            f"{dimensions_apres['colonnes']} colonnes"
        )

    except Exception as exc:
        record(
            "Lecture ou mesure des datasets Bronze/Silver",
            False,
            f"{type(exc).__name__}: {exc}"
        )
        return write_report_and_exit(
            checks, errors, warnings, None,
            dimensions_avant, dimensions_apres, taille_avant, taille_apres
        )

    record("Dataset non vide", not df.empty, f"{len(df):,} lignes et {len(df.columns)} colonnes")
    record("Noms de colonnes uniques", df.columns.is_unique,
           "Aucun nom de colonne dupliqué" if df.columns.is_unique else "Des noms de colonnes sont dupliqués")

    missing_columns = sorted(set(REQUIRED_COLUMNS) - set(df.columns))
    record("Conformité du schéma", not missing_columns,
           "Toutes les colonnes attendues sont présentes" if not missing_columns
           else f"Colonnes manquantes : {missing_columns}")

    if df.empty:
        record("Contrôles métier", False, "Le dataset est vide")
    if missing_columns:
        # Évite de produire une cascade d'erreurs sur des colonnes absentes.
        return write_report_and_exit(
            checks, errors, warnings, df,
            dimensions_avant, dimensions_apres, taille_avant, taille_apres
        )

    # Identifiants : une ligne représente une étape d'audit. n_audit peut donc
    # se répéter lorsqu'un audit comporte plusieurs étapes ; seul id_etape est unique.
    id_etape = df["id_etape"].astype("string")
    id_ok = id_etape.notna() & id_etape.str.fullmatch(r"[0-9a-fA-F-]{36}", na=False)
    uuid_ok = id_ok.copy()
    for idx in df.index[id_ok]:
        try:
            UUID(str(id_etape.loc[idx]))
        except (ValueError, AttributeError, TypeError):
            uuid_ok.loc[idx] = False
    record("Identifiant id_etape valide", bool(uuid_ok.all()),
           f"{int((~uuid_ok).sum())} identifiant(s) absent(s) ou au format UUID invalide")
    record("Unicité de id_etape", not id_etape.duplicated().any(),
           f"{int(id_etape.duplicated().sum())} doublon(s) de id_etape")

    n_audit = df["n_audit"].astype("string")
    n_audit_ok = n_audit.notna() & n_audit.str.fullmatch(r"A\d{11}[A-Z]", na=False)
    record("Format de n_audit", bool(n_audit_ok.all()),
           f"{int((~n_audit_ok).sum())} valeur(s) absente(s) ou hors format")

    dates = pd.to_datetime(df["date_etablissement_audit"], errors="coerce")
    record("Dates d'audit valides", bool(dates.notna().all()),
           f"{int(dates.isna().sum())} date(s) absente(s) ou illisible(s)")

    # Codes INSEE : on contrôle les valeurs renseignées uniquement. Les valeurs
    # absentes sont conservées et comptabilisées, car elles peuvent être légitimes.
    codes = df["code_insee_ban"].astype("string").str.strip()
    codes_present = codes.notna() & codes.ne("")
    codes_ok = codes[codes_present].str.fullmatch(r"(?:\d{3}|\d{5}|2[AB]\d{3})", na=False)
    record("Format des codes INSEE renseignés", bool(codes_ok.all()),
        f"{int((~codes_ok).sum())} code(s) renseigné(s) au format inattendu")

    # Contrôles numériques : présence de valeurs numériques finies.
    for col in NUMERIC_COLUMNS:
        values = pd.to_numeric(df[col], errors="coerce")
        invalid = df[col].notna() & values.isna()
        non_finite = values.notna() & ~np.isfinite(values)
        record(f"Type numérique — {col}", not (invalid | non_finite).any(),
               f"{int((invalid | non_finite).sum())} valeur(s) non numérique(s) ou non finie(s)")

    # Règles de domaine ciblées. Les valeurs manquantes ne sont pas assimilées
    # à des erreurs pour les variables où elles sont autorisées.
    if "taux_pauvrete" in df:
        taux = pd.to_numeric(df["taux_pauvrete"], errors="coerce")
        invalid = taux.notna() & ~taux.between(0, 100)
        record("Plage du taux de pauvreté", not invalid.any(),
               f"{int(invalid.sum())} valeur(s) hors de l'intervalle 0–100 %")

    if "niveau_vie_median" in df:
        niveau = pd.to_numeric(df["niveau_vie_median"], errors="coerce")
        invalid = niveau.notna() & (niveau <= 0)
        record("Valeurs du niveau de vie médian", not invalid.any(),
               f"{int(invalid.sum())} valeur(s) non positive(s)")

    if "surface_habitable_logement_avant" in df:
        surface = pd.to_numeric(df["surface_habitable_logement_avant"], errors="coerce")
        invalid = surface.notna() & (surface <= 0)
        record("Surface habitable positive", not invalid.any(),
               f"{int(invalid.sum())} surface(s) non positive(s)")

    # Valeurs manquantes INSEE : suivi informatif, non bloquant.
    missingness = {}
    for col in OPTIONAL_MISSINGNESS_COLUMNS:
        missing_rate = float(df[col].isna().mean() * 100)
        missingness[col] = round(missing_rate, 2)
        record(f"Complétude — {col}", True,
               f"{missing_rate:.2f} % de valeurs manquantes (suivi informatif)", severity="warning")

    # Détection simple d'anomalies par IQR. Les valeurs extrêmes sont signalées,
    # mais jamais supprimées automatiquement : elles peuvent être réelles.
    anomaly_columns = [
        "surface_habitable_logement_avant", "cout_travaux_eur",
        "economie_eur_an", "conso_5_usages_avant", "conso_5_usages_apres",
        "economie_kwh_an", "reduction_kgco2e_an"
    ]
    anomalies = {}
    for col in anomaly_columns:
        values = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(values) < 4:
            anomalies[col] = {"outliers_iqr": 0, "status": "not_enough_values"}
            continue
        q1, q3 = values.quantile([0.25, 0.75])
        iqr = q3 - q1
        if iqr == 0:
            count = int((values != q1).sum())
        else:
            lower, upper = q1 - 3 * iqr, q3 + 3 * iqr
            count = int(((values < lower) | (values > upper)).sum())
        anomalies[col] = {"outliers_iqr": count}
        record(f"Détection d'anomalies — {col}", count == 0,
               f"{count} valeur(s) atypique(s) selon la règle des 3 IQR ; à examiner, non supprimées",
               severity="warning")

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "before": f"gs://{BRONZE_PATH}",
            "after": f"gs://{SILVER_PATH}"
        },
        "volume_comparison": build_volume_comparison(
            dimensions_avant, dimensions_apres, taille_avant, taille_apres
        ),
        # Champs historiques conservés pour compatibilité.
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "status": "failed" if errors else "passed",
        "summary": {"errors": len(errors), "warnings": len(warnings)},
        "missingness_percent": missingness,
        "anomalies": anomalies,
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rapport Data Quality écrit : {REPORT_PATH}", flush=True)
    print(f"Bilan : {len(errors)} erreur(s), {len(warnings)} avertissement(s)", flush=True)
    return 1 if errors else 0


def write_report_and_exit(
    checks, errors, warnings, df,
    dimensions_avant=None, dimensions_apres=None,
    taille_avant=None, taille_apres=None
) -> int:
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "before": f"gs://{BRONZE_PATH}",
            "after": f"gs://{SILVER_PATH}"
        },
        "volume_comparison": build_volume_comparison(
            dimensions_avant, dimensions_apres, taille_avant, taille_apres
        ),
        "rows": None if df is None else int(len(df)),
        "columns": None if df is None else int(len(df.columns)),
        "status": "failed",
        "summary": {"errors": len(errors), "warnings": len(warnings)},
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print(f"Rapport Data Quality écrit : {REPORT_PATH}", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
