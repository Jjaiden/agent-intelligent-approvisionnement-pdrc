"""Orchestrateur du processus métier de l'agent d'approvisionnement PDRC.

Le module relie les briques métier existantes. Il ne lit pas encore les fichiers
réels, n'envoie pas de courriel et ne fait pas appel à un modèle d'IA : ces
responsabilités seront ajoutées dans les phases interface, documentaire et API.
"""

from __future__ import annotations

from dataclasses import is_dataclass, replace
from decimal import Decimal
from typing import Iterable

from .avenant import ResultatControleAvenant, evaluer_avenant
from .cession import (
    EtatCession,
    ReponseCession,
    creer_demande_cession,
    enregistrer_reponse,
    generer_courriel_cession,
    generer_tableau_recapitulatif,
    marquer_courriel_envoye,
)
from .models import DossierApprovisionnement, EtatDossier, PreparationCession
from .procedures import FamilleWorkflow, Procedure, obtenir_procedure
from .validation import determiner_niveau_validation


def demarrer_dossier(criticite: int, *, identifiant: str | None = None) -> DossierApprovisionnement:
    """Crée un dossier et sélectionne automatiquement son parcours.

    Le préparateur choisit la criticité ; cette fonction ne la déduit pas.
    Une criticité 6 démarre le parcours autonome de cession, sans documents.
    Les criticités 1 à 5 démarrent le parcours documentaire d'achat.
    """
    procedure = obtenir_procedure(criticite)
    etat = (
        EtatDossier.CESSION_A_COLLECTER
        if procedure.famille_workflow is FamilleWorkflow.CESSION
        else EtatDossier.EN_ATTENTE_DOCUMENTS
    )
    kwargs = {"criticite": criticite, "procedure": procedure, "etat": etat}
    if identifiant is not None:
        if not isinstance(identifiant, str) or not identifiant.strip():
            raise ValueError("L'identifiant du dossier doit être une chaîne non vide.")
        kwargs["identifiant"] = identifiant.strip()
    return DossierApprovisionnement(**kwargs)


def enregistrer_documents(
    dossier: DossierApprovisionnement,
    documents_fournis: Iterable[str],
) -> DossierApprovisionnement:
    """Enregistre les justificatifs fournis et calcule ceux qui manquent.

    ``documents_fournis`` contient les libellés normalisés du référentiel, et
    non les chemins des fichiers. L'import et la lecture physiques seront gérés
    ultérieurement par la couche documentaire / interface.
    """
    _verifier_type_dossier(dossier)
    if dossier.procedure.famille_workflow is FamilleWorkflow.CESSION:
        raise ValueError("La cession suit un parcours sans importation de fichiers.")
    if dossier.etat not in (EtatDossier.EN_ATTENTE_DOCUMENTS, EtatDossier.DOCUMENTS_COMPLETS):
        raise ValueError("Le dossier n'est pas dans une étape de constitution documentaire.")

    if isinstance(documents_fournis, (str, bytes)):
        raise TypeError("documents_fournis doit être une collection de libellés, pas une chaîne.")
    try:
        documents = tuple(dict.fromkeys(documents_fournis))
    except TypeError:
        raise TypeError("documents_fournis doit être une collection itérable.") from None

    if any(not isinstance(document, str) or not document.strip() for document in documents):
        raise ValueError("Chaque document fourni doit avoir un libellé non vide.")

    documents = tuple(document.strip() for document in documents)
    inconnus = tuple(
        document for document in documents if document not in dossier.procedure.documents_requis
    )
    if inconnus:
        raise ValueError(
            "Document(s) non reconnu(s) pour cette procédure : " + ", ".join(inconnus)
        )

    manquants = tuple(
        document
        for document in dossier.procedure.documents_requis
        if document not in documents
    )
    nouvel_etat = (
        EtatDossier.DOCUMENTS_COMPLETS if not manquants else EtatDossier.EN_ATTENTE_DOCUMENTS
    )
    return replace(
        dossier,
        etat=nouvel_etat,
        documents_fournis=documents,
        documents_manquants=manquants,
    )


def controler_avenant_dossier(
    dossier: DossierApprovisionnement,
    montant_initial: int | float | str | Decimal,
    montant_avenant: int | float | str | Decimal,
) -> DossierApprovisionnement:
    """Contrôle le seuil de 20 % et fait avancer ou revenir le dossier.

    Une fois le contrôle réalisé :
    - avenant admissible : le dossier passe à EN_ATTENTE_MONTANT ;
    - avenant non admissible : le dossier passe à RETOUR_CHOIX_PROCEDURE.
    """
    _verifier_type_dossier(dossier)
    if dossier.procedure.code is not Procedure.AVENANT:
        raise ValueError("Le contrôle du seuil de 20 % concerne uniquement un avenant.")
    if dossier.etat is not EtatDossier.DOCUMENTS_COMPLETS:
        raise ValueError("Les justificatifs de l'avenant doivent être complets avant le contrôle.")

    resultat = evaluer_avenant(montant_initial, montant_avenant)
    nouvel_etat = (
        EtatDossier.EN_ATTENTE_MONTANT
        if resultat.est_eligible
        else EtatDossier.RETOUR_CHOIX_PROCEDURE
    )
    return replace(dossier, etat=nouvel_etat, resultat_avenant=resultat)


def rechoisir_procedure(
    dossier: DossierApprovisionnement,
    nouvelle_criticite: int,
) -> DossierApprovisionnement:
    """Redémarre le choix de procédure après un avenant non admissible.

    L'identifiant du dossier est conservé pour assurer la traçabilité ; les
    documents et résultats associés à l'ancienne procédure sont réinitialisés.
    """
    _verifier_type_dossier(dossier)
    if dossier.etat is not EtatDossier.RETOUR_CHOIX_PROCEDURE:
        raise ValueError("Le retour au choix est possible après un avenant non admissible.")
    if nouvelle_criticite == dossier.criticite:
        raise ValueError("Choisissez un degré de criticité différent pour changer de procédure.")
    procedure = obtenir_procedure(nouvelle_criticite)
    etat = (
        EtatDossier.CESSION_A_COLLECTER
        if procedure.famille_workflow is FamilleWorkflow.CESSION
        else EtatDossier.EN_ATTENTE_DOCUMENTS
    )
    return DossierApprovisionnement(
        identifiant=dossier.identifiant,
        criticite=nouvelle_criticite,
        procedure=procedure,
        etat=etat,
    )


def enregistrer_montant_et_orienter(
    dossier: DossierApprovisionnement,
    montant_global: int | float | str | Decimal,
) -> DossierApprovisionnement:
    """Enregistre le montant global et détermine le niveau hiérarchique.

    Cette opération concerne les procédures d'achat uniquement. Elle exige
    des documents complets et, pour un avenant, un contrôle admissible préalable.
    L'orientation ne constitue pas une approbation humaine du dossier.
    """
    _verifier_type_dossier(dossier)
    if dossier.procedure.famille_workflow is FamilleWorkflow.CESSION:
        raise ValueError("La cession suit un workflow autonome, sans orientation financière.")

    etats_autorises = {EtatDossier.DOCUMENTS_COMPLETS}
    if dossier.procedure.code is Procedure.AVENANT:
        etats_autorises = {EtatDossier.EN_ATTENTE_MONTANT}
    if dossier.etat not in etats_autorises:
        raise ValueError("Le dossier n'a pas terminé les contrôles préalables requis.")

    orientation = determiner_niveau_validation(montant_global)
    return replace(
        dossier,
        etat=EtatDossier.ORIENTE_VALIDATION,
        montant_global=orientation.montant_global,
        orientation=orientation,
    )



def marquer_validation_envoyee(dossier: DossierApprovisionnement) -> DossierApprovisionnement:
    """Passe un achat orienté en attente de réponse du responsable habilité."""
    _verifier_type_dossier(dossier)
    if dossier.procedure.famille_workflow is FamilleWorkflow.CESSION:
        raise ValueError("La cession n'utilise pas le circuit de validation hiérarchique.")
    if dossier.etat is not EtatDossier.ORIENTE_VALIDATION:
        raise ValueError("Le dossier doit être orienté avant l'envoi de la demande de validation.")
    return replace(dossier, etat=EtatDossier.VALIDATION_EN_ATTENTE_REPONSE)


def reprendre_validation_apres_complement(
    dossier: DossierApprovisionnement,
) -> DossierApprovisionnement:
    """Réouvre la transmission hiérarchique après ajout de compléments.

    Le dossier revient à ORIENTE_VALIDATION sans recalculer le montant ni
    changer le destinataire ; l'historique conserve la réponse précédente.
    """
    _verifier_type_dossier(dossier)
    if dossier.procedure.famille_workflow is FamilleWorkflow.CESSION:
        raise ValueError("La cession ne relève pas du circuit hiérarchique.")
    if dossier.etat is not EtatDossier.VALIDATION_COMPLEMENT_REQUIS:
        raise ValueError("Le dossier doit être dans l'état COMPLEMENT_REQUIS pour être repris.")
    if dossier.orientation is None or dossier.montant_global is None:
        raise ValueError("Le montant et le niveau hiérarchique doivent être disponibles pour reprendre la transmission.")
    return replace(dossier, etat=EtatDossier.ORIENTE_VALIDATION)


def enregistrer_reponse_validation(
    dossier: DossierApprovisionnement, decision: str,
) -> DossierApprovisionnement:
    """Enregistre une décision préalablement examinée par le préparateur.

    decision accepte APPROUVEE, REFUSEE ou COMPLEMENT_REQUIS. Les réponses
    ambiguës ne modifient pas l'état du dossier.
    """
    _verifier_type_dossier(dossier)
    if dossier.etat not in {EtatDossier.VALIDATION_EN_ATTENTE_REPONSE, EtatDossier.VALIDATION_COMPLEMENT_REQUIS}:
        raise ValueError("Le dossier n'est pas en attente d'une réponse hiérarchique.")
    mapping = {
        "APPROUVEE": EtatDossier.VALIDATION_APPROUVEE,
        "REFUSEE": EtatDossier.VALIDATION_REFUSEE,
        "COMPLEMENT_REQUIS": EtatDossier.VALIDATION_COMPLEMENT_REQUIS,
    }
    valeur = str(decision).strip().upper()
    if valeur not in mapping:
        raise ValueError("La décision doit être APPROUVEE, REFUSEE ou COMPLEMENT_REQUIS.")
    return replace(dossier, etat=mapping[valeur])

def preparer_parcours_cession(
    dossier: DossierApprovisionnement,
    *,
    description: str,
    code_oracle: str,
    code_sap: str,
    quantite_demandee: int,
    quantite_en_stock: int,
    mine_source: str,
    destinataire: str = "",
) -> PreparationCession:
    """Prépare la demande, le tableau et le brouillon de courriel de cession.

    Les cinq informations métier sont obligatoires et gardent leur ordre dans
    le formulaire ; la mine source est demandée ensuite pour le routage.
    Aucun fichier n'est demandé ni importé dans ce parcours.
    """
    _verifier_type_dossier(dossier)
    if dossier.procedure.famille_workflow is not FamilleWorkflow.CESSION:
        raise ValueError("Cette opération concerne uniquement une demande de cession.")
    if dossier.etat is not EtatDossier.CESSION_A_COLLECTER:
        raise ValueError("Le dossier de cession n'est pas prêt pour la collecte.")

    demande = creer_demande_cession(
        description=description,
        code_oracle=code_oracle,
        code_sap=code_sap,
        quantite_demandee=quantite_demandee,
        quantite_en_stock=quantite_en_stock,
        mine_source=mine_source,
    )
    tableau = generer_tableau_recapitulatif(demande)
    courriel = generer_courriel_cession(demande, destinataire=destinataire)
    dossier_prepare = replace(
        dossier,
        etat=EtatDossier.CESSION_PRETE_A_ENVOYER,
        demande_cession=demande,
    )
    return PreparationCession(
        dossier=dossier_prepare,
        tableau_recapitulatif=tuple(tableau),
        destinataire=courriel.destinataire,
        objet=courriel.objet,
        corps=courriel.corps,
    )


def marquer_cession_envoyee(
    dossier: DossierApprovisionnement,
) -> DossierApprovisionnement:
    """Marque la demande comme envoyée après confirmation de la messagerie."""
    _verifier_type_dossier(dossier)
    if dossier.etat is not EtatDossier.CESSION_PRETE_A_ENVOYER or dossier.demande_cession is None:
        raise ValueError("La demande doit être préparée avant de pouvoir être envoyée.")
    demande = marquer_courriel_envoye(dossier.demande_cession)
    return replace(dossier, etat=EtatDossier.CESSION_EN_ATTENTE_REPONSE, demande_cession=demande)


def enregistrer_reponse_cession(
    dossier: DossierApprovisionnement,
    *,
    confirmation_positive: bool,
    repondant: str,
    fonction: str = "",
    commentaire: str = "",
) -> DossierApprovisionnement:
    """Enregistre la réponse de la mine source et clôture le parcours cession."""
    _verifier_type_dossier(dossier)
    if dossier.etat is not EtatDossier.CESSION_EN_ATTENTE_REPONSE or dossier.demande_cession is None:
        raise ValueError("La demande doit être en attente de réponse avant sa clôture.")

    reponse = ReponseCession(
        confirmation_positive=confirmation_positive,
        repondant=repondant,
        fonction=fonction,
        commentaire=commentaire,
    )
    demande = enregistrer_reponse(dossier.demande_cession, reponse)
    etat = (
        EtatDossier.CESSION_VALIDEE
        if demande.etat is EtatCession.VALIDEE
        else EtatDossier.CESSION_REFUSEE
    )
    return replace(dossier, etat=etat, demande_cession=demande)


def _verifier_type_dossier(dossier: DossierApprovisionnement) -> None:
    # Streamlit peut conserver en session une instance créée avant un rechargement
    # du module. Dans ce cas, la classe a la même structure mais n'est plus la
    # même référence Python : isinstance() la rejette à tort.
    champs_requis = ("identifiant", "criticite", "procedure", "etat", "documents_fournis", "documents_manquants")
    compatible = (
        is_dataclass(dossier)
        and not isinstance(dossier, type)
        and type(dossier).__name__ == "DossierApprovisionnement"
        and all(hasattr(dossier, champ) for champ in champs_requis)
    )
    if not compatible:
        raise TypeError("dossier doit être une instance compatible de DossierApprovisionnement.")

