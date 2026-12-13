from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook

from approvisionnement.documents import preparer_fichier_importe
from approvisionnement.extraction import (
    FormatDocumentNonPrisEnCharge,
    extraire_texte_document,
)


PDF_SAMPLE = Path(__file__).with_name("pdf_sample.b64").read_text(encoding="ascii")


def fichier(nom: str, contenu: bytes):
    return preparer_fichier_importe(nom, contenu)


def creer_xlsx() -> bytes:
    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "DPRF"
    feuille.append(["Code article", "Désignation", "Quantité", "Valeur MAD"])
    feuille.append(["SAP-001", "Roulement", 2, 125000])
    tampon = BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()


def creer_docx() -> bytes:
    document = Document()
    document.add_paragraph("Demande de pièces de rechange")
    document.add_paragraph("Montant estimatif : 125 000 DH")
    tableau = document.add_table(rows=1, cols=2)
    tableau.rows[0].cells[0].text = "Code SAP"
    tableau.rows[0].cells[1].text = "Quantité"
    ligne = tableau.add_row().cells
    ligne[0].text = "SAP-001"
    ligne[1].text = "2"
    tampon = BytesIO()
    document.save(tampon)
    return tampon.getvalue()


def test_extraire_pdf_texte():
    doc = fichier("dprf.pdf", base64.b64decode(PDF_SAMPLE))
    resultat = extraire_texte_document(doc)
    assert resultat.nombre_pages == 1
    assert "DPRF Test Extraction 125000 DH" in resultat.texte
    assert resultat.contient_texte is True


def test_pdf_sans_texte_signale_ocr():
    from pypdf import PdfWriter
    tampon = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    writer.write(tampon)
    resultat = extraire_texte_document(fichier("scan.pdf", tampon.getvalue()))
    assert resultat.texte == ""
    assert resultat.avertissement is not None
    assert "OCR" in resultat.avertissement


def test_extraire_xlsx_et_noms_feuilles():
    resultat = extraire_texte_document(fichier("dprf.xlsx", creer_xlsx()))
    assert "Roulement" in resultat.texte
    assert "125000" in resultat.texte
    assert resultat.feuilles == ("DPRF",)


def test_extraire_docx_paragraphes_et_tableaux():
    resultat = extraire_texte_document(fichier("lettre.docx", creer_docx()))
    assert "Demande de pièces de rechange" in resultat.texte
    assert "125 000 DH" in resultat.texte
    assert "SAP-001" in resultat.texte
    assert resultat.nombre_paragraphes == 2


def test_doc_ancien_demande_conversion():
    with pytest.raises(FormatDocumentNonPrisEnCharge, match="converti en .docx"):
        extraire_texte_document(fichier("lettre.doc", b"ancien format Word"))


def test_type_incorrect_refuse():
    with pytest.raises(TypeError):
        extraire_texte_document("dprf.pdf")


def test_pdf_invalide_donne_erreur_metier():
    with pytest.raises(ValueError, match="Impossible de lire le PDF"):
        extraire_texte_document(fichier("mauvais.pdf", b"pas un pdf"))


def test_xlsx_invalide_donne_erreur_metier():
    with pytest.raises(ValueError, match="Impossible de lire le classeur"):
        extraire_texte_document(fichier("mauvais.xlsx", b"pas un classeur"))


def test_docx_invalide_donne_erreur_metier():
    with pytest.raises(ValueError, match="Impossible de lire le document Word"):
        extraire_texte_document(fichier("mauvais.docx", b"pas un document Word"))


def test_resultat_indique_nombre_de_caracteres():
    resultat = extraire_texte_document(fichier("dprf.xlsx", creer_xlsx()))
    assert resultat.nombre_caracteres == len(resultat.texte)


def test_extension_inconnue_refusee():
    # FichierImporte est créé manuellement pour tester la frontière de l'extracteur.
    from approvisionnement.documents import FichierImporte
    doc = FichierImporte("x.txt", ".txt", 3, "abc", b"abc")
    with pytest.raises(FormatDocumentNonPrisEnCharge):
        extraire_texte_document(doc)


def test_excel_vide_retourne_avertissement():
    classeur = Workbook()
    tampon = BytesIO()
    classeur.save(tampon)
    resultat = extraire_texte_document(fichier("vide.xlsx", tampon.getvalue()))
    assert resultat.avertissement is not None


def test_docx_vide_retourne_avertissement():
    document = Document()
    tampon = BytesIO()
    document.save(tampon)
    resultat = extraire_texte_document(fichier("vide.docx", tampon.getvalue()))
    assert resultat.avertissement is not None


def test_pdf_multi_page():
    from pypdf import PdfWriter
    tampon = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    writer.add_blank_page(width=300, height=300)
    writer.write(tampon)
    resultat = extraire_texte_document(fichier("deux_pages.pdf", tampon.getvalue()))
    assert resultat.nombre_pages == 2


def test_format_xls_indique_dependance_si_absente(monkeypatch):
    import builtins
    from approvisionnement.documents import FichierImporte
    vrai_import = builtins.__import__

    def import_filtre(nom, *args, **kwargs):
        if nom == "xlrd":
            raise ImportError("xlrd indisponible pour le test")
        return vrai_import(nom, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_filtre)
    doc = FichierImporte("ancien.xls", ".xls", 3, "abc", b"abc")
    with pytest.raises(FormatDocumentNonPrisEnCharge, match="xlrd"):
        extraire_texte_document(doc)
