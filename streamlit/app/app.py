"""Le simulateur envoie les profils à FastAPI. Les modèles restent côté serveur."""
import os

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="Simulateur de rénovation", layout="wide")
URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
LABELS = {
    "facture": ("Économie projetée", "€/an"),
    "energie_finale": ("Énergie économisée", "kWh/an"),
    "ges": ("Émissions évitées", "kg CO₂e/an"),
    "budget": ("Budget du chantier", "€"),
}
FAMILLES = {"Chauffage": "Chauffage", "Murs": "Murs", "Toiture": "Toiture / plafond"}


def nombre(x, dec=0):
    return f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")


def estimation(profil):
    reponse = requests.post(URL + "/predict", json=profil, timeout=30)
    reponse.raise_for_status()
    return reponse.json()


def afficher(v, jours_kwh):
    colonnes = st.columns(4)
    for col, (cle, (titre, unite)) in zip(colonnes, LABELS.items()):
        col.metric(titre, f"{nombre(v[cle])} {unite}")
    if v["pourcentage"] is not None:
        colonnes[0].caption(f"{nombre(v['pourcentage'], 1)} % du coût initial des cinq usages")
    colonnes[1].caption(f"Équivalent à {nombre(abs(v['energie_finale']) / jours_kwh, 1)} jours de chauffage "
                        f"{'économisés' if v['energie_finale'] >= 0 else 'supplémentaires'} à {nombre(jours_kwh)} kWh/jour.")
    colonnes[2].caption(f"Équivalent à {nombre(abs(v['ges']) / 0.170)} km en voiture à essence "
                        f"({'émissions évitées' if v['ges'] >= 0 else 'émissions supplémentaires'}).")
    colonnes[3].caption(f"Retour simple en {nombre(v['retour'], 1)} ans, hors aides, à économie constante."
                        if v["retour"] is not None else "Retour simple non calculable avec ces projections.")
    classe = max(v["dpe"], key=v["dpe"].get)
    st.subheader(f"DPE projeté · {classe}")
    st.write(f"Le modèle attribue {nombre(100 * v['dpe'][classe], 1)} % de probabilité à cette classe.")
    st.table(pd.DataFrame({"Classe": list(v["dpe"]), "Probabilité estimée": [
        nombre(100 * p, 1) + " %" for p in v["dpe"].values()]}).set_index("Classe").T)
    with st.expander("De combien le simulateur s’est-il écarté des projections ADEME ?"):
        st.write("Imaginez dix audits de test rangés du plus petit écart au plus grand. "
                 "Le seuil P90 couvre environ les neuf premiers. Le dixième peut être plus éloigné.")
        lignes = []
        for cle, (titre, unite) in LABELS.items():
            m = v["precision"][cle]
            lignes.append({"Projection": titre, "Audits de test": nombre(m["audits"]),
                           "Écart moyen": f"{nombre(m['mae'])} {unite}",
                           "Seuil pour 9 audits sur 10": f"{nombre(m['p90'])} {unite}"})
        st.table(pd.DataFrame(lignes).set_index("Projection"))
        m = v["precision"]["dpe"]
        st.write(f"**DPE** · Sur {nombre(m['audits'])} audits de test, la classe était exacte dans "
                 f"{nombre(m['exact'], 1)} % des cas et à une classe près ou mieux dans {nombre(m['proche'], 1)} % des cas.")
        st.caption("Évaluation pour cette famille de travaux, tous parcours réunis. Les écarts comparent les estimations aux projections des audits.")


st.title("Simulateur de rénovation")
st.caption("Comparez les projections de travaux pour une maison individuelle.")
try:
    reponse = requests.get(URL + "/options", timeout=10)
    reponse.raise_for_status()
    options = reponse.json()
except requests.RequestException as exc:
    st.error(f"Options du simulateur indisponibles. Vérifiez le service FastAPI. {exc}")
    st.stop()

# Un seul profil alimente les trois simulations et les deux scénarios du duel.
st.subheader("Votre maison avant travaux")
a, b, c = st.columns(3)
surface = a.number_input("Surface habitable (m²)", min_value=1.0, value=100.0)
dpe = b.selectbox("DPE actuel", sorted({x for f in options.values() for x in f["dpe"]}))
energie = c.selectbox("Énergie du chauffage actuel", sorted({x for f in options.values() for x in f["energie"]}))
cout = st.number_input("Coût initial des cinq usages selon l’audit (€/an) · facultatif", min_value=0.01, value=None)
st.caption("Dans l’audit, cherchez le coût annuel estimé des cinq usages à l’état initial : chauffage, "
           "eau chaude, refroidissement, éclairage et auxiliaires (dont la ventilation). "
           "Si vous disposez uniquement de votre facture réelle, laissez ce champ vide.")
with st.expander("Comment sont calculées les équivalences ?"):
    jours = st.number_input("Consommation de chauffage retenue pour une journée (kWh)", min_value=1, value=40)
    st.caption("40 kWh/jour est une hypothèse illustrative modifiable. Divisez les kWh annuels économisés par cette consommation pour obtenir des jours équivalents.")
    st.markdown("Le repère voiture utilise 0,170 kg CO₂e/km, fabrication et usage compris. [Source · Impact CO₂](https://impactco2.fr/outils/transport/voiture-compact-essence)")
profil = dict(surface=surface, dpe=dpe, energie=energie, cout=cout)


def scenario(famille, key):
    choix = options[famille]
    if dpe not in choix["dpe"] or energie not in choix["energie"]:
        st.info("Ce profil de départ est absent des options de cette famille.")
        return None
    solution = st.selectbox("Équipement prévu" if famille == "Chauffage" else "Technique prévue",
                            choix["solution"], key=key)
    return dict(**profil, famille=famille, solution=solution)


def calculer(projets, cle, bouton):
    # Les résultats restent visibles uniquement tant que les saisies correspondent au calcul.
    if any(p is None for p in projets):
        return None
    if st.button(bouton, key="calcul_" + cle):
        try:
            st.session_state[cle] = (projets, [estimation(p) for p in projets])
        except requests.RequestException as exc:
            st.session_state.pop(cle, None)
            st.error(f"Le calcul a échoué. {exc}")
    dernier = st.session_state.get(cle)
    if dernier and dernier[0] == projets:
        return dernier[1]


onglets = st.tabs([*FAMILLES.values(), "Duel de scénarios"])
for onglet, famille in zip(onglets, FAMILLES):
    with onglet:
        projet = scenario(famille, "solution_" + famille)
        valeurs = calculer([projet], "resultat_" + famille, "Estimer")
        if valeurs:
            afficher(valeurs[0], jours)

with onglets[-1]:
    st.write("Quels travaux envisager en premier ? Comparez deux gestes appliqués séparément à la même maison.")
    projets = []
    for col, lettre in zip(st.columns(2), "AB"):
        with col:
            st.subheader("Scénario " + lettre)
            f = st.selectbox("Travaux", list(FAMILLES), index=int(lettre == "B"),
                             format_func=FAMILLES.get, key="famille_" + lettre)
            projets.append(scenario(f, "solution_duel_" + lettre + f))
    if projets[0] == projets[1]:
        st.info("Sélectionnez deux projets différents pour les comparer.")
    else:
        valeurs = calculer(projets, "resultat_duel", "Comparer les deux scénarios")
        if valeurs:
            tableau = {}
            for lettre, projet, v in zip("AB", projets, valeurs):
                colonne = {titre: f"{nombre(v[k])} {unite}" for k, (titre, unite) in LABELS.items()}
                classe = max(v["dpe"], key=v["dpe"].get)
                colonne["DPE projeté"] = f"{classe} ({nombre(100*v['dpe'][classe], 1)} %)"
                colonne["Retour simple hors aides"] = f"{nombre(v['retour'], 1)} ans" if v["retour"] is not None else "Non calculable"
                tableau[f"{lettre} · {projet['solution']}"] = colonne
            st.table(pd.DataFrame(tableau))
            st.caption("Un écart entre les deux projections peut être inférieur à l’erreur observée sur les audits de test.")
