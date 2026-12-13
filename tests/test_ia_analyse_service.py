import pytest

from approvisionnement.ia.analyse import (
    DossierAnalyseEntree,
    ResultatAnalyse,
    StatutAnalyse,
)
from approvisionnement.ia.analyse.service import ServiceAnalyseIntelligente


class FournisseurSimule:
    def __init__(self, reponse=None):
        self.reponse = reponse or {
            "version_schema": "1.0",
            "case_id": "PDRC-TEST-001",
            "statut": "ANALYSE_COMPLETE",
            "resume": "Aucun point de vigilance n'a été généré dans ce test.",
            "constats": [],
            "limites": ["Réponse produite par un fournisseur simulé pour test."],
            "revue_humaine_requise": True,
        }
        self.payload_recu = None

    def analyser(self, payload):
        self.payload_recu = payload
        return self.reponse


def dossier_test():
    return DossierAnalyseEntree(
        case_id="PDRC-TEST-001",
        criticite=1,
        procedure_code="NORMALE",
    )


def test_service_appelle_fournisseur_et_retourne_resultat_valide():
    fournisseur = FournisseurSimule()
    service = ServiceAnalyseIntelligente(fournisseur)
    resultat = service.analyser(dossier_test())
    assert isinstance(resultat, ResultatAnalyse)
    assert resultat.case_id == "PDRC-TEST-001"
    assert resultat.statut is StatutAnalyse.ANALYSE_COMPLETE
    assert fournisseur.payload_recu["case_id"] == "PDRC-TEST-001"
    assert "instructions_analyse" in fournisseur.payload_recu


def test_service_refuse_un_fournisseur_sans_methode_analyser():
    with pytest.raises(TypeError, match="analyser"):
        ServiceAnalyseIntelligente(object())


def test_service_refuse_un_dossier_d_entree_invalide():
    service = ServiceAnalyseIntelligente(FournisseurSimule())
    with pytest.raises(TypeError, match="DossierAnalyseEntree"):
        service.analyser("dossier")


def test_service_refuse_une_reponse_non_json_objet():
    service = ServiceAnalyseIntelligente(FournisseurSimule(reponse=["pas", "un", "objet"]))
    with pytest.raises(ValueError, match="objet JSON"):
        service.analyser(dossier_test())


def test_service_refuse_une_reponse_avec_mauvais_case_id():
    reponse = FournisseurSimule().reponse.copy()
    reponse["case_id"] = "AUTRE-DOSSIER"
    service = ServiceAnalyseIntelligente(FournisseurSimule(reponse))
    with pytest.raises(ValueError, match="identifiant du dossier"):
        service.analyser(dossier_test())


def test_service_refuse_une_reponse_qui_ne_demande_pas_de_revue_humaine():
    reponse = FournisseurSimule().reponse.copy()
    reponse["revue_humaine_requise"] = False
    service = ServiceAnalyseIntelligente(FournisseurSimule(reponse))
    with pytest.raises(ValueError, match="revue humaine"):
        service.analyser(dossier_test())


def test_service_refuse_une_reponse_avec_cles_inattendues():
    reponse = FournisseurSimule().reponse.copy()
    reponse["decision_finale"] = "APPROUVE"
    service = ServiceAnalyseIntelligente(FournisseurSimule(reponse))
    with pytest.raises(ValueError, match="Clés inattendues"):
        service.analyser(dossier_test())


def test_service_refuse_une_reponse_avec_version_schema_inconnue():
    reponse = FournisseurSimule().reponse.copy()
    reponse["version_schema"] = "8.0"
    service = ServiceAnalyseIntelligente(FournisseurSimule(reponse))
    with pytest.raises(ValueError, match="Version de schéma"):
        service.analyser(dossier_test())


def test_service_ne_fait_pas_passser_une_reponse_invalide_sans_validation():
    reponse = FournisseurSimule().reponse.copy()
    reponse["constats"] = "ceci n'est pas une liste"
    service = ServiceAnalyseIntelligente(FournisseurSimule(reponse))
    with pytest.raises(ValueError, match="constats"):
        service.analyser(dossier_test())
