
import sys
import time
import json
import subprocess
import psutil

from pathlib import Path
from datetime import datetime, timezone


# Dossier dans lequel seront enregistrés les rapports
REPORT_PATH = Path("data/monitoring/performance.jsonl")
REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)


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
