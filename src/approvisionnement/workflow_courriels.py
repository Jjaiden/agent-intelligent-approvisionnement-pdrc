"""Préparation et transmission des courriers déclenchés par le workflow PDRC."""
from __future__ import annotations

import os
from decimal import Decimal
from typing import Any, Iterable, Mapping

from .contacts_validation import ContactHierarchique
from .integrations.messagerie import construire_email, envoyer_email
from .ia.assistants_ia import rediger_courriel_avec_ia, AssistantIAIndisponible


def _corps_validation_standard(faits: Mapping[str, Any], niveau: str) -> str:
    """Courriel de validation soigné, lisible et directement exploitable."""
    reference = faits.get("reference_dossier") or "dossier PDRC"
    mine = faits.get("mine") or "site concerné"
    procedure = faits.get("procedure") or "à préciser"
    criticite = faits.get("criticite")
    besoin = faits.get("besoin") or "Voir DPRF joint"
    montant = faits.get("montant_global_dh")
    lignes = [
        "Madame, Monsieur,", "",
        f"Nous vous prions de bien vouloir examiner le dossier d’approvisionnement {reference}, relatif au besoin identifié sur le site minier de {mine}.",
        "", "Récapitulatif du dossier :",
        f"• Procédure : {procedure}",
    ]
    if criticite not in (None, ""):
        lignes.append(f"• Criticité : {criticite}")
    lignes.append(f"• Objet du besoin : {besoin}")
    if montant not in (None, ""):
        lignes.append(f"• Montant global : {montant} DH")
    lignes.extend([
        "", f"Au regard du montant du dossier, celui-ci est soumis à votre examen au titre du niveau de validation : {niveau}.",
        "Les pièces justificatives sont jointes pour permettre l’étude du dossier.",
        "Nous vous remercions de bien vouloir nous faire part de votre décision ou, le cas échéant, des observations et compléments nécessaires à la poursuite du traitement.",
        "", "Nous vous prions d’agréer, Madame, Monsieur, l’expression de nos salutations distinguées.",
        "", "Cordialement,", "Bureau des Méthodes",
    ])
    return "\n".join(lignes)


def preparer_courriel_validation(
    *, case_id: str, reference_dossier: str, procedure: str, criticite: int,
    montant_global: Decimal, niveau: str, contact: ContactHierarchique,
    besoin: str = "Voir DPRF joint", faits_complementaires: Mapping[str, Any] | None = None,
) -> tuple[Any, str]:
    """Construit le message pour le rôle déjà déterminé par le moteur Python."""
    facts = {
        "case_id": case_id, "reference_dossier": reference_dossier,
        "mine": "Sidi Chennane", "procedure": procedure,
        "criticite": criticite, "besoin": besoin,
        "montant_global_dh": f"{montant_global:,.2f}".replace(",", " "),
        "niveau_hierarchique": niveau,
        "destinataires_fonctionnels": [contact.libelle],
    }
    if faits_complementaires:
        facts.update(dict(faits_complementaires))
    objet = f"Demande d'examen et de validation — {reference_dossier}"
    source_redaction = "IA"
    try:
        corps = rediger_courriel_avec_ia(
            faits_valides=facts,
            destinataire_role=contact.libelle,
            objectif="Demande d'examen et de validation hiérarchique d'un dossier PDRC",
        )
    except Exception:
        # Repli métier déterministe : le processus ne se bloque pas si le modèle
        # est temporairement indisponible (quota/API). La source est tracée.
        corps = _corps_validation_standard(facts, niveau)
        source_redaction = "MODELE_METIER_DE_REPLI"
    sender = os.getenv("SMTP_FROM", "").strip() or os.getenv("SMTP_USER", "").strip()
    message = construire_email(
        destinataire=", ".join(contact.destinataires),
        expediteur=sender,
        sujet=objet,
        corps=corps,
        case_id=case_id,
    )
    return message, source_redaction


def envoyer_courriel_validation(
    *, store: Any, case_id: str, message: Any, contact: ContactHierarchique,
    source_redaction: str, attachments: Iterable[str] = (),
) -> str:
    """Envoie et journalise une demande hiérarchique, après confirmation UI."""
    evenements = store.list_events(case_id, limit=2000)  # du plus récent au plus ancien
    dernier_evenement_envoi = next((
        e for e in evenements
        if e.get("event_type") in {
            "COURRIEL_VALIDATION_HIERARCHIQUE_ENVOYE",
            "REPRISE_VALIDATION_APRES_COMPLEMENT",
        }
    ), None)
    if dernier_evenement_envoi and dernier_evenement_envoi.get("event_type") != "REPRISE_VALIDATION_APRES_COMPLEMENT":
        raise ValueError(
            "Une demande de validation a déjà été envoyée. Une nouvelle transmission n'est possible "
            "qu'après enregistrement d'une demande de complément et ajout des pièces demandées."
        )
    provider_id = envoyer_email(message)
    recipients = str(message.get("To", ""))
    subject = str(message.get("Subject", ""))
    # Une EmailMessage avec pièces jointes devient multipart/mixed : extraire
    # explicitement la partie texte pour éviter l'erreur KeyError multipart/mixed.
    body_part = message.get_body(preferencelist=("plain",)) if hasattr(message, "get_body") else None
    body = body_part.get_content() if body_part is not None else str(message.get_content())
    store.save_mail(
        case_id=case_id, direction="SORTANT", destinataire=recipients,
        sujet=subject, corps=body, statut="ENVOYE", provider_id=provider_id,
    )
    store.add_event(case_id, "COURRIEL_VALIDATION_HIERARCHIQUE_ENVOYE", {
        "destinataires": list(contact.destinataires), "niveau": contact.libelle,
        "source_redaction": source_redaction, "pieces_jointes": list(attachments),
        "message_id": provider_id,
    }, actor="workflow PDRC")
    return provider_id
