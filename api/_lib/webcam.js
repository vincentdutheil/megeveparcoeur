// Dernière image d'une webcam Skaping, servie depuis notre domaine pour que la page Webcams
// puisse la dessiner dans le visuel « story Instagram » (le navigateur refuse de copier une image d'un autre site).
//   GET /api/webcam?c=village|rochebrune|mont-d-arbois|cote-2000|combloux|jaillet
//   → l'image JPEG ; en-tête X-Shot = heure de la prise de vue (AAAA-MM-JJTHH:MM, heure de Paris)
//   &at=AAAA-MM-JJTHH:MM (facultatif) : l'image archivée la plus proche de cette heure (± 15 min, heure de Paris),
//   par exemple celle du coucher de soleil.
// Seules les six webcams de la liste sont acceptées (pas de proxy ouvert). Réponse mise en cache 10 min.
const CAMS = {
  "village": "megeve/village",
  "rochebrune": "megeve/rochebrune",
  "mont-d-arbois": "megeve/mont-d-arbois",
  "cote-2000": "megeve/cote-2000",
  "combloux": "combloux/sommet",
  "jaillet": "jaillet/sommet",
};
const UA = "Mozilla/5.0 (compatible; megeveparcoeur.fr)";

module.exports = async function handler(req, res) {
  const path = CAMS[String(req.query.c || "")];
  if (!path) return res.status(404).json({ erreur: "webcam inconnue" });
  try {
    const page = await fetch("https://www.skaping.com/" + path, { headers: { "User-Agent": UA } });
    if (!page.ok) throw new Error("skaping " + page.status);
    const html = await page.text();
    const m = html.match(/<meta[^>]+property=["']og:image["'][^>]*content=["']([^"']+)["']/i)
           || html.match(/<meta[^>]+content=["']([^"']+)["'][^>]*property=["']og:image["']/i);
    if (!m) throw new Error("image introuvable");
    let src = new URL(m[1].replace(/&amp;/g, "&"));
    const at = String(req.query.at || "");
    if (at) {
      const a = at.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/);
      if (!a) return res.status(400).json({ erreur: "at attendu : AAAA-MM-JJTHH:MM" });
      if (!/\/\d{4}\/\d{2}\/\d{2}\/large\/\d{2}-\d{2}\.jpg$/.test(src.pathname)) throw new Error("format d'archive inattendu");
      const base = Date.UTC(+a[1], +a[2] - 1, +a[3], +a[4], +a[5]);
      let trouve = null;
      for (const off of [0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 7, -7, 8, -8, 9, -9, 10, -10, 11, -11, 12, -12, 13, -13, 14, -14, 15, -15]) {
        const d = new Date(base + off * 60000), z = (n) => String(n).padStart(2, "0");
        const u = new URL(src);
        u.pathname = src.pathname.replace(/\/\d{4}\/\d{2}\/\d{2}\/large\/\d{2}-\d{2}\.jpg$/,
          `/${d.getUTCFullYear()}/${z(d.getUTCMonth() + 1)}/${z(d.getUTCDate())}/large/${z(d.getUTCHours())}-${z(d.getUTCMinutes())}.jpg`);
        const h = await fetch(u, { method: "HEAD", headers: { "User-Agent": UA } });
        if (h.ok) { trouve = u; break; }
      }
      if (!trouve) return res.status(404).json({ erreur: "pas d'image archivée à ± 15 min de " + at });
      src = trouve;
    }
    if (src.protocol !== "https:" || !/(^|\.)skaping\.com$|\.cloud\.ovh\.net$/.test(src.hostname)) throw new Error("adresse d'image inattendue");
    const img = await fetch(src, { headers: { "User-Agent": UA } });
    if (!img.ok) throw new Error("image " + img.status);
    const buf = Buffer.from(await img.arrayBuffer());
    const t = src.pathname.match(/(\d{4})\/(\d{2})\/(\d{2})\/[^/]+\/(\d{2})-(\d{2})/);
    if (t) res.setHeader("X-Shot", `${t[1]}-${t[2]}-${t[3]}T${t[4]}:${t[5]}`);
    res.setHeader("Content-Type", img.headers.get("content-type") || "image/jpeg");
    res.setHeader("Cache-Control", "public, s-maxage=600, stale-while-revalidate=1200");
    res.status(200).send(buf);
  } catch (e) {
    res.setHeader("Cache-Control", "no-store");
    res.status(502).json({ erreur: String(e.message || e) });
  }
};
