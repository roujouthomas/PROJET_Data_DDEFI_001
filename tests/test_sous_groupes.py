"""L'erreur par sous-groupe de MODEL_CARD.md : mêmes heures pour tous, bons groupes."""

import numpy as np
import pandas as pd

from energie.sous_groupes import SAISONS, decouper, par_groupe


def test_par_groupe_ignore_les_heures_non_couvertes_par_tous():
    y = [100.0, 100.0, 100.0, 100.0]
    preds = {"a": [110.0, 90.0, np.nan, 130.0], "b": [100.0, 100.0, 0.0, 120.0]}
    r = par_groupe(y, preds, pd.Series(["x", "x", "x", "z"]))
    assert r.loc["x", "n_heures"] == 2  # l'heure sans prévision de a ne compte pas non plus pour b
    assert r.loc["x", "mae_a"] == 10 and r.loc["x", "biais_a"] == 0
    assert r.loc["x", "mae_b"] == 0
    assert r.loc["z", "mae_b"] == 20 and r.loc["z", "biais_b"] == 20


def test_decouper():
    df = pd.DataFrame({"mois": [1, 7], "heure_type_jour": ["05_semaine", "18_dimanche_ferie"]})
    d = decouper(df)
    assert list(d["saison"]) == ["hiver", "été"]
    assert list(d["heure"]) == ["00 h à 05 h", "18 h à 23 h"]
    assert list(d["type de jour"]) == ["semaine", "dimanche_ferie"]
    assert set(SAISONS) == set(range(1, 13))
