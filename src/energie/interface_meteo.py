"""La météo détaillée de l'interface : vent, soleil, nuages, pluie et humidité, en moyenne France 2012-2024.

    pip install omfiles aiohttp && python -m energie.interface_meteo      (réseau, quelques minutes)

Exploration seulement : aucun modèle ne lit ces variables. Elles servent à voir les liens entre la météo,
la production et la consommation. Même source que chargement_meteo.py (ERA5, via Open-Meteo, CC BY 4.0),
mêmes 13 villes, mêmes poids de population. On lit les fichiers ouverts d'Open-Meteo sur AWS plutôt que
l'API, dont le quota journalier ne suffit pas pour 13 ans, 13 villes et 6 variables.

2025 n'est pas téléchargée : c'est l'année du pli de test.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from chargement_meteo import VILLES
from energie.config import ROOT

SOURCE = "https://openmeteo.s3.amazonaws.com/data/copernicus_era5"
FICHIER = ROOT / "data" / "raw" / "meteo_detail.csv"
TRANCHE = 504  # heures par fichier pour les années récentes
ANNEES = range(2012, 2025)
BRUTES = ["temperature_2m", "dew_point_2m", "precipitation", "shortwave_radiation", "cloud_cover",
          "wind_u_component_100m", "wind_v_component_100m"]


def _systeme():
    from fsspec.implementations.http import HTTPFileSystem

    class Http(HTTPFileSystem):
        async def _cat_file(self, url=None, start=None, end=None, path=None, **k):  # omfiles nomme l'argument path
            return await super()._cat_file(url or path, start=start, end=end)

    return Http()


def _lire(fs, chemin: str) -> np.ndarray:
    """Un fichier aux 13 villes (point de grille ERA5 le plus proche, 0,25°) : une ligne par ville."""
    from omfiles import OmFileReader

    r = OmFileReader.from_fsspec(fs, f"{SOURCE}/{chemin}.om")
    return np.array([r[round((v.lat + 90) * 4), round((v.lon + 180) * 4), :] for v in VILLES.itertuples()])


def _serie(fs, variable: str, annee: int) -> np.ndarray:
    """Une année entière : un fichier annuel, ou des tranches de 504 h quand l'année n'est pas encore regroupée."""
    try:
        return _lire(fs, f"{variable}/year_{annee}")
    except FileNotFoundError:
        debut, fin = (int(pd.Timestamp(f"{a}-01-01", tz="UTC").timestamp()) // 3600 for a in (annee, annee + 1))
        tranches = range(debut // TRANCHE, (fin - 1) // TRANCHE + 1)
        x = np.concatenate([_lire(fs, f"{variable}/chunk_{k}") for k in tranches], axis=1)
        d = debut - tranches[0] * TRANCHE
        return x[:, d:d + fin - debut]


def humidite(t: np.ndarray, rosee: np.ndarray) -> np.ndarray:
    """L'humidité relative (%) à partir de la température et du point de rosée (formule de Magnus)."""
    return 100 * np.exp(17.625 * rosee / (243.04 + rosee) - 17.625 * t / (243.04 + t))


def construire() -> pd.DataFrame:
    fs = _systeme()
    with ThreadPoolExecutor(32) as pool:
        lus = {(v, a): pool.submit(_serie, fs, v, a) for v in BRUTES for a in ANNEES}
        annees = []
        for a in ANNEES:
            b = {v: lus[v, a].result() for v in BRUTES}
            villes = {
                "humidite": humidite(b["temperature_2m"], b["dew_point_2m"]),
                "pluie": b["precipitation"],
                "ensoleillement": b["shortwave_radiation"],
                "nuages": b["cloud_cover"],
                "vent": np.hypot(b["wind_u_component_100m"], b["wind_v_component_100m"]),
                "temperature_controle": b["temperature_2m"],
            }
            poids = VILLES["poids"].to_numpy()
            heures = pd.date_range(f"{a}-01-01", periods=b["precipitation"].shape[1], freq="h", tz="UTC")
            annees.append(pd.DataFrame({k: poids @ v for k, v in villes.items()}, index=heures))
            print(a, "ok", flush=True)
    df = pd.concat(annees).round(3)
    df.index.name = "date_heure"
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(FICHIER)
    return df


if __name__ == "__main__":
    print(construire().describe().round(2).to_string())
