"""Tests d'intégration du moteur de workflow PDRC."""

from decimal import Decimal

import pytest

from approvisionnement.models import EtatDossier
from approvisionnement.procedures import Procedure
from approvisionnement.workflow import (
    controler_avenant_dossier,
    demarrer_dossier,
    enregistrer_documents,
    enregistrer_montant_et_orienter,
    enregistrer_reponse_cession,
    marquer_cession_envoyee,
    preparer_parcours_cession,
    rechoisir_procedure,
)


def _documents_complets(criticite: int):
    dossier = demarrer_dossier(criticite)
    return enregistrer_documents(dossier, dossier.procedure.documents_requis)


def _cession_prete():
    dossier = demarrer_dossier(6)
    return preparer_parcours_cession(
        dossier,
        description="Vérin de suspension",
        code_oracle="OR-123",
        code_sap="SAP-456",
        quantite_demandee=4,
        quantite_en_stock=6,
        mine_source="Beni Amir",
        destinataire="responsable@exemple.ma",
    ).dossier


def test_demarrer_un_dossier_achat_ouvre_le_parcours_documents():
    dossier = demarrer_dossier(1)
    assert dossier.etat is EtatDossier.EN_ATTENTE_DOCUMENTS
    assert dossier.procedure.code is Procedure.NORMALE
    assert dossier.identifiant


def test_demarrer_cession_ouvre_le_parcours_autonome_sans_documents():
    dossier = demarrer_dossier(6)
    assert dossier.etat is EtatDossier.CESSION_A_COLLECTER
    assert dossier.procedure.documents_requis == ()


def test_identifiant_fourni_est_conserve():
    dossier = demarrer_dossier(1, identifiant="DPRF-2026-001")
    assert dossier.identifiant == "DPRF-2026-001"


def test_refuse_identifiant_vide():
    with pytest.raises(ValueError):
        demarrer_dossier(1, identifiant="  ")


def test_documents_manquants_sont_identifies():
    dossier = demarrer_dossier(2)
    resultat = enregistrer_documents(dossier, ["Canevas DPRF"])
    assert resultat.etat is EtatDossier.EN_ATTENTE_DOCUMENTS
    assert resultat.documents_manquants == ("Lettre de confirmation du montant",)


def test_documents_complets_font_avancer_le_dossier():
    dossier = _documents_complets(3)
    assert dossier.etat is EtatDossier.DOCUMENTS_COMPLETS
    assert dossier.documents_manquants == ()


def test_refuse_un_document_non_reconnu_pour_la_procedure():
    dossier = demarrer_dossier(1)
    with pytest.raises(ValueError, match="non reconnu"):
        enregistrer_documents(dossier, ["Lettre de gré à gré"])


def test_refuse_importation_de_fichier_dans_le_parcours_cession():
    dossier = demarrer_dossier(6)
    with pytest.raises(ValueError, match="sans importation"):
        enregistrer_documents(dossier, [])


def test_refuse_avenant_si_documents_incomplets():
    dossier = demarrer_dossier(5)
    with pytest.raises(ValueError, match="justificatifs.*complets"):
        controler_avenant_dossier(dossier, 1_000_000, 100_000)


def test_avenant_admissible_permet_de_poursuivre_vers_montant():
    dossier = _documents_complets(5)
    resultat = controler_avenant_dossier(dossier, 1_000_000, 200_000)
    assert resultat.etat is EtatDossier.EN_ATTENTE_MONTANT
    assert resultat.resultat_avenant is not None
    assert resultat.resultat_avenant.est_eligible is True


def test_avenant_non_admissible_retourne_au_choix_procedure():
    dossier = _documents_complets(5)
    resultat = controler_avenant_dossier(dossier, 1_000_000, 250_000)
    assert resultat.etat is EtatDossier.RETOUR_CHOIX_PROCEDURE
    assert resultat.resultat_avenant is not None
    assert resultat.resultat_avenant.est_eligible is False


def test_rechoisir_procedure_apres_refus_reinitialise_documents_et_garde_identifiant():
    dossier = _documents_complets(5)
    dossier = controler_avenant_dossier(dossier, 1_000_000, 250_000)
    nouveau = rechoisir_procedure(dossier, 3)
    assert nouveau.identifiant == dossier.identifiant
    assert nouveau.procedure.code is Procedure.CONSULTATION_RESTREINTE
    assert nouveau.etat is EtatDossier.EN_ATTENTE_DOCUMENTS
    assert nouveau.documents_fournis == ()
    assert nouveau.resultat_avenant is None


def test_refuse_rechoix_si_aucun_retour_avenant_n_est_en_cours():
    dossier = demarrer_dossier(1)
    with pytest.raises(ValueError, match="après un avenant"):
        rechoisir_procedure(dossier, 2)


def test_rechoix_apres_avenant_refuse_exige_un_nouveau_degre():
    dossier = _documents_complets(5)
    dossier = controler_avenant_dossier(dossier, 1_000_000, 250_000)
    with pytest.raises(ValueError, match="différent"):
        rechoisir_procedure(dossier, 5)


def test_une_procedure_achat_complete_est_orientee_selon_son_montant():
    dossier = _documents_complets(1)
    resultat = enregistrer_montant_et_orienter(dossier, "1 500 000")
    assert resultat.etat is EtatDossier.ORIENTE_VALIDATION
    assert resultat.montant_global == Decimal("1500000")
    assert resultat.orientation is not None
    assert resultat.orientation.libelle_responsable == "N-2"


def test_un_avenant_doit_etre_controle_avant_l_orientation_financiere():
    dossier = _documents_complets(5)
    with pytest.raises(ValueError, match="contrôles préalables"):
        enregistrer_montant_et_orienter(dossier, 500_000)


def test_un_avenant_admissible_peut_ensuite_etre_oriente():
    dossier = _documents_complets(5)
    dossier = controler_avenant_dossier(dossier, 1_000_000, 100_000)
    resultat = enregistrer_montant_et_orienter(dossier, 1_100_000)
    assert resultat.etat is EtatDossier.ORIENTE_VALIDATION
    assert resultat.orientation.libelle_responsable == "N-2"


def test_cession_peut_etre_preparee_sans_documents_et_produit_tableau_et_courriel():
    dossier = demarrer_dossier(6)
    preparation = preparer_parcours_cession(
        dossier,
        description="Pompe hydraulique",
        code_oracle="OR-789",
        code_sap="SAP-789",
        quantite_demandee=2,
        quantite_en_stock=3,
        mine_source="Beni Amir",
        destinataire="stock@exemple.ma",
    )
    assert preparation.dossier.etat is EtatDossier.CESSION_PRETE_A_ENVOYER
    assert preparation.tableau_recapitulatif[0]["Description"] == "Pompe hydraulique"
    assert preparation.destinataire == "stock@exemple.ma"
    assert "Demande de cession" in preparation.objet


def test_cession_ne_passe_pas_par_le_montant_et_la_validation_hierarchique():
    preparation = _cession_prete()
    with pytest.raises(ValueError, match="workflow autonome"):
        enregistrer_montant_et_orienter(preparation, 100_000)


def test_cession_ne_peut_pas_etre_marquee_envoyee_avant_preparation():
    dossier = demarrer_dossier(6)
    with pytest.raises(ValueError, match="préparée"):
        marquer_cession_envoyee(dossier)


def test_cession_envoyee_passe_en_attente_de_reponse():
    dossier = marquer_cession_envoyee(_cession_prete())
    assert dossier.etat is EtatDossier.CESSION_EN_ATTENTE_REPONSE


def test_cession_n_est_validee_qu_apres_une_reponse_positive():
    dossier = marquer_cession_envoyee(_cession_prete())
    resultat = enregistrer_reponse_cession(
        dossier,
        confirmation_positive=True,
        repondant="Responsable magasin",
        fonction="Responsable de la mine source",
        commentaire="Disponibilité et transfert confirmés.",
    )
    assert resultat.etat is EtatDossier.CESSION_VALIDEE
    assert resultat.demande_cession.reponse.confirmation_positive is True


def test_reponse_negative_cloture_en_refus_sans_valider_la_cession():
    dossier = marquer_cession_envoyee(_cession_prete())
    resultat = enregistrer_reponse_cession(
        dossier,
        confirmation_positive=False,
        repondant="Responsable magasin",
        commentaire="Stock indisponible.",
    )
    assert resultat.etat is EtatDossier.CESSION_REFUSEE


def test_cession_ne_peut_pas_recevoir_de_reponse_avant_envoi():
    preparation = _cession_prete()
    with pytest.raises(ValueError, match="en attente de réponse"):
        enregistrer_reponse_cession(
            preparation,
            confirmation_positive=True,
            repondant="Responsable magasin",
        )


def test_refuse_le_mauvais_type_de_dossier():
    with pytest.raises(TypeError, match="DossierApprovisionnement"):
        enregistrer_montant_et_orienter("pas un dossier", 500_000)
