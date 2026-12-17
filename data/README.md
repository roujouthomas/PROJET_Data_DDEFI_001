# Les données

- **Source** : RTE, « Données éCO₂mix nationales consolidées et définitives », plateforme ODRE (Open Data Réseaux Énergies), jeu `eco2mix-national-cons-def`.
- **Licence** : Licence Ouverte v2.0 (Etalab). Réutilisation libre, avec citation de la source.
- **Ce qu'on garde** : les données définitives du 1er janvier 2012 au 31 décembre 2025 (heure de Paris), colonnes `date_heure`, `consommation` et `prevision_j1`. Les données consolidées de l'année en cours sont exclues : RTE les révise encore.
- **Téléchargement** : `make data` (module `src/energie/data.py`). Rien n'est versionné dans `data/raw/`.
- **Fichiers produits** :
  - `data/raw/eco2mix_definitif_15min.csv` : l'export ODRE au pas de 15 minutes ;
  - `data/raw/eco2mix_horaire.csv` : la moyenne horaire, une ligne par heure (122 736 heures, dont 14 sans consommation), horodatée en UTC.
- **Empreinte** : `data/sha256.txt` contient le SHA-256 du fichier horaire. On hache le fichier horaire plutôt que l'export brut, parce que la forme de l'export (ordre des colonnes, guillemets) peut changer sans que les chiffres changent. Si l'empreinte change, `make reproduce` s'arrête : écrire pourquoi dans `DECISIONS.md` avant de la mettre à jour.
- **Fichiers du notebook complet** (`notebooks/projetDataEnergyForecast_propre.ipynb`), eux aussi absents du dépôt :
  - `data/raw/eco2mix_national.csv` : l'export ODRE complet 2012-2026, toutes colonnes, environ 100 Mo ; réservé à l'exploration (parties A et B), jamais haché ni utilisé par `src/energie` ;
  - `data/raw/meteo_villes.csv` : la température horaire de 13 villes (Open-Meteo, CC BY 4.0, réanalyse ERA5), produite par `src/chargement_meteo.py` ou par la partie D du notebook ; c'est de la météo réalisée, pas la prévision de la veille.
- **Prix des écarts** (`make couts`, module `src/energie/couts.py`), absents du dépôt eux aussi :
  - sources : RTE, Portail Services, « Marché > Énergie d'équilibrage > Prix », fichiers mensuels 2024 au pas de 30 minutes (téléchargement libre) ; Ember, « European wholesale electricity price data », prix day-ahead horaires de la France (données ENTSO-E, CC BY 4.0) ;
  - `data/raw/prix_ecarts_2024.csv` : une ligne par heure de 2024 (8 784 heures, UTC), prix spot et prix moyens pondérés des ajustements à la hausse et à la baisse, en €/MWh ;
  - empreinte dans `data/sha256_prix.txt`. Ces prix ne servent qu'à fixer `cout_mwh_eur` dans `config.yaml` : `make reproduce` n'en a pas besoin.
