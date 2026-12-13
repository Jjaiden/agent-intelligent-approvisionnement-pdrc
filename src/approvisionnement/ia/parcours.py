"""Pont entre les pièces importées dans le parcours dossier et l'analyse IA 1."""
from __future__ import annotations

from typing import Any, Mapping

from approvisionnement.documents import FichierImporte
from approvisionnement.extraction import ResultatExtraction
from approvisionnement.analyse_dprf import AnalyseDPRF
from approvisionnement.controle_dprf import ResultatControleDPRF
from .analyse.pipeline import DocumentPipeline, construire_entree_analyse
from .analyse.service import ServiceAnalyseIntelligente
from .analyse.fournisseur_groq import FournisseurGroq, PROMPT_VERSION
from .analyse.contrats import ResultatAnalyse


def type_document_depuis_libelle(libelle: str, nom_fichier: str) -> str:
    texte = f"{libelle} {nom_fichier}".casefold()
    if "dprf" in texte or "canevas" in texte:
        return "DPRF"
    if "confirmation" in texte or "accord-cadre" in texte or "accord cadre" in texte:
        return "LETTRE_ACC"
    if "consultation" in texte:
        return "LETTRE_CONSULTATION"
    if "gré à gré" in texte or "gre a gre" in texte or "gre_a_gre" in texte:
        return "LETTRE_GRE_A_GRE"
    if "devis" in texte or "quotation" in texte:
        return "DEVIS"
    if "avenant" in texte:
        return "LETTRE_AVENANT"
    return "AUTRE"


def resultat_vers_dict(resultat: ResultatAnalyse) -> dict[str, Any]:
    return {
        "case_id": resultat.case_id,
        "statut": resultat.statut.value,
        "resume": resultat.resume,
        "constats": [
            {
                "categorie": c.categorie.value,
                "niveau_attention": c.niveau_attention.value,
                "titre": c.titre,
                "description": c.description,
                "recommandation": c.recommandation,
                "preuves": [
                    {
                        "type_source": p.type_source.value,
                        "id_source": p.id_source,
                        "extrait": p.extrait,
                        "page": p.page,
                        "numero_ligne": p.numero_ligne,
                    }
                    for p in c.preuves
                ],
            }
            for c in resultat.constats
        ],
        "limites": list(resultat.limites),
        "revue_humaine_requise": True,
    }


def analyser_pieces_du_parcours(
    *, case_id: str, criticite: int, procedure_code: str,
    documents: Mapping[str, FichierImporte],
    extractions: Mapping[str, ResultatExtraction | str],
    analyse_dprf: AnalyseDPRF | None,
    controle_dprf: ResultatControleDPRF | None,
    store: Any,
    description_besoin: str | None = None,
    equipement: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Analyse le même jeu de pièces que celui utilisé par le calcul Python.

    Les montants et les contrôles ne sont pas transmis comme tâches à résoudre
    par le modèle : les résultats Python lui sont simplement communiqués.
    """
    pipeline_docs: list[DocumentPipeline] = []
    for index, (libelle, fichier) in enumerate(documents.items(), start=1):
        extraction = extractions.get(libelle)
        if isinstance(extraction, str) or extraction is None:
            continue
        pipeline_docs.append(DocumentPipeline(
            id_document=f"DOC-{index:03d}",
            nom_fichier=fichier.nom,
            type_document=type_document_depuis_libelle(libelle, fichier.nom),
            resultat_extraction=extraction,
        ))
    if not pipeline_docs:
        raise ValueError("Aucun contenu documentaire exploitable n'est disponible pour l'analyse IA.")
    entree = construire_entree_analyse(
        case_id=case_id,
        criticite=criticite,
        procedure_code=procedure_code,
        documents=pipeline_docs,
        analyse_dprf=analyse_dprf,
        controle_dprf=controle_dprf,
        description_besoin=description_besoin,
        equipement=equipement,
    )
    fournisseur = FournisseurGroq()
    resultat = ServiceAnalyseIntelligente(fournisseur).analyser(entree)
    data = resultat_vers_dict(resultat)
    store.save_ai_analysis(
        case_id=case_id, fournisseur="GroqCloud", modele=fournisseur.model,
        prompt_version=PROMPT_VERSION, resultat=data,
    )
    store.add_event(case_id, "ANALYSE_IA_EFFECTUEE", {
        "fournisseur": "GroqCloud", "modele": fournisseur.model,
        "prompt_version": PROMPT_VERSION, "statut": resultat.statut.value,
        "nombre_constats": len(resultat.constats),
        "documents": [d.nom_fichier for d in pipeline_docs],
    }, actor="workflow PDRC")
    return data, fournisseur.model
