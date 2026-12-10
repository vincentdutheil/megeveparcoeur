// Liens courts des QR codes imprimés (autocollants…) : compte le scan puis redirige.
//   /ig  (vercel.json → /api/go?to=ig)  → profil Instagram @megeveparcoeur
// Pour changer la destination d'un autocollant déjà imprimé, il suffit de modifier DEST ci-dessous.
// Comptage : mêmes clés Redis que /api/compteur (total « cpt:qr » + détail du jour), sans donnée personnelle.
const DEST = {
  ig: "https://www.instagram.com/megeveparcoeur/",
};
const RURL = process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL;
const RTOK = process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN;
const dayOf = t => new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Paris" }).format(t);

async function count() {
  if (!RURL || !RTOK) return;
  const d = dayOf(new Date());
  const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), 1500); // la redirection ne doit jamais attendre
  try {
    await fetch(RURL.replace(/\/$/, "") + "/pipeline", {
      method: "POST", signal: ctl.signal,
      headers: { Authorization: "Bearer " + RTOK, "Content-Type": "application/json" },
      body: JSON.stringify([["INCR", "cpt:qr"], ["HINCRBY", "cpt:j:" + d, "qr", 1], ["EXPIRE", "cpt:j:" + d, 400 * 86400]]),
    });
  } catch (e) { /* tant pis pour ce scan */ } finally { clearTimeout(t); }
}

module.exports = async (req, res) => {
  const u = new URL(req.url, "http://x");
  const to = DEST[u.searchParams.get("to")] || "https://www.megeveparcoeur.fr/";
  const ua = String(req.headers["user-agent"] || "");
  if (req.method === "GET" && !/bot|crawl|spider|slurp|preview|lighthouse|headless|facebookexternalhit/i.test(ua)) await count();
  res.statusCode = 302;
  res.setHeader("Location", to);
  res.setHeader("Cache-Control", "no-store");
  res.end();
};
