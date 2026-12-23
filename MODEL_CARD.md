# Fiche de modèle (model card)

D'après Mitchell et al. (2019), « Model Cards for Model Reporting ». Version 2 (23/12/2026) : le modèle lourd, TabPFN. La version 1 décrivait l'OLS de référence ; ses chiffres restent dans le tableau des résultats.

**Statut** : modèle lourd du projet, mesuré sur la validation 2024. Le champion n'est pas encore choisi et le test 2025 n'a pas été lu.

## Le modèle

| | |
|---|---|
| Modèle | TabPFN version 2 (Prior Labs, poids publics) : un réseau de type Transformer déjà entraîné sur des jeux de données synthétiques. Il n'est pas réentraîné ici : on lui montre des heures passées (le contexte), il prévoit une nouvelle heure en la comparant à elles |
| Réglages | 3 tirages de 1 000 heures dans 2022-2023, prévision moyenne des trois, graine 20261015, calcul sur le processeur (`config.yaml`, bloc `modele_lourd`). Années du contexte choisies par validation croisée temporelle dans 2012-2023 ; taille fixée par le temps de calcul |
| Code | `src/energie/lourd.py`, `energie.model.heavy` |
| Licence | Poids de la version 2 : Prior Labs License (Apache 2.0 avec obligation de citer Prior Labs) ; code `tabpfn` : Apache 2.0. Les versions suivantes du modèle sont réservées à un usage non commercial |
| Usage prévu | Proposer au responsable de la prévision de RTE, la veille à midi, une consommation horaire nationale pour le lendemain (horizon de 12 à 36 heures) |
| Usage exclu | Décision automatique sans contrôle humain ; prévision régionale ; prévision infrajournalière ; événements exceptionnels |
| Données | éCO₂mix définitif (RTE) et température France pondérée de 13 villes (Open-Meteo), voir `DATASHEET.md`. Coupe chronologique figée : entraînement 2012-2023 (104 988 heures, dont 3 000 au plus montrées au modèle), validation 2024, test 2025 |
| Variables | Heure, type de jour (semaine, samedi, dimanche ou férié), mois ; consommation 48 h et 168 h avant ; température et ses dérivées ; niveau récent (consommation moyenne des 7 et 28 jours connus à la décision, température aux heures des retards). La prévision de RTE n'est jamais une variable |
| Température | Observée (ERA5) dans le contexte, **prévue la veille** pour l'évaluation : c'est ce qu'on aurait à midi la veille |

## Résultats

Validation 2024, sur les 8 283 heures (sur 8 781) que tous les modèles couvrent : les prévisions météo archivées commencent le 19 janvier 2024. Source : `metrics.json`, bloc `lourd`. Intervalles à 95 % par bootstrap par blocs de jours.

| Prévision | MAE | Biais | Coût des écarts | TabPFN moins cette prévision |
|---|---|---|---|---|
| OLS sans température (version 1 de la fiche) | 2 267 MW (4,6 %) | +1 004 MW | 306 M€ | −1 153 MW [−1 338 ; −980] |
| OLS avec température | 1 807 MW (3,7 %) | +1 385 MW | 227 M€ | −694 MW [−812 ; −586] |
| XGBoost | 1 265 MW (2,6 %) | +838 MW | 163 M€ | −152 MW [−224 ; −80] |
| **TabPFN** | **1 114 MW (2,3 %)** | **+154 MW** | **160 M€** | |
| RTE J-1, brute | 1 382 MW (2,8 %) | −1 109 MW | 238 M€ | −269 MW [−373 ; −160] |
| RTE J-1, corrigée de son écart moyen de 2023 | 1 005 MW (2,1 %) | +22 MW | 148 M€ | +109 MW [+22 ; +200] |

TabPFN bat nos autres modèles et la prévision brute de RTE. **Il ne bat pas la prévision corrigée de RTE**, qui est la vraie barre. Le coût en euros est un ordre de grandeur, plutôt une borne haute (`DECISIONS.md`, 17/12).

## Équité : où le modèle se trompe-t-il le plus ?

Il n'y a pas de personnes dans les données. On regarde donc l'erreur selon le moment, sur les mêmes 8 283 heures (`make sousgroupes`).

| Groupe | Heures | MAE TabPFN | Biais TabPFN | MAE RTE corrigée |
|---|---|---|---|---|
| Hiver (décembre à février) | 1 686 | **1 677 MW** | +749 MW | 1 169 MW |
| Printemps | 2 207 | 1 205 MW | +273 MW | 1 025 MW |
| Été | 2 208 | 812 MW | +58 MW | 914 MW |
| Automne | 2 182 | 891 MW | −329 MW | 952 MW |
| Semaine | 5 711 | 1 186 MW | +172 MW | 1 016 MW |
| Samedi | 1 176 | 818 MW | +88 MW | 942 MW |
| Dimanche ou férié | 1 396 | 1 065 MW | +135 MW | 1 015 MW |
| 0 h à 5 h | 2 067 | 935 MW | +146 MW | 803 MW |
| 6 h à 11 h | 2 070 | 1 247 MW | +239 MW | 1 144 MW |
| 12 h à 17 h | 2 070 | 1 186 MW | +74 MW | 1 120 MW |
| 18 h à 23 h | 2 076 | 1 086 MW | +157 MW | 954 MW |

L'hiver est le point faible : l'erreur y est deux fois celle de l'été, alors que c'est la saison où la consommation est la plus forte. Les deux pires mois sont janvier (2 404 MW, biais +2 275 MW, sur 246 heures seulement) et décembre (2 053 MW). En été, en automne et le samedi, la MAE de TabPFN est plus basse que celle de RTE corrigée ; ces écarts par groupe n'ont pas d'intervalle de confiance, donc on ne conclut pas.

## Limites connues

- Il ne voit que des heures de 2022-2023, donc peu de grands froids.
- Une seule année de validation, à laquelle manquent les trois premières semaines de janvier.
- C'est une boîte noire, plus difficile à expliquer qu'une OLS ou des arbres.
- Le résultat dépend de la taille du contexte. Avec 3 × 10 000 heures sur une carte graphique (notebook, Colab), la MAE descend à 1 025 MW et l'écart avec RTE corrigée n'est plus établi (+20 MW [−68 ; +117]). La configuration officielle reste 3 × 1 000 heures, que tout le monde peut relancer.
- Sans prévision météo pour l'heure visée, il ne donne pas de prévision.
- Le calcul prend quelques minutes sans carte graphique, et le premier lancement télécharge les poids. Les données restent sur la machine.

## Surveillance

À faire au jalon 3 : `MONITORING.md`. L'erreur en hiver et le biais sont les deux mesures à suivre en premier.
