"""Le coût d'une erreur de prévision, en euros, à partir des prix publiés (année de validation 2024).

L'idée. Quand la prévision sous-estime la consommation de 1 MW pendant une heure, ce MWh manquant
est trouvé en temps réel sur le mécanisme d'ajustement, au prix moyen pondéré des ajustements
à la hausse, au lieu d'être acheté la veille au prix spot. Quand elle surestime, le MWh acheté
au spot est en trop : on le revend sur le mécanisme d'ajustement, au prix moyen pondéré à la baisse.

    surcoût d'un MWh sous-estimé  = prix ajustement hausse − prix spot
    surcoût d'un MWh surestimé    = prix spot − prix ajustement baisse

On moyenne ces deux surcoûts sur les 8 784 heures de 2024. Leur rapport donne ratio_cout_sous_sur
dans config.yaml, et les deux valeurs donnent le coût des écarts en euros dans metrics.json.

Sources (téléchargement libre, sans compte) :
  - RTE, Portail Services, « Marché > Énergie d'équilibrage > Prix », fichiers mensuels au pas de
    30 minutes (colonnes « Prix moyen pondéré à la hausse / à la baisse pour l'équilibre du système »).
  - Ember, « European wholesale electricity price data », prix day-ahead horaires de la zone France
    (données ENTSO-E), licence CC BY 4.0.

Limite : c'est un ordre de grandeur. Toute l'erreur de la prévision de la veille n'est pas réglée
au prix des ajustements (les acteurs se rééquilibrent en partie en infrajournalier) : le coût en
euros est une borne haute ; c'est l'écart entre deux modèles qui compte, pas le niveau absolu.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import zipfile

import pandas as pd
import requests

from energie.config import ROOT

ANNEE = 2024
RTE_PAGE = "https://www.services-rte.com/fr/telechargez-les-donnees-publiees-par-rte.html"
RTE_LISTE = ("https://www.services-rte.com/cms/history/v1/archiveddata?category_id=market"
             "&type_id=balancing_energy&subtype_id=prices&sort=date&desc=date&range={}")
EMBER_ZIP = ("https://files.ember-energy.org/public-downloads/price/outputs/"
             "european_wholesale_electricity_price_data_hourly.zip")
PRIX_HORAIRES = ROOT / "data" / "raw" / f"prix_ecarts_{ANNEE}.csv"
EMPREINTE = ROOT / "data" / "sha256_prix.txt"


def _rte_demi_heures(session: requests.Session) -> pd.DataFrame:
    """Les prix d'ajustement de RTE au pas de 30 minutes, pour les 12 mois de ANNEE."""
    session.get(RTE_PAGE, timeout=60)  # le portail sert les fichiers à une session ouverte sur la page
    mois = []
    for debut in range(0, 200, 20):
        lot = session.get(RTE_LISTE.format(f"{debut}-{debut + 19}"), timeout=60).json()
        mois += [m["url"] for m in lot if m["startDate"].endswith(f"/{ANNEE}")]
        if not lot or len(mois) == 12:
            break
    if len(mois) != 12:
        raise SystemExit(f"RTE : {len(mois)} fichiers mensuels trouvés pour {ANNEE}, 12 attendus.")
    parts = []
    for url in mois:
        r = session.get(url, headers={"Referer": RTE_PAGE}, timeout=120)
        r.raise_for_status()
        d = pd.read_csv(io.StringIO(r.content.decode("utf-8-sig")), sep=";", skiprows=1, na_values=["N/A"])
        parts.append(d.iloc[:, [0, 2, 4]].set_axis(["debut", "prix_hausse", "prix_baisse"], axis=1))
    d = pd.concat(parts)
    d = d[d["debut"].str.match(r"\d\d/\d\d/\d{4}")]
    local = pd.to_datetime(d["debut"], format="%d/%m/%Y %H:%M")
    d["heure"] = local.dt.tz_localize("Europe/Paris", ambiguous="infer").dt.tz_convert("UTC").dt.floor("h")
    return d


def _spot_horaire() -> pd.DataFrame:
    """Le prix day-ahead horaire de la zone France (Ember), en UTC."""
    r = requests.get(EMBER_ZIP, timeout=600)
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z, z.open("France.csv") as f:
        s = pd.read_csv(f, usecols=[2, 4], names=["heure", "spot"], header=0)
    s["heure"] = pd.to_datetime(s["heure"]).dt.tz_localize("UTC")
    return s.set_index("heure")


def telecharger() -> pd.DataFrame:
    """Une ligne par heure de ANNEE : spot, prix d'ajustement hausse et baisse, en €/MWh."""
    with requests.Session() as session:
        d = _rte_demi_heures(session)
    h = d.groupby("heure")[["prix_hausse", "prix_baisse"]].mean().join(_spot_horaire(), how="left")
    if h.isna().any().any() or len(h) != 8784:
        raise SystemExit(f"Prix incomplets : {len(h)} heures, {int(h.isna().sum().sum())} valeurs manquantes.")
    return h[["spot", "prix_hausse", "prix_baisse"]].round(2)


def surcouts(h: pd.DataFrame) -> dict:
    """Les surcoûts moyens d'un MWh sous-estimé et surestimé, et leur rapport."""
    sous = (h["prix_hausse"] - h["spot"]).mean()
    sur = (h["spot"] - h["prix_baisse"]).mean()
    return {"sous_estime": round(float(sous), 1), "surestime": round(float(sur), 1),
            "ratio_cout_sous_sur": round(float(sous / sur), 2)}


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Le coût d'un MWh d'écart en 2024, à partir des prix publiés.")
    p.add_argument("--check", action="store_true", help="vérifier l'empreinte de data/sha256_prix.txt")
    a = p.parse_args()
    if not PRIX_HORAIRES.exists():
        PRIX_HORAIRES.parent.mkdir(parents=True, exist_ok=True)
        telecharger().to_csv(PRIX_HORAIRES, date_format="%Y-%m-%dT%H:%M:%SZ")
    if a.check and sha256(PRIX_HORAIRES) != EMPREINTE.read_text().split()[0]:
        raise SystemExit(f"L'empreinte de {PRIX_HORAIRES.name} a changé : écrire pourquoi dans DECISIONS.md.")
    s = surcouts(pd.read_csv(PRIX_HORAIRES, index_col=0))
    print(f"{ANNEE} : un MWh sous-estimé coûte {s['sous_estime']} €, un MWh surestimé {s['surestime']} € "
          f"(rapport {s['ratio_cout_sous_sur']}). À reporter dans config.yaml.")
