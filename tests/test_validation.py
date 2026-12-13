"""Tests du routage hiérarchique selon le montant global."""

from decimal import Decimal

import pytest

from approvisionnement.validation import (
    NiveauValidation,
    determiner_niveau_validation,
)


@pytest.mark.parametrize(
    ("montant", "niveau", "libelle"),
    [
        (Decimal("999999.99"), NiveauValidation.RESPONSABLES_BDM, "Responsables du BDM"),
        (Decimal("1000000"), NiveauValidation.N2, "N-2"),
        (Decimal("1999999.99"), NiveauValidation.N2, "N-2"),
        (Decimal("2000000"), NiveauValidation.N1, "N-1"),
        (Decimal("5000000"), NiveauValidation.N1, "N-1"),
        (Decimal("5000000.01"), NiveauValidation.DIRECTEUR_SITE, "Directeur de Site"),
    ],
)
def test_intervalles_et_bornes(montant, niveau, libelle):
    resultat = determiner_niveau_validation(montant)

    assert resultat.montant_global == montant
    assert resultat.niveau is niveau
    assert resultat.libelle_responsable == libelle
    assert resultat.justification


def test_accepte_montant_texte_avec_espaces_et_virgule():
    resultat = determiner_niveau_validation("1 250 000,50")

    assert resultat.montant_global == Decimal("1250000.50")
    assert resultat.niveau is NiveauValidation.N2


def test_accepte_entier_et_decimal():
    assert determiner_niveau_validation(750000).niveau is NiveauValidation.RESPONSABLES_BDM
    assert determiner_niveau_validation(Decimal("2500000.00")).niveau is NiveauValidation.N1


@pytest.mark.parametrize("montant", [0, -1, "0", "-250", Decimal("-0.01")])
def test_refuse_montant_nul_ou_negatif(montant):
    with pytest.raises(ValueError):
        determiner_niveau_validation(montant)


@pytest.mark.parametrize("montant", ["abc", "", "1,2,3"])
def test_refuse_montant_non_numerique(montant):
    with pytest.raises(ValueError):
        determiner_niveau_validation(montant)


@pytest.mark.parametrize("montant", [True, False])
def test_refuse_booleens(montant):
    with pytest.raises(TypeError):
        determiner_niveau_validation(montant)


@pytest.mark.parametrize("montant", [float("nan"), float("inf"), Decimal("-Infinity")])
def test_refuse_montants_non_finis(montant):
    with pytest.raises(ValueError):
        determiner_niveau_validation(montant)


def test_resultat_est_immuable():
    resultat = determiner_niveau_validation(1000000)

    with pytest.raises((AttributeError, TypeError)):
        resultat.niveau = NiveauValidation.N1
