"""Les prévisions de l'interface : chaque modèle, avec chaque combinaison de groupes de données.

    make interface-modeles      (long : une à deux heures sur 4 cœurs ; reprend où il s'est arrêté)

L'interface (app/interface/) laisse choisir un modèle et les données qu'il reçoit. Rien n'est calculé
dans la page : ce module fait tourner les 4 modèles sur les 15 combinaisons des 4 groupes de variables,
et range les prévisions de 2024 et les contributions de Shapley dans data/processed/interface/.
energie.interface_export en tire les fichiers que la page lit.

Même protocole que la partie F.5 du notebook complet : entraînement 2012-2023 (météo observée), mesure
sur la validation 2024 avec la météo prévue la veille, réglages choisis par validation croisée temporelle
dans 2012-2023. TabPFN garde les contextes de config.yaml pour toutes les combinaisons.
Le pli de test 2025 n'est jamais lu.

Contributions : valeurs de Shapley estimées par permutations antithétiques, de la même façon pour les
4 modèles, pour pouvoir les comparer. Les variables qui disent la même chose sont regroupées (les 7
températures bougent ensemble) : les permuter une par une créerait des heures impossibles.
"""

from __future__ import annotations

import argparse
import json
import os
from itertools import combinations, product

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from energie.boosting import CALENDRIER, METEO, _xgb, poids_recents, variables_recentes
from energie.config import ROOT, load_config
from energie.data import TARGET
from energie.features import lag_columns
from energie.lourd import TabPFNContextes
from energie.split import load_fold

SORTIE = ROOT / "data" / "processed" / "interface"
MODELES = ("ols", "gb", "xgb", "tabpfn")
GROUPES = ("c", "r", "m", "n")  # calendrier, retards, météo, niveau récent : le code d'une combinaison
JEUX = ["".join(g) for k in range(1, 5) for g in combinations(GROUPES, k)]
N_VARIABLES = 16    # toutes les variables de boosting.colonnes()
N_EXPLIQUEES = 15   # heures expliquées par mois de 2024
N_MESURE = 1500     # heures de 2024 pour la courbe de la taille du contexte
N_PERMUTATIONS = 4  # paires de permutations antithétiques, chacune avec son heure de référence


def variables(jeu: str, cfg: dict) -> list[str]:
    """Les colonnes d'une combinaison, toujours dans l'ordre de boosting.colonnes()."""
    niveau = ["conso_moy_7j", "conso_moy_28j"] + [f"temp_moins_{h}h" for h in cfg["lags_heures"]]
    par_groupe = {"c": CALENDRIER, "r": lag_columns(cfg), "m": METEO, "n": niveau}
    return [v for g in GROUPES if g in jeu for v in par_groupe[g]]


def facteurs(jeu: str, cfg: dict) -> dict[str, list[str]]:
    """Ce que l'interface explique : une variable, ou un bloc de variables qui bougent ensemble."""
    tous = {"heure": ["heure"], "type_jour": ["type_jour"], "mois": ["mois"],
            **{c: [c] for c in lag_columns(cfg)}, "temperature": METEO,
            "niveau_conso": ["conso_moy_7j", "conso_moy_28j"],
            "temp_retards": [f"temp_moins_{h}h" for h in cfg["lags_heures"]]}
    presentes = set(variables(jeu, cfg))
    return {f: cols for f, cols in tous.items() if set(cols) <= presentes}


# --- Les modèles --------------------------------------------------------------------------------

class OLSVariante:
    """L'OLS de la partie F.5 : indicatrices heure × type de jour et mois, le reste standardisé."""

    def __init__(self, cols: list[str]):
        self.cols = cols
        self.horloge = "heure" in cols
        self.nombres = [c for c in cols if c not in CALENDRIER]

    def _table(self, X: pd.DataFrame) -> pd.DataFrame:
        out = X[self.nombres].copy()
        if self.horloge:
            out["heure_type_jour"] = X["heure"].astype(int) * 10 + X["type_jour"].astype(int)
            out["mois"] = X["mois"].astype(int)
        return out

    def fit(self, X: pd.DataFrame, y: pd.Series):
        ok = X[self.nombres].notna().all(axis=1)
        prep = ColumnTransformer([
            ("cal", OneHotEncoder(handle_unknown="ignore"), ["heure_type_jour", "mois"] if self.horloge else []),
            ("num", StandardScaler(), self.nombres)])
        self.modele_ = make_pipeline(prep, LinearRegression()).fit(self._table(X[ok]), y[ok])
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return self.modele_.predict(self._table(X))


def gradient_boosting(X, y, cfg: dict, max_iter: int = 600):
    """Nombre d'itérations choisi sur 3 plis temporels de l'entraînement, comme dans la partie E."""
    params = dict(learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0,
                  early_stopping=False, random_state=cfg["seed"])
    courbes = []
    for app, tst in TimeSeriesSplit(n_splits=3).split(X):
        m = HistGradientBoostingRegressor(max_iter=max_iter, **params).fit(X.iloc[app], y.iloc[app])
        courbes.append([mean_absolute_error(y.iloc[tst], p) for p in m.staged_predict(X.iloc[tst])])
    n = int(np.argmin(np.mean(courbes, axis=0))) + 1
    return HistGradientBoostingRegressor(max_iter=n, **params).fit(X, y), {"n_arbres": n}


def xgboost(X, y, dates: pd.Series, cfg: dict):
    """Avec toutes les variables, le XGBoost du dépôt (config.yaml) ; sinon la recherche de la partie F.2."""
    r = cfg["xgboost"]
    if X.shape[1] < N_VARIABLES:
        essais = []
        for profondeur, demi_vie in product((4, 6, 8), (None, 4, 2)):
            maes, arbres = [], []
            for app, tst in TimeSeriesSplit(n_splits=3).split(X):
                m = _xgb(cfg, max_depth=profondeur, n_estimators=2000, early_stopping_rounds=50)
                m.fit(X.iloc[app], y.iloc[app], sample_weight=poids_recents(dates.iloc[app], demi_vie),
                      eval_set=[(X.iloc[tst], y.iloc[tst])], verbose=False)
                maes.append(m.best_score)
                arbres.append(m.best_iteration + 1)
            essais.append((float(np.mean(maes)), profondeur, demi_vie, int(np.mean(arbres))))
        _, profondeur, demi_vie, n = min(essais, key=lambda e: e[0])
        r = {"profondeur": profondeur, "demi_vie_ans": demi_vie, "n_arbres": n}
    m = _xgb(cfg, max_depth=r["profondeur"], n_estimators=r["n_arbres"])
    return m.fit(X, y, sample_weight=poids_recents(dates, r["demi_vie_ans"])), dict(r)


def entrainer(modele: str, jeu: str, X, y, dates, cfg: dict):
    if modele == "ols":
        return OLSVariante(list(X.columns)).fit(X, y), {}
    if modele == "gb":
        return gradient_boosting(X, y, cfg)
    if modele == "xgb":
        return xgboost(X, y, dates, cfg)
    r = cfg["modele_lourd"]
    m = TabPFNContextes(r["version"], r["taille_contexte"], r["annees_contexte"], r["n_contextes"], cfg["seed"])
    return m.fit(X, y, dates), {k: r[k] for k in ("taille_contexte", "annees_contexte", "n_contextes")}


# --- Les contributions --------------------------------------------------------------------------

def shapley(predire, X: pd.DataFrame, fond: pd.DataFrame, blocs: dict[str, list[str]], n: int, seed: int):
    """Valeurs de Shapley par permutations antithétiques, en MW : une ligne par heure, une colonne par facteur.

    On part d'une heure de référence tirée dans `fond` et on remplace ses facteurs un par un par ceux
    de l'heure expliquée ; ce que la prévision gagne à chaque pas revient au facteur remplacé. Chaque
    ordre de remplacement est suivi de son inverse. Renvoie aussi la prévision moyenne des références :
    référence + somme des contributions = prévision, exactement.
    """
    rng = np.random.default_rng(seed)
    noms, cols = list(blocs), list(X.columns)
    pos = [[cols.index(c) for c in blocs[f]] for f in noms]
    x, f = X.to_numpy(dtype=float), fond.to_numpy(dtype=float)
    etapes, plan = [], []
    for i in range(len(x)):
        for _ in range(n):
            ref, ordre = f[rng.integers(len(f))], rng.permutation(len(noms))
            for o in (ordre, ordre[::-1]):
                ligne = ref.copy()
                debut = len(etapes)
                etapes.append(ligne.copy())
                for j in o:
                    ligne[pos[j]] = x[i, pos[j]]
                    etapes.append(ligne.copy())
                plan.append((i, debut, o))
    uniques, inverse = np.unique(np.array(etapes), axis=0, return_inverse=True)  # beaucoup d'étapes se répètent
    p = np.asarray(predire(pd.DataFrame(uniques, columns=cols).astype(X.dtypes)))[inverse.ravel()]
    phi, base = np.zeros((len(x), len(noms))), np.zeros(len(x))
    for i, d, o in plan:
        phi[i, o] += np.diff(p[d:d + len(o) + 1])
        base[i] += p[d]
    return phi / (2 * n), base / (2 * n)


def prevoir(m, X: pd.DataFrame) -> np.ndarray:
    """La prévision, calculée une seule fois pour les heures qui ont exactement les mêmes variables."""
    uniques = X.drop_duplicates()
    p = pd.Series(m.predict(uniques), index=pd.MultiIndex.from_frame(uniques))
    return p.reindex(pd.MultiIndex.from_frame(X)).to_numpy()


def heures_expliquees(dates: pd.Series, seed: int) -> np.ndarray:
    """Le même nombre d'heures tirées dans chaque mois : positions dans la table des heures évaluées."""
    mois = pd.Series(dates.dt.tz_convert("Europe/Paris").dt.month.to_numpy())
    return np.sort(mois.groupby(mois).sample(N_EXPLIQUEES, random_state=seed).index.to_numpy())


# --- Une combinaison ----------------------------------------------------------------------------

def donnees(cfg: dict):
    """Entraînement (météo observée) et heures de 2024 qui ont une météo prévue la veille complète."""
    train, val = load_fold("train"), load_fold("validation")
    Xa, Xv = variables_recentes(train, cfg, "observee"), variables_recentes(val, cfg, "prevue")
    ok = Xv[METEO].notna().all(axis=1).to_numpy()
    return Xa, train[TARGET].astype(float), train["date_heure"], Xv[ok].reset_index(drop=True), val[ok].reset_index(drop=True)


def calculer(modele: str, jeu: str, cfg: dict, threads: int = 1) -> str:
    """Entraîne, prévoit 2024, explique 180 heures et écrit le résultat. Ne refait pas ce qui existe."""
    dest = SORTIE / f"{modele}_{jeu}.npz"
    if dest.exists():
        return dest.name
    from threadpoolctl import threadpool_limits
    if modele == "tabpfn":
        import torch
        torch.set_num_threads(threads)
    cfg = {**cfg}
    with threadpool_limits(threads):
        Xa, y, dates, Xv, val = donnees(cfg)
        cols = variables(jeu, cfg)
        m, reglages = entrainer(modele, jeu, Xa[cols], y, dates, cfg)
        pred = prevoir(m, Xv[cols])
        idx = heures_expliquees(val["date_heure"], cfg["seed"])
        recentes = Xa[cols][(dates > dates.max() - pd.Timedelta(days=730.5)).to_numpy()].dropna()
        fond = recentes.sample(500, random_state=cfg["seed"])
        # TabPFN : un seul des 3 contextes pour les contributions, sinon le calcul est trois fois plus long
        if modele == "tabpfn":
            m.contextes_ = m.contextes_[:1]
        phi, base = shapley(m.predict, Xv[cols].iloc[idx], fond, facteurs(jeu, cfg), N_PERMUTATIONS, cfg["seed"])
    SORTIE.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part.npz")
    np.savez_compressed(tmp, pred=pred, idx=idx, phi=phi, base=base, facteurs=list(facteurs(jeu, cfg)),
                        reglages=json.dumps(reglages))
    tmp.rename(dest)
    return dest.name


# --- Ce qui ne concerne que TabPFN (page du modèle final) -----------------------------------------

def _tabpfn(Xc, yc, cfg: dict, graine: int):
    from tabpfn import TabPFNRegressor
    from tabpfn.constants import ModelVersion
    r = cfg["modele_lourd"]
    m = TabPFNRegressor.create_default_for_version(ModelVersion(r["version"]), device="cpu", random_state=graine)
    return m.fit(Xc, yc)


def intervalles(cfg: dict) -> str:
    """Les bornes à 80 % que TabPFN donne avec sa prévision (moyenne des 3 contextes, comme en F.3)."""
    dest = SORTIE / "tabpfn_intervalles.npz"
    if not dest.exists():
        Xa, y, dates, Xv, _ = donnees(cfg)
        m, _ = entrainer("tabpfn", "crmn", Xa, y, dates, cfg)
        q = [np.column_stack(_tabpfn(Xc, yc, cfg, cfg["seed"] + k).predict(Xv, output_type="quantiles", quantiles=[0.1, 0.9]))
             for k, (Xc, yc) in enumerate(m.contextes_)]
        np.savez_compressed(dest, q=np.mean(q, axis=0))
    return dest.name


def courbe_contexte(cfg: dict, tailles=(50, 100, 250, 500, 1000, 2000)) -> str:
    """L'erreur selon le nombre d'heures montrées : un contexte par taille, sur 1 500 heures de 2024."""
    os.environ["TABPFN_ALLOW_CPU_LARGE_DATASET"] = "1"  # tabpfn refuse par défaut plus de 1 000 heures sans GPU : trop lent
    dest = SORTIE / "tabpfn_contexte.json"
    if not dest.exists():
        Xa, y, dates, Xv, val = donnees(cfg)
        mesure = val.sample(N_MESURE, random_state=cfg["seed"]).index
        res = []
        for t in tailles:
            m = TabPFNContextes(cfg["modele_lourd"]["version"], t, cfg["modele_lourd"]["annees_contexte"], 1, cfg["seed"])
            p = m.fit(Xa, y, dates).predict(Xv.loc[mesure])
            res.append({"taille": t, "mae": round(float(mean_absolute_error(val.loc[mesure, TARGET], p)), 1)})
        dest.write_text(json.dumps(res), encoding="utf-8")
    return dest.name


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Fait tourner les modèles de l'interface sur la validation 2024.")
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--modeles", nargs="+", default=MODELES, choices=MODELES)
    p.add_argument("--jeux", nargs="+", default=JEUX, choices=JEUX)
    p.add_argument("--processus", type=int, default=4)
    a = p.parse_args()
    cfg = load_config(a.config)
    SORTIE.mkdir(parents=True, exist_ok=True)
    taches = [(m, j) for m in a.modeles for j in reversed(a.jeux)]
    for nom in Parallel(n_jobs=a.processus, return_as="generator_unordered")(delayed(calculer)(m, j, cfg) for m, j in taches):
        print(nom, flush=True)
    if "tabpfn" in a.modeles:
        print(intervalles(cfg), courbe_contexte(cfg))
