// Bouton « Partager ce tableau en Reel » (page Neige /neige/), visible par tous les visiteurs (Vincent, 20/12/2026) :
// ils peuvent « Partager… » ou « Télécharger » la vidéo. La publication directe sur @megeveparcoeur n'est proposée
// qu'à l'admin (clé GitHub enregistrée par /admin/, « mpc_tok », ou page ouverte une fois avec ?reel).
// 1. Le Reel (1080×1920, 15 s, 30 i/s) est fabriqué dans le navigateur : vidéo de fond filmée à Megève
//    (/videos/reel-neige-fond.mp4 : montage 1080×1920 de 5 plans filmés par Vincent — sapins, panneau des pistes, chalet, forêt, ski dans la poudreuse ; à défaut, neige dessinée qui tombe sur les sapins),
//    le classement « La neige cette semaine » (données /api/neige) qui apparaît station par station,
//    La vidéo de fond est lue en temps réel (requestVideoFrameCallback) pendant l'encodage : ~15-30 s au lieu
//    de plusieurs minutes avec une recherche image par image (gardée en secours si le navigateur ne sait pas faire).
//    Musique : la chanson d'Akhilleus « Megève c'est le rêve » (extrait déjà encodé en AAC : /sons/reel-neige.aac).
//    Encodage H.264 avec WebCodecs + mp4-muxer (MP4 « faststart », comme le demande Instagram).
// 2. « Publier sur Instagram » : la vidéo, sa couverture et instagram/reels/<clé>.json (légende, 8 comptes
//    identifiés, lieu Megève) sont envoyés dans le dépôt avec la clé GitHub de l'admin ; une fois le site
//    redéployé, /api/reel?key=<clé> publie le Reel sur @megeveparcoeur (comme les reels webcams).
// Autres choix : « Partager… » (feuille de partage du téléphone) ou « Télécharger ».
(function () {
  if (!/\/neige\//.test(location.pathname) || document.documentElement.lang === "en") return;
  const get = k => { try { return localStorage.getItem(k); } catch (_) { return null; } };
  const put = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (_) {} };
  // Le bouton s'affiche si la clé de l'admin est enregistrée dans ce navigateur, ou si la page a été ouverte
  // une fois avec ?reel (utile dans l'appli installée, qui n'a pas forcément la clé) : il reste ensuite affiché.
  let TOK = get("mpc_tok");
  if (/[?&]reel\b/.test(location.search) || TOK) put("mpc_reel_btn", "1");
  const ADMIN = !!(TOK || get("mpc_reel_btn"));

  const OWNER = "vincentdutheil", REPO = "megeveparcoeur", BRANCH = "main", SITE = "https://www.megeveparcoeur.fr";
  const HOME = ["Megève", "Combloux", "Praz-sur-Arly", "Saint-Gervais"];
  const TAGS = ["megeveparcoeur", "megeve_officiel", "skimegeve", "megeve_afterski", "lepalaismegeve", "comblouxtourisme", "esfcombloux", "comblouxparcoeur"];
  const LOCATION = "24274852196"; // Megève (instagram/lieu-megeve.json)
  const W = 1080, H = 1920, FPS = 30, DUR = 15, NF = FPS * DUR;

  // ------------------------------------------------------------------ interface
  const css = `
.rn-btn{display:flex;align-items:center;gap:14px;width:100%;max-width:760px;margin:0 0 18px;padding:14px 18px;border:0;border-radius:18px;cursor:pointer;text-align:left;color:#fff;font-family:var(--body);
  background:linear-gradient(45deg,#f09433,#e6683c 25%,#dc2743 50%,#cc2366 75%,#bc1888);box-shadow:0 12px 28px rgba(188,24,136,.35);transition:transform .15s,box-shadow .15s,filter .15s}
.rn-btn:hover{transform:translateY(-2px);box-shadow:0 16px 34px rgba(188,24,136,.45);filter:brightness(1.06)}
.rn-btn:active{transform:translateY(0)}
.rn-btn .ic{flex:0 0 auto;display:grid;place-items:center;width:48px;height:48px;border-radius:14px;background:rgba(255,255,255,.22);font-size:1.6rem;line-height:1}
.rn-btn .tx{flex:1;min-width:0}.rn-btn b{display:block;font-weight:800;font-size:1.08rem;line-height:1.2}
.rn-btn small{display:block;font-weight:600;font-size:.85rem;opacity:.92;margin-top:2px}
.rn-btn .go{flex:0 0 auto;background:#fff;color:#cc2366;font-weight:800;font-size:.9rem;border-radius:999px;padding:9px 14px;white-space:nowrap}
@media(max-width:560px){.rn-btn{padding:12px 12px;gap:10px}.rn-btn .ic{width:42px;height:42px;font-size:1.35rem}.rn-btn b{font-size:1rem}.rn-btn .go{padding:8px 11px;font-size:.82rem}}
.rn-dlg{border:0;border-radius:24px;padding:0;width:min(460px,94vw);max-height:94vh;background:var(--card);color:var(--ink);box-shadow:0 30px 80px rgba(0,0,0,.45)}
.rn-dlg::backdrop{background:rgba(5,12,24,.7)}
.rn-in{padding:16px 16px 18px;display:flex;flex-direction:column;gap:10px}
.rn-hd{display:flex;justify-content:space-between;align-items:center;gap:10px}.rn-hd b{font-family:var(--display);font-size:1.25rem;font-weight:600}
.rn-x{border:0;background:transparent;color:var(--ink);font-size:1.6rem;line-height:1;cursor:pointer;padding:4px 8px}
.rn-pv{display:flex;justify-content:center;background:#0a1424;border-radius:16px;overflow:hidden}
.rn-pv canvas,.rn-pv video{display:block;height:46vh;max-height:520px;width:auto;max-width:100%;aspect-ratio:9/16}
.rn-st{margin:0;font-weight:800;font-size:.9rem;text-align:center}.rn-st.err{color:var(--heart)}
.rn-bar{height:6px;border-radius:6px;background:var(--wool);overflow:hidden}.rn-bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#dc2743,#bc1888)}
.rn-capw{display:flex;flex-direction:column;gap:6px}.rn-caph{display:flex;justify-content:space-between;align-items:center;gap:8px;font-weight:800;font-size:.85rem}
.rn-cp{border:1.5px solid var(--line);background:transparent;color:var(--ink);font:800 .8rem var(--body);border-radius:999px;padding:6px 12px;cursor:pointer;white-space:nowrap}
.rn-cap{width:100%;min-height:110px;font:500 .85rem/1.4 var(--body);border:1.5px solid var(--line);border-radius:12px;padding:9px;background:transparent;color:var(--ink);resize:vertical}
.rn-meta{margin:0;color:var(--muted);font-size:.78rem;line-height:1.4}
.rn-act{display:flex;gap:8px;flex-wrap:wrap}.rn-act button{flex:1 1 130px;font:800 .9rem var(--body);border-radius:999px;padding:11px 12px;cursor:pointer}
.rn-act .pri{border:0;color:#fff;background:linear-gradient(45deg,#f09433,#dc2743 50%,#bc1888)}
.rn-act .sec{border:1.5px solid var(--line);background:transparent;color:var(--ink)}
.rn-act .go{flex-basis:100%;border:0;background:transparent;color:var(--muted);font-weight:700;font-size:.82rem;padding:6px;text-decoration:underline;text-underline-offset:3px}
.rn-act button:disabled{opacity:.45;cursor:default}
@media(max-width:560px){.rn-pv canvas,.rn-pv video{height:38vh}}`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);

  const btn = document.createElement("button");
  btn.type = "button"; btn.className = "rn-btn"; btn.innerHTML = '<span class="ic" aria-hidden="true">🎬</span><span class="tx"><b>Partager ce tableau en Reel</b><small>Vidéo de 15 s avec musique, prête pour Instagram</small></span><span class="go">Créer ▶</span>';
  const place = () => { const cl = document.getElementById("classement"); if (!cl || cl.hidden || btn.isConnected) return !!btn.isConnected; const tb = cl.querySelector(".cls-t"); if (!tb) return false; cl.insertBefore(btn, tb); return true; };
  // Le classement est réécrit à chaque mise à jour (toutes les 30 min, /assets/neige.js) : on garde l'observateur
  // pour remettre le bouton à chaque fois (sinon il disparaît dans l'appli restée ouverte).
  place(); { const cl = document.getElementById("classement"); if (cl) new MutationObserver(() => place()).observe(cl, { attributes: true, childList: true }); }

  const dlg = document.createElement("dialog"); dlg.className = "rn-dlg"; dlg.setAttribute("aria-label", "Reel La neige cette semaine");
  dlg.innerHTML = `<div class="rn-in">
    <div class="rn-hd"><b>Reel « La neige cette semaine »</b><button type="button" class="rn-x" aria-label="Fermer">×</button></div>
    <div class="rn-pv"></div>
    <div class="rn-bar"><i></i></div>
    <p class="rn-st" aria-live="polite"></p>
    <div class="rn-capw" hidden><div class="rn-caph"><span>✍️ Légende (modifiable)</span><button type="button" class="rn-cp">📋 Copier la légende</button></div>
    <textarea class="rn-cap" aria-label="Légende du Reel"></textarea></div>
    <p class="rn-meta">🎵 Megève c'est le rêve – Akhilleus · 📍 Megève${ADMIN ? "<br>Identifiés : " + TAGS.map(t => "@" + t).join(" ") : "<br>Pensez à identifier @megeveparcoeur 😉"}</p>
    <div class="rn-act"><button type="button" class="pri sh" hidden disabled>Partager…</button><button type="button" class="sec dl" disabled>Télécharger</button><button type="button" class="go" disabled>ou publier directement sur @megeveparcoeur</button></div>
  </div>`;
  document.body.appendChild(dlg);
  const q = s => dlg.querySelector(s), pv = q(".rn-pv"), bar = q(".rn-bar i"), stx = q(".rn-st"), cap = q(".rn-cap"), capw = q(".rn-capw"), bCp = q(".rn-cp");
  const bGo = q(".go"), bSh = q(".sh"), bDl = q(".dl");
  if (!ADMIN) bGo.hidden = true; // publication directe : admin seulement
  const status = (t, err) => { stx.textContent = t; stx.className = "rn-st" + (err ? " err" : ""); };
  const prog = f => { bar.style.width = Math.round(f * 100) + "%"; };
  let made = null, busy = false; // made = { mp4: Blob, cover: Blob, key, data }

  q(".rn-x").onclick = () => dlg.close();
  dlg.addEventListener("cancel", e => { if (busy) e.preventDefault(); });
  btn.onclick = () => {
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
    const pending = get("mpc_reel_neige");
    if (pending && !made) { status("Une publication était en cours (" + pending + ") : reprise…"); publishStep(pending); return; }
    if (!made && !busy) build();
  };

  // ------------------------------------------------------------------ outils
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const pad = n => String(n).padStart(2, "0");
  const dd = s => new Date(s + "T12:00:00");
  const dLong = s => dd(s).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
  const jour = s => dd(s).toLocaleDateString("fr-FR", { weekday: "long" });
  const ease = t => t <= 0 ? 0 : t >= 1 ? 1 : 1 - Math.pow(1 - t, 3);
  const FR = (w, s) => `${w} ${s}px Fraunces, Georgia, serif`;
  const NU = (w, s) => `${w} ${s}px "Nunito Sans", system-ui, -apple-system, "Segoe UI", sans-serif`;
  function rr(x, X, Y, w, h, r) { x.beginPath(); if (x.roundRect) x.roundRect(X, Y, w, h, r); else x.rect(X, Y, w, h); }
  function fitText(x, t, maxW, font, size) { let s = size; x.font = font(s); while (s > 14 && x.measureText(t).width > maxW) { s -= 1; x.font = font(s); } }
  function rand(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
  function loadScript(src) { return new Promise(ok => { if (typeof Mp4Muxer !== "undefined") return ok(); const e = document.createElement("script"); e.src = src; e.onload = e.onerror = () => ok(); document.head.appendChild(e); }); }
  function loadImg(src) { return new Promise(ok => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = src; }); }

  // ------------------------------------------------------------------ décor : sapins enneigés (dessiné une fois)
  function drawFir(x, cx, base, h, col, rnd) {
    const w = h * 0.52, tiers = 5, th = h / (tiers + 0.6);
    x.fillStyle = "#3a2a22"; x.fillRect(cx - h * 0.03, base - th * 0.6, h * 0.06, th * 0.6);
    for (let k = 0; k < tiers; k++) {
      const top = base - h + k * th * 0.82, bot = top + th * 1.35, half = (w / 2) * (0.35 + 0.65 * (k + 1) / tiers);
      x.fillStyle = col; x.beginPath(); x.moveTo(cx, top); x.lineTo(cx + half, bot); x.lineTo(cx - half, bot); x.closePath(); x.fill();
      // neige posée sur l'étage : une calotte en haut et un liseré festonné sur le bord inférieur
      x.fillStyle = "rgba(240,246,255,.96)";
      const ch = (bot - top) * 0.28, chw = half * 0.28;
      x.beginPath(); x.moveTo(cx, top); x.lineTo(cx + chw, top + ch); x.quadraticCurveTo(cx, top + ch * 0.7, cx - chw, top + ch); x.closePath(); x.fill();
      x.beginPath(); x.moveTo(cx - half, bot); x.lineTo(cx + half, bot);
      const n = 4 + Math.floor(rnd() * 3), bh = th * 0.13;
      for (let i = n; i > 0; i--) { const x1 = cx - half + (2 * half) * (i - 1) / n, xm = (x1 + cx - half + (2 * half) * i / n) / 2; x.quadraticCurveTo(xm, bot - bh * (1.6 + rnd()), x1, bot - bh * 0.4); }
      x.closePath(); x.fill();
    }
  }
  function scene() {
    const c = document.createElement("canvas"); c.width = W; c.height = H; const x = c.getContext("2d");
    const g = x.createLinearGradient(0, 0, 0, H); g.addColorStop(0, "#081326"); g.addColorStop(0.55, "#132a52"); g.addColorStop(1, "#28497d");
    x.fillStyle = g; x.fillRect(0, 0, W, H);
    const r = rand(7);
    x.fillStyle = "#fff"; for (let i = 0; i < 90; i++) { x.globalAlpha = 0.15 + r() * 0.45; x.beginPath(); x.arc(r() * W, r() * 900, 0.6 + r() * 1.4, 0, 6.283); x.fill(); }
    x.globalAlpha = 1;
    // montagnes enneigées au loin
    x.fillStyle = "#c9d8ee"; x.beginPath(); x.moveTo(0, 1500);
    [[90, 1420], [220, 1460], [380, 1350], [470, 1400], [600, 1300], [700, 1370], [820, 1330], [960, 1410], [1080, 1380]].forEach(([a, b]) => x.lineTo(a, b));
    x.lineTo(1080, 1600); x.lineTo(0, 1600); x.closePath(); x.fill();
    x.fillStyle = "#8fa6c8"; x.beginPath(); x.moveTo(0, 1560); x.quadraticCurveTo(300, 1470, 560, 1540); x.quadraticCurveTo(820, 1600, 1080, 1520); x.lineTo(1080, 1650); x.lineTo(0, 1650); x.fill();
    // trois rangées de sapins (lointaine → proche)
    const rows = [
      { y: 1660, h: [150, 230], col: "#2b5652", n: 14 },
      { y: 1790, h: [230, 330], col: "#1f473d", n: 10 },
      { y: 1970, h: [380, 520], col: "#163a30", n: 7 },
    ];
    rows.forEach((L, li) => {
      // sol enneigé de la rangée
      x.fillStyle = li === 0 ? "#dfe9f7" : li === 1 ? "#edf3fb" : "#f7faff";
      x.beginPath(); x.moveTo(0, L.y - 30); x.quadraticCurveTo(W / 2, L.y - 70 + li * 10, W, L.y - 30); x.lineTo(W, H); x.lineTo(0, H); x.fill();
      for (let i = 0; i < L.n; i++) {
        let cx = (i + 0.2 + r() * 0.6) * (W / L.n);
        if (li === 2) cx = [-40, 120, 260, 820, 960, 1110, 560][i];
        drawFir(x, cx, L.y + r() * 30, L.h[0] + r() * (L.h[1] - L.h[0]), L.col, r);
      }
    });
    // voile sombre derrière le tableau pour la lisibilité
    const v = x.createLinearGradient(0, 0, 0, H); v.addColorStop(0, "rgba(6,14,30,.35)"); v.addColorStop(0.75, "rgba(6,14,30,.25)"); v.addColorStop(0.85, "rgba(6,14,30,0)");
    x.fillStyle = v; x.fillRect(0, 0, W, H);
    return c;
  }
  // vidéo de fond : chargée en entier (blob) pour pouvoir avancer image par image de façon fiable
  async function loadVideo(src) {
    try {
      const r = await fetch(src); if (!r.ok) return null;
      const v = document.createElement("video"); v.muted = true; v.defaultMuted = true; v.playsInline = true; v.preload = "auto";
      v.setAttribute("muted", ""); v.setAttribute("playsinline", ""); v.setAttribute("aria-hidden", "true");
      v.style.cssText = "position:fixed;left:0;bottom:0;width:2px;height:2px;opacity:.01;pointer-events:none;z-index:-1";
      document.body.appendChild(v);
      v.src = URL.createObjectURL(await r.blob());
      await new Promise((ok, ko) => { v.onloadeddata = ok; v.onerror = ko; setTimeout(ko, 15000); });
      return v;
    } catch (_) { return null; }
  }
  function seek(v, t) {
    return new Promise(ok => {
      const tt = Math.min(t, Math.max(0, v.duration - 0.05));
      if (Math.abs(v.currentTime - tt) < 1e-3 && v.readyState >= 2) return ok();
      let done = false; const fin = () => { if (!done) { done = true; ok(); } };
      v.addEventListener("seeked", () => (v.requestVideoFrameCallback ? v.requestVideoFrameCallback(fin) : fin()), { once: true });
      setTimeout(fin, 1500); v.currentTime = tt;
    });
  }
  // Lecture en temps réel : à chaque image affichée par la vidéo, on encode toutes les images du Reel
  // jusqu'à cet instant. Si l'encodeur prend du retard, la vidéo est mise en pause le temps qu'il rattrape.
  function playCapture(v, one, enc) {
    return new Promise((ok, ko) => {
      let f = 0, done = false, busy = false, last = Date.now();
      const stop = () => { done = true; clearInterval(dog); v.pause(); };
      const fin = async () => { if (done) return; stop(); try { while (f < NF) await one(f++); ok(); } catch (e) { ko(e); } };
      const dog = setInterval(() => { if (!done && !busy && Date.now() - last > 4000) fin(); }, 1000); // vidéo bloquée : on finit avec la dernière image
      const step = async (now, meta) => {
        if (done) return;
        last = Date.now(); busy = true;
        try {
          while (f < NF && f / FPS <= meta.mediaTime + 0.5 / FPS) await one(f++);
          if (enc.encodeQueueSize > 6) { v.pause(); while (enc.encodeQueueSize > 2) await sleep(5); }
          busy = false;
          if (f >= NF || v.ended) return fin();
          last = Date.now();
          v.requestVideoFrameCallback(step);
          if (v.paused) await v.play();
        } catch (e) { stop(); ko(e); }
      };
      v.addEventListener("ended", () => { if (!busy) fin(); }, { once: true });
      v.currentTime = 0;
      v.requestVideoFrameCallback(step);
      v.play().catch(() => { stop(); // lecture refusée : retour à la méthode image par image
        (async () => { try { for (; f < NF; f++) { await seek(v, f / FPS); await one(f); while (enc.encodeQueueSize > 3) await sleep(5); } ok(); } catch (e) { ko(e); } })(); });
    });
  }
  function drawVideo(x, v) {
    const vw = v.videoWidth, vh = v.videoHeight, k = Math.max(W / vw, H / vh), dw = vw * k, dh = vh * k;
    x.drawImage(v, (W - dw) / 2, (H - dh) / 2, dw, dh);
    // voile sombre pour la lisibilité du tableau (plus léger tout en bas pour laisser voir la vidéo)
    const g = x.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, "rgba(6,14,30,.42)"); g.addColorStop(0.16, "rgba(6,14,30,.3)"); g.addColorStop(0.3, "rgba(6,14,30,.12)"); g.addColorStop(1, "rgba(6,14,30,0)");
    x.fillStyle = g; x.fillRect(0, 0, W, H);
  }
  function flakes() {
    const r = rand(42), L = [];
    for (let i = 0; i < 260; i++) { const z = r(); L.push({ x: r() * W, y: r() * H, z, r: 1.2 + z * z * 6, s: 40 + z * 170, a: 0.35 + z * 0.6, ph: r() * 6.283, sw: 10 + r() * 30 }); }
    return L;
  }
  function snow(x, L, t, front) {
    x.fillStyle = "#fff";
    for (const f of L) {
      if ((f.z > 0.78) !== front) continue;
      const y = (f.y + f.s * t) % (H + 40) - 20, X = (f.x + Math.sin(f.ph + t * 1.3) * f.sw + t * 12 * f.z + W) % W;
      x.globalAlpha = f.a * (front ? 0.85 : 1); x.beginPath(); x.arc(X, y, f.r, 0, 6.283); x.fill();
    }
    x.globalAlpha = 1;
  }

  // ------------------------------------------------------------------ une image du Reel à l'instant t
  function frame(x, t, A) {
    const { bg, fl, logo, data, vid } = A, S = data.stations.slice().sort((a, b) => b.prevu - a.prevu).slice(0, 13), n = S.length;
    if (vid) drawVideo(x, vid); else { x.drawImage(bg, 0, 0); snow(x, fl, t, false); }
    // en-tête
    const a0 = ease((t - 0.15) / 0.8);
    x.globalAlpha = a0; x.textBaseline = "alphabetic";
    if (vid) { x.shadowColor = "rgba(0,0,0,.6)"; x.shadowBlur = 18; x.shadowOffsetY = 2; }
    x.font = FR(500, 34); const bt = "Megève par cœur", bw = x.measureText(bt).width, L = 70, bx = 540 - (L + 16 + bw) / 2;
    if (logo) x.drawImage(logo, bx, 150, L, L);
    x.fillStyle = "#fbf3e6"; x.textBaseline = "middle"; x.fillText(bt, bx + L + 16, 150 + L / 2); x.textBaseline = "alphabetic";
    x.fillStyle = "#fff"; x.textAlign = "center"; x.font = FR(600, 80); x.fillText("La neige cette semaine", 540, 318 + (1 - a0) * 20);
    x.fillStyle = "#bcd3f2"; x.font = NU(700, 32); x.fillText(`du ${dLong(data.du)} au ${dLong(data.au)} · station par station`, 540, 372);
    x.font = NU(800, 22); x.fillStyle = "#e6eefb";
    x.fillText("AU SOL", 70 + 940 - 190 - 12 - 95 - 14, 438); x.fillText("PRÉVU 7 J", 70 + 940 - 95 - 14, 438);
    x.textAlign = "left"; x.globalAlpha = 1; x.shadowColor = "transparent"; x.shadowBlur = 0; x.shadowOffsetY = 0;
    // lignes : de la dernière à la première (suspense)
    const RH = 62, GAP = 9, Y0 = 458, start = 1.1, step = 0.3;
    S.forEach((s, i) => {
      const t0 = start + (n - 1 - i) * step, p = ease((t - t0) / 0.4);
      if (p <= 0) return;
      const home = HOME.includes(s.nom), Y = Y0 + i * (RH + GAP), X = 70 + (1 - p) * 120, w = 940;
      x.globalAlpha = p;
      x.shadowColor = "rgba(0,0,0,.28)"; x.shadowBlur = 16; x.shadowOffsetY = 6;
      x.fillStyle = home ? "#c8323d" : "rgba(255,255,255,.96)"; rr(x, X, Y, w, RH, 16); x.fill();
      x.shadowColor = "transparent"; x.shadowBlur = 0; x.shadowOffsetY = 0;
      const bW = 190, bP = X + w - 12 - bW, bS = bP - 14 - bW;
      x.fillStyle = home ? "rgba(255,255,255,.22)" : "#eef2f8"; rr(x, bS, Y + 8, bW, RH - 16, 12); x.fill();
      x.fillStyle = home ? "#fff" : "#1f4f9a"; rr(x, bP, Y + 8, bW, RH - 16, 12); x.fill();
      x.textBaseline = "middle";
      x.fillStyle = home ? "rgba(255,255,255,.7)" : "rgba(12,26,52,.5)"; x.font = NU(700, 32); const k = (i + 1) + ".";
      x.fillText(k, X + 22, Y + RH / 2 + 1); const kw = x.measureText(k + " ").width;
      x.fillStyle = home ? "#fff" : "#0c1a34"; fitText(x, s.nom, bS - (X + 22 + kw) - 14, z => NU(800, z), 33); x.fillText(s.nom, X + 22 + kw, Y + RH / 2 + 1);
      x.textAlign = "center"; x.font = NU(800, 32);
      x.fillStyle = home ? "#fff" : "#55657e"; x.fillText(`${s.solTxt}`, bS + bW / 2, Y + RH / 2 + 1);
      const cnt = Math.round(s.prevu * ease((t - t0) / 0.9));
      x.fillStyle = home ? "#c8323d" : "#fff"; x.fillText(`+${cnt} cm`, bP + bW / 2, Y + RH / 2 + 1);
      x.textAlign = "left"; x.textBaseline = "alphabetic"; x.globalAlpha = 1;
    });
    // pied
    const yb = Y0 + n * (RH + GAP) + 26, a1 = ease((t - (start + n * step + 0.3)) / 0.6);
    x.globalAlpha = a1; x.textAlign = "center";
    x.fillStyle = "rgba(8,19,38,.78)"; rr(x, 90, yb - 22, 900, 108, 24); x.fill();
    x.fillStyle = "#e6eefb"; x.font = NU(700, 25); x.fillText("En rouge, nos villages · au sol : bas–haut · prévisions Open-Meteo", 540, yb + 10);
    x.fillStyle = "#fff"; x.font = NU(800, 40); x.fillText("megeveparcoeur.fr/neige", 540, yb + 62);
    x.textAlign = "left"; x.globalAlpha = 1;
    if (!vid) snow(x, fl, t, true);
  }

  // ------------------------------------------------------------------ musique (AAC déjà encodé, découpé en trames ADTS)
  async function music(src) {
    const r = await fetch(src); if (!r.ok) throw new Error("musique " + r.status);
    const b = new Uint8Array(await r.arrayBuffer()), out = []; let i = 0, cfg = null;
    const RATES = [96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350];
    while (i + 7 <= b.length) {
      if (b[i] !== 0xff || (b[i + 1] & 0xf6) !== 0xf0) { i++; continue; }
      const prot = b[i + 1] & 1, obj = ((b[i + 2] >> 6) & 3) + 1, fi = (b[i + 2] >> 2) & 15, ch = ((b[i + 2] & 1) << 2) | (b[i + 3] >> 6);
      const len = ((b[i + 3] & 3) << 11) | (b[i + 4] << 3) | (b[i + 5] >> 5), hl = prot ? 7 : 9;
      if (len < hl || i + len > b.length) break;
      if (!cfg) cfg = { sampleRate: RATES[fi], numberOfChannels: ch, asc: new Uint8Array([(obj << 3) | (fi >> 1), ((fi & 1) << 7) | (ch << 3)]) };
      out.push(b.slice(i + hl, i + len)); i += len;
    }
    if (!cfg || !out.length) throw new Error("musique illisible");
    return { ...cfg, frames: out };
  }

  // ------------------------------------------------------------------ fabrication du MP4
  async function pickCodec() {
    if (typeof VideoEncoder === "undefined") return null;
    for (const codec of ["avc1.640028", "avc1.4d0028", "avc1.42003e", "avc1.420034"]) {
      const c = { codec, width: W, height: H, bitrate: 7_000_000, framerate: FPS, avc: { format: "avc" } };
      try { if ((await VideoEncoder.isConfigSupported(c)).supported) return c; } catch (_) {}
    }
    return null;
  }
  async function build() {
    busy = true; made = null; bGo.disabled = bSh.disabled = bDl.disabled = true; capw.hidden = true; prog(0);
    try {
      status("Chargement des données…");
      const [data, logo, mus, vcfg, , , vid] = await Promise.all([
        fetch("/api/neige").then(r => r.json()), loadImg("/img/logo-rond.png"), music("/sons/reel-neige.aac"), pickCodec(), loadScript("/assets/mp4-muxer.min.js"),
        document.fonts ? Promise.all([document.fonts.load(FR(600, 80)), document.fonts.load(FR(500, 34)), document.fonts.load(NU(800, 32)), document.fonts.load(NU(700, 32))]) : null,
        loadVideo("/videos/reel-neige-fond.mp4?v=2"),
      ]);
      if (!data || !data.stations) throw new Error("prévisions indisponibles");
      cap.value = caption(data); capw.hidden = false; // la légende est prête tout de suite, pendant que la vidéo se fabrique
      if (!vcfg || typeof Mp4Muxer === "undefined") throw Object.assign(new Error("codec"), { msg: "Ce navigateur ne sait pas fabriquer de vidéo MP4. Ouvrez la page dans Chrome (Android) ou Safari récent." });
      // sans la vidéo de fond (fichier introuvable), on revient au décor dessiné
      const A = { bg: vid ? null : scene(), fl: flakes(), logo, data, vid };
      const c = document.createElement("canvas"); c.width = W; c.height = H; const x = c.getContext("2d");
      pv.innerHTML = ""; pv.appendChild(c);
      const muxer = new Mp4Muxer.Muxer({
        target: new Mp4Muxer.ArrayBufferTarget(), fastStart: "in-memory", firstTimestampBehavior: "offset",
        video: { codec: "avc", width: W, height: H, frameRate: FPS },
        audio: { codec: "aac", numberOfChannels: mus.numberOfChannels, sampleRate: mus.sampleRate },
      });
      let encErr = null;
      const enc = new VideoEncoder({ output: (ch, meta) => muxer.addVideoChunk(ch, meta), error: e => { encErr = e; } });
      enc.configure(vcfg);
      let cover = null;
      const one = async f => { // dessine et encode l'image n° f (la vidéo de fond doit déjà être au bon endroit)
        if (encErr) throw encErr;
        const t = f / FPS; frame(x, t, A);
        const vf = new VideoFrame(c, { timestamp: Math.round(f * 1e6 / FPS), duration: Math.round(1e6 / FPS) });
        enc.encode(vf, { keyFrame: f % (FPS * 2) === 0 }); vf.close();
        if (f === FPS * 12) cover = await new Promise(ok => c.toBlob(ok, "image/jpeg", 0.9));
        if (f % 5 === 0) { prog(f / NF); status(`Fabrication du Reel… ${Math.round(f / NF * 100)} %`); }
      };
      if (vid && vid.requestVideoFrameCallback) await playCapture(vid, one, enc);
      else for (let f = 0; f < NF; f++) {
        if (vid) await seek(vid, f / FPS);
        await one(f);
        while (enc.encodeQueueSize > 3) await sleep(5);
        if (f % 10 === 0) await sleep(0);
      }
      if (vid) { vid.pause(); vid.remove(); }
      await enc.flush(); enc.close();
      if (encErr) throw encErr;
      // musique : trames AAC de 1024 échantillons, jusqu'à la fin de la vidéo
      const fd = 1024 / mus.sampleRate;
      const meta = { decoderConfig: { codec: "mp4a.40.2", numberOfChannels: mus.numberOfChannels, sampleRate: mus.sampleRate, description: mus.asc } };
      for (let k = 0; k < mus.frames.length && k * fd < DUR; k++)
        muxer.addAudioChunkRaw(mus.frames[k], "key", Math.round(k * fd * 1e6), Math.round(fd * 1e6), k === 0 ? meta : undefined);
      muxer.finalize();
      const mp4 = new Blob([muxer.target.buffer], { type: "video/mp4" });
      const now = new Date(), day = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
      const key = `neige-${day}-${pad(now.getHours())}${pad(now.getMinutes())}`;
      made = { mp4, cover, key, data };
      pv.innerHTML = ""; const v = document.createElement("video");
      v.src = URL.createObjectURL(mp4); if (cover) v.poster = URL.createObjectURL(cover); v.controls = true; v.playsInline = true; v.loop = true; pv.appendChild(v);
      prog(1);
      status(`Reel prêt (${(mp4.size / 1e6).toFixed(1)} Mo) : partagez-le ou téléchargez-le.`);
      bGo.disabled = bDl.disabled = false;
      let canSh = false;
      try { const fl = new File([mp4], key + ".mp4", { type: "video/mp4" }); canSh = !!(navigator.canShare && navigator.canShare({ files: [fl] })); } catch (_) {}
      bSh.hidden = !canSh; bSh.disabled = !canSh;
      bDl.className = (canSh ? "sec" : "pri") + " dl"; // sans feuille de partage (ordinateur), Télécharger devient le bouton principal
    } catch (e) {
      status(e.msg || "Le Reel n'a pas pu être fabriqué : " + (e.message || e), true);
    } finally { busy = false; }
  }

  // ------------------------------------------------------------------ légende
  function caption(d) {
    const V = HOME.map(n => d.stations.find(s => s.nom === n)).filter(Boolean).sort((a, b) => b.prevu - a.prevu);
    const any = V.some(s => s.prevu > 0), L = ["❄️ La neige cette semaine, station par station", ""];
    if (any) {
      V.forEach(s => L.push(`• ${s.nom} : +${s.prevu} cm attendus d'ici le ${dLong(d.au)} (${s.solTxt} au sol)`));
      const m = d.stations.find(s => s.nom === "Megève"), best = m && m.jours && m.jours.slice().sort((a, b) => b.neige - a.neige)[0];
      if (best && best.neige >= 2) L.push("", `Le plus gros des chutes à Megève : ${jour(best.date)} (environ ${Math.round(best.neige)} cm).`);
      L.push("Ce sont des prévisions : elles peuvent encore évoluer.", "", "Vous montez quand ? ⛷️");
    } else {
      V.forEach(s => L.push(`• ${s.nom} : ${s.solTxt} au sol`));
      L.push("", `Pas de nouvelle neige annoncée d'ici le ${dLong(d.au)}… on croise les doigts pour la suite ! 🤞`, "", "Et vous, vous montez quand ? ⛷️");
    }
    L.push("", "🎵 Megève c'est le rêve – Akhilleus", ADMIN ? "👉 Le classement mis à jour en continu sur megeveparcoeur.fr/neige (lien en bio)" : "👉 Le classement mis à jour en continu sur megeveparcoeur.fr/neige · via @megeveparcoeur",
      "📍 Megève · Combloux · Demi-Quartier · Praz-sur-Arly · Saint-Gervais · Saint-Nicolas-de-Véroce", "", "#megeve #combloux #prazsurarly #saintgervais #demiquartier #neige #ski #poudreuse #hautesavoie #montblanc #alpes");
    return L.join("\n");
  }

  // ------------------------------------------------------------------ envoi dans le dépôt puis publication
  async function gh(path, opt = {}) {
    const r = await fetch(`https://api.github.com/repos/${OWNER}/${REPO}${path}`, { ...opt, headers: { Authorization: "Bearer " + TOK, Accept: "application/vnd.github+json", ...(opt.body ? { "Content-Type": "application/json" } : {}) } });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw Object.assign(new Error((j && j.message) || "GitHub " + r.status), { status: r.status });
    return j;
  }
  const b64 = blob => new Promise((ok, ko) => { const f = new FileReader(); f.onload = () => ok(String(f.result).split(",")[1]); f.onerror = ko; f.readAsDataURL(blob); });
  async function commit(files, message) {
    const blobs = [];
    for (const [path, blob] of files) { status("Envoi de " + path.split("/").pop() + "…"); blobs.push({ path, mode: "100644", type: "blob", sha: (await gh("/git/blobs", { method: "POST", body: JSON.stringify({ content: await b64(blob), encoding: "base64" }) })).sha }); }
    for (let k = 0; k < 4; k++) {
      const ref = await gh(`/git/ref/heads/${BRANCH}`), head = ref.object.sha, base = (await gh(`/git/commits/${head}`)).tree.sha;
      const tree = await gh("/git/trees", { method: "POST", body: JSON.stringify({ base_tree: base, tree: blobs }) });
      const c = await gh("/git/commits", { method: "POST", body: JSON.stringify({ message, tree: tree.sha, parents: [head] }) });
      try { await gh(`/git/refs/heads/${BRANCH}`, { method: "PATCH", body: JSON.stringify({ sha: c.sha }) }); return c.sha; }
      catch (e) { if (e.status !== 422) throw e; await sleep(1500); } // main a bougé entre-temps : on recommence
    }
    throw new Error("le dépôt a changé pendant l'envoi, réessayez");
  }
  async function publish() {
    if (!made || busy || !ADMIN) return;
    if (!confirm("Publier ce Reel tout de suite sur le compte Instagram @megeveparcoeur, sans passer par l'appli ?\n\n(Musique, lieu Megève et 8 comptes identifiés ajoutés automatiquement. Pour le partager vous-même, choisissez plutôt « Partager… » ou « Télécharger ».)")) return;
    if (!TOK) {
      const k = (prompt("Clé GitHub de l'admin (github_pat_…), demandée une seule fois sur cet appareil :") || "").trim();
      if (!k) return;
      TOK = k;
      try { await gh(""); } catch (e) { TOK = null; status("Clé refusée par GitHub (" + (e.message || e) + ").", true); return; }
      put("mpc_tok", TOK);
    }
    busy = true; bGo.disabled = bSh.disabled = bDl.disabled = true; cap.readOnly = true;
    try {
      const { key, mp4, cover } = made, base = `instagram/reel-${key}`;
      // 1) la vidéo et sa couverture ; 2) le JSON qui pointe vers elles via jsDelivr (lisible tout de suite,
      //    sans attendre que le site soit redéployé), avec l'adresse du site en secours
      const sha = await commit([[`${base}.mp4`, mp4], [`${base}-cover.jpg`, cover]], `Instagram : reel neige ${key.slice(6, 16)} (vidéo)`);
      const CDN = `https://cdn.jsdelivr.net/gh/${OWNER}/${REPO}@${sha}`;
      const json = { video: `${CDN}/${base}.mp4`, cover: `${CDN}/${base}-cover.jpg`, video_site: `${SITE}/${base}.mp4`, cover_site: `${SITE}/${base}-cover.jpg`,
        caption: cap.value.trim(), tags: TAGS, require_audio: false, location_id: LOCATION };
      fetch(json.video, { mode: "no-cors" }).catch(() => {}); // prépare le cache jsDelivr pendant l'envoi du JSON
      await commit([[`instagram/reels/${key}.json`, new Blob([JSON.stringify(json, null, 1) + "\n"])]], `Instagram : reel neige ${key.slice(6, 16)} (bouton de la page neige)`);
      put("mpc_reel_neige", key);
      await publishStep(key);
    } catch (e) {
      status("Échec de l'envoi : " + (e.message || e) + (e.status === 401 ? " (reconnectez-vous à l'admin)" : ""), true);
      bGo.disabled = bDl.disabled = false; cap.readOnly = false; busy = false;
    }
  }
  async function publishStep(key) {
    busy = true; bGo.disabled = true;
    try {
      for (let k = 0; ; k++) {
        status("Publication sur Instagram…" + (k ? ` (traitement de la vidéo, ${k * 5} s)` : "")); prog(0.3 + Math.min(0.69, k / 30));
        const r = await fetch("/api/reel?key=" + encodeURIComponent(key), { cache: "no-store" });
        const j = await r.json().catch(() => ({}));
        if (j.ok) {
          put("mpc_reel_neige", null); prog(1);
          stx.innerHTML = j.link ? `✅ Reel publié ! <a href="${j.link}" target="_blank" rel="noopener">Le voir sur Instagram</a>` : "✅ Reel publié !";
          stx.className = "rn-st"; return;
        }
        if (j.pending || r.status === 202) { if (k > 60) throw new Error("Instagram traite encore la vidéo ; rouvrez cette fenêtre dans quelques minutes"); await sleep(5000); continue; }
        if (r.status === 404 && k < 20) { await sleep(3000); continue; } // fichier JSON pas encore visible
        put("mpc_reel_neige", null);
        throw new Error(j.error || "erreur " + r.status);
      }
    } catch (e) {
      status("Publication : " + (e.message || e), true);
    } finally { busy = false; }
  }
  bGo.onclick = publish;
  const copy = async () => { try { await navigator.clipboard.writeText(cap.value); return true; } catch (_) { cap.select(); try { return document.execCommand("copy"); } catch (e) { return false; } } };
  const qui = ADMIN ? "identifiez les 8 comptes" : "pensez à identifier @megeveparcoeur";
  bCp.onclick = async () => { const ok = await copy(); bCp.textContent = ok ? "✅ Copiée" : "Sélectionnez le texte"; setTimeout(() => { bCp.textContent = "📋 Copier la légende"; }, 2500); };
  bDl.onclick = () => { if (!made) return; copy(); status("Vidéo téléchargée et légende copiée : collez-la dans Instagram, puis " + qui + "."); const a = document.createElement("a"); a.href = URL.createObjectURL(made.mp4); a.download = made.key + ".mp4"; document.body.appendChild(a); a.click(); a.remove(); };
  bSh.onclick = async () => {
    if (!made) return;
    await copy();
    navigator.share({ files: [new File([made.mp4], made.key + ".mp4", { type: "video/mp4" })], text: cap.value }).catch(() => {});
    status("Légende copiée : collez-la dans Instagram, puis " + qui + ".");
  };
})();
