"""Travailler : notes, présentations PowerPoint, documents Word, fichiers.

Règle de sécurité codée (et non simplement demandée au cerveau) : Vigie n'écrit et ne lit
que dans son espace de travail, Documents\\Espace Vigie. Le cerveau ne choisit qu'un NOM,
jamais un chemin : il ne peut donc pas écrire ailleurs, même s'il se trompe ou se fait piéger.
"""
import os
import re
import subprocess
import sys
from datetime import datetime

from docx import Document
from docx.shared import Pt, RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as Couleur
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt as Pts

from config import DOSSIERS, ESPACE
from . import liste, outil, texte

EXTENSIONS_LISIBLES = {".md", ".txt", ".docx", ".pptx", ".csv"}


# ---------- Outils internes (pas visibles par le cerveau) ----------
def nom_sur(titre):
    """Transforme un titre en nom de fichier sans danger : pas de chemin, pas de caractère interdit."""
    nom = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", titre or "")
    nom = re.sub(r"\s+", " ", nom).strip(" .")[:80]
    return nom or "Sans titre"


def chemin_libre(dossier, nom, extension):
    """Ne jamais écraser un fichier existant : on ajoute (2), (3)..."""
    dossier.mkdir(parents=True, exist_ok=True)
    chemin, n = dossier / f"{nom}{extension}", 2
    while chemin.exists():
        chemin, n = dossier / f"{nom} ({n}){extension}", n + 1
    return chemin


def ouvrir_chemin(chemin):
    """Ouvre un fichier ou un dossier avec l'application par défaut de l'ordinateur."""
    if sys.platform == "win32":
        os.startfile(chemin)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(chemin)])
    else:
        subprocess.Popen(["xdg-open", str(chemin)])


def trouver_fichier(nom):
    """Cherche un fichier de l'espace par son nom (même partiel), le plus récent d'abord."""
    if not ESPACE.exists():
        return None
    candidats = [f for f in ESPACE.rglob("*") if f.is_file() and nom.lower() in f.name.lower()]
    return max(candidats, key=lambda f: f.stat().st_mtime) if candidats else None


def relatif(chemin):
    return str(chemin.relative_to(ESPACE))


# ---------- NOTES ----------
@outil("Prend une note : l'ajoute, datée, dans un carnet (fichier texte) de l'espace de travail. "
       "Utilise-le dès que l'utilisateur dit « note », « retiens pour plus tard », « ajoute à ma liste ».",
       contenu=texte("Le texte de la note, fidèle à ce que l'utilisateur a dit"),
       carnet=texte("Facultatif. Nom du carnet, ex : Idées, Courses, Mémoire M2, Réunions. "
                    "Par défaut : Notes rapides.", facultatif=True))
def prendre_note(contenu, carnet="Notes rapides"):
    chemin = DOSSIERS["notes"] / f"{nom_sur(carnet)}.md"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    nouveau = not chemin.exists()
    with open(chemin, "a", encoding="utf-8") as f:
        if nouveau:
            f.write(f"# {carnet}\n")
        f.write(f"\n- {datetime.now().strftime('%d/%m/%Y %H:%M')} — {contenu.strip()}\n")
    return {"ok": True, "carnet": carnet, "fichier": relatif(chemin)}


@outil("Relit les notes de l'utilisateur : la liste de ses carnets, ou les notes qui contiennent un mot.",
       recherche=texte("Facultatif. Mot à chercher dans les notes. Vide = derniers ajouts.", facultatif=True),
       carnet=texte("Facultatif. Ne lire que ce carnet, ex : Idées.", facultatif=True))
def lire_notes(recherche="", carnet=""):
    dossier = DOSSIERS["notes"]
    carnets = sorted(dossier.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True) if dossier.exists() else []
    if carnet:
        carnets = [c for c in carnets if carnet.lower() in c.stem.lower()]
    if not carnets:
        return {"carnets": [], "notes": [], "info": "Aucune note pour l'instant."}
    notes = []
    for c in carnets:
        for ligne in c.read_text(encoding="utf-8").splitlines():
            if ligne.startswith("- ") and (not recherche or recherche.lower() in ligne.lower()):
                notes.append({"carnet": c.stem, "note": ligne[2:]})
    return {"carnets": [c.stem for c in carnets], "notes": notes[-25:]}


# ---------- PRÉSENTATIONS (PowerPoint) ----------
# Chaque thème : fond, titre, texte, accent, fond des cartes, bordure des cartes, texte discret
THEMES = {
    "sombre": ("0B1626", "FFFFFF", "C9D6E8", "7FE3D4", "12233A", "1F3A52", "6F8FA8"),
    "clair": ("FFFFFF", "0B1626", "33415C", "E8553A", "F3F6F9", "DDE3EA", "8A97A8"),
}
POLICE = "Segoe UI"


def _couleur(hexa):
    return Couleur.from_string(hexa)


def _fond(diapo, hexa):
    remplissage = diapo.background.fill
    remplissage.solid()
    remplissage.fore_color.rgb = _couleur(hexa)


def _forme(diapo, type_, x, y, l, h, remplissage=None, bordure=None):
    f = diapo.shapes.add_shape(type_, Inches(x), Inches(y), Inches(l), Inches(h))
    if remplissage:
        f.fill.solid()
        f.fill.fore_color.rgb = _couleur(remplissage)
    else:
        f.fill.background()
    if bordure:
        f.line.color.rgb = _couleur(bordure)
        f.line.width = Pts(1.25)
    else:
        f.line.fill.background()
    f.shadow.inherit = False
    return f


def _zone(diapo, x, y, l, h, texte_, taille, couleur, gras=False):
    cadre = diapo.shapes.add_textbox(Inches(x), Inches(y), Inches(l), Inches(h)).text_frame
    cadre.word_wrap = True
    p = cadre.paragraphs[0]
    p.text, p.font.size, p.font.bold = texte_, Pts(taille), gras
    p.font.color.rgb, p.font.name = _couleur(couleur), POLICE
    return cadre


def _puce(paragraphe, couleur):
    """Ajoute une vraie puce PowerPoint (python-pptx ne le propose pas directement : on passe par le XML)."""
    pPr = paragraphe._p.get_or_add_pPr()
    pPr.set("marL", "342900")
    pPr.set("indent", "-342900")
    puce_couleur = pPr.makeelement(qn("a:buClr"), {})
    srgb = puce_couleur.makeelement(qn("a:srgbClr"), {"val": couleur})
    puce_couleur.append(srgb)
    pPr.append(puce_couleur)
    pPr.append(pPr.makeelement(qn("a:buChar"), {"char": "▸"}))


def _cartes(diapo, points, theme):
    """2 à 4 points : une carte numérotée par idée, plus lisible qu'une liste à puces."""
    fond, c_titre, c_texte, accent, carte, bord, discret = theme
    n = len(points)
    colonnes = 2 if n == 4 else n
    lignes = 2 if n == 4 else 1
    x0, y0, largeur, hauteur, ecart = 0.9, 2.15, 11.53, 4.55, 0.3
    l = (largeur - ecart * (colonnes - 1)) / colonnes
    h = (hauteur - ecart * (lignes - 1)) / lignes
    taille = 20 if lignes == 2 else 26 if n == 2 else 23   # le texte grandit quand la carte est haute
    for i, point in enumerate(points):
        x, y = x0 + (i % colonnes) * (l + ecart), y0 + (i // colonnes) * (h + ecart)
        _forme(diapo, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, l, h, carte, bord).adjustments[0] = 0.08
        _forme(diapo, MSO_SHAPE.RECTANGLE, x + 0.35, y + 0.38, 0.06, 0.5, accent)
        _zone(diapo, x + 0.55, y + 0.3, 1.5, 0.6, f"{i + 1:02d}", 22, accent, gras=True)
        _zone(diapo, x + 0.35, y + (0.92 if lignes == 2 else 1.15), l - 0.7, h - 1.1, point, taille, c_texte)


def _liste(diapo, points, theme):
    """5 points ou plus : une liste à puces, dont la taille du texte s'adapte à la longueur."""
    fond, c_titre, c_texte, accent, *_ = theme
    longueur = sum(len(p) for p in points)
    taille = 24 if longueur < 300 else 20 if longueur < 500 else 17
    cadre = diapo.shapes.add_textbox(Inches(0.9), Inches(2.1), Inches(11.5), Inches(4.8)).text_frame
    cadre.word_wrap = True
    for i, point in enumerate(points):
        p = cadre.paragraphs[0] if i == 0 else cadre.add_paragraph()
        p.text, p.font.size, p.font.name = point, Pts(taille), POLICE
        p.font.color.rgb = _couleur(c_texte)
        p.space_after = Pts(16)
        _puce(p, accent)


@outil("Crée une présentation PowerPoint (.pptx) complète et l'ouvre. Rédige toi-même un contenu de qualité : "
       "un titre par diapo, 2 à 4 points courts et concrets par diapo (ils s'affichent en cartes numérotées), "
       "et des notes d'orateur si c'est utile. Par défaut 6 à 8 diapos, en terminant par une diapo de conclusion.",
       titre=texte("Titre de la présentation"),
       sous_titre=texte("Facultatif. Sous-titre de la diapo de couverture.", facultatif=True),
       diapos=liste("Les diapos de contenu, dans l'ordre (sans la couverture).", {
           "type": "object",
           "properties": {"titre": {"type": "string"},
                          "points": {"type": "array", "items": {"type": "string"}},
                          "notes": {"type": "string", "description": "Notes de l'orateur (facultatif)"}},
           "required": ["titre", "points"]}),
       theme=texte("Facultatif. « sombre » (par défaut) ou « clair ».", facultatif=True))
def creer_presentation(titre, diapos, sous_titre="", theme="sombre"):
    couleurs = THEMES.get(theme, THEMES["sombre"])
    fond, c_titre, c_texte, accent, carte, bord, discret = couleurs
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)   # format 16:9
    vide = prs.slide_layouts[6]

    # Couverture : cercles concentriques en écho au radar de Vigie
    d = prs.slides.add_slide(vide)
    _fond(d, fond)
    for k, r in enumerate((4.6, 3.5, 2.4, 1.3)):
        _forme(d, MSO_SHAPE.OVAL, 10.4 - r / 2, 3.75 - r / 2, r, r, None, bord if k else accent)
    _forme(d, MSO_SHAPE.OVAL, 10.4 - 0.22, 3.75 - 0.22, 0.44, 0.44, accent)
    _forme(d, MSO_SHAPE.RECTANGLE, 0.9, 2.55, 1.2, 0.08, accent)
    cadre = _zone(d, 0.9, 2.8, 7.6, 2.4, titre, 46, c_titre, gras=True)
    cadre.paragraphs[0].line_spacing = 0.95
    if sous_titre:
        _zone(d, 0.9, 5.0, 7.2, 1.0, sous_titre, 20, c_texte)
    _zone(d, 0.9, 6.55, 8.0, 0.4, f"{datetime.now().strftime('%d/%m/%Y')}  ·  préparé avec Vigie", 12, discret)

    # Contenu
    total = len(diapos) + 1
    for numero, diapo in enumerate(diapos, start=2):
        d = prs.slides.add_slide(vide)
        _fond(d, fond)
        _forme(d, MSO_SHAPE.RECTANGLE, 0, 0, 0.12, 7.5, accent)                    # liseré à gauche
        _zone(d, 0.9, 0.55, 11.5, 1.0, diapo.get("titre", ""), 34, c_titre, gras=True)
        _forme(d, MSO_SHAPE.RECTANGLE, 0.9, 1.55, 0.9, 0.06, accent)
        points = [p for p in diapo.get("points", []) if p.strip()][:7]
        if 2 <= len(points) <= 4:
            _cartes(d, points, couleurs)
        else:
            _liste(d, points, couleurs)
        _zone(d, 0.9, 6.95, 8.0, 0.35, titre, 11, discret)                         # pied de page
        _zone(d, 11.4, 6.95, 1.1, 0.35, f"{numero} / {total}", 11, discret).paragraphs[0].alignment = 3
        if diapo.get("notes"):
            d.notes_slide.notes_text_frame.text = diapo["notes"]

    chemin = chemin_libre(DOSSIERS["presentations"], nom_sur(titre), ".pptx")
    prs.save(chemin)
    try:
        ouvrir_chemin(chemin)
        ouverte = True
    except Exception:
        ouverte = False
    return {"ok": True, "fichier": relatif(chemin), "diapos": len(diapos) + 1, "ouverte": ouverte}


# ---------- DOCUMENTS (Word) ----------
def _ajouter_texte(paragraphe, ligne):
    """Gère le **gras** à l'intérieur d'une ligne."""
    for i, morceau in enumerate(re.split(r"\*\*(.+?)\*\*", ligne)):
        if morceau:
            paragraphe.add_run(morceau).bold = (i % 2 == 1)


@outil("Crée un document Word (.docx) et l'ouvre : lettre, compte rendu, fiche, plan, mail long, CV... "
       "Rédige toi-même un contenu complet et soigné.",
       titre=texte("Titre du document"),
       contenu=texte("Le texte complet. Mise en forme simple : « ## » en début de ligne pour un titre de partie, "
                     "« - » pour une puce, **mot** pour du gras, une ligne vide entre deux paragraphes."))
def creer_document(titre, contenu):
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Calibri", Pt(11)
    entete = doc.add_heading(titre, level=0)
    for run in entete.runs:
        run.font.color.rgb = RGBColor(0x0B, 0x16, 0x26)
    for ligne in contenu.splitlines():
        ligne = ligne.rstrip()
        if not ligne:
            continue
        if ligne.startswith("### "):
            doc.add_heading(ligne[4:], level=2)
        elif ligne.startswith("## ") or ligne.startswith("# "):
            doc.add_heading(ligne.lstrip("# "), level=1)
        elif re.match(r"^\s*[-•*]\s+", ligne):
            _ajouter_texte(doc.add_paragraph(style="List Bullet"), re.sub(r"^\s*[-•*]\s+", "", ligne))
        else:
            _ajouter_texte(doc.add_paragraph(), ligne)
    chemin = chemin_libre(DOSSIERS["documents"], nom_sur(titre), ".docx")
    doc.save(chemin)
    try:
        ouvrir_chemin(chemin)
        ouvert = True
    except Exception:
        ouvert = False
    return {"ok": True, "fichier": relatif(chemin), "ouvert": ouvert}


# ---------- FICHIERS DE L'ESPACE ----------
@outil("Liste les fichiers créés par Vigie (notes, présentations, documents), du plus récent au plus ancien.")
def lister_fichiers():
    if not ESPACE.exists():
        return {"fichiers": []}
    fichiers = sorted((f for f in ESPACE.rglob("*") if f.is_file()), key=lambda f: f.stat().st_mtime, reverse=True)
    return {"fichiers": [{"nom": relatif(f),
                          "modifie": datetime.fromtimestamp(f.stat().st_mtime).strftime("%d/%m/%Y %H:%M")}
                         for f in fichiers[:40]]}


@outil("Lit le contenu d'un fichier de l'espace Vigie (note, document Word, présentation), "
       "pour le résumer, le reprendre ou le modifier.",
       nom=texte("Nom du fichier, même partiel, ex : Présentation agents IA"))
def lire_fichier(nom):
    chemin = trouver_fichier(nom)
    if not chemin:
        return {"erreur": f"Aucun fichier ne correspond à « {nom} » dans l'espace Vigie."}
    if chemin.suffix.lower() not in EXTENSIONS_LISIBLES:
        return {"erreur": f"Je ne sais pas lire les fichiers {chemin.suffix}."}
    if chemin.suffix == ".docx":
        contenu = "\n".join(p.text for p in Document(chemin).paragraphs)
    elif chemin.suffix == ".pptx":
        morceaux = []
        for i, diapo in enumerate(Presentation(chemin).slides, start=1):
            textes = [f.text_frame.text for f in diapo.shapes if f.has_text_frame and f.text_frame.text.strip()]
            morceaux.append(f"[Diapo {i}] " + " | ".join(textes))
        contenu = "\n".join(morceaux)
    else:
        contenu = chemin.read_text(encoding="utf-8", errors="replace")
    return {"fichier": relatif(chemin), "contenu": contenu[:7000], "tronque": len(contenu) > 7000}


@outil("Ouvre un fichier de l'espace Vigie avec son application (Word, PowerPoint...), "
       "ou le dossier de l'espace lui-même.",
       nom=texte("Nom du fichier, même partiel. Écris « dossier » pour ouvrir le dossier de l'espace."))
def ouvrir_fichier(nom):
    if nom.strip().lower() in {"dossier", "espace", "espace vigie"}:
        ESPACE.mkdir(parents=True, exist_ok=True)
        ouvrir_chemin(ESPACE)
        return {"ok": True, "ouvert": "Espace Vigie"}
    chemin = trouver_fichier(nom)
    if not chemin:
        return {"erreur": f"Aucun fichier ne correspond à « {nom} »."}
    ouvrir_chemin(chemin)
    return {"ok": True, "ouvert": relatif(chemin)}
