"""Service d'orchestration de l'analyse IA, indépendant du fournisseur réel.

Le service reçoit un fournisseur compatible qui retourne un objet JSON Python.
Le service reste indépendant du fournisseur : les tests utilisent un fournisseur simulé et
l'exécution réelle peut être assurée par GroqCloud ou un fournisseur compatible.
"""
from __future__ import annotations

from typing import Any, Mapping, Protocol

from .contrats import DossierAnalyseEntree, ResultatAnalyse
from .serialisation import dossier_vers_payload, resultat_depuis_payload


class FournisseurAnalyse(Protocol):
    """Interface minimale que doit respecter tout fournisseur IA compatible."""

    def analyser(self, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        """Retourne une réponse structurée conforme au schéma IA."""
        ...


class ServiceAnalyseIntelligente:
    """Prépare l'entrée, appelle le fournisseur et valide sa réponse."""

    def __init__(self, fournisseur: FournisseurAnalyse) -> None:
        if not callable(getattr(fournisseur, "analyser", None)):
            raise TypeError("Le fournisseur doit exposer une méthode analyser(payload).")
        self._fournisseur = fournisseur

    def analyser(self, dossier: DossierAnalyseEntree) -> ResultatAnalyse:
        if not isinstance(dossier, DossierAnalyseEntree):
            raise TypeError("Un objet DossierAnalyseEntree est attendu.")
        payload = dossier_vers_payload(dossier)
        reponse = self._fournisseur.analyser(payload)
        if not isinstance(reponse, Mapping):
            raise ValueError("Le fournisseur IA doit retourner un objet JSON structuré.")
        # Contrôle du schéma, de la version, de l'identifiant et de chaque preuve.
        return resultat_depuis_payload(reponse, dossier)
