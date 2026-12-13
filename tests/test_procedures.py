import pytest

from approvisionnement.procedures import (
    FamilleWorkflow,
    Procedure,
    lister_procedures,
    obtenir_procedure,
)


def test_le_referentiel_contient_six_procedures():
    assert len(lister_procedures()) == 6


def test_criticite_1_correspond_a_la_procedure_normale():
    procedure = obtenir_procedure(1)
    assert procedure.code is Procedure.NORMALE
    assert procedure.nom == "Procédure normale"
    assert procedure.famille_workflow is FamilleWorkflow.ACHAT
    assert len(procedure.documents_requis) == 1


def test_criticite_4_exige_trois_documents():
    procedure = obtenir_procedure(4)
    assert procedure.code is Procedure.GRE_A_GRE
    assert len(procedure.documents_requis) == 3
    assert "Devis officiel du fournisseur" in procedure.documents_requis


def test_criticite_5_correspond_a_l_avenant():
    procedure = obtenir_procedure(5)
    assert procedure.code is Procedure.AVENANT
    assert "Lettre justificative d'avenant" in procedure.documents_requis


def test_cession_est_un_workflow_distinct_sans_fichier():
    procedure = obtenir_procedure(6)
    assert procedure.code is Procedure.CESSION
    assert procedure.famille_workflow is FamilleWorkflow.CESSION
    assert procedure.documents_requis == ()


@pytest.mark.parametrize("criticite", [0, 7, -1, 100])
def test_refuse_une_criticite_hors_intervalle(criticite):
    with pytest.raises(ValueError):
        obtenir_procedure(criticite)


@pytest.mark.parametrize("criticite", ["1", 1.0, None, True])
def test_refuse_une_criticite_qui_n_est_pas_un_entier(criticite):
    with pytest.raises(TypeError):
        obtenir_procedure(criticite)
