"""La température France pondérée : tests hors ligne, sur des données fabriquées (aucun téléchargement)."""

import numpy as np
import pandas as pd
import pytest

from chargement_meteo import VILLES, ajouter_derivees, moyenne_ponderee


def _meteo(valeurs: dict, heures: int = 3) -> pd.DataFrame:
    """Format long de `lire()` : une ligne par ville et par heure, température constante par ville."""
    idx = pd.date_range("2024-01-01", periods=heures, freq="h", tz="Europe/Paris")
    return pd.concat(
        pd.DataFrame({"ville": v, "date_heure": idx, "temperature_2m": t}) for v, t in valeurs.items()
    )


def test_poids_somment_a_un():
    assert VILLES["poids"].sum() == pytest.approx(1.0)
    assert VILLES["ville"].is_unique
    assert len(VILLES) == 13  # une ville par région métropolitaine


def test_moyenne_ponderee_par_la_population():
    villes = pd.DataFrame({"ville": ["A", "B"], "poids": [0.75, 0.25]})
    t = moyenne_ponderee(_meteo({"A": 0.0, "B": 20.0}), villes)["temperature_2m"]
    assert np.allclose(t, 5.0)  # 0,75 x 0 + 0,25 x 20, et pas la moyenne simple 10


def test_ville_manquante_renormalise_les_poids():
    villes = pd.DataFrame({"ville": ["A", "B"], "poids": [0.75, 0.25]})
    meteo = _meteo({"A": 0.0, "B": 20.0})
    meteo.loc[meteo["ville"] == "A", "temperature_2m"] = np.nan
    t = moyenne_ponderee(meteo, villes)["temperature_2m"]
    assert np.allclose(t, 20.0)  # seule B reste : sa valeur, pas 0,25 x 20 = 5


def test_ville_inconnue_refusee():
    villes = pd.DataFrame({"ville": ["A"], "poids": [1.0]})
    with pytest.raises(ValueError):
        moyenne_ponderee(_meteo({"A": 0.0, "Z": 1.0}), villes)


def test_derivees_causales_et_degres_jours():
    idx = pd.date_range("2024-01-01", periods=96, freq="h", tz="Europe/Paris")
    t = pd.Series(np.where(np.arange(96) < 48, 0.0, 25.0), index=idx)
    d = ajouter_derivees(t)
    # Lissée : ne bouge pas avant le saut (pas de fuite du futur), puis monte progressivement.
    assert np.allclose(d["temperature_lissee"].iloc[:48], 0.0)
    assert 0.0 < d["temperature_lissee"].iloc[60] < 25.0
    # Degrés-jours : 15 °C de chauffage à 0 °C, 5 °C de climatisation à 25 °C.
    assert d["degres_chauffage"].iloc[0] == 15.0 and d["degres_clim"].iloc[0] == 0.0
    assert d["degres_chauffage"].iloc[-1] == 0.0 and d["degres_clim"].iloc[-1] == 5.0
