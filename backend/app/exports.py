"""Fichiers d'export CSV (UTF-8) et XLSX : mêmes colonnes et même version que la recherche.

Neutralisation des formules (injection CSV / DDE, recommandation OWASP « CSV Injection ») :
toute cellule TEXTE qui commence par ``=``, ``+``, ``-``, ``@``, tabulation ou retour chariot
est préfixée d'une apostrophe, pour qu'un tableur l'affiche comme du texte au lieu de
l'exécuter. Les nombres restent des nombres.

XLSX écrit directement (ECMA-376 / ISO 29500, SpreadsheetML : archive zip de parties XML,
textes en chaînes « inlineStr »). Mesuré sur les 30 668 parcelles de Tours : openpyxl en mode
write_only met 21 s (lxml n'y change rien), ce module moins d'une seconde. Les tests relisent
les fichiers avec openpyxl.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from typing import Any, Iterable
from xml.sax.saxutils import escape

from app.recherche import COLONNES
from scoring.nombres import pct

COLONNES_EXPORT = COLONNES + ["version_donnees"]
DEBUTS_DANGEREUX = ("=", "+", "-", "@", "\t", "\r", "\n")
TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
MAX_TEXTE_CELLULE = 32_767  # limite d'Excel
_HORS_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def neutraliser(valeur: Any) -> Any:
    if isinstance(valeur, str) and valeur.startswith(DEBUTS_DANGEREUX):
        return "'" + valeur
    return valeur


def _cellule(cle: str, valeur: Any) -> Any:
    if cle == "zones":
        valeur = "; ".join(f"{z['libelle']} ({z['famille']}) {pct(z['part_pct'])}" for z in valeur)
    elif cle == "avertissements":
        valeur = " | ".join(valeur)
    return neutraliser(valeur)


def lignes_plates(resultats: Iterable[dict[str, Any]], version: str) -> Iterable[list[Any]]:
    for r in resultats:
        yield [_cellule(c, r[c]) for c in COLONNES] + [neutraliser(version)]


def ecrire_csv(resultats: list[dict[str, Any]], version: str) -> bytes:
    tampon = io.StringIO()
    w = csv.writer(tampon, lineterminator="\r\n")
    w.writerow(COLONNES_EXPORT)
    for ligne in lignes_plates(resultats, version):
        w.writerow(["" if v is None else v for v in ligne])
    # BOM UTF-8 : Excel reconnaît l'encodage (accents) ; les lecteurs CSV le tolèrent (utf-8-sig).
    return tampon.getvalue().encode("utf-8-sig")


# --- XLSX ----------------------------------------------------------------------------------------

def _colonne(i: int) -> str:
    lettres = ""
    i += 1
    while i:
        i, reste = divmod(i - 1, 26)
        lettres = chr(65 + reste) + lettres
    return lettres


def _xml_cellule(ref: str, valeur: Any) -> str:
    if valeur is None:
        return ""
    if isinstance(valeur, bool):
        return f'<c r="{ref}" t="b"><v>{int(valeur)}</v></c>'
    if isinstance(valeur, (int, float)):
        return f'<c r="{ref}"><v>{valeur!r}</v></c>'
    texte = escape(_HORS_XML.sub("", str(valeur))[:MAX_TEXTE_CELLULE])
    return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{texte}</t></is></c>'


def _feuille(lignes: Iterable[list[Any]]) -> str:
    morceaux = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
    for n, ligne in enumerate(lignes, start=1):
        cellules = "".join(_xml_cellule(f"{_colonne(i)}{n}", v) for i, v in enumerate(ligne))
        morceaux.append(f'<row r="{n}">{cellules}</row>')
    morceaux.append("</sheetData></worksheet>")
    return "".join(morceaux)


def _classeur(feuilles: list[tuple[str, str]]) -> bytes:
    ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    types = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(feuilles) + 1))
    parties = {
        "[Content_Types].xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            f"{types}</Types>",
        "_rels/.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{ns}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{ns}"><sheets>'
            + "".join(f'<sheet name="{escape(nom)}" sheetId="{i}" r:id="rId{i}"/>'
                      for i, (nom, _) in enumerate(feuilles, start=1))
            + "</sheets></workbook>",
        "xl/_rels/workbook.xml.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(f'<Relationship Id="rId{i}" Type="{ns}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                      for i in range(1, len(feuilles) + 1))
            + f'<Relationship Id="rId{len(feuilles) + 1}" Type="{ns}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
            '</styleSheet>',
    }
    for i, (_, xml) in enumerate(feuilles, start=1):
        parties[f"xl/worksheets/sheet{i}.xml"] = xml
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, contenu in parties.items():
            z.writestr(nom, contenu.encode("utf-8"))
    return tampon.getvalue()


def ecrire_xlsx(resultats: list[dict[str, Any]], version: str, filtres: dict[str, Any], total: int,
                selection: bool) -> bytes:
    parcelles = _feuille([COLONNES_EXPORT, *lignes_plates(resultats, version)])
    informations = _feuille([[cle, neutraliser(valeur)] for cle, valeur in [
        ("produit par", "Uniwork Immo — export de recherche"),
        ("date", datetime.now(timezone.utc).isoformat(timespec="seconds")),
        ("version_donnees", version),
        ("lignes", total),
        ("contenu", "lignes sélectionnées" if selection else "tout le résultat filtré"),
        ("filtres", json.dumps(filtres, ensure_ascii=False)),
        ("avertissement", "Présélection sur données publiques : une zone U ou AU ne prouve pas la constructibilité."),
    ]])
    return _classeur([("parcelles", parcelles), ("informations", informations)])
