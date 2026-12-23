"""Le modèle lourd (TabPFN) : contexte tiré au bon endroit, résultat stable, gain établi, test 2025 fermé."""

import json

import numpy as np
import pandas as pd
import pytest

from energie.boosting import predire, variables_recentes
from energie.config import ROOT
from energie.data import TARGET
from energie.lourd import TabPFNContextes
from energie.split import load_fold


@pytest.fixture(scope="module")
def petit(cfg):
    """Un seul petit contexte : le calcul prend quelques secondes au lieu de plusieurs minutes."""
    train = load_fold("train")
    return TabPFNContextes(taille=100, n=1, seed=cfg["seed"]).fit(
        variables_recentes(train, cfg, "observee"), train[TARGET], train["date_heure"])


def test_contexte_tire_dans_les_annees_recentes_de_l_entrainement(petit):
    train = load_fold("train")
    X, y = petit.contextes_[0]
    dates = train.loc[X.index, "date_heure"]
    assert len(X) == 100 and dates.min() > pd.Timestamp("2021-12-30", tz="UTC")
    assert np.array_equal(y, train.loc[X.index, TARGET])  # chaque heure garde sa propre consommation


def test_prevision_stable_et_vide_sans_meteo(petit, cfg):
    """Deux calculs donnent la même prévision ; sans prévision météo archivée, pas de prévision."""
    val = load_fold("validation")
    df = pd.concat([val.head(24), val.tail(24)])
    a, b = predire(petit, df, cfg), predire(petit, df, cfg)
    assert np.isnan(a[:24]).all() and not np.isnan(a[24:]).any()
    assert np.array_equal(a, b, equal_nan=True)


def test_gains_etablis_dans_metrics_json():
    """Relit metrics.json : refaire la prévision de toute l'année prendrait plusieurs minutes."""
    bloc = json.loads((ROOT / "metrics.json").read_text(encoding="utf-8"))["lourd"]
    for ecart in ("heavy_moins_ols_meteo", "heavy_moins_xgboost"):
        assert bloc["ecarts_mae_ic95"][ecart]["ic95"][1] < 0, f"{ecart} : gain non établi"


def test_compare_refuse_sans_regle_du_champion():
    """Le pli de test reste fermé tant que la règle est le texte à trous du gabarit."""
    from energie.compare import regle_ecrite
    assert not regle_ecrite("rien")
    assert not regle_ecrite("- **Règle du champion** : [quel modèle gagne, sur quelle métrique]")
    assert regle_ecrite("- **Règle du champion** : la MAE la plus basse, IC à 95 % sans zéro.")
