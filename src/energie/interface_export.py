"""Les fichiers que lit l'interface (app/interface/donnees/*.json), à partir des calculs déjà faits.

    make interface-donnees      (une à deux minutes)

Trois familles :
  - exploration (jour, heures_2024, profils, liens) : consommation, production, échanges et météo, 2012-2024.
    Descriptif seulement. 2025, l'année du pli de test, n'est jamais chargée ;
  - validation et prevision_*.json : les prévisions de 2024 d'energie.interface_modeles, une combinaison de
    données par fichier, avec les métriques de energie.evaluate et les contributions de Shapley ;
  - tabpfn : ce qui ne concerne que la page du modèle final.

La page ne recalcule aucun modèle : elle filtre et dessine ces fichiers.
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd
import requests

from energie.boosting import variables_recentes
from energie.config import ROOT, load_config
from energie.data import REFERENCE, TARGET
from energie.evaluate import metrics, rte_bias_previous_year
from energie.features import build_table
from energie.interface_meteo import FICHIER as METEO_DETAIL
from energie.interface_modeles import JEUX, MODELES, N_MESURE, SORTIE, donnees, entrainer
from energie.meteo import lire_meteo, ols_meteo, predire_meteo
from energie.sans_2020 import ic_ecart_mae

DEST = ROOT / "app" / "interface" / "donnees"
ECO2MIX = ROOT / "data" / "raw" / "eco2mix_national.csv"  # le même fichier que le notebook complet, partie A.1
URL = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/eco2mix-national-cons-def/exports/csv?delimiter=%3B"
FIN = "2024-12-31"
PRODUCTION = ["nucleaire", "hydraulique", "eolien", "solaire", "gaz", "charbon", "fioul", "bioenergies"]
ECHANGES = {"ech_comm_angleterre": "Angleterre", "ech_comm_espagne": "Espagne", "ech_comm_italie": "Italie",
            "ech_comm_suisse": "Suisse", "ech_comm_allemagne_belgique": "Allemagne et Belgique"}
AUTRES = ["ech_physiques", "taux_co2"]
METEO_COLS = ["temperature", "vent", "ensoleillement", "nuages", "pluie", "humidite"]
VARIABLES = [TARGET, *PRODUCTION, *AUTRES, *METEO_COLS]
PERIODES = {"2012-2015": (2012, 2015), "2016-2019": (2016, 2019), "2020-2024": (2020, 2024)}
N_NUAGE = 5000  # heures tirées pour les nuages de points horaires


def ecrire(nom: str, contenu) -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / f"{nom}.json").write_text(json.dumps(contenu, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def liste(x, dec: int = 0) -> list:
    """Une colonne en JSON : arrondie, les manquants en null."""
    v = np.round(np.asarray(x, dtype=float), dec)
    return [None if np.isnan(i) else (int(i) if dec == 0 else float(i)) for i in v]


def decimales(col: str) -> int:
    return {"temperature": 1, "vent": 1, "pluie": 2}.get(col, 0)


# --- Exploration --------------------------------------------------------------------------------

def table_horaire(cfg: dict) -> pd.DataFrame:
    """Une ligne par heure de 2012 à 2024 : consommation, production, échanges, météo, calendrier."""
    if not ECO2MIX.exists():
        ECO2MIX.parent.mkdir(parents=True, exist_ok=True)
        tmp = ECO2MIX.with_suffix(".part")
        with requests.get(URL, stream=True, timeout=600) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for bloc in r.iter_content(chunk_size=1 << 20):
                    f.write(bloc)
        tmp.rename(ECO2MIX)
    cols = [TARGET, REFERENCE, *PRODUCTION, *AUTRES, *ECHANGES]
    lu = pd.read_csv(ECO2MIX, sep=";", encoding="utf-8-sig", low_memory=False, usecols=["date", "date_heure", *cols])
    lu = lu[lu["date"] <= FIN]  # avant tout calcul : 2025 et 2026 n'entrent dans rien
    lu.index = pd.to_datetime(lu.pop("date_heure"), utc=True)
    df = lu[cols].apply(pd.to_numeric, errors="coerce").resample("h").mean()
    meteo = lire_meteo()["observee"].rename("temperature")
    detail = pd.read_csv(METEO_DETAIL, index_col=0)
    detail.index = pd.to_datetime(detail.index, utc=True)
    controle = (detail["temperature_controle"] - meteo).abs().mean()
    if controle > 1.0:  # les deux températures viennent d'ERA5 : un écart plus grand dirait des heures décalées
        raise ValueError(f"météo détaillée incohérente avec meteo_france.csv : {controle:.2f} °C d'écart moyen")
    df = df.join(meteo).join(detail[METEO_COLS[1:]])
    raw = df.reset_index(names="date_heure")[["date_heure", TARGET, REFERENCE]]
    cal = build_table(raw, cfg)
    df["type_jour"] = cal["heure_type_jour"].str[3:].map({"semaine": 0, "samedi": 1, "dimanche_ferie": 2}).to_numpy()
    df["heure"] = cal["heure_type_jour"].str[:2].astype(int).to_numpy()
    df["mois"], df["annee"] = cal["mois"].to_numpy(), cal["annee"].to_numpy()
    df["jour"] = df.index.tz_convert("Europe/Paris").strftime("%Y-%m-%d")
    return df


def exporter_exploration(cfg: dict) -> None:
    h = table_horaire(cfg)
    jour = h.groupby("jour")[[*VARIABLES, *ECHANGES]].mean()
    jour[["type_jour", "mois", "annee"]] = h.groupby("jour")[["type_jour", "mois", "annee"]].first()
    ecrire("jour", {"debut": jour.index[0], "n": len(jour), "type_jour": liste(jour["type_jour"]),
                    "series": {c: liste(jour[c], decimales(c)) for c in [*VARIABLES, *ECHANGES]}})

    a = h[h["annee"] == 2024]
    ecrire("heures_2024", {"debut": int(a.index[0].timestamp()), "series": {c: liste(a[c], decimales(c)) for c in VARIABLES}})

    # Profils : moyenne par période × type de jour × mois × heure, plus le nombre d'heures pour les regrouper
    profils = {}
    for nom, (d, f) in PERIODES.items():
        g = h[h["annee"].between(d, f)].groupby(["type_jour", "mois", "heure"])
        grille = pd.MultiIndex.from_product([range(3), range(1, 13), range(24)])
        profils[nom] = {"n": liste(g.size().reindex(grille, fill_value=0)),
                        **{c: liste(g[c].mean().reindex(grille), max(decimales(c), 1) if c in METEO_COLS else 0) for c in VARIABLES}}
    ecrire("profils", profils)

    # Liens : corrélations à trois échelles. « ecart » retire à chaque heure la moyenne de son année, mois,
    # type de jour et heure : ce qui reste n'est plus dû au calendrier commun.
    cles = ["annee", "mois", "type_jour", "heure"]
    ecart = h[VARIABLES] - h.groupby(cles)[VARIABLES].transform("mean")
    saisons = {"annee": range(1, 13), "hiver": (12, 1, 2), "printemps": (3, 4, 5), "ete": (6, 7, 8), "automne": (9, 10, 11)}
    corr = {}
    for ech, (t, m) in {"heure": (h, h["mois"]), "jour": (jour, jour["mois"]), "ecart": (ecart, h["mois"])}.items():
        corr[ech] = {s: [liste(l, 3) for l in t.loc[m.isin(list(mm)).to_numpy(), VARIABLES].corr().to_numpy()]
                     for s, mm in saisons.items()}
    tirage = h.dropna(subset=VARIABLES).sample(N_NUAGE, random_state=cfg["seed"]).sort_index()
    ec = ecart.loc[tirage.index]

    # Thermosensibilité : la pente de la consommation sous 15 °C, à heure et type de jour fixés
    pentes = {}
    for nom, (d, f) in PERIODES.items():
        s = h[h["annee"].between(d, f) & (h["temperature"] < 15) & (h["type_jour"] == 0)]
        pentes[nom] = [round(float(np.polyfit(g["temperature"], g[TARGET], 1)[0])) for _, g in s.dropna(subset=[TARGET]).groupby("heure")]
    froid = h[(h["temperature"] < 15)].dropna(subset=[TARGET])
    degres = h.assign(d=h["temperature"].round()).groupby(["annee", "d"])[TARGET].agg(["mean", "size"])

    # Mémoire : corrélation de la consommation avec elle-même, et avec la température passée
    c, t = h[TARGET], h["temperature"]
    lags = list(range(0, 361))
    ecrire("liens", {
        "variables": VARIABLES, "correlations": corr,
        "nuage": {"t": [int(x.timestamp()) for x in tirage.index], "heure": liste(tirage["heure"]), "mois": liste(tirage["mois"]),
                  "type_jour": liste(tirage["type_jour"]), "annee": liste(tirage["annee"]),
                  "valeurs": {v: liste(tirage[v], decimales(v)) for v in VARIABLES},
                  "ecarts": {v: liste(ec[v], decimales(v)) for v in VARIABLES}},
        "pentes": pentes, "pente_hiver": round(float(np.polyfit(froid["temperature"], froid[TARGET], 1)[0])),
        "par_degre": {str(a): [[int(d), int(m)] for d, m, n in degres.loc[a].itertuples() if n >= 24] for a in range(2012, 2025)},
        "memoire": {"consommation": [round(float(c.corr(c.shift(k))), 3) for k in lags],
                    "temperature": [round(float(c.corr(t.shift(k))), 3) for k in lags]},
        "echanges": {ECHANGES[e]: liste(h.groupby("annee")[e].mean()) for e in ECHANGES},
        "mix": {p: liste(h.groupby("annee")[p].mean()) for p in PRODUCTION},
    })
    print("exploration :", len(h), "heures,", len(jour), "jours")


# --- Prévisions ---------------------------------------------------------------------------------

def exporter_previsions(cfg: dict) -> None:
    _, _, _, Xv, val = donnees(cfg)
    y, rte = val[TARGET].to_numpy(float), val[REFERENCE].to_numpy(float)
    corr = rte - rte_bias_previous_year(cfg, "validation")
    jours = val["date_heure"].dt.tz_convert("Europe/Paris").dt.date.to_numpy()
    ratio, cout = cfg["ratio_cout_sous_sur"], cfg["cout_mwh_eur"]

    def bloc(p) -> dict:
        m = metrics(y, p, ratio, cout)
        m["r2"] = round(float(1 - np.sum((p - y) ** 2) / np.sum((y - y.mean()) ** 2)), 4)
        for nom, ref in (("rte", rte), ("rte_corrigee", corr)):
            if p is not ref:
                m[f"vs_{nom}"] = [round(x) for x in ic_ecart_mae(y, p, ref, jours, cfg["seed"])]
        return m

    naif = val["conso_moins_168h"].to_numpy(float)
    scores = {"rte": bloc(rte), "rte_corrigee": bloc(corr), "naif": bloc(naif),
              "ols_depot": bloc(predire_meteo(ols_meteo(cfg), val, cfg, "prevue"))}
    grille, manquants = {}, []
    for jeu in JEUX:
        fichier = {}
        for mod in MODELES:
            src = SORTIE / f"{mod}_{jeu}.npz"
            if not src.exists():
                manquants.append(src.name)
                continue
            z = np.load(src)
            grille.setdefault(mod, {})[jeu] = {**bloc(z["pred"]), "reglages": json.loads(str(z["reglages"]))}
            fichier[mod] = {"pred": liste(z["pred"]), "facteurs": [str(f) for f in z["facteurs"]], "base": liste(z["base"]),
                            "phi": [liste(c) for c in z["phi"].T]}
            idx = z["idx"]
        ecrire(f"prevision_{jeu}", fichier)
    if manquants:
        print("ATTENTION, calculs manquants :", ", ".join(manquants))
    xe = Xv.iloc[idx]
    ecrire("validation", {
        "t": [int(t.timestamp()) for t in val["date_heure"]], "reel": liste(y), "rte": liste(rte), "naif": liste(naif),
        "decalage_rte": round(float((corr - rte)[0])), "temperature": liste(Xv["temperature"], 1),
        "scores": scores, "grille": grille, "heures_expliquees": [int(i) for i in idx],
        "valeurs": {"heure": liste(xe["heure"]), "type_jour": liste(xe["type_jour"]), "mois": liste(xe["mois"]),
                    "conso_moins_48h": liste(xe["conso_moins_48h"]), "conso_moins_168h": liste(xe["conso_moins_168h"]),
                    "temperature": liste(xe["temperature"], 1), "niveau_conso": liste(xe["conso_moy_7j"]),
                    "temp_retards": liste(xe["temp_moins_48h"], 1)}})
    print(f"prévisions : {sum(map(len, grille.values()))} modèles sur {len(JEUX) * len(MODELES)}")


def exporter_tabpfn(cfg: dict) -> None:
    """Un extrait du contexte montré à TabPFN, ses intervalles à 80 % et l'effet de la taille du contexte."""
    Xa, y, dates, _, val = donnees(cfg)
    m, _ = entrainer("tabpfn", "crmn", Xa, y, dates, cfg)
    Xc, yc = m.contextes_[0]
    d = dates[Xc.index].dt.tz_convert("Europe/Paris")
    cols = ["heure", "type_jour", "mois", "conso_moins_48h", "conso_moins_168h", "temperature", "conso_moy_7j"]
    q = np.load(SORTIE / "tabpfn_intervalles.npz")["q"]
    reel = val[TARGET].to_numpy(float)
    tab, xgb, sans = (np.load(SORTIE / f"{k}.npz")["pred"] for k in ("tabpfn_crmn", "xgb_crmn", "tabpfn_crm"))
    jours = val["date_heure"].dt.tz_convert("Europe/Paris").dt.date.to_numpy()
    ecrire("tabpfn", {
        "moins_xgb": [round(x) for x in ic_ecart_mae(reel, tab, xgb, jours, cfg["seed"])], "n_mesure": N_MESURE,
        "moins_sans_niveau": [round(x) for x in ic_ecart_mae(reel, tab, sans, jours, cfg["seed"])],
        "contexte": {"t": [int(t.timestamp()) for t in d], "y": liste(yc), **{c: liste(Xc[c], 1 if c == "temperature" else 0) for c in cols}},
        "bas": liste(q[:, 0]), "haut": liste(q[:, 1]), "couverture": round(float(np.mean((reel >= q[:, 0]) & (reel <= q[:, 1]))), 3),
        "taille": json.loads((SORTIE / "tabpfn_contexte.json").read_text(encoding="utf-8"))})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Écrit les fichiers de données de l'interface.")
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--parties", nargs="+", default=["exploration", "previsions", "tabpfn"], choices=["exploration", "previsions", "tabpfn"])
    a = p.parse_args()
    cfg = load_config(a.config)
    for partie in a.parties:
        {"exploration": exporter_exploration, "previsions": exporter_previsions, "tabpfn": exporter_tabpfn}[partie](cfg)
    total = sum(f.stat().st_size for f in DEST.glob("*.json"))
    print(f"{DEST.relative_to(ROOT)} : {total / 1e6:.1f} Mo")
