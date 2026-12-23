"use strict";
/* Les quatre pages. Les chiffres viennent de donnees/*.json, écrits par energie.interface_export. */
{
const VAR = {
  consommation: ["Consommation", "MW"], nucleaire: ["Nucléaire", "MW"], hydraulique: ["Hydraulique", "MW"], eolien: ["Éolien", "MW"],
  solaire: ["Solaire", "MW"], gaz: ["Gaz", "MW"], charbon: ["Charbon", "MW"], fioul: ["Fioul", "MW"], bioenergies: ["Bioénergies", "MW"],
  ech_physiques: ["Échanges (importe +)", "MW"], taux_co2: ["CO₂ par kWh", "g"], temperature: ["Température", "°C"], vent: ["Vent à 100 m", "m/s"],
  ensoleillement: ["Ensoleillement", "W/m²"], nuages: ["Nuages", "%"], pluie: ["Pluie", "mm/h"], humidite: ["Humidité", "%"],
};
const nomVar = (v) => VAR[v][0], unite = (v) => VAR[v][1];
const dec = (v) => ({ temperature: 1, vent: 1, pluie: 2 }[v] || 0);
const val = (v, x) => `${nb(x, dec(v))} ${unite(v)}`;
const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const MC = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const JOURS = ["semaine", "samedi", "dimanche et fériés"];
const SAISONS = { hiver: [12, 1, 2], printemps: [3, 4, 5], "été": [6, 7, 8], automne: [9, 10, 11] };
const MODELES = { ols: "OLS", gb: "Gradient boosting", xgb: "XGBoost", tabpfn: "TabPFN" };
const GROUPES = { c: "Calendrier", r: "Retards 48 h et 168 h", m: "Météo prévue", n: "Niveau récent" };
const FACTEURS = {
  heure: "Heure", type_jour: "Type de jour", mois: "Mois", conso_moins_48h: "Consommation 48 h avant", conso_moins_168h: "Consommation 168 h avant",
  temperature: "Température", niveau_conso: "Niveau des 7 et 28 derniers jours", temp_retards: "Température 48 h et 168 h avant",
};
const AXE = { ...FACTEURS, temperature: "Température prévue (°C)", niveau_conso: "Consommation moyenne des 7 derniers jours (MW)", temp_retards: "Température 48 h avant (°C)", conso_moins_48h: "Consommation 48 h avant (MW)", conso_moins_168h: "Consommation 168 h avant (MW)" };

const lus = {};
const lire = (nom) => (lus[nom] ||= fetch(`donnees/${nom}.json`).then((r) => { if (!r.ok) throw new Error(`${nom} : ${r.status}`); return r.json(); })
  .catch((e) => { delete lus[nom]; throw e; }));
const options = (id, liste, choisi) => { $(id).replaceChildren(...liste.map(([v, n]) => el("option", { value: v }, n))); if (choisi != null) $(id).value = choisi; };
const quand = (ids, f) => ids.forEach((id) => $(id).addEventListener("change", f));

const fmtH = new Intl.DateTimeFormat("fr-FR", { timeZone: "Europe/Paris", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const fmtHA = new Intl.DateTimeFormat("fr-FR", { timeZone: "Europe/Paris", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const fmtJ = new Intl.DateTimeFormat("fr-FR", { timeZone: "UTC", weekday: "short", day: "numeric", month: "short", year: "numeric" });
const fmtJC = new Intl.DateTimeFormat("fr-FR", { timeZone: "Europe/Paris", day: "numeric", month: "short" });
const parties = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Paris", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hourCycle: "h23" });
const paris = (t) => { const [a, m, j, h] = parties.format(t * 1000).match(/\d+/g).map(Number); return { a, m, j, h }; };

/* ---------------------------------------------------------------- Données */
async function pageDonnees() {
  const [jour, h24, profils, liens] = await Promise.all(["jour", "heures_2024", "profils", "liens"].map(lire));
  const vars = liens.variables, choix = vars.map((v) => [v, nomVar(v)]);
  options("d-var", choix, "consommation"); options("d-var2", [["", "rien"], ...choix], "temperature");
  options("d-periode", [["tout", "2012-2024, par jour"], ...Array.from({ length: 13 }, (_, i) => [`a${2024 - i}`, `${2024 - i}, par jour`]),
    ...MOIS.map((m, i) => [`m${i + 1}`, `${m} 2024, par heure`])], "tout");
  const t0 = Date.parse(jour.debut + "T00:00:00Z") / 1000;
  const tj = Array.from({ length: jour.n }, (_, i) => t0 + i * 86400), aj = tj.map((t) => new Date(t * 1000).getUTCFullYear());
  const th = h24.series.consommation.map((_, i) => h24.debut + i * 3600), mh = th.map((t) => paris(t).m);

  function serieDe(v) {
    const p = $("d-periode").value;
    if (p[0] === "m") { const k = th.map((_, i) => i).filter((i) => mh[i] === +p.slice(1)); return { x: k.map((i) => th[i]), y: k.map((i) => h24.series[v][i]), heure: true }; }
    if (p === "tout") return { x: tj, y: jour.series[v] };
    const k = tj.map((_, i) => i).filter((i) => aj[i] === +p.slice(1));
    return { x: k.map((i) => tj[i]), y: k.map((i) => jour.series[v][i]) };
  }
  function tracerSerie() {
    const v1 = $("d-var").value, v2 = $("d-var2").value, s1 = serieDe(v1), s2 = v2 && serieDe(v2);
    const date = (i) => (s1.heure ? fmtH : fmtJ).format(s1.x[i] * 1000);
    const lecture = (i) => $("d-lecture").replaceChildren(val(v1, s1.y[i]), s2 ? `, ${val(v2, s2.y[i])} ` : " ", el("span", {}, `${nomVar(v1)}${s2 ? " et " + nomVar(v2).toLowerCase() : ""}, ${date(i)}`));
    let gx, fx;
    if ($("d-periode").value === "tout") { gx = Array.from({ length: 13 }, (_, i) => Date.UTC(2012 + i, 0, 1) / 1000); fx = (t) => new Date(t * 1000).getUTCFullYear() + ""; }
    else if (!s1.heure) { gx = s1.x.filter((t) => new Date(t * 1000).getUTCDate() === 1); fx = (t) => MC[new Date(t * 1000).getUTCMonth()]; }
    else { gx = s1.x.filter((t) => { const p = paris(t); return p.h === 0 && p.j % 4 === 1; }); fx = (t) => fmtJC.format(t * 1000); }
    const g = (id, v, s, c) => graphique(id, { titre: `${nomVar(v)} dans le temps`, series: [{ type: "ligne", x: s.x, y: s.y, couleur: c, l: s.x.length > 1000 ? 1 : 2 }],
      x: [s.x[0], s.x.at(-1)], y: bornes([s.y]), gx, fx, fy: (y) => nb(y, Math.max(...s.y) < 5 ? 1 : 0), gouttiere: 64, nomy: `${nomVar(v)} (${unite(v)})`, lecture,
      bulle: (i) => ({ titre: date(i), lignes: [["modele", nomVar(v1), val(v1, s1.y[i])], ...(s2 ? [["rte", nomVar(v2), val(v2, s2.y[i])]] : [])] }) });
    g("d-serie", v1, s1, "modele");
    $("d-serie2").hidden = !s2;
    if (s2) g("d-serie2", v2, s2, "rte");
    lecture(s1.y.reduce((m, y, i) => (y != null && y > (s1.y[m] ?? -Infinity) ? i : m), 0));
  }
  quand(["d-var", "d-var2", "d-periode"], tracerSerie);

  options("p-var", choix, "consommation");
  options("p-periode", [["", "2012-2024"], ...Object.keys(profils).map((p) => [p, p])], "2020-2024");
  function moyenne(v, garder) { // moyenne pondérée des cases type de jour × mois × heure retenues
    let s = 0, n = 0;
    for (const p of $("p-periode").value ? [$("p-periode").value] : Object.keys(profils))
      for (const [t, m, h] of garder) { const k = t * 288 + (m - 1) * 24 + h, y = profils[p][v][k], q = profils[p].n[k]; if (y != null) { s += y * q; n += q; } }
    return n ? s / n : null;
  }
  function tracerProfil() {
    const v = $("p-var").value, H = [...Array(24).keys()], tm = [...Array(12)].map((_, i) => i + 1);
    const groupes = $("p-par").value === "type" ? JOURS.map((n, t) => [n, [t], tm]) : Object.entries(SAISONS).map(([n, m]) => [n, [0, 1, 2], m]);
    const coul = ["modele", "rte", "trois", "gris"];
    const series = groupes.map(([nom, ts, ms], k) => ({ nom, type: "ligne", couleur: coul[k], x: H, y: H.map((h) => moyenne(v, ts.flatMap((t) => ms.map((m) => [t, m, h])))) }));
    graphique("p-lignes", { titre: `${nomVar(v)} par heure`, series, x: [0, 23], y: bornes(series.map((s) => s.y), 0.08), gx: [0, 3, 6, 9, 12, 15, 18, 21], fx: (x) => x + " h", nomy: unite(v),
      fy: (y) => nb(y, dec(v)), bulle: (i) => ({ titre: `${i} h`, lignes: series.map((s) => [s.couleur, s.nom, val(v, s.y[i])]) }) });
    legende("p-legende", series.map((s) => [s.couleur, s.nom]));
    const c = H.map((h) => tm.map((m) => moyenne(v, [0, 1, 2].map((t) => [t, m, h])))), [a, b] = bornes(c, 0);
    $("p-carte").replaceChildren(el("table", { class: "carte" }, el("thead", {}, el("tr", {}, el("th"), ...MC.map((m) => el("th", {}, m.slice(0, 4))))),
      el("tbody", {}, ...H.map((h) => el("tr", {}, el("th", {}, h % 3 ? "" : h + " h"), ...tm.map((m) => { const y = c[h][m - 1];
        return el("td", { style: { background: teinte((y - a) / (b - a || 1)) }, onpointermove: (e) => montrerBulle(e, `${MOIS[m - 1]}, ${h} h`, [[null, "en moyenne", val(v, y)]]), onpointerleave: cacherBulle }); }))))),
      el("p", { class: "petit" }, `Du plus clair, ${val(v, a)}, au plus vif, ${val(v, b)}.`));
  }
  quand(["p-var", "p-periode", "p-par"], tracerProfil);

  const annees = [...Array(13)].map((_, i) => 2012 + i);
  $("mix").replaceChildren(...Object.keys(liens.mix).map((f) => el("figure", {}, el("figcaption", {}, nomVar(f)), el("div", { class: "g", id: "mix-" + f, style: { height: "150px" } }))));
  options("e-annee", annees.toReversed().map((a) => [a, a]));
  const tracerEchanges = () => { const i = $("e-annee").value - 2012, tous = Object.values(liens.echanges).flat();
    barres("echanges", Object.entries(liens.echanges).map(([p, y]) => ({ nom: p, v: y[i], couleur: y[i] < 0 ? "rte" : "modele", texte: signe(y[i]) })), { centre: true, max: Math.max(...tous.map(Math.abs)) }); };
  quand(["e-annee"], tracerEchanges);

  return () => { tracerSerie(); tracerProfil(); tracerEchanges();
    for (const [f, y] of Object.entries(liens.mix)) graphique("mix-" + f, { titre: nomVar(f), series: [{ type: "ligne", x: annees, y, couleur: "modele" }], x: [2012, 2024], y: [0, Math.max(...y) * 1.1], gx: [2012, 2018, 2024], fx: String,
      bulle: (i) => ({ titre: annees[i], lignes: [["modele", nomVar(f), `${nb(y[i])} MW`]] }) }); };
}

/* ------------------------------------------------------------------ Liens */
async function pageLiens() {
  const L = await lire("liens"), jour = await lire("jour"), V = L.variables, N = L.nuage;
  const t0 = Date.parse(jour.debut + "T00:00:00Z");
  options("l-x", V.map((v) => [v, nomVar(v)]), "temperature"); options("l-y", V.map((v) => [v, nomVar(v)]), "consommation");
  const AIDE = {
    heure: "Chaque heure de 2012 à 2024. Ces liens mêlent la physique et le calendrier : le solaire et la consommation montent tous deux le jour.",
    jour: "Une moyenne par jour. Le cycle de la journée disparaît, les saisons et la semaine restent.",
    ecart: "Chaque heure moins la moyenne des heures semblables : même année, même mois, même type de jour, même heure. Il reste ce que le calendrier n'explique pas.",
  };
  const corr = (ech, sais, a, b) => L.correlations[ech][sais][V.indexOf(a)][V.indexOf(b)];

  function tracer() {
    const ech = $("l-echelle").value, sais = $("l-saison").value, vx = $("l-x").value, vy = $("l-y").value;
    $("l-aide").textContent = AIDE[ech];
    const bouton = (a, b) => { const r = corr(ech, sais, a, b);
      return el("button", { type: "button", "aria-pressed": String(a === vy && b === vx), "aria-label": `${nomVar(a)} et ${nomVar(b)} : ${nb(r, 2)}`, style: { background: teinte(r) },
        onclick: () => { $("l-y").value = a; $("l-x").value = b; tracer(); }, onpointermove: (e) => montrerBulle(e, `${nomVar(a)} et ${nomVar(b)}`, [[null, "corrélation", signe(r, 2)]]), onpointerleave: cacherBulle }, nb(r, 2)); };
    $("l-matrice").replaceChildren(el("table", { class: "matrice" }, el("thead", {}, el("tr", {}, el("th"), ...V.map((v) => el("th", {}, nomVar(v))))),
      el("tbody", {}, ...V.map((a, i) => el("tr", {}, el("th", {}, nomVar(a)), ...V.slice(0, i + 1).map((b) => el("td", {}, a === b ? null : bouton(a, b))))))),
      el("p", { class: "petit" }, "Orange : les deux montent ensemble. Bleu : l'une monte quand l'autre baisse. Pâle : pas de lien en ligne droite."));

    const mois = { hiver: SAISONS.hiver, printemps: SAISONS.printemps, ete: SAISONS["été"], automne: SAISONS.automne }[sais], tj = $("l-jours").value;
    const s = ech === "jour" ? { x: jour.series[vx], y: jour.series[vy], mois: jour.mois, tj: jour.type_jour } : { x: N[ech === "ecart" ? "ecarts" : "valeurs"][vx], y: N[ech === "ecart" ? "ecarts" : "valeurs"][vy], mois: N.mois, tj: N.type_jour };
    if (!s.mois) s.mois = s.x.map((_, i) => new Date(t0 + i * 864e5).getUTCMonth() + 1);
    const k = s.x.map((_, i) => i).filter((i) => (!mois || mois.includes(s.mois[i])) && (tj === "" || s.tj[i] === +tj) && s.x[i] != null && s.y[i] != null);
    const x = k.map((i) => s.x[i]), y = k.map((i) => s.y[i]);
    const ordre = x.map((_, i) => i).sort((a, b) => x[a] - x[b]), T = Math.max(1, Math.ceil(ordre.length / 25)), cx = [], cy = [];
    for (let i = 0; i < ordre.length; i += T) { const q = ordre.slice(i, i + T); if (q.length < T / 2) break; cx.push(q.reduce((a, j) => a + x[j], 0) / q.length); cy.push(q.reduce((a, j) => a + y[j], 0) / q.length); }
    const e = ech === "ecart" ? "écart, " : "";
    graphique("l-nuage", { titre: `${nomVar(vy)} selon ${nomVar(vx)}`, survol: "xy", x: bornes([x]), y: bornes([y]), nomx: `${nomVar(vx)} (${e}${unite(vx)})`, nomy: `${nomVar(vy)} (${e}${unite(vy)})`,
      fx: (v) => nb(v, unite(vx) === "mm/h" ? 1 : 0), fy: (v) => nb(v, unite(vy) === "mm/h" ? 1 : 0),
      series: [{ type: "points", x, y, couleur: "gris", opacite: 0.55 }, { type: "ligne", x: cx, y: cy, couleur: "modele", l: 3, muet: true }],
      bulle: (i) => ({ titre: ech === "jour" ? fmtJ.format(t0 + k[i] * 864e5) : fmtHA.format(N.t[k[i]] * 1000), lignes: [[null, nomVar(vy), val(vy, y[i])], [null, nomVar(vx), val(vx, x[i])]] }) });
    const r = vx === vy ? 1 : tj === "" ? corr(ech, sais, vy, vx) : regression(x, y).r;
    $("l-lecture").textContent = `Corrélation ${signe(r, 2)}${tj === "" ? "" : " sur les points affichés"}. ${ech === "jour" ? `${nb(x.length)} jours affichés.` : `${nb(x.length)} heures affichées, tirées au hasard ; la corrélation${tj === "" ? " porte sur toutes les heures" : ""}${tj === "" ? "" : " porte sur elles seules"}.`} En orange, la moyenne par tranche.`;

    const autres = V.filter((v) => v !== "consommation").sort((a, b) => Math.abs(corr("ecart", sais, "consommation", b)) - Math.abs(corr("ecart", sais, "consommation", a)));
    barres("l-rang", autres.map((v) => { const a = corr("heure", sais, "consommation", v), b = corr("ecart", sais, "consommation", v);
      return { nom: nomVar(v), v: a, v2: b, couleur: "gris", couleur2: "modele", texte: signe(b, 2) }; }), { centre: true, max: 1 });
    $("l-rang").append(el("div", { class: "legende", id: "l-rang-l" })); legende("l-rang-l", [["gris", "heure par heure"], ["modele", "écarts à la normale (chiffre à droite)"]]);
  }
  quand(["l-echelle", "l-saison", "l-x", "l-y", "l-jours"], tracer);

  const an = Object.keys(L.par_degre); options("t-annee", an.toReversed().map((a) => [a, a]));
  function tracerDegre() {
    const a = $("t-annee").value, s = an.filter((b) => b !== a).concat(a).map((b) => ({ type: "ligne", x: L.par_degre[b].map((p) => p[0]), y: L.par_degre[b].map((p) => p[1]), couleur: b === a ? "modele" : "gris", l: b === a ? 3 : 1, muet: b !== a }));
    graphique("t-degre", { titre: "Consommation selon la température", series: s, x: [-7, 34], y: bornes(s.map((q) => q.y)), nomx: "°C", nomy: "MW",
      bulle: (i) => ({ titre: `${L.par_degre[a][i][0]} °C en ${a}`, lignes: [["modele", "en moyenne", `${nb(L.par_degre[a][i][1])} MW`]] }) });
  }
  quand(["t-annee"], tracerDegre);
  return () => {
    tracer(); tracerDegre();
    $("t-titre").textContent = `Sous 15 °C, chaque degré perdu ajoute ${nb(-L.pente_hiver)} MW`;
    const H = [...Array(24).keys()], P = Object.keys(L.pentes), c = ["gris", "rte", "modele"], s = P.map((p, i) => ({ type: "ligne", x: H, y: L.pentes[p].map((v) => -v), couleur: c[i] }));
    graphique("t-pente", { titre: "Pente par heure", series: s, x: [0, 23], y: bornes(s.map((q) => q.y), 0.15), gx: [0, 6, 12, 18, 23], fx: (x) => x + " h", nomy: "MW par °C", bulle: (i) => ({ titre: `${i} h`, lignes: s.map((q, j) => [c[j], P[j], `${nb(q.y[i])} MW/°C`]) }) });
    legende("t-legende", P.map((p, i) => [c[i], p]));
    const m = L.memoire.consommation, lag = m.map((_, i) => i);
    graphique("m-memoire", { titre: "Autocorrélation", series: [{ type: "ligne", x: lag, y: m, couleur: "modele" }], x: [0, 360], y: [0.4, 1], gx: [0, 48, 96, 168, 240, 336], fx: (x) => x + " h", fy: (v) => nb(v, 1), nomx: "heures écoulées", nomy: "corrélation",
      reperes: [{ x: 36, texte: "limite de 36 h", bas: true }, { x: 168, texte: "168 h", bas: true }], bulle: (i) => ({ titre: `${i} h avant`, lignes: [["modele", "corrélation", nb(m[i], 2)]] }) });
  };
}

/* ----------------------------------------------------------- Entraînement */
async function pageEntrainement() {
  const D = await lire("validation"), P = D.t.map(paris), n = D.t.length;
  const e = { modele: "tabpfn", jeu: "crmn", mois: 0, facteur: null };
  let fichier = {};
  const corrigee = D.rte.map((v) => v + D.decalage_rte);
  const mae = (p, k) => { let s = 0; for (const i of k) s += Math.abs(p[i] - D.reel[i]); return s / k.length; };
  const parMois = (p) => MOIS.map((_, m) => mae(p, P.flatMap((q, i) => (q.m === m + 1 ? [i] : []))));
  options("e-mois", [[0, "toute l'année"], ...MOIS.map((m, i) => [i + 1, m])]);

  $("e-modeles").append(...Object.entries(MODELES).map(([m, nom]) => el("button", { type: "button", id: "mod-" + m, onclick: () => { e.modele = m; aller(); } }, nom)));
  $("e-groupes").append(...Object.entries(GROUPES).map(([g, nom]) => el("button", { type: "button", id: "grp-" + g, onclick: () => {
    const j = Object.keys(GROUPES).filter((x) => (x === g) !== e.jeu.includes(x)).join(""); if (j) { e.jeu = j; aller(); } } }, nom)));
  quand(["e-mois"], () => { e.mois = +$("e-mois").value; dessinerTout(); });
  quand(["e-rte"], dessinerTout);
  const extreme = (pire) => () => { const m = parMois(fichier[e.modele].pred); e.mois = m.indexOf(Math[pire ? "max" : "min"](...m)) + 1; $("e-mois").value = e.mois; dessinerTout(); };
  $("e-meilleur").addEventListener("click", extreme(false)); $("e-pire").addEventListener("click", extreme(true));

  let demande = 0;
  async function aller() {
    const d = ++demande, f = await lire("prevision_" + e.jeu);
    if (d !== demande) return;
    fichier = f;
    if (!fichier[e.modele]) e.modele = Object.keys(MODELES).find((m) => fichier[m]);
    dessinerTout();
  }

  function dessinerTout() {
    const F = fichier[e.modele], p = F.pred, nom = MODELES[e.modele], brute = $("e-rte").value === "brute", ref = brute ? D.rte : corrigee, nomRef = brute ? "RTE" : "RTE corrigée";
    for (const m in MODELES) { $("mod-" + m).setAttribute("aria-pressed", m === e.modele); $("mod-" + m).disabled = !fichier[m]; }
    for (const g in GROUPES) $("grp-" + g).setAttribute("aria-pressed", e.jeu.includes(g));
    const k = P.flatMap((q, i) => (!e.mois || q.m === e.mois ? [i] : [])), ou = e.mois ? `en ${MOIS[e.mois - 1]} 2024` : "en 2024";
    const x = k.map((i) => D.reel[i]), y = k.map((i) => p[i]), z = k.map((i) => ref[i]);
    const a = mae(p, k), b = mae(ref, k), biais = y.reduce((s, v, i) => s + v - x[i], 0) / k.length, r1 = regression(x, y), r2 = regression(z, y), S = D.grille[e.modele][e.jeu];
    $("e-titre").textContent = `${nom} se trompe de ${nb(a)} MW en moyenne ${ou}`;
    const ic = S[brute ? "vs_rte" : "vs_rte_corrigee"];
    const verdict = e.mois ? "" : ic[1] > 0 ? "RTE reste devant" : ic[2] < 0 ? "mieux que RTE" : "écart non établi";
    $("e-chiffres").replaceChildren(...[[`${nb((100 * a) / (x.reduce((s, v) => s + v, 0) / x.length), 1)} %`, "erreur rapportée à la consommation"], [`${signe(biais)} MW`, biais > 0 ? "biais : il surestime" : "biais : il sous-estime"],
      [nb(r1.r2, 3), "R² face au réalisé"], [`${nb(b)} MW`, `erreur de ${nomRef}`],
      [`${signe(a - b)} MW`, e.mois ? `écart avec ${nomRef}` : `écart avec ${nomRef}, IC 95 % de ${signe(ic[1])} à ${signe(ic[2])} : ${verdict}`]].map(([v, t]) => el("div", {}, el("b", {}, v), el("span", {}, t))));

    const bo = bornes([x, y, z], 0.02), droite = (r) => ({ type: "ligne", x: bo, y: bo.map((v) => r.origine + r.pente * v), couleur: "encre", l: 1.5, muet: true });
    const reg = (id, ax, r, nx) => graphique(id, { titre: `${nom} face à ${nx}`, survol: "xy", x: bo, y: bo, nomx: nx + " (MW)", nomy: `Prévision ${nom} (MW)`, series: [{ type: "points", x: ax, y, couleur: "modele", opacite: k.length > 2000 ? 0.28 : 0.6 }, droite(r)], reperes: [{ diagonale: true }],
      bulle: (i) => ({ titre: fmtH.format(D.t[k[i]] * 1000), lignes: [["encre", "réalisé", `${nb(x[i])} MW`], ["modele", nom, `${nb(y[i])} MW`], ["rte", nomRef, `${nb(z[i])} MW`]] }) });
    reg("e-reg1", x, r1, "Consommation réelle"); reg("e-reg2", z, r2, `Prévision ${nomRef}`);
    $("e-reg1t").textContent = `Pente ${nb(r1.pente, 2)}, corrélation ${nb(r1.r, 3)}. En tirets, la prévision parfaite ; en trait plein, la régression.`;
    $("e-reg2t").textContent = `Pente ${nb(r2.pente, 2)}, corrélation ${nb(r2.r, 3)}. Sur la ligne en tirets, le modèle et RTE prévoient la même chose.`;

    let tx, series;
    if (e.mois) { tx = k.map((i) => D.t[i]); series = [["encre", "Réalisé", x], ["rte", nomRef, z], ["modele", nom, y]]; }
    else { // une année : une moyenne par jour, sinon les courbes se recouvrent
      const j = new Map(); k.forEach((i) => { const c = P[i].m * 100 + P[i].j; if (!j.has(c)) j.set(c, []); j.get(c).push(i); });
      const moy = (v) => [...j.values()].map((q) => q.reduce((s, i) => s + v[i], 0) / q.length);
      tx = [...j.values()].map((q) => D.t[q[0]]); series = [["encre", "Réalisé", moy(D.reel)], ["rte", nomRef, moy(ref)], ["modele", nom, moy(p)]];
    }
    $("e-courbe-t").textContent = e.mois ? `${MOIS[e.mois - 1][0].toUpperCase()}${MOIS[e.mois - 1].slice(1)} 2024, heure par heure` : "2024, jour après jour";
    graphique("e-courbe", { titre: "Prévision et réalisé", x: [tx[0], tx.at(-1)], y: bornes(series.map((s) => s[2])), nomy: "MW", fx: (t) => (e.mois ? fmtJC.format(t * 1000) : MC[paris(t).m - 1]),
      gx: e.mois ? tx.filter((t) => { const q = paris(t); return q.h === 0 && q.j % 4 === 1; }) : tx.filter((t) => paris(t).j === 1), series: series.map(([c, , v]) => ({ type: "ligne", x: tx, y: v, couleur: c, l: 1.8, trou: 3 * 86400 / (e.mois ? 24 : 1) })),
      bulle: (i) => ({ titre: (e.mois ? fmtH : fmtJC).format(tx[i] * 1000), lignes: series.map(([c, q, v]) => [c, q, `${nb(v[i])} MW`]) }) });
    legende("e-legende", series.map(([c, q]) => [c, q]));

    const pm = parMois(p), rm = parMois(ref), M = MOIS.map((_, i) => i);
    graphique("e-parmois", { titre: "Erreur par mois", x: [-0.6, 11.6], y: [0, Math.max(...pm, ...rm) * 1.08], gx: M, fx: (i) => MC[i], clic: (i) => { e.mois = e.mois === i + 1 ? 0 : i + 1; $("e-mois").value = e.mois; dessinerTout(); },
      series: [{ type: "barres", x: M, y: pm, couleur: "modele" }, { type: "barres", x: M, y: rm, couleur: "rte" }].map((s) => ({ ...s, pale: (i) => e.mois && i !== e.mois - 1 })), bulle: (i) => ({ titre: MOIS[i], lignes: [["modele", nom, `${nb(pm[i])} MW`], ["rte", nomRef, `${nb(rm[i])} MW`]] }) });
    const H = [...Array(24).keys()], kh = H.map((h) => k.filter((i) => P[i].h === h)), ph = kh.map((q) => mae(p, q)), rh = kh.map((q) => mae(ref, q));
    graphique("e-parheure", { titre: "Erreur par heure", x: [0, 23], y: [0, Math.max(...ph, ...rh) * 1.08], gx: [0, 3, 6, 9, 12, 15, 18, 21], fx: (h) => h + " h", series: [{ type: "ligne", x: H, y: ph, couleur: "modele" }, { type: "ligne", x: H, y: rh, couleur: "rte" }],
      bulle: (i) => ({ titre: `${i} h`, lignes: [["modele", nom, `${nb(ph[i])} MW`], ["rte", nomRef, `${nb(rh[i])} MW`]] }) });
    contributions(F, nom); grille();
  }

  function contributions(F, nom) {
    const c = effets(F); if (!F.facteurs.includes(e.facteur)) e.facteur = c[0].f;
    barres("e-shap", c.map((q) => ({ nom: FACTEURS[q.f], v: q.v, couleur: "modele", texte: nb(q.v), actif: q.f === e.facteur, clic: () => { e.facteur = q.f; contributions(F, nom); } })));
    const f = e.facteur, x = D.valeurs[f], y = F.phi[F.facteurs.indexOf(f)], cat = f === "type_jour";
    $("e-dep-t").textContent = `${FACTEURS[f]} : effet sur la prévision ${nom}, en MW`;
    const gx = { type_jour: [0, 1, 2], mois: [1, 3, 5, 7, 9, 11], heure: [0, 6, 12, 18, 23] }[f], fx = cat ? (v) => ["semaine", "samedi", "dimanche"][v] : f === "mois" ? (v) => MC[v - 1] : f === "heure" ? (v) => v + " h" : nb;
    graphique("e-dep", { titre: `Effet de ${FACTEURS[f]}`, survol: "xy", x: cat ? [-0.5, 2.5] : bornes([x], 0.04), y: bornes([y, [0]], 0.08), gx, fx, fy: (v) => signe(v), nomx: { type_jour: "", heure: "", mois: "" }[f] ?? AXE[f], series: [{ type: "points", x, y, couleur: "modele", r: 3.5, opacite: 0.65 }], reperes: [{ y: 0 }],
      bulle: (i) => ({ titre: fmtH.format(D.t[D.heures_expliquees[i]] * 1000), lignes: [[null, "effet", `${signe(y[i])} MW`], [null, FACTEURS[f], fx(x[i])]] }) });
    $("e-dep-l").textContent = lireEffet(f, x, y);
  }
  function lireEffet(f, x, y) {
    const moy = (g) => { const v = y.filter((_, i) => g(x[i])); return v.reduce((a, b) => a + b, 0) / v.length; };
    if (f === "type_jour") return `En moyenne ${signe(moy((v) => v === 0))} MW en semaine, ${signe(moy((v) => v === 1))} MW le samedi, ${signe(moy((v) => v === 2))} MW le dimanche et les jours fériés.`;
    if (f === "heure" || f === "mois") { const vals = [...new Set(x)].map((v) => [v, moy((q) => q === v)]).sort((a, b) => a[1] - b[1]), t = (v) => (f === "mois" ? MOIS[v - 1] : v + " h"), [a, b] = [vals[0], vals.at(-1)];
      return `L'effet est le plus bas pour ${t(a[0])} (${signe(a[1])} MW) et le plus haut pour ${t(b[0])} (${signe(b[1])} MW).`; }
    const tri = [...x].sort((a, b) => a - b), q1 = tri[tri.length >> 2], q3 = tri[(3 * tri.length) >> 2], bas = moy((v) => v <= q1), haut = moy((v) => v >= q3);
    return `Pour le quart des valeurs les plus basses, l'effet moyen est de ${signe(bas)} MW ; pour le quart le plus haut, de ${signe(haut)} MW.`;
  }
  function grille() {
    const jeux = [...new Set(Object.values(D.grille).flatMap(Object.keys))], tous = Object.values(D.grille).flatMap((g) => Object.values(g).map((s) => s.mae_mw)), a = Math.min(...tous), b = Math.max(...tous);
    const mieux = (j) => Math.min(...Object.keys(MODELES).map((m) => D.grille[m]?.[j]?.mae_mw ?? Infinity));
    const court = { c: "Calendrier", r: "retards", m: "météo", n: "niveau récent" }, titre = (j) => { const t = [...j].map((g) => court[g]).join(" + "); return t[0].toUpperCase() + t.slice(1); };
    $("e-grille").replaceChildren(el("thead", {}, el("tr", {}, el("th", {}, "Données fournies"), ...Object.values(MODELES).map((m) => el("th", { style: { textAlign: "right" } }, m)))),
      el("tbody", {}, ...jeux.sort((x, y) => mieux(x) - mieux(y)).map((j) => el("tr", {}, el("th", {}, titre(j)), ...Object.keys(MODELES).map((m) => { const s = D.grille[m]?.[j];
        return el("td", {}, s ? el("button", { type: "button", "aria-pressed": String(m === e.modele && j === e.jeu), style: { background: teinte((0.7 * (b - s.mae_mw)) / (b - a)) }, onclick: () => { e.modele = m; e.jeu = j; e.mois = 0; $("e-mois").value = 0; aller(); scrollTo({ top: 0 }); } }, nb(s.mae_mw)) : "–"); })))));
  }
  return aller;
}
/** Effet moyen de chaque facteur : la moyenne des valeurs absolues, du plus fort au plus faible. */
const effets = (F) => F.facteurs.map((f, i) => ({ f, v: F.phi[i].reduce((a, b) => a + Math.abs(b), 0) / F.phi[i].length })).sort((a, b) => b.v - a.v);

/* ----------------------------------------------------------------- TabPFN */
async function pageTabpfn() {
  const [D, T, F0] = await Promise.all(["validation", "tabpfn", "prevision_crmn"].map(lire));
  const F = F0.tabpfn, G = D.grille, S = G.tabpfn.crmn, X = G.xgb.crmn, R = D.scores.rte_corrigee, C = T.contexte;
  const ligneIC = (v) => `${signe(v[0])} MW, IC 95 % de ${signe(v[1])} à ${signe(v[2])}`;
  $("f-resume").textContent = `C'est le plus précis de nos modèles : ${nb(S.mae_mw)} MW d'erreur moyenne, soit ${signe(T.moins_xgb[0])} MW par rapport au XGBoost (IC 95 % de ${signe(T.moins_xgb[1])} à ${signe(T.moins_xgb[2])}). Il bat la prévision brute de RTE, mais reste ${nb(S.vs_rte_corrigee[0])} MW derrière la prévision de RTE corrigée de son écart.`;

  options("f-heure", D.heures_expliquees.map((i, k) => [k, fmtH.format(D.t[i] * 1000)]), D.heures_expliquees.findIndex((i) => { const p = paris(D.t[i]); return p.m === 12 && p.h >= 17 && p.h <= 20; }));
  if (!$("f-heure").value) $("f-heure").value = 0;
  let pas = 0;
  const COLS = [["heure", "Heure"], ["type_jour", "Jour"], ["mois", "Mois"], ["conso_moins_48h", "48 h avant"], ["conso_moins_168h", "168 h avant"], ["temperature", "Température"], ["conso_moy_7j", "Moyenne 7 j"]];
  const PAS = [["Le tableau", () => `En haut, des heures de 2022 et 2023 avec leur consommation : c'est le contexte. En bas, l'heure à prévoir, sans réponse. Chaque case devient un petit vecteur de nombres.`],
    ["Lire en ligne", () => "Chaque case regarde les autres cases de sa ligne. Le modèle relie ainsi les variables d'une même heure : 19 h, un mardi, 4 °C."],
    ["Lire en colonne", () => "Puis chaque case regarde la même colonne dans les heures du contexte. L'heure à prévoir y repère celles qui lui ressemblent. Elle ne voit jamais les autres heures à prévoir."],
    ["Répéter, puis répondre", () => "Ligne, colonne, ligne, colonne : 12 couches, 11 millions de poids figés. À la fin, le modèle ne donne pas un chiffre mais une répartition des valeurs possibles. On en garde la moyenne."]];
  $("f-pas").append(...PAS.map(([nom], i) => el("button", { type: "button", id: "pas-" + i, onclick: () => { pas = i; tableau(); } }, nom)));

  function tableau() {
    const k = +$("f-heure").value, i = D.heures_expliquees[k], q = { heure: D.valeurs.heure[k], type_jour: D.valeurs.type_jour[k], mois: D.valeurs.mois[k], conso_moins_48h: D.valeurs.conso_moins_48h[k], conso_moins_168h: D.valeurs.conso_moins_168h[k], temperature: D.valeurs.temperature[k], conso_moy_7j: D.valeurs.niveau_conso[k] };
    const cyc = (a, b, n) => Math.min(Math.abs(a - b), n - Math.abs(a - b)) / n;
    const dist = (j) => 6 * cyc(C.heure[j], q.heure, 24) + 2 * (C.type_jour[j] !== q.type_jour) + 2 * cyc(C.mois[j], q.mois, 12) + Math.abs(C.temperature[j] - q.temperature) / 6 + (Math.abs(C.conso_moins_48h[j] - q.conso_moins_48h) + Math.abs(C.conso_moins_168h[j] - q.conso_moins_168h) + Math.abs(C.conso_moy_7j[j] - q.conso_moy_7j)) / 9000;
    const proches = C.y.map((_, j) => j).sort((a, b) => dist(a) - dist(b)).slice(0, 6);
    const montrer = (c, v) => (c === "heure" ? v + " h" : c === "type_jour" ? JOURS[v].split(" ")[0] : c === "mois" ? MC[v - 1] : c === "temperature" ? nb(v, 1) + " °C" : nb(v));
    PAS.forEach((_, j) => (j === pas ? $("pas-" + j).setAttribute("aria-current", "step") : $("pas-" + j).removeAttribute("aria-current")));
    $("f-etape").textContent = PAS[pas][1]();
    const vise = 5, cls = (contexte, c) => (pas === 1 ? (contexte ? "pale" : c === vise ? "vise" : "on") : pas === 2 ? (c !== vise ? "pale" : contexte ? "on" : "vise") : "");
    $("f-table").replaceChildren(el("thead", {}, el("tr", {}, el("th", {}, "Date"), ...COLS.map(([, n]) => el("th", {}, n)), el("th", {}, "Consommation"))),
      el("tbody", {}, ...proches.map((j) => el("tr", {}, el("td", { class: pas === 1 || pas === 2 ? "pale" : "" }, fmtHA.format(C.t[j] * 1000)), ...COLS.map(([c], z) => el("td", { class: cls(true, z) }, montrer(c, C[c][j]))), el("td", { class: pas === 1 || pas === 2 ? "pale" : "" }, nb(C.y[j])))),
        el("tr", { class: "q" }, el("td", {}, fmtHA.format(D.t[i] * 1000)), ...COLS.map(([c], z) => el("td", { class: cls(false, z) }, montrer(c, q[c]))), el("td", { class: pas === 3 ? "vise" : pas === 1 ? "on" : pas === 2 ? "pale" : "" }, pas === 3 ? nb(F.pred[i]) : "?"))));
    $("f-sortie").replaceChildren(pas === 3 ? el("p", { class: "etape" }, `TabPFN prévoit ${nb(F.pred[i])} MW et situe la valeur entre ${nb(T.bas[i])} et ${nb(T.haut[i])} MW, avec 80 % de chances selon lui. La consommation réelle a été de ${nb(D.reel[i])} MW.`) : "");
    cascade(k);
  }
  function cascade(k) {
    const i = D.heures_expliquees[k], c = F.facteurs.map((f, j) => ({ f, v: F.phi[j][k] })).sort((a, b) => Math.abs(b.v) - Math.abs(a.v)), l = [];
    let s = F.base[k]; const fin = s + c.reduce((a, q) => a + q.v, 0);
    l.push({ nom: "Heure ordinaire", de: 0, fin: s, couleur: "gris", texte: nb(s) });
    for (const q of c) { l.push({ nom: FACTEURS[q.f], de: s, fin: s + q.v, couleur: q.v < 0 ? "rte" : "modele", texte: signe(q.v) }); s += q.v; }
    l.push({ nom: "Prévision d'un contexte", de: 0, fin, couleur: "encre", texte: nb(fin) });
    const min = Math.min(...l.slice(1, -1).flatMap((q) => [q.de, q.fin]), fin, F.base[k]) * 0.95; l[0].de = l.at(-1).de = min;
    barres("f-cascade", l.map((q) => ({ v: 0, ...q })), { min, max: Math.max(...l.flatMap((q) => [q.de, q.fin])) * 1.005 });
    $("f-local-t").textContent = `Le ${fmtH.format(D.t[i] * 1000)}, ce qui pousse la prévision vers le haut (orange) ou vers le bas (bleu). Calculé sur un seul des trois contextes : la prévision finale, ${nb(F.pred[i])} MW, est la moyenne des trois. L'heure se choisit plus haut, dans « Comment il fonctionne ».`;
  }
  quand(["f-heure"], tableau);

  const debuts = D.t.map((t, i) => i).filter((i) => { const p = paris(D.t[i]); return p.h === 0 && new Date(Date.UTC(p.a, p.m - 1, p.j)).getUTCDay() === 1; });
  options("f-semaine", debuts.map((i) => [i, fmtJC.format(D.t[i] * 1000)]), debuts.at(-3));
  function bande() {
    const a = +$("f-semaine").value, fin = D.t[a] + 7 * 86400, k = D.t.map((_, i) => i).filter((i) => i >= a && D.t[i] < fin), x = k.map((i) => D.t[i]), p = (v) => k.map((i) => v[i]);
    graphique("f-bande", { titre: "Intervalle à 80 %", x: [x[0], x.at(-1)], y: bornes([p(T.bas), p(T.haut), p(D.reel)]), nomy: "MW", gx: x.filter((t) => paris(t).h === 0), fx: (t) => fmtJC.format(t * 1000),
      series: [{ type: "bande", x, y: p(T.bas), y2: p(T.haut), couleur: "modele", opacite: 0.3, muet: true }, { type: "ligne", x, y: p(F.pred), couleur: "modele" }, { type: "ligne", x, y: p(D.reel), couleur: "encre", l: 1.8 }],
      bulle: (i) => ({ titre: fmtH.format(x[i] * 1000), lignes: [["encre", "réalisé", `${nb(D.reel[k[i]])} MW`], ["modele", "TabPFN", `${nb(F.pred[k[i]])} MW`], [null, "intervalle à 80 %", `${nb(T.bas[k[i]])} à ${nb(T.haut[k[i]])}`]] }) });
  }
  quand(["f-semaine"], bande);

  return () => {
    const l = [["Naïf, 7 jours avant", D.scores.naif], ["OLS avec météo (dépôt)", D.scores.ols_depot], ["RTE brute", D.scores.rte], ["XGBoost", X], ["TabPFN", S], ["RTE corrigée", R]].sort((a, b) => b[1].mae_mw - a[1].mae_mw);
    barres("f-barres", l.map(([nom, s]) => ({ nom, v: s.mae_mw, couleur: nom === "TabPFN" ? "modele" : nom.startsWith("RTE") ? "rte" : "gris", texte: nb(s.mae_mw) })));
    barres("f-biais", [["OLS avec météo (dépôt)", D.scores.ols_depot], ["Gradient boosting", G.gb.crmn], ["XGBoost", X], ["TabPFN", S], ["RTE brute", D.scores.rte], ["RTE corrigée", R]].map(([nom, s]) => ({ nom, v: s.biais_mw, couleur: nom === "TabPFN" ? "modele" : nom.startsWith("RTE") ? "rte" : "gris", texte: signe(s.biais_mw) })), { centre: true });
    const tl = T.taille.map((q) => q.taille), lg = tl.map(Math.log10);
    graphique("f-taille", { titre: "Erreur selon la taille du contexte", x: [lg[0], lg.at(-1)], y: [0, Math.max(...T.taille.map((q) => q.mae)) * 1.08], gx: lg, fx: (v) => nb(Math.round(10 ** v)), nomx: "heures montrées", nomy: "MW",
      series: [{ type: "ligne", x: lg, y: T.taille.map((q) => q.mae), couleur: "modele" }, { type: "points", x: lg, y: T.taille.map((q) => q.mae), couleur: "modele", r: 4, muet: true }], bulle: (i) => ({ titre: `${nb(tl[i])} heures montrées`, lignes: [["modele", "erreur", `${nb(T.taille[i].mae)} MW`]] }) });
    $("f-taille-t").textContent = `Un seul contexte par point, sur ${nb(T.n_mesure)} heures de 2024. Davantage d'exemples aident encore, mais le calcul devient trop lent sans carte graphique. Le réglage du projet est la moyenne de 3 contextes de 1 000 heures.`;
    const ef = effets(F);
    barres("f-shap", ef.map((q) => ({ nom: FACTEURS[q.f], v: q.v, couleur: "modele", texte: nb(q.v) })));
    $("f-shap-t").textContent = `Les trois données qui pèsent le plus : ${ef.slice(0, 3).map((q) => FACTEURS[q.f].toLowerCase()).join(", ")}.`;
    $("f-couverture").textContent = `L'intervalle à 80 % contient la consommation réelle ${nb(100 * T.couverture)} % du temps en 2024${T.couverture < 0.77 ? " : TabPFN est un peu trop sûr de lui" : T.couverture > 0.83 ? " : TabPFN est un peu trop prudent" : " : il est bien réglé"}.`;
    legende("f-legende", [["encre", "Réalisé"], ["modele", "TabPFN et son intervalle à 80 %"]]);
    const sans = (g) => { const j = "crmn".replace(g, ""), s = G.tabpfn[j]; return s && `Sans ${{ c: "calendrier", r: "les retards", m: "la météo", n: "le niveau récent" }[g]} : ${nb(s.mae_mw)} MW`; };
    $("f-nous").replaceChildren(...[["Préparer 16 variables", "Heure, type de jour et mois, consommation 48 h et 168 h avant, 7 mesures de température, niveau des derniers jours. Tout est connu la veille à midi."],
      ["Choisir le contexte", "1 000 heures tirées au hasard dans 2022-2023, avec la météo observée. Deux ans plutôt que quatre ou douze : ce choix vient d'une validation croisée dans 2012-2023."],
      ["Répéter trois fois", "Trois tirages différents, donc trois prévisions, dont on fait la moyenne pour réduire l'effet du hasard."],
      ["Prévoir la veille", "Les 24 heures du lendemain, avec la météo prévue. Le calcul se fait sans carte graphique, sur la machine : aucune donnée n'est envoyée."]].map(([b, s]) => el("li", {}, el("b", {}, b), el("span", {}, s))));
    const pires = MOIS.map((m, j) => { let s = 0, r = 0, c = 0; D.t.forEach((t, i) => { if (paris(t).m === j + 1) { s += Math.abs(F.pred[i] - D.reel[i]); r += Math.abs(D.rte[i] + D.decalage_rte - D.reel[i]); c++; } }); return [m, s / c, r / c]; }).sort((a, b) => b[1] - b[2] - a[1] + a[2]);
    $("f-limites").replaceChildren(...[["RTE corrigée reste devant", `Écart de ${ligneIC(S.vs_rte_corrigee)}. C'est surtout en ${pires[0][0]} (${nb(pires[0][1])} MW contre ${nb(pires[0][2])}) et en ${pires[1][0]} (${nb(pires[1][1])} contre ${nb(pires[1][2])}).`],
      ["En euros, presque l'égalité avec XGBoost", `${nb(S.cout_ecarts_meur, 0)} M€ d'écarts contre ${nb(X.cout_ecarts_meur, 0)} M€ : XGBoost surestime, ce qui coûte moins cher par MWh.`],
      ["Il dépend de ses données", `Avec tout : ${nb(S.mae_mw)} MW. ${["c", "r", "m"].map(sans).filter(Boolean).join(". ")}.`],
      ["Le niveau récent ne l'aide pas", `Sans lui, l'erreur est de ${nb(G.tabpfn.crm.mae_mw)} MW. L'ajouter change l'erreur de ${ligneIC(T.moins_sans_niveau)}${T.moins_sans_niveau[1] > 0 ? "" : " : écart non établi"}. On garde pourtant le réglage du projet : 2024 sert à mesurer, pas à choisir.`],
      ["Une seule année de mesure", "Tout est mesuré sur 2024. Le test 2025 reste fermé jusqu'à ce que la règle du champion soit écrite."],
      ["Peu de grands froids", "Son contexte ne couvre que 2022 et 2023. Une vague de froid plus forte sortirait de ce qu'on lui montre."],
      ["Plus lent", "Quelques minutes pour prévoir une année sans carte graphique, contre quelques secondes pour le XGBoost. Sur le GPU de Colab, avec 3 contextes de 10 000 heures, l'erreur descend à 1 025 MW et l'écart avec RTE corrigée n'est plus établi. C'est un autre réglage, qui ne se compare pas aux chiffres de cette page."]].map(([b, s]) => el("li", {}, el("b", {}, b), el("span", {}, s))));
    tableau(); bande();
  };
}

/* ------------------------------------------------------------- Navigation */
const PAGES = { donnees: pageDonnees, liens: pageLiens, entrainement: pageEntrainement, tabpfn: pageTabpfn }, pretes = {};
async function montrer() {
  const nom = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "donnees";
  for (const a of document.querySelectorAll("nav a")) a.hash === "#" + nom ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  for (const p in PAGES) $("p-" + p).hidden = true;
  cacherBulle();
  $("etat").hidden = false; $("etat").textContent = "Chargement des données…";
  try {
    const neuf = !pretes[nom], dessine = await (pretes[nom] ||= PAGES[nom]());
    if ((PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "donnees") !== nom) return;
    $("etat").hidden = true; $("p-" + nom).hidden = false; scrollTo(0, 0);
    if (neuf) await dessine();
  } catch (err) {
    console.error(err); delete pretes[nom];
    $("etat").hidden = false; $("etat").textContent = "Les données n'ont pas pu être chargées. Rechargez la page ; en local, lancez make interface.";
  }
}
addEventListener("hashchange", montrer);
montrer();
}
