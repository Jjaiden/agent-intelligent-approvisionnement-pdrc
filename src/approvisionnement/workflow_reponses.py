"""Synchronisation IMAP, rattachement et suggestion IA des réponses PDRC.

La classification est informative. Les transitions du workflow restent
confirmées par le préparateur ; une réponse ambiguë ne change jamais l'état.
"""
from __future__ import annotations

from typing import Any

from .integrations.messagerie import synchroniser_reponses_imap
from .ia.assistants_ia import (
    classer_reponse_cession_avec_ia,
    classer_reponse_validation_avec_ia,
)


def synchroniser_et_traiter_reponses(store: Any, *, limit: int = 50) -> list[dict[str, Any]]:
    """Récupère les messages non lus, les rattache au dossier et suggère une classe.

    Les messages sans CASE_ID sont archivés comme non rattachés. Un même
    identifiant IMAP n'est jamais enregistré deux fois dans la base locale.
    """
    entrants = synchroniser_reponses_imap(limit=limit)
    traites: list[dict[str, Any]] = []
    for msg in entrants:
        case_id = (msg.case_id or "").strip()
        case = store.get_case(case_id) if case_id else None
        linked_case = case_id if case else "NON_RATTACHE"

        # Déduplication en cas de réimportation ou de synchronisation répétée.
        deja_enregistre = any(
            str(row.get("provider_id", "")) == str(msg.message_id)
            and row.get("direction") == "ENTRANT"
            for row in store.list_mail(linked_case, limit=500)
        )
        if deja_enregistre:
            continue

        store.save_mail(
            case_id=linked_case,
            direction="ENTRANT",
            destinataire=msg.expediteur,
            sujet=msg.sujet,
            corps=msg.corps,
            statut="RECU",
            provider_id=str(msg.message_id),
        )
        detail: dict[str, Any] = {
            "message_id": str(msg.message_id),
            "expediteur": msg.expediteur,
            "sujet": msg.sujet,
            "date": msg.date,
            "case_id": linked_case,
            "classification": "NON_RATTACHE",
            "preuve_disponibilite": "",
            "preuve_accord_transfert": "",
            "preuve_decision": "",
            "explication": "Le message ne contient pas une référence de dossier reconnue.",
            "revue_humaine_requise": True,
        }

        if case:
            procedure = str(case.get("procedure_code", ""))
            try:
                if procedure == "CESSION":
                    result = classer_reponse_cession_avec_ia(msg.corps)
                    detail.update({
                        "classification": result.classification,
                        "preuve_disponibilite": result.preuve_disponibilite,
                        "preuve_accord_transfert": result.preuve_accord_transfert,
                        "explication": result.explication,
                    })
                    event_type = "REPONSE_CESSION_ANALYSEE_IA"
                else:
                    result = classer_reponse_validation_avec_ia(msg.corps)
                    detail.update({
                        "classification": result.classification,
                        "preuve_decision": result.preuve_decision,
                        "explication": result.explication,
                    })
                    event_type = "REPONSE_VALIDATION_ANALYSEE_IA"
            except Exception as exc:  # le courrier reste archivé même si Groq est indisponible
                detail.update({
                    "classification": "AMBIGUE",
                    "explication": f"Analyse automatique indisponible ({type(exc).__name__}). Revue manuelle nécessaire.",
                })
                event_type = "REPONSE_ANALYSE_INDISPONIBLE"
            store.add_event(linked_case, event_type, detail, actor="assistant PDRC")
        else:
            store.add_event("REPERTOIRE_COURRIELS", "COURRIEL_NON_RATTACHE", detail, actor="messagerie IMAP")

        traites.append(detail)
    return traites


def reanalyser_reponses_enregistrees(store: Any, case_id: str) -> list[dict[str, Any]]:
    """Reclasse les réponses déjà archivées avec les règles IA/locales actuelles.

    Cette opération ne relit pas IMAP et ne modifie jamais l'état du dossier ;
    elle ajoute un nouvel événement d'analyse pour que l'interface présente
    le résultat le plus récent. La décision reste confirmée par un humain.
    """
    case = store.get_case(case_id)
    if not case:
        return []
    procedure = str(case.get("procedure_code", ""))
    traites: list[dict[str, Any]] = []
    for message in store.list_mail(case_id, limit=500):
        if message.get("direction") != "ENTRANT":
            continue
        message_id = str(message.get("provider_id") or f"db-{message.get('message_id', '')}")
        corps = str(message.get("corps") or "")
        detail: dict[str, Any] = {
            "message_id": message_id,
            "expediteur": str(message.get("destinataire") or ""),
            "sujet": str(message.get("sujet") or ""),
            "date": str(message.get("created_at") or ""),
            "case_id": case_id,
            "classification": "AMBIGUE",
            "preuve_disponibilite": "",
            "preuve_accord_transfert": "",
            "preuve_decision": "",
            "explication": "Analyse actualisée à partir de la réponse archivée.",
            "revue_humaine_requise": True,
            "reanalyzed": True,
        }
        try:
            if procedure == "CESSION":
                result = classer_reponse_cession_avec_ia(corps)
                detail.update({
                    "classification": result.classification,
                    "preuve_disponibilite": result.preuve_disponibilite,
                    "preuve_accord_transfert": result.preuve_accord_transfert,
                    "explication": result.explication,
                })
                event_type = "REPONSE_CESSION_ANALYSEE_IA"
            else:
                result = classer_reponse_validation_avec_ia(corps)
                detail.update({
                    "classification": result.classification,
                    "preuve_decision": result.preuve_decision,
                    "explication": result.explication,
                })
                event_type = "REPONSE_VALIDATION_ANALYSEE_IA"
        except Exception as exc:
            detail.update({
                "classification": "AMBIGUE",
                "explication": f"Analyse automatique indisponible ({type(exc).__name__}). Revue manuelle nécessaire.",
            })
            event_type = "REPONSE_ANALYSE_INDISPONIBLE"
        store.add_event(case_id, event_type, detail, actor="assistant PDRC · réanalyse manuelle")
        traites.append(detail)
    return traites
