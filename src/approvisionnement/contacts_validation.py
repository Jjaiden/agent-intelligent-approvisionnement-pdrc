"""Résolution déterministe des destinataires hiérarchiques.

Les adresses des mines partenaires ne sont jamais réutilisées pour la validation
hiérarchique. Les adresses configurées dans l'interface sont prioritaires, puis
les variables d'environnement et enfin le répertoire local de Sidi Chennane.
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from .validation import NiveauValidation


@dataclass(frozen=True, slots=True)
class ContactHierarchique:
    niveau: NiveauValidation
    libelle: str
    destinataires: tuple[str, ...]
    source: str


CONFIGURATION_NIVEAUX = {
    NiveauValidation.RESPONSABLES_BDM: ("RESPONSABLES_BDM", "EMAIL_VALIDATION_BDM", "Responsables du BDM"),
    NiveauValidation.N2: ("N2", "EMAIL_VALIDATION_N2", "Responsable N-2"),
    NiveauValidation.N1: ("N1", "EMAIL_VALIDATION_N1", "Responsable N-1"),
    NiveauValidation.DIRECTEUR_SITE: ("DIRECTEUR_SITE", "EMAIL_VALIDATION_DIRECTEUR_SITE", "Directeur de Site"),
}

ALIASES_FONCTION = {
    "RESPONSABLES_BDM": {"responsables bdm", "responsables du bdm", "responsable bdm", "responsable du bdm", "chef bdm", "chef du bdm", "bdm", "preparateur bdm", "responsable preparation materiel", "chef bureau des methodes"},
    "N2": {"n2", "n 2", "niveau n2", "responsable n2", "responsable n 2"},
    "N1": {"n1", "n 1", "niveau n1", "responsable n1", "responsable n 1"},
    "DIRECTEUR_SITE": {"directeur site", "directeur de site", "site director"},
}


def _normaliser(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(c for c in value if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-zA-Z0-9]+", " ", value).casefold().split())


def _adresses(value: str) -> tuple[str, ...]:
    candidats = [x.strip() for x in re.split(r"[;,\s]+", value or "") if x.strip()]
    result = []
    for email in candidats:
        if re.fullmatch(r"[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+", email) and email.casefold() not in {x.casefold() for x in result}:
            result.append(email)
    return tuple(result)


def valider_liste_adresses(value: str) -> tuple[str, ...]:
    """Valide une ou plusieurs adresses séparées par virgule ou point-virgule."""
    candidats = [x.strip() for x in re.split(r"[;,\s]+", str(value or "")) if x.strip()]
    if not candidats:
        raise ValueError("Saisissez au moins une adresse e-mail.")
    invalides = [x for x in candidats if not re.fullmatch(r"[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+", x)]
    if invalides:
        raise ValueError("Adresse(s) invalide(s) : " + ", ".join(invalides))
    uniques: list[str] = []
    for email in candidats:
        if email.casefold() not in {x.casefold() for x in uniques}:
            uniques.append(email)
    return tuple(uniques)


def valeur_initiale_contact(niveau: NiveauValidation, store: Any) -> str:
    """Renvoie les adresses actuellement résolues pour préremplir la page de gestion."""
    try:
        contact = resoudre_contact_hierarchique(niveau, store)
        return "; ".join(contact.destinataires)
    except LookupError:
        return ""


def enregistrer_adresses_validation(niveau: NiveauValidation, value: str, store: Any) -> tuple[str, ...]:
    """Valide et persiste les adresses manuelles d'un rôle hiérarchique."""
    if niveau not in CONFIGURATION_NIVEAUX:
        raise ValueError(f"Niveau hiérarchique non pris en charge : {niveau!r}.")
    adresses = valider_liste_adresses(value)
    _, env_key, _ = CONFIGURATION_NIVEAUX[niveau]
    store.set_setting(env_key, "; ".join(adresses))
    return adresses


def resoudre_contact_hierarchique(niveau: NiveauValidation, store: Any | None = None) -> ContactHierarchique:
    """Résout le destinataire sans demander au préparateur de le choisir.

    Priorité : configuration saisie dans l'interface ; sinon variable .env ;
    enfin contact actif du répertoire de Sidi Chennane. Aucune adresse
    partenaire (Sidi Daoui, MEA, Béni Amir) n'est utilisée ici.
    """
    if niveau not in CONFIGURATION_NIVEAUX:
        raise ValueError(f"Niveau hiérarchique non pris en charge : {niveau!r}.")
    role, env_key, label = CONFIGURATION_NIVEAUX[niveau]
    if store is not None and hasattr(store, "get_setting"):
        configured_emails = _adresses(store.get_setting(env_key, ""))
        if configured_emails:
            return ContactHierarchique(niveau, label, configured_emails, "configuration de l'application")

    env_emails = _adresses(os.getenv(env_key, ""))
    if env_emails:
        return ContactHierarchique(niveau, label, env_emails, f".env:{env_key}")

    if store is not None:
        aliases = {_normaliser(x) for x in ALIASES_FONCTION[role]}
        recipients: list[str] = []
        for contact in store.list_contacts("SID"):
            fonction = _normaliser(contact.get("fonction", ""))
            if fonction in aliases:
                for email in _adresses(str(contact.get("email", ""))):
                    if email.casefold() not in {x.casefold() for x in recipients}:
                        recipients.append(email)
        if recipients:
            return ContactHierarchique(niveau, label, tuple(recipients), "répertoire hiérarchique de Sidi Chennane")

    raise LookupError(
        f"Aucun destinataire n'est enregistré pour {label}. "
        f"Ouvrez la page 'Configuration des validations' pour enregistrer son adresse e-mail."
    )


def _cle_configuration_cession(code_mine: str) -> tuple[str, str]:
    """Retourne la clé de paramètre et le libellé d'une mine partenaire."""
    from .mines import obtenir_mine, MINE_PRINCIPALE

    mine = obtenir_mine(code_mine)
    if mine.code == MINE_PRINCIPALE:
        raise ValueError("Sidi Chennane ne peut pas être choisie comme mine source de cession.")
    return f"EMAIL_CESSION_{mine.code}", mine.nom


def valeur_initiale_contact_mine_source(code_mine: str, store: Any) -> str:
    """Préremplit la configuration avec la valeur résolue actuellement.

    L'ordre est : paramètre enregistré depuis l'interface, contact existant
    dans le répertoire de la mine, puis adresse historique du référentiel mines.
    """
    try:
        return resoudre_contact_mine_source(code_mine, store)
    except LookupError:
        return ""


def enregistrer_adresses_cession(code_mine: str, value: str, store: Any) -> tuple[str, ...]:
    """Valide et enregistre les destinataires d'une mine partenaire de cession."""
    cle, _ = _cle_configuration_cession(code_mine)
    adresses = valider_liste_adresses(value)
    store.set_setting(cle, "; ".join(adresses))
    return adresses


def resoudre_contact_mine_source(code_mine: str, store: Any) -> str:
    """Retourne tous les destinataires configurés pour une mine partenaire.

    Priorité : adresses modifiées depuis l'interface ; contacts déjà présents
    dans le répertoire de la mine ; adresse historique de ``mines.py``.
    Les contacts hiérarchiques de Sidi Chennane ne sont jamais consultés.
    Plusieurs destinataires sont retournés sous forme d'une chaîne séparée
    par des virgules, directement exploitable par la messagerie.
    """
    from .mines import obtenir_mine, MINE_PRINCIPALE

    mine = obtenir_mine(code_mine)
    cle, _ = _cle_configuration_cession(mine.code)

    if store is not None and hasattr(store, "get_setting"):
        configured = _adresses(store.get_setting(cle, ""))
        if configured:
            return ", ".join(configured)

    aliases = {
        _normaliser("Préparateur matériel"), _normaliser("Préparateur"),
        _normaliser("Responsable mine"), _normaliser("Responsable stock"),
    }
    if store is not None:
        recipients: list[str] = []
        for contact in store.list_contacts(mine.code):
            if _normaliser(str(contact.get("fonction", ""))) in aliases:
                for email in _adresses(str(contact.get("email", ""))):
                    if email.casefold() not in {x.casefold() for x in recipients}:
                        recipients.append(email)
        if recipients:
            return ", ".join(recipients)

    if mine.email_contact:
        fallback = _adresses(mine.email_contact)
        if fallback:
            return ", ".join(fallback)
    raise LookupError(f"Aucun contact de cession n'est enregistré pour {mine.nom}.")
