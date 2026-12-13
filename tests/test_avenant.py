import pytest

from approvisionnement.avenant import evaluer_avenant


def test_avenant_inferieur_a_20_pourcent_est_admissible():
    resultat = evaluer_avenant(1_000_000, 100_000)
    assert resultat.taux_pourcentage == 10
    assert resultat.est_eligible is True


def test_avenant_exactement_egal_a_20_pourcent_est_admissible():
    resultat = evaluer_avenant(1_000_000, 200_000)
    assert resultat.taux_pourcentage == 20
    assert resultat.est_eligible is True


def test_avenant_superieur_a_20_pourcent_est_non_admissible():
    resultat = evaluer_avenant(1_000_000, 250_000)
    assert resultat.taux_pourcentage == 25
    assert resultat.est_eligible is False
    assert "revenir au choix de la procédure" in resultat.message


def test_accepte_les_montants_saisis_sous_forme_de_chaine():
    resultat = evaluer_avenant("1 000 000", "200 000")
    assert resultat.est_eligible is True
    assert resultat.taux_pourcentage == 20


def test_refuse_un_montant_initial_nul():
    with pytest.raises(ValueError, match="supérieur à zéro"):
        evaluer_avenant(0, 100)


def test_refuse_un_montant_initial_negatif():
    with pytest.raises(ValueError):
        evaluer_avenant(-1_000, 100)


def test_refuse_un_montant_avenant_negatif():
    with pytest.raises(ValueError, match="ne peut pas être négatif"):
        evaluer_avenant(1_000, -1)


def test_refuse_un_montant_non_numerique():
    with pytest.raises(ValueError, match="numérique valide"):
        evaluer_avenant("montant inconnu", 100)


def test_refuse_un_booleen_comme_montant():
    with pytest.raises(TypeError):
        evaluer_avenant(True, 100)
