#!/usr/bin/env python3
"""Carrousel Instagram du samedi midi (rubrique « La balade du week-end » ou « Le coup de cœur du week-end »).
Usage : python3 tools/carrousel_rubrique.py FICHIER.json
Images 1080x1350 : instagram/rubrique-AAAA-MM-JJ-1.jpg … -N.jpg, et instagram/rubrique-AAAA-MM-JJ-story.jpg (1080x1920,
fond bleu nuit uni). La photo (facultative) est montrée ENTIÈRE, sans recadrage ni flou (photo paysage = paysage).

BALADE (4 images : couverture, fiche pratique et description, avant de partir, abonne-toi) :
 {"date":"AAAA-MM-JJ", "rubrique":"balade", "photo":"photos/xxx.jpg",
  "titre":"La Charlotte", "type":"skr"|"raq"|"pied"|"rando", "village":"Megève", "niveau":"f"|"m"|"s"|"",
  "duree":"1h30", "denivele":"455 m", "km":"2,8", "depart":"Secteur du Jaillet",
  "description":"…" (texte des données des balades, mot pour mot)}
  Champs inconnus : null (la case affiche « — »). Données : tools/gen_balades.py, jamais inventées.
Mise en page : les images intérieures remplissent toute la hauteur (cartes étirées, pas de grand vide en bas).
COUP DE CŒUR (3 ou 4 images : couverture, infos pratiques, aussi ce week-end s'il y a d'autres événements, abonne-toi) :
 {"date":"AAAA-MM-JJ", "rubrique":"coup", "photo":"photos/xxx.jpg",
  "titre":"Concert du Duo Manaïko", "quand":"Vendredi 11 décembre · 18h", "lieu":"Auditorium du Palais, Megève",
  "quoi":"…" (une ou deux phrases, d'après data/agenda.json), "prix":"Gratuit" ou null,
  "autres":[{"quand":"Sam. 12 · 19h30","titre":"Hockey : les Yétis contre Caen","lieu":"Saint-Gervais"}, …] (0 à 4)}
"""
import json, sys, pathlib, html, tempfile
from playwright.sync_api import sync_playwright
from PIL import Image

R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "tools"))
from carrousel_semaine import CSS, brand  # noqa: E402
from story_webcams import JOURS, MOIS  # noqa: E402

TYPES = {"skr": ("🎿", "Ski de rando"), "raq": ("🥾", "Raquettes"), "pied": ("🚶", "À pied"), "rando": ("🥾", "Randonnée")}
NIVEAUX = {"f": "Facile", "m": "Modéré", "s": "Sportif"}
e = lambda s: html.escape(str(s))

CSS2 = CSS + """
.pf{position:absolute;left:0;right:0;top:150px;height:720px;background:#0a1424}
.pf img{width:100%;height:100%;object-fit:contain;display:block}
.cv{position:absolute;left:60px;right:60px;top:910px}
.cv .k{font-size:28px}.cv h1{font-size:80px;margin-top:12px}.cv p{font-size:34px;font-weight:700;color:#bcd3f2;margin-top:16px}
.sw{position:absolute;right:50px;bottom:44px;font-size:26px;font-weight:800;color:#bcd3f2}
.hd{position:absolute;top:150px;left:60px;right:60px}.hd h1{font-size:68px}.hd p{font-size:28px;font-weight:700;color:#bcd3f2;margin-top:12px}
.tiles{position:absolute;top:360px;left:50px;right:50px;display:grid;grid-template-columns:1fr 1fr;gap:18px}
.tl{background:#fff;color:#0c1a34;border-radius:26px;padding:26px 30px;min-height:190px;display:flex;flex-direction:column;justify-content:center}
.tl small{font-size:24px;font-weight:800;color:#55657e;text-transform:uppercase;letter-spacing:.06em}
.tl b{font-size:52px;font-weight:800;margin-top:8px;line-height:1.05}.tl.w{grid-column:span 2;min-height:150px}.tl.w b{font-size:40px}
.tx{position:absolute;top:360px;left:60px;right:60px;font-size:40px;font-weight:600;line-height:1.35}
.li{position:absolute;top:360px;left:50px;right:50px;display:grid;gap:18px}
.it{background:rgba(255,255,255,.1);border-radius:24px;padding:26px 30px;display:grid;grid-template-columns:70px 1fr;gap:10px;align-items:center;font-size:34px;font-weight:700;line-height:1.25}
.it span{font-size:50px}.it small{display:block;font-size:26px;font-weight:600;color:#bcd3f2;margin-top:4px}
.v{position:absolute;inset:0;background:rgba(10,20,36,.55)}
.pg{position:absolute;top:150px;bottom:96px;left:50px;right:50px;display:flex;flex-direction:column;gap:22px}
.pg>h1{font-size:72px;padding:0 10px 8px}.pg>h1 small{display:block;font-size:32px;font-weight:700;color:#bcd3f2;margin-top:14px}
.gr{flex:1;display:flex;flex-direction:column;gap:22px;min-height:0}
.gr>.it{flex:1;font-size:42px;grid-template-columns:90px 1fr;padding:22px 34px}.gr>.it span{font-size:62px}.gr>.it small{font-size:31px;margin-top:8px}
.cd{flex:1;background:#fff;color:#0c1a34;border-radius:28px;padding:22px 36px;display:flex;flex-direction:column;justify-content:center}
.cd small{font-size:26px;font-weight:800;color:#55657e;text-transform:uppercase;letter-spacing:.06em}
.cd b{font-size:50px;font-weight:800;margin-top:10px;line-height:1.12}
.ds{flex:1.6;background:rgba(255,255,255,.1);border-radius:28px;padding:30px 38px;display:flex;align-items:center;font-size:40px;font-weight:600;line-height:1.38}
.row{display:flex;gap:22px;flex:1}.row>.cd{flex:1}
.c{position:absolute;top:0;bottom:0;left:60px;right:60px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:34px}
.c h1{font-size:84px}.b{background:#fff;color:#0c1a34;border-radius:999px;padding:24px 56px;font-size:58px;font-weight:800}
.c p{font-size:40px;font-weight:700;color:#bcd3f2;line-height:1.25}.c .u{font-size:40px;font-weight:800;color:#fff}"""


def jour_txt(d):
    import datetime as dt
    x = dt.date.fromisoformat(d)
    return f"{JOURS[x.weekday()]} {x.day} {MOIS[x.month - 1]}"


def couverture(c, kicker, sous):
    ph = (f'<div class="pf"><img src="{(R / c["photo"]).resolve().as_uri()}"></div>' if c.get("photo") else "")
    top = "910px" if c.get("photo") else "420px"
    return f"""<style>{CSS2}.cv{{top:{top}}}</style>{brand("Samedi " + jour_txt(c["date"]).split(" ", 1)[1])}{ph}
<div class="cv"><div class="k">{e(kicker)}</div><h1>{e(c["titre"])}</h1><p>{e(sous)}</p></div>
<div class="sw">Faites glisser →</div>"""


def abonne(c):
    return f"""<style>{CSS2}body{{background:radial-gradient(70% 50% at 80% 10%,rgba(255,200,130,.18),transparent 60%),linear-gradient(170deg,#0a1424,#16345a)}}</style>{brand()}
<div class="c"><h1>Le bon air de la montagne,<br>chaque matin</h1><div class="b">+ Abonne-toi</div>
<p>Webcams et météo de Megève<br>tous les matins à 9h</p><div class="u">@megeveparcoeur</div></div>"""


def balade(c):
    emo, typ = TYPES.get(c.get("type"), ("🥾", "Balade"))
    hiver = c.get("type") in ("skr", "raq")
    sous = f"{emo} {typ} · {c.get('village') or 'Megève'}"
    v = lambda k: e(c[k]) if c.get(k) else "—"
    fiche = f"""<style>{CSS2}.ds{{font-size:{34 if len(c.get("description") or "") > 330 else 38}px}}</style>{brand("La balade du week-end")}
<div class="pg"><h1>{e(c["titre"])}<small>{emo} {e(typ)} · {e(c.get("village") or "")}</small></h1>
<div class="row"><div class="cd"><small>Durée</small><b>⏱ {v("duree")}</b></div><div class="cd"><small>Dénivelé +</small><b>↗ {v("denivele")}</b></div></div>
<div class="row"><div class="cd"><small>Distance</small><b>{v("km") + (" km" if c.get("km") else "")}</b></div><div class="cd"><small>Niveau</small><b>{e(NIVEAUX.get(c.get("niveau") or "", "—"))}</b></div></div>
<div class="cd"><small>Départ</small><b style="font-size:40px">📍 {v("depart")}</b></div>
<div class="ds">{e(c.get("description") or "")}</div></div>
<div class="ft"><span>Fiches officielles des offices de tourisme</span><b>megeveparcoeur.fr/balades</b></div>"""
    if hiver:
        conseils = [("🏔️", "Consultez le bulletin d'avalanche", "Météo-France, et la météo du jour"),
                    ("🚩", "Restez sur l'itinéraire balisé", "et respectez ses horaires d'ouverture"),
                    ("🔦", "Partez équipé", "couches chaudes, eau, lampe frontale"),
                    ("📱", "Prévenez un proche", "de votre itinéraire et de l'heure de retour")]
    else:
        conseils = [("⛅", "Regardez la météo", "les orages arrivent vite en montagne"),
                    ("🥾", "Bonnes chaussures", "et de l'eau en quantité"),
                    ("🚩", "Restez sur les sentiers balisés", "et refermez les barrières des alpages"),
                    ("📱", "Prévenez un proche", "de votre itinéraire et de l'heure de retour")]
    rows = "".join(f'<div class="it"><span>{a}</span><div>{e(b)}<small>{e(x)}</small></div></div>' for a, b, x in conseils)
    avant = f"""<style>{CSS2}</style>{brand("La balade du week-end")}
<div class="pg"><h1>Avant de partir</h1><div class="gr">{rows}</div></div>
<div class="ft"><span>La montagne se savoure en sécurité</span><b>megeveparcoeur.fr</b></div>"""
    return [couverture(c, "La balade du week-end", sous), fiche, avant, abonne(c)]


def coup(c):
    sous = f"{c.get('quand') or ''}"
    v = lambda k: e(c[k]) if c.get(k) else "—"
    infos = f"""<style>{CSS2}.ds{{font-size:{46 if len(c.get("quoi") or "") < 160 else 40}px}}</style>{brand("Le coup de cœur du week-end")}
<div class="pg"><h1>{e(c["titre"])}</h1>
<div class="cd"><small>Quand</small><b>🕒 {v("quand")}</b></div>
<div class="cd"><small>Où</small><b>📍 {v("lieu")}</b></div>
{'<div class="cd"><small>Prix</small><b>🎟 ' + v("prix") + '</b></div>' if c.get("prix") else ""}
<div class="ds">{e(c.get("quoi") or "")}</div></div>
<div class="ft"><span>D'après l'agenda de megeveparcoeur.fr</span><b>megeveparcoeur.fr/#agenda</b></div>"""
    out = [couverture(c, "Le coup de cœur du week-end", sous), infos]
    if c.get("autres"):
        rows = "".join(f'<div class="it"><span>⭐</span><div>{e(a["titre"])}<small>{e(a.get("quand", ""))} · '
                       f'{e(a.get("lieu", ""))}</small></div></div>' for a in c["autres"][:4])
        out.append(f"""<style>{CSS2}</style>{brand("Le coup de cœur du week-end")}
<div class="pg"><h1>Aussi ce week-end</h1><div class="gr">{rows}</div></div>
<div class="ft"><span>Tout le programme</span><b>megeveparcoeur.fr/#agenda</b></div>""")
    out.append(abonne(c))
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    c = json.load(open(sys.argv[1], encoding="utf-8"))
    if c.get("photo") and not (R / c["photo"]).exists():
        sys.exit(f"ATTENTION : photo introuvable {c['photo']}")
    if c.get("photo"):
        ph = json.load(open(R / "data/photos.json", encoding="utf-8"))
        if any(p.get("src") == c["photo"] and p.get("by") for p in ph):
            sys.exit("ATTENTION : cette photo appartient à un abonné (champ « by ») : interdite ici")
    slides = balade(c) if c.get("rubrique") == "balade" else coup(c)
    tmp = pathlib.Path(tempfile.mkdtemp())
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1080, "height": 1350})
        for i, s in enumerate(slides, 1):
            f = tmp / f"s{i}.html"; f.write_text("<!DOCTYPE html><meta charset=utf-8>" + s, encoding="utf-8")
            pg.goto(f.as_uri()); pg.wait_for_timeout(400)
            # texte qui déborde ?
            if pg.evaluate("[...document.querySelectorAll('.tx,.li,.tiles,.cv,.hd')].some(el => el.getBoundingClientRect().bottom > 1290 && el.getBoundingClientRect().top < 1350)"
                           " || [...document.querySelectorAll('.pg,.pg *')].some(el => el.scrollHeight > el.clientHeight + 2 || el.getBoundingClientRect().bottom > 1260)"):
                print(f"ATTENTION : image {i} : le texte descend trop bas (raccourcis-le)")
            png = tmp / f"s{i}.png"; pg.screenshot(path=str(png))
            dst = R / "instagram" / f"rubrique-{c['date']}-{i}.jpg"
            Image.open(png).convert("RGB").save(dst, quality=90)
            out.append(dst)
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
    sdst = R / "instagram" / f"rubrique-{c['date']}-story.jpg"
    Image.open(tmp / "story.png").convert("RGB").save(sdst, quality=90)
    for f in out:
        print(f)
    print(sdst)
    print("IMAGES", len(out))


if __name__ == "__main__":
    main()
