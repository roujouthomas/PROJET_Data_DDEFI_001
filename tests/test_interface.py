"""L'interface : les contributions s'additionnent, et les fichiers que lit la page suivent les règles du dépôt."""

import json

import numpy as np
import pandas as pd
import pytest

from energie.config import ROOT, load_config
from energie.interface_modeles import JEUX, MODELES, facteurs, shapley, variables

DONNEES = ROOT / "app" / "interface" / "donnees"
cfg = load_config()


def _lire(nom):
    chemin = DONNEES / f"{nom}.json"
    if not chemin.exists():
        pytest.skip(f"{chemin.name} absent : make interface-donnees")
    return json.loads(chemin.read_text(encoding="utf-8"))


def test_shapley_exact_sur_un_modele_additif():
    """Sur un modèle linéaire, la contribution attendue est poids × (valeur − moyenne des références)."""
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.normal(size=(6, 3)), columns=list("abc"))
    fond = pd.DataFrame([[1.0, 2.0, 3.0]], columns=list("abc"))
    poids = np.array([2.0, -1.0, 0.5])
    phi, base = shapley(lambda t: t.to_numpy() @ poids, X, fond, {"a": ["a"], "bc": ["b", "c"]}, 3, 0)
    e = (X - fond.iloc[0]) * poids
    np.testing.assert_allclose(phi, np.column_stack([e["a"], e["b"] + e["c"]]))
    np.testing.assert_allclose(base + phi.sum(axis=1), X.to_numpy() @ poids)


def test_aucune_colonne_interdite_et_chaque_variable_expliquee():
    for jeu in JEUX:
        cols = variables(jeu, cfg)
        assert not set(cols) & set(cfg["excluded_features"])
        assert sorted(c for bloc in facteurs(jeu, cfg).values() for c in bloc) == sorted(cols)


def test_l_annee_de_test_n_est_nulle_part():
    fin = pd.Timestamp("2025-01-01", tz="Europe/Paris").timestamp()
    jour = _lire("jour")
    assert pd.Timestamp(jour["debut"]) + pd.Timedelta(days=jour["n"] - 1) == pd.Timestamp("2024-12-31")
    h = _lire("heures_2024")
    assert h["debut"] + 3600 * (len(h["series"]["consommation"]) - 1) < fin
    liens = _lire("liens")
    assert max(liens["nuage"]["t"]) < fin and max(liens["par_degre"]) == "2024"
    assert max(_lire("validation")["t"]) < fin and max(_lire("tabpfn")["contexte"]["t"]) < fin


def test_les_chiffres_sont_ceux_de_metrics_json():
    """Le modèle final et ses références affichent les mêmes MAE que make reproduce, sur les mêmes heures."""
    attendu = json.loads((ROOT / "metrics.json").read_text(encoding="utf-8"))["lourd"]["modeles"]
    v = _lire("validation")
    obtenu = {"heavy": v["grille"]["tabpfn"]["crmn"], "xgboost": v["grille"]["xgb"]["crmn"], "ols_meteo": v["scores"]["ols_depot"],
              "reference_rte_j1": v["scores"]["rte"], "reference_rte_j1_corrigee": v["scores"]["rte_corrigee"]}
    for nom, m in obtenu.items():
        assert m["n_heures"] == attendu[nom]["n_heures"]
        assert m["mae_mw"] == pytest.approx(attendu[nom]["mae_mw"], abs=1), nom


def test_chaque_modele_et_chaque_combinaison_sont_la():
    v = _lire("validation")
    n = len(v["t"])
    for jeu in JEUX:
        f = _lire(f"prevision_{jeu}")
        assert set(f) == set(MODELES)
        for m in MODELES:
            assert len(f[m]["pred"]) == n and None not in f[m]["pred"]
            assert f[m]["facteurs"] == list(facteurs(jeu, cfg))
            mae = np.mean(np.abs(np.array(f[m]["pred"]) - np.array(v["reel"])))
            assert mae == pytest.approx(v["grille"][m][jeu]["mae_mw"], abs=1)
