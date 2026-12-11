"""Fiche parcelle en PDF : verdict, carte de situation, détail de la note, sources et dates.

Généré en Python pur (fpdf2, sans bibliothèque ni binaire système) depuis la base locale : la
carte de situation est DESSINÉE en vectoriel à partir du cadastre importé (parcelles voisines,
bâti, limites et libellés des zones du PLU, encart de la commune), sans fond de carte en ligne —
le PDF se produit hors réseau et chaque trait a une source datée listée en fin de fiche.

Polices standard du PDF (Helvetica) en codage Windows-1252 : les caractères hors de ce jeu
(≥, →, espaces fines…) sont remplacés par un équivalent lisible (``_t``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable

from fpdf import FPDF
from fpdf.fonts import FontFace
from sqlalchemy import Connection, text

from scoring.nombres import fr

LARGEUR = 182.0  # mm utiles (A4 210 mm, marges 14 mm)
MARGE = 14.0
CARTE_H = 98.0
ENCART = 35.0  # côté de l'encart de la commune, mm
GRIS = (110, 110, 104)
GRIS_CLAIR = (200, 200, 194)
NOIR = (27, 27, 25)
# Mêmes palettes que l'interface (frontend/src/lib/notes.ts) : ColorBrewer YlGnBu (https://colorbrewer2.org),
# de 1 à 5 classes.
PALETTES = {
    1: ["#253494"], 2: ["#edf8b1", "#2c7fb8"], 3: ["#edf8b1", "#7fcdbb", "#2c7fb8"],
    4: ["#ffffcc", "#a1dab4", "#41b6c4", "#225ea8"], 5: ["#ffffcc", "#a1dab4", "#41b6c4", "#2c7fb8", "#253494"],
}
LIBELLES_CRITERES = {
    "surface_utile": "Surface en zone U ou AU", "absence_bati": "Absence de bâti", "risques": "Hors zone inondable",
    "forme": "Forme compacte", "marche": "Ventes de terrain proches",
    "info:surfaces": "Surfaces (information)", "info:azi": "Atlas des zones inondables (information)",
}
LIBELLES_STATUT = {"a_voir": "À voir", "visitee": "Visitée", "ecartee": "Écartée"}
LIBELLES_COUCHES = {
    "commune": "Limites communales", "parcelle": "Parcelles (cadastre)", "batiment_cadastre": "Bâti (cadastre)",
    "batiment_bdtopo": "Bâti (BD TOPO)", "document_urbanisme": "Documents d'urbanisme", "zone_urba": "Zonage du PLU",
    "azi": "Atlas des zones inondables",
    "prescription": "Prescriptions du PLU", "servitude": "Servitudes d'utilité publique",
    "zone_inondable_tri": "Zones inondables (TRI)", "zone_inondable_ppri": "Zones inondables (PPRI)",
    "mutation": "Ventes DVF", "mutation_parcelle": "Ventes DVF (liens parcelles)",
}
REMPLACEMENTS = str.maketrans({
    "≥": ">=", "≤": "<=", "→": "->", "←": "<-", "−": "-", "‑": "-", "↗": "", "≈": "~", "✓": "", "✕": "x",
    " ": " ", " ": " ", "​": "", "·": "·",
})


def _t(s: Any) -> str:
    """Texte sûr pour les polices standard (Windows-1252)."""
    if s is None:
        return ""
    return str(s).translate(REMPLACEMENTS).encode("cp1252", "replace").decode("cp1252")


def _nombre(x: float | None, decimales: int = 0) -> str:
    if x is None:
        return "—"
    s = f"{x:,.{decimales}f}".replace(",", " ").replace(".", ",")
    return s


def _date(x: Any, heure: bool = False) -> str:
    if x is None or x == "":
        return "—"
    if isinstance(x, datetime):
        return x.astimezone().strftime("%d/%m/%Y %H:%M" if heure else "%d/%m/%Y")
    s = str(x)
    if len(s) == 8 and s.isdigit():
        return f"{s[6:8]}/{s[4:6]}/{s[0:4]}"
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        try:
            d = datetime.fromisoformat(s)
        except ValueError:
            return s
        if heure and "T" in s:
            return d.astimezone().strftime("%d/%m/%Y %H:%M")
        return f"{s[8:10]}/{s[5:7]}/{s[0:4]}"
    return s


def _dates(x: str | None) -> str:
    return " ; ".join(_date(d) for d in x.split(" ; ")) if x else "date inconnue"


def _rgb(hexa: str) -> tuple[int, int, int]:
    return int(hexa[1:3], 16), int(hexa[3:5], 16), int(hexa[5:7], 16)


@dataclass(frozen=True)
class Echelle:
    """Échelle de couleur de la note : classes (min, max, couleur) de la plus basse à la plus haute."""

    relative: bool
    classes: tuple[tuple[float, float, str], ...]


ECHELLE_ABSOLUE = Echelle(False, tuple((i * 20.0, (i + 1) * 20.0, c) for i, c in enumerate(PALETTES[5])))


def lire_echelle(parametre: str | None) -> Echelle:
    """Échelle relative au résultat de l'écran, « 93.4-97.8;97.9-99.5;… » (une classe min-max par « ; »,
    frontend/src/lib/notes.ts echelleVersParametre) ; absente : échelle absolue 0-100. ValueError si invalide."""
    if not parametre:
        return ECHELLE_ABSOLUE
    morceaux = parametre.split(";")
    if not 2 <= len(morceaux) <= 5:
        raise ValueError("échelle : de 2 à 5 classes « min-max » séparées par « ; »")
    bornes: list[tuple[float, float]] = []
    for m in morceaux:
        a, sep, b = m.partition("-")
        mini, maxi = float(a), float(b or "nan")
        if not sep or not 0 <= mini <= maxi <= 100 or (bornes and mini <= bornes[-1][1]):
            raise ValueError(f"échelle : classe « {m} » invalide (bornes de 0 à 100, croissantes et disjointes)")
        bornes.append((mini, maxi))
    palette = PALETTES[len(bornes)]
    return Echelle(True, tuple((a, b, palette[i]) for i, (a, b) in enumerate(bornes)))


def couleur_note(note: float, echelle: Echelle = ECHELLE_ABSOLUE) -> tuple[int, int, int]:
    couleur = echelle.classes[0][2]
    for mini, _, c in echelle.classes:
        if note >= mini:
            couleur = c
    return _rgb(couleur)


def texte_sur(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    """Blanc sur les teintes foncées (luminance relative WCAG < 0,3), comme les pastilles de l'interface."""
    lin = [c / 255 / 12.92 if c / 255 <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb]
    return (255, 255, 255) if 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2] < 0.3 else NOIR


def _bornes(mini: float, maxi: float) -> str:
    return fr(mini) if mini == maxi else f"{fr(mini)} – {fr(maxi)}"


def _reference(f: dict) -> str:
    r = f["reference"]
    if r["section"] and r["numero"]:
        return f"{r['section'].lstrip('0') or r['section']} {r['numero']}"
    return f["id"]


# --- données de la carte -------------------------------------------------------------------------

def _anneaux(geo: dict) -> Iterable[tuple[str, list]]:
    """(« poly » | « ligne », anneau ou ligne) pour toute géométrie GeoJSON."""
    t = geo.get("type")
    if t == "Polygon":
        for i, a in enumerate(geo["coordinates"]):
            yield ("poly" if i == 0 else "trou"), a
    elif t == "MultiPolygon":
        for p in geo["coordinates"]:
            for i, a in enumerate(p):
                yield ("poly" if i == 0 else "trou"), a
    elif t == "LineString":
        yield "ligne", geo["coordinates"]
    elif t == "MultiLineString":
        for l in geo["coordinates"]:
            yield "ligne", l
    elif t == "GeometryCollection":
        for g in geo["geometries"]:
            yield from _anneaux(g)


def _donnees_carte(conn: Connection, parcelle_id: str, rapport: float) -> dict[str, Any] | None:
    b = conn.execute(text("""
        SELECT ST_XMin(geom) AS x0, ST_YMin(geom) AS y0, ST_XMax(geom) AS x1, ST_YMax(geom) AS y1, code_insee
        FROM parcelle WHERE id = :id"""), {"id": parcelle_id}).first()
    if b is None:
        return None
    cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
    # Emprise : la parcelle et ses abords (2,6 fois sa taille, 180 m de large au moins), au rapport du cadre.
    largeur = max((b.x1 - b.x0) * 2.6, (b.y1 - b.y0) * 2.6 * rapport, 180.0)
    hauteur = largeur / rapport
    e = (cx - largeur / 2, cy - hauteur / 2, cx + largeur / 2, cy + hauteur / 2)
    p = {"x0": e[0], "y0": e[1], "x1": e[2], "y1": e[3], "id": parcelle_id}
    boite = "ST_MakeEnvelope(:x0, :y0, :x1, :y1, 2154)"
    parcelles = conn.execute(text(f"""
        SELECT id = :id AS cible, ST_AsGeoJSON(ST_ClipByBox2D(geom, {boite}), 2) AS g
        FROM parcelle WHERE geom && {boite} LIMIT 4000"""), p).all()
    bati = conn.execute(text(f"""
        SELECT ST_AsGeoJSON(ST_ClipByBox2D(geom, {boite}), 2) AS g
        FROM batiment WHERE geom && {boite} LIMIT 6000"""), p).all()
    zones = conn.execute(text(f"""
        WITH z AS (SELECT libelle, famille, ST_ClipByBox2D(geom, {boite}) AS g FROM zone_urba WHERE geom && {boite})
        SELECT libelle, famille, ST_AsGeoJSON(ST_Boundary(g), 2) AS bord,
               ST_X(ST_PointOnSurface(g)) AS lx, ST_Y(ST_PointOnSurface(g)) AS ly, ST_Area(g) AS aire
        FROM z WHERE NOT ST_IsEmpty(g) AND ST_Dimension(g) = 2 LIMIT 400"""), p).all()
    commune = conn.execute(text("""
        SELECT ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 25), 0) AS g,
               ST_XMin(geom) AS x0, ST_YMin(geom) AS y0, ST_XMax(geom) AS x1, ST_YMax(geom) AS y1
        FROM commune WHERE code_insee = :c"""), {"c": b.code_insee}).first()
    return {"emprise": e, "centre": (cx, cy), "parcelles": parcelles, "bati": bati, "zones": zones,
            "commune": commune}


# --- document ------------------------------------------------------------------------------------

class _Pdf(FPDF):
    pied = ""

    def footer(self) -> None:
        self.set_y(-11)
        self.set_font("helvetica", "", 6.8)
        self.set_text_color(*GRIS)
        self.cell(LARGEUR - 20, 4, _t(self.pied), align="L")
        self.cell(20, 4, f"page {self.page_no()}/{{nb}}", align="R")


def _titre_section(pdf: _Pdf, titre: str, compte: str | None = None) -> None:
    if pdf.get_y() > 262:
        pdf.add_page()
    pdf.ln(2.5)
    pdf.set_draw_color(*GRIS_CLAIR)
    pdf.set_line_width(0.2)
    pdf.line(MARGE, pdf.get_y(), MARGE + LARGEUR, pdf.get_y())
    pdf.ln(1.8)
    pdf.set_font("helvetica", "B", 10.5)
    pdf.set_text_color(*NOIR)
    pdf.cell(LARGEUR - 50, 5.5, _t(titre))
    if compte:
        pdf.set_font("helvetica", "", 8)
        pdf.set_text_color(*GRIS)
        pdf.cell(50, 5.5, _t(compte), align="R")
    pdf.ln(6.5)


def _paragraphe(pdf: _Pdf, texte: str, taille: float = 8.6, gris: bool = False, style: str = "") -> None:
    pdf.set_font("helvetica", style, taille)
    pdf.set_text_color(*(GRIS if gris else NOIR))
    pdf.multi_cell(LARGEUR, taille * 0.47, _t(texte), new_x="LMARGIN", new_y="NEXT")


def _tableau(pdf: _Pdf, entetes: list[str], lignes: list[list[str]], largeurs: tuple[float, ...],
             alignements: tuple[str, ...] | None = None, taille: float = 7.4) -> None:
    pdf.set_font("helvetica", "", taille)
    pdf.set_text_color(*NOIR)
    pdf.set_draw_color(*GRIS_CLAIR)
    pdf.set_fill_color(255, 255, 255)  # table() prend la couleur de remplissage courante comme fond des cellules
    pdf.set_line_width(0.15)
    with pdf.table(width=LARGEUR, col_widths=largeurs, text_align=alignements or "LEFT", line_height=taille * 0.47,
                   borders_layout="HORIZONTAL_LINES", padding=(1.1, 1.2, 1.1, 0),
                   headings_style=FontFace(emphasis="BOLD", color=GRIS, size_pt=taille - 0.4)) as t:
        r = t.row()
        for e in entetes:
            r.cell(_t(e))
        for ligne in lignes:
            r = t.row()
            for c in ligne:
                r.cell(_t(c))


def _entete(pdf: _Pdf, f: dict, suivi: dict | None, edition: datetime, echelle: Echelle) -> None:
    pdf.set_font("helvetica", "B", 7.2)
    pdf.set_text_color(*GRIS)
    pdf.cell(LARGEUR / 2, 4, "UNIWORK IMMO  ·  FICHE PARCELLE")
    pdf.set_font("helvetica", "", 7.2)
    pdf.cell(LARGEUR / 2, 4, _t(f"Éditée le {edition:%d/%m/%Y à %H:%M}"), align="R", new_x="LMARGIN", new_y="NEXT")
    y = pdf.get_y() + 2
    pdf.set_xy(MARGE, y)
    pdf.set_font("helvetica", "B", 18)
    pdf.set_text_color(*NOIR)
    pdf.cell(LARGEUR - 40, 9, _t(f"{f['reference']['commune']} · {_reference(f)}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 8.2)
    pdf.set_text_color(*GRIS)
    r = f["reference"]
    pdf.cell(LARGEUR - 40, 4.5, _t(f"Identifiant {f['id']} · commune {r['code_insee']} · section {r['section'] or '—'}, "
                                   f"n° {r['numero'] or '—'}"), new_x="LMARGIN", new_y="NEXT")
    # Note : pastille dans la couleur de sa classe (la même que la carte de l'interface).
    x = MARGE + LARGEUR - 32
    if f["note"]:
        n = float(f["note"]["valeur"])
        fond = couleur_note(n, echelle)
        pdf.set_fill_color(*fond)
        pdf.set_draw_color(160, 160, 150)
        pdf.rect(x, y, 32, 14, style="DF", round_corners=True, corner_radius=1.5)
        pdf.set_xy(x, y + 1.2)
        pdf.set_font("helvetica", "B", 17)
        pdf.set_text_color(*texte_sur(fond))
        pdf.cell(32, 8, _nombre(n, 1), align="C")
        pdf.set_xy(x, y + 8.6)
        pdf.set_font("helvetica", "", 6.3)
        pdf.cell(32, 4, _t("note sur 100"), align="C")
        pdf.set_xy(x, y + 14.6)
        pdf.set_text_color(*GRIS)
        pdf.cell(32, 3.5, _t(f"poids {f['note']['poids_version']}"), align="C")
    else:
        pdf.set_xy(x, y + 3)
        pdf.set_font("helvetica", "B", 9)
        pdf.set_text_color(*NOIR)
        pdf.cell(32, 6, "Note non calculée", align="C")
    pdf.set_xy(MARGE, y + 15)
    if suivi:
        pdf.set_font("helvetica", "B", 8.6)
        pdf.set_text_color(*NOIR)
        statut = LIBELLES_STATUT.get(suivi["statut"], suivi["statut"])
        note = f" — {suivi['note_libre']}" if suivi["note_libre"] else ""
        pdf.multi_cell(LARGEUR - 36, 4.2, _t(f"Suivi : {statut} (le {_date(suivi['modifie_le'], True)}){note}"),
                       new_x="LMARGIN", new_y="NEXT")
    pdf.set_y(max(pdf.get_y(), y + 19) + 1)


def _verdict(pdf: _Pdf, f: dict) -> None:
    a, b, c = f["verdict"]
    lignes = [("INTÉRÊT", a.split(" — ", 1)[1] if " — " in a else a),
              ("CONTRAINTES", b.removeprefix("Contraintes : ")), ("À VÉRIFIER", c.removeprefix("À vérifier : "))]
    pdf.set_draw_color(*NOIR)
    pdf.set_line_width(0.5)
    haut = pdf.get_y()
    for libelle, texte in lignes:
        y = pdf.get_y()
        pdf.set_x(MARGE + 3)
        pdf.set_font("helvetica", "B", 7)
        pdf.set_text_color(*GRIS)
        pdf.cell(25, 4.6, _t(libelle))
        pdf.set_font("helvetica", "", 9)
        pdf.set_text_color(*NOIR)
        pdf.multi_cell(LARGEUR - 28, 4.4, _t(texte), new_x="LMARGIN", new_y="NEXT")
        pdf.set_y(max(pdf.get_y(), y + 4.6) + 1.2)
    pdf.line(MARGE, haut, MARGE, pdf.get_y() - 1.2)


def _carte(pdf: _Pdf, f: dict, carte: dict | None, echelle: Echelle) -> None:
    _titre_section(pdf, "Carte de situation", "cadastre et PLU importés · Lambert-93")
    x0m, y0m, w, h = MARGE, pdf.get_y(), LARGEUR, CARTE_H
    pdf.set_draw_color(*GRIS)
    pdf.set_line_width(0.25)
    pdf.rect(x0m, y0m, w, h)
    if carte is None:
        pdf.set_xy(x0m, y0m + h / 2)
        pdf.cell(w, 5, "Géométrie indisponible", align="C")
        pdf.set_y(y0m + h + 2)
        return
    ex0, ey0, ex1, ey1 = carte["emprise"]
    k = w / (ex1 - ex0)  # mm par mètre

    def pt(x: float, y: float) -> tuple[float, float]:
        return x0m + (x - ex0) * k, y0m + (ey1 - y) * k

    # rect_clip seul émet « q … Q » sans rétablir l'état interne de fpdf2 (couleurs) : local_context le fait.
    with pdf.local_context(), pdf.rect_clip(x0m, y0m, w, h):
        # Bâti : gris clair plein.
        pdf.set_fill_color(214, 214, 208)
        pdf.set_draw_color(170, 170, 164)
        pdf.set_line_width(0.08)
        for (g,) in carte["bati"]:
            for genre, a in _anneaux(json.loads(g)):
                if genre == "poly" and len(a) > 2:
                    pdf.polygon([pt(*c[:2]) for c in a], style="DF")
        # Parcelles voisines : contours fins.
        pdf.set_draw_color(150, 150, 144)
        pdf.set_line_width(0.12)
        cible = []
        for est_cible, g in carte["parcelles"]:
            geo = json.loads(g)
            if est_cible:
                cible.append(geo)
                continue
            for genre, a in _anneaux(geo):
                if len(a) > 1:
                    pdf.polyline([pt(*c[:2]) for c in a])
        # Limites des zones du PLU : tirets, libellé au cœur de la zone visible.
        pdf.set_draw_color(70, 70, 66)
        pdf.set_line_width(0.3)
        pdf.set_dash_pattern(dash=1.6, gap=1.0)
        for z in carte["zones"]:
            for genre, a in _anneaux(json.loads(z.bord)):
                if len(a) > 1:
                    pdf.polyline([pt(*c[:2]) for c in a])
        pdf.set_dash_pattern()
        pdf.set_font("helvetica", "B", 7.5)
        pdf.set_text_color(70, 70, 66)
        for z in carte["zones"]:
            if z.aire * k * k < 60:  # zone trop petite à cette échelle pour porter un libellé
                continue
            lx, ly = pt(z.lx, z.ly)
            if lx > x0m + w - ENCART - 6 and ly < y0m + ENCART + 6:  # sous l'encart de la commune
                continue
            libelle = _t(z.libelle or z.famille)
            pdf.set_fill_color(255, 255, 255)
            lw = pdf.get_string_width(libelle) + 2
            pdf.set_xy(lx - lw / 2, ly - 2)
            pdf.cell(lw, 4, libelle, align="C", fill=True)
        # La parcelle : couleur de sa note, contour noir épais.
        note = f["note"]["valeur"] if f["note"] else None
        pdf.set_fill_color(*(couleur_note(note, echelle) if note is not None else (255, 255, 255)))
        pdf.set_draw_color(0, 0, 0)
        pdf.set_line_width(0.7)
        for geo in cible:
            for genre, a in _anneaux(geo):
                if genre == "poly" and len(a) > 2:
                    pdf.polygon([pt(*c[:2]) for c in a], style="DF")
                elif len(a) > 1:
                    pdf.polyline([pt(*c[:2]) for c in a])
        cx, cy = pt(*carte["centre"])
        etiquette = _t(_reference(f))
        pdf.set_font("helvetica", "B", 8)
        lw = pdf.get_string_width(etiquette) + 3
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(0, 0, 0)
        pdf.set_line_width(0.25)
        pdf.set_text_color(0, 0, 0)
        pdf.set_xy(cx - lw / 2, cy - 2.4)
        pdf.cell(lw, 4.8, etiquette, align="C", fill=True, border=1)
    _encart_commune(pdf, carte, x0m + w - ENCART - 2, y0m + 2)
    _echelle_nord(pdf, k, x0m, y0m, w, h)
    pdf.set_y(y0m + h + 1.5)
    _legende_carte(pdf, note, echelle)


def _encart_commune(pdf: _Pdf, carte: dict, x: float, y: float) -> None:
    c = carte["commune"]
    if c is None:
        return
    taille = ENCART
    pdf.set_fill_color(255, 255, 255)
    pdf.set_draw_color(*GRIS)
    pdf.set_line_width(0.2)
    pdf.rect(x, y, taille, taille, style="DF")
    marge = 2.5
    k = (taille - 2 * marge) / max(c.x1 - c.x0, c.y1 - c.y0)
    ox = x + marge + ((taille - 2 * marge) - (c.x1 - c.x0) * k) / 2
    oy = y + marge + ((taille - 2 * marge) - (c.y1 - c.y0) * k) / 2

    def pt(px: float, py: float) -> tuple[float, float]:
        return ox + (px - c.x0) * k, oy + (c.y1 - py) * k

    pdf.set_fill_color(240, 240, 236)
    pdf.set_draw_color(90, 90, 86)
    for genre, a in _anneaux(json.loads(c.g)):
        if genre == "poly" and len(a) > 2:
            pdf.polygon([pt(*p[:2]) for p in a], style="DF")
    ex0, ey0, ex1, ey1 = carte["emprise"]
    (ax, ay), (bx, by) = pt(ex0, ey1), pt(ex1, ey0)
    pdf.set_draw_color(0, 0, 0)
    pdf.set_line_width(0.35)
    pdf.rect(ax, ay, max(bx - ax, 1.2), max(by - ay, 1.2))
    px, py = pt(*carte["centre"])
    pdf.set_fill_color(0, 0, 0)
    pdf.circle(x=px, y=py, radius=0.9, style="F")


def _echelle_nord(pdf: _Pdf, k: float, x: float, y: float, w: float, h: float) -> None:
    cible = w / 5 / k  # un cinquième du cadre, en mètres
    pas = max(v for v in (5, 10, 20, 25, 50, 100, 200, 250, 500, 1000) if v <= max(cible, 5))
    longueur = pas * k
    bx, by = x + 4, y + h - 6
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(bx - 1.5, by - 4.5, longueur + 18, 7, style="F")
    pdf.set_draw_color(0, 0, 0)
    pdf.set_line_width(0.45)
    pdf.line(bx, by, bx + longueur, by)
    pdf.line(bx, by - 1.2, bx, by + 0.6)
    pdf.line(bx + longueur, by - 1.2, bx + longueur, by + 0.6)
    pdf.set_font("helvetica", "", 7)
    pdf.set_text_color(0, 0, 0)
    pdf.set_xy(bx + longueur + 1.5, by - 2)
    pdf.cell(14, 3.5, f"{pas} m")
    # Nord : flèche en haut à gauche.
    nx, ny = x + 7, y + 5
    pdf.set_fill_color(0, 0, 0)
    pdf.polygon([(nx, ny), (nx - 2.2, ny + 6), (nx, ny + 4.6), (nx + 2.2, ny + 6)], style="F")
    pdf.set_font("helvetica", "B", 7)
    pdf.set_xy(nx - 3, ny + 6.3)
    pdf.cell(6, 3.5, "N", align="C")


def _legende_carte(pdf: _Pdf, note: float | None, echelle: Echelle) -> None:
    pdf.set_font("helvetica", "", 7)
    pdf.set_text_color(*GRIS)
    x, y = MARGE, pdf.get_y() + 0.8

    def case(remplir: tuple[int, int, int] | None, bord: tuple[int, int, int], epais: float, tirets: bool,
             libelle: str) -> None:
        nonlocal x
        pdf.set_draw_color(*bord)
        pdf.set_line_width(epais)
        if tirets:
            pdf.set_dash_pattern(dash=1.2, gap=0.8)
            pdf.line(x, y + 1.6, x + 6, y + 1.6)
            pdf.set_dash_pattern()
        elif remplir:
            pdf.set_fill_color(*remplir)
            pdf.rect(x, y, 6, 3.2, style="DF")
        else:
            pdf.rect(x, y, 6, 3.2)
        pdf.set_xy(x + 7, y - 0.4)
        pdf.cell(pdf.get_string_width(_t(libelle)) + 1, 4, _t(libelle))
        x += 7 + pdf.get_string_width(_t(libelle)) + 5

    case(couleur_note(note, echelle) if note is not None else (255, 255, 255), (0, 0, 0), 0.6, False,
         "la parcelle (couleur de sa note)")
    case(None, (150, 150, 144), 0.15, False, "autres parcelles")
    case((214, 214, 208), (170, 170, 164), 0.1, False, "bâti")
    case(None, (70, 70, 66), 0.3, True, "limite de zone du PLU (libellé)")
    # Échelle de la note : celle de la carte de l'écran d'où la fiche a été éditée.
    x, y = MARGE, y + 5
    titre = "Note, échelle relative au résultat :" if echelle.relative else "Note, échelle absolue 0-100 :"
    pdf.set_xy(x, y - 0.4)
    pdf.cell(pdf.get_string_width(_t(titre)) + 1, 4, _t(titre))
    x += pdf.get_string_width(_t(titre)) + 4
    for mini, maxi, couleur in reversed(echelle.classes):
        case(_rgb(couleur), (150, 150, 144), 0.15, False, _bornes(mini, maxi))
    pdf.set_y(y + 5)


def _faits(pdf: _Pdf, f: dict) -> None:
    s = f["surfaces"]
    risque = next((d.get("etat") for d in (f["note"] or {}).get("detail", []) if d.get("critere") == "risques"), None)
    recouvre = [r for r in f["risques"] if r["etat"] != "contact"]
    faits = [
        ("Surface cadastrale", "INCONNUE" if s["contenance_m2"] is None else f"{_nombre(s['contenance_m2'])} m²"),
        ("En zone U ou AU", "INCONNU" if s["surface_u_au_m2"] is None
         else f"{_nombre(s['surface_u_au_m2'], 1)} m² ({_nombre(s['part_u_au_pct'])} %)"),
        ("Bâti identifié", "INCONNU" if f["bati"]["etat"] == "inconnu" else
         "aucun" if f["bati"]["etat"] == "absent" else f"{_nombre(f['bati']['emprise_pct'])} % d'emprise"),
        ("Zone inondable", "INCONNUE" if risque == "inconnu" else
         ", ".join(sorted({r["niveau"] or "?" for r in recouvre})) if recouvre else "non identifiée"),
    ]
    y = pdf.get_y() + 1
    larg = LARGEUR / 4
    pdf.set_draw_color(*GRIS_CLAIR)
    pdf.set_line_width(0.2)
    for i, (libelle, valeur) in enumerate(faits):
        x = MARGE + i * larg
        pdf.rect(x, y, larg, 12)
        pdf.set_xy(x + 2, y + 1.5)
        pdf.set_font("helvetica", "", 6.8)
        pdf.set_text_color(*GRIS)
        pdf.cell(larg - 4, 3.5, _t(libelle))
        pdf.set_xy(x + 2, y + 5.5)
        pdf.set_font("helvetica", "B", 9)
        pdf.set_text_color(*NOIR)
        pdf.cell(larg - 4, 5, _t(valeur))
    pdf.set_y(y + 14)


def _detail_note(pdf: _Pdf, f: dict) -> None:
    if not f["note"]:
        _titre_section(pdf, "Détail de la note")
        _paragraphe(pdf, "Note non calculée pour cette parcelle.", gris=True)
        return
    detail = f["note"]["detail"]
    notees = [d for d in detail if d.get("ponderation") is not None]
    _titre_section(pdf, "Détail de la note", f"{len(notees)} critères · poids {f['note']['poids_version']}")
    lignes = []
    for d in notees + [d for d in detail if d.get("ponderation") is None]:
        critere = LIBELLES_CRITERES.get(d["critere"], str(d["critere"]).removeprefix("info:"))
        etat = "INCONNUE" if d.get("etat") == "inconnu" else ("connue" if d.get("etat") else "—")
        points = "" if d.get("points") is None else (
            f"{'+' if d['points'] > 0 else ''}{_nombre(d['points'], 1)} / {_nombre(d['ponderation'])}")
        lignes.append([critere, etat, points, d.get("libelle") or "", f"{d.get('source')} · {_dates(d.get('date'))}"])
    somme = sum(d.get("points") or 0 for d in notees)
    lignes.append(["Total", "", f"{_nombre(somme, 1)}", f"note {_nombre(f['note']['valeur'], 1)} / 100"
                   + (" (bornée à 0-100)" if somme < 0 or somme > 100 else ""), ""])
    _tableau(pdf, ["Critère", "Donnée", "Points", "Explication", "Source et date des données"], lignes,
             (30, 15, 17, 66, 54), ("LEFT", "LEFT", "RIGHT", "LEFT", "LEFT"))


def _zonage(pdf: _Pdf, f: dict) -> None:
    rec = [z for z in f["zones"] if z["etat"] == "recouvrement"]
    _titre_section(pdf, "Zonage et règlement",
                   " · ".join(f"{z['libelle'] or z['famille']} {_nombre(z['part_pct'])} %" for z in rec) or None)
    if not f["zones"]:
        inconnu = f["surfaces"]["surface_u_au_m2"] is None
        _paragraphe(pdf, "Zonage INCONNU : aucun document d'urbanisme importé pour cette commune."
                    if inconnu else "La parcelle ne recoupe aucune zone du PLU.", gris=not inconnu)
        return
    lignes = []
    for z in rec + [z for z in f["zones"] if z["etat"] != "recouvrement"]:
        zone = (z["libelle"] or "—") + (f" — {z['libelong']}" if z["libelong"] else "")
        if z["etat"] == "contact":
            zone += " (simple contact de bord)"
        reglement = z["url_reglement"] or z["reglement"] or "—"
        if z["date_validation"]:
            reglement += f" · validé le {_date(z['date_validation'])}"
        lignes.append([zone, z["famille"], f"{_nombre(z['part_pct'])} %", f"{_nombre(z['intersection_m2'], 1)} m²",
                       reglement])
    _tableau(pdf, ["Zone", "Famille", "Part", "Surface", "Règlement"], lignes, (52, 14, 13, 20, 83),
             ("LEFT", "LEFT", "RIGHT", "RIGHT", "LEFT"))
    docs = {z["document"]["id"]: z["document"] for z in f["zones"] if z.get("document")}
    for d in docs.values():
        _paragraphe(pdf, f"{d['type_document'] or 'Document'} : {d['titre'] or d['id']}"
                    + (f" · version du {_date(d['date_version'])}" if d["date_version"] else "")
                    + (f" · {d['url']}" if d["url"] else ""), taille=7.4, gris=True)


def _contraintes(pdf: _Pdf, f: dict) -> None:
    risque = next((d.get("etat") for d in (f["note"] or {}).get("detail", []) if d.get("critere") == "risques"), None)
    _titre_section(pdf, "Risques, servitudes et prescriptions",
                   "risque INCONNU" if risque == "inconnu" else
                   f"{len(f['risques'])} risque(s) · {len(f['servitudes']) + len(f['prescriptions'])} autre(s)")
    if risque == "inconnu":
        _paragraphe(pdf, "Risque inondation INCONNU : aucune cartographie des zones inondables ne couvre la commune. "
                         "Ce n'est pas une absence de risque.", style="B")
    lignes = []
    etats = {"recouvrement": "recouvre", "contact": "contact de bord", "traverse": "traverse", "ponctuel": "ponctuel"}
    for c in f["risques"] + f["servitudes"] + f["prescriptions"]:
        quoi = {"zone_risque": "Inondation", "servitude": "Servitude", "prescription": "Prescription"}[c["type"]]
        if c["type"] == "zone_risque":
            nom = f"{quoi} {c['niveau'] or c['categorie']}"
        else:
            nom = f"{quoi} {c['categorie'].removeprefix('prescription_')}"
        mesure = etats.get(c["etat"], c["etat"])
        if c["part_pct"] is not None:
            mesure += f" · {_nombre(c['part_pct'])} % ({_nombre(c['intersection_m2'], 1)} m²)"
        if c["longueur_m"] is not None:
            mesure += f" · {_nombre(c['longueur_m'])} m"
        lignes.append([nom, c["libelle"] or "—", mesure, _date(c["date_source"])])
    if lignes:
        _tableau(pdf, ["Objet", "Libellé", "Sur la parcelle", "Source du"], lignes, (36, 76, 46, 24))
    elif risque != "inconnu":
        _paragraphe(pdf, "Aucune zone inondable, servitude ni prescription identifiée sur la parcelle.", gris=True)


def _bati_ventes(pdf: _Pdf, f: dict) -> None:
    b = f["bati"]
    _titre_section(pdf, "Bâti", "INCONNU" if b["etat"] == "inconnu" else f"{len(b['batiments'])} objet(s)")
    if b["etat"] == "inconnu":
        _paragraphe(pdf, "Bâti INCONNU : aucune source de bâti disponible pour cette commune.", style="B")
    elif not b["batiments"]:
        _paragraphe(pdf, "Aucun bâtiment identifié (cadastre et BD TOPO).", gris=True)
    else:
        _tableau(pdf, ["Bâtiment", "Source", "Sur la parcelle", "Source du"],
                 [[x["nature"] or "Bâtiment", "BD TOPO" if x["origine"] == "bdtopo" else "cadastre",
                   f"{x['etat']} · {_nombre(x['intersection_m2'], 1)} m² ({_nombre(x['part_pct'])} %)",
                   _date(x["date_source"])] for x in b["batiments"]], (60, 30, 66, 26))
    v = f["ventes"]
    _titre_section(pdf, "Ventes DVF", "INCONNU" if v["etat"] == "inconnu" else f"{len(v['mutations'])} vente(s)")
    if v["etat"] == "inconnu":
        _paragraphe(pdf, "Ventes INCONNUES : transactions DVF non disponibles pour cette commune.", style="B")
    elif not v["mutations"]:
        _paragraphe(pdf, "Aucune vente connue sur la parcelle dans DVF.", gris=True)
    else:
        _tableau(pdf, ["Date", "Nature", "Valeur foncière", "Prix au m² de terrain", "Remarque"],
                 [[_date(m["date"]), m["nature"], f"{_nombre(m['valeur_fonciere'])} €",
                   "—" if m["prix_m2_terrain"] is None else f"{_nombre(m['prix_m2_terrain'])} €/m²",
                   (f"{m['nb_parcelles']} parcelle(s)" + (f" · {', '.join(m['types_locaux'])}" if m["types_locaux"]
                                                          else "") + (f" · {m['avertissement']}" if m["avertissement"]
                                                                      else ""))]
                  for m in v["mutations"]], (20, 38, 28, 30, 66), ("LEFT", "LEFT", "RIGHT", "RIGHT", "LEFT"))
    _paragraphe(pdf, "Ventes passées seulement : DVF n'indique aucune mise en vente actuelle.", taille=7.2, gris=True)


def _sources(pdf: _Pdf, f: dict, sources: list[Any]) -> None:
    _titre_section(pdf, "Sources et dates", f"{len(sources)} version(s) publiée(s)")
    lignes = [[LIBELLES_COUCHES.get(s.couche, s.couche), s.source, s.millesime or "—", _date(s.publie_le, True),
               s.licence or "—", f"n° {s.id} · {(s.empreinte_sha256 or '')[:12] or '—'}"] for s in sources]
    if lignes:
        _tableau(pdf, ["Donnée", "Source", "Millésime", "Publiée le", "Licence", "Version · empreinte"], lignes,
                 (36, 34, 20, 26, 34, 32), taille=7)
    v = f["version"]
    note = f["note"]
    _paragraphe(pdf, f"Version des données {v['donnees']} ({v['versions_sources']} versions de sources), dernière "
                     f"publication le {_date(v['dernier_import'], True)}. Note calculée le "
                     f"{_date(note['calcule_le'] if note else None, True)} ; poids {v['poids_version']} "
                     f"(empreinte {v['poids_empreinte']}).", taille=7.4, gris=True)
    _paragraphe(pdf, "Présélection à partir de données publiques : une zone U ou AU ne prouve pas la "
                     "constructibilité (règlement, OAP, servitudes, accès et réseaux à vérifier).", taille=7.4,
                gris=True)


def produire(conn: Connection, fiche: dict, suivi: dict | None = None, edition: datetime | None = None,
             echelle: Echelle = ECHELLE_ABSOLUE) -> bytes:
    """PDF de la fiche ``fiche`` (sortie de ``app.fiche.lire_fiche``) ; ``suivi`` de l'utilisateur s'il existe ;
    ``echelle`` : échelle de couleur de la carte de l'écran (``lire_echelle``)."""
    edition = edition or datetime.now().astimezone()
    pdf = _Pdf(orientation="P", unit="mm", format="A4")
    pdf.core_fonts_encoding = "windows-1252"
    pdf.set_margins(MARGE, 12, MARGE)
    pdf.set_auto_page_break(True, margin=15)
    pdf.set_title(_t(f"Fiche parcelle {fiche['id']}"))
    pdf.set_author("Uniwork Immo")
    pdf.set_creator("Uniwork Immo (fpdf2)")
    pdf.pied = (f"Uniwork Immo · {fiche['reference']['commune']} {_reference(fiche)} ({fiche['id']}) · "
                f"données {fiche['version']['donnees']} · éditée le {edition:%d/%m/%Y %H:%M}")
    pdf.add_page()
    _entete(pdf, fiche, suivi, edition, echelle)
    _verdict(pdf, fiche)
    _carte(pdf, fiche, _donnees_carte(conn, fiche["id"], LARGEUR / CARTE_H), echelle)
    _faits(pdf, fiche)
    _detail_note(pdf, fiche)
    _zonage(pdf, fiche)
    _contraintes(pdf, fiche)
    _bati_ventes(pdf, fiche)
    sources = conn.execute(text("""
        SELECT id, source, couche, millesime, publie_le, licence, empreinte_sha256
        FROM source_version WHERE perimetre = :c AND etat = 'publiee' ORDER BY couche, id"""),
                           {"c": fiche["reference"]["code_insee"]}).all()
    _sources(pdf, fiche, sources)
    return bytes(pdf.output())


def nom_fichier(fiche: dict, edition: datetime | None = None) -> str:
    edition = edition or datetime.now()
    return f"uniwork-fiche-{fiche['id']}-{edition:%Y%m%d-%H%M}.pdf"


__all__ = ["ECHELLE_ABSOLUE", "Echelle", "couleur_note", "lire_echelle", "nom_fichier", "produire"]
