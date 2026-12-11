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
Option par sortie : "illus":"webcam" force la webcam en direct comme illustration (automatique si la salle est « Place du village »).
Déroulé (1080x1920, 30 i/s, ~14 s pour 3 sorties + 1 adresse) :
  0-1,8 s accroche : la place du village en plein écran (léger zoom vers le sapin), « Que faire ce soir ? » en Pacifico, la date,
  « 3 idées + 1 adresse ↓ » et l'étiquette « en direct » ;
  puis UN ÉCRAN PAR SORTIE (2,1 s chacun, glisse depuis la droite) : grande illustration en haut — la webcam en direct pour une
  sortie sur la place, sinon un dessin (dégradé + grand emoji de la sortie) —, l'heure en grand, le titre, « 📍 salle · village » ;
  puis l'écran de l'adresse (fond orangé, « ⭐ note/5 sur Google », « approuvé par Floky 🐻 ») ;
  puis le récapitulatif (toutes les sorties en haut, la webcam en bas) et la carte de fin « Bonne soirée à tous ! » + Abonne-toi
  « Plongez dans l'ambiance de Megève chaque soir » + « Enregistre-le pour ce soir ! ».
  Fond de chaque écran : la webcam peu floutée (on garde l'ambiance du soir).
  Pas de photos de tiers (organisateurs, abonnés) : seulement la webcam et des illustrations dessinées.
Sorties : instagram/reel-soir-AAAA-MM-JJ.mp4, -cover.jpg (l'accroche, à 1 s) et instagram/soir-AAAA-MM-JJ-story.jpg (le récapitulatif).
La ligne CONTROLE donne les instants à extraire pour vérifier chaque écran."""
import json, sys, pathlib, html, tempfile, subprocess, datetime as dt, re
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "tools"))
from story_webcams import cams, fnt, overlay, rmask, JOURS, MOIS, FPS  # noqa: E402

# Un écran par sortie (Vincent, 11/12/2026 : reel plus accrocheur, illustré) ; chaque écran reste assez longtemps pour être lu
HOOK, CARTE, RECAP, END, TR = 1.8, 2.1, 1.6, 2.4, 0.3   # accroche, un écran par sortie, récapitulatif, carte de fin, transition
COVER = 1.0                            # image de couverture : l'accroche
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
    f = fnt(46); txt = "Enregistre-le pour ce soir !"          # les enregistrements aident la diffusion du reel
    l, t, r, b = d.textbbox((0, 0), txt, font=f); bw_, bh_ = r - l + 80, b - t + 40
    x0, y0 = (w - bw_) / 2, cy + 400
    d.rounded_rectangle((x0, y0, x0 + bw_, y0 + bh_), radius=bh_ // 2, fill=(255, 179, 138))
    d.text((x0 + 40 - l, y0 + 20 - t), txt, font=f, fill=(90, 36, 8))
    return ov


PAL = [("#1d4e89", "#4f8fd6"), ("#7a2e7a", "#d266b4"), ("#1f6b52", "#47b08a"), ("#8a3b12", "#e08a3a")]


def carte(s, i, n, jour, bg, cam, adresse=False, texte=None):
    """Un écran par sortie : grande illustration en haut (webcam en direct si la sortie a lieu sur la place,
    sinon dessin : dégradé + grand pictogramme), puis l'heure, le titre et le lieu en grand."""
    a, b_ = PAL[3] if adresse else PAL[i % 3]
    if cam:
        ill = f'<img class="cam" src="{cam}"><span class="live"><i></i>en direct</span>'
    else:
        ill = (f'<div class="dg" style="background:radial-gradient(circle at 30% 25%,{b_},{a} 70%)">'
               f'<span class="o1"></span><span class="o2"></span><span class="big">{e(s.get("emoji", "⭐"))}</span></div>')
    if adresse:
        chipt = s.get("quand", "Pour dîner") if not texte else "L'adresse du soir"
        info = " · ".join(x for x in [f"⭐ {s['note']}/5 sur Google" if s.get("note") else "", s.get("prix") or ""] if x)
        bas = (f'<div class="t">{e(s["nom"])}</div><div class="l">📍 {e(s["village"])}</div>'
               + (f'<div class="p">{e(texte)}</div>' if texte else "")
               + (f'<div class="g">{e(info)}</div>' if info else "") + '<div class="f">approuvé par Floky 🐻</div>')
    else:
        chipt = s.get("heure", "")
        bas = f'<div class="t">{e(s["titre"])}</div><div class="l">📍 {e(" · ".join(x for x in (s.get("salle"), s["lieu"]) if x))}</div>'
    pts = "".join(f'<b class="{"on" if k == i else ""}"></b>' for k in range(n))
    return f"""<!DOCTYPE html><meta charset=utf-8><style>*{{box-sizing:border-box;margin:0}}
body{{width:1080px;height:1920px;background:linear-gradient(180deg,rgba(6,12,24,.55),rgba(6,12,24,.15) 30%,rgba(6,12,24,.75) 62%,rgba(6,12,24,.9)),#0a1424 url('{bg}') center/cover;font-family:Inter,"DejaVu Sans",sans-serif;color:#fff;position:relative;overflow:hidden}}
.top{{position:absolute;top:110px;left:60px;right:60px;display:flex;align-items:center;font-size:34px;font-weight:800;color:#d8e4f5}}
.top .n{{margin-left:auto;background:rgba(255,255,255,.16);border-radius:30px;padding:8px 22px}}
.pts{{position:absolute;top:186px;left:60px;right:60px;display:flex;gap:10px}}.pts b{{flex:1;height:8px;border-radius:4px;background:rgba(255,255,255,.25)}}.pts b.on{{background:#fff}}
.ill{{position:absolute;top:230px;left:60px;right:60px;height:960px;border-radius:44px;overflow:hidden;box-shadow:0 30px 80px rgba(0,0,0,.45)}}
.cam{{width:100%;height:100%;object-fit:cover}}.dg{{width:100%;height:100%;position:relative;display:flex;align-items:center;justify-content:center}}
.big{{font-size:430px;line-height:1;filter:drop-shadow(0 24px 40px rgba(0,0,0,.35))}}
.o1,.o2{{position:absolute;border-radius:50%;background:rgba(255,255,255,.10)}}.o1{{width:520px;height:520px;right:-160px;top:-140px}}.o2{{width:380px;height:380px;left:-120px;bottom:-120px}}
.live{{position:absolute;top:30px;left:30px;background:rgba(10,20,36,.8);border-radius:40px;padding:12px 26px;font-size:34px;font-weight:800;display:flex;align-items:center;gap:14px}}
.live i{{width:22px;height:22px;border-radius:50%;background:#eb2832}}
.h{{position:absolute;top:1140px;left:96px;background:{"#ffb38a" if adresse else "#fff"};color:{"#5a2408" if adresse else "#1f4f9a"};font-size:{56 if adresse else 84}px;font-weight:900;border-radius:30px;padding:14px 40px;box-shadow:0 14px 40px rgba(0,0,0,.35)}}
.bas{{position:absolute;top:1310px;left:60px;right:60px}}
.t{{font-size:82px;font-weight:900;text-shadow:0 4px 18px rgba(0,0,0,.6);line-height:1.08;max-height:184px;overflow:hidden}}.l{{font-size:46px;font-weight:700;color:#bcd3f2;margin-top:22px}}
.p{{font-size:38px;font-weight:600;line-height:1.3;color:#dfe8f6;margin-top:22px;max-height:200px;overflow:hidden}}
.g{{font-size:46px;font-weight:800;color:#ffd27a;margin-top:22px}}.f{{font-size:38px;font-weight:700;color:#bcd3f2;margin-top:10px}}</style>
<div class="top">Ce soir à Megève · {e(jour)}<span class="n">{i + 1}/{n}</span></div><div class="pts">{pts}</div>
<div class="ill">{ill}</div><div class="h">{e(chipt)}</div><div class="bas">{bas}</div>"""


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
    from PIL import ImageFont, ImageFilter, ImageEnhance
    r0 = src.width / REF
    # fond flouté (webcam) et vue nette de la place (sapin + église) pour les sorties sur la place
    sh = src.height * 0.97; sw = sh * 1080 / 1920; cx = PAN1 * r0
    sx0 = min(max(cx - sw / 2, 0), src.width - sw)
    bgim = src.resize((1080, 1920), Image.LANCZOS, box=(sx0, (src.height - sh) / 2, sx0 + sw, (src.height + sh) / 2))
    bgim = ImageEnhance.Brightness(bgim.filter(ImageFilter.GaussianBlur(9))).enhance(0.8); bgim.save(tmp / "bg.jpg", quality=88)
    vw = sh * 960 / 960; vx = min(max(cx - vw / 2 - 60 * r0, 0), src.width - vw)
    src.resize((1440, 1440), Image.LANCZOS, box=(vx, (src.height - sh) / 2, vx + vw, (src.height + sh) / 2)).save(tmp / "place.jpg", quality=90)
    # écrans : une sortie par écran (Megève d'abord), puis l'adresse
    hnum = lambda s: (lambda m: int(m.group(1)) * 60 + int(m.group(2) or 0) if m else 9999)(re.search(r"(\d{1,2})h(\d{2})?", s.get("heure", "")))
    ss = sorted(c.get("sorties", [])[:4], key=lambda s: (ORDRE.index(s["lieu"]) if s["lieu"] in ORDRE else 9, hnum(s))) if c["mode"] == "agenda" else []
    ad = c.get("adresse")
    n = len(ss) + (1 if ad else 0)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        cartes = []
        for i in range(n):
            if i < len(ss):
                s = ss[i]; place = s.get("illus") == "webcam" or "place du village" in (s.get("salle") or "").lower()
                h = carte(s, i, n, jour, (tmp / "bg.jpg").as_uri(), (tmp / "place.jpg").as_uri() if place else None)
            else:
                h = carte(ad, i, n, jour, (tmp / "bg.jpg").as_uri(), None, adresse=True, texte=ad.get("texte") if c["mode"] != "agenda" else None)
            f = tmp / f"c{i}.html"; f.write_text(h, encoding="utf-8"); pg.goto(f.as_uri()); pg.wait_for_timeout(400)
            if pg.evaluate("[...document.querySelectorAll('.t,.p')].some(x => x.scrollHeight > x.clientHeight + 8) || document.querySelector('.bas').getBoundingClientRect().bottom > 1840"):
                print(f"ATTENTION : l'écran {i + 1} déborde (raccourcis le titre, la salle ou le texte)")
            pg.screenshot(path=str(tmp / f"c{i}.png")); cartes.append(Image.open(tmp / f"c{i}.png").convert("RGB"))
        f = tmp / "h.html"; f.write_text(haut(c, jour), encoding="utf-8"); pg.goto(f.as_uri()); pg.wait_for_timeout(500)
        if pg.evaluate("[...document.querySelectorAll('.s,.ad,.ad p')].some(x => x.scrollHeight > x.clientHeight + 2 || x.getBoundingClientRect().bottom > 990)"):
            print("ATTENTION : le récapitulatif déborde (raccourcis les titres ou le texte)")
        pg.screenshot(path=str(tmp / "h.png")); b.close()
    # récapitulatif (toutes les sorties + la webcam en bas) : fin du reel, image de la story
    recap = Image.open(tmp / "h.png").convert("RGB")
    cw, ch = CAM[2] - CAM[0], CAM[3] - CAM[1]
    sw2 = sh * cw / ch; sx2 = min(max(cx - sw2 / 2, 0), src.width - sw2)
    v = src.resize((cw, ch), Image.LANCZOS, box=(sx2, (src.height - sh) / 2, sx2 + sw2, (src.height + sh) / 2)).convert("RGBA")
    v.alpha_composite(overlay(vil, cw, ch)); recap.paste(v.convert("RGB"), (CAM[0], CAM[1]), rmask(cw, ch, 28))
    # titre d'accroche sur la place en plein écran
    titre = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0)); d = ImageDraw.Draw(titre)
    pac = ImageFont.truetype(str(R / "tools/fonts/Pacifico.ttf"), 150)
    sous = (f"{len(ss)} idées + 1 adresse" if ad else f"{len(ss)} idées") if ss else "L'adresse du soir"
    for txt, y, f in (("Que faire", 700, pac), ("ce soir ?", 890, pac), (jour, 1110, fnt(50, "Bold"))):
        l, t_, r, b_ = d.textbbox((0, 0), txt, font=f); x = (1080 - (r - l)) / 2 - l
        d.text((x + 5, y + 7 - t_), txt, font=f, fill=(0, 0, 0, 150)); d.text((x, y - t_), txt, font=f, fill=(255, 255, 255, 255))
    f_ = fnt(54); l, t_, r, b_ = d.textbbox((0, 0), sous + "  ↓", font=f_)
    w_, h_ = (r - l) + 90, (b_ - t_) + 44; x0, y0 = (1080 - w_) / 2, 1210
    d.rounded_rectangle((x0, y0, x0 + w_, y0 + h_), radius=h_ // 2, fill=(255, 255, 255, 240))
    d.text((x0 + 45 - l, y0 + 22 - t_), sous + "  ↓", font=f_, fill=(12, 26, 52, 255))
    f_ = fnt(40, "Bold"); txt = "en direct"                  # étiquette « en direct » (point rouge)
    l, t_, r, b_ = d.textbbox((0, 0), txt, font=f_); w_, h_ = (r - l) + 110, (b_ - t_) + 34; x0, y0 = (1080 - w_) / 2, 1345
    d.rounded_rectangle((x0, y0, x0 + w_, y0 + h_), radius=h_ // 2, fill=(10, 20, 36, 200))
    d.ellipse((x0 + 30, y0 + h_ / 2 - 12, x0 + 54, y0 + h_ / 2 + 12), fill=(235, 40, 50, 255))
    d.text((x0 + 72 - l, y0 + 17 - t_), txt, font=f_, fill=(255, 255, 255, 255))
    ombre = titre.getchannel("A").filter(ImageFilter.GaussianBlur(18)).point(lambda v_: min(255, v_ * 2) * 0.55)
    halo = Image.new("RGBA", (1080, 1920), (8, 16, 32, 0)); halo.putalpha(ombre.convert("L")); halo.alpha_composite(titre); titre = halo
    ov = overlay(vil, 1080, 1920)
    def accroche(t):
        z = 1.0 + 0.06 * t / HOOK                         # léger zoom avant + panoramique vers le sapin
        sh_ = sh / z; sw_ = sh_ * 1080 / 1920
        cxx = (PAN0 + (PAN1 - PAN0) * min(t / HOOK, 1)) * r0
        x_ = min(max(cxx - sw_ / 2, 0), src.width - sw_)
        im = src.resize((1080, 1920), Image.BILINEAR, box=(x_, (src.height - sh_) / 2, x_ + sw_, (src.height + sh_) / 2)).convert("RGBA")
        im.alpha_composite(ov)
        ti = titre.copy(); al = min(t / 0.25, 1)
        if al < 1:
            ti.putalpha(ti.getchannel("A").point(lambda v_: round(v_ * al)))
        im.alpha_composite(ti); return im.convert("RGB")
    def vivant(im, u):                                   # léger zoom pendant qu'un écran reste affiché
        z = 1 + 0.025 * u; w2, h2 = 1080 / z, 1920 / z
        return im.resize((1080, 1920), Image.BILINEAR, box=((1080 - w2) / 2, (1920 - h2) / 2, (1080 + w2) / 2, (1920 + h2) / 2))
    ecrans = cartes + [recap]
    duree = HOOK + n * CARTE + RECAP + END
    mp4 = R / "instagram" / f"reel-soir-{date}.mp4"
    cover = R / "instagram" / f"reel-soir-{date}-cover.jpg"
    audio = opt("--audio")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(FPS), "-i", "-"]
    if audio:
        cmd += ["-i", audio, "-map", "0:v", "-map", "1:a", "-af", f"afade=t=in:d=0.4,afade=t=out:st={duree - 1.6:.2f}:d=1.6",
                "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-t", f"{duree:.2f}", str(mp4)]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    ease = lambda u: u * u * (3 - 2 * u)
    finov = fin(1080, 1920)
    debuts = [HOOK + k * CARTE for k in range(n)] + [HOOK + n * CARTE]
    lens = [CARTE] * n + [RECAP + END]
    prev = None
    for fi in range(round(duree * FPS)):
        t = fi / FPS
        if t < HOOK:
            fr = accroche(t); prev = fr
        else:
            k = max(j for j in range(len(debuts)) if debuts[j] <= t)
            tau = t - debuts[k]
            cur = vivant(ecrans[k], tau / lens[k]) if k < n else ecrans[k]
            if tau < TR:                                   # transition : l'écran suivant glisse depuis la droite
                u = ease(tau / TR); x = round(1080 * (1 - u))
                fr = prev.copy(); fr.paste(prev.crop((0, 0, 1080, 1920)), (-round(1080 * u * 0.35), 0)); fr.paste(cur, (x, 0))
            else:
                fr = cur
            if k == len(ecrans) - 1 and t > duree - END:
                al = min((t - (duree - END)) / 0.4, 1)
                o = finov.copy(); o.putalpha(o.getchannel("A").point(lambda v_: round(v_ * al)))
                fr = fr.convert("RGBA"); fr.alpha_composite(o); fr = fr.convert("RGB")
            if tau >= TR:
                prev = cur
        if fi == round(COVER * FPS):
            fr.save(cover, quality=90)
        pr.stdin.write(fr.tobytes())
    pr.stdin.close(); pr.wait()
    recap.save(R / "instagram" / f"soir-{date}-story.jpg", quality=90)   # story de secours : le récapitulatif
    print(mp4, f"{duree:.1f} s", "avec musique" if audio else "muette")
    print(cover)
    print(R / "instagram" / f"soir-{date}-story.jpg")
    print("CONTROLE", json.dumps({"accroche": 1, "ecrans": [round(d_ + CARTE * 0.6, 1) for d_ in debuts[:n]],
                                   "recap": round(debuts[n] + 1, 1), "fin": round(duree - 0.8, 1)}))
    print("WEBCAM", json.dumps({"heure": vil.get("shot"), "luminosite": round(vil["lum"])}))


if __name__ == "__main__":
    main()
