"""Le modèle lourd : TabPFN, un réseau de type Transformer déjà entraîné sur des millions de jeux synthétiques.

C'est le modèle « TabPFN : + niveau récent » du notebook complet (partie F), porté dans le pipeline.
Il n'apprend pas de coefficients sur nos données. On lui montre des heures passées, avec leurs
variables et leur consommation : c'est le contexte. Il prévoit une nouvelle heure en la comparant à elles.

Ce qui se règle, c'est donc le contexte (config.yaml, bloc modele_lourd) :
  - annees_contexte : on tire les heures dans les dernières années de l'entraînement seulement, ce
    qui traite la baisse de consommation depuis 2022. `make regler` refait ce choix, par validation
    croisée temporelle dans 2012-2023 ;
  - taille_contexte : 1 000 heures, pour que le calcul reste possible sans carte graphique ;
  - n_contextes : la prévision est la moyenne de plusieurs tirages, pour réduire l'effet du hasard.

Mêmes variables et mêmes règles que le XGBoost (energie/boosting.py) : météo observée dans le
contexte, météo prévue la veille pour prévoir.

Tout est calculé sur la machine, toujours sur le processeur, pour que les chiffres soient les mêmes
partout. Au premier lancement, tabpfn télécharge les poids publics de la version 2 (une quarantaine
de Mo). Nos données ne sont envoyées nulle part.
"""

from __future__ import annotations

import argparse
import warnings

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import TimeSeriesSplit

from energie.boosting import variables_recentes
from energie.config import load_config
from energie.data import TARGET
from energie.split import load_fold

LOT = 5_000  # heures prévues à la fois, pour borner la mémoire


class TabPFNContextes(BaseEstimator, RegressorMixin):
    """La moyenne de plusieurs TabPFN, chacun avec son propre tirage d'heures en contexte."""

    def __init__(self, version: str = "v2", taille: int = 1_000, annees: float | None = 2, n: int = 3, seed: int = 0):
        self.version, self.taille, self.annees, self.n, self.seed = version, taille, annees, n, seed

    def fit(self, X: pd.DataFrame, y, dates: pd.Series):
        """Tire les contextes. Rien d'autre à apprendre : les poids du réseau ne bougent pas."""
        y = pd.Series(np.asarray(y, dtype=float), index=X.index)
        if self.annees is not None:
            recentes = (dates > dates.max() - pd.Timedelta(days=365.25 * self.annees)).to_numpy()
            X, y = X[recentes], y[recentes]
        self.contextes_ = []
        for k in range(self.n):
            tirage = X.sample(min(self.taille, len(X)), random_state=self.seed + k)
            self.contextes_.append((tirage, y[tirage.index]))
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        from tabpfn import TabPFNRegressor  # import tardif : charger torch prend plusieurs secondes
        from tabpfn.constants import ModelVersion

        total = np.zeros(len(X))
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Running on CPU")
            for k, (Xc, yc) in enumerate(self.contextes_):
                m = TabPFNRegressor.create_default_for_version(ModelVersion(self.version), device="cpu",
                                                               random_state=self.seed + k)
                m.fit(Xc, yc)
                total += np.concatenate([m.predict(X.iloc[d:d + LOT]) for d in range(0, len(X), LOT)])
        return total / len(self.contextes_)


def tabpfn_lourd(cfg: dict) -> TabPFNContextes:
    """TabPFN avec les contextes tirés dans l'entraînement (météo observée), réglages de config.yaml."""
    r = cfg["modele_lourd"]
    train = load_fold("train")
    m = TabPFNContextes(r["version"], r["taille_contexte"], r["annees_contexte"], r["n_contextes"], cfg["seed"])
    return m.fit(variables_recentes(train, cfg, "observee"), train[TARGET], train["date_heure"])


def bloc_lourd(df: pd.DataFrame, y, preds: dict, cfg: dict) -> dict:
    """Tous les modèles sur les mêmes heures, et les écarts de MAE du lourd et du XGBoost, avec leur IC.

    Un peu moins d'heures que le bloc « meteo » : la moyenne de température sur 72 h demande deux
    jours et demi de prévisions météo archivées avant la première heure prévue.
    """
    from energie.evaluate import metrics  # imports tardifs : evaluate importe ce module
    from energie.sans_2020 import ic_ecart_mae

    y = np.asarray(y, dtype=float)
    preds = {k: np.asarray(p, dtype=float) for k, p in preds.items()}
    couvert = ~np.isnan(preds["heavy"]) & ~np.isnan(preds["ols_meteo"])
    jours = df["date_heure"].dt.tz_convert("Europe/Paris").dt.date.to_numpy()[couvert]
    ratio, cout = cfg.get("ratio_cout_sous_sur"), cfg.get("cout_mwh_eur")
    res = {"heures_communes": int(couvert.sum()), "heures_pli": int(len(df)),
           "modeles": {k: metrics(y[couvert], p[couvert], ratio, cout) for k, p in preds.items()},
           "ecarts_mae_ic95": {}}
    for nom in ("xgboost", "heavy"):
        for ref in preds:
            if ref == nom or (nom, ref) == ("xgboost", "heavy"):  # l'écart entre les deux n'est donné qu'une fois
                continue
            e, lo, hi = ic_ecart_mae(y[couvert], preds[nom][couvert], preds[ref][couvert], jours, cfg["seed"])
            res["ecarts_mae_ic95"][f"{nom}_moins_{ref}"] = {"mw": round(e, 1), "ic95": [round(lo, 1), round(hi, 1)]}
    return res


def regler(cfg: dict, annees=(2, 4, None), n_mesure: int = 1_000) -> pd.DataFrame:
    """Dans combien d'années récentes tirer le contexte ? Mesuré sur 3 plis temporels de l'entraînement."""
    r = cfg["modele_lourd"]
    train = load_fold("train")
    X = variables_recentes(train, cfg, "observee")
    essais = []
    for a in annees:
        maes = []
        for app, tst in TimeSeriesSplit(n_splits=3).split(X):
            mesure = train.iloc[tst].sample(n_mesure, random_state=cfg["seed"]).index
            m = TabPFNContextes(r["version"], r["taille_contexte"], a, 1, cfg["seed"])
            m.fit(X.iloc[app], train[TARGET].iloc[app], train["date_heure"].iloc[app])
            maes.append(mean_absolute_error(train.loc[mesure, TARGET], m.predict(X.loc[mesure])))
        essais.append({"annees_contexte": a, "mae_validation_croisee": float(np.mean(maes))})
    return pd.DataFrame(essais).sort_values("mae_validation_croisee").reset_index(drop=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Cherche les années du contexte de TabPFN, sur l'entraînement seulement.")
    p.add_argument("--config", default="config.yaml")
    cfg = load_config(p.parse_args().config)
    print(regler(cfg).round(1).to_string(index=False))
    print("\nTabPFN, réglages figés dans config.yaml :", cfg["modele_lourd"])
