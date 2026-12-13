"""Modèles communs utilisés par le workflow de l'agent PDRC.

Cette couche décrit l'état d'un dossier et rassemble les résultats produits
par les modules métier. Elle ne réalise ni calcul métier ni accès à une API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from uuid import uuid4

from .avenant import ResultatControleAvenant
from .cession import DemandeCession
from .procedures import ProcedureInfo
from .validation import ResultatOrientation


class EtatDossier(str, Enum):
    """États possibles du dossier global dans le parcours de l'agent."""

    EN_ATTENTE_DOCUMENTS = "EN_ATTENTE_DOCUMENTS"
    DOCUMENTS_COMPLETS = "DOCUMENTS_COMPLETS"
    EN_ATTENTE_MONTANT = "EN_ATTENTE_MONTANT"
    RETOUR_CHOIX_PROCEDURE = "RETOUR_CHOIX_PROCEDURE"
    ORIENTE_VALIDATION = "ORIENTE_VALIDATION"
    VALIDATION_EN_ATTENTE_REPONSE = "VALIDATION_EN_ATTENTE_REPONSE"
    VALIDATION_APPROUVEE = "VALIDATION_APPROUVEE"
    VALIDATION_REFUSEE = "VALIDATION_REFUSEE"
    VALIDATION_COMPLEMENT_REQUIS = "VALIDATION_COMPLEMENT_REQUIS"

    CESSION_A_COLLECTER = "CESSION_A_COLLECTER"
    CESSION_PRETE_A_ENVOYER = "CESSION_PRETE_A_ENVOYER"
    CESSION_EN_ATTENTE_REPONSE = "CESSION_EN_ATTENTE_REPONSE"
    CESSION_VALIDEE = "CESSION_VALIDEE"
    CESSION_REFUSEE = "CESSION_REFUSEE"


@dataclass(frozen=True)
class DossierApprovisionnement:
    """Représentation commune d'une demande d'approvisionnement.

    Les champs propres à chaque procédure restent facultatifs. Par exemple,
    ``demande_cession`` est renseigné uniquement pour une cession.
    """

    criticite: int
    procedure: ProcedureInfo
    etat: EtatDossier
    identifiant: str = field(default_factory=lambda: str(uuid4()))
    documents_fournis: tuple[str, ...] = ()
    documents_manquants: tuple[str, ...] = ()
    resultat_avenant: ResultatControleAvenant | None = None
    montant_global: Decimal | None = None
    orientation: ResultatOrientation | None = None
    demande_cession: DemandeCession | None = None


@dataclass(frozen=True)
class PreparationCession:
    """Éléments préparés avant l'envoi effectif d'une demande de cession."""

    dossier: DossierApprovisionnement
    tableau_recapitulatif: tuple[dict[str, str | int], ...]
    destinataire: str
    objet: str
    corps: str

