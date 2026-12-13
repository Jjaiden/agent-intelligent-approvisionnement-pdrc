"""Référentiel des six procédures d'approvisionnement.

Cette première brique ne fait appel à aucune IA : la correspondance entre
criticité et procédure est une règle métier déterministe.
"""

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Mapping


class Procedure(str, Enum):
    """Identifiant technique stable de chaque procédure."""

    NORMALE = "NORMALE"
    ACC = "ACC"
    CONSULTATION_RESTREINTE = "CONSULTATION_RESTREINTE"
    GRE_A_GRE = "GRE_A_GRE"
    AVENANT = "AVENANT"
    CESSION = "CESSION"


class FamilleWorkflow(str, Enum):
    """Distingue le circuit d'achat du parcours particulier de cession."""

    ACHAT = "ACHAT"
    CESSION = "CESSION"


@dataclass(frozen=True)
class ProcedureInfo:
    """Informations métier associées à un niveau de criticité."""

    criticite: int
    code: Procedure
    nom: str
    description: str
    documents_requis: tuple[str, ...]
    famille_workflow: FamilleWorkflow


# Mapping issu du gradient des procédures du chapitre 6 et du processus
# fonctionnel communiqué pour l'agent. L'ordre 1 à 6 est celui retenu dans
# le projet ; le choix du niveau reste effectué par le préparateur.
_PROCEDURES: Mapping[int, ProcedureInfo] = MappingProxyType(
    {
        1: ProcedureInfo(
            criticite=1,
            code=Procedure.NORMALE,
            nom="Procédure normale",
            description=(
                "Expression standard du besoin au moyen du DPRF rempli "
                "selon la procédure normale."
            ),
            documents_requis=("DPRF rempli selon la procédure normale",),
            famille_workflow=FamilleWorkflow.ACHAT,
        ),
        2: ProcedureInfo(
            criticite=2,
            code=Procedure.ACC,
            nom="Accord-cadre (ACC)",
            description=(
                "Expression du besoin dans le cadre d'un accord-cadre "
                "existant et applicable."
            ),
            documents_requis=(
                "Canevas DPRF",
                "Lettre de confirmation du montant",
            ),
            famille_workflow=FamilleWorkflow.ACHAT,
        ),
        3: ProcedureInfo(
            criticite=3,
            code=Procedure.CONSULTATION_RESTREINTE,
            nom="Lettre de consultation restreinte",
            description=(
                "Consultation d'un panel restreint de fournisseurs "
                "préalablement identifiés et qualifiés."
            ),
            documents_requis=(
                "Canevas DPRF",
                "Lettre de consultation",
            ),
            famille_workflow=FamilleWorkflow.ACHAT,
        ),
        4: ProcedureInfo(
            criticite=4,
            code=Procedure.GRE_A_GRE,
            nom="Gré à gré",
            description=(
                "Demande adressée à un fournisseur unique, avec "
                "justification du choix et devis officiel."
            ),
            documents_requis=(
                "Canevas DPRF",
                "Lettre de gré à gré",
                "Devis officiel du fournisseur",
            ),
            famille_workflow=FamilleWorkflow.ACHAT,
        ),
        5: ProcedureInfo(
            criticite=5,
            code=Procedure.AVENANT,
            nom="Procédure par avenant",
            description=(
                "Rattachement d'un besoin à une commande ou à un "
                "approvisionnement en cours, sous réserve des conditions applicables."
            ),
            documents_requis=(
                "Canevas DPRF",
                "Lettre justificative d'avenant",
            ),
            famille_workflow=FamilleWorkflow.ACHAT,
        ),
        6: ProcedureInfo(
            criticite=6,
            code=Procedure.CESSION,
            nom="Demande de cession",
            description=(
                "Demande de transfert d'un article déjà disponible en stock "
                "dans une autre mine ou entité. Aucun fichier n'est importé "
                "dans le parcours initial de cession."
            ),
            documents_requis=(),
            famille_workflow=FamilleWorkflow.CESSION,
        ),
    }
)


def obtenir_procedure(criticite: int) -> ProcedureInfo:
    """Retourne la procédure correspondant à une criticité de 1 à 6.

    Args:
        criticite: entier choisi par le préparateur, compris entre 1 et 6.

    Raises:
        TypeError: si la valeur n'est pas un entier (un booléen est refusé).
        ValueError: si l'entier est en dehors de l'intervalle 1 à 6.
    """

    if isinstance(criticite, bool) or not isinstance(criticite, int):
        raise TypeError("La criticité doit être un entier compris entre 1 et 6.")

    if criticite not in _PROCEDURES:
        raise ValueError("Criticité invalide : choisissez un niveau de 1 à 6.")

    return _PROCEDURES[criticite]


def lister_procedures() -> tuple[ProcedureInfo, ...]:
    """Retourne les six procédures dans l'ordre de criticité 1 à 6."""

    return tuple(_PROCEDURES[niveau] for niveau in sorted(_PROCEDURES))
