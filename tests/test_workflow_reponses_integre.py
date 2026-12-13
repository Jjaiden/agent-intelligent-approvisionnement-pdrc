from __future__ import annotations

from types import SimpleNamespace

from approvisionnement.persistance import PDRCStore
from approvisionnement.procedures import obtenir_procedure
from approvisionnement.workflow_reponses import synchroniser_et_traiter_reponses


def _case(store, case_id="CASE-TEST-001", procedure="NORMALE"):
    criticite = {"NORMALE": 1, "ACC": 2, "CONSULTATION": 3, "GRE_A_GRE": 4, "AVENANT": 5, "CESSION": 6}[procedure]
    info = obtenir_procedure(criticite)
    store.save_case(
        case_id=case_id, mine_code="SID", mine_name="Sidi Chennane",
        criticite=criticite, procedure_code=procedure, statut="TEST",
        payload={},
    )
    return case_id


def test_synchronisation_rattache_et_classe_une_reponse_validation(tmp_path, monkeypatch):
    import approvisionnement.workflow_reponses as module

    store = PDRCStore(tmp_path / "pdrc.sqlite3")
    case_id = _case(store)
    entrant = SimpleNamespace(
        message_id="imap-101", expediteur="responsable@example.com",
        sujet=f"Re: [CASE_ID:{case_id}] Demande de validation", date="2026-11-22",
        corps="Votre dossier est approuvé. Merci.", case_id=case_id,
        classification_suggeree="A_CLARIFIER", justification_classification="",
    )
    monkeypatch.setattr(module, "synchroniser_reponses_imap", lambda limit=50: [entrant])
    monkeypatch.setattr(module, "classer_reponse_validation_avec_ia", lambda texte: SimpleNamespace(
        classification="APPROUVEE", preuve_decision="Votre dossier est approuvé.",
        explication="Approbation explicite.",
    ))

    result = synchroniser_et_traiter_reponses(store)
    assert len(result) == 1
    assert result[0]["classification"] == "APPROUVEE"
    assert store.list_mail(case_id)[0]["direction"] == "ENTRANT"
    assert any(e["event_type"] == "REPONSE_VALIDATION_ANALYSEE_IA" for e in store.list_events(case_id))

    # La même réponse IMAP ne doit pas créer de doublon.
    assert synchroniser_et_traiter_reponses(store) == []
    assert len([m for m in store.list_mail(case_id) if m["direction"] == "ENTRANT"]) == 1


def test_reponse_non_rattachee_est_archivee_sans_modifier_un_dossier(tmp_path, monkeypatch):
    import approvisionnement.workflow_reponses as module

    store = PDRCStore(tmp_path / "pdrc.sqlite3")
    entrant = SimpleNamespace(
        message_id="imap-102", expediteur="externe@example.com", sujet="Réponse sans référence",
        date="2026-11-22", corps="Bien reçu.", case_id=None,
        classification_suggeree="A_CLARIFIER", justification_classification="",
    )
    monkeypatch.setattr(module, "synchroniser_reponses_imap", lambda limit=50: [entrant])
    result = synchroniser_et_traiter_reponses(store)
    assert result[0]["classification"] == "NON_RATTACHE"
    assert store.list_mail("NON_RATTACHE")[0]["direction"] == "ENTRANT"


def test_reanalyse_reponse_deja_enregistree_actualise_la_classification(tmp_path, monkeypatch):
    import approvisionnement.workflow_reponses as module

    store = PDRCStore(tmp_path / "pdrc.sqlite3")
    case_id = _case(store)
    store.save_mail(
        case_id=case_id, direction="ENTRANT", destinataire="responsable@example.com",
        sujet=f"Re: [CASE_ID:{case_id}] Demande de validation",
        corps="C'est confirmer", statut="RECU", provider_id="imap-ancien-001",
    )
    # Simule le résultat ancien, classé ambigu avant la correction.
    store.add_event(case_id, "REPONSE_VALIDATION_ANALYSEE_IA", {
        "message_id": "imap-ancien-001", "classification": "AMBIGUE",
        "explication": "Ancienne analyse",
    }, actor="assistant PDRC")
    monkeypatch.setattr(module, "classer_reponse_validation_avec_ia", lambda texte: SimpleNamespace(
        classification="APPROUVEE", preuve_decision="C'est confirmer",
        explication="Confirmation explicite.",
    ))

    result = module.reanalyser_reponses_enregistrees(store, case_id)
    assert len(result) == 1
    assert result[0]["classification"] == "APPROUVEE"
    latest = store.list_events(case_id, limit=10)[0]
    assert latest["detail"]["message_id"] == "imap-ancien-001"
    assert latest["detail"]["classification"] == "APPROUVEE"
    assert store.get_case(case_id)["statut"] == "TEST"
