# %% [markdown]
# # Chargement de la météo : température France pondérée
#
# La consommation électrique française dépend d'abord de la température (chauffage électrique :
# environ 2 400 MW de plus par degré en moins l'hiver, selon RTE). Mais « la » température de la
# France n'existe pas : il fait 3 °C à Strasbourg quand il fait 12 °C à Marseille. On construit donc,
# comme RTE, une **température moyenne pondérée** sur plusieurs villes.
#
# - **Villes** : une grande ville par région métropolitaine (13 régions, Corse comprise).
# - **Poids** : la population de la région (INSEE, populations légales 2021). La consommation suit
#   la population, donc une heure froide à Paris pèse plus qu'une heure froide à Ajaccio.
# - **Source** : Open-Meteo, API « Historical Weather » (réanalyse ERA5 / ERA5-Land de Copernicus),
#   heure par heure depuis 1940, sans clé. Licence : CC BY 4.0 (citer Open-Meteo et Copernicus).
#
# ⚠️ **Limite à garder en tête (cahier des charges, garde-fous)** : ERA5 est une météo **réalisée**
# (reconstruite après coup), pas la prévision connue la veille à midi. Entraîner dessus rend le
# modèle un peu trop optimiste : l'erreur de la prévision météo J+1 (de l'ordre de 1 °C) s'ajoutera
# en production. Cette limite doit être chiffrée (par exemple en bruitant la température de ~1 °C
# sur la validation) ou levée avec des prévisions archivées.

# %%
import hashlib
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

try:  # display() existe dans Colab/Jupyter ; en ligne de commande on se rabat sur print()
    display
except NameError:
    display = print

URL = "https://archive-api.open-meteo.com/v1/archive"
RAW = Path("data/raw/meteo_villes.csv")
DEBUT, FIN = "2012-01-01", "2025-12-31"   # même période que config.yaml (données définitives)
VARIABLES = ["temperature_2m"]             # d'autres possibles : cloud_cover, wind_speed_10m, shortwave_radiation

# Une ville par région, pondérée par la population de la région (INSEE, populations légales 2021,
# en milliers d'habitants). Les poids sont normalisés plus bas : seule leur proportion compte.
VILLES = pd.DataFrame(
    [
        # ville,          région,                        lat,     lon,   population (milliers)
        ("Paris",         "Île-de-France",               48.857,  2.352, 12_317),
        ("Lyon",          "Auvergne-Rhône-Alpes",        45.764,  4.836,  8_114),
        ("Bordeaux",      "Nouvelle-Aquitaine",          44.838, -0.579,  6_069),
        ("Toulouse",      "Occitanie",                   43.605,  1.444,  6_022),
        ("Lille",         "Hauts-de-France",             50.629,  3.057,  5_995),
        ("Strasbourg",    "Grand Est",                   48.573,  7.752,  5_562),
        ("Marseille",     "Provence-Alpes-Côte d'Azur",  43.297,  5.381,  5_131),
        ("Nantes",        "Pays de la Loire",            47.218, -1.554,  3_873),
        ("Rennes",        "Bretagne",                    48.117, -1.678,  3_395),
        ("Rouen",         "Normandie",                   49.443,  1.100,  3_327),
        ("Dijon",         "Bourgogne-Franche-Comté",     47.322,  5.041,  2_800),
        ("Orléans",       "Centre-Val de Loire",         47.903,  1.909,  2_573),
        ("Ajaccio",       "Corse",                       41.919,  8.738,    347),
    ],
    columns=["ville", "region", "lat", "lon", "population"],
)
VILLES["poids"] = VILLES["population"] / VILLES["population"].sum()


def _tranches(debut: str, fin: str, annees: int = 3):
    """Découpe la période en tranches de quelques années : l'API facture une requête au prorata de sa durée."""
    d = pd.Timestamp(debut)
    while d <= pd.Timestamp(fin):
        f = min(d + pd.DateOffset(years=annees) - pd.Timedelta(days=1), pd.Timestamp(fin))
        yield d.strftime("%Y-%m-%d"), f.strftime("%Y-%m-%d")
        d = f + pd.Timedelta(days=1)


def _get(params: dict, essais: int = 8) -> dict:
    """Requête avec relance : au-delà de son quota par minute, l'API répond 429 ; on attend et on réessaie."""
    for i in range(essais):
        try:
            r = requests.get(URL, params=params, timeout=300)
        except requests.ConnectionError:  # connexion coupée en route : même traitement que le quota
            r = None
        if r is not None and r.status_code != 429:
            r.raise_for_status()
            return r.json()
        attente = min(60, 5 * 2**i)
        print(f"    quota atteint ou connexion coupée, nouvel essai dans {attente} s")
        time.sleep(attente)
    raise RuntimeError(f"Open-Meteo injoignable après {essais} essais : {params}")


def telecharger(dest: Path = RAW, debut: str = DEBUT, fin: str = FIN, villes: pd.DataFrame = VILLES) -> Path:
    """Télécharge la météo horaire (UTC) de chaque ville une seule fois, au format long, puis réutilise le fichier.

    Une requête par ville : l'API accepte plusieurs points à la fois, mais 15 ans x 13 villes
    dans une seule réponse dépassent ses limites.
    """
    if dest.exists():
        print(f"Déjà téléchargé : {dest}")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    morceaux = []
    for v in villes.itertuples():
        for d, f in _tranches(debut, fin):
            params = {
                "latitude": v.lat, "longitude": v.lon,
                "start_date": d, "end_date": f,
                "hourly": ",".join(VARIABLES), "timezone": "UTC",
            }
            morceau = pd.DataFrame(_get(params)["hourly"]).rename(columns={"time": "date_heure_utc"})
            morceau.insert(0, "ville", v.ville)
            morceaux.append(morceau)
        print(f"  {v.ville} : ok")
    tmp = dest.with_suffix(".part")
    pd.concat(morceaux).to_csv(tmp, index=False)
    tmp.rename(dest)
    print(f"Téléchargé : {dest} ({dest.stat().st_size / 1e6:.0f} Mo)")
    return dest


def empreinte(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def lire(path: Path = RAW) -> pd.DataFrame:
    """Lit le fichier long (ville, heure, variables) et met l'heure en Europe/Paris, comme éCO₂mix."""
    meteo = pd.read_csv(path)
    meteo["date_heure"] = pd.to_datetime(meteo.pop("date_heure_utc"), utc=True).dt.tz_convert("Europe/Paris")
    return meteo


def moyenne_ponderee(meteo: pd.DataFrame, villes: pd.DataFrame = VILLES, variables=VARIABLES) -> pd.DataFrame:
    """Une ligne par heure : la moyenne des villes pondérée par la population.

    Si une ville manque à une heure donnée, on renormalise les poids des villes présentes
    (plutôt que de compter la ville absente comme 0 °C).
    """
    poids = villes.set_index("ville")["poids"]
    inconnues = set(meteo["ville"]) - set(poids.index)
    if inconnues:
        raise ValueError(f"Villes sans poids : {sorted(inconnues)}")

    m = meteo.assign(poids=meteo["ville"].map(poids))
    sortie = {}
    for var in variables:
        present = m[var].notna()
        num = (m[var] * m["poids"]).where(present).groupby(m["date_heure"]).sum(min_count=1)
        den = m["poids"].where(present).groupby(m["date_heure"]).sum(min_count=1)
        sortie[var] = num / den
    return pd.DataFrame(sortie).sort_index()


def ajouter_derivees(t: pd.Series, demi_vie_h: float = 24.0, base_chauffage: float = 15.0,
                     base_clim: float = 20.0) -> pd.DataFrame:
    """Variables dérivées de la température pondérée, toutes causales (n'utilisent que le passé).

    - `temperature_lissee` : moyenne exponentielle (inertie thermique des bâtiments : un bâtiment
      froid depuis trois jours chauffe plus qu'un bâtiment qui vient de refroidir). RTE utilise
      une température lissée du même type.
    - `degres_chauffage` : max(0, base - T). La consommation monte quand il fait froid, pas quand il
      fait doux : la relation n'est pas linéaire, ce qui compte pour l'OLS du jalon 2.
    - `degres_clim` : max(0, T - base), l'effet climatisation l'été (plus faible en France).
    """
    lissee = t.ewm(halflife=pd.Timedelta(hours=demi_vie_h), times=t.index).mean()
    return pd.DataFrame({
        "temperature": t,
        "temperature_lissee": lissee,
        "degres_chauffage": (base_chauffage - t).clip(lower=0),
        "degres_clim": (t - base_clim).clip(lower=0),
    })


def temperature_france(path: Path = RAW) -> pd.DataFrame:
    """Le tout : fichier brut -> table horaire indexée en heure de Paris, prête à joindre à éCO₂mix."""
    pond = moyenne_ponderee(lire(path))
    return ajouter_derivees(pond["temperature_2m"])


# %%
if __name__ == "__main__" or "get_ipython" in globals():
    chemin = telecharger()
    print("SHA-256 :", empreinte(chemin))

    meteo = temperature_france(chemin)
    print("Heures :", len(meteo), "| période :", meteo.index.min(), "->", meteo.index.max())
    print("Heures sans température :", int(meteo["temperature"].isna().sum()))
    display(VILLES[["ville", "region", "poids"]].round(3))
    display(meteo.groupby(meteo.index.year)["temperature"].agg(["mean", "min", "max"]).round(1))

# %% [markdown]
# ## Jointure avec la consommation
#
# Dans le notebook de chargement éCO₂mix, après la cellule qui construit `horaire` :
#
# ```python
# from chargement_meteo import temperature_france
# horaire = horaire.join(temperature_france(), how="left")
# horaire[["consommation", "temperature"]].corr()   # attendu : fortement négative (vers -0,8)
# ```
#
# Les deux tables sont indexées à l'heure, en Europe/Paris : la jointure tombe juste, changements
# d'heure compris (les deux partent de l'UTC).
#
# **Pour le modèle (horizon 12 à 36 h)** : la température de l'heure à prédire est autorisée
# *en tant que prévision*. Avec ERA5, c'est une approximation optimiste, à signaler (voir plus haut).
