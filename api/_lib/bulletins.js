// Hauteurs de neige MESURÉES par les stations (bulletins officiels publiés via Lumiplan), point par point.
// releves() -> { "Megève": { bas:{cm,alt}, haut:{cm,alt}, url }, … } ; une station sans mesure est absente
// (neige.js affiche alors l'estimation du modèle, précédée de « ≈ »). On n'emprunte jamais la mesure d'une voisine.
const URL_B = s => `https://bulletinv3.lumiplan.pro/bulletin.php?station=${s}&lang=fr&isSoir=false`;
// station : [bulletin, point du bas, point du haut] — noms tels qu'écrits dans le bulletin
// Le Plan et le Torraz sont à La Giettaz ; combloux.com affiche lui aussi la mesure du Torraz (domaine relié), sans mesure du bas.
const PTS = {
  "Megève": ["evasion-montblanc", "Megève station", "Cote 2000"],
  "Combloux": ["portes-du-mont-blanc", null, "Sommet du Torraz"],
  "La Giettaz": ["portes-du-mont-blanc", "Front de neige le Plan", "Sommet du Torraz"],
  "Saint-Gervais": ["evasion-montblanc", "Le Bettex", "Mont Arbois"],
  "Les Contamines": ["evasion-montblanc", "SIGNAL", "AIGUILLE"],
  "Praz-sur-Arly": ["espace-diamant", "Praz sur Arly", "Val d Arly sommet"],
  "N.-D.-de-Bellecombe": ["espace-diamant", "ND de Bellecombe", "Val d Arly sommet"],
  "Les Saisies": ["espace-diamant", "Col des Saisies", "Sommet de Brichou"],
  "La Clusaz": ["la-clusaz", "La Clusaz", "Col Balme"],
  "Chamonix": ["chamonix", "Chamonix", "Grands Montets"],
  "Les Houches": ["chamonix", null, "Les Houches"],
};
const norm = s => s.replace(/&#0?39;|&rsquo;|’/g, "'").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

function lire(html) { // -> { nom normalisé: {cm, alt} }
  const out = {};
  for (const c of html.split('class="meteo_card"').slice(1)) {
    const h = [...c.matchAll(/<h2[^>]*>([^<]*)<\/h2>/g)].map(m => m[1].trim());
    const k = h.findIndex(x => /^-\s*\d+\s*m$/.test(x));
    const n = c.match(/image_neige\.svg[^>]*>\s*<span class="text">\s*(\d+(?:[.,]\d+)?)\s*cm/);
    if (k < 1 || !n) continue;
    const cm = Math.round(parseFloat(n[1].replace(",", ".")));
    if (cm > 900) continue; // faute de frappe manifeste
    // dernière chute : « 5 cm » + « 14/12/2026 » (saisie par la station)
    const d = c.match(/calendrier_neige\.svg[^>]*>\s*<span class="text">\s*(\d+(?:[.,]\d+)?)\s*cm\s*<\/span>\s*<span[^>]*>\s*(\d{2})\/(\d{2})\/(\d{4})/);
    out[norm(h[k - 1])] = { cm, alt: +h[k].replace(/\D/g, ""), ...(d ? { chute: { cm: Math.round(parseFloat(d[1].replace(",", "."))), date: `${d[4]}-${d[3]}-${d[2]}` } } : {}) };
  }
  return out;
}

const DIAG = {}; // état de la dernière lecture de chaque bulletin (affiché par /api/neige?diag=1)
async function releves() {
  const mois = new Date().getMonth() + 1;
  if (mois > 5 && mois < 11) return {}; // hors saison, les bulletins gardent d'anciens chiffres
  const noms = [...new Set(Object.values(PTS).map(p => p[0]))], B = {};
  // Lumiplan répond parfois en 10–15 s : délai de 20 s, et chaque bulletin lu est gardé 36 h (Redis ; les stations publient une fois par jour,
  // et la tâche quotidienne /api/push?job=snow le relit)
  // pour qu'un bulletin lent ou indisponible ne fasse pas retomber la page sur l'estimation.
  await Promise.all(noms.map(async s => {
    try {
      const t0 = Date.now();
      const r = await fetch(URL_B(s), { signal: AbortSignal.timeout(20000) });
      const x = r.ok ? lire(await r.text()) : {};
      DIAG[s] = r.ok ? `${Object.keys(x).length} points, ${Date.now() - t0} ms` : `http ${r.status}`;
      if (Object.keys(x).length) {
        B[s] = x;
        redis("SET", "neige:bulletin:" + s, JSON.stringify(x), "EX", 129600).catch(() => {});
      }
    } catch (e) { DIAG[s] = String(e.name || e.message || e); }
    if (!B[s]) try { // relevé gardé de la dernière lecture réussie
      const v = await redis("GET", "neige:bulletin:" + s);
      if (v) { B[s] = JSON.parse(v); DIAG[s] += " → relevé gardé"; }
    } catch (e) { /* pas de stockage */ }
  }));
  const out = {};
  for (const [nom, [s, b, h]] of Object.entries(PTS)) {
    const bas = b && B[s] && B[s][norm(b)], haut = h && B[s] && B[s][norm(h)];
    if (bas || haut) out[nom] = { bas: bas || null, haut: haut || null, url: URL_B(s) };
  }
  return out;
}

// ---- Sommet du Mont d'Arbois, pour le reel du matin : relevé du moment et dernier relevé de la veille.
// Chaque lecture est gardée 10 jours (Upstash Redis déjà utilisé par les notifications) ; la tâche quotidienne
// /api/push?job=snow (vers 17h) garantit un relevé chaque soir.
const RURL = process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL;
const RTOK = process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN;
async function redis(...cmd) {
  if (!RURL || !RTOK) throw new Error("stockage non configuré");
  const r = await fetch(RURL, { method: "POST", headers: { Authorization: "Bearer " + RTOK, "Content-Type": "application/json" }, body: JSON.stringify(cmd), signal: AbortSignal.timeout(5000) });
  const j = await r.json(); if (j.error) throw new Error(j.error); return j.result;
}
const jour = t => new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Paris" }).format(t);
// -> { date, cm, alt, chute:{cm,date}|undefined, veille:{cm,alt,a}|null } ; erreur si le bulletin n'a pas de hauteur
async function montArbois() {
  // Lumiplan répond parfois en 10–15 s : 9 s ne suffisaient pas (02/01/2027 : 502 à 9h, le reel est retombé sur le
  // modèle, « +4 cm » alors qu'il était tombé ~50 cm). Délai de 25 s et un second essai.
  let r;
  for (let i = 0; i < 2; i++) {
    try { r = await fetch(URL_B("evasion-montblanc"), { signal: AbortSignal.timeout(25000) }); if (r.ok) break; }
    catch (e) { if (i) throw e; }
  }
  if (!r.ok) throw new Error("bulletin " + r.status);
  const p = lire(await r.text())[norm("Mont Arbois")];
  if (!p) throw new Error("pas de hauteur publiée au Mont d'Arbois");
  const date = jour(new Date()), hier = new Date(date + "T12:00:00Z"); hier.setUTCDate(hier.getUTCDate() - 1);
  let veille = null;
  try {
    await redis("SET", "neige:arbois:" + date, JSON.stringify({ cm: p.cm, alt: p.alt, a: new Date().toISOString() }), "EX", 864000);
    const v = await redis("GET", "neige:arbois:" + hier.toISOString().slice(0, 10));
    if (v) veille = JSON.parse(v);
  } catch (e) { /* sans stockage : pas d'écart avec la veille */ }
  return { date, ...p, veille };
}
module.exports = { releves, lire, montArbois, DIAG };
