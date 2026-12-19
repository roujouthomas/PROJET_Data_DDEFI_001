"""L'OLS avec la température : appris sur la météo observée, évalué avec la météo prévue la veille.

Pourquoi deux météos. À la décision (la veille à midi), on ne connaît pas la température du
lendemain, seulement sa prévision. Entraîner et évaluer sur la météo observée (réanalyse ERA5)
donne un score trop optimiste : l'erreur de la prévision météo s'ajoute en production.
On apprend donc sur l'observée (2012-2023, aucune prévision archivée aussi ancienne) et on
évalue avec la prévue la veille (validation 2024 ; test 2025 à make compare).

Le fichier versionné data/meteo_france.csv (une ligne par heure UTC) contient trois températures
France, pondérées sur les 13 villes de src/chargement_meteo.py :
  - observee     : réanalyse ERA5 (Open-Meteo, API Historical Weather), 2012-2025 ;
  - prevue_brute : la valeur prévue la veille pour la même heure (Open-Meteo, API Previous Runs,
                   temperature_2m_previous_day1, échéance d'environ 24 à 48 h), 2024-2025, rien
                   avant le 19 janvier 2024 à 12 h UTC ;
  - prevue       : prevue_brute moins le décalage moyen entre les deux sources, par mois et heure de
                   Paris, mesuré sur 2023 (une année d'entraînement) : la source des prévisions est
                   en moyenne 0,64 °C plus chaude qu'ERA5, ce que l'OLS lirait comme un temps plus doux.
Il est versionné (quelques Mo) pour que make reproduce ne dépende pas d'Open-Meteo et donne
toujours les mêmes chiffres : ERA5 est révisée après coup. `make meteo` le reconstruit depuis les
API et compare son empreinte à data/sha256_meteo.txt.

Variables ajoutées à l'OLS : la température, sa version lissée (inertie des bâtiments), les degrés
de chauffage (sous 15 °C) et de climatisation (au-dessus de 20 °C), et les degrés de chauffage
croisés avec l'heure : un degré de moins pèse plus à 19 h qu'à 4 h du matin.

Décision et chiffres : DECISIONS.md, 2026-12-18 ; les chiffres sont dans metrics.json (bloc "meteo").
"""

from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd
import requests
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import chargement_meteo as cm
from energie.config import ROOT
from energie.features import CATEGORICAL, feature_columns, lag_columns
from energie.split import load_fold

FICHIER = ROOT / "data" / "meteo_france.csv"
EMPREINTE = ROOT / "data" / "sha256_meteo.txt"
RAW_OBSERVEE = ROOT / "data" / "raw" / "meteo_villes.csv"
RAW_PREVUE = ROOT / "data" / "raw" / "meteo_prevue_villes.csv"
RAW_ANALYSE = ROOT / "data" / "raw" / "meteo_analyse_2023_villes.csv"
URL_PREVUE = "https://previous-runs-api.open-meteo.com/v1/forecast"
SOURCES = ("observee", "prevue", "prevue_brute")
METEO = ["temperature", "temperature_lissee", "degres_chauffage", "degres_clim"]
HEURES = [f"h{h:02d}" for h in range(24)]


# --- Construire le fichier (make meteo, réseau) -------------------------------------------------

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


def _cle(index: pd.DatetimeIndex) -> pd.MultiIndex:
    local = index.tz_convert("Europe/Paris")
    return pd.MultiIndex.from_arrays([local.month, local.hour], names=["mois", "heure"])


def _ponderee(path) -> pd.Series:
    return cm.moyenne_ponderee(cm.lire(path))["temperature_2m"]


def construire(dest=FICHIER) -> pd.DataFrame:
    """Télécharge les trois sources ville par ville et écrit les températures France horaires."""
    cm.telecharger(RAW_OBSERVEE)
    _previous_runs(RAW_PREVUE, "temperature_2m_previous_day1", ("2024", "2025"))
    _previous_runs(RAW_ANALYSE, "temperature_2m", ("2023",))
    observee, brute, analyse = _ponderee(RAW_OBSERVEE), _ponderee(RAW_PREVUE), _ponderee(RAW_ANALYSE)
    e = (analyse - observee.reindex(analyse.index)).dropna()
    decalage = e.groupby(_cle(e.index)).mean()
    prevue = brute - decalage.reindex(_cle(brute.index)).to_numpy()
    df = pd.DataFrame({"observee": observee, "prevue": prevue, "prevue_brute": brute}).round(2)
    df.index = df.index.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    df.index.name = "date_heure_utc"
    df.to_csv(dest)
    print(f"Décalage prévue - observée mesuré sur 2023 : {decalage.mean():+.2f} °C en moyenne")
    return df


# --- Les variables et le modèle (hors ligne) ----------------------------------------------------

def lire_meteo(path=FICHIER) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"{path.name} manque : lancez make meteo")
    df = pd.read_csv(path, index_col=0)
    df.index = pd.to_datetime(df.index, utc=True)
    return df


def table_meteo(source: str, meteo: pd.DataFrame | None = None) -> pd.DataFrame:
    """Une ligne par heure UTC : la température d'une source et ses dérivées (causales)."""
    if source not in SOURCES:
        raise ValueError(f"source météo inconnue : {source}")
    t = (lire_meteo() if meteo is None else meteo)[source].dropna()
    return cm.ajouter_derivees(t)


def ajouter_meteo(fold: pd.DataFrame, meteo: pd.DataFrame) -> pd.DataFrame:
    """Joint la météo au pli, et ajoute les degrés de chauffage croisés avec l'heure de Paris."""
    out = fold.join(meteo[METEO], on="date_heure")
    heure = out["heure_type_jour"].str[:2].astype(int)
    for h in range(24):
        out[HEURES[h]] = np.where(heure == h, out["degres_chauffage"], 0.0)
    return out


def colonnes(cfg: dict) -> list[str]:
    return feature_columns(cfg) + METEO + HEURES


def variables_meteo(df: pd.DataFrame, cfg: dict, source: str, meteo: pd.DataFrame | None = None) -> pd.DataFrame:
    return ajouter_meteo(df, table_meteo(source, meteo))[colonnes(cfg)]


def pipeline_meteo(cfg: dict) -> Pipeline:
    cols = feature_columns(cfg)
    prep = ColumnTransformer([
        ("cal", OneHotEncoder(handle_unknown="ignore"), [c for c in CATEGORICAL if c in cols]),
        ("num", StandardScaler(), [c for c in lag_columns(cfg) if c in cols] + METEO + HEURES),
    ])
    return Pipeline([("prep", prep), ("model", LinearRegression())])


def ols_meteo(cfg: dict) -> Pipeline:
    """L'OLS avec température, appris sur la météo observée du pli d'entraînement."""
    train = load_fold("train")
    X = variables_meteo(train, cfg, "observee")
    ok = X.notna().all(axis=1).to_numpy()
    return pipeline_meteo(cfg).fit(X[ok], train["consommation"][ok])


def predire_meteo(model, df: pd.DataFrame, cfg: dict, source: str = "prevue") -> np.ndarray:
    """Prévoit avec la météo d'une source ; NaN aux heures sans météo (ignorées par metrics())."""
    X = variables_meteo(df, cfg, source)
    ok = X.notna().all(axis=1).to_numpy()
    pred = np.full(len(df), np.nan)
    if ok.any():
        pred[ok] = model.predict(X[ok])
    return pred


def bloc_meteo(df: pd.DataFrame, y, preds: dict, model, cfg: dict) -> dict:
    """Tous les modèles sur les heures où la prévision météo existe, plus l'écart observée / prévue.

    preds : les prévisions déjà calculées sur le pli (baseline, ols_meteo et références RTE).
    """
    from energie.evaluate import metrics
    from energie.sans_2020 import ic_ecart_mae

    y = np.asarray(y, dtype=float)
    preds = {"ols_meteo_observee": predire_meteo(model, df, cfg, "observee"), **preds}
    couvert = ~np.isnan(preds["ols_meteo"]) & ~np.isnan(preds["ols_meteo_observee"])
    ratio, cout = cfg.get("ratio_cout_sous_sur"), cfg.get("cout_mwh_eur")
    res = {"heures_avec_prevision": int(couvert.sum()), "heures_pli": int(len(df)),
           "premiere_heure_prevue": str(df["date_heure"][couvert].min()), "modeles": {}}
    for nom, p in preds.items():
        res["modeles"][nom] = metrics(y[couvert], np.asarray(p, dtype=float)[couvert], ratio, cout)
    jours = df["date_heure"].dt.tz_convert("Europe/Paris").dt.date.to_numpy()[couvert]
    res["ecarts_mae_ic95"] = {}
    for b in ("ols_meteo_observee", "baseline", "reference_rte_j1", "reference_rte_j1_corrigee"):
        e, lo, hi = ic_ecart_mae(y[couvert], preds["ols_meteo"][couvert], np.asarray(preds[b], dtype=float)[couvert],
                                 jours, cfg["seed"])
        res["ecarts_mae_ic95"][f"ols_meteo_moins_{b}"] = {"mw": round(e, 1), "ic95": [round(lo, 1), round(hi, 1)]}
    return res


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Reconstruit data/meteo_france.csv depuis Open-Meteo (réseau).")
    p.add_argument("--check", action="store_true", help="compare l'empreinte à data/sha256_meteo.txt")
    a = p.parse_args()
    construire()
    h = cm.empreinte(FICHIER)
    print(f"SHA-256 de {FICHIER.name} : {h}")
    if a.check:
        attendu = EMPREINTE.read_text().split()[0]
        if h != attendu:
            raise SystemExit(f"Empreinte différente de {EMPREINTE.name} : Open-Meteo a révisé ses données ? "
                             "Si c'est voulu, mettez le fichier d'empreinte à jour et relancez make reproduce.")
        print("Empreinte conforme.")
