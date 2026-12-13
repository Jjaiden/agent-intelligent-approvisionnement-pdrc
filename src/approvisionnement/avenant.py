"""Contrôle métier du seuil de 20 % applicable à un avenant.

Le calcul suit la formule du chapitre 6 du rapport :
    taux (%) = montant de l'avenant / montant global de la commande initiale * 100

Ce module ne choisit pas une autre procédure et n'envoie aucun courriel.
Il indique seulement si la condition financière décrite est respectée.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

SEUIL_AVENANT = Decimal("20")


@dataclass(frozen=True)
class ResultatControleAvenant:
    """Résultat du contrôle financier d'un avenant."""

    montant_initial: Decimal
    montant_avenant: Decimal
    taux_pourcentage: Decimal
    est_eligible: bool
    message: str


def _convertir_montant(valeur: int | float | str | Decimal, nom: str) -> Decimal:
    """Convertit une valeur en Decimal et refuse les entrées invalides."""
    if isinstance(valeur, bool):
        raise TypeError(f"{nom} doit être un montant numérique, pas un booléen.")

    try:
        # La conversion via str évite les artefacts binaires habituels des floats.
        montant = Decimal(str(valeur).strip().replace(" ", "").replace(",", "."))
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError(f"{nom} doit être un montant numérique valide.") from None

    if not montant.is_finite():
        raise ValueError(f"{nom} doit être un nombre fini.")

    return montant


def evaluer_avenant(
    montant_initial: int | float | str | Decimal,
    montant_avenant: int | float | str | Decimal,
) -> ResultatControleAvenant:
    """Vérifie si le montant de l'avenant ne dépasse pas 20 % de la commande initiale.

    Le montant initial doit être strictement positif. Le montant de l'avenant
    doit être positif ou nul. Les montants sont exprimés dans la même devise.
    """
    initial = _convertir_montant(montant_initial, "Le montant initial")
    avenant = _convertir_montant(montant_avenant, "Le montant de l'avenant")

    if initial <= 0:
        raise ValueError("Le montant initial de la commande doit être supérieur à zéro.")
    if avenant < 0:
        raise ValueError("Le montant de l'avenant ne peut pas être négatif.")

    taux = (avenant / initial) * Decimal("100")
    eligible = taux <= SEUIL_AVENANT
    taux_affiche = f"{taux:.2f} %"

    if eligible:
        message = (
            f"Avenant admissible : le taux calculé est de {taux_affiche}. "
            "Le seuil maximal autorisé de 20 % est respecté."
        )
    else:
        message = (
            f"Avenant non admissible : le taux calculé est de {taux_affiche}, "
            "soit au-dessus du seuil maximal de 20 %. "
            "Le préparateur doit revenir au choix de la procédure."
        )

    return ResultatControleAvenant(
        montant_initial=initial,
        montant_avenant=avenant,
        taux_pourcentage=taux,
        est_eligible=eligible,
        message=message,
    )
