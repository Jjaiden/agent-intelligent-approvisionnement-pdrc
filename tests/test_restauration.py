from approvisionnement.persistance import PDRCStore
from approvisionnement.restauration import restaurer_dossier
from approvisionnement.workflow import demarrer_dossier, enregistrer_documents, enregistrer_montant_et_orienter, preparer_parcours_cession, marquer_cession_envoyee, enregistrer_reponse_cession


def test_restaure_un_dossier_achat_depuis_sqlite(tmp_path):
    store = PDRCStore(tmp_path / "restore.sqlite3")
    dossier = demarrer_dossier(1, identifiant="PDRC-RESTORE-001")
    dossier = enregistrer_documents(dossier, dossier.procedure.documents_requis)
    dossier = enregistrer_montant_et_orienter(dossier, "850000")
    store.save_case(case_id=dossier.identifiant, mine_code="SID", mine_name="Sidi Chennane",
        criticite=dossier.criticite, procedure_code=dossier.procedure.code.value, statut=dossier.etat.value,
        montant_global=str(dossier.montant_global), payload={"documents_fournis": list(dossier.documents_fournis), "documents_manquants": []})
    restored, preparation = restaurer_dossier(store.get_case(dossier.identifiant))
    assert restored.identifiant == dossier.identifiant
    assert restored.montant_global == dossier.montant_global
    assert restored.orientation.libelle_responsable == dossier.orientation.libelle_responsable
    assert preparation is None


def test_restaure_une_cession_et_son_brouillon(tmp_path):
    store = PDRCStore(tmp_path / "restore_cession.sqlite3")
    dossier = demarrer_dossier(6, identifiant="PDRC-RESTORE-CES")
    prep = preparer_parcours_cession(dossier, description="Pompe", code_oracle="OR-1", code_sap="SAP-1",
        quantite_demandee=2, quantite_en_stock=4, mine_source="Sidi Daoui")
    dossier = marquer_cession_envoyee(prep.dossier)
    dossier = enregistrer_reponse_cession(dossier, confirmation_positive=True, repondant="Contact test")
    payload = {"demande_cession": {"description": "Pompe", "code_oracle": "OR-1", "code_sap": "SAP-1",
        "quantite_demandee": 2, "quantite_en_stock": 4, "mine_source": "Sidi Daoui", "etat": "VALIDEE",
        "reponse": {"confirmation_positive": True, "repondant": "Contact test", "fonction": "", "commentaire": ""}}}
    store.save_case(case_id=dossier.identifiant, mine_code="SID", mine_name="Sidi Chennane", criticite=6,
        procedure_code="CESSION", statut=dossier.etat.value, payload=payload)
    restored, preparation = restaurer_dossier(store.get_case(dossier.identifiant))
    assert restored.demande_cession.mine_source == "Sidi Daoui"
    assert restored.etat.value == "CESSION_VALIDEE"
    assert preparation is not None
    assert "Pompe" in preparation.objet
