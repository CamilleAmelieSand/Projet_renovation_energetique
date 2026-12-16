# Que peut-on attendre d'une rénovation énergétique ?

**Projet de fin de formation du Bootcamp Jedha**, réalisé en équipe.

**Équipe**  
Mehdi Mattar · Camille-Amélie Sand · Guillaume Stezycki · Abdel Hakim Inoussa

**Tester l’application sur Render** —

<!--`https://renovation-streamlit.onrender.com/` 

&nbsp;

## 1\. Contexte et objectif

Où se concentrent les passoires thermiques parmi les logements audités ? Pour un propriétaire qui envisage des travaux, quelles économies peut-on projeter et pour quel budget ?

À partir des audits énergétiques de l’ADEME en France, croisés avec le niveau de vie médian et le taux de pauvreté par commune (INSEE), le projet analyse les maisons, les appartements et les immeubles. La carte permet d’explorer les territoires. Le simulateur accompagne le propriétaire d’une maison qui envisage un changement de chauffage, une isolation des murs ou une isolation de la toiture.

Le projet couvre tout le parcours de la donnée, depuis l’extraction des sources publiques jusqu’à la restitution dans Streamlit. Le Parquet nettoyé alimente à la fois l’entrepôt analytique et l’entraînement des modèles.

## 2\. Tester la démo

Dans Streamlit, ouvrez les **visualisations** pour explorer la carte et les indicateurs territoriaux. Dans le **simulateur**, choisissez un type de travaux, renseignez les caractéristiques du logement et lancez une estimation. Le modèle est déjà entraîné et enregistré dans le dépôt.

### Lancement local avec Docker

Depuis la racine du dépôt, avec Docker démarré, le fichier Compose dans `streamlit/` et le modèle dans `ML/model.joblib` :

```powershell
cd streamlit
docker compose --env-file ../.env up --build
```

&nbsp;

Ouvrez [Streamlit en local](http://localhost:8501). Pour les visualisations, le fichier `.env` à la racine doit contenir un jeton ayant accès à la base MotherDuck du projet. Les services Docker assurent l’exécution de Streamlit et de FastAPI.

## 3\. Architecture et pile technique

```mermaid
flowchart TD
    A["Audits ADEME"] -->|Extraction_Audit.py| B["Google Cloud Storage · bronze"]
    I["Archive INSEE Filosofi"] --> B
    B -->|transform.py| S["Google Cloud Storage · silver"]
    S -->|load.py| D["MotherDuck · tables relationnelles"]
    D -->|SQL| V["Visualisations Streamlit"]
    S -->|ML.ipynb| M["ML/model.joblib"]
    M --> F["FastAPI"]
    F -->|Prédictions| U["Simulateur Streamlit"]
```

&nbsp;

| Composant | Rôle | Technologies |
| :---- | :---- | :---- |
| Extraction | Récupérer et sélectionner les étapes des audits, publier le Parquet bronze | Python, DuckDB, Google Cloud Storage |
| Transformation | Nettoyer les données et rapprocher audits et revenus par commune | Python, pandas, Parquet |
| Chargement | Construire les tables relationnelles à partir du silver | Python, DuckDB, MotherDuck |
| Machine learning | Entraîner, comparer et enregistrer les modèles | Jupyter, scikit-learn, HistGradientBoostingRegressor, joblib |
| API modèle | Exposer les options du formulaire et les prédictions | FastAPI, Pydantic, Uvicorn, Docker |
| Restitution | Afficher les tableaux de bord et le simulateur | Streamlit, Plotly, Docker |

4\. Structure du dépôt

```
renovation-energetique/
├── pipeline/                     # Scripts du pipeline de données
│   ├── Extraction_Audit.py       # Extrait les étapes de travaux ADEME vers le bronze
│   ├── transform.py              # Nettoie les audits et les croise avec les données INSEE
│   └── load.py                   # Charge les données nettoyées dans MotherDuck
│
├── dev/                          # Notebooks de développement et d’analyse
│   ├── extract_audit.ipynb
│   ├── transform.ipynb
│   ├── load.ipynb
│   ├── fusion.ipynb
│   ├── Visualisations.ipynb
│   └── ML.ipynb
│
├── ML/                           # Entraînement et modèle utilisé par le simulateur
│   ├── ML.ipynb                  # Entraîne et évalue les modèles
│   └── model.joblib              # Modèles sauvegardés, chargés par FastAPI
│
├── streamlit/                    # Application de démonstration
│   ├── app/                      # Interface utilisateur
│   │   ├── app.py                # Formulaire du simulateur et affichage des estimations
│   │   ├── pages/
│   │   │   └── Visualisations.py # Tableaux de bord et carte des communes
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   ├── api/                      # Service de prédiction
│   │   ├── api.py                # Routes FastAPI appelées par le simulateur
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   ├── compose.yaml              # Lance l’interface et l’API ensemble
│   └── README.md                 # Documentation de l’application
│
├── .gitignore
└── README.md
```

**Fichiers locaux exclus de Git.** Le dossier `data/` accueille les données locales, `cache/` conserve les téléchargements pour pouvoir reprendre l’extraction, et `.env` contient les paramètres privés de connexion. Lors d’un nouveau clonage, le fichier `.env` est à créer à la racine du dépôt pour accéder à MotherDuck.

## 5\. Reproduire le pipeline de données

### Prérequis et accès

Pour relancer l’ETL, il faut un environnement Python avec les dépendances des scripts, Google Cloud CLI, les accès en lecture et en écriture au bucket du projet et un compte MotherDuck autorisé à charger les tables. Pour le lancement local, la CLI utilise la connexion Google Cloud et les bibliothèques Python utilisent les identifiants applicatifs :

```powershell
gcloud auth login
gcloud auth application-default login
```

&nbsp;

Définissez le jeton MotherDuck dans un fichier `.env` local à la racine du projet :

```dotenv
motherduck_token=VOTRE_JETON
```

&nbsp;

### Extraction, transformation et chargement

Exécutez les trois commandes depuis la racine, dans cet ordre. Le téléchargement initial des audits peut être long. L’extraction réutilise les mois déjà présents dans son cache.

```powershell
python pipeline/Extraction_Audit.py
python pipeline/transform.py
python pipeline/load.py
```

&nbsp;

1. **Extraction.** Le script sélectionne les étapes de travaux et dépose `df_Audit_extrait.parquet` dans le bronze.  
2. **Transformation.** Le script attend également l’archive `DS_FILOSOFI_CC_2023_CSV_FR.zip` dans le bronze. Il nettoie les données, réalise la jointure communale et publie le Parquet silver.  
3. **Chargement.** Le script lit le silver et reconstruit les cinq tables du schéma `renov_dimensions` dans une transaction. Relancer cette étape actualise la base utilisée pour les visualisations.

### Stockage et entrepôt

| Niveau | Emplacement | Contenu |
| :---- | :---- | :---- |
| Bronze | Bucket GCS, `data/bronze/` | Parquet d’extraction ADEME et archive INSEE |
| Silver | Bucket GCS, `data/silver/` | Données nettoyées et jointes dans `df_Audit_INSEE_complet.parquet` |
| Restitution analytique | MotherDuck | Tables relationnelles et indicateurs calculés en SQL |

Si une règle de nettoyage évolue, on peut repartir du bronze. Le stockage en Parquet permet de conserver les types des colonnes et de compresser les données.

La base `renovations_rncp` contient les tables suivantes :

| Table | Contenu |
| :---- | :---- |
| `Dim_logement` | Caractéristiques du logement, dont le type et la surface |
| `Dim_renovation` | Une ligne par étape, avec l’état avant et après travaux, les gains projetés et le coût |
| `Dim_travaux` | Type de travaux, catégorie de geste et parcours |
| `Dim_deperdition` | Déperditions de chaleur par poste |
| `Dim_commune` | Code INSEE, commune et indicateurs socio-économiques |

## 6\. Machine learning et API

Le notebook `ML/ML.ipynb` lit les données nettoyées, sépare les audits d’entraînement et de test, évalue les prédictions et enregistre les modèles dans `ML/model.joblib`.

- **Entrées du simulateur** — surface habitable, DPE initial, énergie de chauffage et geste prévu. Le coût annuel initial des cinq usages selon l’audit est facultatif. Les parcours de rénovation sont réunis.  
- **Sorties** — économie projetée en €/an, énergie économisée en kWh/an, émissions évitées en kg CO₂e/an, budget du chantier et probabilités des classes DPE après travaux.  
- **Évaluation** — la MAE mesure l’écart absolu moyen avec les projections des audits. Le P90 indique le seuil sous lequel se situent environ neuf écarts sur dix.

Par exemple, pour le chauffage sans montant initial, sur **41 068 audits de test**, l’écart moyen sur l’économie annuelle est d’environ **212 €/an**. Pour environ neuf audits sur dix, l’écart est inférieur ou égal à **471 €/an** après arrondi.

FastAPI charge le fichier de modèles. Streamlit appelle `/options` pour alimenter les choix du formulaire et `/predict` pour obtenir les estimations.

## 7\. Limites

- Les audits décrivent les logements du jeu de données. Le nombre de passoires observées dans une commune dépend aussi du nombre d’audits disponibles.  
- Le niveau de vie médian décrit la commune. Le revenu personnel du propriétaire reste inconnu.  
- Un code INSEE manquant ou un indicateur communal indisponible limite l’analyse territoriale.  
- Les estimations sont évaluées par rapport aux **projections des audits**. Les économies réellement constatées sur facture dépendent aussi de l’usage du logement, du climat et des prix de l’énergie.

## 8\. Évolutions possibles

- Automatiser les tests des fonctions de nettoyage et de l’API.  
- Mettre en place une intégration continue pour les tests et la construction des images Docker.  
- Suivre les versions des modèles, leurs performances et l’évolution des données au fil des nouveaux audits.

## Sources de données

- **ADEME** — audits énergétiques, caractéristiques des logements et scénarios de rénovation.  
- **INSEE, Filosofi 2023** — niveau de vie médian et taux de pauvreté par commune.