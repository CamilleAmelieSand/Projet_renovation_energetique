# Simulateur et visualisations des rénovations

Extraire le dossier streamlit à la racine du projet, à côté du fichier .env et du dossier ML contenant model.joblib. Renseigner motherduck\_token dans le .env pour les visualisations.

Depuis la racine du projet, avec Docker Desktop en marche :

```powershell
`docker compose --env-file .\.env -f .\streamlit\compose.yaml up -d --build --wait`
```

&nbsp;

Ouvrir [http\://localhost:8501](http://localhost:8501) pour le simulateur et les huit axes de visualisation. La documentation FastAPI est accessible sur [http\://localhost:8000/docs](http://localhost:8000/docs).

Le notebook Fusion.ipynb permet aussi de régénérer les scripts Streamlit et de démarrer la démo depuis streamlit. Pour lancer la démo directement, la commande Docker suffit.

## Organisation

- api/ contient FastAPI et ses dépendances.  
- app/ contient Streamlit, les pages et le compte rendu du notebook de visualisation.  
- compose.yaml et Fusion.ipynb pilotent les deux services.