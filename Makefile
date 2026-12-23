# Les cibles du cours. `make reproduce` doit donner deux fois les mêmes chiffres.
export PYTHONPATH := src
PY ?= python

reproduce: data split train metrics

data:            ## télécharge éCO₂mix (RTE), agrège par heure, vérifie l'empreinte
	$(PY) -m energie.data --check data/sha256.txt

split:           ## la coupe figée par années : 2012-2023, 2024, 2025
	$(PY) -m energie.split --config config.yaml

train:           ## le naïf (J-7), l'OLS, l'OLS avec météo (data/meteo_france.csv, versionné) , le XGBoost et TabPFN
	$(PY) -m energie.model --config config.yaml

regler:          ## cherche les réglages du XGBoost et de TabPFN dans 2012-2023, à reporter dans config.yaml
	$(PY) -m energie.boosting --config config.yaml
	$(PY) -m energie.lourd --config config.yaml

couts:           ## le coût d'un MWh d'écart en 2024 (prix RTE + spot), à reporter dans config.yaml
	$(PY) -m energie.couts --check

metrics:         ## les métriques sur la validation : metrics.json (quelques minutes, à cause de TabPFN)
	$(PY) -m energie.evaluate --config config.yaml --out metrics.json

sans2020:        ## l'OLS avec et sans 2020, sur la validation (DECISIONS.md, 2026-12-17)
	$(PY) -m energie.sans_2020 --config config.yaml

sousgroupes:     ## l'erreur de TabPFN par saison, type de jour et heure, sur la validation (MODEL_CARD.md)
	$(PY) -m energie.sous_groupes --config config.yaml

meteo:           ## reconstruit data/meteo_france.csv depuis Open-Meteo (réseau, ~10 min), vérifie l'empreinte
	$(PY) -m energie.meteo --check

compare:         ## jalon 2 : tous les modèles sur le test, une seule fois : compare.json
	$(PY) -m energie.compare --config config.yaml --out compare.json

predict:         ## batch : prévoir les heures d'un CSV (voir batch/predict.py)
	$(PY) batch/predict.py --in data/processed/validation.csv --out predictions.csv

test:            ## les tests
	$(PY) -m pytest -q tests/

app:             ## l'interface minimale
	streamlit run app/app.py

interface:       ## l'interface complète en quatre pages, sur http://localhost:8000 (données déjà versionnées)
	$(PY) -m http.server 8000 --directory app/interface

interface-donnees: ## réécrit app/interface/donnees/ (après make split et interface-modeles)
	$(PY) -m energie.interface_export --config config.yaml

interface-meteo: ## vent, soleil, nuages, pluie, humidité (réseau ; demande omfiles et aiohttp, hors lock)
	$(PY) -m energie.interface_meteo

interface-modeles: ## les 60 entraînements de l'interface (1 à 2 h sans GPU) ; reprend où il s'est arrêté
	$(PY) -m energie.interface_modeles --config config.yaml

clean:
	rm -rf data/processed models/*.pkl metrics.json compare.json predictions.csv

.PHONY: reproduce data split train regler couts metrics sans2020 sousgroupes meteo compare predict test app interface interface-donnees interface-meteo interface-modeles clean
