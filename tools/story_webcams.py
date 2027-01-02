#!/usr/bin/env python3
"""Story Instagram quotidienne « Ce matin à Megève » : 3 webcams + météo du jour.
Usage : python3 tools/story_webcams.py AAAA-MM-JJ [--meteo FICHIER.json] [--cams DOSSIER] [--apres HH:MM] [--reel [--audio MP3] [--ouverture CAM]]
       python3 tools/story_webcams.py AAAA-MM-JJ --apercu FICHIER.jpg
  --apercu FICHIER.jpg : ne fabrique pas de reel ; montre côte à côte les ouvertures plein écran possibles (début et fin du
    panoramique de chaque webcam), pour choisir à l'œil la plus belle image du matin (demande de Vincent, 15/12/2026).
  --ouverture CAM : webcam de l'ouverture (village, mont-d-arbois ou jaillet) ; sans elle, choix automatique.
  --apres HH:MM : n'utiliser que des images prises à HH:MM ou après (attend jusqu'à 12 min si besoin).
  - Météo en haut, puis les webcams (dans cet ordre) : village de Megève, Mont d'Arbois, sommet du Jaillet,
    lues via https://www.megeveparcoeur.fr/api/webcam?c=… (dernière image Skaping + heure de prise de vue).
    --cams DOSSIER : utiliser DOSSIER/village.jpg, mont-d-arbois.jpg, jaillet.jpg (tests, ou images déjà téléchargées).
  - Météo : Open-Meteo, EN ALTITUDE, en haut du Mont d'Arbois (1 840 m ; Vincent, 16/12/2026 : tout le reel au même endroit) : temps et température du moment,
    min/max du jour, prévisions des 3 jours suivants, neige au sol (estimation du modèle). Le village (1 113 m) ne sert
    plus qu'au résumé (temperature_village).
    --meteo FICHIER.json : réponse brute d'Open-Meteo (tableau de 2 lieux) déjà téléchargée (ex. via WebFetch).
Sortie : instagram/webcams-AAAA-MM-JJ-story.jpg (1080x1920, fond bleu nuit uni), puis un résumé
et une ligne « TAGS {...} » : centre vertical (0-1) de chaque webcam, pour placer les identifications.
Option --reel [--audio MUSIQUE.mp3] : crée aussi instagram/reel-webcams-AAAA-MM-JJ.mp4 (1080x1920, 12 s, 30 i/s :
ouverture en plein écran sur la webcam du Mont d'Arbois (panoramique du Mont-Blanc au Mont Joly, sommets nommés),
 qui se dézoome, la météo apparaissant en haut,
 pour laisser apparaître les 3 webcams ensemble (village, Mont d'Arbois, Jaillet), chacune avec un lent panoramique
 (une partie du panorama) ; pour finir « Belle journée à tous ! » et l'invitation à s'abonner)
et instagram/reel-webcams-AAAA-MM-JJ-cover.jpg. Dès la 1re image : température et neige au sol
en haut du Mont d'Arbois, avec l'écart depuis la veille seulement s'il n'est pas nul (ligne NUIT ; RESUME : mont_arbois_neige_sol_cm,
mont_arbois_neige_sol_ecart_veille_cm ; pour la légende, le même chiffre : neige_sol_sommet_cm, neige_sol_ecart_veille_cm ;
RESUME : mont_arbois_temperature). Plus de neige « de la nuit » ni de « stable » (Vincent, 22/12/2026 : pas fiable, le bulletin
n'est souvent pas mis à jour le matin). Avec --audio, la musique est la bande-son (fondu à la fin).
Neige au sol : bulletin officiel de la station (Vincent, 16/12/2026), comparé au dernier relevé de la veille ;
à défaut, estimation Open-Meteo. RESUME : neige_source, consigne_nuit.
Affiche « ATTENTION » si une webcam manque, est trop sombre (nuit) ou si l'image est trop ancienne."""
import json, sys, pathlib, html, tempfile, datetime as dt, urllib.request, subprocess
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright
from PIL import Image, ImageStat, ImageDraw, ImageFont, ImageChops

R = pathlib.Path(__file__).resolve().parent.parent
CAMS = [("village", "Village de Megève", "Megève", "#1f3d7a"),
        ("mont-d-arbois", "Mont d'Arbois", "Megève", "#1f3d7a"),
        ("jaillet", "Sommet du Jaillet", "Le Jaillet", "#5b4a86")]
UA = {"User-Agent": "Mozilla/5.0 (compatible; megeveparcoeur.fr story)"}
METEO_URL = ("https://api.open-meteo.com/v1/forecast?latitude=45.857,45.8545&longitude=6.617,6.644&elevation=1113,1840"
             "&current=temperature_2m,weather_code,snow_depth"
             "&daily=weather_code,temperature_2m_max,temperature_2m_min,snowfall_sum,precipitation_probability_max"
             "&forecast_days=4&timezone=Europe%2FParis")
# Neige tombée depuis la veille au soir (18h) et température EN HAUT DU MONT D'ARBOIS (1 840 m), pour l'ouverture du reel
# (demande de Vincent, 14/12/2026). Cumul horaire « snowfall » d'Open-Meteo (plus fiable que l'écart de neige au sol, qui tasse).
NUIT_URL = ("https://api.open-meteo.com/v1/forecast?latitude=45.8545&longitude=6.644&elevation=1840"
            "&current=temperature_2m&hourly=snowfall&past_days=1&forecast_days=1&timezone=Europe%2FParis")
# Neige au sol AU SOMMET DU MONT D'ARBOIS (1 840 m, même point que METEO_URL) maintenant et hier à la même heure : l'écart affiché dès la 1re image
SOL_ARBOIS_URL = ("https://api.open-meteo.com/v1/forecast?latitude=45.8545&longitude=6.644&elevation=1840"
           "&current=snow_depth&hourly=snow_depth&past_days=1&forecast_days=1&timezone=Europe%2FParis")
VEILLE_SOIR = 18                                # heure de « la veille au soir »
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
JC = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
WMO = {0: ("☀️", "Grand soleil"), 1: ("🌤️", "Plutôt ensoleillé"), 2: ("⛅", "Éclaircies"), 3: ("☁️", "Couvert"),
       45: ("🌫️", "Brouillard"), 48: ("🌫️", "Brouillard givrant"), 51: ("🌦️", "Bruine légère"), 53: ("🌦️", "Bruine"),
       55: ("🌧️", "Bruine forte"), 56: ("🌧️", "Bruine verglaçante"), 57: ("🌧️", "Bruine verglaçante"),
       61: ("🌧️", "Pluie faible"), 63: ("🌧️", "Pluie"), 65: ("🌧️", "Forte pluie"), 66: ("🌧️", "Pluie verglaçante"),
       67: ("🌧️", "Pluie verglaçante"), 71: ("🌨️", "Neige faible"), 73: ("🌨️", "Neige"), 75: ("❄️", "Forte neige"),
       77: ("🌨️", "Grains de neige"), 80: ("🌦️", "Averses"), 81: ("🌧️", "Averses"), 82: ("⛈️", "Fortes averses"),
       85: ("🌨️", "Averses de neige"), 86: ("❄️", "Fortes averses de neige"), 95: ("⛈️", "Orages"),
       96: ("⛈️", "Orages et grêle"), 99: ("⛈️", "Orages et grêle")}


def meteo_json():
    """Météo Open-Meteo, d'abord via le relais du site (/api/meteo, interrogé depuis Vercel),
    puis en direct. Le direct échoue souvent dans le cloud : quota quotidien de l'IP partagée épuisé (429)."""
    import time
    q = METEO_URL.split("?", 1)[1]
    erreurs = []
    for essai in range(3):
        for url in ("https://www.megeveparcoeur.fr/api/meteo?" + q, METEO_URL):
            try:
                m = json.loads(get(url)[0])
                if isinstance(m, list) and len(m) >= 2:
                    return m
                erreurs.append(f"{url[:40]}… : réponse inattendue {str(m)[:120]}")
            except Exception as e:
                erreurs.append(f"{url[:40]}… : {e}")
        time.sleep(15)
    sys.exit("ATTENTION : météo indisponible, pas de reel. " + " | ".join(erreurs[-2:]))


def nuit(date):
    """Température actuelle et neige tombée depuis la veille à 18h en haut du Mont d'Arbois. None si indisponible."""
    q = NUIT_URL.split("?", 1)[1]
    for url in ("https://www.megeveparcoeur.fr/api/meteo?" + q, NUIT_URL):
        try:
            m = json.loads(get(url)[0])
            if isinstance(m, list):
                m = m[0]
            h, cur = m["hourly"], m["current"]
            debut = f"{date - dt.timedelta(days=1)}T{VEILLE_SOIR:02d}:00"
            fin = cur["time"][:13] + ":00"          # cumul horaire : la valeur de HH:00 couvre l'heure qui précède
            cm = sum(v or 0 for t, v in zip(h["time"], h["snowfall"]) if debut < t <= fin)
            return {"temperature": cur["temperature_2m"], "neige_cm": round(cm, 1), "depuis": debut, "jusqu_a": fin}
        except Exception as e:
            print(f"ATTENTION : neige de la nuit indisponible via {url[:40]}… ({e})")
    return None


def sol_veille(adresse=SOL_ARBOIS_URL):
    """Neige au sol (cm ; en haut du Mont d'Arbois) maintenant et écart avec la veille à la même heure. None si indisponible."""
    q = adresse.split("?", 1)[1]
    for url in ("https://www.megeveparcoeur.fr/api/meteo?" + q, adresse):
        try:
            m = json.loads(get(url)[0])
            if isinstance(m, list):
                m = m[0]
            cur = m["current"]
            hier = dt.datetime.fromisoformat(cur["time"]) - dt.timedelta(days=1)
            avant = dict(zip(m["hourly"]["time"], m["hourly"]["snow_depth"]))[hier.strftime("%Y-%m-%dT%H:00")]
            sol, avant = round(cur["snow_depth"] * 100), round(avant * 100)
            return {"sol_cm": sol, "hier_cm": avant, "ecart_cm": sol - avant}
        except Exception as e:
            print(f"ATTENTION : écart de neige au sol indisponible via {url[:40]}… ({e})")
    return None


def releve_station(date):
    """Mesure de la station au sommet du Mont d'Arbois (bulletin officiel, via le site) : même source que la page /neige/.
    ecart_cm = écart avec le dernier relevé de la veille (None s'il manque) ; nuit_cm = neige tombée cette nuit d'après la
    station (dernière chute datée d'aujourd'hui, sinon hausse depuis hier ; None si elle n'en signale pas). None si indisponible."""
    try:
        m = json.loads(get("https://www.megeveparcoeur.fr/api/neige?point=mont-d-arbois")[0])
        cm, alt = int(m["cm"]), int(m["alt"])
        if m["date"] != str(date):
            raise ValueError(f"relevé du {m['date']}")
        v, ch = m.get("veille"), m.get("chute")
        ecart = cm - v["cm"] if v else None
        nuit_cm = ch["cm"] if ch and ch["date"] == str(date) else ecart if ecart and ecart > 0 else None
        return {"sol_cm": cm, "hier_cm": v["cm"] if v else None, "ecart_cm": ecart, "alt": alt, "nuit_cm": nuit_cm, "mesure": True}
    except Exception as e:
        print(f"ATTENTION : relevé de la station indisponible, estimation du modèle à la place ({e})")
        return None


def texte_nuit(nu):
    """« +5 cm » (station), « ≈ +3 cm » (modèle, la station n'a encore rien signalé) ou « pas de neige » (Vincent, 15/12/2026)."""
    n, s = nu["neige_cm"], nu.get("sol") or {}
    if s.get("nuit_cm"):
        return f"+{s['nuit_cm']} cm"
    return ("≈ " if s.get("mesure") else "") + f"+{max(1, round(n))} cm" if n >= 0.5 else "pas de neige"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return r.read(), r.headers


def espace(n):
    return f"{n:,}".replace(",", " ")


def deg(v):
    n = round(v)
    return ("−" if n < 0 else "") + f"{abs(n)}°"


def cams(folder, tmp, apres=None):
    """apres = "HH:MM" : attendre (jusqu'à 12 min) que chaque webcam ait une image prise à cette heure ou après."""
    import time
    out = []
    for cid, title, vil, col in CAMS:
        dst = tmp / f"{cid}.jpg"
        shot = None
        try:
            if folder:
                dst.write_bytes((pathlib.Path(folder) / f"{cid}.jpg").read_bytes())
            else:
                for essai in range(13):
                    data, hd = get(f"https://www.megeveparcoeur.fr/api/webcam?c={cid}&t={int(time.time())}")
                    shot = hd.get("X-Shot")
                    if not apres or not shot or shot[11:16] >= apres or essai == 12:
                        break
                    time.sleep(60)
                if apres and shot and shot[11:16] < apres:
                    print(f"ATTENTION : {title} : pas encore d'image de {apres} (dernière : {shot[11:16]})")
                dst.write_bytes(data)
            im = Image.open(dst).convert("L"); lum = ImageStat.Stat(im).mean[0]
        except Exception as e:
            print(f"ATTENTION : webcam {title} indisponible ({e})"); out.append(None); continue
        out.append({"id": cid, "t": title, "v": vil, "c": col, "src": dst.as_uri(), "shot": shot, "lum": lum})
    return out


# Vincent, 02/01/2027 : PLUS AUCUN CHIFFRE DE NEIGE (ni neige au sol, ni écart avec la veille, ni neige prévue) :
# les données n'étaient pas fiables (+4 cm annoncés alors qu'il était tombé au moins 50 cm). Température et webcams seulement.
SANS_NEIGE = True


def page(date, cs, m, arbois=None):
    """arbois = releve_station() ou, à défaut, sol_veille(SOL_ARBOIS_URL) : neige au sol en haut du Mont d'Arbois, le même chiffre que l'encadré d'ouverture."""
    e = lambda s: html.escape(str(s))
    vil, top = m[0], m[1]
    # Règle de Vincent (11/12/2026) : on donne la météo EN ALTITUDE, pas celle du village ;
    # depuis le 16/12/2026 : en haut du Mont d'Arbois (1 840 m), comme l'encadré d'ouverture
    d = top["daily"]
    code = top["current"]["weather_code"]; emo, lab = WMO.get(code, ("🌡️", "—"))
    # Un seul chiffre de neige au sol dans tout le reel (Vincent, 16/12/2026) : celui du Mont d'Arbois, comme l'ouverture
    # (avant : 59 cm à 1 830 m sur le 1er écran, 66 cm à ~2 000 m sur le 2e). Repli sur le modèle, au même endroit, si la donnée manque.
    sol = arbois["sol_cm"] if arbois else round((top["current"].get("snow_depth") or 0) * 100)
    sol_lieu = f"En haut du Mont d'Arbois · {espace(arbois.get("alt", 1840))} m" if arbois else "En haut du Mont d'Arbois · 1 840 m"
    neige0 = d["snowfall_sum"][0] or 0
    blocks = ""
    for c in cs:
        if not c:
            continue
        hh = f'<span class="h">{e(c["shot"][11:16].replace(":", "h"))}</span>' if c.get("shot") else ""
        blocks += (f'<div class="cam"><img src="{c["src"]}"><span class="lb"><b style="background:{c["c"]}">{e(c["v"])}</b>'
                   f'{e(c["t"])}</span>{hh}</div>')
    prev = ""
    for k in range(1, 4):
        dd = dt.date.fromisoformat(d["time"][k]); pe, pl = WMO.get(d["weather_code"][k], ("🌡️", "—"))
        sn = d["snowfall_sum"][k] or 0
        sn_s = f'<i>❄️ +{round(sn)} cm</i>' if sn >= 0.5 else '<i class="z">pas de neige</i>'
        if SANS_NEIGE:
            sn_s = f'<i class="z">{e(WMO.get(d["weather_code"][k], ("", ""))[1])}</i>'
        prev += (f'<div class="d"><span class="j">{JC[dd.weekday()]} {dd.day}</span><span class="pe">{pe}</span>'
                 f'<span class="t">{deg(d["temperature_2m_min"][k])} / {deg(d["temperature_2m_max"][k])}</span>{sn_s}</div>')
    jour = f"{JOURS[date.weekday()].capitalize()} {date.day} {MOIS[date.month-1]}"
    n0 = f' · ❄️ +{round(neige0)} cm' if neige0 >= 0.5 and not SANS_NEIGE else ""
    sol_div = "" if SANS_NEIGE else (f'<div class="sol"><span>❄️ Neige au sol en altitude<br><small>{sol_lieu} · '
               f'{"bulletin de la station" if arbois and arbois.get("mesure") else "estimation"}</small></span><b>{sol} cm</b></div>')
    html_s = f"""<!DOCTYPE html><meta charset=utf-8><style>
*{{box-sizing:border-box;margin:0}}
body{{width:1080px;height:1920px;overflow:hidden;background:#0a1424;color:#fff;font-family:Inter,"DejaVu Sans",sans-serif;position:relative}}
.brand{{position:absolute;top:120px;left:40px;right:40px;display:flex;align-items:center;gap:18px;font-family:"DejaVu Serif",Georgia,serif;font-size:34px}}
.brand img{{width:84px;height:84px}}.brand .dt{{margin-left:auto;font-family:Inter,"DejaVu Sans",sans-serif;font-weight:800;font-size:28px;color:#bcd3f2}}
h1{{position:absolute;top:228px;left:40px;right:40px;font-size:62px;font-weight:800;line-height:1}}
h1 small{{font-size:30px;font-weight:700;color:#ff8a97;margin-left:14px;letter-spacing:.02em}}
.cams{{position:absolute;top:var(--ct);left:40px;right:40px;display:grid;gap:16px}}
.cam{{position:relative;height:280px;border-radius:26px;overflow:hidden;background:#16243d;box-shadow:0 14px 30px rgba(0,0,0,.4)}}
.cam img{{width:100%;height:100%;object-fit:cover;display:block}}
.lb{{position:absolute;left:16px;bottom:16px;display:flex;align-items:center;gap:10px;background:rgba(10,20,36,.82);
padding:8px 18px 8px 8px;border-radius:999px;font-weight:800;font-size:28px}}
.lb b{{font-size:20px;text-transform:uppercase;letter-spacing:.05em;padding:6px 12px;border-radius:999px}}
.h{{position:absolute;right:16px;top:16px;background:rgba(10,20,36,.82);font-weight:800;font-size:24px;padding:6px 14px;border-radius:999px}}
.met{{position:absolute;top:318px;left:40px;right:40px;background:#fff;color:#0c1a34;border-radius:28px;padding:26px 30px;box-shadow:0 14px 30px rgba(0,0,0,.4)}}
.now{{display:grid;grid-template-columns:auto 1fr auto;gap:22px;align-items:center}}
.big{{font-size:96px;line-height:1}}.lab{{font-size:36px;font-weight:800;line-height:1.1}}
.lab small{{display:block;font-size:26px;font-weight:700;color:#55657e;margin-top:6px}}
.tp{{font-size:84px;font-weight:800;color:#1f4f9a;line-height:1}}
.sol{{margin-top:20px;display:flex;justify-content:space-between;align-items:center;background:#eef2f8;border-radius:18px;padding:14px 22px;font-size:27px;font-weight:700;color:#55657e}}
.sol b{{font-size:44px;color:#0c1a34}}
.prev{{margin-top:18px;display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}
.d{{background:#0c1a34;color:#fff;border-radius:18px;padding:12px 8px;text-align:center;display:grid;gap:4px}}
.j{{font-weight:800;font-size:24px;text-transform:uppercase;color:#bcd3f2}}.pe{{font-size:46px;line-height:1.1}}
.t{{font-weight:800;font-size:28px}}.d i{{font-style:normal;font-weight:800;font-size:22px;color:#bcd3f2}}.d i.z{{opacity:.6;font-weight:700}}
.ft{{position:absolute;top:1702px;left:40px;right:40px;text-align:center}}
.ft .s{{font-size:21px;font-weight:600;color:#bcd3f2}}.ft .u{{font-size:32px;font-weight:800;margin-top:6px}}
</style>
<div class="brand"><img src="{(R/'img/logo-rond.png').as_uri()}">Megève par cœur<span class="dt">{e(jour)}</span></div>
<h1>Ce matin à Megève<small>📍 en direct</small></h1>
<div class="cams">{blocks}</div>
<div class="met"><div class="now"><span class="big">{emo}</span>
<span class="lab">{e(lab)}<small>Mont d'Arbois, 1 840 m · aujourd'hui {deg(d["temperature_2m_min"][0])} / {deg(d["temperature_2m_max"][0])}{n0}</small></span>
<span class="tp">{deg(top["current"]["temperature_2m"])}</span></div>
{sol_div}
<div class="prev">{prev}</div></div>
<div class="ft"><div class="s">Webcams Skaping · prévisions Open-Meteo en haut du Mont d'Arbois (1 840 m)</div><div class="u">megeveparcoeur.fr</div></div>"""
    resume = {"altitude_m": 1840, "meteo_lieu": "en haut du Mont d'Arbois, 1 840 m", "temps": lab, "temperature": round(top["current"]["temperature_2m"]),
              "temperature_village": round(vil["current"]["temperature_2m"]),
              "min": round(d["temperature_2m_min"][0]), "max": round(d["temperature_2m_max"][0]),
              "neige_aujourdhui_cm": round(neige0), "neige_sol_sommet_cm": sol, "neige_sol_lieu": sol_lieu,
              "previsions": [{"date": d["time"][k], "temps": WMO.get(d["weather_code"][k], ("", "—"))[1],
                              "min": round(d["temperature_2m_min"][k]), "max": round(d["temperature_2m_max"][k]),
                              "neige_cm": round(d["snowfall_sum"][k] or 0)} for k in range(1, 4)]}
    if SANS_NEIGE:
        for k in ("neige_aujourdhui_cm", "neige_sol_sommet_cm", "neige_sol_lieu"):
            resume.pop(k)
        for pv in resume["previsions"]:
            pv.pop("neige_cm")
    return html_s, resume


# ------------------------------------------------------------------ reel
FPS, DUREE, END = 30, 12.0, 2.8                 # i/s, durée totale du reel, durée de la carte de fin (s)
PAN = 0.5                                       # panoramique : au plus une demi-largeur de bande sur tout le reel
ZOOM_CAM = "mont-d-arbois"                      # webcam de l'ouverture en plein écran
ZOOM_HOLD, ZOOM_OUT = 2.4, 1.5                  # plein écran (s), puis durée du dézoom (s)
# Sommets nommés (comme sur Skaping), en pixels d'une image de référence 2734x720 de la webcam
SOMMETS = {"mont-d-arbois": {"ref": (2734, 720), "pan": (270, 560),   # plein écran : du Mont-Blanc vers le Mont Joly
                             "pics": [("Mont Blanc", 270, 240), ("Mont Joux", 641, 293), ("Mont Joly", 689, 252)]},
           "village": {"ref": (1777, 720), "pan": (520, 760), "pics": []},
           "jaillet": {"ref": (3868, 720), "pan": (1040, 1400), "pics": []}}   # village : de l'église vers le sapin ; Jaillet : du Mont-Blanc vers le soleil levant
# Règle de Vincent (11/12/2026) : gros brouillard au Mont d'Arbois ET neige sur la place du village
# -> le reel s'ouvre sur la webcam de la place du village. Seuils calibrés sur les images de 8h30
# du 20/11 au 10/12/2026 (brouillard : contraste < 25 et détails < 0,7 ; neige : sol >= 80 et >= 0,72 x l'image).


def _pct(hist, q):
    n, acc = sum(hist), 0
    for i, v in enumerate(hist):
        acc += v
        if acc >= q * n:
            return i
    return 255


def brouillard(path):
    """Gros brouillard sur la webcam du Mont d'Arbois : le paysage lointain n'a presque plus de contraste."""
    im = Image.open(path).convert("L")
    w, h = im.size
    b = im.crop((0, int(h * .28), int(w * .66), int(h * .45)))
    hi = b.histogram()
    contraste = _pct(hi, .95) - _pct(hi, .05)
    details = ImageStat.Stat(ImageChops.difference(b.crop((1, 0, b.width, b.height)), b.crop((0, 0, b.width - 1, b.height)))).mean[0]
    return contraste < 25 and details < 0.7, {"contraste": contraste, "details": round(details, 2)}


def neige_place(path):
    """Neige sur la place du village : le sol (bas gauche de l'image) est nettement clair."""
    im = Image.open(path).convert("L")
    w, h = im.size
    sol = _pct(im.crop((0, int(h * .72), int(w * .62), h)).histogram(), .5)
    tout = max(_pct(im.histogram(), .5), 1)
    return sol >= 80 and sol / tout >= 0.72, {"sol": sol, "rapport": round(sol / tout, 2)}


def apercu(ok, dst):
    """Planche des ouvertures possibles : pour chaque webcam, le cadrage plein écran au début et à la fin du panoramique."""
    o = Image.new("RGB", (len(ok) * 820, 720), (10, 20, 36))
    d = ImageDraw.Draw(o)
    for i, c in enumerate(ok):
        im = Image.open(c["src"].replace("file://", "")).convert("RGB")
        cfg = SOMMETS[c["id"]]
        sh = im.height * .97; sw = sh * 1080 / 1920
        for j, p in enumerate(cfg["pan"]):
            x = min(max(p * im.width / cfg["ref"][0] - sw / 2, 0), im.width - sw); y = (im.height - sh) / 2
            o.paste(im.resize((396, 704), Image.LANCZOS, box=(x, y, x + sw, y + sh)), (i * 820 + j * 404 + 4, 8))
        chip(d, i * 820 + 16, 20, f"{c['id']} {(c.get('shot') or '')[11:16]}", fnt(26))
    o.save(dst, quality=90)


def ouverture(ok):
    """Webcam de l'ouverture plein écran : Mont d'Arbois, sauf gros brouillard là-haut avec de la neige sur la place."""
    par = {c["id"]: c for c in ok}
    if "mont-d-arbois" in par and "village" in par:
        b, mb = brouillard(par["mont-d-arbois"]["src"].replace("file://", ""))
        n, mn = neige_place(par["village"]["src"].replace("file://", ""))
        info = f"brouillard au Mont d'Arbois : {'oui' if b else 'non'} {mb} ; neige sur la place : {'oui' if n else 'non'} {mn}"
        return ("village" if b and n else "mont-d-arbois"), info
    return ("mont-d-arbois" if "mont-d-arbois" in par else None), "Mont d'Arbois ou village indisponible"
ZONE = (40, 680 if SANS_NEIGE else 796, 1040, 1880)                  # zone des 3 webcams : tout l'espace sous la météo
GAP = 18
CREDIT = "© webcam Skaping"                   # crédit affiché sur chaque webcam (reels du matin et du soir)
BH = (ZONE[3] - ZONE[1] - 2 * GAP) // 3         # hauteur d'une bande de webcam


def fnt(size, w="ExtraBold"):
    for f in (f"/usr/share/fonts/opentype/inter/Inter-{w}.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except Exception:
            pass
    return ImageFont.load_default()


def chip(d, x, y, txt, f, bg=(10, 20, 36, 210), pad=(16, 8), anchor="lt"):
    l, t, r, b = d.textbbox((0, 0), txt, font=f)
    w, h = r - l + 2 * pad[0], b - t + 2 * pad[1]
    if anchor[0] == "r":
        x -= w
    if anchor[1] == "b":
        y -= h
    d.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=bg)
    d.text((x + pad[0] - l, y + pad[1] - t), txt, font=f, fill=(255, 255, 255))
    return x + w


def cam_layer(c, bw, bh):
    """Webcam agrandie pour remplir sa bande, avec de la marge pour le panoramique."""
    im = Image.open(c["src"].replace("file://", "")).convert("RGB")
    sc = max(bh / im.height, bw * 1.6 / im.width)      # panorama entier en hauteur ; zoom si l'image est trop étroite
    im = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
    return im, im.width - bw, im.height - bh


def overlay(c, bw, bh):
    ov = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    col = tuple(int(c["c"][i:i + 2], 16) for i in (1, 3, 5)) + (255,)
    y = bh - 14
    x = chip(d, 14, y, c["v"].upper(), fnt(19), bg=col, pad=(14, 11), anchor="lb")
    chip(d, x + 8, y, c["t"], fnt(28), anchor="lb")
    if c.get("shot"):
        chip(d, bw - 14, 14, c["shot"][11:16].replace(":", "h"), fnt(24), anchor="rt")
    chip(d, bw - 14, y, CREDIT, fnt(18, "Bold"), bg=(10, 20, 36, 170), pad=(12, 7), anchor="rb")   # source des images
    return ov


def end_card(bw, bh):
    """Carte de fin posée sur les webcams : « Belle journée à tous ! » et l'invitation à s'abonner."""
    ov = Image.new("RGBA", (bw, bh), (10, 20, 36, 222))
    d = ImageDraw.Draw(ov)

    def centre(txt, f, y, fill=(255, 255, 255)):
        l, t, r, b = d.textbbox((0, 0), txt, font=f)
        d.text(((bw - (r - l)) / 2 - l, y - t), txt, font=f, fill=fill)
        return b - t

    cy = bh / 2
    centre("Belle journée", fnt(88), cy - 330)
    centre("à tous !", fnt(88), cy - 225)
    # bouton « Abonne-toi »
    f = fnt(54)
    txt = "+  Abonne-toi"
    l, t, r, b = d.textbbox((0, 0), txt, font=f)
    w, h = r - l + 96, b - t + 48
    x0, y0 = (bw - w) / 2, cy - 40
    d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=h // 2, fill=(255, 255, 255))
    d.text((x0 + 48 - l, y0 + 24 - t), txt, font=f, fill=(12, 26, 52))
    centre("Le bon air de la montagne,", fnt(50, "Bold"), cy + 105, (188, 211, 242))
    centre("chaque matin", fnt(50, "Bold"), cy + 168, (188, 211, 242))
    centre("@megeveparcoeur", fnt(40, "Bold"), cy + 290, (255, 255, 255))
    return ov


def sommets(img, cid, src_w, src_h, to_xy, size):
    """Noms des sommets (texte + trait vertical, façon Skaping) ; to_xy : pixel de l'image d'origine -> pixel de img."""
    cfg = SOMMETS.get(cid)
    if not cfg:
        return
    sx, sy = src_w / cfg["ref"][0], src_h / cfg["ref"][1]
    d = ImageDraw.Draw(img)
    f = fnt(round(size), "Bold")
    for nom, x, y in cfg["pics"]:
        X, Y = to_xy(x * sx, y * sy)
        if not (0 <= X <= img.width and 0 <= Y <= img.height):
            continue
        lg = size * 1.6
        d.line((X, Y - size * 0.3, X, Y - lg), fill=(255, 255, 255, 230), width=max(2, round(size / 14)))
        l, t, r, b = d.textbbox((0, 0), nom, font=f)
        tx, ty = X - (r - l) / 2 - l, Y - lg - size * 0.25 - (b - t) - t
        for ox, oy in ((2, 2), (-1, 1), (1, -1)):
            d.text((tx + ox, ty + oy), nom, font=f, fill=(0, 0, 0, 140))
        d.text((tx, ty), nom, font=f, fill=(255, 255, 255, 255))


def carte_nuit(d, W, y0, nu, a=255):
    """Ouverture, tout AU SOMMET DU MONT D'ARBOIS : température et neige au sol en grand, puis l'écart de neige au sol
    depuis la veille seulement s'il n'est pas nul. Plus de « Cette nuit » ni de « stable » (Vincent, 22/12/2026) : le
    bulletin de la station n'est souvent pas encore mis à jour le matin, l'information n'était pas fiable."""
    sol = nu.get("sol") or nu.get("sol_estime")
    tp = deg(nu["temperature"])
    bas = []
    if sol:
        e = sol.get("ecart_cm") if nu.get("sol") else None
        l1, l2 = f"{sol['sol_cm']} cm", "de neige au sol"
        if e:                                       # écart nul ou inconnu : rien (jamais « stable »)
            bas.append(("Depuis hier", f"{'+' if e > 0 else '−'}{abs(e)} cm"))
    else:
        l1, l2 = "Mont d'Arbois", "ce matin"
    ft, f1, f2, fl, fs = fnt(124), fnt(84), fnt(34, "Bold"), fnt(29), fnt(46)
    bb = lambda t, f: d.textbbox((0, 0), t, font=f)
    lg = lambda t, f: bb(t, f)[2] - bb(t, f)[0]
    lab = f"AU SOMMET DU MONT D'ARBOIS · {espace((sol or {}).get('alt', 1840))} M"
    wt, wr = lg(tp, ft), max(lg(l1, f1), lg(l2, f2))
    w = max(wt + 72 + wr, lg(lab, fl)) + 96
    h = 384 if bas else 250
    x0 = (W - w) / 2
    d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=34, fill=(10, 20, 36, round(a * .82)))
    blanc, bleu = (255, 255, 255, a), (188, 211, 242, a)

    def txt(x, y, t, f, fill):
        l, t_, _, _ = bb(t, f)
        d.text((x - l, y - t_), t, font=f, fill=fill)

    txt((W - lg(lab, fl)) / 2, y0 + 28, lab, fl, bleu)
    cx = (W - (wt + 72 + wr)) / 2                   # bloc température | neige, centré
    txt(cx, y0 + 92, tp, ft, blanc)
    sx = cx + wt + 36
    d.line((sx, y0 + 90, sx, y0 + 216), fill=(188, 211, 242, round(a * .5)), width=3)
    txt(sx + 36, y0 + 90, l1, f1, blanc)
    txt(sx + 36, y0 + 180, l2, f2, bleu)
    if bas:
        d.line((x0 + 44, y0 + 244, x0 + w - 44, y0 + 244), fill=(188, 211, 242, round(a * .35)), width=2)
        for i, (t, v) in enumerate(bas):
            xm = x0 + w * (.27 + .46 * i) if len(bas) > 1 else W / 2
            txt(xm - lg(t, f2) / 2, y0 + 268, t, f2, bleu)
            txt(xm - lg(v, fs) / 2, y0 + 318, v, fs, blanc)


def rmask(w, h, r=24):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255)
    return m


def reel(date, ok, m, base_png, audio, tmp, nu=None):
    """Les webcams ensemble, l'une sous l'autre, chacune avec un lent panoramique ; puis « Belle journée à tous ! »."""
    base = Image.open(base_png).convert("RGB")
    bw, zh = ZONE[2] - ZONE[0], ZONE[3] - ZONE[1]
    n = len(ok)
    bh = (zh - (n - 1) * GAP) // n
    layers = [(cam_layer(c, bw, bh), overlay(c, bw, bh)) for c in ok]
    bmask, zmask = rmask(bw, bh), rmask(bw, zh, 28)
    fin = end_card(bw, zh)
    total = DUREE
    mp4 = R / "instagram" / f"reel-webcams-{date}.mp4"
    cover = R / "instagram" / f"reel-webcams-{date}-cover.jpg"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(FPS), "-i", "-"]
    if audio:
        cmd += ["-i", str(audio), "-map", "0:v", "-map", "1:a", "-af", f"afade=t=in:d=0.4,afade=t=out:st={total - 1.6:.2f}:d=1.6",
                "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-t", f"{total:.2f}", str(mp4)]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nf = round(total * FPS)
    iz = next((j for j, c in enumerate(ok) if c["id"] == ZOOM_CAM), None)   # webcam de l'ouverture zoomée
    if iz is not None:
        src = Image.open(ok[iz]["src"].replace("file://", "")).convert("RGB")
        (zim, zmx, zmy), _ = layers[iz]
        zsc = zim.width / src.width                         # échelle image d'origine -> bande
    ease = lambda u: u * u * (3 - 2 * u)
    for fi in range(nf):
        t = fi / FPS
        k = min(t / total, 1)                                  # défilement régulier sur toute la durée
        fr = base.copy()
        s_ = 1.0 if iz is None else ease(min(max((t - ZOOM_HOLD) / ZOOM_OUT, 0), 1))  # 0 = zoomé, 1 = les 3 webcams
        for j, ((im, mx, my), ov) in enumerate(layers):
            if j == iz and s_ < 1:
                continue
            x, y = round(min(mx, bw * PAN) * k), round(my * 0.5)
            band = im.crop((x, y, x + bw, y + bh)).convert("RGBA")
            band.alpha_composite(ov)
            pos = (ZONE[0], ZONE[1] + j * (bh + GAP))
            if s_ < 1:                                         # les autres webcams apparaissent pendant le dézoom
                fr.paste(Image.blend(fr.crop((*pos, pos[0] + bw, pos[1] + bh)), band.convert("RGB"), s_), pos, bmask)
            else:
                fr.paste(band.convert("RGB"), pos, bmask)
        if iz is not None and s_ < 1:
            # cadre affiché : tout l'écran (s=0) -> la place de la webcam (s=1)
            ty = ZONE[1] + iz * (bh + GAP)
            dx, dy = ZONE[0] * s_, ty * s_
            dw, dh = 1080 + (bw - 1080) * s_, 1920 + (bh - 1920) * s_
            # région de l'image d'origine : toute la hauteur, panoramique de gauche (Mont-Blanc) à droite,
            # puis exactement la bande du panoramique des 3 webcams
            cfg = SOMMETS.get(ok[iz]["id"], {})
            r0 = src.width / cfg["ref"][0] if cfg else 1
            p0, p1 = [v * r0 for v in cfg.get("pan", (src.width * 0.2, src.width * 0.2))]
            c_hold = p0 + (p1 - p0) * ease(min(t / ZOOM_HOLD, 1))
            c_band = (min(zmx, bw * PAN) * k + bw / 2) / zsc
            cx = c_hold + (c_band - c_hold) * s_
            h0, h1 = src.height * 0.97, bh / zsc
            sh = h0 + (h1 - h0) * s_
            sw = sh * dw / dh
            scy = src.height / 2 + ((zmy * 0.5 + bh / 2) / zsc - src.height / 2) * s_
            sx0 = min(max(cx - sw / 2, 0), src.width - sw)
            sy0 = min(max(scy - sh / 2, 0), src.height - sh)
            dwi, dhi = round(dw), round(dh)
            view = src.resize((dwi, dhi), Image.LANCZOS, box=(sx0, sy0, sx0 + sw, sy0 + sh)).convert("RGBA")
            if s_ < 0.4:                                       # titre et sommets, qui s'effacent au début du dézoom
                ti = Image.new("RGBA", (dwi, dhi), (0, 0, 0, 0)); d = ImageDraw.Draw(ti)
                sommets(ti, ok[iz]["id"], src.width, src.height,
                        lambda a, b_: ((a - sx0) * dwi / sw, (b_ - sy0) * dhi / sh), 40)
                a = 255
                for txt, y in (("Ce matin", 210), ("à Megève", 330)):
                    f = fnt(104)
                    l, t_, r, b = d.textbbox((0, 0), txt, font=f)
                    x = (dwi - (r - l)) / 2 - l
                    d.text((x + 4, y + 5 - t_), txt, font=f, fill=(0, 0, 0, a // 2))
                    d.text((x, y - t_), txt, font=f, fill=(255, 255, 255, a))
                f = fnt(40, "Bold"); txt = "en direct"             # étiquette « ● en direct »
                l, t_, r, b = d.textbbox((0, 0), txt, font=f)
                w_, h_ = (r - l) + 110, (b - t_) + 34
                x0, y0 = (dwi - w_) / 2, 440
                d.rounded_rectangle((x0, y0, x0 + w_, y0 + h_), radius=h_ // 2, fill=(10, 20, 36, 200))
                d.ellipse((x0 + 30, y0 + h_ / 2 - 12, x0 + 54, y0 + h_ / 2 + 12), fill=(235, 40, 50, 255))
                d.text((x0 + 72 - l, y0 + 17 - t_), txt, font=f, fill=(255, 255, 255, 255))
                if nu:                                         # température + neige de la nuit, dès la 1re image
                    carte_nuit(d, dwi, 1190, nu)   # sous les sommets, au-dessus de la légende d'Instagram (bas de l'écran)
                if s_ > 0:
                    ti.putalpha(ti.getchannel("A").point(lambda v: round(v * (1 - s_ / 0.4))))
                view.alpha_composite(ti)
            view.alpha_composite(overlay(ok[iz], dwi, dhi))
            fr.paste(view.convert("RGB"), (round(dx), round(dy)), rmask(dwi, dhi, max(1, round(28 * s_))))
        if t > total - END:                                    # « Belle journée à tous ! »
            a_ = min((t - (total - END)) / 0.4, 1)
            z = fr.crop((ZONE[0], ZONE[1], ZONE[0] + bw, ZONE[1] + zh)).convert("RGBA")
            z2 = z.copy(); z2.alpha_composite(fin)
            fr.paste(Image.blend(z, z2, a_).convert("RGB"), (ZONE[0], ZONE[1]), zmask)
        if t < 0.4 and iz is None:
            fr = Image.blend(Image.new("RGB", fr.size, (10, 20, 36)), fr, t / 0.4)
        if fi == round(4.0 * FPS):                           # couverture : les 3 webcams
            fr.save(cover, quality=90)
        pr.stdin.write(fr.tobytes())
    pr.stdin.close()
    if pr.wait() != 0:
        sys.exit("ATTENTION : ffmpeg a échoué")
    return mp4, cover, total

def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    date = dt.date.fromisoformat(a[0])
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    mf = opt("--meteo")
    m = json.loads(pathlib.Path(mf).read_text()) if mf else [0, 0] if "--apercu" in a else meteo_json()
    if not isinstance(m, list) or len(m) < 2:
        sys.exit("ATTENTION : réponse Open-Meteo inattendue (il faut les 2 lieux : village puis sommet)")
    tmp = pathlib.Path(tempfile.mkdtemp())
    cs = cams(opt("--cams"), tmp, opt("--apres"))
    ok = [c for c in cs if c]
    if len(ok) < 2:
        sys.exit("ATTENTION : moins de 2 webcams disponibles, pas de story")
    if "--apercu" in a:
        apercu(ok, opt("--apercu"))
        print("CONSEIL", *ouverture(ok))
        print("APERCU", opt("--apercu"))
        return
    now = dt.datetime.now(ZoneInfo("Europe/Paris")).replace(tzinfo=None)
    for c in ok:
        if c["lum"] < 45:
            print(f"ATTENTION : webcam {c['t']} très sombre (luminosité {c['lum']:.0f}/255, nuit ?)")
        if c.get("shot"):
            age = now - dt.datetime.fromisoformat(c["shot"])
            if age > dt.timedelta(hours=3):
                print(f"ATTENTION : image {c['t']} ancienne ({c['shot']})")
    arbois = None if SANS_NEIGE else releve_station(date) or sol_veille(SOL_ARBOIS_URL)
    page_s, resume = page(date, cs, m, arbois)
    dst = R / "instagram" / f"webcams-{date}-story.jpg"
    f = tmp / "p.html"; f.write_text(page_s, encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.goto(f.as_uri()); pg.wait_for_timeout(600)
        ct = round(pg.evaluate("document.querySelector('.met').getBoundingClientRect().bottom")) + 22
        pg.evaluate(f"document.body.style.setProperty('--ct', '{ct}px')"); pg.wait_for_timeout(200)
        bottom = pg.evaluate("document.querySelector('.cams').getBoundingClientRect().bottom")
        png = tmp / "p.png"; pg.screenshot(path=str(png)); b.close()
    Image.open(png).convert("RGB").save(dst, quality=90)
    if bottom > 1690:  # bas de la dernière webcam
        print("ATTENTION : les webcams débordent sur le bas")
    # centre vertical de chaque webcam affichée (pour les identifications)
    tags, y = {}, ct
    for c in ok:
        tags[c["id"]] = round((y + 140) / 1920, 3); y += 296
    print(dst)
    if "--reel" in a:
        page_r, _ = page(date, [], m, arbois)
        fr = tmp / "r.html"; fr.write_text(page_r, encoding="utf-8")
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            pg = b.new_page(viewport={"width": 1080, "height": 1920})
            pg.goto(fr.as_uri()); pg.wait_for_timeout(600)
            pg.evaluate("document.querySelector('.ft').style.display='none'")
            rp = tmp / "r.png"; pg.screenshot(path=str(rp)); b.close()
        global ZOOM_CAM
        ZOOM_CAM, info = ouverture(ok)
        choix = opt("--ouverture")
        if choix and any(c["id"] == choix for c in ok):
            ZOOM_CAM, info = choix, f"choisie à l'œil (automatique : {ZOOM_CAM} ; {info})"
        elif choix:
            print(f"ATTENTION : webcam d'ouverture « {choix} » indisponible, choix automatique")
        print("OUVERTURE", ZOOM_CAM, "—", info)
        nu = nuit(date)
        sol = arbois or sol_veille()   # toujours au même endroit que neige_sol_sommet_cm
        if nu:
            nu["temperature"] = m[1]["current"]["temperature_2m"]   # même relevé que le 2e écran : jamais deux températures
            nu["lieu"] = "encadré entièrement au sommet du Mont d'Arbois (demande de Vincent, 15/12/2026)"
            nu["consigne"] = ("Vincent, 22/12/2026 : ne parle plus de la neige tombée cette nuit (ni dans le visuel ni dans la "
                              "légende) et ne dis jamais « stable » ; l'écart depuis hier seulement s'il n'est pas nul")
            nu["sol"] = arbois
            nu["sol_estime"] = None if arbois else sol
            if nu["sol"]:
                resume["mont_arbois_neige_sol_cm"] = nu["sol"]["sol_cm"]
                resume["mont_arbois_neige_sol_ecart_veille_cm"] = nu["sol"]["ecart_cm"]
        if SANS_NEIGE:
            if nu:
                for k in ("neige_cm", "depuis", "jusqu_a"):
                    nu.pop(k, None)
                nu["sol"] = nu["sol_estime"] = None
                nu["consigne"] = "Vincent, 02/01/2027 : aucun chiffre de neige, ni dans le visuel ni dans la légende"
            for k in ("mont_arbois_neige_sol_cm", "mont_arbois_neige_sol_ecart_veille_cm"):
                resume.pop(k, None)
        elif sol:
            resume["neige_sol_ecart_veille_cm"] = sol["ecart_cm"]
        if not SANS_NEIGE:
          resume["consigne_neige"] = (f"neige_sol_sommet_cm et neige_sol_ecart_veille_cm sont mesurés ici : {resume['neige_sol_lieu']} ; "
                                    "dans la légende, dis ce lieu pour la neige au sol ; température, min/max et prévisions : en haut du Mont d'Arbois aussi (1 840 m)")
        print("NUIT", json.dumps(nu, ensure_ascii=False))
        if nu:
            resume["mont_arbois_temperature"] = round(nu["temperature"])
            resume["consigne_nuit"] = nu["consigne"]
        resume["neige_source"] = "aucune (Vincent, 02/01/2027 : plus de chiffres de neige)" if SANS_NEIGE else ("bulletin officiel de la station (neige au sol mesurée)" if (arbois or {}).get("mesure")
                                  else "estimation Open-Meteo")
        mp4, cover, total = reel(date, ok, m, rp, opt("--audio"), tmp, nu)
        print(mp4, f"{total:.1f} s", "avec musique" if opt("--audio") else "muette")
        print(cover)
    print("RESUME", json.dumps(resume, ensure_ascii=False))
    print("WEBCAMS", json.dumps({c["id"]: {"heure": c.get("shot"), "luminosite": round(c["lum"])} for c in ok}, ensure_ascii=False))
    print("TAGS", json.dumps(tags))


if __name__ == "__main__":
    main()
