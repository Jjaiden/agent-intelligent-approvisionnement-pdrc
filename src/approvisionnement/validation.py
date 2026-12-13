"""Orientation hiérarchique d'un dossier d'approvisionnement.

Les intervalles reprennent les seuils cités dans le chapitre 6 du rapport,
avec une convention explicite pour éviter les chevauchements :
- montant < 1 MDH : responsables BDM ;
- 1 MDH <= montant < 2 MDH : N-2 ;
- 2 MDH <= montant <= 5 MDH : N-1 ;
- montant > 5 MDH : Directeur de Site.

Cette fonction concerne le parcours d'achat. Le parcours de cession est
indépendant et ne passe pas par cette orientation financière dans le workflow
retenu pour le projet.

Ce module identifie le niveau auquel le dossier doit être orienté. Il ne valide
pas le dossier, n'approuve aucun achat et n'envoie aucun courrier.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum

SEUIL_BDM_N2 = Decimal("1000000")
SEUIL_N2_N1 = Decimal("2000000")
SEUIL_N1_DIRECTEUR = Decimal("5000000")


class NiveauValidation(str, Enum):
    """Niveaux hiérarchiques de destination du dossier."""

    RESPONSABLES_BDM = "RESPONSABLES_BDM"
    N2 = "N-2"
    N1 = "N-1"
    DIRECTEUR_SITE = "DIRECTEUR_SITE"


@dataclass(frozen=True)
class ResultatOrientation:
    """Résultat calculé de l'orientation hiérarchique."""

    montant_global: Decimal
    niveau: NiveauValidation
    libelle_responsable: str
    justification: str


def _convertir_montant(valeur: int | float | str | Decimal) -> Decimal:
    """Convertit le montant en Decimal et refuse les valeurs invalides."""
    if isinstance(valeur, bool):
        raise TypeError("Le montant global doit être numérique, pas un booléen.")

    try:
        montant = Decimal(str(valeur).strip().replace(" ", "").replace(",", "."))
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Le montant global doit être un nombre valide.") from None

    if not montant.is_finite():
        raise ValueError("Le montant global doit être un nombre fini.")
    if montant <= 0:
        raise ValueError("Le montant global doit être strictement supérieur à zéro.")

    return montant


def determiner_niveau_validation(
    montant_global: int | float | str | Decimal,
) -> ResultatOrientation:
    """Détermine le niveau hiérarchique selon le montant global du dossier.

    Convention d'intervalles retenue pour lever les ambiguïtés aux seuils :
        0 < M < 1 000 000 DH       -> responsables BDM
        1 000 000 <= M < 2 000 000 -> N-2
        2 000 000 <= M <= 5 000 000 -> N-1
        M > 5 000 000 DH            -> Directeur de Site

    Les montants doivent être exprimés en DH et être strictement positifs.
    Les séparateurs d'espaces et la virgule décimale sont acceptés pour les
    saisies textuelles (ex. "1 250 000,50").

    Attention : appliquer cette fonction aux procédures d'achat concernées.
    La demande de cession suit son workflow autonome, sans ce circuit
    d'orientation par montant dans le périmètre fonctionnel retenu.
    """
    montant = _convertir_montant(montant_global)

    if montant < SEUIL_BDM_N2:
        return ResultatOrientation(
            montant_global=montant,
            niveau=NiveauValidation.RESPONSABLES_BDM,
            libelle_responsable="Responsables du BDM",
            justification="Le montant est inférieur à 1 MDH.",
        )

    if montant < SEUIL_N2_N1:
        return ResultatOrientation(
            montant_global=montant,
            niveau=NiveauValidation.N2,
            libelle_responsable="N-2",
            justification="Le montant est supérieur ou égal à 1 MDH et inférieur à 2 MDH.",
        )

    if montant <= SEUIL_N1_DIRECTEUR:
        return ResultatOrientation(
            montant_global=montant,
            niveau=NiveauValidation.N1,
            libelle_responsable="N-1",
            justification="Le montant est supérieur ou égal à 2 MDH et inférieur ou égal à 5 MDH.",
        )

    return ResultatOrientation(
        montant_global=montant,
        niveau=NiveauValidation.DIRECTEUR_SITE,
        libelle_responsable="Directeur de Site",
        justification="Le montant est strictement supérieur à 5 MDH.",
    )
