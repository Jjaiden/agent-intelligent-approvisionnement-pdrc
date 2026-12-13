"""Export du jeu d'essai en JSON séparant strictement entrée modèle et attendus."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

from approvisionnement.ia.analyse.serialisation import dossier_vers_payload
from .jeu_essai import CasEssai


def exporter_jeu_essai(cas_essai: Sequence[CasEssai], destination: str | Path) -> Path:
    """Écrit un JSON d'évaluation. Seule la clé ``entree_modele`` est envoyée au LLM."""
    chemin = Path(destination)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    contenu = {
        "version_jeu_essai": "1.0",
        "avertissement": (
            "Données entièrement fictives. Ne transmettre au modèle que la clé entree_modele ; "
            "les attendus sont réservés à l'évaluateur."
        ),
        "cas": [
            {
                "case_id": cas.case_id,
                "famille": cas.famille,
                "objectif": cas.objectif,
                "entree_modele": dossier_vers_payload(cas.entree),
                "attendus_evaluateur": {
                    "categories": [a.categorie.value for a in cas.attendus],
                    "preuves_requises": [list(a.preuves_requises) for a in cas.attendus],
                    "commentaires": [a.commentaire_evaluateur for a in cas.attendus],
                    "statut_attendu": cas.statut_attendu.value,
                    "points_de_revue": list(cas.points_de_revue),
                },
            }
            for cas in cas_essai
        ],
    }
    chemin.write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")
    return chemin
