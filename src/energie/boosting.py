"""Le XGBoost : calendrier, retards, température et niveau récent. Ses variables servent aussi au modèle lourd.

C'est le modèle « XGBoost : + niveau récent » du notebook complet (partie F), porté dans le pipeline.
Comme l'OLS avec météo, il apprend sur la météo observée et s'évalue avec la météo prévue la veille.

Pourquoi un « niveau récent ». La consommation baisse depuis 2022 : un modèle appris sur 2012-2023
garde l'ancien niveau en mémoire et surestime 2024. Deux remèdes, choisis sur l'entraînement seulement :
  - des variables : la consommation moyenne des 7 et des 28 jours connus à la décision, et la
    température qu'il faisait aux heures des retards ;
  - un poids plus fort sur les années récentes : le poids d'une heure est divisé par deux tous les
    demi_vie_ans avant la fin de l'entraînement.

Pas de fuite : le niveau récent est décalé du plus petit retard de config.yaml (48 h), qui est plus
long que l'horizon de 36 h. tests/test_boosting.py le vérifie.

Les réglages sont figés dans config.yaml (bloc xgboost). `make regler` refait la recherche qui
les a donnés, par validation croisée temporelle avec arrêt précoce, dans 2012-2023 seulement :
la validation 2024 ne sert ni à choisir un réglage ni à arrêter l'entraînement.
"""

from __future__ import annotations

import argparse
from itertools import product

import numpy as np
import pandas as pd
from sklearn.model_selection import TimeSeriesSplit
from xgboost import XGBRegressor

import chargement_meteo as cm
from energie.config import load_config
from energie.data import TARGET, load_raw
from energie.features import lag_columns
from energie.meteo import SOURCES, lire_meteo
from energie.meteo import METEO as METEO_OLS
from energie.split import load_fold

TYPES_JOUR = {"semaine": 0, "samedi": 1, "dimanche_ferie": 2}
CALENDRIER = ["heure", "type_jour", "mois"]
METEO = METEO_OLS + ["temp_moy72h", "temp_min24h", "temp_max24h"]
FIXES = {"learning_rate": 0.05, "subsample": 0.8, "colsample_bytree": 0.8, "min_child_weight": 20,
         "reg_lambda": 1.0, "tree_method": "hist", "eval_metric": "mae"}


# --- Les variables ------------------------------------------------------------------------------

def table_meteo(source: str, meteo: pd.DataFrame | None = None) -> pd.DataFrame:
    """La température d'une source et ses dérivées, toutes causales, indexées en UTC."""
    if source not in SOURCES:
        raise ValueError(f"source météo inconnue : {source}")
    t = (lire_meteo() if meteo is None else meteo)[source].dropna()
    m = cm.ajouter_derivees(t)
    m["temp_moy72h"] = t.rolling(72, min_periods=54).mean()
    m["temp_min24h"] = t.rolling(24, min_periods=18).min()
    m["temp_max24h"] = t.rolling(24, min_periods=18).max()
    return m


def table_niveau(raw: pd.DataFrame, cfg: dict, meteo: pd.DataFrame | None = None) -> pd.DataFrame:
    """Le niveau récent, une ligne par heure UTC : rien de plus récent que le plus petit retard."""
    serie = raw.set_index("date_heure")[TARGET]
    connue = serie.shift(min(cfg["lags_heures"]))  # config.py garantit un retard >= horizon_max_heures
    observee = (lire_meteo() if meteo is None else meteo)["observee"]
    return pd.DataFrame({
        "conso_moy_7j": connue.rolling(24 * 7, min_periods=24 * 5).mean(),
        "conso_moy_28j": connue.rolling(24 * 28, min_periods=24 * 20).mean(),
        **{f"temp_moins_{h}h": observee.shift(h).reindex(serie.index) for h in cfg["lags_heures"]},
    })


def colonnes(cfg: dict) -> list[str]:
    cols = CALENDRIER + lag_columns(cfg) + METEO + ["conso_moy_7j", "conso_moy_28j"]
    cols += [f"temp_moins_{h}h" for h in cfg["lags_heures"]]
    interdites = set(cols) & set(cfg["excluded_features"])
    if interdites:
        raise ValueError(f"colonnes interdites dans les variables : {sorted(interdites)}")
    return cols


def variables_recentes(df: pd.DataFrame, cfg: dict, source: str, raw: pd.DataFrame | None = None) -> pd.DataFrame:
    """Les variables du XGBoost et du modèle lourd pour les heures d'un pli, dans le même ordre."""
    raw = load_raw(cfg) if raw is None else raw
    meteo = lire_meteo()
    out = df.join(table_meteo(source, meteo), on="date_heure").join(table_niveau(raw, cfg, meteo), on="date_heure")
    out["heure"] = out["heure_type_jour"].str[:2].astype(int)
    out["type_jour"] = out["heure_type_jour"].str[3:].map(TYPES_JOUR)
    return out[colonnes(cfg)]


# --- Le modèle ----------------------------------------------------------------------------------

def poids_recents(dates: pd.Series, demi_vie_ans: float | None) -> np.ndarray | None:
    """Un poids divisé par deux tous les demi_vie_ans avant la dernière heure ; None : poids égaux."""
    if demi_vie_ans is None:
        return None
    age = (dates.max() - dates).dt.total_seconds() / (365.25 * 86400)
    return (0.5 ** (age / demi_vie_ans)).to_numpy()


def _xgb(cfg: dict, **reglages) -> XGBRegressor:
    return XGBRegressor(random_state=cfg["seed"], **FIXES, **reglages)


def xgboost_recent(cfg: dict) -> XGBRegressor:
    """Le XGBoost appris sur tout 2012-2023 (météo observée), avec les réglages figés de config.yaml."""
    r = cfg["xgboost"]
    train = load_fold("train")
    m = _xgb(cfg, max_depth=r["profondeur"], n_estimators=r["n_arbres"])
    return m.fit(variables_recentes(train, cfg, "observee"), train[TARGET],
                 sample_weight=poids_recents(train["date_heure"], r["demi_vie_ans"]))


def predire(model, df: pd.DataFrame, cfg: dict, source: str = "prevue") -> np.ndarray:
    """Prévoit avec la météo d'une source ; NaN aux heures sans météo (ignorées par metrics())."""
    X = variables_recentes(df, cfg, source)
    ok = X[METEO].notna().all(axis=1).to_numpy()
    pred = np.full(len(df), np.nan)
    if ok.any():
        pred[ok] = model.predict(X[ok])
    return pred


# --- La recherche des réglages (make regler) ----------------------------------------------------

def regler(cfg: dict, profondeurs=(4, 6, 8), demi_vies=(None, 4, 2)) -> pd.DataFrame:
    """Chaque réglage sur 3 plis temporels de l'entraînement, avec arrêt précoce ; le meilleur en tête."""
    train = load_fold("train")
    X, y = variables_recentes(train, cfg, "observee"), train[TARGET]
    essais = []
    for profondeur, demi_vie in product(profondeurs, demi_vies):
        maes, arbres = [], []
        for app, tst in TimeSeriesSplit(n_splits=3).split(X):
            m = _xgb(cfg, max_depth=profondeur, n_estimators=2000, early_stopping_rounds=50)
            m.fit(X.iloc[app], y.iloc[app], sample_weight=poids_recents(train["date_heure"].iloc[app], demi_vie),
                  eval_set=[(X.iloc[tst], y.iloc[tst])], verbose=False)
            maes.append(m.best_score)
            arbres.append(m.best_iteration + 1)
        essais.append({"profondeur": profondeur, "demi_vie_ans": demi_vie, "n_arbres": int(np.mean(arbres)),
                       "mae_validation_croisee": float(np.mean(maes))})
    return pd.DataFrame(essais).sort_values("mae_validation_croisee").reset_index(drop=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Cherche les réglages du XGBoost, sur l'entraînement seulement.")
    p.add_argument("--config", default="config.yaml")
    cfg = load_config(p.parse_args().config)
    print(regler(cfg).round(1).to_string(index=False))
    print("\nXGBoost, réglages figés dans config.yaml :", cfg["xgboost"])
