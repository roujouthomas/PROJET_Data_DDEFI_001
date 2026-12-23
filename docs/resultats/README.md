# Résultats du notebook complet

Ce dossier reçoit les graphiques et le tableau que `notebooks/projetDataEnergyForecast_propre.ipynb` exporte à la fin de son exécution. Le notebook, lui, est commité sans sorties (règle du dépôt, `docs/git-branches.md`) : GitHub n'y affiche donc ni résultats ni graphes, et c'est ici qu'on les lit.

| Fichier | Contenu | Produit par |
|---|---|---|
| `synthese.md` | les tableaux de tous les modèles sur la validation 2024, la lecture, les graphiques | partie G |
| `f_synthese_mae.png` | la MAE de chaque modèle, avec la barre à battre (prévision J-1 de RTE corrigée) | partie G |
| `f5_variantes.png` | les quatre modèles avec et sans calendrier, avec et sans météo | partie F.5 |
| `f4_modeles_lourds.png` | XGBoost, TabPFN et RTE corrigée : deux semaines de prévision, erreur par mois | partie F.4 |
| `f2_xgboost_shap.png` | l'effet moyen de chaque variable sur la prévision du XGBoost | partie F.2 |
| `e1_gradient_boosting_validation.png` | prévision et réalisé, erreur par heure, importance des variables | partie E.1 |
| `d3_thermosensibilite.png` | consommation et température France | partie D.3 |
| `c1_fuite_production.png` | la démonstration de la fuite d'information (un mois d'exploration) | partie C.1 |

Les fichiers versionnés viennent d'une exécution sans carte graphique, avec TabPFN réglé comme dans `config.yaml` (3 × 1 000 heures). Sur Colab avec un GPU, le notebook montre 3 × 10 000 heures à TabPFN et ses chiffres sont meilleurs (1 025 MW au lieu de 1 114).

Ces fichiers n'existent qu'après une exécution du notebook sur les vraies données. Pour les mettre à jour : exécuter le notebook en entier (Colab ou en local, depuis le dépôt), puis commiter `docs/resultats/` sur une branche, comme le reste. Chaque exécution les régénère : ne pas les modifier à la main.
