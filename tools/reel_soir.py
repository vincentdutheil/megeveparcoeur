#!/usr/bin/env python3
"""Reel « Ce soir à Megève » (17h45, sapin illuminé ; mardi, mercredi, vendredi, samedi) : la webcam de la place du village.
Usage : python3 tools/reel_soir.py FICHIER.json [--cams DOSSIER] [--audio MUSIQUE.mp3]
        python3 tools/reel_soir.py --candidats AAAA-MM-JJ   (aide : événements de l'agenda de ce jour, avec indices)

FICHIER.json (préparé par la tâche, à partir de data/agenda.json, rien d'inventé) :
  mode « agenda » (au moins 2 sorties ce soir) :
   {"date":"AAAA-MM-JJ", "mode":"agenda",
    "sorties":[{"heure":"18h30","titre":"La Magie de Megève","salle":"Place du village","lieu":"Megève","emoji":"✨"}, …]}  (2 à 4, Megève d'abord)
  mode « adresse » (moins de 2 sorties) : une adresse de data/adresses-soir.json
   {"date":"AAAA-MM-JJ", "mode":"adresse",
    "adresse":{"nom":"Les 5 Rues","village":"Megève","type":"Club de jazz","texte":"…","emoji":"🎷"}}
Déroulé (1080x1920, 15 s, 30 i/s) : 0-2,2 s la place du village en plein écran (de l'église vers le sapin),
« Que faire ce soir ? » au milieu (police Pacifico, tools/fonts), la date et l'étiquette « en direct » ; 2,2-3,4 s dézoom : la webcam se range dans la moitié basse, les idées de
sorties apparaissent en haut ; à partir de 3,6 s chaque ligne (sorties puis adresse) grossit à tour de rôle pendant 1,5 s ; lent panoramique (les sorties restent ~9 s) ; 12,2-15 s « Bonne soirée à tous ! » + Abonne-toi
« Plongez dans l'ambiance de Megève chaque soir ».
Sorties : instagram/reel-soir-AAAA-MM-JJ.mp4, -cover.jpg (image à 6 s) et instagram/soir-AAAA-MM-JJ-story.jpg."""
import json, sys, pathlib, html, tempfile, subprocess, datetime as dt, re
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "tools"))
from story_webcams import cams, fnt, overlay, rmask, JOURS, MOIS, FPS  # noqa: E402

DUREE, END = 15.0, 2.8          # 15 s : les sorties restent ~9 s à l'écran (Vincent : 12 s était trop court pour lire)
HOLD, OUT = 2.2, 1.2
ZOOM0, ZOOMD, ZOOMF = 3.6, 1.5, 0.08   # Vincent (13/12/2026) : chaque ligne (sorties puis adresse) grossit à tour de rôle pendant 1,5 s
VOILE = 150                            # (+8 % = toute la largeur de l'écran) ; les autres lignes s'assombrissent pour mettre la case en avant
CAM = (40, 1000, 1040, 1880)          # webcam dans la moitié basse
PAN0, PAN1, REF = 600, 740, 1777       # plein écran : de l'église vers le sapin (image de référence 1777 px)
ORDRE = ["Megève", "Demi-Quartier", "Combloux", "Praz-sur-Arly", "Saint-Gervais", "Saint-Nicolas-de-Véroce"]
e = lambda s: html.escape(str(s))


def candidats(day):
    """Aide pour la tâche : événements de l'agenda ce jour-là (le tri final reste à faire avec discernement)."""
    a = json.load(open(R / "data/agenda.json", encoding="utf-8"))
    d = dt.date.fromisoformat(day)
    jours = ["lundis", "mardis", "mercredis", "jeudis", "vendredis", "samedis", "dimanches"]
    for x in a:
        if x.get("always") or not (x["d"] <= day <= x.get("d2", x["d"])):
            continue
        t = x["t"].lower()
        hebdo = [j for j in jours if j in t]
        if hebdo and jours[d.weekday()] not in hebdo:
            continue                         # activité hebdomadaire qui n'a pas lieu ce jour-là
        h = x.get("h", "")
        m = re.findall(r"(\d{1,2})h(\d{2})?", h)
        hs = [int(a_) + int(b or 0) / 60 for a_, b in m]
        # Règle de Vincent (11/12/2026) : le reel sort à 17h45, on ne propose que ce qui a lieu à partir de 18h30.
        # SOIR : un horaire à 18h30 ou après ; EN COURS : commencé avant mais dure jusqu'à 19h30 ou plus
        # (à présenter « jusqu'à 22h ») ; ? : horaire absent ; trop tôt : tout se passe avant 18h30.
        lab = ("?       " if not hs else "SOIR    " if any(v >= 18.5 for v in hs[::2] or hs) or (len(hs) == 1 and hs[0] >= 18.5) else
               "EN COURS" if max(hs) >= 19.5 else "trop tôt")
        print(lab +
              f"{h or '(horaire à vérifier)':<22} | {x['lieu']:<14} | {x['cat']:<11} | {x['t']} | {x.get('u', '')}")


def haut(c, jour):
    """Moitié haute (HTML) : idées de sorties ou adresse du soir."""
    if c["mode"] == "agenda":
        hnum = lambda s: (lambda m: int(m.group(1)) * 60 + int(m.group(2) or 0) if m else 9999)(re.search(r"(\d{1,2})h(\d{2})?", s.get("heure", "")))
        ss = sorted(c["sorties"][:4], key=lambda s: (ORDRE.index(s["lieu"]) if s["lieu"] in ORDRE else 9, hnum(s)))
        cards = "".join(f'<div class="s"><span class="em">{e(s.get("emoji", "⭐"))}</span><span class="h{' l' if len(s.get('heure', '')) > 6 else ''}">{e(s.get("heure", "")).replace(" &amp; ", "<br>&amp; ")}</span>'
                        f'<span class="t">{e(s["titre"])}<small>{e(" · ".join(x for x in (s.get("salle"), s["lieu"]) if x))}</small></span></div>' for s in ss)
        a = c.get("adresse")                      # l'adresse du soir (resto ou bar), en dernière ligne
        if a:
            info = " · ".join(x for x in [
                f"⭐ {a['note']}/5 sur Google" if a.get("note") else "", a.get("prix") or "", "approuvé par Floky 🐻"] if x)
            cards += (f'<div class="s r"><span class="em">{e(a.get("emoji", "🍷"))}</span><span class="h l">{e(a.get("quand", "Pour dîner"))}</span>'
                      f'<span class="t">{e(a["nom"])} <i>· {e(a["village"])}</i><small>{e(info)}</small></span></div>')
        body = f'<div class="k">Que faire ce soir ?</div><div class="ls n{len(ss) + (1 if a else 0)}">{cards}</div>'
    else:
        a = c["adresse"]
        body = (f'<div class="k">L\'adresse du soir</div><div class="ad"><span class="em">{e(a.get("emoji", "🍷"))}</span>'
                f'<b>{e(a["nom"])}</b><i>{e(a["type"])} · {e(a["village"])}</i><p>{e(a["texte"])}</p></div>')
    return f"""<!DOCTYPE html><meta charset=utf-8><style>*{{box-sizing:border-box;margin:0}}
body{{width:1080px;height:1920px;background:linear-gradient(180deg,#0a1424,#132a4a);font-family:Inter,"DejaVu Sans",sans-serif;color:#fff;position:relative;overflow:hidden}}
.brand{{position:absolute;top:120px;left:40px;right:40px;display:flex;align-items:center;gap:18px;font-family:"DejaVu Serif",Georgia,serif;font-size:34px}}
.brand img{{width:84px;height:84px}}.brand .dt{{margin-left:auto;font-family:Inter,"DejaVu Sans",sans-serif;font-weight:800;font-size:28px;color:#bcd3f2}}
h1{{position:absolute;top:226px;left:40px;font-size:66px;font-weight:800}}
.k{{position:absolute;top:322px;left:40px;font-size:28px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#ffb38a}}
.ls{{position:absolute;top:380px;left:40px;right:40px;bottom:940px;display:flex;flex-direction:column;gap:16px;justify-content:flex-start}}
.s{{display:grid;grid-template-columns:72px 160px 1fr;align-items:center;background:#fff;color:#0c1a34;border-radius:26px;padding:0 26px;height:134px}}
.n2 .s{{height:190px}}.n3 .s{{height:170px}}.em{{font-size:50px}}.h{{font-size:40px;font-weight:800;color:#1f4f9a}}.h.l{{font-size:30px;line-height:1.15}}.s.r{{background:#ffe9c9}}.s.r .h{{color:#9a4a12}}.t i{{font-style:normal;font-weight:700;color:#55657e;font-size:30px}}
.t{{font-size:37px;font-weight:800;line-height:1.1}}.t small{{display:block;font-size:26px;font-weight:700;color:#55657e;margin-top:4px}}
.ad{{position:absolute;top:380px;left:40px;right:40px;height:560px;background:#fff;color:#0c1a34;border-radius:30px;padding:40px 44px;display:flex;flex-direction:column;gap:12px}}
.ad .em{{font-size:84px}}.ad b{{font-size:76px;line-height:1.05}}.ad i{{font-style:normal;font-size:36px;font-weight:800;color:#1f4f9a}}
.ad p{{font-size:40px;font-weight:600;line-height:1.3;color:#34415a;margin-top:10px}}</style>
<div class="brand"><img src="{(R / 'img/logo-rond.png').as_uri()}">Megève par cœur<span class="dt">{e(jour)}</span></div>
<h1>Ce soir à Megève</h1>{body}"""


def fin(w, h):
    ov = Image.new("RGBA", (w, h), (10, 20, 36, 226)); d = ImageDraw.Draw(ov)

    def centre(txt, f, y, fill=(255, 255, 255)):
        l, t, r, b = d.textbbox((0, 0), txt, font=f)
        d.text(((w - (r - l)) / 2 - l, y - t), txt, font=f, fill=fill)

    cy = h / 2
    centre("Bonne soirée", fnt(96), cy - 330); centre("à tous !", fnt(96), cy - 215)
    f = fnt(56); txt = "+  Abonne-toi"
    l, t, r, b = d.textbbox((0, 0), txt, font=f); bw_, bh_ = r - l + 96, b - t + 48
    x0, y0 = (w - bw_) / 2, cy - 30
    d.rounded_rectangle((x0, y0, x0 + bw_, y0 + bh_), radius=bh_ // 2, fill=(255, 255, 255))
    d.text((x0 + 48 - l, y0 + 24 - t), txt, font=f, fill=(12, 26, 52))
    centre("Plongez dans l'ambiance", fnt(50, "Bold"), cy + 120, (188, 211, 242))
    centre("de Megève chaque soir", fnt(50, "Bold"), cy + 182, (188, 211, 242))
    centre("@megeveparcoeur", fnt(40, "Bold"), cy + 300)
    return ov


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "--candidats":
        return candidats(a[1])
    c = json.load(open(a[0], encoding="utf-8"))
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    if c["mode"] == "agenda" and len(c.get("sorties", [])) < 2:
        sys.exit("ATTENTION : moins de 2 sorties : utilise le mode « adresse »")
    for s_ in c.get("sorties", []):                      # règle : rien avant 18h30
        h_ = s_.get("heure", "")
        m_ = re.match(r"\s*(\d{1,2})h(\d{2})?", h_)
        if m_ and not h_.lower().startswith("jusqu") and int(m_.group(1)) * 60 + int(m_.group(2) or 0) < 18 * 60 + 30:
            sys.exit(f"ATTENTION : « {s_['titre']} » à {h_} : trop tôt (le reel sort à 17h45, sorties à partir de 18h30)")
    date = dt.date.fromisoformat(c["date"])
    jour = f"{JOURS[date.weekday()].capitalize()} {date.day} {MOIS[date.month - 1]}"
    tmp = pathlib.Path(tempfile.mkdtemp())
    vil = next((x for x in cams(opt("--cams"), tmp) if x and x["id"] == "village"), None)
    if not vil:
        sys.exit("ATTENTION : webcam du village indisponible, pas de reel")
    if vil["lum"] < 25:
        print(f"ATTENTION : webcam du village très sombre (luminosité {vil['lum']:.0f}/255)")
    src = Image.open(vil["src"].replace("file://", "")).convert("RGB")
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        f = tmp / "h.html"; f.write_text(haut(c, jour), encoding="utf-8"); pg.goto(f.as_uri()); pg.wait_for_timeout(500)
        if pg.evaluate("[...document.querySelectorAll('.s,.ad,.ad p')].some(x => x.scrollHeight > x.clientHeight + 2 || x.getBoundingClientRect().bottom > 990)"):
            print("ATTENTION : le texte du haut déborde (raccourcis les titres ou le texte)")
        boites = pg.evaluate("[...document.querySelectorAll('.ls .s')].map(x => {const r = x.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]})")
        pg.screenshot(path=str(tmp / "h.png")); b.close()
    base = Image.open(tmp / "h.png").convert("RGB")
    vide = Image.new("RGB", (1080, 1920), base.getpixel((5, 1900)))
    mp4 = R / "instagram" / f"reel-soir-{date}.mp4"
    cover = R / "instagram" / f"reel-soir-{date}-cover.jpg"
    audio = opt("--audio")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(FPS), "-i", "-"]
    if audio:
        cmd += ["-i", audio, "-map", "0:v", "-map", "1:a", "-af", f"afade=t=in:d=0.4,afade=t=out:st={DUREE - 1.6:.2f}:d=1.6",
                "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-t", f"{DUREE:.2f}", str(mp4)]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    ease = lambda u: u * u * (3 - 2 * u)
    r0 = src.width / REF
    cw, ch = CAM[2] - CAM[0], CAM[3] - CAM[1]
    finov = fin(1080, 1920)
    titre = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0)); d = ImageDraw.Draw(titre)
    from PIL import ImageFont, ImageFilter
    pac = ImageFont.truetype(str(R / "tools/fonts/Pacifico.ttf"), 150)     # titre au milieu, police Pacifico (OFL)
    for txt, y, f in (("Que faire", 760, pac), ("ce soir ?", 950, pac), (jour, 1170, fnt(50, "Bold"))):
        l, t_, r, b_ = d.textbbox((0, 0), txt, font=f); x = (1080 - (r - l)) / 2 - l
        d.text((x + 5, y + 7 - t_), txt, font=f, fill=(0, 0, 0, 150)); d.text((x, y - t_), txt, font=f, fill=(255, 255, 255, 255))
    # étiquette « en direct » (point rouge) sous la date
    f_ = fnt(40, "Bold"); txt = "en direct"
    l, t_, r, b_ = d.textbbox((0, 0), txt, font=f_)
    w_, h_ = (r - l) + 110, (b_ - t_) + 34
    x0, y0 = (1080 - w_) / 2, 1265
    d.rounded_rectangle((x0, y0, x0 + w_, y0 + h_), radius=h_ // 2, fill=(10, 20, 36, 200))
    d.ellipse((x0 + 30, y0 + h_ / 2 - 12, x0 + 54, y0 + h_ / 2 + 12), fill=(235, 40, 50, 255))
    d.text((x0 + 72 - l, y0 + 17 - t_), txt, font=f_, fill=(255, 255, 255, 255))
    ombre = titre.getchannel("A").filter(ImageFilter.GaussianBlur(18)).point(lambda v: min(255, v * 2) * 0.55)
    halo = Image.new("RGBA", (1080, 1920), (8, 16, 32, 0)); halo.putalpha(ombre.convert("L"))
    halo.alpha_composite(titre); titre = halo
    for fi in range(round(DUREE * FPS)):
        t = fi / FPS
        s_ = ease(min(max((t - HOLD) / OUT, 0), 1))
        fond = Image.blend(vide, base, min(max((t - HOLD - OUT * 0.5) / 0.6, 0), 1))
        dx, dy = CAM[0] * s_, CAM[1] * s_
        dw, dh = 1080 + (cw - 1080) * s_, 1920 + (ch - 1920) * s_
        sh = src.height * 0.97
        sw = sh * dw / dh
        cx = (PAN0 + (PAN1 - PAN0) * ease(min(t / HOLD, 1))) * r0 + 50 * r0 * max(t - HOLD, 0) / (DUREE - HOLD)
        sx0 = min(max(cx - sw / 2, 0), src.width - sw); sy0 = (src.height - sh) / 2
        dwi, dhi = round(dw), round(dh)
        view = src.resize((dwi, dhi), Image.LANCZOS, box=(sx0, sy0, sx0 + sw, sy0 + sh)).convert("RGBA")
        if s_ < 0.4:
            ti = titre.resize((dwi, dhi)) if s_ > 0 else titre
            if s_ > 0:
                ti.putalpha(ti.getchannel("A").point(lambda v: round(v * (1 - s_ / 0.4))))
            view.alpha_composite(ti)
        view.alpha_composite(overlay(vil, dwi, dhi))
        fr = fond.copy(); fr.paste(view.convert("RGB"), (round(dx), round(dy)), rmask(dwi, dhi, max(1, round(28 * s_))))
        sans_zoom = fr                                   # couverture et story : sans zoom
        k = int((t - ZOOM0) // ZOOMD) if t >= ZOOM0 else -1
        if 0 <= k < len(boites) and t < DUREE - END:     # la ligne k grossit puis revient (zoom doux, 1,5 s)
            u = (t - ZOOM0 - k * ZOOMD) / ZOOMD
            z = 1 + ZOOMF * ease(min(u / 0.3, 1)) * ease(min((1 - u) / 0.3, 1))
            x0, y0, x1, y1 = [round(v) for v in boites[k]]
            carte_ = base.crop((x0, y0, x1, y1))
            w2, h2 = round((x1 - x0) * z), round((y1 - y0) * z)
            cx_, cy_ = (x0 + x1) / 2, (y0 + y1) / 2
            ombre_ = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            ImageDraw.Draw(ombre_).rectangle((0, boites[0][1] - 10, 1080, boites[-1][3] + 10), fill=(6, 12, 26, round(VOILE * (z - 1) / ZOOMF)))
            om2 = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            ImageDraw.Draw(om2).rounded_rectangle((cx_ - w2 / 2, cy_ - h2 / 2 + 14, cx_ + w2 / 2, cy_ + h2 / 2 + 14), radius=30,
                                                  fill=(0, 0, 0, round(160 * (z - 1) / ZOOMF)))
            fr = fr.convert("RGBA"); fr.alpha_composite(ombre_); fr.alpha_composite(om2.filter(ImageFilter.GaussianBlur(16))); fr = fr.convert("RGB")
            fr.paste(carte_.resize((w2, h2), Image.LANCZOS), (round(cx_ - w2 / 2), round(cy_ - h2 / 2)), rmask(w2, h2, round(26 * z)))
        if t > DUREE - END:
            al = min((t - (DUREE - END)) / 0.4, 1)
            o = finov.copy(); o.putalpha(o.getchannel("A").point(lambda v: round(v * al)))
            fr = fr.convert("RGBA"); fr.alpha_composite(o); fr = fr.convert("RGB")
        if fi == round(6 * FPS):
            sans_zoom.save(cover, quality=90)
        pr.stdin.write(fr.tobytes())
    pr.stdin.close(); pr.wait()
    # story de secours (image fixe : haut + webcam)
    Image.open(cover).save(R / "instagram" / f"soir-{date}-story.jpg", quality=90)
    print(mp4, f"{DUREE:.0f} s", "avec musique" if audio else "muette")
    print(cover)
    print(R / "instagram" / f"soir-{date}-story.jpg")
    print("WEBCAM", json.dumps({"heure": vil.get("shot"), "luminosite": round(vil["lum"])}))


if __name__ == "__main__":
    main()
