"""Extraction de texte depuis les justificatifs importés.

Cette couche extrait le texte disponible dans les PDF, classeurs Excel et
 documents Word modernes. Elle ne réalise pas encore l'interprétation métier,
 l'extraction structurée des montants ni l'OCR des PDF scannés.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Iterable

from approvisionnement.documents import FichierImporte

MAX_CARACTERES_EXTRAITS = 150_000
MAX_CELLULES_PAR_FEUILLE = 20_000


class FormatDocumentNonPrisEnCharge(ValueError):
    """Indique qu'un format nécessite une conversion avant lecture."""


@dataclass(frozen=True)
class ResultatExtraction:
    nom_document: str
    extension: str
    texte: str
    nombre_pages: int | None = None
    feuilles: tuple[str, ...] = ()
    nombre_paragraphes: int | None = None
    avertissement: str | None = None
    tronque: bool = False

    @property
    def contient_texte(self) -> bool:
        return bool(self.texte.strip())

    @property
    def nombre_caracteres(self) -> int:
        return len(self.texte)


def _nettoyer_texte(texte: str) -> str:
    lignes = [" ".join(ligne.split()) for ligne in texte.splitlines()]
    return "\n".join(ligne for ligne in lignes if ligne)


def _limiter_texte(texte: str) -> tuple[str, bool]:
    if len(texte) <= MAX_CARACTERES_EXTRAITS:
        return texte, False
    return texte[:MAX_CARACTERES_EXTRAITS], True


def _extraire_pdf(fichier: FichierImporte) -> ResultatExtraction:
    from pypdf import PdfReader

    try:
        lecteur = PdfReader(BytesIO(fichier.contenu), strict=False)
        if lecteur.is_encrypted:
            raise ValueError(
                f"Le document « {fichier.nom} » est protégé par mot de passe. "
                "Fournissez une version accessible du document."
            )
        pages_texte: list[str] = []
        for numero, page in enumerate(lecteur.pages, start=1):
            contenu = page.extract_text() or ""
            if contenu.strip():
                pages_texte.append(f"[Page {numero}]\n{contenu}")
        texte = _nettoyer_texte("\n\n".join(pages_texte))
        avertissement = None
        if not texte:
            avertissement = (
                "Aucun texte sélectionnable n'a été détecté. Le document peut être scanné ; "
                "une reconnaissance OCR sera nécessaire pour en lire le contenu."
            )
        texte, tronque = _limiter_texte(texte)
        return ResultatExtraction(
            nom_document=fichier.nom,
            extension=fichier.extension,
            texte=texte,
            nombre_pages=len(lecteur.pages),
            avertissement=avertissement,
            tronque=tronque,
        )
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Impossible de lire le PDF « {fichier.nom} » : {exc}") from exc


def _valeur_excel(valeur: object) -> str:
    if valeur is None:
        return ""
    return str(valeur).strip()


def _extraire_xlsx(fichier: FichierImporte) -> ResultatExtraction:
    from openpyxl import load_workbook

    try:
        classeur = load_workbook(
            filename=BytesIO(fichier.contenu), read_only=True, data_only=True
        )
        blocs: list[str] = []
        feuilles: list[str] = []
        for feuille in classeur.worksheets:
            lignes_donnees: list[str] = []
            cellules_lues = 0
            for ligne in feuille.iter_rows(values_only=True):
                cellules_lues += len(ligne)
                valeurs = [_valeur_excel(v) for v in ligne]
                if any(valeurs):
                    lignes_donnees.append(" | ".join(valeurs))
                if cellules_lues >= MAX_CELLULES_PAR_FEUILLE:
                    lignes_donnees.append("[Limite de lecture de la feuille atteinte]")
                    break
            # Une feuille vide ne doit pas être considérée comme du contenu extrait.
            if lignes_donnees:
                feuilles.append(feuille.title)
                blocs.append("\n".join([f"[Feuille : {feuille.title}]", *lignes_donnees]))
        classeur.close()
        texte, tronque = _limiter_texte(_nettoyer_texte("\n\n".join(blocs)))
        avertissement = None if texte else "Le classeur ne contient aucune valeur exploitable."
        return ResultatExtraction(
            nom_document=fichier.nom,
            extension=fichier.extension,
            texte=texte,
            feuilles=tuple(feuilles),
            avertissement=avertissement,
            tronque=tronque,
        )
    except Exception as exc:
        raise ValueError(f"Impossible de lire le classeur « {fichier.nom} » : {exc}") from exc


def _extraire_xls(fichier: FichierImporte) -> ResultatExtraction:
    try:
        import xlrd
    except ImportError as exc:
        raise FormatDocumentNonPrisEnCharge(
            "La lecture des anciens fichiers .xls nécessite la dépendance xlrd. "
            "Installez les dépendances documentaires puis relancez l'analyse."
        ) from exc

    try:
        classeur = xlrd.open_workbook(file_contents=fichier.contenu, on_demand=True)
        blocs: list[str] = []
        feuilles: list[str] = []
        for feuille in classeur.sheets():
            lignes_donnees: list[str] = []
            cellules_lues = 0
            for ligne_index in range(feuille.nrows):
                valeurs = [str(v).strip() if v is not None else "" for v in feuille.row_values(ligne_index)]
                cellules_lues += len(valeurs)
                if any(valeurs):
                    lignes_donnees.append(" | ".join(valeurs))
                if cellules_lues >= MAX_CELLULES_PAR_FEUILLE:
                    lignes_donnees.append("[Limite de lecture de la feuille atteinte]")
                    break
            if lignes_donnees:
                feuilles.append(feuille.name)
                blocs.append("\n".join([f"[Feuille : {feuille.name}]", *lignes_donnees]))
        classeur.release_resources()
        texte, tronque = _limiter_texte(_nettoyer_texte("\n\n".join(blocs)))
        avertissement = None if texte else "Le classeur ne contient aucune valeur exploitable."
        return ResultatExtraction(
            nom_document=fichier.nom,
            extension=fichier.extension,
            texte=texte,
            feuilles=tuple(feuilles),
            avertissement=avertissement,
            tronque=tronque,
        )
    except Exception as exc:
        raise ValueError(f"Impossible de lire le classeur « {fichier.nom} » : {exc}") from exc


def _extraire_docx(fichier: FichierImporte) -> ResultatExtraction:
    from docx import Document

    try:
        document = Document(BytesIO(fichier.contenu))
        blocs: list[str] = []
        for paragraphe in document.paragraphs:
            texte = paragraphe.text.strip()
            if texte:
                blocs.append(texte)
        for index, tableau in enumerate(document.tables, start=1):
            lignes = [f"[Tableau {index}]"]
            for ligne in tableau.rows:
                cellules = [cellule.text.strip().replace("\n", " ") for cellule in ligne.cells]
                if any(cellules):
                    lignes.append(" | ".join(cellules))
            blocs.append("\n".join(lignes))
        texte, tronque = _limiter_texte(_nettoyer_texte("\n\n".join(blocs)))
        avertissement = None if texte else "Le document ne contient aucun texte exploitable."
        return ResultatExtraction(
            nom_document=fichier.nom,
            extension=fichier.extension,
            texte=texte,
            nombre_paragraphes=len(document.paragraphs),
            avertissement=avertissement,
            tronque=tronque,
        )
    except Exception as exc:
        raise ValueError(f"Impossible de lire le document Word « {fichier.nom} » : {exc}") from exc


def extraire_texte_document(fichier: FichierImporte) -> ResultatExtraction:
    """Extrait le texte d'un fichier importé selon son extension.

    Formats pris en charge : PDF, XLS, XLSX et DOCX.
    Le format DOC ancien doit être converti en DOCX avant analyse.
    """
    if not isinstance(fichier, FichierImporte):
        raise TypeError("Un objet FichierImporte est attendu.")

    extension = fichier.extension.lower()
    if extension == ".pdf":
        return _extraire_pdf(fichier)
    if extension == ".xlsx":
        return _extraire_xlsx(fichier)
    if extension == ".xls":
        return _extraire_xls(fichier)
    if extension == ".docx":
        return _extraire_docx(fichier)
    if extension == ".doc":
        raise FormatDocumentNonPrisEnCharge(
            "Le format Word .doc ancien doit être converti en .docx avant analyse."
        )
    raise FormatDocumentNonPrisEnCharge(
        f"Le format {extension or 'inconnu'} n'est pas pris en charge pour l'extraction."
    )
