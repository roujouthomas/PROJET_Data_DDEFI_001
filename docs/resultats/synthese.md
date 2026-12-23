# Résultats du notebook complet

Fichier **généré** par `notebooks/projetDataEnergyForecast_propre.ipynb` (partie G) : ne pas le modifier à la main, relancer le notebook.
Mesures sur la validation 2024, entraînement 2012-2023, pli de test jamais lu. Météo réalisée (ERA5), donc optimiste.
TabPFN v2 sans GPU, 3 contextes de 1000 heures : ses chiffres changent avec la taille du contexte.

| Modèle | MAE (MW) | MAE (%) | Biais (MW) | RMSE (MW) | Part sous-estimée | Heures |
|---|---:|---:|---:|---:|---:|---:|
| Naïf : même heure, 7 jours avant | 3246.8 | 6.48 | -162.5 | 4857.5 | 0.492 | 8781 |
| OLS : calendrier + retards 48 h et 168 h | 2388.0 | 4.77 | +860.4 | 3262.7 | 0.382 | 8781 |
| OLS : retards seuls (sans heure ni jour) | 2946.0 | 5.88 | -43.6 | 4067.4 | 0.484 | 8781 |
| Gradient boosting : calendrier + retards (sans météo) | 2107.8 | 4.21 | +583.9 | 3078.5 | 0.391 | 8781 |
| Gradient boosting : calendrier + retards + météo | 1516.8 | 3.03 | +1068.2 | 2061.4 | 0.254 | 8781 |
| Gradient boosting : météo seule | 4230.8 | 8.44 | +2616.1 | 5374.7 | 0.317 | 8781 |
| XGBoost : calendrier + retards + météo | 1312.0 | 2.62 | +605.9 | 1838.7 | 0.364 | 8781 |
| XGBoost : + niveau récent | 1250.7 | 2.50 | +641.1 | 1775.0 | 0.327 | 8781 |
| TabPFN : + niveau récent | 1146.9 | 2.29 | -1.3 | 1594.9 | 0.529 | 8781 |
| Prévision J-1 de RTE (brute) | 1428.3 | 2.85 | -1146.2 | 1765.8 | 0.816 | 8781 |
| Prévision J-1 de RTE (corrigée de son écart) | 1039.4 | 2.07 | -15.3 | 1343.4 | 0.498 | 8781 |
| FUITE : OLS avec retard 24 h (inutilisable) | 1978.6 | 3.95 | +668.1 | 2619.5 | 0.371 | 8780 |

## Lecture

- OLS contre naïf : 26 % de MAE en moins.
- Retard 24 h interdit : +409 MW de MAE gagnés à tort (fuite).
- Météo dans le gradient boosting : +591 MW de MAE gagnés.
- Gradient boosting avec météo contre OLS : 36 % de MAE en moins.
- Avec la météo prévue la veille, le meilleur modèle lourd est « TabPFN : + niveau récent » : 1114 MW de MAE.
- Écart avec l'OLS météo : -694 [-812 ; -586] MW ; avec RTE corrigée : +108 [+22 ; +200] MW (IC à 95 %).
- TabPFN contre XGBoost (+ niveau récent) : -152 [-225 ; -80] MW.
- XGBoost, par rapport à horloge + retards + météo : sans météo +680 MW de MAE, sans horloge +855 MW.
- TabPFN, par rapport à horloge + retards + météo : sans météo +934 MW de MAE, sans horloge +970 MW.
- Gradient boosting avec météo ne bat pas la prévision J-1 de RTE corrigée (1517 MW contre 1039 MW), avec une météo réalisée (optimiste) et sur une seule année.

## Avec la météo prévue la veille (partie F.4)

| Modèle | MAE (MW) | MAE (%) | Biais (MW) | Coût des écarts (M€) | Écart avec l'OLS météo (MW) | Écart avec RTE corrigée (MW) |
|---|---:|---:|---:|---:|---:|---:|
| OLS : calendrier + retards 48 h et 168 h | 2266.6 | 4.62 | 1003.6 | 306.1 | +459 [+301 ; +628] | +1261 [+1082 ; +1457] |
| OLS + météo (dépôt) | 1807.4 | 3.69 | 1385.1 | 226.7 | référence | +802 [+682 ; +928] |
| Gradient boosting : calendrier + retards + météo | 1537.8 | 3.14 | 1209.3 | 191.9 | -270 [-366 ; -173] | +533 [+421 ; +654] |
| XGBoost : calendrier + retards + météo | 1278.7 | 2.61 | 732.0 | 167.8 | -529 [-626 ; -440] | +274 [+174 ; +383] |
| XGBoost : + niveau récent | 1265.6 | 2.58 | 838.7 | 162.6 | -542 [-640 ; -450] | +260 [+162 ; +371] |
| TabPFN : + niveau récent | 1113.6 | 2.27 | 154.0 | 160.5 | -694 [-812 ; -586] | +108 [+22 ; +200] |
| Prévision J-1 de RTE (brute) | 1382.5 | 2.82 | -1108.9 | 238.0 | -425 [-568 ; -297] | +377 [+324 ; +427] |
| Prévision J-1 de RTE (corrigée de son écart) | 1005.2 | 2.05 | 22.0 | 148.4 | -802 [-928 ; -682] | référence |

## Mêmes variantes pour tous les modèles : MAE en MW (partie F.5)

| Variables | OLS | Gradient boosting | XGBoost | TabPFN |
|---|---:|---:|---:|---:|
| Retards seuls (ni horloge, ni météo) | 2722 | 2536 | 2546 | 2557 |
| Météo seule (ni horloge, ni retards) | 4678 | 4211 | 4242 | 3780 |
| Retards + météo (sans horloge) | 2501 | 2149 | 2134 | 2054 |
| Horloge + retards (sans météo) | 2267 | 1993 | 1958 | 2018 |
| Horloge + retards + météo | 1867 | 1538 | 1279 | 1084 |
| Horloge + retards + météo + niveau récent | 1703 | 1367 | 1266 | 1114 |

![Variantes](f5_variantes.png)

## Graphiques

![Modèles lourds](f4_modeles_lourds.png)

![XGBoost : valeurs SHAP](f2_xgboost_shap.png)

![Synthèse : MAE par modèle](f_synthese_mae.png)

![Gradient boosting sur la validation](e1_gradient_boosting_validation.png)

![Thermosensibilité](d3_thermosensibilite.png)

![Démonstration de la fuite (production)](c1_fuite_production.png)
