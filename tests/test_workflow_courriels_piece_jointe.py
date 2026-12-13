from __future__ import annotations

from email.message import EmailMessage

from approvisionnement.contacts_validation import ContactHierarchique
from approvisionnement.persistance import PDRCStore
from approvisionnement.validation import NiveauValidation
import approvisionnement.workflow_courriels as module


def test_envoi_validation_journalise_courrier_multipart_avec_piece_jointe(tmp_path, monkeypatch):
    store = PDRCStore(tmp_path / "pdrc.sqlite3")
    store.save_case(
        case_id="CASE-EMAIL-001", mine_code="SID", mine_name="Sidi Chennane",
        criticite=1, procedure_code="NORMALE", statut="ORIENTE_VALIDATION", payload={},
    )
    contact = ContactHierarchique(
        NiveauValidation.RESPONSABLES_BDM, "Responsables du BDM",
        ("bdm@example.com",), "test",
    )
    message = EmailMessage()
    message["To"] = "bdm@example.com"
    message["Subject"] = "Test validation"
    message.set_content("Corps du message PDRC")
    message.add_attachment(b"contenu fictif", maintype="application", subtype="octet-stream", filename="DPRF.xlsx")
    monkeypatch.setattr(module, "envoyer_email", lambda msg: "mock-provider-001")

    provider_id = module.envoyer_courriel_validation(
        store=store, case_id="CASE-EMAIL-001", message=message,
        contact=contact, source_redaction="IA", attachments=["DPRF.xlsx"],
    )
    assert provider_id == "mock-provider-001"
    outgoing = store.list_mail("CASE-EMAIL-001")[0]
    assert outgoing["corps"].strip() == "Corps du message PDRC"
    event = store.list_events("CASE-EMAIL-001")[0]
    assert event["event_type"] == "COURRIEL_VALIDATION_HIERARCHIQUE_ENVOYE"
    assert event["detail"]["pieces_jointes"] == ["DPRF.xlsx"]
