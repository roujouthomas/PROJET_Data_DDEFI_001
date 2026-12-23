"""L'erreur du modèle lourd par saison, type de jour, heure et mois : la ligne « Équité » de MODEL_CARD.md.

Il n'y a pas de personnes dans les données. La question d'équité devient : le modèle se trompe-t-il
beaucoup plus à certains moments ? On compare, sur les mêmes heures de la validation 2024, à la
prévision J-1 de RTE corrigée. Le pli de test n'est pas lu.

Lancer après `make train` : `make sousgroupes` (quelques minutes, à cause de TabPFN).
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from energie.boosting import predire
from energie.config import load_config
from energie.data import REFERENCE, TARGET
from energie.evaluate import rte_bias_previous_year
from energie.model import load_model
from energie.split import load_fold

SAISONS = {12: "hiver", 1: "hiver", 2: "hiver", 3: "printemps", 4: "printemps", 5: "printemps",
           6: "été", 7: "été", 8: "été", 9: "automne", 10: "automne", 11: "automne"}


def decouper(df: pd.DataFrame) -> dict[str, pd.Series]:
    """Les découpages de la fiche, en heure de Paris (colonnes du calendrier de features.py)."""
    debut = df["heure_type_jour"].str[:2].astype(int) // 6 * 6
    return {
        "ensemble": pd.Series("toutes", index=df.index),
        "saison": df["mois"].astype(int).map(SAISONS),
        "type de jour": df["heure_type_jour"].str[3:],
        "heure": debut.map(lambda h: f"{h:02d} h à {h + 5:02d} h"),
        "mois": df["mois"].astype(int),
    }


def par_groupe(y, preds: dict, groupes: pd.Series) -> pd.DataFrame:
    """MAE et biais (MW) de chaque prévision dans chaque groupe, sur les heures que toutes couvrent."""
    y = np.asarray(y, dtype=float)
    preds = {k: np.asarray(p, dtype=float) for k, p in preds.items()}
    ok = ~np.isnan(y) & np.all([~np.isnan(p) for p in preds.values()], axis=0)
    g = np.asarray(groupes)[ok]
    out = {"n_heures": pd.Series(1, index=range(ok.sum())).groupby(g).sum()}
    for nom, p in preds.items():
        e = pd.Series(p[ok] - y[ok])
        out[f"mae_{nom}"] = e.abs().groupby(g).mean()
        out[f"biais_{nom}"] = e.groupby(g).mean()
    return pd.DataFrame(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="L'erreur du modèle lourd par sous-groupe, sur la validation.")
    p.add_argument("--config", default="config.yaml")
    cfg = load_config(p.parse_args().config)
    df = load_fold("validation")
    groupes = decouper(df)
    preds = {"tabpfn": predire(load_model("heavy"), df, cfg, "prevue"),
             "rte_corrigee": df[REFERENCE] - rte_bias_previous_year(cfg, "validation")}
    for nom, g in groupes.items():
        print(f"\nPar {nom} :")
        print(par_groupe(df[TARGET], preds, g).round(0).astype(int).to_string())
