"""L'OLS avec la température : appris sur la météo observée, évalué avec la météo prévue la veille.

Pourquoi deux météos. À la décision (la veille à midi), on ne connaît pas la température du
lendemain, seulement sa prévision. Entraîner et évaluer sur la météo observée (réanalyse ERA5)
donne un score trop optimiste : l'erreur de la prévision météo s'ajoute en production.
On apprend donc sur l'observée (2012-2023, aucune prévision archivée aussi ancienne) et on
évalue sur la validation 2024 avec les deux, pour chiffrer ce que coûte l'erreur de prévision.

Sources (Open-Meteo, sans clé, CC BY 4.0 ; mêmes 13 villes et mêmes poids que src/chargement_meteo.py) :
  - observée : API « Historical Weather » (réanalyse ERA5), data/raw/meteo_villes.csv ;
  - prévue la veille : API « Previous Runs », variable temperature_2m_previous_day1, c'est-à-dire
    la valeur prévue par le modèle de la veille pour la même heure (échéance d'environ 24 à 48 h,
    proche de nos 12 à 36 h), data/raw/meteo_prevue_villes.csv. Rien avant le 19 janvier 2024 midi
    (UTC) : ces heures sont exclues de la comparaison, pour tous les modèles.

Variables ajoutées à l'OLS (src/chargement_meteo.py, ajouter_derivees) : la température pondérée,
sa version lissée (inertie des bâtiments), les degrés de chauffage (sous 15 °C) et de climatisation
(au-dessus de 20 °C). Les degrés de chauffage sont croisés avec l'heure : un degré de moins pèse
plus à 19 h qu'à 4 h du matin.

Le pli de test n'est jamais lu ici. Décision et chiffres : DECISIONS.md, 2026-12-18.
"""

from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd
import requests
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import chargement_meteo as cm
from energie.config import ROOT, load_config
from energie.data import REFERENCE
from energie.evaluate import metrics, rte_bias_previous_year
from energie.features import CATEGORICAL, feature_columns, lag_columns, split_xy
from energie.sans_2020 import ic_ecart_mae
from energie.split import load_fold

RAW_OBSERVEE = ROOT / "data" / "raw" / "meteo_villes.csv"
RAW_PREVUE = ROOT / "data" / "raw" / "meteo_prevue_villes.csv"
RAW_ANALYSE = ROOT / "data" / "raw" / "meteo_analyse_2023_villes.csv"
URL_PREVUE = "https://previous-runs-api.open-meteo.com/v1/forecast"
METEO = ["temperature", "temperature_lissee", "degres_chauffage", "degres_clim"]
HEURES = [f"h{h:02d}" for h in range(24)]


def _previous_runs(dest, variable: str, annees: tuple[str, ...]) -> None:
    """Une variable de l'API Previous Runs, ville par ville, au format long de chargement_meteo.lire()."""
    if dest.exists():
        return
    morceaux = []
    for v in cm.VILLES.itertuples():
        for annee in annees:
            params = {"latitude": v.lat, "longitude": v.lon, "start_date": f"{annee}-01-01",
                      "end_date": f"{annee}-12-31", "hourly": variable, "timezone": "UTC"}
            for essai in range(8):  # quota (429) ou serveur lent : on attend et on réessaie
                try:
                    r = requests.get(URL_PREVUE, params=params, timeout=120)
                    if r.status_code != 429:
                        break
                except (requests.ConnectionError, requests.Timeout):
                    pass
                time.sleep(min(60, 5 * 2**essai))
            else:
                raise RuntimeError(f"Open-Meteo (Previous Runs) injoignable : {v.ville} {annee}")
            r.raise_for_status()
            h = pd.DataFrame(r.json()["hourly"]).rename(columns={"time": "date_heure_utc", variable: "temperature_2m"})
            h.insert(0, "ville", v.ville)
            morceaux.append(h)
    dest.parent.mkdir(parents=True, exist_ok=True)
    pd.concat(morceaux).to_csv(dest, index=False)


def telecharger_prevue() -> None:
    """La prévision de la veille (2024-2025), et l'analyse du même modèle sur 2023 pour mesurer son décalage."""
    _previous_runs(RAW_PREVUE, "temperature_2m_previous_day1", ("2024", "2025"))
    _previous_runs(RAW_ANALYSE, "temperature_2m", ("2023",))


def _cle(index: pd.DatetimeIndex) -> pd.MultiIndex:
    local = index.tz_convert("Europe/Paris")
    return pd.MultiIndex.from_arrays([local.month, local.hour], names=["mois", "heure"])


def decalage_sources() -> pd.Series:
    """Le décalage moyen (modèle de prévision moins ERA5), par mois et heure de Paris, mesuré sur 2023.

    Les deux sources n'ont pas le même niveau : la prévision est en moyenne plus chaude que la
    réanalyse ERA5 (grille plus fine, îlots de chaleur urbains). L'OLS a appris sur ERA5 : sans
    correction, il lirait ce décalage comme un temps plus doux. On le mesure sur 2023, une année
    d'entraînement : aucune information de la validation n'est utilisée.
    """
    era5 = cm.moyenne_ponderee(cm.lire(RAW_OBSERVEE))["temperature_2m"]
    analyse = cm.moyenne_ponderee(cm.lire(RAW_ANALYSE))["temperature_2m"]
    e = (analyse - era5.reindex(analyse.index)).dropna()
    return e.groupby(_cle(e.index)).mean()


def table_meteo(path, decalage: pd.Series | None = None) -> pd.DataFrame:
    """Une ligne par heure UTC : température pondérée (moins le décalage de source, s'il est donné) et ses dérivées."""
    t = cm.moyenne_ponderee(cm.lire(path))["temperature_2m"]
    if decalage is not None:
        t = t - decalage.reindex(_cle(t.index)).to_numpy()
    d = cm.ajouter_derivees(t.dropna()).reindex(t.index)
    d.index = d.index.tz_convert("UTC")
    return d


def ajouter_meteo(fold: pd.DataFrame, meteo: pd.DataFrame) -> pd.DataFrame:
    """Joint la météo au pli, et ajoute les degrés de chauffage croisés avec l'heure de Paris."""
    out = fold.join(meteo[METEO], on="date_heure")
    heure = out["heure_type_jour"].str[:2].astype(int)
    for h in range(24):
        out[HEURES[h]] = np.where(heure == h, out["degres_chauffage"], 0.0)
    return out


def colonnes(cfg: dict) -> list[str]:
    return feature_columns(cfg) + METEO + HEURES


def pipeline_meteo(cfg: dict) -> Pipeline:
    cols = feature_columns(cfg)
    prep = ColumnTransformer([
        ("cal", OneHotEncoder(handle_unknown="ignore"), [c for c in CATEGORICAL if c in cols]),
        ("num", StandardScaler(), [c for c in lag_columns(cfg) if c in cols] + METEO + HEURES),
    ])
    return Pipeline([("prep", prep), ("model", LinearRegression())])


def comparer(cfg: dict) -> dict:
    decalage = decalage_sources()
    observee = table_meteo(RAW_OBSERVEE)
    prevue_brute, prevue = table_meteo(RAW_PREVUE), table_meteo(RAW_PREVUE, decalage)
    train = ajouter_meteo(load_fold("train"), observee).dropna(subset=METEO)
    val = load_fold("validation")
    v_obs, v_prev = ajouter_meteo(val, observee), ajouter_meteo(val, prevue)
    v_brute = ajouter_meteo(val, prevue_brute)

    ols_meteo = pipeline_meteo(cfg).fit(train[colonnes(cfg)], train["consommation"])
    X0, y = split_xy(val, cfg)
    from energie.model import load_model
    preds = {
        "ols_sans_meteo": load_model("baseline").predict(X0),
        "ols_meteo_observee": ols_meteo.predict(v_obs[colonnes(cfg)].fillna(0)),
        "ols_meteo_prevue_brute": ols_meteo.predict(v_brute[colonnes(cfg)].fillna(0)),
        "ols_meteo_prevue": ols_meteo.predict(v_prev[colonnes(cfg)].fillna(0)),
        "reference_rte_j1": val[REFERENCE].to_numpy(),
        "reference_rte_j1_corrigee": val[REFERENCE].to_numpy() - rte_bias_previous_year(cfg, "validation"),
    }
    couvert = v_prev[METEO].notna().all(axis=1).to_numpy() & v_obs[METEO].notna().all(axis=1).to_numpy()
    yv = y.to_numpy()
    ratio, cout = cfg.get("ratio_cout_sous_sur"), cfg.get("cout_mwh_eur")
    res = {"decalage_sources_2023_degres": round(float(decalage.mean()), 2),
           "heures_validation": int(len(val)), "heures_avec_prevision": int(couvert.sum()),
           "premiere_heure_prevue": str(val["date_heure"][couvert].min()), "modeles": {}}
    for nom, p in preds.items():
        m = metrics(yv[couvert], np.asarray(p)[couvert], ratio, cout)
        if nom == "ols_meteo_observee":
            m["annee_complete_mae_mw"] = metrics(yv, p)["mae_mw"]
        res["modeles"][nom] = m
    jours = val["date_heure"].dt.tz_convert("Europe/Paris").dt.date.to_numpy()[couvert]
    for a, b in (("ols_meteo_prevue", "ols_meteo_observee"), ("ols_meteo_prevue", "ols_sans_meteo"),
                 ("ols_meteo_prevue", "reference_rte_j1")):
        e, lo, hi = ic_ecart_mae(yv[couvert], np.asarray(preds[a])[couvert], np.asarray(preds[b])[couvert],
                                 jours, cfg["seed"])
        res[f"ecart_mae_{a}_vs_{b}"] = {"mw": round(e, 1), "ic95": [round(lo, 1), round(hi, 1)]}
    return res


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="L'OLS avec la température, observée puis prévue la veille.")
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--out", default=str(ROOT / "docs" / "resultats" / "meteo.json"))
    a = p.parse_args()
    cm.telecharger(RAW_OBSERVEE)
    telecharger_prevue()
    res = comparer(load_config(a.config))
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Validation 2024 : {res['heures_avec_prevision']} heures sur {res['heures_validation']} ont une prévision "
          f"(à partir du {res['premiere_heure_prevue'][:10]}). Mêmes heures pour tous :")
    for nom, m in res["modeles"].items():
        print(f"  {nom:27s} MAE {m['mae_mw']:7.1f} MW  biais {m['biais_mw']:+7.1f}  coût {m['cout_ecarts_meur']:6.1f} M€")
    for k, v in res.items():
        if k.startswith("ecart_"):
            print(f"  {k[10:]:55s} {v['mw']:+7.1f} MW [{v['ic95'][0]:+.1f} ; {v['ic95'][1]:+.1f}]")
