"""Visualisations du notebook Viz_motherduck, classées par axe."""

import os

import streamlit as st

import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
import plotly.io as pio
import requests
import duckdb

# Palette graphique harmonisée pour le projet DPE
PALETTE_DPE = {
    "A": "#15966A",
    "B": "#54B783",
    "C": "#A6CE82",
    "D": "#F2D46B",
    "E": "#F2A15B",
    "F": "#E66B4B",
    "G": "#C84352",
}

PALETTE_GRAPHIQUES = [
    "#2F6B66", "#77A69A", "#E5B45B", "#D97959",
    "#7C83B8", "#A8B66A", "#5D91B8", "#B17A9B"
]

# Thème commun : fond doux, typographie lisible, grille discrète

theme_dpe = pio.templates["plotly_white"].layout.to_plotly_json()
theme_dpe.update({
    "colorway": PALETTE_GRAPHIQUES,
    "font": {"family": "Arial, sans-serif", "color": "#28343A", "size": 13},
    "paper_bgcolor": "#FCFCFA",
    "plot_bgcolor": "#FCFCFA",
    "title": {"font": {"size": 18, "color": "#243238"}, "x": 0.03, "xanchor": "left"},
    "xaxis": {"gridcolor": "#E8ECEB", "linecolor": "#D5DDDA", "zerolinecolor": "#D5DDDA"},
    "yaxis": {"gridcolor": "#E8ECEB", "linecolor": "#D5DDDA", "zerolinecolor": "#D5DDDA"},
    "legend": {"bgcolor": "rgba(252,252,250,0.75)"},
})
pio.templates["dpe_theme"] = pio.templates["plotly_white"]
pio.templates["dpe_theme"].layout.update(theme_dpe)
px.defaults.template = "dpe_theme"
px.defaults.color_discrete_sequence = PALETTE_GRAPHIQUES

st.set_page_config(page_title="Visualisations des audits", layout="wide")

st.title("Visualisations des audits énergétiques")

def axe_1(con):
    st.markdown('### Répartition des types de logements')

    # Cellule 9 du notebook source.

    ## Répartition des logements par type

    df = con.sql("""
    SELECT type_logement, COUNT(type_logement) AS nb_logements
    FROM Dim_logement
    WHERE type_logement IS NOT NULL
    GROUP BY type_logement
    ORDER BY nb_logements DESC
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="type_logement",
        y="nb_logements",
        title="Nombre de logement par type",
        labels={
            "type_logement": "Type de logement",
            "nb_logements": "Nombre de logements"
        },
        text_auto=True
    )

    fig.update_traces(
        textposition="outside"
    )
    
    st.plotly_chart(fig, key="figure_9")

    st.markdown('### Répartition des classes DPE initiales')

    # Cellule 11 du notebook source.

    ## Répartitions des classes DPE avant travaux

    df = con.sql("""
    SELECT classe_bilan_dpe_avant, COUNT(classe_bilan_dpe_avant) AS nb_logements
    FROM Fact_renovation
    WHERE classe_bilan_dpe_avant IS NOT NULL
    GROUP BY classe_bilan_dpe_avant
    ORDER BY classe_bilan_dpe_avant
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="classe_bilan_dpe_avant",
        y="nb_logements",
        color="classe_bilan_dpe_avant",
        color_discrete_map=PALETTE_DPE,
        title="Répartition des classes DPE avant travaux",
        labels={
            "classe_bilan_dpe_avant": "Classe DPE",
            "nb_logements": "Nombre de logements"
        },
        text_auto=True
    )

    fig.update_traces(
        textposition="outside"
    )

    fig.update_layout(
        showlegend=False
    )
    
    st.plotly_chart(fig, key="figure_11")

    st.markdown('### Répartition par zone climatique')

    # Cellule 13 du notebook source.

    ## Répartition des communes par zone climatique

    df = con.sql("""
    SELECT zone_climatique, COUNT(zone_climatique) AS nb_communes
    FROM Dim_commune
    WHERE zone_climatique IS NOT NULL
    GROUP BY zone_climatique
    ORDER BY zone_climatique
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="zone_climatique",
        y="nb_communes",
        color="zone_climatique",
        title="Répartition des communes par zone climatique",
        labels={
            "nb_communes": "Nombre de communes",
            "zone_climatique": "Zone climatique"
        },
        text="nb_communes"
    )

    fig.update_traces(
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        template="dpe_theme",
        xaxis_title="Zone climatique",
        yaxis_title="Nombre de communes",
        showlegend=False,
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_13")

    st.markdown('### Carte des audits par département')

    # Cellule 15 du notebook source.

    ### Carte des audits par département
    # Les contours départementaux sont récupérés depuis le dépôt France GeoJSON.
    import requests

    GEOJSON_URL = "https://raw.githubusercontent.com/gregoiredavid/france-geojson/master/departements.geojson"
    try:
        reponse = requests.get(GEOJSON_URL, timeout=30)
        reponse.raise_for_status()
        geojson_departements = reponse.json()
    except (requests.RequestException, ValueError):
        st.warning("Les contours départementaux sont temporairement indisponibles.")
        return

    # Nombre d'audits par département, calculé directement dans MotherDuck
    df_map = con.sql("""
    SELECT LEFT(c.code_insee_ban, 2) AS departement,
           COUNT(r.id_commune) AS nombre_audits
    FROM Fact_renovation r
    JOIN Dim_commune c ON r.id_commune = c.id_commune
    WHERE c.code_insee_ban IS NOT NULL
    GROUP BY departement
    """).df()
    st.write(df_map)

    # Associer le code au nom du département pour l'affichage au survol
    noms_departements = {
        str(f["properties"].get("code", "")): f["properties"].get("nom", "")
        for f in geojson_departements["features"]
    }
    df_map["nom_departement"] = df_map["departement"].map(noms_departements)

    fig = px.choropleth(
        df_map,
        geojson=geojson_departements,
        locations="departement",
        featureidkey="properties.code",
        color="nombre_audits",
        color_continuous_scale=["#E8F2E9", "#A6CE82", "#77A69A", "#2F6B66", "#174D46"],
        hover_name="nom_departement",
        hover_data={"departement": True, "nombre_audits": ":,", "nom_departement": False},
        labels={"nombre_audits": "Nombre d'audits", "departement": "Code département"},
        title="Nombre d'audits par département",
    )
    fig.update_geos(fitbounds="locations", visible=False, showcountries=True, countrycolor="#FFFFFF")
    fig.update_layout(
        template="dpe_theme",
        height=650,
        margin=dict(l=0, r=0, t=55, b=0),
        coloraxis_colorbar=dict(title="Audits", tickformat=",d"),
    )
    st.plotly_chart(fig, key="figure_18")

def axe_2(con):
    st.markdown('### Part totale des passoires thermiques')

    # Cellule 18 du notebook source.

    # Part totale des passoires thermiques (classes F et G) sur l'ensemble des logements

    df = con.sql("""
    SELECT COUNT(classe_bilan_dpe_avant) AS total,
           COUNT(CASE WHEN classe_bilan_dpe_avant IN ('F', 'G') THEN 1 END) AS passoires,
           ROUND(100.0 * COUNT(CASE WHEN classe_bilan_dpe_avant IN ('F', 'G') THEN 1 END) / COUNT(classe_bilan_dpe_avant), 1) AS pourcentage
    FROM Fact_renovation
    """).df()
    st.write(df)

    st.markdown('### Taux de passoires thermiques par type de logement')

    # Cellule 20 du notebook source.

    # Part des passoires thermiques par type de logement

    df = con.sql("""
    SELECT l.type_logement,
           COUNT(r.classe_bilan_dpe_avant) AS total,
           COUNT(CASE WHEN r.classe_bilan_dpe_avant IN ('F', 'G') THEN 1 END) AS passoires,
           ROUND(100.0 * COUNT(CASE WHEN r.classe_bilan_dpe_avant IN ('F', 'G') THEN 1 END) / COUNT(r.classe_bilan_dpe_avant), 1) AS pourcentage
    FROM Fact_renovation r
    JOIN Dim_logement l ON r.id_logement = l.id_logement
    WHERE l.type_logement IS NOT NULL
    GROUP BY l.type_logement
    ORDER BY pourcentage DESC
    """).df()

    fig = px.bar(
        df,
        x="type_logement",
        y="pourcentage",
        color="type_logement",
        title="Part des passoires thermiques par type de logement",
        labels={
            "type_logement": "Type de logement",
            "pourcentage": "Part des passoires thermiques (%)"
        },
        text="pourcentage"
    )

    fig.update_traces(
        texttemplate="%{y:.1f} %",
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        template="dpe_theme",
        xaxis_title="Type de logement",
        yaxis_title="Part des passoires thermiques (%)",
        showlegend=False,
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_23")

    st.markdown('### Taux de passoires selon la zone climatique')

    # Cellule 22 du notebook source.

    # Taux de passoires thermiques selon la zone climatique

    df = con.sql("""
    SELECT c.zone_climatique,
           COUNT(r.classe_bilan_dpe_avant) AS total,
           COUNT(CASE WHEN r.classe_bilan_dpe_avant IN ('F', 'G') THEN 1 END) AS passoires,
           ROUND(100.0 * COUNT(CASE WHEN r.classe_bilan_dpe_avant IN ('F', 'G') THEN 1 END) / COUNT(r.classe_bilan_dpe_avant), 1) AS taux
    FROM Fact_renovation r
    JOIN Dim_commune c ON r.id_commune = c.id_commune
    WHERE c.zone_climatique IS NOT NULL
    GROUP BY c.zone_climatique
    ORDER BY c.zone_climatique
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="zone_climatique",
        y="taux",
        color="zone_climatique",
        title="Taux de passoires thermiques par zone climatique",
        labels={
            "zone_climatique": "Zone climatique",
            "taux": "Taux de passoires thermiques (%)"
        },
        text="taux"
    )

    fig.update_traces(
        texttemplate="%{y:.1f} %",
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=600,
        xaxis_title="Zone climatique",
        yaxis_title="Taux de passoires thermiques (%)",
        showlegend=False,
        margin=dict(l=70, r=40, t=90, b=100),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_25", config={"responsive": True})

    st.markdown('### Taux de passoires thermiques par département')

    # Cellule 24 du notebook source.

    # Taux de passoires thermiques par département

    df = con.sql("""
    SELECT LEFT(c.code_insee_ban, 2) AS departement,
           COUNT(r.classe_bilan_dpe_avant) AS total,
           COUNT(CASE WHEN r.classe_bilan_dpe_avant IN ('F', 'G') THEN 1 END) AS passoires,
           ROUND(100.0 * COUNT(CASE WHEN r.classe_bilan_dpe_avant IN ('F', 'G') THEN 1 END) / COUNT(r.classe_bilan_dpe_avant), 1) AS taux
    FROM Fact_renovation r
    JOIN Dim_commune c ON r.id_commune = c.id_commune
    WHERE c.code_insee_ban IS NOT NULL
    GROUP BY departement
    ORDER BY taux DESC
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="departement",
        y="taux",
        title="Taux de passoires thermiques par département",
        labels={
            "departement": "Département",
            "taux": "Taux de passoires thermiques (%)"
        },
        text="taux"
    )

    fig.update_traces(
        texttemplate="%{y:.1f} %",
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=650,
        xaxis_title="Département",
        yaxis_title="Taux de passoires thermiques (%)",
        showlegend=False,
        xaxis_tickangle=-45,
        margin=dict(l=70, r=40, t=90, b=130),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_27", config={"responsive": True})

def axe_3(con):
    st.markdown('### Préparation des données : gain de classes et sortie de passoire\n\nOn ne garde que les logements classés F ou G avant travaux, puis on calcule leur gain de classes DPE et on repère ceux qui passent en A à E après travaux.')

    st.markdown('### Sortie de passoire par travaux')

    # Cellule 28 du notebook source.

    # Taux de sortie de passoires thermiques après travaux

    df = con.sql("""
    SELECT t.travaux_realises,
           COUNT(r.classe_bilan_dpe_apres) AS passoires,
           COUNT(CASE WHEN r.classe_bilan_dpe_apres NOT IN ('F', 'G') THEN 1 END) AS sorties,
           ROUND(100.0 * COUNT(CASE WHEN r.classe_bilan_dpe_apres NOT IN ('F', 'G') THEN 1 END) / COUNT(r.classe_bilan_dpe_apres), 1) AS taux_sortie
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IN ('F', 'G')
      AND r.classe_bilan_dpe_apres IS NOT NULL
    GROUP BY t.travaux_realises
    ORDER BY taux_sortie DESC
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="travaux_realises",
        y="taux_sortie",
        color="travaux_realises",
        title="Taux de sortie de passoires thermiques après travaux",
        labels={
            "travaux_realises": "Type de travaux",
            "taux_sortie": "Taux de sortie des passoires thermiques (%)"
        },
        text="taux_sortie"
    )

    fig.update_traces(
        texttemplate="%{y:.1f} %",
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=650,
        xaxis_title="Type de travaux",
        yaxis_title="Taux de sortie des passoires thermiques (%)",
        showlegend=False,
        xaxis_tickangle=-35,
        margin=dict(l=70, r=40, t=90, b=160),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_31", config={"responsive": True})

    st.markdown('### Taux de sortie selon la classe DPE initiale')

    # Cellule 30 du notebook source.

    # Taux de sortie selon la classe initiale

    df = con.sql("""
    SELECT classe_bilan_dpe_avant,
           classe_bilan_dpe_apres,
           COUNT(classe_bilan_dpe_apres) AS nb_logements,
           ROUND(100.0 * COUNT(classe_bilan_dpe_apres) / SUM(COUNT(classe_bilan_dpe_apres)) OVER (PARTITION BY classe_bilan_dpe_avant), 1) AS pourcentage
    FROM Fact_renovation
    WHERE classe_bilan_dpe_avant IN ('F', 'G')
      AND classe_bilan_dpe_apres IS NOT NULL
    GROUP BY classe_bilan_dpe_avant, classe_bilan_dpe_apres
    ORDER BY classe_bilan_dpe_avant, classe_bilan_dpe_apres
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="classe_bilan_dpe_avant",
        y="pourcentage",
        color="classe_bilan_dpe_apres",
        color_discrete_map=PALETTE_DPE,
        title="Classe après travaux selon la classe initiale (F ou G)",
        labels={
            "classe_bilan_dpe_avant": "Classe DPE avant travaux",
            "classe_bilan_dpe_apres": "Classe DPE après travaux",
            "pourcentage": "Répartition (%)"
        },
        text="pourcentage"
    )

    fig.update_traces(
        texttemplate="%{y:.1f} %",
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=650,
        xaxis_title="Classe DPE avant travaux",
        yaxis_title="Répartition (%)",
        legend_title="Classe DPE après travaux",
        xaxis_tickangle=0,
        margin=dict(l=70, r=40, t=90, b=100),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_33", config={"responsive": True})

    st.markdown('### Gain moyen de classes énergétiques')

    # Cellule 32 du notebook source.

    df = con.sql("""
    SELECT classe_bilan_dpe_avant,
           COUNT(classe_bilan_dpe_apres) AS nb_logements,
           ROUND(AVG(ASCII(classe_bilan_dpe_avant) - ASCII(classe_bilan_dpe_apres)), 2) AS gain_moyen
    FROM Fact_renovation
    WHERE classe_bilan_dpe_avant IN ('F', 'G')
      AND classe_bilan_dpe_apres IS NOT NULL
    GROUP BY classe_bilan_dpe_avant
    ORDER BY classe_bilan_dpe_avant
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="classe_bilan_dpe_avant",
        y="gain_moyen",
        color="classe_bilan_dpe_avant",
        color_discrete_map=PALETTE_DPE,
        title="Gain moyen de classes DPE selon la classe initiale",
        labels={
            "classe_bilan_dpe_avant": "Classe DPE initiale",
            "gain_moyen": "Gain moyen de classes DPE"
        },
        text="gain_moyen"
    )

    fig.update_traces(
        texttemplate="%{y:.2f}",
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=600,
        xaxis_title="Classe DPE initiale",
        yaxis_title="Gain moyen de classes DPE",
        showlegend=False,
        margin=dict(l=70, r=40, t=90, b=100),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_35", config={"responsive": True})

    st.markdown('### Distribution des gains de classes')

    # Cellule 34 du notebook source.

    # Distribution des gains de classes DPE après travaux

    df = con.sql("""
    SELECT ASCII(classe_bilan_dpe_avant) - ASCII(classe_bilan_dpe_apres) AS gain_classes,
           COUNT(classe_bilan_dpe_apres) AS nb_logements
    FROM Fact_renovation
    WHERE classe_bilan_dpe_avant IS NOT NULL
      AND classe_bilan_dpe_apres IS NOT NULL
    GROUP BY gain_classes
    ORDER BY gain_classes
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="gain_classes",
        y="nb_logements",
        title="Distribution des gains de classes DPE après travaux",
        labels={
            "gain_classes": "Gain de classes DPE",
            "nb_logements": "Nombre de logements"
        },
        text="nb_logements"
    )

    fig.update_traces(
        texttemplate="%{y:,.0f}",
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=600,
        xaxis_title="Gain de classes DPE",
        yaxis_title="Nombre de logements",
        showlegend=False,
        margin=dict(l=70, r=40, t=90, b=100),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_37", config={"responsive": True})

def axe_4(con):
    st.markdown('### Préparation : pourcentage de baisse de consommation\n\nOn calcule la baisse de consommation en % pour chaque logement et on écarte les lignes inexploitables.')

    st.markdown('### Économie médiane en euros par an')

    # Cellule 38 du notebook source.

    # Economie mediane d'energie par type de travaux réalisés

    df = con.sql("""
    SELECT t.travaux_realises,
           COUNT(r.economie_eur_an) AS nb_logements,
           ROUND(MEDIAN(r.economie_eur_an), 0) AS economie_mediane
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IS NOT NULL
      AND r.economie_eur_an IS NOT NULL
    GROUP BY t.travaux_realises
    ORDER BY economie_mediane DESC
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="travaux_realises",
        y="economie_mediane",
        color="travaux_realises",
        title="Économie médiane (€/an) par type de travaux réalisés",
        labels={
            "travaux_realises": "Type de travaux",
            "economie_mediane": "Économie médiane (€/an)"
        },
        text="economie_mediane"
    )

    fig.update_traces(
        texttemplate="%{y:,.2f} €",
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}<br>Économie médiane : %{y:,.2f} €/an<extra></extra>"
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=650,
        xaxis_title="Type de travaux",
        yaxis_title="Économie médiane (€/an)",
        showlegend=False,
        xaxis_tickangle=-35,
        margin=dict(l=70, r=40, t=90, b=160),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_41", config={"responsive": True})

    st.markdown('### Pourcentage médian de baisse de consommation par type de travaux')

    # Cellule 40 du notebook source.

    # Pourcentage median de baisse de consommation par type de travaux réalisés

    df = con.sql("""
    SELECT t.travaux_realises,
           COUNT(r.economie_kwh_an) AS nb_logements,
           ROUND(MEDIAN(100.0 * r.economie_kwh_an / r.conso_5_usages_avant), 1) AS baisse_mediane_pct
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IS NOT NULL
      AND r.economie_kwh_an IS NOT NULL
      AND r.conso_5_usages_avant > 0
    GROUP BY t.travaux_realises
    ORDER BY baisse_mediane_pct DESC
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="travaux_realises",
        y="baisse_mediane_pct",
        color="travaux_realises",
        title="Baisse médiane de consommation (%) par type de travaux réalisés",
        labels={
            "travaux_realises": "Type de travaux",
            "baisse_mediane_pct": "Baisse médiane de consommation (%)"
        },
        text="baisse_mediane_pct"
    )

    fig.update_traces(
        texttemplate="%{y:.2f} %",
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}<br>Baisse médiane : %{y:.2f} %<extra></extra>"
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=650,
        xaxis_title="Type de travaux",
        yaxis_title="Baisse médiane de consommation (%)",
        showlegend=False,
        xaxis_tickangle=-35,
        margin=dict(l=70, r=40, t=90, b=160),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_43", config={"responsive": True})

    st.markdown("### Baisse médiane de consommation selon les travaux et la zone climatique\n\nOn ne garde que les groupes d'au moins 30 audits, pour que les médianes restent fiables.")

    # Cellule 42 du notebook source.

    # Regrouper par zone climatique et type de travaux, directement dans MotherDuck
    df_zone = con.sql("""
    SELECT c.zone_climatique,
           t.travaux_realises,
           ROUND(MEDIAN(100.0 * r.economie_kwh_an / r.conso_5_usages_avant), 1) AS baisse_mediane_pct,
           COUNT(r.economie_kwh_an) AS nombre_audits
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    JOIN Dim_commune c ON r.id_commune = c.id_commune
    WHERE r.classe_bilan_dpe_avant IN ('F', 'G')
      AND r.economie_kwh_an IS NOT NULL
      AND r.conso_5_usages_avant > 0
      AND c.zone_climatique IS NOT NULL
    GROUP BY c.zone_climatique, t.travaux_realises
    HAVING COUNT(r.economie_kwh_an) >= 30
    """).df()

    st.write(df_zone.shape)

    # Définir l'ordre des travaux selon la baisse médiane globale
    ordre_travaux = (
        df_zone
        .groupby("travaux_realises")["baisse_mediane_pct"]
        .median()
        .sort_values(ascending=False)
        .index.tolist()
    )

    fig = px.bar(
        df_zone,
        x="travaux_realises",
        y="baisse_mediane_pct",
        color="zone_climatique",
        barmode="group",
        category_orders={
            "travaux_realises": ordre_travaux
        },
        title="Baisse médiane de consommation selon les travaux et la zone climatique",
        labels={
            "travaux_realises": "Type de travaux",
            "baisse_mediane_pct": "Baisse médiane (%)",
            "zone_climatique": "Zone climatique",
            "nombre_audits": "Nombre d'audits"
        },
        hover_data={
            "nombre_audits": True,
            "baisse_mediane_pct": ":.1f"
        }
    )

    fig.update_traces(
        texttemplate="%{y:.1f}%",
        textposition="outside",
        hovertemplate=(
            "Travaux : %{x}<br>"
            "Zone climatique : %{fullData.name}<br>"
            "Nombre d'audits : %{customdata[0]}<br>"
            "Baisse médiane : %{y:.1f}%"
            "<extra></extra>"
        )
    )

    fig.update_layout(
        template="dpe_theme",
        xaxis_tickangle=-45
    )

    st.write(len(fig.data))

    st.plotly_chart(fig, key="figure_45")

    st.markdown('### Distribution des économies selon les travaux')

    # Cellule 44 du notebook source.

    ## Distribution des économies selon les travaux

    df = con.sql("""
    SELECT FLOOR(r.economie_eur_an / 100) * 100 AS tranche_eur,
           t.travaux_realises,
           COUNT(r.economie_eur_an) AS nb_logements
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IS NOT NULL
      AND r.economie_eur_an IS NOT NULL
    GROUP BY tranche_eur, t.travaux_realises
    ORDER BY tranche_eur
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="tranche_eur",
        y="nb_logements",
        color="travaux_realises",
        title="Distribution des économies (€/an) selon les travaux",
        labels={
            "tranche_eur": "Tranche d'économies annuelles (€)",
            "nb_logements": "Nombre de logements",
            "travaux_realises": "Type de travaux"
        },
        text="nb_logements"
    )

    fig.update_traces(
        texttemplate="%{y:,.2f}",
        textposition="outside",
        cliponaxis=False,
        hovertemplate=(
            "Tranche : %{x}<br>"
            "Nombre de logements : %{y:,.2f}"
            "<extra></extra>"
        )
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=650,
        xaxis_title="Tranche d'économies annuelles (€)",
        yaxis_title="Nombre de logements",
        legend_title="Type de travaux",
        xaxis_tickangle=-35,
        margin=dict(l=70, r=40, t=90, b=130),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_47", config={"responsive": True})

    st.markdown('### Distribution des pourcentages de baisse')

    # Cellule 46 du notebook source.

    ## Distribution des pourcentages de baisse de consommation selon les travaux

    df = con.sql("""
    SELECT FLOOR(100.0 * r.economie_kwh_an / r.conso_5_usages_avant / 5) * 5 AS tranche_pct,
           t.travaux_realises,
           COUNT(r.economie_kwh_an) AS nb_logements
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IS NOT NULL
      AND r.economie_kwh_an IS NOT NULL
      AND r.conso_5_usages_avant > 0
    GROUP BY tranche_pct, t.travaux_realises
    ORDER BY tranche_pct
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="tranche_pct",
        y="nb_logements",
        color="travaux_realises",
        title="Distribution de la baisse de consommation (%) selon les travaux",
        labels={
            "tranche_pct": "Tranche de baisse de consommation (%)",
            "nb_logements": "Nombre de logements",
            "travaux_realises": "Type de travaux"
        },
        text="nb_logements"
    )

    fig.update_traces(
        texttemplate="%{y:,.2f}",
        textposition="outside",
        cliponaxis=False,
        hovertemplate=(
            "Tranche : %{x}<br>"
            "Nombre de logements : %{y:,.2f}"
            "<extra></extra>"
        )
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=650,
        xaxis_title="Tranche de baisse de consommation (%)",
        yaxis_title="Nombre de logements",
        legend_title="Type de travaux",
        xaxis_tickangle=-35,
        margin=dict(l=70, r=40, t=90, b=130),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_49", config={"responsive": True})

    st.markdown("### Nombre d'audits par type de travaux")

    # Cellule 48 du notebook source.

    ## Le nombre d'audit par type de travaux 

    df = con.sql("""
    SELECT t.travaux_realises,
           COUNT(r.id_travaux) AS nb_audits
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IS NOT NULL
    GROUP BY t.travaux_realises
    ORDER BY nb_audits DESC
    """).df()
    st.write(df)

    fig = px.bar(
        df,
        x="travaux_realises",
        y="nb_audits",
        color="travaux_realises",
        title="Nombre d'audits par type de travaux",
        labels={
            "travaux_realises": "Type de travaux",
            "nb_audits": "Nombre d'audits"
        },
        text="nb_audits"
    )

    fig.update_traces(
        texttemplate="%{y:,.0f}",
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}<br>Nombre d'audits : %{y:,.0f}<extra></extra>"
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=650,
        xaxis_title="Type de travaux",
        yaxis_title="Nombre d'audits",
        showlegend=False,
        xaxis_tickangle=-35,
        margin=dict(l=70, r=40, t=90, b=160),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_51", config={"responsive": True})

def axe_5(con):
    st.markdown('### Calcul des indicateurs de rentabilité\n\nCoût par kWh économisé, temps de retour simple (en années) et coût par tonne de CO₂e évitée.')

    # Cellule 51 du notebook source.

    df_rentabilite = con.sql("""
        SELECT
            t.travaux_realises,

            TRY_CAST(r.cout_travaux_eur AS DOUBLE) AS cout_travaux_eur,
            TRY_CAST(r.economie_kwh_an AS DOUBLE) AS economie_kwh_an,
            TRY_CAST(r.economie_eur_an AS DOUBLE) AS economie_eur_an,
            TRY_CAST(r.reduction_kgco2e_an AS DOUBLE) AS reduction_kgco2e_an,

            -- Coût par kWh économisé
            TRY_CAST(r.cout_travaux_eur AS DOUBLE)
            / NULLIF(TRY_CAST(r.economie_kwh_an AS DOUBLE), 0)
            AS cout_kwh_economise,

            -- Temps de retour sur investissement (années)
            TRY_CAST(r.cout_travaux_eur AS DOUBLE)
            / NULLIF(TRY_CAST(r.economie_eur_an AS DOUBLE), 0)
            AS temps_retour_ans,

            -- Coût par tonne de CO2 évitée
            TRY_CAST(r.cout_travaux_eur AS DOUBLE)
            / NULLIF(
                TRY_CAST(r.reduction_kgco2e_an AS DOUBLE) / 1000,
                0
            ) AS cout_tonne_co2

        FROM Fact_renovation r

        LEFT JOIN Dim_travaux t
            ON r.id_travaux = t.id_travaux
    """).df()

    st.write("Nombre de logements :", len(df_rentabilite))
    st.dataframe(df_rentabilite.head())

    st.markdown('### Coût médian par kWh économisé selon les travaux')

    # Cellule 53 du notebook source.

    df_rentabilite = con.sql("""
    SELECT t.travaux_realises,
           ROUND(MEDIAN(r.cout_travaux_eur / r.economie_kwh_an), 2) AS cout_median_kwh,
           COUNT(r.cout_travaux_eur) AS nombre_audits
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IN ('F', 'G')
      AND r.cout_travaux_eur IS NOT NULL
      AND r.economie_kwh_an > 0
    GROUP BY t.travaux_realises
    ORDER BY cout_median_kwh
    """).df()
    st.write(df_rentabilite)

    # Définir l'ordre du plus grand au plus petit
    ordre_travaux = (
        df_rentabilite
        .groupby("travaux_realises")["cout_median_kwh"]
        .first()
        .sort_values(ascending=False)
        .index.tolist()
    )

    fig = px.bar(
        df_rentabilite,
        x="travaux_realises",
        y="cout_median_kwh",
        title="Coût médian par kWh économisé selon les travaux",
        labels={
            "travaux_realises": "Type de travaux",
            "cout_median_kwh": "Coût par kWh économisé (€)",
            "nombre_audits": "Nombre d'audits"
        },
        hover_data={
            "nombre_audits": True,
            "cout_median_kwh": ":.2f"
        },
        category_orders={
            "travaux_realises": ordre_travaux
        },
        template="dpe_theme"
    )

    fig.update_traces(
        texttemplate="%{y:.2f} €",
        textposition="outside",
        cliponaxis=False,
        hovertemplate=(
            "Travaux : %{x}<br>"
            "Nombre d'audits : %{customdata[0]}<br>"
            "Coût médian : %{y:.2f} €"
            "<extra></extra>"
        )
    )

    fig.update_layout(
        autosize=True,
        height=600,
        width=None,
        xaxis_tickangle=-35,
        xaxis_title="Type de travaux",
        yaxis_title="Coût par kWh économisé (€)",
        margin=dict(l=60, r=40, t=90, b=160),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_56", config={"responsive": True})

    st.markdown('### Temps de retour médian selon les travaux')

    # Cellule 55 du notebook source.

    # Bornes automatiques, positives et négatives

    df_rentabilite = con.sql("""
    SELECT t.travaux_realises,
           ROUND(MEDIAN(CASE WHEN r.economie_kwh_an > 0
                             THEN r.cout_travaux_eur / r.economie_kwh_an END), 2) AS cout_median_kwh,
           ROUND(MEDIAN(r.cout_travaux_eur / NULLIF(r.economie_eur_an, 0)), 1) AS temps_retour_median,
           COUNT(r.cout_travaux_eur) AS nombre_audits
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IN ('F', 'G')
      AND r.cout_travaux_eur IS NOT NULL
    GROUP BY t.travaux_realises
    ORDER BY temps_retour_median DESC
    """).df()
    st.write(df_rentabilite)

    valeur_min = df_rentabilite["temps_retour_median"].min()
    valeur_max = df_rentabilite["temps_retour_median"].max()

    amplitude = valeur_max - valeur_min
    marge = amplitude * 0.20 if amplitude > 0 else abs(valeur_max) * 0.20

    fig = px.bar(
        df_rentabilite,
        x="travaux_realises",
        y="temps_retour_median",
        title="Temps de retour médian des travaux de rénovation",
        labels={
            "travaux_realises": "Type de travaux",
            "temps_retour_median": "Temps de retour médian (années)"
        },
        text="temps_retour_median"
    )

    fig.update_traces(
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        template="dpe_theme",
        autosize=True,
        height=600,
        xaxis_tickangle=-35,
        yaxis_title="Temps de retour médian (années)",
        xaxis_title="Type de travaux",
        margin=dict(l=60, r=40, t=90, b=160),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_58", config={"responsive": True})

    st.markdown('### Coût médian par tonne de CO₂ évitée selon les travaux')

    # Cellule 57 du notebook source.

    # Recalcul du tableau directement dans MotherDuck
    df_plot = con.sql("""
    SELECT t.travaux_realises,
           ROUND(MEDIAN(r.cout_travaux_eur / (r.reduction_kgco2e_an / 1000.0)), 0) AS cout_median_tco2,
           COUNT(r.cout_travaux_eur) AS nombre_audits
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IN ('F', 'G')
      AND r.cout_travaux_eur IS NOT NULL
      AND r.reduction_kgco2e_an > 0
    GROUP BY t.travaux_realises
    ORDER BY cout_median_tco2 DESC
    """).df()
    st.write(df_plot)

    # Création du graphique
    fig = px.bar(
        df_plot,
        x="travaux_realises",
        y="cout_median_tco2",
        title="Coût médian par tonne de CO₂e évitée selon les travaux",
        labels={
            "travaux_realises": "Type de travaux",
            "cout_median_tco2": "Coût par tonne de CO₂e évitée (€)",
            "nombre_audits": "Nombre d'audits"
        },
        hover_data={
            "nombre_audits": True,
            "cout_median_tco2": ":.0f"
        },
        category_orders={
            "travaux_realises": df_plot["travaux_realises"].tolist()
        },
        template="dpe_theme"
    )

    fig.update_traces(
        texttemplate="%{y:.0f} €",
        textposition="outside",
        cliponaxis=False,
        hovertemplate=(
            "Travaux : %{x}<br>"
            "Nombre d'audits : %{customdata[0]}<br>"
            "Coût médian : %{y:.0f} €"
            "<extra></extra>"
        )
    )

    # Calcul automatique des bornes, positives et négatives
    valeurs = df_plot["cout_median_tco2"].dropna()

    valeur_min = valeurs.min()
    valeur_max = valeurs.max()

    amplitude = valeur_max - valeur_min
    marge = amplitude * 0.20 if amplitude > 0 else max(abs(valeur_max), 1) * 0.20

    fig.update_layout(
        autosize=True,
        height=600,
        xaxis_tickangle=-35,
        xaxis_title="Type de travaux",
        yaxis_title="Coût médian par tonne de CO₂e évitée (€)",
        yaxis_range=[
            min(0, valeur_min - marge),
            max(0, valeur_max + marge)
        ],
        margin=dict(l=60, r=40, t=90, b=160),
        uniformtext_minsize=9,
        uniformtext_mode="hide"
    )

    st.plotly_chart(fig, key="figure_60", config={"responsive": True})

    st.markdown('### Réduction de CO2e selon les travaux')

    # Cellule 59 du notebook source.

    # Calcul de la réduction moyenne par type de travaux
    df_plot = con.sql("""
    SELECT t.travaux_realises,
           AVG(r.reduction_kgco2e_an) AS reduction_moyenne,
           COUNT(r.reduction_kgco2e_an) AS nombre_audits
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE r.classe_bilan_dpe_avant IN ('F', 'G')
      AND r.reduction_kgco2e_an IS NOT NULL
    GROUP BY t.travaux_realises
    ORDER BY reduction_moyenne DESC
    """).df()
    st.write(df_plot)

    # Graphique
    fig = px.bar(
        df_plot,
        x="travaux_realises",
        y="reduction_moyenne",
        title="Réduction moyenne annuelle des émissions de CO₂ selon les travaux",
        labels={
            "travaux_realises": "Type de travaux",
            "reduction_moyenne": "Réduction moyenne (kgCO₂e/an)", 
            "nombre_audits": "Nombre d'audits"

        },
        hover_data={
            "reduction_moyenne": ":.0f",
            "nombre_audits": True
        },
        template="dpe_theme"
    )

    fig.update_traces(
        texttemplate="%{y:,.0f} kg",
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        autosize=True,
        height=650,
        xaxis_tickangle=-35,
        yaxis_title="Réduction moyenne (kgCO₂e/an)",
        xaxis_title="Type de travaux",
        margin=dict(l=70, r=40, t=90, b=160)
    )

    st.plotly_chart(fig, key="figure_62", config={"responsive": True})

    # Cellule 60 du notebook source.

    # Calcul de la réduction moyenne par type de travaux et zone climatique
    df_plot = con.sql("""
    SELECT t.travaux_realises,
           c.zone_climatique,
           AVG(r.reduction_kgco2e_an) AS reduction_moyenne,
           COUNT(r.reduction_kgco2e_an) AS nombre_audits
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    JOIN Dim_commune c ON r.id_commune = c.id_commune
    WHERE r.classe_bilan_dpe_avant IN ('F', 'G')
      AND r.reduction_kgco2e_an IS NOT NULL
      AND c.zone_climatique IS NOT NULL
    GROUP BY t.travaux_realises, c.zone_climatique
    """).df()
    st.write(df_plot)

    # Ordre des travaux selon la réduction moyenne globale
    ordre_travaux = (
        df_plot
        .groupby("travaux_realises")["reduction_moyenne"]
        .mean()
        .sort_values(ascending=False)
        .index.tolist()
    )

    # Graphique
    fig = px.bar(
        df_plot,
        x="travaux_realises",
        y="reduction_moyenne",
        color="zone_climatique",
        barmode="group",
        category_orders={
            "travaux_realises": ordre_travaux
        },
        title="Réduction moyenne annuelle des émissions de CO₂e selon les travaux et la zone climatique",
        labels={
            "travaux_realises": "Type de travaux",
            "reduction_moyenne": "Réduction moyenne (kgCO₂e/an)",
            "zone_climatique": "Zone climatique"
        },
        hover_data={
            "reduction_moyenne": ":,.0f",
            "nombre_audits": True
        },
        template="dpe_theme"
    )

    fig.update_traces(
        texttemplate="%{y:,.0f} kg",
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        autosize=True,
        height=700,
        xaxis_tickangle=-35,
        yaxis_title="Réduction moyenne (kgCO₂e/an)",
        xaxis_title="Type de travaux",
        margin=dict(l=70, r=40, t=100, b=170),
        legend_title="Zone climatique"
    )

    st.plotly_chart(fig, key="figure_63", config={"responsive": True})

def axe_6(con):
    st.markdown("### Construction de l'indice de priorité par commune\n\nPour chaque commune : nombre de passoires × économie d'énergie moyenne des passoires, normalisé (entre 0 et 1).")

    # Cellule 63 du notebook source.

    df_communes = con.sql("""
        WITH donnees AS (
            SELECT
                LPAD(CAST(c.code_insee_ban AS VARCHAR), 5, '0') AS code_insee_ban,
                CAST(r.classe_bilan_dpe_avant AS VARCHAR) AS classe_bilan_dpe_avant,
                TRY_CAST(r.economie_kwh_an AS DOUBLE) AS economie_kwh_an,
                TRY_CAST(c.niveau_vie_median AS DOUBLE) AS niveau_vie_median

            FROM Fact_renovation r

            LEFT JOIN Dim_commune c
                ON r.id_commune = c.id_commune

            WHERE c.code_insee_ban IS NOT NULL
        ),

        agregations AS (
            SELECT
                code_insee_ban,

                SUM(
                    CASE
                        WHEN classe_bilan_dpe_avant IN ('F', 'G') THEN 1
                        ELSE 0
                    END
                ) AS nombre_passoires,

                COUNT(*) AS nombre_dpe,

                MEDIAN(niveau_vie_median) AS niveau_vie_median,

                AVG(
                    CASE
                        WHEN classe_bilan_dpe_avant IN ('F', 'G')
                        THEN economie_kwh_an
                    END
                ) AS economie_moyenne_passoires

            FROM donnees
            GROUP BY code_insee_ban
        ),

        indice_brut AS (
            SELECT
                *,
                nombre_passoires * economie_moyenne_passoires AS indice_priorite
            FROM agregations
            WHERE economie_moyenne_passoires IS NOT NULL
        ),

        normalisation AS (
            SELECT
                *,
                CASE
                    WHEN MAX(indice_priorite) OVER () <> MIN(indice_priorite) OVER ()
                    THEN
                        (indice_priorite - MIN(indice_priorite) OVER ())
                        / NULLIF(
                            MAX(indice_priorite) OVER () - MIN(indice_priorite) OVER (),
                            0
                        )
                    ELSE 0
                END AS indice_priorite_normalise
            FROM indice_brut
        )

        SELECT *
        FROM normalisation
        ORDER BY indice_priorite_normalise DESC

    """).df()
    df_top20 = df_communes.sort_values(
        "indice_priorite",
        ascending=False
    ).head(20)


    st.dataframe(df_communes.head(20))

    st.markdown('### Communes avec le plus fort indice de priorité')

    # Cellule 65 du notebook source.

    df_top20 = df_communes.sort_values(
        "indice_priorite_normalise",
        ascending=False
    ).head(20)

    fig = px.bar(
        df_top20,
        x="code_insee_ban",
        y="indice_priorite_normalise",
        hover_data={
            "code_insee_ban": True,
            "nombre_passoires": True,
            "nombre_dpe": True,
            "economie_moyenne_passoires": ":.2f",
            "indice_priorite": ":.2f",
            "indice_priorite_normalise": ":.3f"
        },
        labels={
            "code_insee_ban": "Code INSEE de la commune",
            "indice_priorite_normalise": "Indice de priorité normalisé",
            "nombre_passoires": "Nombre de passoires",
            "nombre_dpe": "Nombre de DPE",
            "economie_moyenne_passoires": "Économie moyenne (kWh/an)",
            "indice_priorite": "Indice brut"
        },
        title="Top 20 des communes selon l'indice de priorité normalisé",
        template="dpe_theme"
    )

    fig.update_traces(
        texttemplate="%{y:.3f}",
        textposition="outside",
        cliponaxis=False,
        marker_line_width=0
    )

    fig.update_layout(
        xaxis_title="Code INSEE de la commune",
        yaxis_title="Indice de priorité normalisé",
        xaxis_tickangle=-90,
        yaxis_range=[0, 1.12],
        showlegend=False,
        height=650,
        margin=dict(l=60, r=30, t=80, b=120)
    )

    st.plotly_chart(fig, key="figure_68")

    st.markdown('### Indice de priorité croisé avec le niveau de vie médian')

    # Cellule 67 du notebook source.

    fig = px.scatter(
        df_communes,
        x="niveau_vie_median",
        y="indice_priorite_normalise",
        size="nombre_passoires",
        hover_name="code_insee_ban",
        hover_data={
            "nombre_passoires": True,
            "economie_moyenne_passoires": ":.0f",
            "indice_priorite": ":.0f",
            "indice_priorite_normalise": ":.3f",
            "niveau_vie_median": ":.0f"
        },
        title="Potentiel de rénovation et niveau de vie médian par commune",
        labels={
            "niveau_vie_median": "Niveau de vie médian (€)",
            "indice_priorite_normalise": "Indice de priorité normalisé",
            "nombre_passoires": "Nombre de passoires", 
            "indice_priorite_normalise": "Indice de priorite normalisé", 
            "indice_priorite": "Indice de priorite", 
            "economie_moyenne_passoires": "Economie moyenne",


        }
    )

    fig.update_layout(
        template="dpe_theme",
        yaxis=dict(range=[0, 1.05])
    )

    st.plotly_chart(fig, key="axe6_nuage_communes", use_container_width=True)

    # Récupérer les centres des communes et les garder en cache pendant 7 jours.

    @st.cache_data(ttl=7 * 24 * 3600, show_spinner="Chargement des coordonnées des communes…")
    def charger_centres_communes():
        reponse = requests.get(
            "https://geo.api.gouv.fr/communes",
            params={"fields": "code,nom,centre", "format": "json"},
            timeout=60,
        )
        reponse.raise_for_status()

        lignes = []
        for commune in reponse.json():
            centre = commune.get("centre") or {}
            coordonnees = centre.get("coordinates") or []
            if len(coordonnees) >= 2:
                # En GeoJSON, la longitude vient avant la latitude.
                lignes.append({
                    "code_insee_ban": commune["code"],
                    "nom_commune": commune["nom"],
                    "longitude": coordonnees[0],
                    "latitude": coordonnees[1],
                })

        return pd.DataFrame(
            lignes,
            columns=["code_insee_ban", "nom_commune", "longitude", "latitude"],
        )

    try:
        centres = charger_centres_communes()
    except (requests.RequestException, ValueError):
        st.warning("Les coordonnées des communes sont momentanément indisponibles.")
        return

    # Conserver les zéros initiaux et les codes corses lors de la jointure.
    carte = df_communes.copy()
    carte["code_insee_ban"] = (
        carte["code_insee_ban"].astype("string").str.strip().str.upper().str.zfill(5)
    )
    carte = carte.merge(centres, on="code_insee_ban", how="left", validate="many_to_one")
    total = len(carte)

    indicateurs = {
        "Indice de priorité": "indice_priorite_normalise",
        "Niveau de vie médian": "niveau_vie_median",
    }
    choix = st.radio(
        "Colorer les communes selon",
        options=list(indicateurs),
        horizontal=True,
        key="couleur_carte_communes",
    )
    couleur = indicateurs[choix]
    carte = carte.dropna(subset=["latitude", "longitude", couleur])

    if carte.empty:
        st.info("Aucune commune géolocalisée avec cet indicateur renseigné.")
        return

    # L’indice garde une échelle de 0 à 1. Les changements de couleur sont
    # plus rapprochés entre 0 et 0,06 pour distinguer les petits scores.
    afficher_indice = couleur == "indice_priorite_normalise"
    palette_indice = [
        (0.00, "#440154"),  # violet
        (0.01, "#3B528B"),  # bleu
        (0.03, "#21918C"),  # turquoise
        (0.06, "#5EC962"),  # vert
        (0.20, "#B8DE29"),  # vert clair
        (1.00, "#FDE725"),  # jaune
    ]

    fig = px.scatter_map(
        carte,
        lat="latitude",
        lon="longitude",
        size="nombre_passoires",
        size_max=26,
        color=couleur,
        color_continuous_scale=palette_indice if afficher_indice else "Viridis",
        range_color=[0, 1] if afficher_indice else None,
        hover_name="nom_commune",
        hover_data={
            "code_insee_ban": True,
            "nombre_passoires": ":,.0f",
            "niveau_vie_median": ":,.0f",
            "economie_moyenne_passoires": ":,.0f",
            "indice_priorite": ":,.0f",
            "indice_priorite_normalise": ":.3f",
            "latitude": False,
            "longitude": False,
        },
        labels={
            "code_insee_ban": "Code INSEE",
            "nombre_passoires": "Étapes avec DPE initial F ou G",
            "niveau_vie_median": "Niveau de vie médian (€/an)",
            "economie_moyenne_passoires": "Économie moyenne projetée (kWh/an)",
            "indice_priorite": "Indice de priorité brut",
            "indice_priorite_normalise": "Indice de priorité (0 à 1)",
        },
        map_style="carto-positron",
        center={"lat": 46.6, "lon": 2.4},
        zoom=4.5,
        opacity=0.75,
        height=650,
        title="Potentiel de rénovation et niveau de vie par commune",
    )

    fig.update_layout(
        template="dpe_theme",
        margin=dict(l=0, r=0, t=55, b=0),
        separators=", ",
    )
    st.plotly_chart(fig, key="axe6_carte_communes", use_container_width=True)

    effectifs = f"{len(carte):,} communes affichées sur {total:,}.".replace(",", " ")
    legende = "La taille des points dépend du nombre d’étapes F ou G présentes dans les audits."
    if afficher_indice:
        legende += " Les couleurs distinguent plus finement les indices entre 0 et 0,06."
    st.caption(f"{effectifs} {legende}")

def axe_7(con):
    st.markdown('### Baisse moyenne de la facture')

    # Cellule 70 du notebook source.

    df_gain_menage = con.sql("""
    SELECT t.travaux_realises,
           ROUND(AVG(100.0 * TRY_CAST(r.economie_eur_an AS DOUBLE) / TRY_CAST(r.cout_5_usages_avant AS DOUBLE)), 2) AS baisse_facture_moyenne,
           COUNT(r.economie_eur_an) AS nombre_logements
    FROM Fact_renovation r
    JOIN Dim_travaux t ON r.id_travaux = t.id_travaux
    WHERE TRY_CAST(r.cout_5_usages_avant AS DOUBLE) > 0
      AND r.economie_eur_an IS NOT NULL
    GROUP BY t.travaux_realises
    """).df()

    st.write("Nombre de types de travaux :", len(df_gain_menage))

    st.write("Étapes avec une économie renseignée :", int(df_gain_menage["nombre_logements"].sum()))

    df_trie = df_gain_menage.sort_values(
        "baisse_facture_moyenne",
        ascending=False
    )

    fig = px.bar(
        df_trie,
        x="travaux_realises",
        y="baisse_facture_moyenne",
        text=df_trie["baisse_facture_moyenne"].round(1),
        hover_data={
            "travaux_realises": True,
            "nombre_logements": True,
            "baisse_facture_moyenne": False
        },
        labels={
            "travaux_realises": "Travaux réalisés",
            "baisse_facture_moyenne": "Baisse moyenne de facture (%)",
            "nombre_logements": "Nombre de logements"
        },
        title="Baisse moyenne de la facture énergétique selon les travaux réalisés",
        template="dpe_theme"
    )

    fig.update_traces(
        texttemplate="%{text} %",
        textposition="outside",
        cliponaxis=False,
        hovertemplate=(
            "Travaux : %{x}<br>"
            "Nombre de logements : %{customdata[0]}"
            "<extra></extra>"
        )
    )

    fig.update_layout(
        autosize=True,
        height=650,
        xaxis_title="Travaux réalisés",
        yaxis_title="Baisse moyenne de la facture énergétique (%)",
        showlegend=False,
        xaxis_tickangle=-45,
        margin=dict(l=60, r=40, t=90, b=150)
    )

    st.plotly_chart(fig, key="figure_73", config={"responsive": True})

    st.dataframe(df_gain_menage.head())

def axe_8(con):
    st.markdown("### Part de chaque poste dans les déperditions thermiques\nPour chaque logement, on divise la déperdition de chaque poste par la déperdition totale de l'enveloppe.")

    # Cellule 73 du notebook source.

    df_parts = con.sql("""
        WITH parts AS (
            SELECT
                TRY_CAST(deperdition_mur_avant AS DOUBLE)
                    / NULLIF(TRY_CAST(deperdition_enveloppe_avant AS DOUBLE), 0) * 100 AS murs,

                TRY_CAST(deperdition_plancher_haut_avant AS DOUBLE)
                    / NULLIF(TRY_CAST(deperdition_enveloppe_avant AS DOUBLE), 0) * 100 AS plancher_haut,

                TRY_CAST(deperdition_plancher_bas_avant AS DOUBLE)
                    / NULLIF(TRY_CAST(deperdition_enveloppe_avant AS DOUBLE), 0) * 100 AS plancher_bas,

                TRY_CAST(deperdition_baie_vitree_avant AS DOUBLE)
                    / NULLIF(TRY_CAST(deperdition_enveloppe_avant AS DOUBLE), 0) * 100 AS baies_vitrees,

                TRY_CAST(deperdition_porte_avant AS DOUBLE)
                    / NULLIF(TRY_CAST(deperdition_enveloppe_avant AS DOUBLE), 0) * 100 AS portes,

                TRY_CAST(deperdition_pont_thermique_avant AS DOUBLE)
                    / NULLIF(TRY_CAST(deperdition_enveloppe_avant AS DOUBLE), 0) * 100 AS ponts_thermiques,

                TRY_CAST(deperdition_renouvellement_air_avant AS DOUBLE)
                    / NULLIF(TRY_CAST(deperdition_enveloppe_avant AS DOUBLE), 0) * 100 AS renouvellement_air

            FROM Dim_deperdition
        )

        SELECT 'Murs' AS poste, AVG(murs) AS part_moyenne FROM parts

        UNION ALL
        SELECT 'Plancher haut / toiture', AVG(plancher_haut) FROM parts

        UNION ALL
        SELECT 'Plancher bas', AVG(plancher_bas) FROM parts

        UNION ALL
        SELECT 'Baies vitrées', AVG(baies_vitrees) FROM parts

        UNION ALL
        SELECT 'Portes', AVG(portes) FROM parts

        UNION ALL
        SELECT 'Ponts thermiques', AVG(ponts_thermiques) FROM parts

        UNION ALL
        SELECT 'Renouvellement d''air', AVG(renouvellement_air) FROM parts

        ORDER BY part_moyenne DESC
    """).df()

    st.write(df_parts)

    for _, ligne in df_parts.iterrows():
        st.write(ligne["poste"], "->", round(ligne["part_moyenne"], 1), "%")

    st.write("Somme des parts :", df_parts["part_moyenne"].sum())

    # Cellule 74 du notebook source.

    fig = px.bar(
        df_parts,
        x="poste",
        y="part_moyenne",
        title="Part moyenne de chaque poste dans les déperditions thermiques",
        labels={
            "poste": "Poste de déperdition",
            "part_moyenne": "Part moyenne des déperditions (%)"
        },
        hover_data={
            "part_moyenne": ":.1f"
        },
        category_orders={
            "poste": df_parts["poste"].tolist()
        }
    )

    fig.update_traces(
        texttemplate="%{y:.1f}%",
        textposition="outside",
        hovertemplate=(
            "Poste : %{x}<br>"
            "Part moyenne : %{y:.1f}%"
            "<extra></extra>"
        )
    )

    fig.update_layout(
        template="dpe_theme",
        xaxis_tickangle=-45
    )

    st.plotly_chart(fig, key="figure_77")

    st.markdown('#### Pourcentage de logements par poste')

    # Cellule 76 du notebook source.

    df_comptage = con.sql("""
        WITH parts AS (

            SELECT
                d.id_deperdition,
                p.poste,
                p.ordre,
                TRY_CAST(p.valeur AS DOUBLE)
                    / NULLIF(TRY_CAST(d.deperdition_enveloppe_avant AS DOUBLE), 0) * 100
                    AS part

            FROM Dim_deperdition d

            CROSS JOIN LATERAL (
                VALUES
                    ('Murs', 1, d.deperdition_mur_avant),
                    ('Plancher haut / toiture', 2, d.deperdition_plancher_haut_avant),
                    ('Plancher bas', 3, d.deperdition_plancher_bas_avant),
                    ('Baies vitrées', 4, d.deperdition_baie_vitree_avant),
                    ('Portes', 5, d.deperdition_porte_avant),
                    ('Ponts thermiques', 6, d.deperdition_pont_thermique_avant),
                    ('Renouvellement d''air', 7, d.deperdition_renouvellement_air_avant)
            ) AS p(poste, ordre, valeur)
        ),

        poste_dominant AS (

            SELECT
                id_deperdition,
                poste

            FROM parts

            WHERE part IS NOT NULL

            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY id_deperdition
                ORDER BY part DESC, ordre
            ) = 1
        ),

        comptage AS (

            SELECT
                poste,
                COUNT(*) AS nombre_logements

            FROM poste_dominant

            GROUP BY poste
        )

        SELECT
            poste,
            nombre_logements,
            ROUND(
                nombre_logements * 100.0
                / SUM(nombre_logements) OVER (),
                2
            ) AS pourcentage

        FROM comptage

        ORDER BY nombre_logements DESC

    """).df()

    st.write(df_comptage)
    st.write("Somme des pourcentages :", df_comptage["pourcentage"].sum())

    # Cellule 77 du notebook source.

    fig = px.bar(
        df_comptage,
        x="poste",
        y="pourcentage",
        title="Répartition des logements selon leur poste de déperdition dominant",
        labels={
            "poste": "Poste de déperdition dominant",
            "pourcentage": "Part des logements (%)"
        },
        text="pourcentage",
        hover_data={"nombre_logements": True}
    )

    fig.update_traces(
        texttemplate="%{y:.1f}%",
        textposition="outside",
        hovertemplate=(
            "Poste : %{x}<br>"
            "Pourcentage : %{y:.1f}%<br>"
            "Nombre de logements : %{customdata[0]:.0f}"
            "<extra></extra>"
        )
    )

    fig.update_layout(
        template="dpe_theme",
        xaxis_tickangle=-45,
        yaxis_title="Part des logements (%)"
    )

    st.plotly_chart(fig, key="figure_80")

# Seul l’axe choisi interroge la base.

axes = {
    'Axe 1 - Composition du dataset': axe_1,
    'Axe 2 - Quelle part des logements audités sont des passoires, et où ?': axe_2,
    'Axe 3 - Les travaux font-ils sortir un logement de la passoire ?': axe_3,
    "Axe 4 – Quels travaux économisent le plus d'énergie ?": axe_4,
    'Axe 5 - Quels travaux sont les plus rentables ?': axe_5,
    'Axe 6 - Quelles zones prioritaires cibler pour la rénovation ?': axe_6,
    'Axe 7 - Quel gain pour le ménage ?': axe_7,
    'Axe 8 - Quel poste de déperdition domine, donc quels travaux recommander ?': axe_8,
}

choix = st.selectbox("Axe d’analyse", list(axes))
if not os.environ.get("motherduck_token"):
    st.info("Renseignez motherduck_token dans l’environnement du service Streamlit.")
    st.stop()

# Chaque consultation possède sa propre connexion et libère ses ressources.
try:
    with duckdb.connect("md:renovations_rncp") as con:
        con.execute("SET schema = 'renov_dimensions'")
        axes[choix](con)
except duckdb.Error:
    st.error("Lecture MotherDuck impossible. Vérifiez le jeton, l’accès à renovations_rncp et les colonnes du schéma renov_dimensions.")
