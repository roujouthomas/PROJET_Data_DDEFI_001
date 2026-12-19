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


def test_ajouter_meteo_croise_le_chauffage_avec_l_heure():
    from energie.meteo import HEURES, METEO, ajouter_meteo
    idx = pd.date_range("2024-01-08 06:00", periods=3, freq="h", tz="UTC")  # 7 h, 8 h, 9 h à Paris
    fold = pd.DataFrame({"date_heure": idx, "heure_type_jour": ["07_semaine", "08_semaine", "09_semaine"]})
    meteo = pd.DataFrame({"temperature": [5.0, 10.0, 20.0], "temperature_lissee": 0.0,
                          "degres_chauffage": [10.0, 5.0, 0.0], "degres_clim": 0.0}, index=idx)
    out = ajouter_meteo(fold, meteo)
    assert list(out["temperature"]) == [5.0, 10.0, 20.0]  # jointure à la bonne heure
    assert out.loc[0, "h07"] == 10.0 and out.loc[0, "h08"] == 0.0
    assert out.loc[1, "h08"] == 5.0
    # la somme des colonnes horaires redonne les degrés de chauffage : une seule heure active par ligne
    assert np.allclose(out[HEURES].sum(axis=1), out["degres_chauffage"])
    assert set(METEO) <= set(out.columns)


def test_fichier_meteo_versionne_conforme():
    """data/meteo_france.csv est versionné : make reproduce ne dépend pas d'Open-Meteo."""
    from chargement_meteo import empreinte
    from energie.meteo import EMPREINTE, FICHIER, lire_meteo
    assert empreinte(FICHIER) == EMPREINTE.read_text().split()[0]
    m = lire_meteo()
    assert m["observee"].notna().all()  # ERA5 : aucune heure manquante de 2012 à 2025
    prevue = m["prevue"].dropna()
    assert prevue.index.min() == pd.Timestamp("2024-01-19 12:00", tz="UTC")  # pas d'archive avant
    assert prevue.index.max() == pd.Timestamp("2025-12-31 23:00", tz="UTC")


def test_predire_meteo_nan_sans_prevision(cfg):
    """Sans prévision météo, pas de prévision de consommation (plutôt qu'une température inventée)."""
    from energie.meteo import ols_meteo, predire_meteo
    from energie.split import load_fold
    val = load_fold("validation")
    pred = predire_meteo(ols_meteo(cfg), val, cfg, "prevue")
    janvier = (val["date_heure"] < pd.Timestamp("2024-01-19 12:00", tz="UTC")).to_numpy()
    assert np.isnan(pred[janvier]).all() and not np.isnan(pred[~janvier]).any()
