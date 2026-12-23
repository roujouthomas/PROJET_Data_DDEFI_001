"""Batch 2 : entraîner. Le naïf (J-7), l'OLS, l'OLS avec météo, le XGBoost et TabPFN, sauvés dans models/.

    python batch/train.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from energie.config import load_config  # noqa: E402
from energie.meteo import ols_meteo  # noqa: E402
from energie.model import baseline, boosting, heavy, naive, save_model  # noqa: E402

if __name__ == "__main__":
    cfg = load_config()
    for name, fn in (("naive", naive), ("baseline", baseline), ("ols_meteo", ols_meteo), ("xgboost", boosting),
                     ("heavy", heavy)):
        print(name, "→", save_model(fn(cfg), name))
