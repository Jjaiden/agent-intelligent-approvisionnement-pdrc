from zipfile import ZipFile
from io import BytesIO

from approvisionnement.persistance import PDRCStore
from approvisionnement.exports import generer_rapport_pdf, generer_rapport_excel


def _store(tmp_path):
    store = PDRCStore(tmp_path / "pdrc_test.sqlite3")
    store.save_case(case_id="PDRC-TEST-001", mine_code="SID", mine_name="Sidi Chennane",
                    criticite=1, procedure_code="NORMALE", statut="DOCUMENTS_COMPLETS",
                    montant_global="1250.00", payload={"documents_fournis": ["DPRF"], "documents_manquants": []})
    store.add_event("PDRC-TEST-001", "DOCUMENTS_IMPORTES", {"documents": [{"nom": "dprf.xlsx", "type": "DPRF", "taille_octets": 128, "sha256": "abc123"}]})
    store.add_event("PDRC-TEST-001", "ORIENTATION_CALCULEE", {"niveau": "Responsables BDM"})
    store.save_mail(case_id="PDRC-TEST-001", direction="SORTANT", destinataire="test@example.com",
                    sujet="Validation", corps="Message de test", statut="BROUILLON")
    store.save_ai_analysis(case_id="PDRC-TEST-001", fournisseur="GroqCloud", modele="openai/gpt-oss-120b",
                           prompt_version="PDRC-ANALYSE-3.0", resultat={"statut": "ANALYSE_COMPLETE", "resume": "Test", "constats": []})
    return store


def test_export_pdf_contains_pdf_header(tmp_path):
    pdf = generer_rapport_pdf(_store(tmp_path), "PDRC-TEST-001")
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000


def test_export_excel_is_valid_xlsx_with_expected_sheets(tmp_path):
    xlsx = generer_rapport_excel(_store(tmp_path), "PDRC-TEST-001")
    assert xlsx.startswith(b"PK")
    with ZipFile(BytesIO(xlsx)) as z:
        workbook_xml = z.read("xl/workbook.xml").decode("utf-8")
    for name in ("Synthese", "Historique", "Documents", "Courriels", "Analyses IA"):
        assert name in workbook_xml


def test_export_refuses_unknown_case(tmp_path):
    store = _store(tmp_path)
    import pytest
    with pytest.raises(ValueError, match="introuvable"):
        generer_rapport_pdf(store, "INEXISTANT")


def test_export_excel_preserve_numeric_cells(tmp_path):
    from openpyxl import load_workbook
    store = _store(tmp_path)
    xlsx = generer_rapport_excel(store, "PDRC-TEST-001")
    wb = load_workbook(BytesIO(xlsx), data_only=True)
    # Le montant global (stocké en texte dans SQLite) est réémis comme nombre Excel.
    assert wb["Synthese"]["B8"].data_type == "n"
    assert wb["Synthese"]["B8"].value == 1250.0
    # Les tailles de fichiers issues des métadonnées restent aussi numériques.
    assert wb["Documents"]["D2"].data_type == "n"
    assert wb["Documents"]["D2"].value == 128



def test_export_excel_accepts_legacy_string_metadata_and_findings(tmp_path):
    store = PDRCStore(tmp_path / "pdrc_legacy.sqlite3")
    store.save_case(case_id="PDRC-LEGACY-001", mine_code="SID", mine_name="Sidi Chennane",
                    criticite=1, procedure_code="NORMALE", statut="EN_COURS",
                    montant_global="100", payload={
                        "documents_fournis": ["DPRF"], "documents_manquants": [],
                        "documents_meta": ["dprf.xlsx"],
                        "documents_complementaires_meta": ["devis.pdf"],
                    })
    store.add_event("PDRC-LEGACY-001", "DOCUMENTS_IMPORTES", {"documents": ["ancienne_piece.docx"]})
    store.save_ai_analysis(case_id="PDRC-LEGACY-001", fournisseur="local", modele="test",
                           prompt_version="1", resultat={"statut": "TERMINE", "constats": ["Constat historique"]})
    xlsx = generer_rapport_excel(store, "PDRC-LEGACY-001")
    pdf = generer_rapport_pdf(store, "PDRC-LEGACY-001")
    assert xlsx.startswith(b"PK")
    assert pdf.startswith(b"%PDF-")


def test_pdf_report_helpers_use_business_friendly_labels_and_hide_quoted_threads():
    from approvisionnement.exports import (
        _libelle_evenement,
        _nettoyer_reponse_courriel,
        _resume_evenement,
        _statut_lisible,
    )

    assert _statut_lisible("VALIDATION_APPROUVEE") == "Validation approuvée"
    assert _libelle_evenement("ORIENTATION_CALCULEE_AUTOMATIQUEMENT") == "Orientation calculée"
    assert _nettoyer_reponse_courriel(
        "Bonjour, bien reçu et c'est validé\n\nOn Sunday wrote:\n> ancien message cité"
    ) == "Bonjour, bien reçu et c'est validé"
    event = {
        "event_type": "ANALYSE_IA_INDISPONIBLE",
        "detail": {"raison": "LimiteUtilisationGroqErreur"},
    }
    assert "contrôles automatiques Python" in _resume_evenement(event)
