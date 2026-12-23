"""Le XGBoost et le niveau récent : pas de fuite dans ses variables, réglages figés, gain établi sur l'OLS."""

import numpy as np
import pandas as pd
import pytest

from energie.data import TARGET
from energie.boosting import colonnes, poids_recents, predire, regler, table_niveau, variables_recentes
from energie.model import MODELS_DIR, load_model
from energie.split import load_fold


def test_aucune_variable_interdite(cfg):
    assert not set(colonnes(cfg)) & set(cfg["excluded_features"])


def test_niveau_recent_ignore_les_36_dernieres_heures(raw, cfg):
    """Même test que test_leakage : on abîme tout ce qui suit T, rien ne bouge jusqu'à T + 36 h."""
    t0 = pd.Timestamp("2024-03-15T11:00:00Z")
    abime = raw.copy()
    apres = abime["date_heure"] > t0
    abime.loc[apres, TARGET] = np.random.default_rng(0).uniform(0, 1e6, apres.sum())
    fin = t0 + pd.Timedelta(hours=cfg["horizon_max_heures"])
    a, b = table_niveau(raw, cfg), table_niveau(abime, cfg)
    pd.testing.assert_frame_equal(a.loc[:fin], b.loc[:fin])
    assert not a.loc[fin:].equals(b.loc[fin:])  # le test voit bien quelque chose bouger ensuite


def test_poids_divise_par_deux_a_chaque_demi_vie():
    dates = pd.Series(pd.to_datetime(["2016-01-01", "2020-01-01", "2024-01-01"], utc=True))
    assert np.allclose(poids_recents(dates, 4), [0.25, 0.5, 1.0], atol=1e-3)
    assert poids_recents(dates, None) is None


def test_reglages_choisis_sans_la_validation(cfg, monkeypatch):
    """regler() ne doit ouvrir que le pli d'entraînement."""
    import energie.boosting as boosting
    ouverts = []

    def espion(nom):
        ouverts.append(nom)
        return load_fold(nom).tail(3000).reset_index(drop=True)

    monkeypatch.setattr(boosting, "load_fold", espion)
    essais = regler(cfg, profondeurs=(2,), demi_vies=(None,))
    assert ouverts == ["train"] and len(essais) == 1


def test_xgboost_bat_l_ols_meteo(cfg):
    """Si make train a tourné : le gain sur l'OLS avec météo est établi (IC à 95 %, blocs de jours)."""
    if not (MODELS_DIR / "xgboost.pkl").exists():
        pytest.skip("lancez make train")
    from energie.meteo import predire_meteo
    from energie.sans_2020 import ic_ecart_mae
    val = load_fold("validation")
    y = val[TARGET].to_numpy(dtype=float)
    prevu = predire(load_model("xgboost"), val, cfg)
    ols = predire_meteo(load_model("ols_meteo"), val, cfg)
    janvier = (val["date_heure"] < pd.Timestamp("2024-01-19 12:00", tz="UTC")).to_numpy()
    assert np.isnan(prevu[janvier]).all()  # sans prévision météo, pas de prévision de consommation
    ok = ~np.isnan(prevu) & ~np.isnan(ols)
    jours = val["date_heure"].dt.tz_convert("Europe/Paris").dt.date.to_numpy()[ok]
    _, _, haut = ic_ecart_mae(y[ok], prevu[ok], ols[ok], jours, cfg["seed"])
    assert haut < 0


def test_variables_dans_l_ordre_du_pli(raw, cfg):
    val = load_fold("validation").sample(200, random_state=0)
    X = variables_recentes(val, cfg, "observee", raw)
    assert list(X.index) == list(val.index) and np.allclose(X["conso_moins_48h"], val["conso_moins_48h"])
