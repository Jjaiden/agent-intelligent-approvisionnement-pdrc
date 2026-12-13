"""Restauration d'un dossier PDRC depuis l'enregistrement SQLite."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Mapping

from .avenant import evaluer_avenant
from .cession import DemandeCession, EtatCession, ReponseCession, generer_courriel_cession, generer_tableau_recapitulatif
from .models import DossierApprovisionnement, EtatDossier, PreparationCession
from .procedures import obtenir_procedure
from .validation import determiner_niveau_validation


def restaurer_dossier(enregistrement: Mapping[str, Any]) -> tuple[DossierApprovisionnement, PreparationCession | None]:
    payload = enregistrement.get("payload") or {}
    criticite = int(enregistrement["criticite"])
    procedure = obtenir_procedure(criticite)
    etat = EtatDossier(str(enregistrement["statut"]))
    identifiant = str(enregistrement["case_id"])
    montant_raw = enregistrement.get("montant_global") or payload.get("montant_global")
    montant = Decimal(str(montant_raw)) if montant_raw not in (None, "") else None
    orientation = determiner_niveau_validation(montant) if montant is not None else None
    result_avenant = None
    result_data = payload.get("resultat_avenant") or {}
    if result_data.get("montant_initial") is not None and result_data.get("montant_avenant") is not None:
        result_avenant = evaluer_avenant(result_data["montant_initial"], result_data["montant_avenant"])

    demande = None
    cession_data = payload.get("demande_cession") or {}
    if cession_data:
        reponse_data = cession_data.get("reponse")
        reponse = None
        if reponse_data:
            reponse = ReponseCession(
                confirmation_positive=bool(reponse_data.get("confirmation_positive")),
                repondant=str(reponse_data.get("repondant", "Répondant enregistré")),
                fonction=str(reponse_data.get("fonction", "")),
                commentaire=str(reponse_data.get("commentaire", "")),
            )
        demande = DemandeCession(
            description=str(cession_data.get("description", "")),
            code_oracle=str(cession_data.get("code_oracle", "")),
            code_sap=str(cession_data.get("code_sap", "")),
            quantite_demandee=int(cession_data.get("quantite_demandee", 1)),
            quantite_en_stock=int(cession_data.get("quantite_en_stock", 0)),
            mine_source=str(cession_data.get("mine_source", "")),
            etat=EtatCession(str(cession_data.get("etat", "PREPAREE"))),
            reponse=reponse,
        )

    dossier = DossierApprovisionnement(
        criticite=criticite, procedure=procedure, etat=etat, identifiant=identifiant,
        documents_fournis=tuple(payload.get("documents_fournis", [])),
        documents_manquants=tuple(payload.get("documents_manquants", [])),
        resultat_avenant=result_avenant, montant_global=montant,
        orientation=orientation, demande_cession=demande,
    )
    preparation = None
    if demande is not None and etat is not EtatDossier.CESSION_A_COLLECTER:
        courriel = generer_courriel_cession(demande, destinataire="")
        preparation = PreparationCession(
            dossier=dossier,
            tableau_recapitulatif=tuple(generer_tableau_recapitulatif(demande)),
            destinataire="", objet=courriel.objet, corps=courriel.corps,
        )
    return dossier, preparation
