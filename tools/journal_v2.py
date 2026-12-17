"""Journal de Floky, format v2 (essai) : Floky présente, s'efface au profit d'images plein écran, et revient à la fin.

- Intro : Floky sur la place du village (webcam) + accroche en gros dès la première image.
- Milieu : un écran par sujet (photo réelle + gros titre), Floky reste en voix off dans une petite fenêtre en haut à gauche.
- Fin : Floky revient en grand, puis l'écran de fin habituel. Voix recoupée dans la vidéo HeyGen (≈ 35-40 s au lieu de 58).

    python3 tools/journal_v2.py 2026-12-12 heygen.mp4 plan.json
plan.json : {"accroche": {"tag": "DÈS SAMEDI", "titre": "ROCHEBRUNE OUVRE", "sous": "Forfait 35 € la journée"},
             "segments": [{"de": 0.9, "a": 5.2, "mode": "floky"},
                          {"de": 5.4, "a": 8.65, "mode": "ecran", "tag": ..., "titre": ..., "sous": ..., "photo": ..., "legende": ...,
                           "x0": 0.1, "x1": 0.5, "meteo": [...], "emoji": "🎶", "details": [...]}, ...]}
« de »/« a » : temps dans la voix HeyGen (sous-titres.json). Sortie : instagram/journal/<samedi>/journal-v2-<samedi>.mp4 (non publié).
"""
import json, pathlib, subprocess, sys, tempfile
from PIL import Image, ImageDraw
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import journal_floky as j
import journal_illustre as ji

W, H, FPS = 1080, 1920, 30
PIP = (32, 36, 250)            # fenêtre de Floky en voix off : x, y, côté

def run(*a): subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)

def accroche(s, dst):
    """Accroche de l'intro : posée en haut, par-dessus la webcam, lisible dès la 1re image."""
    im = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(im)
    if s.get("petite"):          # accroche discrète en haut : la place reste bien visible
        for y in range(330): d.line([(0, y), (W, y)], fill=j.NAVY + (int(200 * (1 - y / 330) ** 0.8),))
        y = 70; ft = j.font("Bold", 36); tw = d.textlength(s["tag"], font=ft)
        d.rounded_rectangle([(W - tw) / 2 - 26, y, (W + tw) / 2 + 26, y + 60], 30, fill=j.RED)
        d.text(((W - tw) / 2, y + 8), s["tag"], font=ft, fill=j.WHITE); y += 78
        f1 = j.font("Bold", 70); d.text(((W - d.textlength(s["titre"], font=f1)) / 2, y), s["titre"], font=f1, fill=j.WHITE, stroke_width=3, stroke_fill=j.NAVY)
        im.save(dst); return
    for y in range(560): d.line([(0, y), (W, y)], fill=j.NAVY + (int(225 * (1 - y / 560) ** 0.7),))
    y = 150; ft = j.font("Bold", 42); tw = d.textlength(s["tag"], font=ft)
    d.rounded_rectangle([(W - tw) / 2 - 30, y, (W + tw) / 2 + 30, y + 70], 35, fill=j.RED)
    d.text(((W - tw) / 2, y + 10), s["tag"], font=ft, fill=j.WHITE); y += 96
    f1 = j.font("Bold", 100); d.text(((W - d.textlength(s["titre"], font=f1)) / 2, y), s["titre"], font=f1, fill=j.WHITE,
                                     stroke_width=3, stroke_fill=j.NAVY); y += 128
    f2 = j.font("Medium", 52); tw = d.textlength(s["sous"], font=f2)
    d.rounded_rectangle([(W - tw) / 2 - 32, y, (W + tw) / 2 + 32, y + 86], 24, fill=(255, 255, 255, 240))
    d.text(((W - tw) / 2, y + 12), s["sous"], font=f2, fill=j.NAVY)
    im.save(dst)

def faux_sol(cx, dst):
    """Sol de neige naturel sous Floky : neige poudreuse texturée, bord fondu dans la webcam,
    reflets des lumières de la place (bleu du sapin, or des vitrines), ombre douce sous les pieds."""
    import numpy as np, cv2
    rng = np.random.default_rng(7); top = H - 250; fond = 70
    y = np.arange(H, dtype=np.float32)[:, None]; x = np.arange(W, dtype=np.float32)[None, :]
    def bruit(echelle, amp):            # grain de neige à plusieurs échelles
        n = rng.standard_normal((H // echelle + 2, W // echelle + 2)).astype(np.float32)
        return cv2.resize(n, (W, H), interpolation=cv2.INTER_CUBIC) * amp
    tex = bruit(40, 5) + bruit(12, 4) + bruit(3, 3) + rng.standard_normal((H, W)).astype(np.float32) * 2.5
    prof = np.clip((y - top) / 250, 0, 1)                                     # 0 au loin, 1 au premier plan
    r = 205 - 40 * prof + tex; g = 215 - 35 * prof + tex; b = 238 - 18 * prof + tex
    bleu = np.exp(-((x - W * 0.28) ** 2) / (2 * 260 ** 2)) * np.exp(-((y - top - 40) ** 2) / (2 * 90 ** 2))   # reflet du sapin
    ors = np.exp(-((x - W * 0.95) ** 2) / (2 * 200 ** 2)) * np.exp(-((y - top - 30) ** 2) / (2 * 70 ** 2))     # vitrines
    r += -25 * bleu + 30 * ors; g += -5 * bleu + 18 * ors; b += 20 * bleu - 10 * ors
    bord = top + bruit(60, 2.2)[0:1, :] + bruit(9, 0.8)[0:1, :]               # horizon plat, juste un peu irrégulier
    a = np.clip((y - bord + fond / 2) / fond, 0, 1) ** 1.5 * 255             # bord fondu dans la scène
    img = np.dstack([np.clip(c, 0, 255) for c in (r, g, b)] + [a]).astype(np.uint8)
    ombre = np.zeros((H, W), np.float32)
    cv2.ellipse(ombre, (int(cx), H - 86), (215, 26), 0, 0, 360, 1.0, -1); ombre = cv2.GaussianBlur(ombre, (0, 0), 16)
    for c, f in ((0, 0.55), (1, 0.6), (2, 0.75)): img[..., c] = (img[..., c] * (1 - 0.45 * ombre * f / 0.75)).astype(np.uint8)
    pts = rng.integers(0, W, 380), rng.integers(top + 10, H, 380)            # quelques cristaux qui brillent
    for px, py in zip(*pts):
        v = int(rng.integers(150, 255)); cv2.circle(img, (int(px), int(py)), 1, (255, 255, 255, v), -1, cv2.LINE_AA)
    Image.fromarray(img, "RGBA").save(dst)

def cadre_pip(dst):
    x, y, c = PIP; im = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([x - 6, y - 6, x + c + 6, y + c + 6], 46, fill=j.WHITE)
    d.rounded_rectangle([x, y, x + c, y + c], 40, fill=(32, 64, 140))
    im.save(dst)

def main(sam, heygen, plan_path):
    plan = json.loads(pathlib.Path(plan_path).read_text()); segs = plan["segments"]
    d = j.dossier(sam); st = json.loads((d / "sous-titres.json").read_text())
    tmp = pathlib.Path(tempfile.mkdtemp())
    # 1) voix + image de Floky recoupées ; temps de chaque segment dans la vidéo recoupée
    parts, t0, lignes = [], 0.0, []
    for i, s in enumerate(segs):
        out = tmp / f"p{i}.mp4"; dur = s["a"] - s["de"]
        run("-ss", s["de"], "-to", s["a"], "-i", heygen, "-vf", f"fps={FPS}", "-af", f"afade=t=in:d=0.04,afade=t=out:st={dur - 0.06:.3f}:d=0.06",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-c:a", "aac", "-ar", "48000", out)
        parts.append(out)
        for l in st:
            if l["debut"] >= s["de"] - 0.1 and l["fin"] <= s["a"] + 0.25:
                lignes.append({"debut": round(t0 + max(0, l["debut"] - s["de"]), 2), "fin": round(t0 + min(l["fin"], s["a"]) - s["de"], 2),
                               "texte": l["texte"], "mode": s["mode"]})
        s["t"], s["t1"] = t0, t0 + dur; t0 += dur
    (tmp / "l.txt").write_text("".join(f"file '{p}'\n" for p in parts))
    voix = tmp / "voix.mp4"; run("-f", "concat", "-safe", "0", "-i", tmp / "l.txt", "-c", "copy", voix)
    duree = t0
    # 2) sous-titres : bas de l'écran pendant les images, au-dessus du ventre de Floky quand il est en grand
    j.ass([l for l in lignes if l["mode"] == "floky"], tmp / "a.ass"); j.ass([l for l in lignes if l["mode"] != "floky"], tmp / "b.ass")
    a_ = (tmp / "a.ass").read_text().replace(",14,0,2,120,120,500,1", ",14,0,2,90,90,1180,1"); b_ = (tmp / "b.ass").read_text()
    b_ = b_.replace("Style: S,", "Style: B,").replace(",14,0,2,120,120,500,1", ",14,0,2,90,90,170,1").replace("Poppins,60,", "Poppins,66,").replace(",S,,", ",B,,")
    style_b = [l for l in b_.splitlines() if l.startswith("Style: B,")][0]
    ev_b = [l for l in b_.splitlines() if l.startswith("Dialogue:")]
    a_ = a_.replace("[Events]", style_b + "\n[Events]") + "".join(e + "\n" for e in ev_b)
    (tmp / "st.ass").write_text(a_)
    # 3) calques : accroche, écrans plein format, cadre de la fenêtre
    accroche(plan["accroche"], tmp / "acc.png"); cadre_pip(tmp / "pip.png")
    for i, s in enumerate(segs):
        if s["mode"] == "ecran":
            s.setdefault("haut", 300); s["de"], s["a"] = 0, s["t1"] - s["t"]; ji.ecran(s, sam, tmp / f"e{i}.mov")
    # 4) image principale
    vi = tmp / "f.png"; run("-ss", "1", "-i", heygen, "-frames:v", "1", vi)
    im = Image.open(vi).convert("RGB"); vw, vh = im.size; vert = "0x%02X%02X%02X" % im.getpixel((5, vh // 2))
    haut = next((y for y in range(vh) if sum(im.getpixel((5, y))) > 60), 0)
    c = round(vw * 0.972); cx, cy = round(vw * 0.014), max(round(vh * 0.047), haut + 2)
    fh = vh - 2 * cy; FW = 640; FH = round(fh * FW / c)                 # Floky de plain-pied
    gris = lambda x, y, w, h: f"drawbox=x={x}:y={y}:w={w}:h={h}:color={vert}:t=fill"   # masque le logo HeyGen (coin bas droit)
    masque = ",".join([gris(round(vw * 0.75), round(vh * 0.868), vw, vh), gris(round(vw * 0.69), round(vh * 0.916), vw, vh)])
    cam, cam_ov = j.fond_webcam(tmp)
    ci = Image.open(cam); cw = round(ci.width * H / ci.height) // 2 * 2
    x0 = max(0, min(cw - W, round(cw * plan.get("sapin", 0.43) - W * 0.3)))     # premier plan : le sapin à gauche, Floky à droite
    floky_on = "+".join(f"between(t,{s['t']:.3f},{s['t1']:.3f})" for s in segs if s["mode"] == "floky")
    pip_on = "+".join(f"between(t,{s['t']:.3f},{s['t1']:.3f})" for s in segs if s["mode"] == "ecran")
    acc = next(s for s in segs if s["mode"] == "floky")
    px, py, pc = PIP; hc = round(c * 0.62)            # tête et épaules de Floky pour la fenêtre
    fx = W - FW + 20; faux_sol(fx + FW // 2, tmp / "sol.png")
    ins = ["-loop", "1", "-i", cam, "-loop", "1", "-i", cam_ov, "-i", voix, "-loop", "1", "-i", tmp / "acc.png", "-loop", "1", "-i", tmp / "pip.png", "-loop", "1", "-i", tmp / "sol.png"]
    fc = (f"[0:v]scale={cw}:{H},crop={W}:{H}:x='{x0}+min({cw - W - x0},140)*t/{duree:.2f}':y=0[cam];[cam][1:v]overlay=0:0[f1];"
          f"[2:v]{masque},split[v1][v2];[v1]crop={c}:{fh}:{cx}:{cy},chromakey={vert}:0.16:0.06,despill=type=green,scale={FW}:{FH}[fl];"
          f"[5:v]null[sl];[f1][sl]overlay=0:0:enable='{floky_on}'[f2];[f2][fl]overlay={fx}:{H - FH - 72}:enable='{floky_on}'[a];"
          f"[a][3:v]overlay=0:0:enable='between(t,{acc['t']:.3f},{acc['t1']:.3f})'[a1];")
    cur, n = "a1", 6
    for i, s in enumerate(segs):
        if s["mode"] != "ecran": continue
        ins += ["-i", tmp / f"e{i}.mov"]
        fc += f"[{n}:v]setpts=PTS+{s['t']:.3f}/TB[e{i}];[{cur}][e{i}]overlay=0:0:eof_action=pass:enable='between(t,{s['t']:.3f},{s['t1']:.3f})'[x{i}];"
        cur = f"x{i}"; n += 1
    fc += (f"[{cur}][4:v]overlay=0:0:enable='{pip_on}'[k];"
           f"[v2]crop={hc}:{hc}:{cx + (c - hc) // 2}:{cy},chromakey={vert}:0.16:0.06,despill=type=green,scale={pc}:{pc}[ph];"
           f"[k][ph]overlay={px}:{py}:enable='{pip_on}'[k2];"
           f"[k2]subtitles={tmp / 'st.ass'}:fontsdir={j.FONTS},format=yuv420p[v]")
    principal = tmp / "principal.mp4"
    run(*ins, "-filter_complex", fc, "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-r", FPS,
        "-c:a", "aac", "-b:a", "192k", "-t", f"{duree:.2f}", principal)
    # 5) générique + écran de fin + musique (mêmes réglages que journal_floky.montage)
    TG, TF, XF = plan.get("generique", 2.6), 3.5, 0.4      # générique plus long si la chanson doit finir sa phrase avant Floky
    gtr = j.generique(sam, tmp, duree=TG, transparent=True); fin = j.ecran_fin(tmp)
    gen = tmp / "gen.mp4"          # générique posé directement sur la vue de la place (pas de fond bleu)
    run("-loop", "1", "-t", TG, "-i", cam, "-i", gtr, "-filter_complex",
        f"[0:v]scale={cw}:{H},crop={W}:{H}:{x0}:0[c];[c][1:v]overlay=0:0,format=yuv420p[v]", "-map", "[v]", "-r", FPS,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-t", TG, gen)
    dec = TG - XF; total = dec + duree - XF + TF
    fc2 = (f"[0:v]fps={FPS},format=yuv420p,setsar=1[g];[1:v]fps={FPS},format=yuv420p,setsar=1[m];[2:v]fps={FPS},format=yuv420p,setsar=1[e];"
           f"[g][m]xfade=transition=fade:duration={XF}:offset={dec:.2f}[gm];[gm][e]xfade=transition=fade:duration={XF}:offset={dec + duree - XF:.2f}[v];"
           f"[1:a]adelay={int(dec * 1000)}|{int(dec * 1000)},apad[voix];"
           f"[3:a]atrim=start={plan.get('musique_debut', 63)},asetpts=PTS-STARTPTS,volume='if(lt(t,{dec:.2f}),0.6,if(lt(t,{dec + 0.8:.2f}),0.6-0.5*(t-{dec:.2f})/0.8,if(lt(t,{dec + duree - 0.6:.2f}),0.10,min(0.6,0.10+0.5*(t-{dec + duree - 0.6:.2f})/0.8))))':eval=frame,"
           f"afade=t=out:st={total - 1.5:.2f}:d=1.5[mus];[voix][mus]amix=inputs=2:duration=longest:normalize=0[au]")
    out = d / f"journal-v2-{sam}.mp4"
    run("-i", gen, "-i", principal, "-i", fin, "-i", plan.get("musique", j.SON), "-filter_complex", fc2, "-map", "[v]", "-map", "[au]", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "20", "-pix_fmt", "yuv420p", "-profile:v", "high", "-r", FPS, "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.2f}", "-movflags", "+faststart", out)
    run("-ss", f"{dec + 0.6:.2f}", "-i", out, "-frames:v", "1", "-q:v", "3", d / f"journal-v2-{sam}-cover.jpg")
    print("→", out, f"({total:.1f} s)")

if __name__ == "__main__":
    main(*sys.argv[1:4])
