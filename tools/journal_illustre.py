"""Essai : journal de Floky « illustré ».

Floky présente l'intro sur la place du village, puis s'efface : pendant qu'il parle de la météo et des activités,
des écrans plein format (webcams Skaping réelles + gros titres) illustrent chaque sujet ; il réapparaît pour la fin.
On part de la vidéo déjà montée par journal_floky.py (générique, Floky, écran d'idées, fin) et on pose les écrans par-dessus.

    python3 tools/journal_illustre.py 2026-12-12 ecrans.json
ecrans.json : [{"de": 5.4, "a": 15.3, "tag": "DEMAIN", "titre": "15 CM DE NEIGE", "sous": "sur les hauteurs",
               "photo": "/chemin/jaillet.jpg", "legende": "Le Jaillet · webcam Skaping, ce soir", "meteo": true}, ...]
« de »/« a » : temps dans la voix HeyGen (sous-titres.json). « emoji » remplace la photo quand il n'y en a pas.
Sortie : instagram/journal/<samedi>/journal-illustre-<samedi>.mp4 (rien n'est publié).
"""
import datetime as dt, json, pathlib, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFilter, ImageFont
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import journal_floky as j

W, H, FPS = 1080, 1920, 30
DEC = 2.2                      # générique (2,6 s) − fondu (0,4 s) : décalage entre la voix et la vidéo montée
PH_Y, PH_H, PH_M = 700, 720, 30
EMOJI = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
JC = ["LUN.", "MAR.", "MER.", "JEU.", "VEN.", "SAM.", "DIM."]
ICONE = {"soleil": "☀️", "nuages": "☁️", "neige": "🌨️", "pluie": "🌧️", "eclaircies": "⛅"}

def emoji(ch, taille):
    f = ImageFont.truetype(EMOJI, 109); im = Image.new("RGBA", (160, 160)); d = ImageDraw.Draw(im)
    d.text((80, 80), ch, font=f, embedded_color=True, anchor="mm")
    return im.crop(im.getbbox()).resize((taille, taille), Image.LANCZOS)

def entete(s, sam):
    im = j.fond_etoile().convert("RGBA"); d = ImageDraw.Draw(im)
    y = s.get("haut", 200)
    if s.get("tag"):
        ft = j.font("Bold", 42); tw = d.textlength(s["tag"], font=ft)
        d.rounded_rectangle([(W - tw) / 2 - 30, y, (W + tw) / 2 + 30, y + 70], 35, fill=j.RED)
        d.text(((W - tw) / 2, y + 10), s["tag"], font=ft, fill=j.WHITE); y += 100
    t1 = 100 if len(s["titre"]) <= 16 else 84
    while d.textlength(s["titre"], font=j.font("Bold", t1)) > W - 80 and t1 > 50: t1 -= 2   # le titre tient toujours dans l'écran
    f1 = j.font("Bold", t1)
    d.text(((W - d.textlength(s["titre"], font=f1)) / 2, y), s["titre"], font=f1, fill=j.WHITE); y += 128
    if s.get("sous"):
        f2 = j.font("Medium", 52); tw = d.textlength(s["sous"], font=f2)
        d.rounded_rectangle([(W - tw) / 2 - 32, y, (W + tw) / 2 + 32, y + 86], 24, fill=(255, 255, 255, 240))
        d.text(((W - tw) / 2, y + 12), s["sous"], font=f2, fill=j.NAVY)
    if s.get("meteo"):          # 4 pastilles : demain + les 3 jours du journal
        jours = s["meteo"]; pw = (W - 2 * PH_M - 3 * 18) / len(jours); yy = PH_Y + PH_H + 34
        for i, m in enumerate(jours):
            x = PH_M + i * (pw + 18)
            d.rounded_rectangle([x, yy, x + pw, yy + 190], 26, fill=(10, 22, 60, 225), outline=(255, 255, 255, 90), width=2)
            ft = j.font("Bold", 34); t = m["jour"]; d.text((x + (pw - d.textlength(t, font=ft)) / 2, yy + 14), t, font=ft, fill=(255, 120, 120))
            im.alpha_composite(emoji(m["icone"], 76), (round(x + (pw - 76) / 2), yy + 54))
            fv = j.font("Bold", 34); t = m["info"]; d.text((x + (pw - d.textlength(t, font=fv)) / 2, yy + 134), t, font=fv, fill=j.WHITE)
    return im

def ecran(s, sam, dst):
    """Vidéo RGBA (qtrle) d'un écran : en-tête fixe + photo qui défile doucement (ou gros emoji)."""
    duree = s["a"] - s["de"]; base = entete(s, sam); n = round(duree * FPS)
    masque = Image.new("L", (W - 2 * PH_M, PH_H)); ImageDraw.Draw(masque).rounded_rectangle([0, 0, masque.width, PH_H], 40, fill=255)
    if s.get("photo"):
        ph = Image.open(s["photo"]).convert("RGB"); ph = ph.resize((round(ph.width * PH_H / ph.height), PH_H), Image.LANCZOS)
        x0, x1 = s.get("x0", 0.0), s.get("x1", 1.0)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "qtrle", str(dst)], stdin=subprocess.PIPE)
    fl = emoji(s["emoji"], 360) if s.get("emoji") else None
    for f in range(n):
        t = f / FPS; im = base.copy()
        if s.get("photo"):
            libre = max(0, ph.width - masque.width); u = j.ease(t / duree) if duree else 0
            x = round(libre * (x0 + (x1 - x0) * u)); cadre = ph.crop((x, 0, x + masque.width, PH_H)).convert("RGBA")
            cadre.putalpha(masque); im.alpha_composite(cadre, (PH_M, PH_Y))
            if s.get("legende"):
                d = ImageDraw.Draw(im); fl_ = j.font("Bold", 32); tw = d.textlength(s["legende"], font=fl_)
                d.rounded_rectangle([PH_M + 24, PH_Y + PH_H - 74, PH_M + 24 + tw + 40, PH_Y + PH_H - 24], 25, fill=j.NAVY + (220,))
                d.text((PH_M + 44, PH_Y + PH_H - 70), s["legende"], font=fl_, fill=j.WHITE)
        elif fl:
            k = 1 + 0.04 * __import__("math").sin(t * 3); g = fl.resize((round(360 * k),) * 2, Image.LANCZOS)
            im.alpha_composite(g, ((W - g.width) // 2, PH_Y + (PH_H - g.height) // 2 - 60))
            if s.get("details"):
                d = ImageDraw.Draw(im); fd = j.font("Medium", 50); yy = PH_Y + PH_H - 200
                for l in s["details"]:
                    d.text(((W - d.textlength(l, font=fd)) / 2, yy), l, font=fd, fill=(220, 230, 255)); yy += 70
        a = min(1, t / 0.25, (duree - t) / 0.25)          # fondu d'entrée et de sortie
        if a < 1: im.putalpha(im.getchannel("A").point(lambda v: int(v * max(0, a))))
        p.stdin.write(im.tobytes())
    p.stdin.close(); p.wait()

def main(sam, ecrans_path):
    d = j.dossier(sam); base = d / f"journal-{sam}.mp4"
    ecrans = json.loads(pathlib.Path(ecrans_path).read_text())
    st = json.loads((d / "sous-titres.json").read_text())
    tmp = pathlib.Path(tempfile.mkdtemp())
    for i, s in enumerate(ecrans): ecran(s, sam, tmp / f"e{i}.mov")
    # sous-titres : seulement pendant les écrans (ceux de la vidéo de base sont dessous), plus bas
    lignes = [{"debut": l["debut"] + DEC, "fin": l["fin"] + DEC, "texte": l["texte"]} for l in st
              if any(s["de"] - 0.05 <= l["debut"] < s["a"] for s in ecrans)]
    j.ass(lignes, tmp / "st.ass")
    (tmp / "st.ass").write_text((tmp / "st.ass").read_text().replace(",14,0,2,120,120,500,1", ",14,0,2,90,90,170,1").replace("Poppins,60,", "Poppins,66,"))
    inputs, fc, cur = ["-i", str(base)], "", "0:v"
    for i, s in enumerate(ecrans):
        inputs += ["-i", str(tmp / f"e{i}.mov")]; t = s["de"] + DEC
        fc += f"[{i + 1}:v]setpts=PTS+{t:.3f}/TB[e{i}];[{cur}][e{i}]overlay=0:0:eof_action=pass:enable='between(t,{t:.3f},{s['a'] + DEC:.3f})'[v{i}];"
        cur = f"v{i}"
    fc += f"[{cur}]subtitles={tmp / 'st.ass'}:fontsdir={j.FONTS},format=yuv420p[v]"
    out = d / f"journal-illustre-{sam}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "0:a",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", "-movflags", "+faststart", str(out)], check=True)
    print("→", out)

if __name__ == "__main__":
    main(*sys.argv[1:3])
