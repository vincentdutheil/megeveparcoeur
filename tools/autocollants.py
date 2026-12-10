"""Autocollants QR Megève par cœur — fichiers d'impression (mm, fond perdu 2 mm).
Le QR pointe vers megeveparcoeur.fr/IG (redirection comptée par api/_lib/go.js → Instagram) :
pour changer la destination, modifier go.js, pas les autocollants.
Usage : python3 tools/autocollants.py [dossier_sortie]   (pip install segno ; rsvg-convert)"""
import base64, os, subprocess, sys, segno
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else "autocollants"
os.makedirs(OUT, exist_ok=True)

BLUE, RED = "#0E4389", "#D22124"
URL = "HTTPS://WWW.MEGEVEPARCOEUR.FR/IG"   # majuscules = mode alphanumérique, QR plus simple
qr = segno.make(URL, error="h", micro=False)
M = [list(r) for r in qr.matrix]
N = len(M)
LOGO = base64.b64encode(open(os.path.join(ROOT, "img/logo-rond.png"), "rb").read()).decode()


def heart(cx, cy, s, fill, stroke=None, sw=0):
    # cœur centré, largeur ≈ s
    k = s / 20
    d = (f"M{cx},{cy+7*k} C{cx-11*k},{cy-1*k} {cx-9*k},{cy-10*k} {cx-4.5*k},{cy-9.5*k} "
         f"C{cx-2*k},{cy-9.2*k} {cx},{cy-7*k} {cx},{cy-5*k} "
         f"C{cx},{cy-7*k} {cx+2*k},{cy-9.2*k} {cx+4.5*k},{cy-9.5*k} "
         f"C{cx+9*k},{cy-10*k} {cx+11*k},{cy-1*k} {cx},{cy+7*k} Z")
    st = f' stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"' if stroke else ""
    return f'<path d="{d}" fill="{fill}"{st}/>'


def qr_block(x, y, size, pad_modules=2, radius=2.0):
    """Panneau blanc arrondi + QR (cœur rouge au centre)."""
    mod = size / (N + 2 * pad_modules)
    ox, oy = x + pad_modules * mod, y + pad_modules * mod
    c = N // 2
    hole = 3  # dégage 7x7 modules au centre pour le cœur (niveau H : ~6 % de surface)
    path = []
    for r in range(N):
        for col in range(N):
            if M[r][col] and not (abs(r - c) <= hole and abs(col - c) <= hole):
                path.append(f"M{ox+col*mod:.3f},{oy+r*mod:.3f}h{mod:.3f}v{mod:.3f}h-{mod:.3f}z")
    hx, hy = ox + (c + .5) * mod, oy + (c + .5) * mod
    return (f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{radius}" fill="#fff"/>'
            f'<path d="{"".join(path)}" fill="{BLUE}" shape-rendering="crispEdges"/>'
            + heart(hx, hy + .3 * mod, 6.6 * mod, RED, "#fff", .35 * mod))


FONT = 'font-family="Montserrat" font-weight="800"'

from PIL import ImageFont
_F="/usr/share/fonts/truetype/google-fonts/ofl/montserrat/Montserrat[wght].ttf"
def arc_text(txt, cx, cy, r, size, spacing, top=True, fill="#fff"):
    f=ImageFont.truetype(_F, 1000)
    try: f.set_variation_by_axes([800])
    except Exception: pass
    import math
    adv=[f.getlength(ch)/1000*size + spacing for ch in txt]
    total=sum(adv)-spacing
    ang_total=total/r
    out=[]; pos=0
    for ch,a in zip(txt,adv):
        mid=pos+(a-spacing)/2; pos+=a
        t=-ang_total/2+mid/r            # radians depuis le haut (ou le bas)
        if top:
            x=cx+r*math.sin(t); y=cy-r*math.cos(t); rot=math.degrees(t)
        else:
            x=cx+r*math.sin(t); y=cy+r*math.cos(t); rot=-math.degrees(t)
        out.append(f'<text x="{x:.3f}" y="{y:.3f}" {FONT} font-size="{size}" fill="{fill}" '
                   f'text-anchor="middle" transform="rotate({rot:.2f} {x:.3f} {y:.3f})">{ch}</text>')
    arc_text.half=ang_total/2
    return "".join(out)


def rond(d=50, bleed=2, cut=False):
    W = d + 2 * bleed; cx = cy = W / 2
    q = 21.5
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
         f'width="{W}mm" height="{W}mm" viewBox="0 0 {W} {W}">',
         f'<rect width="{W}" height="{W}" fill="{BLUE}"/>',
         arc_text('MEGÈVE PAR CŒUR', cx, cy, 17.6, 4.9, .35, top=True),
         arc_text("@MEGEVEPARCOEUR", cx, cy, 20.6, 3.1, .3, top=False),
         qr_block(cx - q / 2, cy - q / 2 - .6, q, radius=1.8),
         f'<text x="{cx}" y="{cy + q/2 + 2.6}" {FONT} font-size="2.1" fill="#fff" text-anchor="middle" letter-spacing=".3">SCANNE-MOI</text>']
    # petits cœurs de part et d'autre du texte du bas
    import math
    a = arc_text.half + 0.11
    for sx in (-1, 1):
        s.append(heart(cx + sx * 19.2 * math.sin(a), cy + 19.2 * math.cos(a) - 1.6, 2.6, RED, "#fff", .25))
    if cut:
        s.append(f'<circle cx="{cx}" cy="{cy}" r="{d/2}" fill="none" stroke="#ff00ff" '
                 'stroke-width=".25" stroke-dasharray="1 .7"/>')
    s.append("</svg>")
    return "\n".join(s)


def rect(w=80, h=40, bleed=2, cut=False):
    W, H = w + 2 * bleed, h + 2 * bleed
    b = bleed
    q = 33
    logo = 33
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
         f'width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">',
         f'<rect width="{W}" height="{H}" fill="{BLUE}"/>',
         f'<circle cx="{b+3.5+logo/2}" cy="{H/2}" r="{logo/2+.6}" fill="#fff"/>',
         f'<image x="{b+3.5}" y="{H/2-logo/2}" width="{logo}" height="{logo}" '
         f'xlink:href="data:image/png;base64,{LOGO}"/>',
         qr_block(b + w - 3.5 - q, H / 2 - q / 2, q, radius=2.2),
         ]
    if cut:
        s.append(f'<rect x="{b}" y="{b}" width="{w}" height="{h}" rx="4" fill="none" stroke="#ff00ff" '
                 'stroke-width=".25" stroke-dasharray="1 .7"/>')
    s.append("</svg>")
    return "\n".join(s)


for name, fn in (("rond-50mm", rond), ("rectangle-80x40mm", rect)):
    for cut in (False, True):
        tag = "-apercu" if cut else ""
        svg = f"{OUT}/{name}{tag}.svg"
        open(svg, "w").write(fn(cut=cut))
        if cut:
            subprocess.run(["rsvg-convert", "-d", "300", "-p", "300", "-o",
                            f"{OUT}/{name}{tag}.png", svg], check=True)
        else:
            subprocess.run(["rsvg-convert", "-f", "pdf", "-o", f"{OUT}/{name}.pdf", svg], check=True)
            subprocess.run(["rsvg-convert", "-d", "600", "-p", "600", "-o",
                            f"{OUT}/{name}-600dpi.png", svg], check=True)
print("QR version", qr.version, N, "modules")
