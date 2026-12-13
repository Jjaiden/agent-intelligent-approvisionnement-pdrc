"""Adaptation des résultats documentaires et métier vers le contrat IA PDRC.

Cette couche ne contacte aucun modèle. Elle transforme les résultats déjà
produits par extraction.py, analyse_dprf.py et controle_dprf.py en données
structurées et minimisées pour le futur service d'analyse.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from approvisionnement.analyse_dprf import AnalyseDPRF, LigneDPRF
from approvisionnement.controle_dprf import (
    GraviteControle,
    ResultatControleDPRF,
)
from approvisionnement.extraction import ResultatExtraction

from .contrats import (
    ControlePython,
    DocumentAnalyse,
    DossierAnalyseEntree,
    EtatExtraction,
    LigneDPRFAnalyse,
    StatutControlePython,
)

# Budgets de départ volontairement prudents, ajustables après le choix du modèle.
# Ils limitent la taille du contexte envoyé à l'IA ; ce ne sont pas des limites en tokens.
LIMITE_CARACTERES_TOTAL_IA = 60_000
LIMITE_CARACTERES_PAR_DOCUMENT_IA = 20_000


@dataclass(frozen=True, slots=True)
class DocumentPipeline:
    """Document préparé par le pipeline existant.

    ``resultat_extraction`` peut être un ResultatExtraction, un message d'erreur
    renvoyé par l'interface actuelle, ou None si la lecture n'a pas été lancée.
    L'identifiant doit rester stable pendant toute la durée de vie du dossier.
    """

    id_document: str
    nom_fichier: str
    type_document: str
    resultat_extraction: ResultatExtraction | str | None

    def __post_init__(self) -> None:
        for nom in ("id_document", "nom_fichier", "type_document"):
            valeur = getattr(self, nom)
            if not isinstance(valeur, str) or not valeur.strip():
                raise ValueError(f"'{nom}' doit être un texte non vide.")
            object.__setattr__(self, nom, valeur.strip())
        if self.resultat_extraction is not None and not isinstance(
            self.resultat_extraction, (ResultatExtraction, str)
        ):
            raise TypeError(
                "'resultat_extraction' doit être ResultatExtraction, un message d'erreur ou None."
            )


def _pages_extraites(texte: str) -> tuple[int, ...]:
    """Récupère les marqueurs [Page N] ajoutés par l'extracteur PDF."""
    pages = re.findall(r"(?m)^\s*\[Page\s+(\d+)\]\s*$", texte)
    return tuple(dict.fromkeys(int(page) for page in pages if int(page) > 0))


def _document_vers_contrat(source: DocumentPipeline) -> DocumentAnalyse:
    resultat = source.resultat_extraction
    if isinstance(resultat, str):
        return DocumentAnalyse(
            id_document=source.id_document,
            nom_fichier=source.nom_fichier,
            type_document=source.type_document,
            texte_extrait="",
            etat_extraction=EtatExtraction.ILLISIBLE,
            limites_extraction=(f"Échec de lecture : {resultat.strip() or 'erreur non précisée'}",),
        )

    if resultat is None:
        return DocumentAnalyse(
            id_document=source.id_document,
            nom_fichier=source.nom_fichier,
            type_document=source.type_document,
            texte_extrait="",
            etat_extraction=EtatExtraction.ILLISIBLE,
            limites_extraction=("La lecture du document n'a pas encore été effectuée.",),
        )

    texte = resultat.texte
    limites: list[str] = []
    if resultat.avertissement:
        limites.append(resultat.avertissement)
    if resultat.tronque:
        limites.append("Le texte extrait a été tronqué par la limite de taille de l'extracteur.")

    if not texte.strip():
        if not limites:
            limites.append("Aucun texte exploitable n'a été extrait du document.")
        etat = EtatExtraction.ILLISIBLE
    elif limites:
        etat = EtatExtraction.PARTIELLE
    else:
        etat = EtatExtraction.COMPLETE

    return DocumentAnalyse(
        id_document=source.id_document,
        nom_fichier=resultat.nom_document or source.nom_fichier,
        type_document=source.type_document,
        texte_extrait=texte,
        etat_extraction=etat,
        pages_extraites=_pages_extraites(texte),
        limites_extraction=tuple(limites),
    )


def _lignes_dprf_vers_contrat(analyse: AnalyseDPRF) -> tuple[LigneDPRFAnalyse, ...]:
    """Convertit les lignes valides sans transmettre de données de prix/montant.

    Les numéros transmis sont des numéros d'ordre propres au payload IA (1..N).
    Le numéro source du DPRF est conservé dans le texte descriptif construit
    séparément, afin de rendre les preuves compréhensibles.
    """
    resultat: list[LigneDPRFAnalyse] = []
    for index, ligne in enumerate(analyse.lignes, start=1):
        quantite = ligne.quantite
        if quantite is None:
            continue
        try:
            if not quantite.is_finite() or quantite <= 0:
                continue
        except (AttributeError, TypeError, ValueError):
            continue
        designation = ligne.designation.strip() or "[Désignation absente dans le DPRF]"
        resultat.append(
            LigneDPRFAnalyse(
                numero_ligne=index,
                designation=designation,
                code_oracle=ligne.code_oracle.strip() or None,
                code_sap=ligne.code_sap.strip() or None,
                quantite=quantite,
                unite=ligne.unite.strip() or None,
            )
        )
    return tuple(resultat)


def _dprf_descriptif_sans_finances(
    analyse: AnalyseDPRF,
    id_document: str,
    nom_fichier: str,
) -> DocumentAnalyse:
    """Crée une vue descriptive du DPRF sans prix unitaires ni montants.

    La représentation permet au LLM de comparer aussi les références techniques,
    champ absent du contrat LigneDPRFAnalyse. Les preuves de lignes DPRF restent
    disponibles séparément via le contrat structuré.
    """
    blocs = [
        "Vue structurée du DPRF — données descriptives et financières extraites par Python.",
        "Les montants ci-dessous proviennent des cellules du DPRF et du recalcul Python ; ils ne sont pas une estimation de l'IA.",
    ]
    for index, ligne in enumerate(analyse.lignes, start=1):
        numero_source = str(ligne.numero).strip() or str(index)
        designation = ligne.designation.strip() or "[Désignation absente dans le DPRF]"
        reference = ligne.reference_technique.strip() or "Non renseignée"
        code_sap = ligne.code_sap.strip() or "Non renseigné"
        code_oracle = ligne.code_oracle.strip() or "Non renseigné"
        unite = ligne.unite.strip() or "Non renseignée"
        prix = format(ligne.prix_estimatif, "f") if ligne.prix_estimatif is not None else "Non détecté"
        valeur_declaree = (
            format(ligne.valeur_declaree, "f") if ligne.valeur_declaree is not None else "Non renseignée"
        )
        valeur_retenue = format(ligne.valeur_retenue, "f")
        try:
            quantite_valide = ligne.quantite is not None and ligne.quantite.is_finite()
        except AttributeError:
            quantite_valide = False
        quantite = format(ligne.quantite, "f") if quantite_valide else "Non renseignée ou non numérique"
        blocs.append(
            f"[Ligne IA {index} | N° source {numero_source}]\n"
            f"Code SAP : {code_sap}\n"
            f"Code Oracle : {code_oracle}\n"
            f"Désignation : {designation}\n"
            f"Référence technique : {reference}\n"
            f"Quantité : {quantite}\n"
            f"Unité : {unite}\n"
            f"Prix estimatif unitaire (DH) : {prix}\n"
            f"Valeur déclarée de ligne (DH) : {valeur_declaree}\n"
            f"Valeur retenue pour le calcul Python (DH) : {valeur_retenue}"
        )
    blocs.append(
        "SYNTHÈSE FINANCIÈRE PYTHON\n"
        f"Montant recalculé à partir des lignes : {format(analyse.montant_calcule, 'f')} DH\n"
        f"Montant total déclaré dans le DPRF : {format(analyse.montant_declare, 'f') if analyse.montant_declare is not None else 'Non détecté'} DH\n"
        f"Écart recalculé - déclaré : {format(analyse.ecart, 'f') if analyse.ecart is not None else 'Non calculable'} DH\n"
        f"Concordance : {'Oui' if analyse.montants_coherents is True else 'Non' if analyse.montants_coherents is False else 'Non vérifiable'}"
    )

    texte = "\n\n".join(blocs)
    return DocumentAnalyse(
        id_document=id_document,
        nom_fichier=nom_fichier,
        type_document="DPRF_STRUCTURE_DESCRIPTIVE",
        texte_extrait=texte,
        etat_extraction=EtatExtraction.COMPLETE,
        pages_extraites=(),
    )


def _statut_controle(gravite: GraviteControle) -> StatutControlePython:
    if gravite is GraviteControle.BLOQUANT:
        return StatutControlePython.BLOQUANT
    if gravite is GraviteControle.AVERTISSEMENT:
        return StatutControlePython.A_VERIFIER
    return StatutControlePython.OK


def _controles_vers_contrat(
    resultat: ResultatControleDPRF | None,
) -> tuple[ControlePython, ...]:
    if resultat is None:
        return ()
    controles: list[ControlePython] = []
    for index, anomalie in enumerate(resultat.anomalies, start=1):
        # Le suffixe garantit l'unicité exigée par DossierAnalyseEntree même si
        # plusieurs lignes produisent le même code de règle.
        code = f"{anomalie.code}__{index:03d}"
        controles.append(
            ControlePython(
                code_regle=code,
                statut=_statut_controle(anomalie.gravite),
                message=anomalie.message,
            )
        )
    return tuple(controles)


def _appliquer_budget_texte(
    documents: Sequence[DocumentAnalyse],
    limite_total: int,
    limite_par_document: int,
) -> tuple[DocumentAnalyse, ...]:
    """Limite le texte fourni au modèle et marque toute troncature.

    Le premier document (la vue DPRF descriptive lorsqu'elle existe) est
    prioritaire. Les autres documents respectent ensuite l'ordre fourni.
    """
    restant = limite_total
    resultat: list[DocumentAnalyse] = []
    for document in documents:
        texte_original = document.texte_extrait
        plafond = min(limite_par_document, restant)
        texte = texte_original[:plafond]
        tronque = len(texte_original) > len(texte)
        limites = list(document.limites_extraction)
        etat = document.etat_extraction
        if tronque:
            limites.append(
                f"Texte limité à {plafond} caractères pour maîtriser la taille du contexte IA."
            )
            if etat is not EtatExtraction.ILLISIBLE:
                etat = EtatExtraction.PARTIELLE
        resultat.append(
            DocumentAnalyse(
                id_document=document.id_document,
                nom_fichier=document.nom_fichier,
                type_document=document.type_document,
                texte_extrait=texte,
                etat_extraction=etat,
                pages_extraites=(
                    _pages_extraites(texte) if tronque else document.pages_extraites
                ),
                limites_extraction=tuple(limites),
            )
        )
        restant -= len(texte)
    return tuple(resultat)


def construire_entree_analyse(
    *,
    case_id: str,
    criticite: int,
    procedure_code: str,
    documents: Sequence[DocumentPipeline] = (),
    analyse_dprf: AnalyseDPRF | None = None,
    controle_dprf: ResultatControleDPRF | None = None,
    description_besoin: str | None = None,
    equipement: str | None = None,
    limite_caracteres_total: int = LIMITE_CARACTERES_TOTAL_IA,
    limite_caracteres_par_document: int = LIMITE_CARACTERES_PAR_DOCUMENT_IA,
) -> DossierAnalyseEntree:
    """Construit l'entrée du module IA à partir des résultats Python existants.

    La criticité 6 est refusée par le contrat IA. Quand un DPRF structuré est
    disponible, son texte brut n'est pas transmis : une vue descriptive filtrée
    est créée afin d'exclure les prix et montants tout en conservant les données
    techniques utiles.
    """
    for nom, valeur in (
        ("limite_caracteres_total", limite_caracteres_total),
        ("limite_caracteres_par_document", limite_caracteres_par_document),
    ):
        if not isinstance(valeur, int) or isinstance(valeur, bool) or valeur < 1:
            raise ValueError(f"'{nom}' doit être un entier strictement positif.")

    if analyse_dprf is not None and not isinstance(analyse_dprf, AnalyseDPRF):
        raise TypeError("'analyse_dprf' doit être une AnalyseDPRF ou None.")
    if controle_dprf is not None and not isinstance(controle_dprf, ResultatControleDPRF):
        raise TypeError("'controle_dprf' doit être un ResultatControleDPRF ou None.")

    sources = tuple(documents)
    if any(not isinstance(source, DocumentPipeline) for source in sources):
        raise TypeError("'documents' doit contenir uniquement des DocumentPipeline.")
    ids = [source.id_document for source in sources]
    if len(ids) != len(set(ids)):
        raise ValueError("Les identifiants de documents du pipeline doivent être uniques.")

    docs_contrat: list[DocumentAnalyse] = []
    sources_dprf = [source for source in sources if source.type_document.strip().upper() == "DPRF"]
    if analyse_dprf is not None and len(sources_dprf) > 1:
        raise ValueError("Un seul document de type DPRF peut être associé à une AnalyseDPRF.")
    dprf_source: DocumentPipeline | None = sources_dprf[0] if sources_dprf else None
    for source in sources:
        if source.type_document.strip().upper() == "DPRF" and analyse_dprf is not None:
            # Le DPRF sera représenté par une vue structurée sans montants.
            continue
        docs_contrat.append(_document_vers_contrat(source))

    lignes = _lignes_dprf_vers_contrat(analyse_dprf) if analyse_dprf else ()
    if analyse_dprf is not None:
        if dprf_source is None:
            ids_existants = {document.id_document for document in docs_contrat}
            id_synthetique = "DOC-DPRF-STRUCTURE"
            suffixe = 2
            while id_synthetique in ids_existants:
                id_synthetique = f"DOC-DPRF-STRUCTURE-{suffixe}"
                suffixe += 1
            dprf_source = DocumentPipeline(
                id_document=id_synthetique,
                nom_fichier=analyse_dprf.nom_document,
                type_document="DPRF",
                resultat_extraction=None,
            )
        docs_contrat.insert(
            0,
            _dprf_descriptif_sans_finances(
                analyse_dprf,
                dprf_source.id_document,
                dprf_source.nom_fichier,
            ),
        )

    docs_contrat = list(
        _appliquer_budget_texte(
            docs_contrat,
            limite_total=limite_caracteres_total,
            limite_par_document=limite_caracteres_par_document,
        )
    )

    controles = list(_controles_vers_contrat(controle_dprf))
    if analyse_dprf is not None:
        controles.append(
            ControlePython(
                code_regle="DPRF_VUE_DESCRIPTIVE_SANS_FINANCES",
                statut=StatutControlePython.OK,
                message=(
                    "Les champs descriptifs et financiers reconnus du DPRF sont transmis à l'IA à titre de contexte ; "
                    "les calculs et la décision de concordance restent exclusivement déterminés par Python."
                ),
            )
        )

    # Évite une collision éventuelle entre le code informatif ajouté et les codes
    # de contrôle existants, sans supprimer les contrôles d'origine.
    controles_uniques: list[ControlePython] = []
    codes_utilises: set[str] = set()
    for index, controle in enumerate(controles, start=1):
        code = controle.code_regle
        if code in codes_utilises:
            code = f"{code}__ADAPT_{index:03d}"
            controle = ControlePython(code, controle.statut, controle.message)
        codes_utilises.add(code)
        controles_uniques.append(controle)

    return DossierAnalyseEntree(
        case_id=case_id,
        criticite=criticite,
        procedure_code=procedure_code,
        documents=tuple(docs_contrat),
        lignes_dprf=lignes,
        controles_python=tuple(controles_uniques),
        description_besoin=description_besoin,
        equipement=equipement,
    )
