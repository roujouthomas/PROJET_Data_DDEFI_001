"""Faut-il retirer 2020 (confinement) de l'entraînement de l'OLS ? On le mesure sur la validation.

Trois variantes de l'OLS, même pipeline, même validation 2024 (le test n'est jamais lu) :
  - avec 2020 : le modèle de make train ;
  - sans 2020 : toute l'année 2020 retirée de l'entraînement ;
  - sans confinement : seulement le premier confinement retiré (17 mars au 10 mai 2020, heure de Paris).
L'écart de MAE avec le modèle de référence est donné avec un intervalle de confiance à 95 %,
par bootstrap par blocs de jours (les heures d'un même jour ne sont pas indépendantes).
Décision et chiffres : DECISIONS.md, 2026-12-17.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from energie.config import load_config
from energie.evaluate import metrics
from energie.features import make_pipeline, split_xy
from energie.split import load_fold

CONFINEMENT = ("2020-03-17", "2020-05-11")


def variantes(train: pd.DataFrame) -> dict:
    t = pd.to_datetime(train["date_heure"], utc=True).dt.tz_convert("Europe/Paris")
    confine = (t >= CONFINEMENT[0]) & (t < CONFINEMENT[1])
    return {"avec 2020": train, "sans 2020": train[train["annee"] != 2020], "sans confinement": train[~confine]}


def ic_ecart_mae(y, pred, ref, jours, seed: int, n: int = 2000) -> tuple[float, float, float]:
    """Écart de MAE (pred moins ref) et son IC à 95 %, bootstrap par blocs de jours."""
    d = np.abs(pred - y) - np.abs(ref - y)
    uniques, inv = np.unique(jours, return_inverse=True)
    somme, nb = np.bincount(inv, weights=d), np.bincount(inv)
    rng = np.random.default_rng(seed)
    tirages = rng.integers(0, len(uniques), size=(n, len(uniques)))
    bs = somme[tirages].sum(axis=1) / nb[tirages].sum(axis=1)
    return float(d.mean()), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def comparer(cfg: dict) -> dict:
    val = load_fold("validation")
    Xv, yv = split_xy(val, cfg)
    y = np.asarray(yv, dtype=float)
    jours = pd.to_datetime(val["date_heure"], utc=True).dt.tz_convert("Europe/Paris").dt.date.to_numpy()
    out, preds = {}, {}
    for nom, d in variantes(load_fold("train")).items():
        X, yt = split_xy(d, cfg)
        preds[nom] = make_pipeline(LinearRegression(), cfg).fit(X, yt).predict(Xv)
        out[nom] = {"heures_train": len(d), **metrics(y, preds[nom], cfg.get("ratio_cout_sous_sur"), cfg.get("cout_mwh_eur"))}
    for nom in ("sans 2020", "sans confinement"):
        e, lo, hi = ic_ecart_mae(y, preds[nom], preds["avec 2020"], jours, cfg["seed"])
        out[nom]["ecart_mae_vs_avec_2020"] = {"mw": round(e, 1), "ic95": [round(lo, 1), round(hi, 1)]}
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="L'OLS avec et sans 2020, sur la validation.")
    p.add_argument("--config", default="config.yaml")
    res = comparer(load_config(p.parse_args().config))
    for nom, m in res.items():
        ligne = (f"{nom:17s} {m['heures_train']:6d} h  MAE {m['mae_mw']:7.1f} MW  biais {m['biais_mw']:+7.1f}"
                 + (f"  coût {m['cout_ecarts_meur']:.1f} M€" if "cout_ecarts_meur" in m else ""))
        if "ecart_mae_vs_avec_2020" in m:
            e = m["ecart_mae_vs_avec_2020"]
            ligne += f"  écart {e['mw']:+.1f} MW [{e['ic95'][0]:+.1f} ; {e['ic95'][1]:+.1f}]"
        print(ligne)
