"""Les métriques : deux lecteurs, deux familles.

Pour l'ingénieur : MAE en MW et en %, RMSE, biais (erreur moyenne signée), part des heures sous-estimées.
L'OLS avec météo (ols_meteo) est évalué avec la météo prévue la veille, qui manque avant le
19 janvier 2024 : ses métriques portent sur moins d'heures. Le bloc "meteo" refait la comparaison
de tous les modèles sur ces heures communes, avec les intervalles de confiance des écarts ;
le bloc "lourd" fait de même sur les heures que couvre le modèle lourd (heavy).
Pour le décideur : l'écart à la prévision J-1 de RTE (le seuil d'utilité), et le coût asymétrique
des écarts dès que config.yaml donne le rapport entre sous-estimation et surestimation.

Attention : une métrique se calcule sur le pli de validation pendant tout le cours.
Le pli de test ne sert qu'une fois, à make compare (jalon 2), après que la règle du champion
a été écrite dans DECISIONS.md.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from energie.config import ROOT, load_config
from energie.data import REFERENCE, TARGET
from energie.features import split_xy
from energie.model import load_model
from energie.split import FOLDS, load_fold


def asymmetric_cost(y, pred, ratio: float) -> float:
    """Coût moyen par heure, en « MW surestimés équivalents » : un MW sous-estimé pèse ratio fois plus."""
    e = np.asarray(pred, dtype=float) - np.asarray(y, dtype=float)
    return float(np.mean(np.where(e < 0, -ratio * e, e)))


def cout_ecarts_eur(y, pred, cout_mwh: dict) -> float:
    """Le coût total des écarts en euros : chaque MWh sous-estimé et surestimé, à son prix (config.yaml)."""
    e = np.asarray(pred, dtype=float) - np.asarray(y, dtype=float)
    return float(np.sum(np.where(e < 0, -e * cout_mwh["sous_estime"], e * cout_mwh["surestime"])))


def metrics(y, pred, ratio: float | None = None, cout_mwh: dict | None = None) -> dict:
    """Le bloc de métriques complet pour une prévision sur un pli. Les heures sans prévision sont ignorées.

    Avec cout_mwh (€/MWh sous-estimé et surestimé), ajoute le coût des écarts sur le pli, en millions d'euros.
    """
    y = np.asarray(y, dtype=float)
    pred = np.asarray(pred, dtype=float)
    ok = ~np.isnan(pred) & ~np.isnan(y)
    y, pred = y[ok], pred[ok]
    e = pred - y
    out = {
        "n_heures": int(len(y)),
        "mae_mw": round(float(np.mean(np.abs(e))), 1),
        "mae_pct": round(float(100 * np.mean(np.abs(e)) / np.mean(y)), 2),
        "rmse_mw": round(float(np.sqrt(np.mean(e**2))), 1),
        "biais_mw": round(float(np.mean(e)), 1),
        "part_sous_estimee": round(float(np.mean(e < 0)), 4),
    }
    out["cout_asymetrique"] = None if ratio is None else round(asymmetric_cost(y, pred, ratio), 1)
    if cout_mwh is not None:
        out["cout_ecarts_meur"] = round(cout_ecarts_eur(y, pred, cout_mwh) / 1e6, 1)
    return out


def rte_bias_previous_year(cfg: dict, fold: str) -> float:
    """L'écart moyen (prévision J-1 de RTE moins réalisé) sur l'année qui précède le pli.

    Depuis 2023, la prévision de RTE est environ 1 100 MW sous la consommation publiée, de façon
    systématique (cahier des charges, section 3). Pour une comparaison honnête, on la corrige de cet
    écart, mesuré sur l'année précédente seulement : aucune information du pli évalué n'est utilisée.
    """
    annee = cfg["split"][fold][0] - 1
    pli = next(f for f in FOLDS if cfg["split"][f][0] <= annee <= cfg["split"][f][1])
    d = load_fold(pli)
    d = d[d["annee"] == annee]
    return float((d[REFERENCE] - d[TARGET]).mean())


def references(df, y, cfg: dict, fold: str, ratio, cout_mwh=None) -> dict:
    """La prévision J-1 de RTE, brute et corrigée de son écart moyen de l'année précédente."""
    biais = rte_bias_previous_year(cfg, fold)
    corrigee = metrics(y, df[REFERENCE] - biais, ratio, cout_mwh)
    corrigee["correction_mw"] = round(-biais, 1)
    return {"reference_rte_j1": metrics(y, df[REFERENCE], ratio, cout_mwh), "reference_rte_j1_corrigee": corrigee}


def evaluate_models(cfg: dict, fold: str = "validation") -> dict:
    """Tous les modèles sauvés et les références RTE, sur un pli : le contenu de metrics.json."""
    df = load_fold(fold)
    X, y = split_xy(df, cfg)
    ratio = cfg.get("ratio_cout_sous_sur")
    cout_mwh = cfg.get("cout_mwh_eur")
    a0, a1 = cfg["split"][fold]
    out = {"pli": fold, "annees": [a0, a1], "ratio_cout_sous_sur": ratio, "cout_mwh_eur": cout_mwh, "modeles": {}}
    from energie.boosting import predire  # imports tardifs : ces modules importent celui-ci
    from energie.lourd import bloc_lourd
    from energie.meteo import bloc_meteo, predire_meteo

    preds = {name: load_model(name).predict(X) for name in ("naive", "baseline")}
    m_meteo = load_model("ols_meteo")
    preds["ols_meteo"] = predire_meteo(m_meteo, df, cfg, "prevue")  # NaN sans prévision météo : heures ignorées
    for name in ("xgboost", "heavy"):  # TabPFN prend plusieurs minutes sans carte graphique
        preds[name] = predire(load_model(name), df, cfg, "prevue")
    for name, p in preds.items():
        out["modeles"][name] = metrics(y, p, ratio, cout_mwh)
    out["modeles"].update(references(df, y, cfg, fold, ratio, cout_mwh))
    biais = rte_bias_previous_year(cfg, fold)
    rte = {"reference_rte_j1": df[REFERENCE].to_numpy(), "reference_rte_j1_corrigee": df[REFERENCE].to_numpy() - biais}
    out["meteo"] = bloc_meteo(df, y, {"baseline": preds["baseline"], "ols_meteo": preds["ols_meteo"], **rte}, m_meteo, cfg)
    out["lourd"] = bloc_lourd(df, y, {**{k: preds[k] for k in ("baseline", "ols_meteo", "xgboost", "heavy")}, **rte}, cfg)
    return out


def print_table(res: dict) -> None:
    _lignes(res["modeles"])
    for bloc, cle, quoi in (("meteo", "heures_avec_prevision", "celles qui ont une prévision météo de la veille"),
                            ("lourd", "heures_communes", "celles que couvrent aussi le XGBoost et le modèle lourd")):
        if bloc not in res:
            continue
        b = res[bloc]
        print(f"\nMêmes {b[cle]} heures ({quoi}) :")
        _lignes(b["modeles"])
        for k, v in b["ecarts_mae_ic95"].items():
            print(f"  écart de MAE {k:45s} {v['mw']:+7.1f} MW, IC 95 % [{v['ic95'][0]:+.1f} ; {v['ic95'][1]:+.1f}]")


def _lignes(modeles: dict) -> None:
    for name, m in modeles.items():
        print(f"{name:25s} MAE {m['mae_mw']:7.1f} MW ({m['mae_pct']:.2f} %)  RMSE {m['rmse_mw']:7.1f}  "
              f"biais {m['biais_mw']:+7.1f}  sous-estimée {100 * m['part_sous_estimee']:.0f} % des heures"
              + (f"  coût {m['cout_ecarts_meur']:.0f} M€" if "cout_ecarts_meur" in m else ""))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Les métriques des modèles sauvés, sur la validation.")
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--fold", default="validation", help="validation (toujours) ; test seulement via make compare")
    p.add_argument("--out", type=Path, default=ROOT / "metrics.json")
    a = p.parse_args()
    if a.fold == "test":
        raise SystemExit("Le pli de test ne se lit qu'avec make compare, une seule fois, au jalon 2.")
    cfg = load_config(a.config)
    res = evaluate_models(cfg, a.fold)
    a.out.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print_table(res)
