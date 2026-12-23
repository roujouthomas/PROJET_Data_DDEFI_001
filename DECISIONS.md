# Journal des décisions

Une entrée par décision, datée, avec l'alternative rejetée et la raison. L'équipe qui vous audite lit ce fichier avant le code.
Une décision sans alternative n'est pas une décision, c'est un constat.

## 2026-11-23 · Données : les définitives 2012-2025 seulement, empreinte sur le fichier horaire

- Décision : on télécharge par script l'export ODRE filtré sur les données définitives du 1er janvier 2012 au 31 décembre 2025, on l'agrège par heure, et on fige l'empreinte SHA-256 du fichier horaire.
- Alternative rejetée : garder aussi les données consolidées de 2026. Rejetée : RTE les révise encore, l'empreinte changerait chaque mois et `make reproduce` ne donnerait plus les mêmes chiffres.
- Preuve : `src/energie/data.py` ; `data/sha256.txt` ; `tests/test_data.py`. Un téléchargement neuf redonne la même empreinte et le même `metrics.json`.

## 2026-11-23 · Coupe chronologique : 2012-2023, 2024, 2025

- Décision : entraînement 2012-2023, validation 2024, test 2025, par années civiles en heure de Paris. Le test ne se lit qu'une fois, au jalon 2.
- Alternative rejetée : la coupe aléatoire du gabarit. Rejetée : sur une série temporelle, elle met dans l'entraînement l'heure qui suit une heure de validation, donc le modèle verrait le futur.
- Preuve : `config.yaml`, `split` ; `tests/test_split.py` fige les empreintes des plis et vérifie l'ordre chronologique.
- 2020 (confinements) : voir l'entrée du 2026-11-25.

## 2026-11-23 · Horizon de 36 heures, retards de 48 et 168 heures

- Décision : la prévision se fait la veille à midi pour les 24 heures du lendemain, donc jusqu'à 36 heures d'avance. Une consommation passée n'entre que si elle a au moins 36 heures. On prend la même heure 48 h (J-2) et 168 h (J-7) avant.
- Alternative rejetée : le retard de 24 h (la veille, même heure). Rejetée : pour prévoir 23 h le jour J, la consommation de 23 h la veille n'est pas encore connue à midi. Ce serait une fuite.
- Preuve : `config.py` refuse un retard plus court que l'horizon ; `tests/test_leakage.py` modifie les données des 36 dernières heures et vérifie que les variables ne bougent pas.

## 2026-11-23 · Colonnes interdites : production, échanges, prévision J ; la prévision J-1 de RTE est la référence

- Décision : la production par filière, les échanges et la prévision J ne sont jamais des variables. La prévision J-1 de RTE n'est pas une variable non plus : c'est le seuil d'utilité à battre.
- Alternative rejetée : utiliser la prévision J-1 de RTE comme variable. Rejetée : notre modèle recopierait RTE au lieu de l'améliorer, et on ne pourrait plus mesurer ce qu'il apporte.
- Preuve : `config.yaml`, `excluded_features` ; `split_xy` refuse les colonnes interdites.

## 2026-11-23 · Naïf J-7, meilleur OLS

- Décision : le modèle naïf prévoit la consommation de la même heure une semaine avant. Le meilleur modèle est une régression linéaire (OLS) sur l'heure croisée avec le type de jour (semaine, samedi, dimanche ou férié), le mois et les retards de 48 h et 168 h.
- Alternative rejetée : la moyenne de l'entraînement comme modèle naïf. Rejetée : elle ignore le cycle de la journée et de la semaine, la barre serait trop basse.
- Résultat sur la validation 2024 : naïf 3 247 MW de MAE, OLS 2 388 MW, prévision J-1 de RTE 1 428 MW (`metrics.json`).
- À discuter : le lundi de Pentecôte est compté férié, alors qu'il est souvent travaillé depuis 2005 (journée de solidarité).

## 2026-11-23 · Coût asymétrique : pas de chiffre tant qu'il n'est pas sourcé

- Décision : `ratio_cout_sous_sur` vaut `null` dans `config.yaml`. Le coût asymétrique n'est pas calculé tant qu'on n'a pas estimé le rapport à partir des prix de règlement des écarts publiés par RTE.
- Alternative rejetée : mettre un rapport « raisonnable » au hasard. Rejetée : un chiffre inventé n'est pas une hypothèse, c'est une erreur.

## 2026-11-25 · Heure de décision : la veille à midi

- Décision : la prévision est publiée la veille à midi pour les 24 heures du lendemain. C'est un choix de conception de notre persona, qui fixe l'horizon (12 à 36 h) et la règle anti-fuite.
- Alternative rejetée : décider le soir (18 h). Rejetée : moins de temps pour programmer les moyens du lendemain, et un gain de six heures de données seulement.

## 2026-11-25 · 2020 reste dans l'entraînement, son effet sera mesuré

- Décision : on garde 2020 dans le pli d'entraînement. Au jalon 2, on réentraîne l'OLS sans 2020 et on compare la MAE de validation.
- Alternative rejetée : retirer 2020 d'office. Rejetée : on perdrait une année entière sur une impression, sans mesurer si elle dégrade vraiment le modèle.

## 2026-11-25 · Le biais de RTE est un décalage systématique : on compare aussi à RTE corrigée

- Constat : depuis 2023, la prévision J-1 de RTE est environ 1 100 MW sous la consommation publiée. La prévision du jour même a le même écart, à chaque trimestre, y compris dans les données consolidées de 2026 : c'est un décalage de définition, pas une erreur de prévision.
- Décision : `metrics.json` donne aussi la prévision RTE corrigée de son écart moyen de l'année précédente (1 039 MW de MAE en 2024, contre 1 428 MW brute). C'est la barre qu'on se fixe.
- Alternative rejetée : ne comparer qu'à la prévision brute. Rejetée : notre modèle la battrait en partie grâce à ce décalage, pas grâce à une meilleure prévision.
- Preuve : `src/energie/evaluate.py`, `rte_bias_previous_year` ; cahier des charges, section 3.

## 2026-11-25 · Plan : OLS au jalon 2, XGBoost au rendu final

- Décision : naïf J-7 ; meilleur = OLS (jalon 2, 29 janvier) ; lourd = XGBoost (rendu final), comparé à l'OLS avec des intervalles de confiance. Demandé par le professeur dans sa relecture du 24/11.
- Alternative rejetée : régression régularisée en naïf, XGBoost en meilleur et réseau de neurones (Transformer, CNN, TabPFN) en lourd, proposée dans le cahier le 23/11. Rejetée : le jalon 2 attend une OLS, et un réseau de neurones ne se justifie qu'après avoir montré ce que XGBoost n'arrive pas à faire. Il reste une piste si le temps le permet.

## 2026-11-25 · Température : Open-Meteo, observée pour apprendre, prévue pour évaluer

- Décision : température horaire Open-Meteo (CC BY 4.0). Observée (réanalyse ERA5) pour l'entraînement 2012-2023 ; prévue la veille (prévisions archivées) pour évaluer 2024 et 2025, en plus de l'observée.
- Alternatives rejetées : la température quotidienne régionale d'ODRE (seulement depuis 2016, au pas journalier) ; les stations Météo-France en source principale (un fichier par département, des stations qui ouvrent et ferment), gardées comme contrôle.
- À faire au jalon 2 : choisir les villes et leurs poids, vérifier heure par heure la couverture des prévisions archivées (des trous existent début 2024).

## 2026-12-04 · Température France : 13 villes pondérées par la population

- Décision (répond au « À faire » de l'entrée précédente) : une grande ville par région métropolitaine (13 régions, Corse comprise), moyenne pondérée par la population régionale INSEE 2021. On en dérive une température lissée (demi-vie 24 h, inertie des bâtiments) et des degrés-jours (chauffage sous 15 °C, climatisation au-dessus de 20 °C).
- Alternatives rejetées :
  - Paris seule (ce que faisait le notebook Colab avant le 2026-12-09) : Paris ne pèse qu'environ 18 % de la population, et une vague de froid sur l'Est ou le Sud lui échappe ;
  - la moyenne simple des villes : elle donnerait à Ajaccio le même poids qu'à Paris ;
  - pondérer par la consommation régionale d'électricité (éCO₂mix régional) : plus juste pour le chauffage électrique, mais un second téléchargement lourd ; gardée comme amélioration, avec des poids calculés sur le pli d'entraînement seulement.
- Reste à faire : les prévisions de la veille (Previous Runs API) pour l'évaluation 2024-2025, avec les mêmes villes et les mêmes poids.
- Preuve : `src/chargement_meteo.py` ; `tests/test_meteo.py` (poids, renormalisation si une ville manque, causalité du lissage).

## 2026-12-09 · Le notebook Colab passe sur le pipeline

- Décision : `notebooks/projetDataEnergyForecast_propre.ipynb` garde ses parties A et B (téléchargement du jeu complet 2012-2026 et exploration, descriptives) et mesure tous ses modèles (parties C à F) sur les plis de `energie.split` : entraînement 2012-2023, validation 2024, retards de 48 h et 168 h, graine de `config.yaml`. La météo vient de `src/chargement_meteo.py` (13 villes pondérées). Le pli de test 2025 n'est jamais lu. Le gradient boosting du notebook (`HistGradientBoostingRegressor`) règle son nombre d'itérations par validation croisée temporelle sur l'entraînement seulement ; il reste exploratoire, le modèle lourd est le XGBoost du jalon 3.
- Alternative rejetée : garder les coupes du Colab (entraînement jusqu'en 2024, validation 2025, test de janvier à août 2026, tout en consolidé). Rejetée : le test était relu à chaque exécution, les données de 2026 sont encore révisées par RTE, et les chiffres ne se comparaient ni à `metrics.json` ni à la prévision RTE corrigée du dépôt.
- Retiré du notebook, car contraire aux garde-fous : le retard de 24 h comme variable (gardé seulement pour chiffrer la fuite, partie C.5) ; `prevision_j1` comme variable ; les échanges avec les pays voisins ; les projections sur 2026. Les anciens essais sont dans l'historique Git.
- Limite connue : la température est la météo réalisée (ERA5), pas la prévision de la veille ; les résultats avec météo sont optimistes tant que l'évaluation sur prévisions archivées n'est pas faite.
- Preuve : la partie C.3 du notebook vérifie ses chiffres contre `metrics.json` ; `tests/test_notebooks.py` vérifie que les notebooks sont sans sorties, que le notebook complet passe par `energie`, utilise la graine du projet et ne lit jamais le pli de test.

## 2026-12-17 · Coût d'une erreur : 21,5 € le MWh sous-estimé, 14,3 € le MWh surestimé

- Décision : on chiffre une erreur de prévision au prix qu'elle coûte au système. Un MWh sous-estimé est trouvé en temps réel sur le mécanisme d'ajustement au lieu d'être acheté la veille : son surcoût est le prix moyen pondéré des ajustements à la hausse moins le prix spot. Un MWh surestimé, acheté au spot, est revendu à la baisse : son surcoût est le prix spot moins le prix moyen pondéré à la baisse. Moyennés sur les 8 784 heures de 2024 (année de validation) : **21,5 €/MWh sous-estimé, 14,3 €/MWh surestimé**, soit `ratio_cout_sous_sur` = 1,51. Les deux prix sont dans `config.yaml` (`cout_mwh_eur`), le coût des écarts de chaque modèle dans `metrics.json` (`cout_ecarts_meur`).
- Sources : RTE, Portail Services, « Marché > Énergie d'équilibrage > Prix » (fichiers mensuels au pas de 30 minutes, téléchargement libre) ; Ember, « European wholesale electricity price data » (prix day-ahead horaires de la France, données ENTSO-E, CC BY 4.0). `make couts` refait le calcul et vérifie l'empreinte du fichier horaire (`data/sha256_prix.txt`).
- Résultat sur la validation 2024 : naïf 516 M€, OLS 348 M€, prévision J-1 de RTE 261 M€ brute et 164 M€ corrigée de son écart de 2023. **L'OLS coûte 87 M€ de plus que la prévision brute de RTE, et 184 M€ de plus que la prévision corrigée** : c'est la barre à franchir, en euros.
- Limites : (1) c'est une borne haute ; toute l'erreur de la prévision de la veille n'est pas réglée au prix des ajustements, les acteurs se rééquilibrent en partie en infrajournalier. Seul l'écart entre modèles est à lire, pas le niveau. (2) Les prix d'ajustement ont des pointes extrêmes : en coupant les 1 % extrêmes de chaque côté, le rapport tombe à 1,27 (19,6 € contre 15,4 €). (3) Avec le prix de chaque heure au lieu de la moyenne annuelle, les coûts montent (OLS 560 M€, RTE corrigée 216 M€) : les erreurs tombent plus souvent aux heures où l'ajustement est cher. Le classement des modèles ne change pas.
- Alternative rejetée : le prix de règlement des écarts (PRE) des responsables d'équilibre. Rejetée : il inclut des incitations pour les acteurs de marché, alors que notre commanditaire est RTE, qui paie l'énergie d'ajustement.
- Remplace l'entrée du 2026-11-23 (« pas de chiffre tant qu'il n'est pas sourcé ») : le chiffre est maintenant sourcé.

## 2026-12-17 · 2020 reste dans l'entraînement : la retirer dégrade l'OLS

- Décision : on garde 2020, comme prévu le 2026-11-25, maintenant que l'effet est mesuré. Retirer l'année entière dégrade la MAE de validation 2024 de **+37 MW** (2 425 contre 2 388 MW), IC à 95 % [+23 ; +51] par bootstrap par blocs de jours : l'écart est établi. Retirer seulement le premier confinement (17 mars au 10 mai 2020) la dégrade aussi, de +17 MW [+7 ; +27]. Le coût des écarts bouge peu (350 M€ sans 2020 contre 348 M€).
- Lecture : l'OLS surestime déjà 2024 (biais +860 MW), parce que la consommation a baissé depuis 2022 (sobriété, prix). Les heures basses de 2020 tirent les prévisions vers le bas ; sans elles, le biais monte à +974 MW. 2020 n'aide donc pas parce qu'elle ressemble à 2024, mais parce qu'elle compense en partie un niveau trop haut : la vraie piste est de traiter la baisse post-2022 (tendance, ou poids plus fort aux années récentes), pas de retirer des années.
- Preuve : `make sans2020` (module `src/energie/sans_2020.py`) refait les trois entraînements et les intervalles, sur la validation seulement ; le test n'est pas lu.
- Alternative rejetée : retirer 2020 « parce que c'est une année anormale ». Rejetée : la mesure dit le contraire.

## 2026-12-18 · Température dans l'OLS : apprise sur l'observée, évaluée avec la prévue la veille

- Décision : l'OLS reçoit la température France pondérée (13 villes, entrée du 2026-12-04), sa version lissée, les degrés de chauffage et de climatisation, et les degrés de chauffage croisés avec l'heure. Il apprend sur la météo observée (ERA5, 2012-2023) et il est évalué sur la validation 2024 avec la **température prévue la veille** (Open-Meteo, API Previous Runs, `temperature_2m_previous_day1`), comme demandé par le professeur le 18/12. Le modèle `ols_meteo` est entraîné par `make train` et évalué par `make metrics` : ses chiffres sont dans `metrics.json` (modèle `ols_meteo`, et bloc `meteo` pour la comparaison sur les heures communes). Module `src/energie/meteo.py`.
- Les températures France horaires sont **versionnées** dans `data/meteo_france.csv` (3,7 Mo, empreinte dans `data/sha256_meteo.txt`) : `make reproduce` ne dépend pas d'Open-Meteo, et donne les mêmes chiffres même si ERA5 est révisée. `make meteo` reconstruit le fichier depuis les API (une dizaine de minutes) et vérifie l'empreinte. Alternative rejetée : télécharger la météo dans `make reproduce`, ce qui ajoute 70 requêtes à une API gratuite, avec un quota, dans chaque CI.
- Couverture : pas de prévision archivée avant le 19 janvier 2024 à 12 h UTC. Tous les modèles sont donc comparés sur les mêmes 8 336 heures sur 8 781.
- Piège trouvé et corrigé : la source des prévisions est en moyenne **0,64 °C plus chaude** que la réanalyse ERA5 (jusqu'à plus de 1 °C les soirs d'été). Sans correction, l'OLS lisait ce décalage comme un temps plus doux et paraissait meilleur avec la météo prévue qu'avec l'observée (1 554 contre 1 808 MW), ce qui est impossible. On mesure le décalage par mois et par heure sur **2023**, une année d'entraînement (analyse du même modèle de prévision moins ERA5), et on le retire des prévisions 2024. Aucune information de la validation n'est utilisée.
- Résultat (validation 2024, 8 336 heures communes) :
  - OLS sans météo : MAE 2 277 MW, coût des écarts 310 M€ ;
  - **OLS avec la température prévue la veille : MAE 1 814 MW, 229 M€**, soit −463 MW (IC 95 % [−638 ; −308]) et environ −80 M€ ;
  - OLS avec la température observée : 1 808 MW ; l'écart avec la prévue (+6 MW, IC [−21 ; +32]) n'est pas établi : l'erreur de la prévision météo (environ 0,75 °C en valeur absolue) pèse peu à côté du biais de l'OLS ;
  - prévision J-1 de RTE : 1 392 MW et 241 M€ brute, 1 010 MW et 150 M€ corrigée. **RTE reste devant en MAE** (l'OLS fait +422 MW, IC [+295 ; +551]). En euros, l'OLS avec météo coûte un peu moins que la prévision brute de RTE (229 contre 241 M€), parce que RTE sous-estime, ce qui coûte plus cher par MWh, mais il reste loin de la prévision corrigée (150 M€).
- Ce qui reste : l'OLS avec météo surestime 2024 de **+1 393 MW** en moyenne. C'est maintenant le premier levier (piste 3 du professeur : tendance ou poids plus fort aux années récentes, pour la baisse de consommation depuis 2022).
- Limites : (1) le lissage de la température prévue est calculé sur la série prévue ; en production, le passé observé serait connu et le lissage un peu meilleur. (2) `previous_day1` a une échéance d'environ 24 à 48 h, un peu plus longue que nos 12 à 36 h : c'est prudent. (3) Le décalage de source est mesuré sur une seule année (2023).
- Alternative rejetée : évaluer seulement avec la météo observée. Rejetée : la température du lendemain n'est pas connue à la décision, le score serait optimiste par construction.

## 2026-12-23 · Modèle lourd : TabPFN ; le XGBoost devient l'étape intermédiaire

- Décision : `heavy()` est **TabPFN** (version 2, poids publics), un réseau de type Transformer déjà entraîné sur des jeux de données synthétiques. Il reçoit en contexte des heures passées et prévoit par comparaison avec elles. Remplace le plan du 2026-11-25 (« lourd = XGBoost »), qui demandait de montrer d'abord ce que XGBoost n'arrive pas à faire.
- Ce que XGBoost n'arrive pas à faire : corriger la surestimation de 2024. Avec le niveau récent et un poids plus fort sur les dernières années, son biais reste de +838 MW ; celui de TabPFN est de +154 MW, et l'écart de MAE entre les deux est établi.
- Variables, communes aux deux modèles : calendrier, retards de 48 h et 168 h, température (observée pour apprendre, prévue la veille pour évaluer) et **niveau récent** (consommation moyenne des 7 et 28 jours connus à la décision, température aux heures des retards).
- Réglages, choisis par validation croisée temporelle (3 plis) **dans 2012-2023 seulement** et figés dans `config.yaml` ; `make regler` refait les deux recherches :
  - TabPFN : heures du contexte tirées dans les 2 dernières années (1 292 MW, contre 1 304 pour 4 ans et 1 341 pour toutes) ; 3 tirages de 1 000 heures, taille fixée par le temps de calcul et non par une recherche ;
  - XGBoost : profondeur 8, poids divisé par deux tous les 4 ans, 259 arbres (arrêt précoce).
- Résultat (validation 2024, météo prévue la veille, 8 283 heures communes, bloc `lourd` de `metrics.json`) :

| Modèle | MAE | Biais | Coût des écarts | TabPFN moins ce modèle, IC 95 % |
|---|---|---|---|---|
| OLS avec température | 1 807 MW | +1 385 MW | 227 M€ | −694 MW [−812 ; −586] |
| XGBoost | 1 265 MW | +838 MW | 163 M€ | −152 MW [−224 ; −80] |
| **TabPFN** | **1 114 MW** | +154 MW | 160 M€ | |
| RTE J-1, brute | 1 382 MW | −1 109 MW | 238 M€ | −269 MW [−373 ; −160] |
| RTE J-1, corrigée | 1 005 MW | +22 MW | 148 M€ | +109 MW [+22 ; +200] |

- Lecture : TabPFN bat nos autres modèles et la prévision brute de RTE. **La prévision corrigée de RTE reste devant.** En euros, TabPFN et XGBoost sont presque à égalité : le XGBoost surestime, ce qui coûte moins cher par MWh.
- Taille du contexte : la configuration du dépôt est 3 × 1 000 heures, sans carte graphique, pour que `make reproduce` donne les mêmes chiffres partout. Avec 3 × 10 000 heures sur un GPU T4 (notebook, Colab, 23/12), TabPFN fait 1 025 MW et l'écart avec RTE corrigée n'est plus établi (+20 MW [−68 ; +117]). La configuration du champion est à fixer avant d'ouvrir le test 2025.
- Reproductibilité : calcul toujours sur le processeur, même sur une machine qui a une carte graphique ; deux calculs donnent la même prévision. Le prix à payer : `make reproduce` passe d'une minute à plusieurs, dépend de PyTorch et télécharge les poids au premier lancement.
- Limites : TabPFN est une boîte noire, plus difficile à expliquer que des arbres ; il ne voit que 2022-2023, donc peu de grands froids ; une seule année de validation.
- Alternatives rejetées :
  - garder XGBoost comme modèle lourd : plus rapide et plus lisible, mais moins précis, l'écart est établi ;
  - la version 3.5 de TabPFN : elle demande un compte et une clé, donc l'équipe qui audite ne pourrait pas relancer `make reproduce` telle quelle ;
  - arrêter l'entraînement du XGBoost sur la validation 2024 : elle servirait à la fois à régler et à mesurer, le score serait optimiste.
- Garde-fou : `make compare` refuse de tourner tant que la règle du champion ci-dessous est le texte à trous. Avant, la présence du titre suffisait, et seul `heavy()` non écrit gardait le test 2025 fermé.
- Preuve : `src/energie/lourd.py`, `src/energie/boosting.py` ; `tests/test_lourd.py`, `tests/test_boosting.py`.

## 2026-12-23 · Interface : une page statique qui lit des prévisions déjà calculées

- Décision : l'interface complète est dans `app/interface/` (HTML, CSS et JavaScript, sans bibliothèque). Elle lit des fichiers JSON versionnés, écrits par `energie.interface_export`. Les 60 entraînements qu'elle compare (4 modèles × 15 combinaisons de données) sont faits d'avance par `energie.interface_modeles`, avec le protocole de la partie F.5 du notebook.
- Alternative rejetée : tout faire dans Streamlit (`app/app.py`), avec les modèles relancés à la demande. Rejetée : TabPFN met plusieurs minutes par combinaison sans carte graphique, la page serait inutilisable. `app/app.py` reste pour voir un jour précis.
- Contributions : valeurs de Shapley par permutations, la même méthode pour les 4 modèles, avec les 7 températures regroupées en un seul facteur. Les SHAP propres à XGBoost ne se compareraient pas à ceux de TabPFN.
- 2025 n'entre ni dans l'exploration ni dans les prévisions : le test reste fermé.
- Preuve : `tests/test_interface.py` (accord avec `metrics.json`, aucune date de 2025, contributions qui s'additionnent).

## À écrire avant `make compare` (jalon 2)

- **Règle du champion** : [quel modèle gagne, sur quelle métrique, avec quel intervalle, et ce qu'on fait en cas d'égalité]. Tant que ce titre n'est pas écrit ici, `make compare` refuse de tourner.
