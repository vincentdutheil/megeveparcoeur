// Prévisions de neige pour les visuels Instagram (et la rubrique météo du samedi).
// Neige au sol : mesures des stations (bulletins.js) ; à défaut, estimation du modèle Open-Meteo.
// solTxt = texte à afficher (« 3–80 cm » bas–haut mesurés, « ≈ 25 cm » estimation) ; sol = estimation seule du modèle.
// GET /api/neige -> { maj, du, au, stations:[{nom, sol, solTxt, mesure, prevu, jours:[…]}], megeve:{jours:[{date,tmin,tmax,code,neige}]} }
// Données Open-Meteo (gratuites, sans clé), interrogées côté serveur ; réponse mise en cache 30 min.
const { releves, montArbois, DIAG } = require("./bulletins.js");
// altitude = haut des pistes, là où la station mesure la neige (Vincent, 16/12/2026) : prévisions et estimations à cette altitude
// coordonnées = le sommet lui-même (pas le village) : Combloux = Le Christomet 1853 m, La Giettaz = Tête du Torraz 1930 m (Vincent, 20/12/2026)
const P = [
  ["Megève", 45.857, 6.617, 2014], ["Combloux", 45.862, 6.568, 1853], ["Praz-sur-Arly", 45.837, 6.571, 2069],
  ["Saint-Gervais", 45.885, 6.704, 1840],
  ["Les Houches", 45.892, 6.800, 1900], ["Les Contamines", 45.812, 6.727, 2450], ["La Giettaz", 45.862, 6.533, 1930],
  ["N.-D.-de-Bellecombe", 45.800, 6.520, 2069], ["Les Saisies", 45.762, 6.531, 1900], ["La Clusaz", 45.903, 6.424, 2500],
  ["Chamonix", 45.923, 6.870, 2765],
];

const txt = (m, est) => !m ? `≈ ${est} cm` : m.bas && m.haut ? `${m.bas.cm}–${m.haut.cm} cm` : `${(m.haut || m.bas).cm} cm`;

module.exports = async function handler(req, res) {
  // GET /api/neige?point=mont-d-arbois -> relevé de la station au sommet + dernier relevé de la veille (reel du matin)
  if (new URL(req.url, "http://x").searchParams.get("point") === "mont-d-arbois") {
    res.setHeader("Cache-Control", "public, s-maxage=300");
    try { return res.status(200).json(await montArbois()); }
    catch (e) { res.setHeader("Cache-Control", "no-store"); return res.status(502).json({ erreur: String(e.message || e) }); }
  }
  try {
    const q = (i) => P.map(p => p[i]).join(",");
    const u = `https://api.open-meteo.com/v1/forecast?latitude=${q(1)}&longitude=${q(2)}&elevation=${q(3)}`
      + `&current=snow_depth&daily=snowfall_sum,temperature_2m_max,temperature_2m_min,weather_code&forecast_days=7&timezone=Europe%2FParis`;
    const [r, M] = await Promise.all([fetch(u), releves().catch(() => ({}))]);
    if (!r.ok) throw new Error("open-meteo " + r.status);
    const all = await r.json();
    const list = Array.isArray(all) ? all : [all];
    const stations = list.map((x, i) => ({
      nom: P[i][0], altitude: P[i][3],
      sol: Math.round((x.current?.snow_depth || 0) * 100),
      mesure: M[P[i][0]] || null,
      solTxt: txt(M[P[i][0]], Math.round((x.current?.snow_depth || 0) * 100)),
      prevu: Math.round(x.daily.snowfall_sum.reduce((a, b) => a + (b || 0), 0)),
      jours: x.daily.time.map((d, k) => ({ date: d, neige: Math.round((x.daily.snowfall_sum[k] || 0) * 10) / 10 })),
    })).sort((a, b) => b.prevu - a.prevu);
    const m = list[0].daily;
    res.setHeader("Cache-Control", "public, s-maxage=900, stale-while-revalidate=900"); // jamais plus vieux que 30 min
    res.setHeader("Access-Control-Allow-Origin", "*");
    res.status(200).json({
      maj: new Date().toISOString(), du: m.time[0], au: m.time[m.time.length - 1],
      source: "Neige au sol : bulletins officiels des stations (Lumiplan), à défaut estimation Open-Meteo (≈). Cumul prévu sur 7 jours : Open-Meteo",
      stations,
      ...(new URL(req.url, "http://x").searchParams.get("diag") ? { diag: DIAG } : {}),
      megeve: { jours: m.time.map((d, k) => ({ date: d, tmin: m.temperature_2m_min[k], tmax: m.temperature_2m_max[k], code: m.weather_code[k], neige: m.snowfall_sum[k] })) },
    });
  } catch (e) {
    res.status(502).json({ erreur: String(e.message || e) });
  }
}
