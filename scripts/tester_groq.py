"""Premier test réel de Groq sur le premier scénario fictif du benchmark.

À lancer depuis la racine du projet après installation de requirements-ai.txt
et définition de GROQ_API_KEY dans l'environnement PowerShell.
"""
from __future__ import annotations

import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from approvisionnement.ia.analyse.fournisseur_groq import (  # noqa: E402
    ErreurFournisseurGroq,
    FournisseurGroq,
)
from approvisionnement.ia.analyse.service import ServiceAnalyseIntelligente  # noqa: E402
from approvisionnement.ia.evaluation import JEU_ESSAI  # noqa: E402


def main() -> int:
    cas = JEU_ESSAI[0]
    print(f"Test réel Groq — scénario fictif : {cas.case_id}")
    print(f"Procédure : {cas.entree.procedure_code}")

    try:
        fournisseur = FournisseurGroq()
        service = ServiceAnalyseIntelligente(fournisseur)
        debut = perf_counter()
        resultat = service.analyser(cas.entree)
        duree = perf_counter() - debut
    except (ErreurFournisseurGroq, ValueError, TypeError) as exc:
        print(f"ÉCHEC : {exc}")
        return 1

    print("\nCONNEXION ET VALIDATION DU CONTRAT : RÉUSSIES")
    print(f"Modèle : {fournisseur.model}")
    print(f"Dossier : {resultat.case_id}")
    print(f"Statut : {resultat.statut.value}")
    print(f"Nombre de constats : {len(resultat.constats)}")
    print(f"Durée de l'appel : {duree:.1f} secondes")
    print(f"Résumé : {resultat.resume}")

    for index, constat in enumerate(resultat.constats, start=1):
        print(f"\nConstat {index} — {constat.categorie.value} / {constat.niveau_attention.value}")
        print(f"Titre : {constat.titre}")
        print(f"Description : {constat.description}")
        print(f"Recommandation : {constat.recommandation}")
        for preuve in constat.preuves:
            print(
                "Preuve : "
                f"{preuve.type_source.value} | {preuve.id_source} | "
                f"page={preuve.page} | ligne={preuve.numero_ligne} | {preuve.extrait}"
            )

    print("\nIMPORTANT : il s'agit d'un test technique sur un cas fictif, pas de la validation finale du modèle.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
