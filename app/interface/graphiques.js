"use strict";
/* Les dessins de l'interface. Aucun calcul de modèle ici : seulement des axes, des points et des barres. */
const $ = (id) => document.getElementById(id);
const nb = (v, d = 0) => (v == null || Number.isNaN(v) ? "–" : v.toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }));
const signe = (v, d = 0) => (v == null ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + nb(Math.abs(v), d));

/** Un élément : el("p", {class: "x"}, "texte", enfant…). Les textes passent par textContent. */
function el(nom, attrs = {}, ...enfants) {
  const e = document.createElement(nom);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "style") Object.assign(e.style, v);
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v != null) e.setAttribute(k, v);
  }
  e.append(...enfants.filter((x) => x != null));
  return e;
}

/** Une variable CSS résolue en rgb, dans le contexte (clair, sombre) de l'élément. */
function couleur(ou, nom) {
  let s = ou.querySelector(":scope > .sonde");
  if (!s) ou.append((s = el("span", { class: "sonde", hidden: "" })));
  s.style.color = `var(--${nom})`;
  return getComputedStyle(s).color;
}

function pasRond(etendue, n) {
  const brut = etendue / n, p = 10 ** Math.floor(Math.log10(brut));
  return [1, 2, 2.5, 5, 10].map((k) => k * p).find((k) => k >= brut);
}
function graduations(a, b, n) {
  const p = pasRond(b - a || 1, n), out = [];
  for (let v = Math.ceil(a / p - 1e-9) * p; v <= b + p * 1e-6; v += p) out.push(Math.abs(v) < p * 1e-6 ? 0 : v);
  return out;
}
function bornes(listes, marge = 0.04) {
  let a = Infinity, b = -Infinity;
  for (const l of listes) for (const v of l) if (v != null) { if (v < a) a = v; if (v > b) b = v; }
  if (a > b) return [0, 1];
  const m = (b - a || 1) * marge;
  return [a - m, b + m];
}

const bulle = $("bulle");
function montrerBulle(ev, titre, lignes) {
  bulle.replaceChildren(el("div", {}, titre), ...lignes.map(([c, nom, v]) =>
    el("div", {}, c ? el("i", { style: { background: c } }) : null, el("b", {}, v), nom)));
  bulle.hidden = false;
  const r = bulle.getBoundingClientRect();
  let x = ev.clientX + 14, y = ev.clientY - r.height - 12;
  if (x + r.width > innerWidth - 8) x = Math.max(8, ev.clientX - r.width - 14);
  if (y < 8) y = ev.clientY + 18;
  bulle.style.left = x + "px"; bulle.style.top = y + "px";
}
const cacherBulle = () => { bulle.hidden = true; };
addEventListener("scroll", cacherBulle, { passive: true });

/* Chaque graphique garde ses options : on le redessine quand sa taille ou le thème change. */
const dessins = new Map();
const suiviTaille = new ResizeObserver((es) => es.forEach((e) => { const d = dessins.get(e.target); if (d && e.contentRect.width) dessiner(d); }));
const redessiner = () => dessins.forEach((d, k) => { if (k.clientWidth) dessiner(d); });
new MutationObserver(redessiner).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", redessiner);

/**
 * Un graphique à deux axes. o = {series: [{type: "ligne"|"points"|"bande"|"barres", x, y, y2, couleur, l, pointille, opacite, r}],
 *   x: [min, max], y: [min, max], fx, fy, gx (graduations), nomx, nomy, reperes: [{x|y, texte, diagonale}],
 *   survol: "x" | "xy", bulle(i, serie) -> {titre, lignes}, clic(i), lecture(i)}
 */
function graphique(cible, o) {
  const boite = typeof cible === "string" ? $(cible) : cible;
  let d = dessins.get(boite);
  if (!d) {
    d = { boite, fond: el("canvas"), dessus: el("canvas"), i: null };
    boite.append(d.fond, d.dessus);
    d.dessus.addEventListener("pointermove", (ev) => survoler(d, ev));
    d.dessus.addEventListener("pointerdown", (ev) => survoler(d, ev));
    d.dessus.addEventListener("pointerleave", () => { d.i = null; cacherBulle(); surligner(d); });
    d.dessus.addEventListener("click", (ev) => { survoler(d, ev); if (d.o.clic && d.i) d.o.clic(d.i[1]); });
    dessins.set(boite, d);
    suiviTaille.observe(boite);
  }
  d.o = o; d.i = null;
  boite.setAttribute("role", "img");
  boite.setAttribute("aria-label", o.titre || "graphique");
  d.dessus.style.cursor = o.clic ? "pointer" : "default";
  if (boite.clientWidth) dessiner(d);
}

function preparer(c, w, h) {
  const k = devicePixelRatio || 1;
  c.width = w * k; c.height = h * k;
  const x = c.getContext("2d");
  x.setTransform(k, 0, 0, k, 0, 0);
  x.clearRect(0, 0, w, h);
  x.font = `13px ${getComputedStyle(document.body).fontFamily}`;
  return x;
}

function dessiner(d) {
  const { boite, o } = d, w = boite.clientWidth, h = boite.clientHeight;
  const c = preparer(d.fond, w, h);
  const doux = couleur(boite, "doux"), trait = couleur(boite, "trait");
  const fy = o.fy || nb, fx = o.fx || nb;
  const gy = graduations(...o.y, Math.max(3, Math.round(h / 65)));
  const g = o.gouttiere || Math.max(...gy.map((v) => c.measureText(fy(v)).width)) + 10;
  const m = { g, d: 12, h: o.nomy ? 24 : 10, b: o.nomx ? 42 : 24 };
  const X = (v) => m.g + ((v - o.x[0]) / (o.x[1] - o.x[0])) * (w - m.g - m.d);
  const Y = (v) => h - m.b - ((v - o.y[0]) / (o.y[1] - o.y[0])) * (h - m.h - m.b);
  Object.assign(d, { X, Y, m, w, h });
  c.lineWidth = 1; c.textBaseline = "middle"; c.textAlign = "right";
  for (const v of gy) {
    c.strokeStyle = trait; c.beginPath(); c.moveTo(m.g, Math.round(Y(v)) + 0.5); c.lineTo(w - m.d, Math.round(Y(v)) + 0.5); c.stroke();
    c.fillStyle = doux; c.fillText(fy(v), m.g - 8, Y(v));
  }
  c.textBaseline = "top";
  let fin = -Infinity;
  for (const v of o.gx || graduations(...o.x, Math.max(3, Math.round(w / 110)))) {
    const t = fx(v), l = c.measureText(t).width, p = Math.min(Math.max(X(v), l / 2), w - l / 2);
    if (p - l / 2 < fin + 10) continue;
    c.textAlign = "center"; c.fillText(t, p, h - m.b + 7); fin = p + l / 2;
  }
  c.textAlign = "right"; if (o.nomx) c.fillText(o.nomx, w - m.d, h - 16);
  c.textAlign = "left"; if (o.nomy) c.fillText(o.nomy, 0, 2);
  c.save(); c.beginPath(); c.rect(m.g, m.h - 4, w - m.g - m.d + 2, h - m.h - m.b + 5); c.clip();
  for (const s of o.series) serie(c, d, s);
  c.restore();
  for (const r of o.reperes || []) {
    c.strokeStyle = doux; c.lineWidth = 1; c.setLineDash([4, 4]); c.beginPath();
    if (r.diagonale) { const a = Math.max(o.x[0], o.y[0]), b = Math.min(o.x[1], o.y[1]); c.moveTo(X(a), Y(a)); c.lineTo(X(b), Y(b)); }
    else if (r.x != null) { c.moveTo(X(r.x), m.h); c.lineTo(X(r.x), h - m.b); }
    else { c.moveTo(m.g, Y(r.y)); c.lineTo(w - m.d, Y(r.y)); }
    c.stroke(); c.setLineDash([]);
    if (r.texte && r.x != null) {
      const l = c.measureText(r.texte).width, aGauche = X(r.x) + l + 8 > w - m.d;
      c.fillStyle = doux; c.textAlign = aGauche ? "right" : "left"; c.fillText(r.texte, X(r.x) + (aGauche ? -5 : 5), r.bas ? h - m.b - 18 : m.h);
    }
  }
  surligner(d);
}

function serie(c, d, s) {
  const { X, Y, o } = d, col = couleur(d.boite, s.couleur);
  c.globalAlpha = s.opacite ?? 1; c.fillStyle = col; c.strokeStyle = col;
  if (s.type === "points") {
    const r = s.r || 1.6;
    for (let i = 0; i < s.x.length; i++) if (s.x[i] != null && s.y[i] != null) {
      if (r < 2.5) c.fillRect(X(s.x[i]) - r, Y(s.y[i]) - r, 2 * r, 2 * r);
      else { c.beginPath(); c.arc(X(s.x[i]), Y(s.y[i]), r, 0, 7); c.fill(); }
    }
  } else if (s.type === "barres") {
    const n = o.series.filter((q) => q.type === "barres"), k = n.indexOf(s), pas = X(1) - X(0), l = Math.min(22, (pas * 0.72) / n.length);
    s.y.forEach((v, i) => {
      if (v == null) return;
      c.globalAlpha = s.pale && s.pale(i) ? 0.35 : 1;
      const x = X(s.x[i]) + (k - n.length / 2) * l + 1, y0 = Y(Math.max(0, o.y[0])), y = Y(v);
      c.beginPath(); c.roundRect(x, Math.min(y, y0), l - 2, Math.abs(y0 - y), v >= 0 ? [3, 3, 0, 0] : [0, 0, 3, 3]); c.fill();
    });
  } else if (s.type === "bande") {
    c.beginPath();
    s.x.forEach((v, i) => (i ? c.lineTo(X(v), Y(s.y[i])) : c.moveTo(X(v), Y(s.y[i]))));
    for (let i = s.x.length - 1; i >= 0; i--) c.lineTo(X(s.x[i]), Y(s.y2[i]));
    c.fill();
  } else {
    c.lineWidth = s.l || 2; c.lineJoin = "round"; c.setLineDash(s.pointille || []); c.beginPath();
    let leve = true;
    for (let i = 0; i < s.x.length; i++) {
      if (s.y[i] == null || (s.trou && i && s.x[i] - s.x[i - 1] > s.trou)) leve = true;
      if (s.y[i] == null) continue;
      if (leve) c.moveTo(X(s.x[i]), Y(s.y[i])); else c.lineTo(X(s.x[i]), Y(s.y[i]));
      leve = false;
    }
    c.stroke(); c.setLineDash([]);
  }
  c.globalAlpha = 1;
}

function survoler(d, ev) {
  const { o, X, Y } = d;
  if (!X || !o.bulle) return;
  const r = d.boite.getBoundingClientRect(), px = ev.clientX - r.left, py = ev.clientY - r.top;
  let mieux = null, dist = o.survol === "xy" ? 24 ** 2 : Infinity;
  o.series.forEach((s, k) => {
    if (s.muet) return;
    for (let i = 0; i < s.x.length; i++) {
      if (s.x[i] == null || s.y[i] == null) continue;
      const dx = X(s.x[i]) - px, q = o.survol === "xy" ? dx * dx + (Y(s.y[i]) - py) ** 2 : Math.abs(dx);
      if (q < dist) { dist = q; mieux = [k, i]; }
    }
  });
  d.i = mieux;
  if (mieux) {
    const b = o.bulle(mieux[1], mieux[0]);
    montrerBulle(ev, b.titre, b.lignes.map(([c, ...q]) => [c && couleur(d.boite, c), ...q]));
    if (o.lecture) o.lecture(mieux[1]);
  } else cacherBulle();
  surligner(d);
}

function surligner(d) {
  const { o, X, Y, m, w, h } = d;
  if (!X) return;
  const c = preparer(d.dessus, w, h);
  if (!d.i) return;
  const [k, i] = d.i, encre = couleur(d.boite, "encre");
  if (o.survol === "xy") {
    c.strokeStyle = encre; c.lineWidth = 2; c.beginPath(); c.arc(X(o.series[k].x[i]), Y(o.series[k].y[i]), 6, 0, 7); c.stroke();
  } else {
    c.strokeStyle = encre; c.lineWidth = 1; c.beginPath(); const x = Math.round(X(o.series[k].x[i])) + 0.5;
    c.moveTo(x, m.h); c.lineTo(x, h - m.b); c.stroke();
  }
}

/** Des barres horizontales en HTML. lignes = [{nom, v, v2, texte, couleur, clic, actif, repere}] ; o.centre : barres de part et d'autre de 0. */
function barres(cible, lignes, o = {}) {
  const max = o.max || Math.max(1e-9, ...lignes.flatMap((l) => [Math.abs(l.fin ?? 0), Math.abs(l.v), Math.abs(l.v2 ?? 0), Math.abs(l.repere ?? 0)]));
  const trait = (v, coul, cls) => {
    const l = (Math.abs(v) / max) * (o.centre ? 50 : 100);
    return el("i", { class: cls || "", style: { width: l + "%", left: o.centre ? (v < 0 ? 50 - l : 50) + "%" : 0, background: `var(--${coul})` } });
  };
  $(cible).replaceChildren(...lignes.map((l) => {
    const p = el("span", { class: "p" });
    if (l.de != null) { // une marche de cascade : de l.de à l.fin
      const [a, b] = [Math.min(l.de, l.fin), Math.max(l.de, l.fin)], q = (v) => ((v - o.min) / (max - o.min)) * 100;
      p.append(el("i", { style: { left: q(a) + "%", width: Math.max(0.5, q(b) - q(a)) + "%", background: `var(--${l.couleur})` } }));
    } else {
      p.append(trait(l.v, l.couleur, l.v2 != null ? "premier" : ""));
      if (l.v2 != null) p.append(trait(l.v2, l.couleur2, "deuxieme"));
      if (o.centre) p.append(el("u", { style: { left: "50%" } }));
    }
    const dedans = [el("span", {}, l.nom), p, el("span", {}, l.texte)];
    return l.clic ? el("button", { class: "l", type: "button", "aria-pressed": String(!!l.actif), onclick: l.clic }, ...dedans) : el("div", { class: "l" }, ...dedans);
  }));
}

/** Une couleur entre le fond neutre et une teinte (t de -1 à 1, froid à chaud). */
const teinte = (t) => `color-mix(in oklab, var(--${t < 0 ? "froid" : "chaud"}) ${Math.round(Math.min(1, Math.abs(t)) * 100)}%, var(--s0))`;

const legende = (cible, entrees) => $(cible).replaceChildren(...entrees.map(([c, nom]) => el("span", {}, el("i", { style: { background: `var(--${c})` } }), nom)));

/** Droite des moindres carrés, r et R² par rapport à la droite y = x. */
function regression(x, y) {
  let n = 0, sx = 0, sy = 0;
  for (let i = 0; i < x.length; i++) if (x[i] != null && y[i] != null) { n++; sx += x[i]; sy += y[i]; }
  const mx = sx / n, my = sy / n;
  let xx = 0, yy = 0, xy = 0, ee = 0;
  for (let i = 0; i < x.length; i++) if (x[i] != null && y[i] != null) {
    const a = x[i] - mx, b = y[i] - my; xx += a * a; yy += b * b; xy += a * b; ee += (y[i] - x[i]) ** 2;
  }
  return { n, pente: xy / xx, origine: my - (xy / xx) * mx, r: xy / Math.sqrt(xx * yy), r2: 1 - ee / xx };
}
