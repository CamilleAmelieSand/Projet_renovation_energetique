"""API de prédiction du fichier produit par ML.ipynb."""
from contextlib import asynccontextmanager
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


@asynccontextmanager
async def lifespan(app):
    # Compose monte ML/model.joblib à côté de ce fichier.
    bundle = joblib.load(Path(__file__).with_name("model.joblib"))
    if bundle.get("version") != 3 or "regressions" not in bundle:
        raise RuntimeError("Utilisez le fichier ML/model.joblib produit par le notebook ML.ipynb.")
    app.state.bundle = bundle
    yield


app = FastAPI(title="Simulateur de rénovation", lifespan=lifespan)


class Projet(BaseModel):
    famille: str
    surface: float = Field(gt=0, allow_inf_nan=False)
    dpe: str
    energie: str
    solution: str
    cout: float | None = Field(default=None, gt=0, allow_inf_nan=False)


@app.get("/options")
def options():
    return app.state.bundle["choix"]


def estimer(config, profil):
    """Appliquer exactement la méthode sélectionnée par validation croisée."""
    modele = config["modele"]
    surface = profil.at[0, "surface"]
    if config["methode"] == "Médiane":
        return float(modele)
    if config["methode"] == "Coefficient par solution":
        coefficients, repli = modele
        return float(surface * coefficients.get(profil.at[0, "solution"], repli))
    if config["methode"] != "Arbres":
        raise RuntimeError("Méthode de régression inconnue.")
    valeur = modele.predict(profil[config["entrees"]])[0]
    return float(valeur * surface if config["par_m2"] else valeur)


@app.post("/predict")
def predict(projet: Projet):
    bundle = app.state.bundle
    famille = projet.famille
    choix = options().get(famille)
    if not choix or any(getattr(projet, champ) not in choix[champ] for champ in ("dpe", "energie", "solution")):
        raise HTTPException(422, "Profil hors des choix disponibles pour cette famille.")
    profil = pd.DataFrame([projet.model_dump()])
    mode = "sans_montant" if projet.cout is None else "avec_montant"
    valeurs, precision = {}, {}
    mesures = bundle["erreurs_test"]
    for cible in ("facture", "energie_finale", "ges", "budget"):
        # Le notebook entraîne un seul modèle de budget par famille.
        formulaire = "sans_montant" if cible == "budget" else mode
        valeurs[cible] = estimer(bundle["regressions"][famille, cible, formulaire], profil)
        ligne = mesures.loc[(mesures.famille == famille) & (mesures.cible == cible)
                            & (mesures["mode"] == formulaire) & (mesures.parcours == "Tous")].iloc[0]
        precision[cible] = dict(audits=int(ligne.audits), mae=float(ligne.MAE), p90=float(ligne.P90))

    cfg = bundle["dpe"][famille, mode]
    probas = cfg["modele"].predict_proba(profil[cfg["entrees"]])[0]
    dpe = dict(zip(cfg["classes"], map(float, probas)))
    scores = bundle["scores_dpe"].loc[(famille, mode)]
    precision["dpe"] = dict(audits=int(scores.audits), exact=float(scores.exact),
                            proche=float(scores.a_une_classe))
    gain, budget = valeurs["facture"], valeurs["budget"]
    return dict(**valeurs, dpe=dpe, precision=precision,
                pourcentage=100 * gain / projet.cout if projet.cout else None,
                retour=budget / gain if gain > 0 and budget > 0 else None)
