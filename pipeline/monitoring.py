
import sys
import time
import json
import os
import subprocess
import psutil
import gcsfs

from pathlib import Path
from datetime import datetime, timezone


# Dossier dans lequel seront enregistrés les rapports
REPORT_PATH = Path("data/monitoring/performance.jsonl")
REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

# Bucket utilisé par le projet. Le tarif est à renseigner dans les variables
# GitHub Actions après vérification de la région et de la classe de stockage.
GCP_BUCKET_NAME = "bucket-projet-rncp-renov-2026"
GCP_STORAGE_PRICE = os.getenv("GCP_STORAGE_PRICE_USD_GIB_MONTH")


def estimate_gcp_storage_cost():
    """
    Estime le coût mensuel du stockage du bucket entier.
    Le tarif USD/Gio/mois est fourni par la variable d'environnement
    GCP_STORAGE_PRICE_USD_GIB_MONTH. Ce n'est pas une facture réelle.
    """
    try:
        fs = gcsfs.GCSFileSystem()
        objects = fs.find(GCP_BUCKET_NAME, detail=True)

        # Avec detail=True, gcsfs renvoie normalement un dictionnaire
        # {chemin_objet: métadonnées}.
        metadata = objects.values() if isinstance(objects, dict) else objects
        total_bytes = sum(
            int(item.get("size", 0))
            for item in metadata
            if isinstance(item, dict)
        )
        total_gib = total_bytes / 1024**3

        price = float(GCP_STORAGE_PRICE) if GCP_STORAGE_PRICE else None
        monthly_cost = round(total_gib * price, 6) if price is not None else None

        return {
            "bucket": GCP_BUCKET_NAME,
            "volume_total_gib": round(total_gib, 6),
            "tarif_usd_par_gib_mois": price,
            "cout_stockage_estime_usd_mois": monthly_cost,
            "perimetre": "stockage du bucket entier uniquement",
            "note": (
                "Estimation indicative, hors opérations et transferts. "
                "Le tarif doit correspondre à la région et à la classe de stockage."
            )
        }
    except Exception as exc:
        # Le suivi du stockage ne doit pas faire échouer le pipeline.
        return {
            "bucket": GCP_BUCKET_NAME,
            "statut": "indisponible",
            "erreur": f"{type(exc).__name__}: {exc}"
        }


def monitorer(script):

    scripts_autorises = [
        "extract_audit.py",
        "transform.py",
        "load.py"
    ]

    if script not in scripts_autorises:
        raise ValueError(f"Script non autorisé : {script}")

    chemin = Path("pipeline") / script

    debut = time.perf_counter()

    # Lancement du script à surveiller
    process = subprocess.Popen(
        [sys.executable, str(chemin)]
    )

    proc = psutil.Process(process.pid)

    ram_max = 0
    cpu_seconds = 0

    # Surveillance des ressources pendant l'exécution
    while process.poll() is None:

        try:
            processus = [proc] + proc.children(recursive=True)

            ram = 0
            cpu = 0

            for p in processus:
                try:
                    ram += p.memory_info().rss

                    temps = p.cpu_times()
                    cpu += temps.user + temps.system

                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            # Pic de mémoire RAM en Mo
            ram_max = max(ram_max, ram / 1024**2)

            # Temps CPU cumulé en secondes
            cpu_seconds = max(cpu_seconds, cpu)

        except psutil.NoSuchProcess:
            pass

        time.sleep(0.5)

    # Récupération du résultat du script
    code_retour = process.wait()
    duree = time.perf_counter() - debut

    # Création du rapport de performance
    rapport = {
        "date": datetime.now(timezone.utc).isoformat(),
        "script": script,
        "duree_secondes": round(duree, 2),
        "ram_max_mb": round(ram_max, 2),
        "cpu_secondes": round(cpu_seconds, 2),
        "cpu_moyen_pct": round(
            cpu_seconds / duree * 100, 2
        ) if duree else 0,
        "statut": "success" if code_retour == 0 else "failed"
    }

    # Le coût est estimé une seule fois, à la fin du pipeline (étape load).
    # Il concerne le stockage total du bucket, pas le coût de calcul du script.
    if script == "load.py":
        rapport["gcp_storage_estimate"] = estimate_gcp_storage_cost()

    # Enregistrement du rapport au format JSONL
    with REPORT_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rapport) + "\n")

    print("[MONITORING]", rapport)

    return code_retour


if __name__ == "__main__":

    if len(sys.argv) != 2:
        print("Usage : python pipeline/monitoring.py [script.py]")
        sys.exit(1)

    sys.exit(monitorer(sys.argv[1]))
