# PROJET_Data_DDEFI_001

Groupe 8

- Thomas Roujou : Chef (ML specialist)
- Thomas Traineau : Chef plus petit (IA specialist)
- Martin goy : petite mains

fetch automatique pour recup la dernière version --> aller dans la case des commits --> fleches vers le bas --> mettre toujours 

---

# Prévision de la consommation électrique nationale (RTE éCO₂mix)

Prévoit, chaque veille à midi, la consommation électrique horaire de la France métropolitaine
pour les 24 heures du lendemain, afin d'aider le responsable de la prévision de RTE à faire
mieux que la prévision J-1 actuelle. Le cadrage complet est dans `docs/cahier-des-charges.md`.

Données : RTE, « Données éCO₂mix nationales consolidées et définitives » (plateforme ODRE),
Licence Ouverte v2.0. On n'utilise que les données définitives 2012-2025.
Elles ne sont pas dans le dépôt : un script les télécharge et vérifie leur empreinte.

## Lancer

```bash
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.lock
make reproduce        # télécharge (environ 30 Mo), coupe, entraîne, mesure : metrics.json ; 5 à 15 minutes (TabPFN)
make test             # les tests, environ une minute une fois les données téléchargées
```

`make reproduce` doit donner deux fois les mêmes chiffres, chez vous et chez l'équipe qui vous audite.
Si ce n'est pas le cas, l'un des quatre a bougé : données, code, graine, environnement.

## Où est quoi

| Dossier | Contenu |
|---|---|
| `docs/cahier-des-charges.md` | la décision servie, en six lignes puis en détail ; modifié par pull request |
| `docs/git-branches.md` | comment on travaille à plusieurs : branches, pull requests, revue, conflits, tags |
| `docs/resultats/` | les graphiques et le tableau de synthèse exportés par le notebook complet : c'est là qu'on lit ses résultats sur GitHub |
| `DECISIONS.md` | le journal : une entrée datée par décision, avec l'alternative rejetée |
| `data/README.md` | l'origine des données, la licence, l'empreinte SHA-256 |
| `src/energie/` | le code qui compte : `data`, `split`, `features`, `meteo`, `boosting`, `lourd`, `model`, `evaluate`, `compare` |
| `src/chargement_donnees.py` | la première exploration du jeu complet 2012-2026 (toutes les colonnes) |
| `src/chargement_meteo.py` | la température France : 13 villes pondérées par la population, Open-Meteo, hors `energie` pour l'instant |
| `batch/` | les scripts de traitement par lots : préparer, entraîner, prédire, évaluer |
| `notebooks/` | `01_exploration.ipynb`, `chargement_donnees.ipynb`, `projetDataEnergyForecast_propre.ipynb` (voir « Le notebook complet ») |
| `tests/` | contrat de schéma, coupe figée, absence de fuite, propriétés des modèles, robustesse, météo, notebooks |
| `app/interface/` | l'interface en quatre pages : données, liens, entraînement, TabPFN (`make interface`, voir « L'interface ») |
| `app/app.py` | une interface minimale : on choisit un jour, on voit notre prévision, celle de RTE et le réalisé |
| `config.yaml` | la graine, la période, la coupe par années, l'horizon, les retards, les colonnes interdites |
| `metrics.json`, `compare.json` | ce que `make reproduce` et `make compare` produisent |

## Le notebook complet

`notebooks/projetDataEnergyForecast_propre.ipynb` est le notebook du projet : téléchargement éCO₂mix, exploration, régressions linéaires, météo (Open-Meteo), gradient boosting, XGBoost et TabPFN, synthèse. Il est commité sans ses sorties (règle du dépôt) : on les régénère en l'exécutant, son tableau de synthèse est produit par le code, sans chiffre saisi à la main, et ses graphiques et ce tableau sont exportés dans `docs/resultats/` (à commiter après chaque exécution).

| Parties | Source des données | Règles |
|---|---|---|
| A et B (téléchargement, exploration) | le jeu complet éCO₂mix 2012-2026, toutes colonnes, téléchargé par le notebook (`data/raw/eco2mix_national.csv`, non haché) | descriptif seulement : aucun modèle, aucun choix de variable |
| C à G (modèles, météo, modèle lourd, synthèse) | `energie.data`, `energie.split`, `energie.features` : définitives 2012-2025, coupe figée de `config.yaml`, graine du projet | retards ≥ 36 h, ni production ni échanges ni prévision RTE en variables, test 2025 jamais lu |

La partie C contrôle ses chiffres contre `metrics.json` (même OLS, même validation 2024). La météo vient de `data/meteo_france.csv` (13 villes pondérées par la population). Le gradient boosting du notebook est celui de scikit-learn (`HistGradientBoostingRegressor`), exploratoire : le XGBoost et TabPFN du dépôt sont dans `energie.boosting` et `energie.lourd`. Les parties D et E utilisent la météo réalisée (ERA5), donc leurs résultats sont optimistes. Les parties F.4 et F.5 utilisent la météo prévue la veille ; F.5 compare les quatre modèles avec et sans calendrier, avec et sans météo.

## L'interface

```bash
make interface        # puis ouvrir http://localhost:8000
```

| Page | Ce qu'on y fait |
|---|---|
| Données | la consommation, la production par filière, les échanges et la météo de 2012 à 2024 ; la journée type |
| Liens | les corrélations à trois échelles, le nuage de points de deux grandeurs au choix, la thermosensibilité, l'autocorrélation |
| Entraînement | 4 modèles × 15 combinaisons de données : régression face au réalisé et face à RTE, meilleur et pire mois, contributions |
| TabPFN | pourquoi ce modèle, comment il fonctionne, ce que nous en faisons, une prévision expliquée, ses limites |

La page ne calcule aucun modèle : elle lit `app/interface/donnees/`, versionné. Pour refaire ces fichiers :
`pip install omfiles aiohttp && make interface-meteo` (météo détaillée), `make split`, `make interface-modeles` (1 à 2 h sans GPU), puis `make interface-donnees`.
2025, l'année du pli de test, n'y figure nulle part : `tests/test_interface.py` le vérifie, ainsi que l'accord avec `metrics.json`.
Les productions, les échanges, le vent et le soleil servent à explorer ; aucun modèle ne les reçoit.

## Les modèles

| Niveau | Modèle | Où | Quand |
|---|---|---|---|
| naïf | la consommation de la même heure une semaine avant | `energie.model.naive` | fait |
| meilleur | régression linéaire (OLS) : heure × type de jour, mois, consommations à J-2 et J-7 | `energie.model.baseline` | fait |
| meilleur + météo | la même OLS avec la température France : apprise sur l'observée, évaluée avec la prévue la veille | `energie.meteo.ols_meteo` | fait |
| XGBoost | des arbres sur le calendrier, les retards, la température et le niveau récent de la consommation | `energie.model.boosting`, détaillé dans `energie.boosting` | fait |
| lourd | TabPFN, un réseau de type Transformer déjà entraîné : il compare chaque heure à 3 × 1 000 heures de 2022-2023, avec les mêmes variables que le XGBoost | `energie.model.heavy`, détaillé dans `energie.lourd` | fait |
| référence | la prévision J-1 publiée par RTE, brute et corrigée de son écart moyen de l'année précédente | colonne `prevision_j1` | le seuil d'utilité à battre |

Sur la validation (2024, `metrics.json`) :

| Prévision | MAE | Biais moyen | Heures sous-estimées |
|---|---|---|---|
| Naïf (J-7) | 3 247 MW (6,5 %) | −163 MW | 49 % |
| OLS, sans température | 2 388 MW (4,8 %) | +860 MW | 38 % |
| OLS avec la température prévue la veille¹ | 1 814 MW (3,7 %) | +1 393 MW | 22 % |
| XGBoost avec la température prévue la veille² | 1 265 MW (2,6 %) | +838 MW | 28 % |
| **TabPFN avec la température prévue la veille²** | **1 114 MW (2,3 %)** | +154 MW | 49 % |
| Prévision J-1 de RTE, brute | 1 428 MW (2,9 %) | −1 146 MW | 82 % |
| **Prévision J-1 de RTE, corrigée** | **1 039 MW (2,1 %)** | −15 MW | 50 % |

¹ Sur les 8 336 heures qui ont une prévision météo archivée (à partir du 19 janvier 2024). Sur ces mêmes heures, l'OLS sans température fait 2 277 MW : la température retire 463 MW (IC 95 % [308 ; 638], bloc `meteo` de `metrics.json`).

² Sur 8 283 heures : la moyenne de température sur 72 h fait perdre deux jours de plus en janvier. Sur ces mêmes heures, l'OLS avec température fait 1 807 MW, la prévision de RTE 1 382 MW brute et 1 005 MW corrigée (bloc `lourd` de `metrics.json`).

L'OLS bat nettement le naïf (le test `test_gain_over_naive_is_not_luck` le vérifie par bootstrap sur les jours),
mais pas encore RTE, même avec la température. Il surestime maintenant 2024 de 1 400 MW : la consommation baisse depuis 2022 et l'OLS ne le sait pas (DECISIONS.md, 2026-12-18).
TabPFN corrige presque toute cette surestimation. Il gagne 694 MW sur l'OLS avec température (IC 95 % [586 ; 812]), 152 MW sur le XGBoost (IC [80 ; 224]) et 269 MW sur la prévision brute de RTE (IC [160 ; 373]). Il reste 109 MW derrière la prévision corrigée (IC [22 ; 200]) : DECISIONS.md, 2026-12-23.

TabPFN tourne sans carte graphique, en quelques minutes. Au premier lancement, il télécharge les poids publics de sa version 2 (Prior Labs) ; les données restent sur la machine.

Ses chiffres dépendent du nombre d'heures qu'on lui montre. Le dépôt en montre 3 × 1 000, pour que `make reproduce` tourne partout. Sur Colab avec un GPU T4, le notebook en montre 3 × 10 000 : TabPFN descend à 1 025 MW et fait jeu égal avec la prévision corrigée de RTE (+20 MW, IC [−68 ; +117], écart non établi).
La prévision brute de RTE est environ 1 100 MW sous le réalisé depuis 2023, de façon systématique (cahier des charges, section 3) :
la vraie barre est la prévision corrigée de cet écart, mesuré sur l'année précédente.

## Règles du dépôt

- Les notebooks importent `src/energie`, ils ne le recopient pas.
- Tout ce qui est appris (catégories, moyennes, coefficients) l'est sur le pli d'entraînement, jamais sur le jeu entier.
- La coupe est chronologique : entraînement 2012-2023, validation 2024, test 2025. Jamais de coupe aléatoire sur une série temporelle.
- Aucune variable postérieure à la veille midi : pas de production par filière, pas d'échanges, pas de prévision J, et `prevision_j1` n'est jamais une variable. `tests/test_leakage.py` le vérifie.
- Le jeu de test ne se lit qu'une fois, à `make compare`, quand la règle du champion est écrite dans `DECISIONS.md`.
- L'IA peut écrire du code ici ; à l'oral, vous devez pouvoir expliquer chaque ligne.

## Licence

Code : MIT. Données : RTE, éCO₂mix, Licence Ouverte v2.0 (Etalab), via la plateforme ODRE.
