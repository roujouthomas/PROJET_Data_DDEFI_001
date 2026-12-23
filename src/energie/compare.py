"""make compare : tous les modèles et la référence RTE sur le pli de test, une seule fois, au jalon 2.

Règle du cours : on n'ouvre ce fichier qu'après avoir écrit dans DECISIONS.md la règle du
champion (quel modèle gagne, à quelle condition, avec quel intervalle). Le script le vérifie
grossièrement : il refuse de tourner si DECISIONS.md ne contient pas la ligne « Règle du champion »,
ou si cette ligne est encore le texte à trous du gabarit.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from energie.boosting import predire
from energie.config import ROOT, load_config
from energie.evaluate import metrics, print_table, references
from energie.features import split_xy
from energie.meteo import predire_meteo
from energie.model import heavy, load_model, save_model
from energie.split import load_fold


def regle_ecrite(decisions: str) -> bool:
    """La règle du champion est écrite : le titre est là, et le texte à trous du gabarit n'y est plus."""
    return "Règle du champion" in decisions and "[quel modèle gagne" not in decisions


def main(cfg: dict, out: Path) -> dict:
    decisions = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    if not regle_ecrite(decisions):
        raise SystemExit("Écrivez d'abord la « Règle du champion » dans DECISIONS.md, puis relancez make compare.")
    df = load_fold("test")
    X, y = split_xy(df, cfg)
    ratio = cfg.get("ratio_cout_sous_sur")
    out_d = {"pli": "test", "annees": cfg["split"]["test"], "modeles": {}}
    for name in ("naive", "baseline"):
        out_d["modeles"][name] = metrics(y, load_model(name).predict(X), ratio)
    # L'OLS avec météo, avec la température prévue la veille (2025 entier est couvert).
    out_d["modeles"]["ols_meteo"] = metrics(y, predire_meteo(load_model("ols_meteo"), df, cfg, "prevue"), ratio)
    out_d["modeles"]["xgboost"] = metrics(y, predire(load_model("xgboost"), df, cfg, "prevue"), ratio)
    try:
        hv = load_model("heavy")
    except FileNotFoundError:
        hv = heavy(cfg)
        save_model(hv, "heavy")
    out_d["modeles"]["heavy"] = metrics(y, predire(hv, df, cfg, "prevue"), ratio)
    out_d["modeles"].update(references(df, y, cfg, "test", ratio))
    out.write_text(json.dumps(out_d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out_d


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--out", type=Path, default=ROOT / "compare.json")
    a = p.parse_args()
    print_table(main(load_config(a.config), a.out))
