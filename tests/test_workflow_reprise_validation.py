from email.message import EmailMessage

import pytest

from approvisionnement.contacts_validation import ContactHierarchique
from approvisionnement.persistance import PDRCStore
from approvisionnement.validation import NiveauValidation
from approvisionnement.workflow import (
    demarrer_dossier, enregistrer_documents, enregistrer_montant_et_orienter,
    marquer_validation_envoyee, enregistrer_reponse_validation,
    reprendre_validation_apres_complement,
)
import approvisionnement.workflow_courriels as courriels


def _dossier_complement_requis():
    dossier = demarrer_dossier(1)
    dossier = enregistrer_documents(dossier, dossier.procedure.documents_requis)
    dossier = enregistrer_montant_et_orienter(dossier, 25000)
    dossier = marquer_validation_envoyee(dossier)
    dossier = enregistrer_reponse_validation(dossier, "COMPLEMENT_REQUIS")
    return dossier


def test_reprise_apres_complement_conserve_montant_niveau_et_identifiant():
    dossier = _dossier_complement_requis()
    repris = reprendre_validation_apres_complement(dossier)
    assert repris.etat.value == "ORIENTE_VALIDATION"
    assert repris.identifiant == dossier.identifiant
    assert repris.montant_global == dossier.montant_global
    assert repris.orientation == dossier.orientation


def test_reprise_validation_refuse_etats_invalides():
    dossier = demarrer_dossier(1)
    with pytest.raises(ValueError):
        reprendre_validation_apres_complement(dossier)


def test_envoi_hierarchique_bloque_doublon_sauf_reprise_enregistree(tmp_path, monkeypatch):
    store = PDRCStore(tmp_path / "pdrc.sqlite3")
    dossier = _dossier_complement_requis()
    store.save_case(
        case_id=dossier.identifiant, mine_code="SID", mine_name="Sidi Chennane",
        criticite=dossier.criticite, procedure_code=dossier.procedure.code.value,
        statut=dossier.etat.value, montant_global=str(dossier.montant_global), payload={},
    )
    contact = ContactHierarchique(
        NiveauValidation.RESPONSABLES_BDM, "Responsables du BDM", ("bdm@example.test",), "test"
    )
    sent = []
    monkeypatch.setattr(courriels, "envoyer_email", lambda message: sent.append(message) or f"msg-{len(sent)}")

    def msg():
        message = EmailMessage()
        message["To"] = "bdm@example.test"
        message["Subject"] = "Validation PDRC"
        message.set_content("Message de test")
        return message

    courriels.envoyer_courriel_validation(
        store=store, case_id=dossier.identifiant, message=msg(), contact=contact,
        source_redaction="TEST",
    )
    with pytest.raises(ValueError):
        courriels.envoyer_courriel_validation(
            store=store, case_id=dossier.identifiant, message=msg(), contact=contact,
            source_redaction="TEST",
        )
    store.add_event(dossier.identifiant, "REPRISE_VALIDATION_APRES_COMPLEMENT", {"documents": ["complement.pdf"]})
    courriels.envoyer_courriel_validation(
        store=store, case_id=dossier.identifiant, message=msg(), contact=contact,
        source_redaction="TEST",
    )
    assert len(sent) == 2
    assert len([m for m in store.list_mail(dossier.identifiant) if m["direction"] == "SORTANT"]) == 2
