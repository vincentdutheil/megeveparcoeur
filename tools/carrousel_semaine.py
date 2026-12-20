#!/usr/bin/env python3
"""Carrousel Instagram du dimanche « Météo & neige de la semaine » (5 images 1080x1350 + 1 story 1080x1920).
Usage : python3 tools/carrousel_semaine.py AAAA-MM-JJ (le dimanche) [--cams DOSSIER] [--meteo FICHIER.json] [--neige FICHIER.json]
  1. Couverture : webcam du Mont d'Arbois au coucher du soleil, en plein cadre (Mont Blanc, Mont Joux, Mont Joly nommés),
     titre « Météo & neige de la semaine » et les dates (lundi → dimanche suivants).
  2. La météo de la semaine en altitude (domaine de Megève, ~2 000 m) : temps, min / max, neige prévue, jour par jour.
  3. La neige de la semaine : cumul prévu sur 7 jours et neige au sol, station par station (environ 1 500 m).
  4. Webcam du village de Megève au coucher du soleil, en plein cadre.
  5. « Le bon air de la montagne, chaque matin » + Abonne-toi, sur la webcam du Jaillet au coucher du soleil.
Coucher du soleil : heure donnée par Open-Meteo pour Megève. Si le soleil n'est pas encore couché (été), on prend
le coucher de la veille. Images : /api/webcam?c=…&at=AAAA-MM-JJTHH:MM (archive Skaping, ± 15 min).
Données : /api/meteo (relais Open-Meteo du site), sinon Open-Meteo en direct. --meteo / --neige : réponses brutes
d'Open-Meteo déjà téléchargées (même requêtes que METEO_Q et NEIGE_Q). --cams DOSSIER : DOSSIER/mont-d-arbois.jpg,
village.jpg, jaillet.jpg (tests).
Sorties : instagram/semaine-AAAA-MM-JJ-1.jpg … -5.jpg, instagram/semaine-AAAA-MM-JJ-story.jpg, puis une ligne
« RESUME {...} » (chiffres réels, pour écrire la légende) et « COUCHER {...} » (heure et images utilisées).
Affiche « ATTENTION » si une image manque ou si une donnée est absente."""
import json, sys, pathlib, html, tempfile, datetime as dt, urllib.request, urllib.parse, time
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "tools"))
from story_webcams import WMO, JOURS, MOIS, SOMMETS, deg  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (compatible; megeveparcoeur.fr carrousel)"}
TZ = ZoneInfo("Europe/Paris")
# mêmes points que /api/neige (api/_lib/neige.js) : sommets des domaines ; Demi-Quartier, Cordon et Saint-Nicolas (absents de l API) restent au village
STATIONS = [("Megève", 45.857, 6.617, 2014), ("Combloux", 45.862, 6.568, 1853), ("Praz-sur-Arly", 45.837, 6.571, 2069),
            ("Demi-Quartier", 45.875, 6.632, 1350), ("Cordon", 45.920, 6.600, 1300), ("Saint-Gervais", 45.885, 6.704, 1840),
            ("Saint-Nicolas-de-Véroce", 45.851, 6.722, 1700), ("Les Houches", 45.892, 6.8, 1900),
            ("Les Contamines", 45.812, 6.727, 2450), ("La Giettaz", 45.862, 6.533, 1930),
            ("N.-D.-de-Bellecombe", 45.8, 6.52, 2069), ("Les Saisies", 45.762, 6.531, 1900),
            ("La Clusaz", 45.903, 6.424, 2500), ("Chamonix", 45.923, 6.87, 2765)]
HOME = {"Megève", "Combloux", "Demi-Quartier", "Praz-sur-Arly", "Saint-Gervais", "Saint-Nicolas-de-Véroce"}
# cadrage horizontal des webcams en plein cadre 4:5 (fraction de la largeur de l'image : centre du cadre)
CADRE = {"mont-d-arbois": 458 / 2734, "village": 0.42, "jaillet": 0.3}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read(), r.headers


def open_meteo(params):
    q = urllib.parse.urlencode(params, safe=",")
    err = []
    for essai in range(3):
        for url in ("https://www.megeveparcoeur.fr/api/meteo?" + q, "https://api.open-meteo.com/v1/forecast?" + q):
            try:
                m = json.loads(get(url)[0])
                if not (isinstance(m, dict) and m.get("error")):
                    return m
                err.append(str(m)[:120])
            except Exception as e:
                err.append(f"{url[:40]}… : {e}")
        time.sleep(10)
    sys.exit("ATTENTION : Open-Meteo indisponible, pas de carrousel. " + " | ".join(err[-2:]))


def params_meteo(dim):
    return {"latitude": "45.857,45.826", "longitude": "6.617,6.618", "elevation": "1113,2000",
            "current": "snow_depth", "daily": "weather_code,temperature_2m_max,temperature_2m_min,snowfall_sum,sunset",
            "start_date": str(dim - dt.timedelta(days=1)), "end_date": str(dim + dt.timedelta(days=7)),
            "timezone": "Europe/Paris"}


def params_neige(dim):
    j = lambda i: ",".join(str(s[i]) for s in STATIONS)
    return {"latitude": j(1), "longitude": j(2), "elevation": j(3), "current": "snow_depth", "daily": "snowfall_sum",
            "start_date": str(dim + dt.timedelta(days=1)), "end_date": str(dim + dt.timedelta(days=7)),
            "timezone": "Europe/Paris"}


def coucher(dim, vil):
    """Heure du coucher de soleil à utiliser : celui du dimanche s'il a eu lieu (au moins 5 min avant), sinon la veille."""
    d = vil["daily"]
    now = dt.datetime.now(TZ).replace(tzinfo=None)
    for jour in (dim, dim - dt.timedelta(days=1)):
        k = d["time"].index(str(jour))
        s = dt.datetime.fromisoformat(d["sunset"][k])
        if s + dt.timedelta(minutes=5) <= now:
            return s
    return dt.datetime.fromisoformat(d["sunset"][d["time"].index(str(dim - dt.timedelta(days=1)))])


def images(folder, at, tmp):
    out = {}
    for cid in ("mont-d-arbois", "village", "jaillet"):
        dst = tmp / f"{cid}.jpg"
        try:
            if folder:
                dst.write_bytes((pathlib.Path(folder) / f"{cid}.jpg").read_bytes()); shot = None
            else:
                data, hd = get(f"https://www.megeveparcoeur.fr/api/webcam?c={cid}&at={at:%Y-%m-%dT%H:%M}")
                dst.write_bytes(data); shot = hd.get("X-Shot")
            from PIL import Image
            w, h = Image.open(dst).size
            out[cid] = {"src": dst.as_uri(), "w": w, "h": h, "shot": shot}
        except Exception as e:
            print(f"ATTENTION : webcam {cid} au coucher du soleil indisponible ({e})")
    return out


CSS = """*{box-sizing:border-box;margin:0}
body{width:1080px;height:1350px;overflow:hidden;font-family:Inter,"DejaVu Sans",sans-serif;color:#fff;background:#0a1424;position:relative}
.ph{position:absolute;inset:0;overflow:hidden}.cr{position:absolute;right:24px;top:96px;z-index:5;background:rgba(10,20,36,.6);border-radius:999px;padding:5px 14px;font-size:19px;font-weight:700;color:#fff}.ph img{position:absolute;top:0;height:100%}
.sh{position:absolute;inset:0;background:linear-gradient(180deg,rgba(8,16,32,.55) 0%,rgba(8,16,32,0) 32%,rgba(8,16,32,0) 70%,rgba(8,16,32,.65) 100%)}
.brand{position:absolute;top:46px;left:50px;right:50px;display:flex;align-items:center;gap:16px;font-family:"DejaVu Serif",Georgia,serif;font-size:32px;white-space:nowrap}
.brand img{width:76px;height:76px}.brand .r{margin-left:auto;font-family:Inter,"DejaVu Sans",sans-serif;font-weight:800;font-size:26px;color:#bcd3f2}
.chip{position:absolute;left:40px;bottom:40px;background:rgba(10,20,36,.82);border-radius:999px;padding:10px 22px;font-weight:800;font-size:26px}
.chip b{color:#ffb38a}
.pk{position:absolute;transform:translateX(-50%);text-align:center;white-space:nowrap;font-weight:800;font-size:34px;text-shadow:0 2px 6px rgba(0,0,0,.6)}
.pk i{display:block;width:3px;height:52px;background:#fff;margin:8px auto 0;box-shadow:0 1px 4px rgba(0,0,0,.5)}
h1{font-weight:800;line-height:1.02}
.k{font-size:26px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#ffb38a}
.ft{position:absolute;left:50px;right:50px;bottom:40px;display:flex;justify-content:space-between;font-size:22px;font-weight:600;color:#bcd3f2}
.ft b{color:#fff;font-weight:800}"""


def brand(right=""):
    return (f'<div class="brand"><img src="{(R / "img/logo-rond.png").as_uri()}">Megève par cœur'
            f'<span class="r">{html.escape(right)}</span></div>')


def photo(c, cid, H=1350, W=1080):
    """Webcam en plein cadre (hauteur entière), cadrée autour de CADRE[cid] ; renvoie le HTML et la fonction de position."""
    sc = H / c["h"]
    iw = c["w"] * sc
    left = min(max(CADRE.get(cid, .5) * iw - W / 2, 0), iw - W)
    pos = lambda x, y: (x * sc - left, y * sc)
    return (f'<div class="ph"><img src="{c["src"]}" style="left:{-left:.0f}px;width:{iw:.0f}px"></div>'
            f'<div class="cr">© webcam Skaping</div>'), pos


def periode(lun, dim):
    if lun.month == dim.month:
        return f"du {lun.day} au {dim.day} {MOIS[dim.month - 1]}"
    return f"du {lun.day} {MOIS[lun.month - 1]} au {dim.day} {MOIS[dim.month - 1]}"


def hh(t):
    return f"{t.hour}h{t.minute:02d}"


def slide_couv(c, per, cou):
    ph, pos = photo(c, "mont-d-arbois")
    cfg = SOMMETS["mont-d-arbois"]
    sx, sy = c["w"] / cfg["ref"][0], c["h"] / cfg["ref"][1]
    pk = ""
    for nom, x, y in cfg["pics"]:
        X, Y = pos(x * sx, y * sy)
        if 60 < X < 1020:
            pk += f'<div class="pk" style="left:{X:.0f}px;top:{Y - 110:.0f}px">{html.escape(nom)}<i></i></div>'
    return f"""<style>{CSS}
.t{{position:absolute;bottom:130px;left:0;right:0;text-align:center;text-shadow:0 3px 12px rgba(0,0,0,.5)}}
.t h1{{font-size:88px}}.t .p{{font-size:40px;font-weight:800;margin-top:14px}}
.sb{{position:absolute;left:0;right:0;bottom:0;height:620px;background:linear-gradient(180deg,rgba(8,16,32,0),rgba(8,16,32,.72))}}</style>
{ph}<div class="sh"></div><div class="sb"></div>{brand()}
<div class="t"><div class="k">Chaque dimanche</div><h1>Météo &amp; neige<br>de la semaine</h1><div class="p">{html.escape(per)}</div></div>
{pk}<div class="chip">🌅 Coucher de soleil au Mont d'Arbois · <b>{hh(cou)}</b></div>"""


def slide_meteo(vil, top, jours):
    # Règle de Vincent (11/12/2026) : météo EN ALTITUDE (domaine de Megève, ~2 000 m), pas celle du village
    d = top["daily"]
    rows = ""
    for j in jours:
        k = d["time"].index(str(j))
        emo, lab = WMO.get(d["weather_code"][k], ("🌡️", "—"))
        sn = d["snowfall_sum"][k] or 0
        neige = f'<b class="n">❄️ +{round(sn)} cm</b>' if sn >= 0.5 else '<b class="n z">—</b>'
        rows += (f'<div class="rw"><span class="j">{JOURS[j.weekday()].capitalize()} {j.day}</span><span class="e">{emo}</span>'
                 f'<span class="l">{html.escape(lab)}</span><span class="tp">{deg(d["temperature_2m_min"][k])} / '
                 f'{deg(d["temperature_2m_max"][k])}</span>{neige}</div>')
    return f"""<style>{CSS}
h1{{position:absolute;top:150px;left:50px;font-size:64px}}.sub{{position:absolute;top:228px;left:50px;font-size:28px;font-weight:700;color:#bcd3f2}}
.tb{{position:absolute;top:300px;left:40px;right:40px;display:grid;gap:12px}}
.rw{{display:grid;grid-template-columns:225px 72px 1fr 165px 240px;align-items:center;background:#fff;color:#0c1a34;border-radius:22px;padding:0 24px;height:118px}}
.j{{font-size:34px;font-weight:800}}.e{{font-size:54px}}.l{{font-size:25px;font-weight:700;color:#55657e;line-height:1.1;padding-right:8px}}
.tp{{font-size:34px;font-weight:800;color:#1f4f9a}}.n{{font-size:30px;font-weight:800;text-align:right;color:#1f4f9a}}
.n.s{{font-size:22px;color:#55657e}}.n.z{{color:#b5bfcf}}</style>
{brand("Météo de la semaine")}<h1>La météo en altitude</h1><div class="sub">Domaine de Megève · ~2 000 m · prévisions jour par jour</div>
<div class="tb">{rows}</div><div class="ft"><span>Prévisions Open-Meteo · ~2 000 m</span><b>megeveparcoeur.fr</b></div>"""


def slide_neige(st, nei):
    items = []
    for i, s in enumerate(st):
        x = nei[i]
        prevu = sum(v or 0 for v in x["daily"]["snowfall_sum"])
        sol = round((x["current"].get("snow_depth") or 0) * 100)
        items.append((s[0], prevu, sol))
    items.sort(key=lambda t: -t[1])
    rows = ""
    for i, (nom, prevu, sol) in enumerate(items[:10]):
        cls = "rw h" if nom in HOME else "rw"
        rows += (f'<div class="{cls}"><span class="nm"><i>{i + 1}.</i> {html.escape(nom)}</span>'
                 f'<span class="so">{sol} cm</span><b>{"+" + str(round(prevu)) + " cm" if prevu >= 0.5 else "—"}</b></div>')
    return f"""<style>{CSS}
h1{{position:absolute;top:150px;left:50px;font-size:64px}}.sub{{position:absolute;top:228px;left:50px;font-size:28px;font-weight:700;color:#bcd3f2}}
.hd{{position:absolute;top:290px;left:40px;right:40px;display:grid;grid-template-columns:1fr 190px 200px;padding:0 26px;font-size:21px;font-weight:800;color:#bcd3f2;text-transform:uppercase;letter-spacing:.05em}}
.hd span:nth-child(n+2){{text-align:right}}
.tb{{position:absolute;top:330px;left:40px;right:40px;display:grid;gap:9px}}
.rw{{display:grid;grid-template-columns:1fr 190px 200px;align-items:center;background:rgba(255,255,255,.1);border-radius:18px;padding:0 26px;height:84px}}
.rw.h{{background:#fff;color:#0c1a34}}.nm{{font-size:32px;font-weight:800}}.nm i{{font-style:normal;color:#7f93b4;margin-right:6px}}
.so{{text-align:right;font-size:28px;font-weight:700;opacity:.8}}.rw b{{text-align:right;font-size:38px;font-weight:800;color:#7cc4ff}}.rw.h b{{color:#1f4f9a}}</style>
{brand("Neige de la semaine")}<h1>La neige de la semaine</h1><div class="sub">Cumul prévu sur 7 jours · vers 1 500 m · en blanc : chez nous</div>
<div class="hd"><span>Station</span><span>Au sol</span><span>Prévu</span></div><div class="tb">{rows}</div>
<div class="ft"><span>Open-Meteo · neige au sol estimée par le modèle</span><b>megeveparcoeur.fr</b></div>""", items


def slide_village(c, cou):
    ph, _ = photo(c, "village")
    return f"""<style>{CSS}</style>{ph}<div class="sh"></div>{brand()}
<div class="chip">🌅 Le village de Megève au coucher du soleil · <b>{hh(cou)}</b></div>"""


def slide_fin(c):
    ph, _ = photo(c, "jaillet") if c else ("", None)
    return f"""<style>{CSS}
.v{{position:absolute;inset:0;background:rgba(10,20,36,.5)}}
.c{{position:absolute;top:0;bottom:0;left:60px;right:60px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:34px}}
.c h1{{font-size:84px}}.b{{background:#fff;color:#0c1a34;border-radius:999px;padding:24px 56px;font-size:58px;font-weight:800}}
.c p{{font-size:40px;font-weight:700;color:#bcd3f2;line-height:1.25}}.c .u{{font-size:40px;font-weight:800;color:#fff}}</style>
{ph}<div class="v"></div>{brand()}
<div class="c"><h1>Le bon air de la montagne,<br>chaque matin</h1><div class="b">+ Abonne-toi</div>
<p>Webcams et météo de Megève<br>tous les matins à 9h</p><div class="u">@megeveparcoeur</div></div>"""


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    dim = dt.date.fromisoformat(a[0])
    if dim.weekday() != 6:
        print("ATTENTION : la date donnée n'est pas un dimanche")
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    m = json.loads(pathlib.Path(opt("--meteo")).read_text()) if opt("--meteo") else open_meteo(params_meteo(dim))
    nei = json.loads(pathlib.Path(opt("--neige")).read_text()) if opt("--neige") else open_meteo(params_neige(dim))
    if not (isinstance(m, list) and len(m) == 2 and isinstance(nei, list) and len(nei) == len(STATIONS)):
        sys.exit("ATTENTION : réponse Open-Meteo inattendue")
    vil, top = m
    jours = [dim + dt.timedelta(days=i) for i in range(1, 8)]
    cou = coucher(dim, vil)
    tmp = pathlib.Path(tempfile.mkdtemp())
    cams = images(opt("--cams"), cou, tmp)
    if "mont-d-arbois" not in cams or "village" not in cams:
        sys.exit("ATTENTION : webcams du coucher de soleil indisponibles, pas de carrousel")
    per = periode(jours[0], jours[-1])
    s3, items = slide_neige(STATIONS, nei)
    slides = [slide_couv(cams["mont-d-arbois"], per, cou), slide_meteo(vil, top, jours), s3,
              slide_village(cams["village"], cou), slide_fin(cams.get("jaillet"))]
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1080, "height": 1350})
        for i, s in enumerate(slides, 1):
            f = tmp / f"s{i}.html"; f.write_text("<!DOCTYPE html><meta charset=utf-8>" + s, encoding="utf-8")
            pg.goto(f.as_uri()); pg.wait_for_timeout(400)
            png = tmp / f"s{i}.png"; pg.screenshot(path=str(png))
            dst = R / "instagram" / f"semaine-{dim}-{i}.jpg"
            from PIL import Image
            Image.open(png).convert("RGB").save(dst, quality=90)
            out.append(dst)
        # story : la couverture entière, sur fond bleu nuit uni
        st = tmp / "story.html"
        st.write_text(f"""<!DOCTYPE html><meta charset=utf-8><style>*{{margin:0}}body{{width:1080px;height:1920px;background:#0a1424;
position:relative;font-family:Inter,"DejaVu Sans",sans-serif;color:#fff}}
img.c{{position:absolute;top:240px;left:60px;width:960px;border-radius:28px;box-shadow:0 18px 40px rgba(0,0,0,.45)}}
.u{{position:absolute;bottom:200px;left:0;right:0;text-align:center;font-size:40px;font-weight:800}}
.u small{{display:block;font-size:28px;font-weight:700;color:#bcd3f2;margin-bottom:10px}}</style>
<img class="c" src="{out[0].as_uri()}"><div class="u"><small>Nouvelle publication · faites glisser →</small>@megeveparcoeur</div>""",
                      encoding="utf-8")
        pg.set_viewport_size({"width": 1080, "height": 1920}); pg.goto(st.as_uri()); pg.wait_for_timeout(400)
        pg.screenshot(path=str(tmp / "story.png")); b.close()
    from PIL import Image
    Image.open(tmp / "story.png").convert("RGB").save(R / "instagram" / f"semaine-{dim}-story.jpg", quality=90)
    for f in out:
        print(f)
    print(R / "instagram" / f"semaine-{dim}-story.jpg")
    d = top["daily"]
    dv = vil["daily"]
    resume = {"altitude_m": 2000, "periode": per, "coucher": hh(cou), "coucher_jour": str(cou.date()),
              "jours": [{"date": str(j), "temps": WMO.get(d["weather_code"][d["time"].index(str(j))], ("", "—"))[1],
                         "min": round(d["temperature_2m_min"][d["time"].index(str(j))]),
                         "max": round(d["temperature_2m_max"][d["time"].index(str(j))]),
                         "neige_altitude_cm": round(d["snowfall_sum"][d["time"].index(str(j))] or 0),
                         "neige_village_cm": round(dv["snowfall_sum"][dv["time"].index(str(j))] or 0)} for j in jours],
              "neige_sol_sommet_cm": round((top["current"].get("snow_depth") or 0) * 100),
              "stations": [{"station": n, "prevu_7j_cm": round(p), "sol_cm": s} for n, p, s in items]}
    print("RESUME", json.dumps(resume, ensure_ascii=False))
    print("COUCHER", json.dumps({k: v.get("shot") for k, v in cams.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
