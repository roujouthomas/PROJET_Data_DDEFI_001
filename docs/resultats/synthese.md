# Résultats du notebook complet

Fichier **généré** par `notebooks/projetDataEnergyForecast_propre.ipynb` (partie F) : ne pas le modifier à la main, relancer le notebook.
Mesures sur la validation 2024, entraînement 2012-2023, pli de test jamais lu. Météo réalisée (ERA5), donc optimiste.

| Modèle | MAE (MW) | MAE (%) | Biais (MW) | RMSE (MW) | Part sous-estimée | Heures |
|---|---:|---:|---:|---:|---:|---:|
| Naïf : même heure, 7 jours avant | 3246.8 | 6.48 | -162.5 | 4857.5 | 0.492 | 8781 |
| OLS : calendrier + retards 48 h et 168 h | 2388.0 | 4.77 | +860.4 | 3262.7 | 0.382 | 8781 |
| OLS : retards seuls (sans heure ni jour) | 2946.0 | 5.88 | -43.6 | 4067.4 | 0.484 | 8781 |
| Gradient boosting : calendrier + retards (sans météo) | 2107.8 | 4.21 | +583.9 | 3078.5 | 0.391 | 8781 |
| Gradient boosting : calendrier + retards + météo | 1514.4 | 3.02 | +1078.2 | 2051.8 | 0.254 | 8781 |
| Gradient boosting : météo seule | 4244.3 | 8.47 | +2688.6 | 5408.5 | 0.313 | 8781 |
| Prévision J-1 de RTE (brute) | 1428.3 | 2.85 | -1146.2 | 1765.8 | 0.816 | 8781 |
| Prévision J-1 de RTE (corrigée de son écart) | 1039.4 | 2.07 | -15.3 | 1343.4 | 0.498 | 8781 |
| FUITE : OLS avec retard 24 h (inutilisable) | 1978.6 | 3.95 | +668.1 | 2619.5 | 0.371 | 8780 |

## Lecture

- OLS contre naïf : 26 % de MAE en moins.
- Retard 24 h interdit : +409 MW de MAE gagnés à tort (fuite).
- Météo dans le gradient boosting : +593 MW de MAE gagnés.
- Gradient boosting avec météo contre OLS : 37 % de MAE en moins.
- Gradient boosting avec météo ne bat pas la prévision J-1 de RTE corrigée (1514 MW contre 1039 MW), avec une météo réalisée (optimiste) et sur une seule année.

## Graphiques

![Synthèse : MAE par modèle](f_synthese_mae.png)

![Gradient boosting sur la validation](e1_gradient_boosting_validation.png)

![Thermosensibilité](d3_thermosensibilite.png)

![Démonstration de la fuite (production)](c1_fuite_production.png)
