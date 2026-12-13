"""Interface de gestion des demandes d'approvisionnement PDRC."""
from __future__ import annotations

import sys
import os
import mimetypes
import hashlib
import re
from pathlib import Path
from typing import Any

# Permet d'importer le package local sans installation en mode editable.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import streamlit as st

from approvisionnement.models import DossierApprovisionnement, EtatDossier, PreparationCession
from approvisionnement.documents import (FichierImporte, preparer_fichier_importe, sauvegarder_fichiers_dossier, charger_fichiers_dossier)
from approvisionnement.extraction import (
    FormatDocumentNonPrisEnCharge,
    ResultatExtraction,
    extraire_texte_document,
)
from approvisionnement.analyse_dprf import AnalyseDPRF, analyser_dprf_excel
from approvisionnement.controle_dprf import controler_conformite_dprf
from approvisionnement.procedures import FamilleWorkflow
from approvisionnement.persistance import obtenir_store
from approvisionnement.identifiants import reference_dossier
from approvisionnement.restauration import restaurer_dossier
from approvisionnement.mines import MINE_PRINCIPALE, MINES, mines_sources, obtenir_mine
from approvisionnement.cession import generer_courriel_cession
from approvisionnement.contacts_validation import resoudre_contact_hierarchique, resoudre_contact_mine_source
from approvisionnement.workflow_courriels import preparer_courriel_validation, envoyer_courriel_validation
from approvisionnement.workflow_reponses import (
    synchroniser_et_traiter_reponses, reanalyser_reponses_enregistrees,
)
from approvisionnement.validation import NiveauValidation
from approvisionnement.integrations.messagerie import (
    ConfigurationSMTP, ConfigurationIMAP, construire_email, envoyer_email,
    synchroniser_reponses_imap,
)
from approvisionnement.ia.assistants_ia import (
    rediger_courriel_avec_ia, classer_reponse_cession_avec_ia,
    classer_reponse_validation_avec_ia, extraire_reponse_recente,
)
from approvisionnement.ia.parcours import analyser_pieces_du_parcours
from approvisionnement.workflow import (
    controler_avenant_dossier,
    demarrer_dossier,
    enregistrer_documents,
    enregistrer_montant_et_orienter,
    enregistrer_reponse_cession,
    marquer_cession_envoyee,
    preparer_parcours_cession,
    rechoisir_procedure,
    marquer_validation_envoyee,
    enregistrer_reponse_validation,
    reprendre_validation_apres_complement,
)


# -----------------------------------------------------------------------------
# Sécurisation de l'affichage des résultats de l'analyse IA
# -----------------------------------------------------------------------------
def _valeur_enum(valeur: object) -> str:
    """Récupère la valeur d'un enum ou convertit une valeur simple en texte."""
    return str(getattr(valeur, "value", valeur) or "").strip()


def _texte_analyse_interface(valeur: object) -> str:
    """Nettoie les textes IA avant affichage sans altérer les preuves documentaires."""
    if not isinstance(valeur, str):
        return ""

    texte = valeur.strip()
    if not texte:
        return ""

    # Remplacements de formulations composées AVANT les mots isolés.
    # Cela évite notamment "contrôle contrôle automatique" lorsque l'IA
    # écrit "contrôle Python".
    remplacements = [
        (r"\bcontrôle\s+contrôle\s+automatique\b", "vérification"),
        (r"\bcontrôle\s+Python\b", "vérification"),
        (r"\bmodule\s+contrôle\s+automatique\b", "vérification"),
        (r"\bmodule\s+Python\b", "vérification"),
        (r"\bcontrôle\s+automatique\b", "vérification"),
        (r"\bVERIFICATION_REQUISE\b", "Vérification nécessaire"),
        (r"\bA_SURVEILLER\b", "Point à surveiller"),
        (r"\bANALYSE_COMPLETE\b", "Analyse terminée"),
        (r"\bANALYSE_PARTIELLE\b", "Analyse partielle"),
        (r"\bNON_CONCLUANTE\b", "Analyse non concluante"),
        (r"\bCONTROLE_PYTHON\b", "Vérification"),
        (r"\bDPRF_VUE_DESCRIPTIVE_SANS_FINANCES\b", "Données descriptives du DPRF"),
        (r"\bbackend\b", "traitement interne"),
        (r"\bfrontend\b", "interface"),
        (r"\bPython\b", "traitement interne"),
        (r"\bGroq\b", "service d'analyse"),
        (r"\bOpenAI\b", "service d'analyse"),
        (r"\bLLM\b", "service d'analyse"),
        (r"\bAPI\b", "service externe"),
        (r"\bJSON\b", "format de données"),
        (r"\bSQLite\b", "stockage interne"),
        (r"\bStreamlit\b", "interface"),
        (r"\bprompt\b", "consignes d'analyse"),
        (r"\bpipeline\b", "processus de traitement"),
        (r"\bsérialisation\b", "structuration des résultats"),
    ]

    for motif, remplacement in remplacements:
        texte = re.sub(motif, remplacement, texte, flags=re.IGNORECASE)

    # Masque les identifiants internes et les références de code.
    texte = re.sub(
        r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+){2,}\b",
        "référence interne",
        texte,
    )
    texte = re.sub(r"\b(?:src|pages|data)/[\w./-]+", "référence interne", texte, flags=re.IGNORECASE)
    texte = re.sub(r"\b[a-zA-Z_][\w]*\(\)", "traitement interne", texte)

    return texte.strip()


def _adapter_constat_ia_pour_interface(
    titre: str,
    description: str,
    recommandation: str,
) -> tuple[str, str, str]:
    """Reformule les constats IA sur le taux d'avenant en langage métier.

    L'analyse documentaire intervient avant la saisie du montant initial de
    la commande. Elle ne doit donc pas prétendre qu'un composant interne
    manque ou qu'un calcul métier n'existe pas. Le calcul du taux est réalisé
    ensuite dans l'étape dédiée du parcours.
    """
    contenu = " ".join((titre, description, recommandation))
    mention_taux_avenant = bool(
        re.search(r"taux.{0,35}avenant|avenant.{0,35}taux", contenu, flags=re.IGNORECASE)
    )
    mention_technique = bool(
        re.search(
            r"Python|vérification|contrôle\s+automatique|module|composant|moteur|calcul.{0,30}contrôle|contrôle.{0,30}calcul",
            contenu,
            flags=re.IGNORECASE,
        )
    )

    if mention_taux_avenant and mention_technique:
        taux = re.search(r"\b\d+(?:[,.]\d+)?\s*%", contenu)
        taux_mentionne = f" ({taux.group(0)})" if taux else ""
        return (
            "Vérification du taux de l’avenant",
            (
                f"L’analyse documentaire mentionne un taux{taux_mentionne}. "
                "Ce taux doit être confirmé à partir du montant de l’avenant "
                "et du montant global de la commande initiale."
            ),
            (
                "À l’étape « Contrôle du seuil de l’avenant », renseigner le "
                "montant global de la commande initiale. Le parcours calcule "
                "alors le taux et indique si le seuil applicable est respecté."
            ),
        )

    return titre, description, recommandation


def _libelle_niveau_attention(niveau: object) -> str:
    """Convertit le niveau interne en libellé compréhensible."""
    niveaux = {
        "INFORMATION": "Information",
        "A_SURVEILLER": "Point à surveiller",
        "VERIFICATION_REQUISE": "Vérification nécessaire",
    }
    return niveaux.get(_valeur_enum(niveau), "Point à examiner")


def _libelle_type_preuve(type_source: object) -> str:
    """Convertit le type de preuve interne en libellé utilisateur."""
    types = {
        "DOCUMENT": "Document justificatif",
        "CONTROLE_PYTHON": "Élément de vérification",
        "LIGNE_DPRF": "Ligne du DPRF",
    }
    return types.get(_valeur_enum(type_source), "Élément justificatif")


# -----------------------------------------------------------------------------
# Configuration générale et charte graphique
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Assistant Approvisionnement PDRC",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(f"""
<style>

/* Ton CSS existant reste ici */

/* Barre supérieure Streamlit */
[data-testid="stHeader"] {{
    background: transparent !important;
    box-shadow: none !important;
    border: none !important;
}}

[data-testid="stToolbar"] {{
    background: transparent !important;
}}

</style>
""", unsafe_allow_html=True)

st.markdown(
    """
    <style>
      :root {
        --pdr-text: #404040;
        --pdr-grey: #BFBFBF;
        --pdr-blue: #153D63;
        --pdr-white: #FFFFFF;
        --pdr-light: #F5F5F5;
        --pdr-blue-hover: #1B4A76;
      }

      html, body, [data-testid="stApp"],
      [data-testid="stAppViewContainer"],
      [data-testid="stMarkdownContainer"],
      [data-testid="stText"], p, li, label, input, textarea, select, option,
      [data-testid="stWidgetLabel"], [data-testid="stCaptionContainer"],
      [data-testid="stMetricValue"], [data-testid="stMetricLabel"] {
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 10pt !important;
        color: var(--pdr-text);
      }

      h1, h2, h3, [data-testid="stHeading"],
      [data-testid="stSidebar"] h1,
      [data-testid="stSidebar"] h2,
      [data-testid="stSidebar"] h3 {
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 12pt !important;
        line-height: 1.3 !important;
        font-weight: 600 !important;
        color: var(--pdr-text) !important;
      }

      [data-testid="stAppViewContainer"] { background: var(--pdr-white); }
      .block-container {
        max-width: 1180px;
        padding-top: 2rem;
        padding-bottom: 3rem;
      }

      [data-testid="stSidebar"] {
        background: var(--pdr-light);
        border-right: 1px solid var(--pdr-grey);
      }
      [data-testid="stSidebar"] p,
      [data-testid="stSidebar"] label,
      [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
      [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 10pt !important;
        color: var(--pdr-text) !important;
      }

      .pdr-hero {
        background: linear-gradient(115deg, #153D63 0%, #1B4A76 100%);
        border-radius: 10px;
        padding: 1.35rem 1.6rem;
        margin: 0 0 1.5rem 0;
        box-shadow: 0 5px 18px rgba(21, 61, 99, 0.12);
      }
      .pdr-hero-kicker {
        color: #BFBFBF !important;
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 10pt !important;
        letter-spacing: .04em;
        margin-bottom: .35rem;
      }
      .pdr-hero-title {
        color: #FFFFFF !important;
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 12pt !important;
        font-weight: 700;
        margin: 0;
      }
      .pdr-hero-subtitle {
        color: #BFBFBF !important;
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 10pt !important;
        margin-top: .45rem;
      }

      [data-testid="stMetric"] {
        background: var(--pdr-white);
        border: 1px solid #D5D5D5;
        border-top: 3px solid var(--pdr-blue);
        border-radius: 8px;
        padding: 12px 14px;
        box-shadow: 0 2px 8px rgba(64, 64, 64, .04);
      }
      [data-testid="stMetricLabel"] { color: #666666 !important; }
      [data-testid="stMetricValue"] {
        color: var(--pdr-blue) !important;
        font-weight: 600 !important;
      }

      [data-testid="stTextInput"] input,
      [data-testid="stNumberInput"] input,
      [data-testid="stTextArea"] textarea,
      [data-testid="stSelectbox"] [data-baseweb="select"] > div {
        border-color: var(--pdr-grey) !important;
        color: var(--pdr-text) !important;
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 10pt !important;
        border-radius: 6px !important;
      }
      [data-testid="stFileUploaderDropzone"] {
        border: 1px dashed #AEBBC7 !important;
        background: #FAFBFC !important;
        border-radius: 8px !important;
      }
      [data-testid="stForm"] {
        border: 1px solid #D5D5D5 !important;
        border-radius: 9px !important;
        padding: 1.15rem !important;
        background: #FFFFFF;
        box-shadow: 0 3px 12px rgba(64, 64, 64, .035);
      }

      button[kind="primary"],
      [data-testid="stBaseButton-primary"],
      [data-testid="stFormSubmitButton"] button {
        background: var(--pdr-blue) !important;
        border: 1px solid var(--pdr-blue) !important;
        color: var(--pdr-grey) !important;
        border-radius: 6px !important;
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 10pt !important;
        font-weight: 600 !important;
        min-height: 2.55rem;
        transition: background .15s ease, transform .15s ease;
      }
      button[kind="primary"] *,
      [data-testid="stBaseButton-primary"] *,
      [data-testid="stFormSubmitButton"] button * {
        color: var(--pdr-grey) !important;
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 10pt !important;
      }
      button[kind="primary"]:hover,
      [data-testid="stBaseButton-primary"]:hover,
      [data-testid="stFormSubmitButton"] button:hover {
        background: var(--pdr-blue-hover) !important;
        border-color: var(--pdr-blue-hover) !important;
        transform: translateY(-1px);
      }
      button[kind="secondary"],
      [data-testid="stBaseButton-secondary"] {
        background: #FFFFFF !important;
        border: 1px solid var(--pdr-grey) !important;
        color: var(--pdr-text) !important;
        border-radius: 6px !important;
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        font-size: 10pt !important;
      }
      button[kind="secondary"] *,
      [data-testid="stBaseButton-secondary"] * {
        color: var(--pdr-text) !important;
        font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
      }

      /* Préserver la police native des pictogrammes Streamlit. */
      .material-symbols-rounded, .material-symbols-outlined, .material-icons,
      [data-testid="stIconMaterial"],
      [data-testid="stSidebarCollapseButton"] span,
      [data-testid="stSidebarExpandButton"] span {
        font-family: "Material Symbols Rounded", "Material Icons", sans-serif !important;
        font-weight: normal !important;
        font-style: normal !important;
        font-size: 24px !important;
        line-height: 1 !important;
        letter-spacing: normal !important;
        text-transform: none !important;
        white-space: nowrap !important;
        direction: ltr !important;
        font-feature-settings: "liga" !important;
        -webkit-font-feature-settings: "liga" !important;
        -webkit-font-smoothing: antialiased;
      }
      button .material-symbols-rounded,
      button .material-symbols-outlined,
      button .material-icons,
      button [data-testid="stIconMaterial"] {
        font-family: "Material Symbols Rounded", "Material Icons", sans-serif !important;
        font-size: 20px !important;
        font-feature-settings: "liga" !important;
        -webkit-font-feature-settings: "liga" !important;
      }

      [data-testid="stAlert"] {
        background: #FFFFFF !important;
        border: 1px solid #D5D5D5 !important;
        border-left: 3px solid var(--pdr-blue) !important;
        border-radius: 7px !important;
        color: var(--pdr-text) !important;
      }
      [data-testid="stAlert"] * { color: var(--pdr-text) !important; }
      [data-testid="stProgress"] > div > div > div > div {
        background: var(--pdr-blue) !important;
      }
      hr { border-color: #D5D5D5 !important; }
      a { color: var(--pdr-blue) !important; }

      [data-testid="stSidebar"] [data-testid="stButton"] button {
        width: 100%;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------------------------------------------------------
# État de session Streamlit
# -----------------------------------------------------------------------------
def _initialiser_session() -> None:
    valeurs_par_defaut = {
        "dossier": None,
        "preparation_cession": None,
        "revision_procedure": 0,
        "documents_importes": {},
        "extractions_documents": {},
        "analyses_dprf": {},
        "documents_complementaires": {},
        # La position de navigation est indépendante du statut métier.
        "etapes_par_dossier": {},
        "etats_connus_par_dossier": {},
    }
    for cle, valeur in valeurs_par_defaut.items():
        if cle not in st.session_state:
            st.session_state[cle] = valeur


def _etape_recommandee(dossier: DossierApprovisionnement) -> int:
    """Retourne l'étape naturelle à afficher après une transition métier."""
    if dossier.procedure.famille_workflow is FamilleWorkflow.CESSION:
        if dossier.etat is EtatDossier.CESSION_A_COLLECTER:
            return 1
        if dossier.etat is EtatDossier.CESSION_PRETE_A_ENVOYER:
            return 2
        return 3

    if dossier.etat is EtatDossier.EN_ATTENTE_DOCUMENTS:
        return 1
    if dossier.etat is EtatDossier.DOCUMENTS_COMPLETS:
        return 2
    if dossier.etat in {EtatDossier.EN_ATTENTE_MONTANT, EtatDossier.RETOUR_CHOIX_PROCEDURE}:
        return 3
    return 4


def _etapes_disponibles(dossier: DossierApprovisionnement) -> list[str]:
    if dossier.procedure.famille_workflow is FamilleWorkflow.CESSION:
        return [
            "Collecte des informations",
            "Préparation et transmission",
            "Suivi de la réponse",
        ]
    return [
        "Constitution du dossier",
        "Lecture et contrôles documentaires",
        "Contrôle financier et orientation",
        "Validation hiérarchique",
    ]


def _nombre_etapes_atteintes(dossier: DossierApprovisionnement) -> int:
    """Empêche d'ouvrir une étape qui n'a pas encore été atteinte."""
    if dossier.procedure.famille_workflow is FamilleWorkflow.CESSION:
        if dossier.etat is EtatDossier.CESSION_A_COLLECTER:
            return 1
        if dossier.etat is EtatDossier.CESSION_PRETE_A_ENVOYER:
            return 2
        return 3

    if dossier.etat is EtatDossier.EN_ATTENTE_DOCUMENTS:
        return 1
    if dossier.etat in {
        EtatDossier.DOCUMENTS_COMPLETS,
        EtatDossier.EN_ATTENTE_MONTANT,
        EtatDossier.RETOUR_CHOIX_PROCEDURE,
    }:
        return 3
    return 4


def _initialiser_navigation_dossier(dossier: DossierApprovisionnement) -> None:
    """Restaure la position courante sans toucher aux données du dossier."""
    identifiant = dossier.identifiant
    etats_connus = st.session_state.etats_connus_par_dossier
    etapes = st.session_state.etapes_par_dossier
    etat_courant = dossier.etat.value
    if identifiant not in etapes or etats_connus.get(identifiant) != etat_courant:
        etapes[identifiant] = _etape_recommandee(dossier)
    etats_connus[identifiant] = etat_courant


def _afficher_navigation_etapes(dossier: DossierApprovisionnement, emplacement: str = "haut") -> None:
    """Affiche les boutons de navigation sans modifier le statut métier."""
    _initialiser_navigation_dossier(dossier)
    identifiant = dossier.identifiant
    etapes = _etapes_disponibles(dossier)
    maximum = _nombre_etapes_atteintes(dossier)
    position = int(st.session_state.etapes_par_dossier.get(identifiant, 1))
    position = max(1, min(position, maximum, len(etapes)))
    st.session_state.etapes_par_dossier[identifiant] = position

    precedent, centre, suivant = st.columns([1.25, 2.5, 1.25])
    with precedent:
        if st.button(
            "← Étape précédente", key=f"nav_precedente_{emplacement}_{identifiant}",
            disabled=position <= 1, use_container_width=True,
        ):
            st.session_state.etapes_par_dossier[identifiant] = position - 1
            st.rerun()
    with centre:
        st.markdown(
            f"<div style='text-align:center;padding:.35rem 0;color:#153D63;'>"
            f"<strong>Étape {position} sur {len(etapes)} · {etapes[position - 1]}</strong>"
            f"</div>",
            unsafe_allow_html=True,
        )
    with suivant:
        if st.button(
            "Étape suivante →", key=f"nav_suivante_{emplacement}_{identifiant}",
            disabled=position >= maximum, type="primary", use_container_width=True,
        ):
            st.session_state.etapes_par_dossier[identifiant] = position + 1
            st.rerun()

    if position >= maximum and maximum < len(etapes):
        st.caption("L'étape suivante sera disponible dès que les éléments requis de cette étape auront été enregistrés.")


def _reinitialiser_dossier() -> None:
    dossier_actuel = st.session_state.get("dossier")
    if dossier_actuel is not None:
        st.session_state.documents_importes.pop(dossier_actuel.identifiant, None)
        st.session_state.extractions_documents.pop(dossier_actuel.identifiant, None)
        st.session_state.analyses_dprf.pop(dossier_actuel.identifiant, None)
        st.session_state.get("documents_complementaires", {}).pop(dossier_actuel.identifiant, None)
    st.session_state.dossier = None
    st.session_state.preparation_cession = None
    st.session_state.revision_procedure = 0


def _enregistrer_dossier(dossier: DossierApprovisionnement) -> None:
    """Met à jour la session et journalise le résumé du dossier dans SQLite."""
    etats_connus = st.session_state.etats_connus_par_dossier
    etat_precedent = etats_connus.get(dossier.identifiant)
    st.session_state.dossier = dossier
    if etat_precedent != dossier.etat.value:
        st.session_state.etapes_par_dossier[dossier.identifiant] = _etape_recommandee(dossier)
    etats_connus[dossier.identifiant] = dossier.etat.value
    demande = dossier.demande_cession
    docs_primary = st.session_state.get("documents_importes", {}).get(dossier.identifiant, {})
    docs_extra = st.session_state.get("documents_complementaires", {}).get(dossier.identifiant, {})
    try:
        documents_meta = sauvegarder_fichiers_dossier(dossier.identifiant, docs_primary) if docs_primary else []
        documents_complementaires_meta = sauvegarder_fichiers_dossier(dossier.identifiant, docs_extra) if docs_extra else []
    except Exception as exc:
        st.warning(f"Les métadonnées du dossier ont été sauvegardées, mais une pièce locale n'a pas pu être archivée : {exc}")
        documents_meta = []
        documents_complementaires_meta = []
    payload = {
        "documents_fournis": list(dossier.documents_fournis),
        "documents_meta": documents_meta,
        "documents_complementaires_meta": documents_complementaires_meta,
        "resultat_avenant": ({
            "montant_initial": str(dossier.resultat_avenant.montant_initial),
            "montant_avenant": str(dossier.resultat_avenant.montant_avenant),
            "taux_pourcentage": str(dossier.resultat_avenant.taux_pourcentage),
            "est_eligible": dossier.resultat_avenant.est_eligible,
        } if dossier.resultat_avenant else None),
        "documents_manquants": list(dossier.documents_manquants),
        "montant_global": str(dossier.montant_global) if dossier.montant_global is not None else None,
        "orientation": dossier.orientation.libelle_responsable if dossier.orientation else None,
        "mine_source": demande.mine_source if demande else None,
        "demande_cession": ({
            "description": demande.description, "code_oracle": demande.code_oracle,
            "code_sap": demande.code_sap, "quantite_demandee": demande.quantite_demandee,
            "quantite_en_stock": demande.quantite_en_stock, "mine_source": demande.mine_source,
            "etat": demande.etat.value,
            "reponse": ({"confirmation_positive": demande.reponse.confirmation_positive,
                         "repondant": demande.reponse.repondant, "fonction": demande.reponse.fonction,
                         "commentaire": demande.reponse.commentaire} if demande.reponse else None),
        } if demande else None),
        "mine_principale": "Sidi Chennane",
    }
    try:
        obtenir_store().save_case(
            case_id=dossier.identifiant, mine_code=MINE_PRINCIPALE, mine_name="Sidi Chennane",
            criticite=dossier.criticite, procedure_code=dossier.procedure.code.value,
            statut=dossier.etat.value,
            montant_global=str(dossier.montant_global) if dossier.montant_global is not None else None,
            payload=payload,
        )
    except Exception as exc:
        # Une indisponibilité de la base ne doit pas faire perdre le dossier en session.
        st.warning(f"Sauvegarde locale indisponible ; le dossier reste dans la session : {exc}")


# -----------------------------------------------------------------------------
# Présentation générale
# -----------------------------------------------------------------------------
def _afficher_entete() -> None:
    st.markdown(
        """
        <div class="pdr-hero">
          <div class="pdr-hero-kicker">BUREAU DES MÉTHODES · MINE DE SIDI CHENNANE</div>
          <div class="pdr-hero-title">Assistant intelligent d'approvisionnement PDRC</div>
          <div class="pdr-hero-subtitle">Gestion et suivi des demandes de pièces de rechange et fournitures</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _pourcentage_progression(dossier: DossierApprovisionnement) -> int:
    progression = {
        EtatDossier.EN_ATTENTE_DOCUMENTS: 20,
        EtatDossier.DOCUMENTS_COMPLETS: 45,
        EtatDossier.EN_ATTENTE_MONTANT: 65,
        EtatDossier.RETOUR_CHOIX_PROCEDURE: 25,
        EtatDossier.ORIENTE_VALIDATION: 100,
        EtatDossier.CESSION_A_COLLECTER: 20,
        EtatDossier.CESSION_PRETE_A_ENVOYER: 45,
        EtatDossier.CESSION_EN_ATTENTE_REPONSE: 75,
        EtatDossier.CESSION_VALIDEE: 100,
        EtatDossier.CESSION_REFUSEE: 100,
    }
    return progression.get(dossier.etat, 0)


def _afficher_resume(dossier: DossierApprovisionnement) -> None:
    col1, col2, col3 = st.columns(3)
    col1.metric("Identifiant du dossier", dossier.identifiant[:12])
    col2.metric("Degré de criticité", dossier.criticite)
    col3.metric("État du dossier", dossier.etat.value.replace("_", " "))
    if dossier.etat is EtatDossier.DOCUMENTS_COMPLETS:
        st.caption(
            "Les pièces requises ont été déposées. Leur conformité et les champs obligatoires "
            "du DPRF restent soumis aux contrôles documentaires ci-dessous."
        )

    st.progress(_pourcentage_progression(dossier) / 100, text="Progression indicative du parcours")

    # La procédure est révélée seulement après que le préparateur a confirmé son degré.
    st.subheader(dossier.procedure.nom)
    st.write(dossier.procedure.description)


# -----------------------------------------------------------------------------
# Démarrage : le préparateur ne voit que les degrés 1 à 6.
# -----------------------------------------------------------------------------
def _afficher_demarrage() -> None:
    st.subheader("Créer une nouvelle demande")
    st.caption("Renseignez le degré de criticité indiqué pour la demande.")
    dossiers_existants = obtenir_store().list_cases(limit=300)
    if dossiers_existants:
        with st.expander("Reprendre un dossier déjà enregistré", expanded=False):
            choix = st.selectbox("Dossier à reprendre", dossiers_existants,
                format_func=lambda c: f"{c['case_id']} · {c['mine_name']} · {c['procedure_code']} · {c['statut']}")
            if st.button("Charger ce dossier", type="secondary"):
                try:
                    dossier_restaure, preparation_restauree = restaurer_dossier(choix)
                    st.session_state.dossier = dossier_restaure
                    st.session_state.preparation_cession = preparation_restauree
                    _initialiser_navigation_dossier(dossier_restaure)
                    payload = choix.get("payload", {}) or {}
                    st.session_state.documents_importes[dossier_restaure.identifiant] = charger_fichiers_dossier(
                        dossier_restaure.identifiant, payload.get("documents_meta", []))
                    complementary_meta = list(payload.get("documents_complementaires_meta", []))
                    for event in obtenir_store().list_events(dossier_restaure.identifiant, limit=2000):
                        if event.get("event_type") == "DOCUMENT_COMPLEMENTAIRE_AJOUTE":
                            complementary_meta.extend(event.get("detail", {}).get("documents", []))
                    st.session_state.documents_complementaires[dossier_restaure.identifiant] = charger_fichiers_dossier(
                        dossier_restaure.identifiant, complementary_meta)
                    st.session_state.extractions_documents.pop(dossier_restaure.identifiant, None)
                    st.session_state.analyses_dprf.pop(dossier_restaure.identifiant, None)
                    st.session_state.revision_procedure = 0
                    st.rerun()
                except Exception as exc:
                    st.error(f"Reprise impossible : {exc}")

    with st.form("form_demarrage"):
        criticite = st.selectbox(
            "Degré de criticité",
            options=[1, 2, 3, 4, 5, 6],
            format_func=lambda valeur: f"Degré {valeur}",
        )
        confirmer = st.form_submit_button("Démarrer le parcours", type="primary")

    if confirmer:
        try:
            dossier = demarrer_dossier(criticite)
            _enregistrer_dossier(dossier)
            obtenir_store().add_event(dossier.identifiant, "DOSSIER_CREE", {"criticite": criticite, "procedure": dossier.procedure.code.value})
            st.session_state.preparation_cession = None
            st.session_state.revision_procedure = 0
            st.rerun()
        except (TypeError, ValueError) as exc:
            st.error(str(exc))


# -----------------------------------------------------------------------------
# Parcours d'achat : documents, avenant, montant et orientation.
# -----------------------------------------------------------------------------
def _afficher_recapitulatif_documents(dossier: DossierApprovisionnement) -> None:
    """Affiche les pièces effectivement importées dans le dossier courant."""
    documents = st.session_state.documents_importes.get(dossier.identifiant, {})
    if not documents:
        return
    st.markdown("**Pièces justificatives enregistrées**")
    lignes = []
    for libelle, fichier in documents.items():
        lignes.append({"Pièce justificative": libelle, **fichier.resume()})
    st.dataframe(lignes, use_container_width=True, hide_index=True)


def _invalider_analyses_documents(case_id: str) -> None:
    """Évite de conserver une extraction ou une analyse liée à une ancienne pièce."""
    st.session_state.extractions_documents.pop(case_id, None)
    st.session_state.analyses_dprf.pop(case_id, None)


def _mettre_a_jour_pieces(dossier: DossierApprovisionnement, documents: dict[str, FichierImporte]) -> DossierApprovisionnement:
    """Met à jour le dossier, les fichiers persistés et invalide les anciennes analyses."""
    libelles = tuple(lib for lib in dossier.procedure.documents_requis if lib in documents)
    dossier_maj = enregistrer_documents(dossier, libelles)
    st.session_state.documents_importes[dossier.identifiant] = documents
    _invalider_analyses_documents(dossier.identifiant)
    _enregistrer_dossier(dossier_maj)
    obtenir_store().add_event(dossier.identifiant, "GESTION_PIECES_MODIFIEE", {
        "documents_conserves": list(libelles),
        "nombre_documents": len(documents),
    })
    return dossier_maj


def _afficher_gestion_pieces(dossier: DossierApprovisionnement) -> None:
    """Permet de remplacer une pièce, de la supprimer ou de vider les pièces du dossier."""
    documents = st.session_state.documents_importes.setdefault(dossier.identifiant, {})
    if not documents:
        return
    with st.expander("Gestion des pièces justificatives · remplacer ou supprimer", expanded=False):
        st.caption("Toute modification relance les contrôles documentaires et invalide les anciennes analyses.")
        for index, (libelle, fichier) in enumerate(list(documents.items())):
            col_info, col_action = st.columns([4, 1])
            col_info.write(f"**{libelle}**  ")
            col_info.caption(f"{fichier.nom} · {fichier.taille_mo:.2f} Mo")
            if col_action.button("Supprimer", key=f"supprimer_piece_{dossier.identifiant}_{index}_{st.session_state.revision_procedure}"):
                restants = dict(documents)
                restants.pop(libelle, None)
                try:
                    _mettre_a_jour_pieces(dossier, restants)
                    st.success(f"Pièce supprimée : {libelle}")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Suppression impossible : {exc}")
        st.divider()
        libelle_remplacement = st.selectbox(
            "Pièce à remplacer", options=list(documents),
            key=f"choix_remplacement_{dossier.identifiant}_{st.session_state.revision_procedure}",
        )
        nouveau_fichier = st.file_uploader(
            "Sélectionner le nouveau fichier", type=["pdf", "xlsx", "xls", "docx"],
            key=f"remplacement_{dossier.identifiant}_{st.session_state.revision_procedure}",
        )
        if st.button("Remplacer la pièce sélectionnée", type="secondary",
                      disabled=nouveau_fichier is None,
                      key=f"valider_remplacement_{dossier.identifiant}_{st.session_state.revision_procedure}"):
            try:
                nouveau = preparer_fichier_importe(nouveau_fichier.name, nouveau_fichier.getvalue())
                remplaces = dict(documents)
                remplaces[libelle_remplacement] = nouveau
                dossier_maj = _mettre_a_jour_pieces(dossier, remplaces)
                obtenir_store().add_event(dossier.identifiant, "DOCUMENT_REMPLACE", {
                    "piece": libelle_remplacement, "ancien_fichier": documents[libelle_remplacement].nom,
                    "nouveau_fichier": nouveau.nom,
                })
                if not dossier_maj.documents_manquants:
                    with st.spinner("Nouvelle analyse du fichier corrigé en cours…"):
                        _executer_lecture_analyse_documents(dossier_maj, remplaces)
                    st.success("Fichier remplacé. Les contrôles et l'analyse ont été relancés dans le même dossier.")
                else:
                    st.success("Fichier remplacé. Importez les autres pièces manquantes pour relancer l'analyse.")
                st.rerun()
            except (TypeError, ValueError) as exc:
                st.error(f"Remplacement impossible : {exc}")
        st.divider()
        confirmation = st.checkbox(
            "Je confirme vouloir supprimer toutes les pièces de ce dossier.",
            key=f"confirmer_vidage_{dossier.identifiant}_{st.session_state.revision_procedure}",
        )
        if st.button("Réinitialiser toutes les pièces importées", type="secondary",
                      disabled=not confirmation,
                      key=f"vider_pieces_{dossier.identifiant}_{st.session_state.revision_procedure}"):
            try:
                _mettre_a_jour_pieces(dossier, {})
                obtenir_store().add_event(dossier.identifiant, "TOUTES_PIECES_SUPPRIMEES", {})
                st.success("Toutes les pièces ont été retirées. Le dossier et sa procédure sont conservés.")
                st.rerun()
            except Exception as exc:
                st.error(f"Réinitialisation impossible : {exc}")


def _afficher_documents_achat(dossier: DossierApprovisionnement) -> None:
    st.subheader("Constitution du dossier")
    st.write("Importez les pièces justificatives correspondant à la procédure sélectionnée.")
    st.caption("Formats pris en charge : PDF, Excel (XLS/XLSX) et Word (DOCX) · 20 Mo maximum par document. Les anciens fichiers Word .doc doivent être convertis en .docx.")

    documents_existants: dict[str, FichierImporte] = st.session_state.documents_importes.setdefault(
        dossier.identifiant, {}
    )
    if dossier.documents_manquants:
        st.warning("Pièces restant à fournir : " + " ; ".join(dossier.documents_manquants))

    fichiers_selectionnes: dict[str, Any] = {}
    cle_form = f"form_documents_{dossier.identifiant}_{st.session_state.revision_procedure}"
    with st.form(cle_form):
        for index, libelle_document in enumerate(dossier.procedure.documents_requis):
            fichier = st.file_uploader(
                libelle_document,
                type=["pdf", "xlsx", "xls", "docx"],
                key=f"fichier_{dossier.identifiant}_{st.session_state.revision_procedure}_{index}",
            )
            if fichier is not None:
                fichiers_selectionnes[libelle_document] = fichier
            elif libelle_document in documents_existants:
                # Le document avait déjà été importé lors d'une soumission précédente.
                fichiers_selectionnes[libelle_document] = None

        soumettre = st.form_submit_button("Enregistrer les pièces justificatives", type="primary")

    _afficher_recapitulatif_documents(dossier)
    _afficher_gestion_pieces(dossier)

    if soumettre:
        fichiers_a_conserver = dict(documents_existants)
        erreurs_import = []
        nouveaux_libelles = []

        for libelle_document, fichier in fichiers_selectionnes.items():
            if fichier is None:
                continue
            try:
                document = preparer_fichier_importe(fichier.name, fichier.getvalue())
                fichiers_a_conserver[libelle_document] = document
                nouveaux_libelles.append(libelle_document)
            except (TypeError, ValueError) as exc:
                erreurs_import.append(f"{libelle_document} : {exc}")

        if erreurs_import:
            for erreur in erreurs_import:
                st.error(erreur)
            return

        libelles_fournis = tuple(
            libelle for libelle in dossier.procedure.documents_requis
            if libelle in fichiers_a_conserver
        )
        try:
            dossier_mis_a_jour = enregistrer_documents(dossier, libelles_fournis)
            st.session_state.documents_importes[dossier.identifiant] = fichiers_a_conserver
            if fichiers_a_conserver:
                sauvegarder_fichiers_dossier(dossier.identifiant, fichiers_a_conserver)
            if nouveaux_libelles:
                obtenir_store().add_event(dossier.identifiant, "DOCUMENTS_IMPORTES", {
                    "documents": [
                        {"nom": fichiers_a_conserver[lib].nom, "type": lib,
                         "taille_octets": fichiers_a_conserver[lib].taille_octets,
                         "sha256": fichiers_a_conserver[lib].empreinte_sha256}
                        for lib in nouveaux_libelles
                    ]
                })
            if nouveaux_libelles:
                st.session_state.extractions_documents.pop(dossier.identifiant, None)
                st.session_state.analyses_dprf.pop(dossier.identifiant, None)
            _enregistrer_dossier(dossier_mis_a_jour)
            if dossier_mis_a_jour.documents_manquants:
                st.warning(
                    "Le dossier demeure incomplet. Pièces restant à fournir : "
                    + "; ".join(dossier_mis_a_jour.documents_manquants)
                )
            else:
                st.success("Les pièces justificatives requises ont été enregistrées. Lecture, contrôles et analyse documentaire sont lancés.")
                with st.spinner("Lecture des pièces, contrôles du DPRF et analyse documentaire en cours…"):
                    _executer_lecture_analyse_documents(dossier_mis_a_jour, fichiers_a_conserver)
            st.rerun()
        except (TypeError, ValueError) as exc:
            st.error(str(exc))


def _executer_lecture_analyse_documents(
    dossier: DossierApprovisionnement,
    documents: dict[str, FichierImporte],
) -> None:
    """Extrait, contrôle et analyse automatiquement les pièces du dossier."""
    resultats: dict[str, ResultatExtraction | str] = {}
    analyses: dict[str, AnalyseDPRF | str] = {}
    for libelle, fichier in documents.items():
        try:
            resultats[libelle] = extraire_texte_document(fichier)
            libelle_normalise = libelle.casefold()
            nom_normalise = fichier.nom.casefold()
            semble_etre_dprf = (
                "dprf" in libelle_normalise
                or "dprf" in nom_normalise
                or "canevas" in libelle_normalise
            )
            if fichier.extension.lower() in {".xlsx", ".xls"} and semble_etre_dprf:
                try:
                    analyses[libelle] = analyser_dprf_excel(fichier)
                except (TypeError, ValueError) as exc:
                    analyses[libelle] = str(exc)
        except (TypeError, ValueError) as exc:
            resultats[libelle] = str(exc)

    st.session_state.extractions_documents[dossier.identifiant] = resultats
    st.session_state.analyses_dprf[dossier.identifiant] = analyses
    details_extraction = []
    for libelle, resultat in resultats.items():
        if isinstance(resultat, str):
            details_extraction.append({"document": libelle, "erreur": resultat})
        else:
            details_extraction.append({
                "document": libelle, "nom": resultat.nom_document,
                "extension": resultat.extension, "caracteres": resultat.nombre_caracteres,
                "pages": resultat.nombre_pages, "avertissement": resultat.avertissement,
                "tronque": resultat.tronque,
            })
    details_dprf = []
    for libelle, analyse in analyses.items():
        if isinstance(analyse, str):
            details_dprf.append({"document": libelle, "erreur": analyse})
            continue
        details_dprf.append({
            "document": libelle, "nombre_lignes": analyse.nombre_lignes,
            "montant_calcule": str(analyse.montant_calcule),
            "montant_declare": str(analyse.montant_declare) if analyse.montant_declare is not None else None,
            "ecart": str(analyse.ecart) if analyse.ecart is not None else None,
            "montants_coherents": analyse.montants_coherents,
            "avertissements": list(analyse.avertissements),
        })
        controle = controler_conformite_dprf(analyse)
        obtenir_store().add_event(dossier.identifiant, "CONTROLE_DPRF", {
            "document": libelle, "statut": controle.statut,
            "nombre_bloquants": controle.nombre_bloquants,
            "nombre_avertissements": controle.nombre_avertissements,
            "anomalies": controle.vers_dictionnaires(),
        })
    obtenir_store().add_event(dossier.identifiant, "LECTURE_DOCUMENTS", {
        "documents": list(resultats.keys()),
        "extractions_reussies": sum(1 for value in resultats.values() if not isinstance(value, str)),
        "extractions": details_extraction,
        "analyses_dprf": details_dprf,
    })

    _declencher_analyse_ia_dossier(dossier, documents, resultats, analyses)


def _signature_documents(documents: dict[str, FichierImporte]) -> str:
    signature = hashlib.sha256()
    for cle, fichier in sorted(documents.items()):
        signature.update(cle.encode("utf-8", errors="replace"))
        signature.update(fichier.empreinte_sha256.encode("ascii", errors="ignore"))
    return signature.hexdigest()


def _declencher_analyse_ia_dossier(
    dossier: DossierApprovisionnement,
    documents: dict[str, FichierImporte],
    extractions: dict[str, ResultatExtraction | str],
    analyses: dict[str, AnalyseDPRF | str],
) -> bool:
    """Exécute l'analyse IA une seule fois par empreinte documentaire ; True si succès."""
    signature_documents = _signature_documents(documents)
    store = obtenir_store()
    events = store.list_events(dossier.identifiant, limit=2000)
    deja_analyse = any(
        e.get("event_type") == "ANALYSE_IA_LANCEE_DANS_PARCOURS"
        and (e.get("detail", {}) or {}).get("signature_documents") == signature_documents
        for e in events
    )
    if deja_analyse:
        return True

    analyse_exploitable = next((x for x in analyses.values() if isinstance(x, AnalyseDPRF)), None)
    controle_ia = controler_conformite_dprf(analyse_exploitable) if analyse_exploitable else None
    try:
        resultat_ia, modele_ia = analyser_pieces_du_parcours(
            case_id=dossier.identifiant,
            criticite=dossier.criticite,
            procedure_code=dossier.procedure.code.value,
            documents=documents,
            extractions=extractions,
            analyse_dprf=analyse_exploitable,
            controle_dprf=controle_ia,
            store=store,
        )
        st.session_state[f"analyse_ia_{dossier.identifiant}"] = resultat_ia
        store.add_event(dossier.identifiant, "ANALYSE_IA_LANCEE_DANS_PARCOURS", {
            "modele": modele_ia, "statut": resultat_ia.get("statut"),
            "nombre_constats": len(resultat_ia.get("constats", [])),
            "signature_documents": signature_documents,
        })
        return True
    except Exception as exc:
        # L'indisponibilité IA est historisée ; les contrôles Python restent actifs.
        store.add_event(dossier.identifiant, "ANALYSE_IA_INDISPONIBLE", {
            "raison": type(exc).__name__, "signature_documents": signature_documents,
        })
        st.warning("L'analyse documentaire IA n'a pas abouti. Les contrôles Python restent disponibles ; vous pouvez relancer l'analyse après rétablissement du service IA.")
        return False


def _afficher_lecture_documents(dossier: DossierApprovisionnement) -> None:
    """Présente l'extraction et permet de la relancer pour un dossier restauré."""
    documents: dict[str, FichierImporte] = st.session_state.documents_importes.get(
        dossier.identifiant, {}
    )
    if not documents:
        if dossier.documents_fournis:
            st.warning("Les fichiers originaux ne sont pas disponibles dans le stockage local. Réimportez les pièces pour relancer l'analyse.")
        return

    resultats_existants = st.session_state.extractions_documents.get(dossier.identifiant, {})
    if not resultats_existants:
        if st.button(
            "Analyser les pièces et poursuivre le dossier",
            type="secondary",
            key=f"lecture_documents_{dossier.identifiant}",
        ):
            with st.spinner("Lecture des pièces, contrôles du DPRF et analyse documentaire en cours…"):
                _executer_lecture_analyse_documents(dossier, documents)
            st.rerun()
        return

    signature_courante = _signature_documents(documents)
    ia_deja_reussie = any(
        e.get("event_type") == "ANALYSE_IA_LANCEE_DANS_PARCOURS"
        and (e.get("detail", {}) or {}).get("signature_documents") == signature_courante
        for e in obtenir_store().list_events(dossier.identifiant, limit=2000)
    )
    if ia_deja_reussie:
        st.success("Analyse documentaire IA enregistrée pour les pièces actuelles.")
    else:
        if st.button("Relancer l'analyse documentaire IA", type="secondary", key=f"retry_ia_{dossier.identifiant}"):
            with st.spinner("Analyse documentaire intelligente en cours…"):
                reussie = _declencher_analyse_ia_dossier(
                    dossier, documents, resultats_existants,
                    st.session_state.analyses_dprf.get(dossier.identifiant, {}),
                )
            if reussie:
                st.success("Analyse documentaire enregistrée.")
            st.rerun()

    st.subheader("Lecture et contrôle des pièces justificatives")
    for libelle, resultat in resultats_existants.items():
        with st.expander(libelle, expanded=False):
            if isinstance(resultat, str):
                st.warning(resultat)
                continue
            st.caption(
                f"{resultat.extension.upper().lstrip('.')} · "
                f"{resultat.nombre_caracteres:,} caractères".replace(",", " ")
            )
            if resultat.nombre_pages is not None:
                st.caption(f"Nombre de pages : {resultat.nombre_pages}")
            if resultat.feuilles:
                st.caption("Feuilles : " + ", ".join(resultat.feuilles))
            if resultat.avertissement:
                st.warning(resultat.avertissement)
            if resultat.texte:
                st.text_area(
                    "Contenu extrait",
                    value=resultat.texte,
                    height=220,
                    disabled=True,
                    key=f"texte_extrait_{dossier.identifiant}_{libelle}",
                )
            if resultat.tronque:
                st.caption("L'aperçu est limité aux premiers caractères du document.")

    analyses_dprf: dict[str, AnalyseDPRF | str] = st.session_state.analyses_dprf.get(
        dossier.identifiant, {}
    )
    for libelle, analyse in analyses_dprf.items():
        # Ce bloc constitue une pièce centrale du parcours : il reste ouvert
        # en permanence pour que le préparateur voie les résultats sans clic.
        with st.container(border=True):
            st.subheader(f"Analyse structurée du DPRF — {libelle}")
            if isinstance(analyse, str):
                st.warning(analyse)
                continue
            controle = controler_conformite_dprf(analyse)
            col1, col2, col3 = st.columns(3)
            col1.metric("Articles détectés", analyse.nombre_lignes)
            col2.metric(
                "Montant recalculé",
                "Non calculable — DPRF incomplet" if controle.nombre_bloquants
                else f"{analyse.montant_calcule:,.2f} DH".replace(",", " "),
            )
            col3.metric(
                "Montant déclaré",
                "Non détecté" if analyse.montant_declare is None
                else f"{analyse.montant_declare:,.2f} DH".replace(",", " "),
            )
            st.dataframe(analyse.vers_dictionnaires(), use_container_width=True, hide_index=True)
            if controle.nombre_bloquants:
                st.warning(
                    "La comparaison des montants est suspendue : des champs obligatoires "
                    "du DPRF sont manquants ou invalides. Le total ne peut pas être déclaré concordant."
                )
            elif analyse.montants_coherents is True:
                st.success("Le total recalculé concorde avec le montant déclaré dans le DPRF.")
            elif analyse.montants_coherents is False:
                st.error(f"Écart entre total recalculé et total déclaré : {analyse.ecart:,.2f} DH".replace(",", " "))
            else:
                st.warning("Le montant déclaré n'a pas été détecté ; le total des lignes a été recalculé.")
            st.markdown("**Contrôles automatiques du DPRF**")
            c1, c2, c3 = st.columns(3)
            c1.metric("Points bloquants", controle.nombre_bloquants)
            c2.metric("Points à vérifier", controle.nombre_avertissements)
            c3.metric("Informations", controle.nombre_informations)
            if controle.nombre_bloquants:
                st.error("Le DPRF doit être corrigé ou vérifié avant toute transmission.")
            elif controle.nombre_avertissements:
                st.warning("Certains éléments nécessitent une vérification du préparateur.")
            else:
                st.success("Aucune anomalie n'a été détectée dans les données contrôlées.")
            if controle.anomalies:
                st.dataframe(controle.vers_dictionnaires(), use_container_width=True, hide_index=True)

    # -------------------------------------------------------------------------
    # Affichage professionnel et sécurisé de l'analyse documentaire IA
    # -------------------------------------------------------------------------
    analyses_ia = obtenir_store().list_ai_analyses(
        dossier.identifiant,
        limit=1,
    )

    if analyses_ia:
        resultat_ia = analyses_ia[0].get("resultat", {}) or {}
        st.subheader("Analyse documentaire")

        # Résumé général rédigé par l'analyse.
        resume = _texte_analyse_interface(resultat_ia.get("resume", ""))
        if resume:
            st.write(resume)

        # Limites éventuelles, nettoyées avant affichage.
        limites = resultat_ia.get("limites", []) or []
        for limite in limites:
            limite_propre = _texte_analyse_interface(limite)
            if limite_propre:
                st.warning(limite_propre)

        # Constats documentaires.
        constats = resultat_ia.get("constats", []) or []
        if not constats:
            st.success(
                "Aucun point d'attention documentaire particulier n'a été relevé. "
                "La revue du dossier reste nécessaire."
            )

        for index, constat in enumerate(constats, start=1):
            titre = _texte_analyse_interface(
                constat.get("titre", "Point à examiner")
            )
            description = _texte_analyse_interface(
                constat.get("description", "")
            )
            recommandation = _texte_analyse_interface(
                constat.get("recommandation", "")
            )
            titre, description, recommandation = _adapter_constat_ia_pour_interface(
                titre,
                description,
                recommandation,
            )
            niveau = _libelle_niveau_attention(
                constat.get("niveau_attention")
            )

            with st.container(border=True):
                st.markdown(
                    f"**{index}. {titre or 'Point à examiner'}** · {niveau}"
                )

                if description:
                    st.write(description)

                if recommandation:
                    st.markdown("**Action recommandée :**")
                    st.write(recommandation)

                preuves = constat.get("preuves", []) or []
                if preuves:
                    with st.expander(
                        "Consulter les éléments justificatifs",
                        expanded=False,
                    ):
                        for preuve in preuves:
                            type_source = _valeur_enum(
                                preuve.get("type_source")
                            )
                            st.caption(_libelle_type_preuve(type_source))

                            # Les citations documentaires restent fidèles à la source.
                            if type_source in {"DOCUMENT", "LIGNE_DPRF"}:
                                extrait = preuve.get("extrait", "")
                                if isinstance(extrait, str) and extrait.strip():
                                    st.write(f"« {extrait.strip()} »")

                                page = preuve.get("page")
                                if page is not None:
                                    st.caption(f"Page {page}")

                                numero_ligne = preuve.get("numero_ligne")
                                if numero_ligne is not None:
                                    st.caption(
                                        f"Ligne du DPRF : {numero_ligne}"
                                    )

                            elif type_source == "CONTROLE_PYTHON":
                                # Ne jamais exposer l'identifiant, le code ou
                                # l'extrait technique du contrôle interne.
                                st.caption(
                                    "Un élément de vérification automatique "
                                    "a été pris en compte dans cette analyse."
                                )

                st.caption(
                    "Cette observation constitue une aide à l'examen et ne "
                    "remplace pas la vérification du préparateur."
                )

def _afficher_controle_avenant(dossier: DossierApprovisionnement) -> None:
    st.subheader("Contrôle du seuil de l'avenant")
    analyses = st.session_state.analyses_dprf.get(dossier.identifiant, {})
    analyse = next((x for x in analyses.values() if isinstance(x, AnalyseDPRF)), None)
    if analyse is None:
        st.warning("Lisez d'abord les pièces justificatives. Le montant de l'avenant sera calculé automatiquement à partir du DPRF.")
        return
    montant_avenant = analyse.montant_calcule
    st.metric("Montant de l'avenant calculé depuis le DPRF", f"{montant_avenant:,.2f} DH".replace(",", " "))
    if analyse.montant_calcule <= 0 or analyse.montants_coherents is False:
        st.error("Le montant du DPRF est nul ou ne concorde pas avec le total déclaré. Corrigez le document avant de contrôler le taux de l'avenant.")
        return
    st.write("Le montant de l'avenant est extrait du DPRF. Seul le montant global de la commande initiale, qui provient de la commande déjà en cours, doit être renseigné.")
    with st.form(f"form_avenant_{dossier.identifiant}"):
        montant_initial = st.text_input(
            "Montant global de la commande initiale (DH)",
            placeholder="Ex. : 1 000 000",
        )
        soumettre = st.form_submit_button("Calculer et contrôler le taux d'avenant", type="primary")
    if soumettre:
        try:
            dossier_mis_a_jour = controler_avenant_dossier(dossier, montant_initial, montant_avenant)
            _enregistrer_dossier(dossier_mis_a_jour)
            resultat = dossier_mis_a_jour.resultat_avenant
            if resultat:
                obtenir_store().add_event(dossier.identifiant, "CONTROLE_AVENANT", {
                    "montant_initial": str(resultat.montant_initial),
                    "montant_avenant_depuis_dprf": str(resultat.montant_avenant),
                    "taux_pct": str(resultat.taux_pourcentage),
                    "eligible": bool(resultat.est_eligible),
                }, actor="moteur métier")
            if resultat and resultat.est_eligible:
                st.success(f"Avenant admissible : {resultat.taux_pourcentage:.2f} %. Le seuil maximal de 20 % est respecté.")
            elif resultat:
                st.error(f"Avenant non admissible : {resultat.taux_pourcentage:.2f} %. La poursuite est bloquée ; le préparateur doit reconsidérer le degré de criticité.")
            st.rerun()
        except (TypeError, ValueError) as exc:
            st.error(str(exc))

def _afficher_rechoix_procedure(dossier: DossierApprovisionnement) -> None:
    st.error(
        "Le taux de l'avenant dépasse 20 %. Le parcours par avenant ne peut pas "
        "être poursuivi selon la règle métier retenue. Sélectionnez un autre degré."
    )
    autres_degres = [niveau for niveau in range(1, 7) if niveau != dossier.criticite]
    with st.form(f"form_rechoix_{dossier.identifiant}_{st.session_state.revision_procedure}"):
        nouveau_degre = st.selectbox(
            "Choisir un autre degré de criticité",
            options=autres_degres,
            format_func=lambda valeur: f"Degré {valeur}",
        )
        soumettre = st.form_submit_button("Confirmer le nouveau degré", type="primary")

    if soumettre:
        try:
            dossier_mis_a_jour = rechoisir_procedure(dossier, nouveau_degre)
            _enregistrer_dossier(dossier_mis_a_jour)
            st.session_state.documents_importes.pop(dossier.identifiant, None)
            st.session_state.extractions_documents.pop(dossier.identifiant, None)
            st.session_state.analyses_dprf.pop(dossier.identifiant, None)
            st.session_state.get("documents_complementaires", {}).pop(dossier.identifiant, None)
            st.session_state.preparation_cession = None
            st.session_state.pop(f"montant_global_{dossier.identifiant}", None)
            st.session_state.revision_procedure += 1
            st.rerun()
        except (TypeError, ValueError) as exc:
            st.error(str(exc))


def _afficher_montant_et_orientation(dossier: DossierApprovisionnement) -> None:
    """Calcule et oriente automatiquement à partir du DPRF structuré.

    Aucun montant global n'est demandé une seconde fois au préparateur.
    En cas d'absence de DPRF exploitable ou d'anomalie bloquante, le workflow
    reste bloqué avec une explication précise.
    """
    st.subheader("Montant global issu du DPRF et orientation hiérarchique")
    st.caption(
        "Aucune saisie manuelle du montant global n'est nécessaire pour une procédure normale : "
        "le montant est recalculé à partir des quantités et prix unitaires du DPRF, puis comparé "
        "au total déclaré dans ce même document."
    )
    analyses_dprf: dict[str, AnalyseDPRF | str] = st.session_state.analyses_dprf.get(
        dossier.identifiant, {}
    )
    analyse = next((item for item in analyses_dprf.values() if isinstance(item, AnalyseDPRF)), None)
    if analyse is None:
        st.warning("Le DPRF n'a pas encore pu être structuré. Utilisez « Analyser les pièces et poursuivre le dossier » ; si le format n'est pas reconnu, convertissez le canevas en XLSX.")
        return

    controle = controler_conformite_dprf(analyse)
    col1, col2, col3 = st.columns(3)
    col1.metric("Lignes DPRF détectées", analyse.nombre_lignes)
    col2.metric(
        "Montant recalculé",
        "Non calculable — DPRF incomplet" if controle.nombre_bloquants
        else f"{analyse.montant_calcule:,.2f} DH".replace(",", " "),
    )
    col3.metric("Montant déclaré", "Non détecté" if analyse.montant_declare is None else f"{analyse.montant_declare:,.2f} DH".replace(",", " "))
    if controle.nombre_bloquants:
        st.error(f"{controle.nombre_bloquants} anomalie(s) bloquante(s) : le montant ne peut pas être validé et l'orientation hiérarchique est interdite.")
        st.dataframe(controle.vers_dictionnaires(), use_container_width=True, hide_index=True)
        return
    
    elif analyse.montants_coherents is False:
        st.error(f"Écart entre le total recalculé et le montant déclaré : {analyse.ecart:,.2f} DH. Le routage hiérarchique est bloqué jusqu'à correction du DPRF.".replace(",", " "))
        st.dataframe(controle.vers_dictionnaires(), use_container_width=True, hide_index=True)
        return
    else:
        # L'absence du total déclaré est classée comme avertissement non bloquant
        # par controler_conformite_dprf. Le montant recalculé depuis les lignes
        # (quantité × prix unitaire) reste la base du routage, sous réserve qu'il
        # soit positif et qu'aucun contrôle bloquant ni écart avéré ne soit relevé.
        st.warning(
            "Le total général déclaré n'a pas été identifié dans le DPRF. "
            f"Le moteur Python a toutefois recalculé un montant de "
            f"{analyse.montant_calcule:,.2f} DH à partir des lignes du document. "
            "Ce montant sera utilisé pour déterminer le niveau hiérarchique. "
            "Aucune saisie manuelle de remplacement n'est demandée. "
            "Le total affiché dans le document reste à vérifier si nécessaire."
        )

    if controle.anomalies:
        st.dataframe(controle.vers_dictionnaires(), use_container_width=True, hide_index=True)
    if controle.nombre_bloquants:
        st.error(f"{controle.nombre_bloquants} anomalie(s) bloquante(s) : corrigez le DPRF avant toute transmission hiérarchique.")
        return
    if analyse.montant_calcule <= 0:
        st.error("Le montant calculé est nul ou négatif. Le routage est impossible.")
        return

    if dossier.orientation is None:
        try:
            dossier_oriente = enregistrer_montant_et_orienter(dossier, analyse.montant_calcule)
            _enregistrer_dossier(dossier_oriente)
            obtenir_store().add_event(dossier.identifiant, "ORIENTATION_CALCULEE_AUTOMATIQUEMENT", {
                "montant_global_dh": str(analyse.montant_calcule),
                "montant_declare_dh": str(analyse.montant_declare) if analyse.montant_declare is not None else None,
                "ecart_dh": str(analyse.ecart) if analyse.ecart is not None else None,
                "niveau": dossier_oriente.orientation.libelle_responsable if dossier_oriente.orientation else None,
                "source": "DPRF structuré par Python",
            }, actor="moteur métier")
            st.rerun()
        except (TypeError, ValueError) as exc:
            st.error(f"Orientation impossible : {exc}")


def _charger_pieces_jointes_dossier(dossier: DossierApprovisionnement) -> dict[str, FichierImporte]:
    """Recharge les pièces originales et complémentaires depuis le stockage local."""
    store = obtenir_store()
    record = store.get_case(dossier.identifiant) or {}
    payload = record.get("payload", {}) or {}
    fichiers: dict[str, FichierImporte] = {}
    meta_principale = list(payload.get("documents_meta", []) or [])
    meta_complementaire = list(payload.get("documents_complementaires_meta", []) or [])
    for event in store.list_events(dossier.identifiant, limit=2000):
        if event.get("event_type") == "DOCUMENT_COMPLEMENTAIRE_AJOUTE":
            meta_complementaire.extend((event.get("detail", {}) or {}).get("documents", []) or [])
    try:
        fichiers.update(charger_fichiers_dossier(dossier.identifiant, meta_principale))
        fichiers.update(charger_fichiers_dossier(dossier.identifiant, meta_complementaire))
    except Exception as exc:
        store.add_event(dossier.identifiant, "RECHARGEMENT_PIECES_JOINTES_PARTIEL", {
            "erreur": type(exc).__name__,
        }, actor="workflow PDRC")
    fichiers.update(st.session_state.get("documents_importes", {}).get(dossier.identifiant, {}))
    fichiers.update(st.session_state.get("documents_complementaires", {}).get(dossier.identifiant, {}))
    return fichiers


def _obtenir_adresse_mine_source(code_ou_nom: str) -> str:
    """Résout le contact de la mine source ; le préparateur ne saisit pas l'adresse."""
    return resoudre_contact_mine_source(code_ou_nom, obtenir_store())


def _synchroniser_reponses_email(case_id: str | None = None) -> list[dict[str, Any]]:
    """Synchronise la boîte IMAP et classe les réponses rattachées aux dossiers."""
    return synchroniser_et_traiter_reponses(obtenir_store(), limit=50)


def _afficher_reponses_dossier(dossier: DossierApprovisionnement) -> None:
    """Affiche les courriels entrants et soumet les décisions IA à confirmation humaine."""
    store = obtenir_store()
    st.subheader("Réponses reçues et décision proposée")
    imap_configure = ConfigurationIMAP.depuis_env() is not None

    if imap_configure and dossier.etat in {
        EtatDossier.VALIDATION_EN_ATTENTE_REPONSE,
        EtatDossier.VALIDATION_COMPLEMENT_REQUIS,
        EtatDossier.CESSION_EN_ATTENTE_REPONSE,
    }:
        try:
            nouvelles = _synchroniser_reponses_email(dossier.identifiant)
            st.caption(f"Surveillance de la boîte active · {len(nouvelles)} nouvelle(s) réponse(s) depuis la dernière vérification.")
        except Exception:
            st.caption("La dernière synchronisation n'a pas abouti. Utilisez l'actualisation manuelle ou contactez l'administrateur.")

    if imap_configure and st.button("Actualiser les réponses maintenant", type="secondary", key=f"sync_reponses_{dossier.identifiant}"):
        try:
            nouvelles = _synchroniser_reponses_email(dossier.identifiant)
            st.success(f"{len(nouvelles)} nouvelle(s) réponse(s) récupérée(s).")
            st.rerun()
        except Exception as exc:
            st.error(f"La synchronisation a échoué ({type(exc).__name__}).")
    elif not imap_configure:
        st.info("Le suivi des réponses sera activé dès que le compte expéditeur/récepteur sera configuré par l'administrateur.")

    messages = [m for m in store.list_mail(dossier.identifiant, limit=200) if m.get("direction") == "ENTRANT"]
    if not messages:
        st.caption("Aucune réponse n'est encore rattachée à ce dossier. Le statut reste en attente.")
        return

    if st.button(
        "Réanalyser les réponses déjà reçues",
        type="secondary",
        key=f"reanalyser_reponses_{dossier.identifiant}",
    ):
        try:
            resultats = reanalyser_reponses_enregistrees(store, dossier.identifiant)
            st.success(f"{len(resultats)} réponse(s) réanalysée(s) avec les règles actuelles.")
            st.rerun()
        except Exception as exc:
            st.error(f"La réanalyse des réponses a échoué ({type(exc).__name__}).")

    events = store.list_events(dossier.identifiant, limit=1000)
    analyses: dict[str, dict[str, Any]] = {}
    for event in events:  # événements triés du plus récent au plus ancien
        if event.get("event_type") in {
            "REPONSE_CESSION_ANALYSEE_IA", "REPONSE_VALIDATION_ANALYSEE_IA", "REPONSE_ANALYSE_INDISPONIBLE"
        }:
            detail = event.get("detail", {}) or {}
            message_key = str(detail.get("message_id", ""))
            if message_key and message_key not in analyses:
                analyses[message_key] = detail

    for message in messages:
        # Les courriels IMAP peuvent ne pas fournir de provider_id exploitable.
        # Dans ce cas, la réanalyse archive la clé locale db-<message_id>.
        # L'interface doit utiliser exactement la même clé, sinon elle réaffiche
        # silencieusement une ancienne classification ou NON_ANALYSEE.
        message_id = str(message.get("provider_id") or f"db-{message.get('message_id', '')}")
        detail = analyses.get(message_id, {})
        if not detail and message.get("message_id") is not None:
            detail = analyses.get(f"db-{message.get('message_id')}", {})
        title = f"{message.get('sujet', 'Réponse reçue')} · {message.get('destinataire', '')}"
        with st.expander(title, expanded=True):
            st.caption(f"Reçu le : {message.get('created_at', '—')}")
            corps_complet = str(message.get("corps", ""))
            reponse_recente = extraire_reponse_recente(corps_complet)
            st.markdown("**Réponse du responsable :**")
            st.write(reponse_recente or corps_complet)
            if reponse_recente and reponse_recente.strip() != corps_complet.strip():
                with st.expander("Afficher le courriel complet et l'historique cité", expanded=False):
                    st.text(corps_complet)
            classification = str(detail.get("classification", "NON_ANALYSEE"))

            if dossier.criticite == 6:
                preuve_dispo = str(detail.get("preuve_disponibilite", "") or "")
                preuve_accord = str(detail.get("preuve_accord_transfert", "") or "")

                # Une preuve archivée n'est affichée que si elle figure dans la
                # réponse récente du responsable, jamais uniquement dans le fil cité.
                if not preuve_dispo or preuve_dispo not in (reponse_recente or ""):
                    preuve_dispo = ""
                if not preuve_accord or preuve_accord not in (reponse_recente or ""):
                    preuve_accord = ""

                # Neutralise les anciennes classifications positives basées sur
                # une preuve provenant du courriel initial ou de l'historique cité.
                if classification == "POSITIVE" and not (preuve_dispo and preuve_accord):
                    classification = "AMBIGUE"
                if classification == "NEGATIVE" and not (preuve_dispo or preuve_accord):
                    classification = "AMBIGUE"

            libelles_classification = {
                "POSITIVE": "Conditions de cession repérées — vérification requise",
                "NEGATIVE": "Indisponibilité ou refus exprimé",
                "AMBIGUE": "Réponse à clarifier",
                "NON_ANALYSEE": "Lecture non disponible",
                "NON_RATTACHE": "Réponse non rattachée à un dossier",
                "APPROUVEE": "Avis favorable proposé",
                "REFUSEE": "Avis défavorable proposé",
                "COMPLEMENT_REQUIS": "Compléments demandés",
            }
            st.markdown(
                f"**Lecture proposée :** {libelles_classification.get(classification, 'Réponse à examiner')}"
            )

            if dossier.criticite == 6:
                st.markdown(
                    "**Preuve de disponibilité :** "
                    + (preuve_dispo or "Non confirmée dans la réponse récente")
                )
                st.markdown(
                    "**Preuve d'accord de transfert :** "
                    + (preuve_accord or "Non confirmée dans la réponse récente")
                )
                if classification == "NEGATIVE":
                    explication_interface = (
                        "L'analyse relève un refus ou une indisponibilité. "
                        "Vérifiez le message avant de prendre votre décision."
                    )
                elif preuve_accord and not preuve_dispo:
                    explication_interface = (
                        "Un accord concernant la cession est exprimé, mais la disponibilité réelle "
                        "et la quantité transférable ne sont pas explicitement confirmées."
                    )
                elif preuve_dispo and not preuve_accord:
                    explication_interface = (
                        "La disponibilité du stock est mentionnée, mais l'accord explicite de "
                        "transfert n'est pas confirmé."
                    )
                elif not preuve_dispo and not preuve_accord:
                    explication_interface = (
                        "Le message ne confirme explicitement ni la disponibilité réelle du stock "
                        "ni l'accord de transfert."
                    )
                else:
                    explication_interface = (
                        "Les deux éléments semblent présents dans la réponse. "
                        "Le préparateur reste responsable de la décision finale."
                    )
                st.caption(explication_interface)

                # L'analyse IA est informative : elle ne conditionne plus
                # l'affichage ni l'activation des décisions du préparateur.
                st.info(
                    "L'analyse du courriel constitue une aide à la décision. "
                    "Vous pouvez enregistrer votre décision après avoir vérifié le message, "
                    "même si l'analyse signale une ambiguïté ou une preuve manquante."
                )

                decision_humaine_confirmee = st.checkbox(
                    "J'ai vérifié le courriel et je confirme ma décision en tant que préparateur.",
                    key=f"confirm_cession_reply_{dossier.identifiant}_{message_id}",
                )

                col_valider, col_refuser = st.columns(2)
                with col_valider:
                    action_valider = st.button(
                        "Confirmer la cession",
                        key=f"apply_cession_positive_{dossier.identifiant}_{message_id}",
                        type="primary",
                        disabled=not decision_humaine_confirmee,
                        use_container_width=True,
                    )
                with col_refuser:
                    action_refuser = st.button(
                        "Enregistrer un refus",
                        key=f"apply_cession_negative_{dossier.identifiant}_{message_id}",
                        type="secondary",
                        disabled=not decision_humaine_confirmee,
                        use_container_width=True,
                    )

                if action_valider or action_refuser:
                    decision_positive = bool(action_valider)
                    try:
                        updated = enregistrer_reponse_cession(
                            dossier,
                            confirmation_positive=decision_positive,
                            repondant=str(
                                message.get("destinataire")
                                or "Répondant de la mine source"
                            ),
                            fonction="Contact de la mine source",
                            commentaire=str(message.get("corps", ""))[:1500],
                        )
                        _enregistrer_dossier(updated)
                        store.add_event(
                            dossier.identifiant,
                            "DECISION_CESSION_CONFIRMEE_PAR_PREPARATEUR",
                            {
                                "message_id": message_id,
                                "classification_ia": classification,
                                "preuve_disponibilite": preuve_dispo,
                                "preuve_accord_transfert": preuve_accord,
                                "decision_humaine": (
                                    "CONFIRMATION_CESSION"
                                    if decision_positive else "REFUS_CESSION"
                                ),
                                "analyse_ia_non_bloquante": True,
                                "avertissement_ia": explication_interface,
                            },
                            actor="préparateur",
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(
                            "La décision du préparateur n'a pas pu être enregistrée : "
                            f"{exc}"
                        )
            else:
                if detail.get("explication"):
                    st.caption(detail["explication"])
                preuve = str(detail.get("preuve_decision", ""))
                st.markdown("**Extrait justifiant la décision :** " + (preuve or "Aucune preuve exacte détectée"))
                eligible = classification in {"APPROUVEE", "REFUSEE", "COMPLEMENT_REQUIS"} and bool(preuve)
                if eligible and dossier.etat in {EtatDossier.VALIDATION_EN_ATTENTE_REPONSE, EtatDossier.VALIDATION_COMPLEMENT_REQUIS}:
                    confirmed = st.checkbox(
                        "J'ai vérifié la réponse du responsable et confirme cette décision.",
                        key=f"confirm_validation_reply_{dossier.identifiant}_{message_id}",
                    )
                    labels = {
                        "APPROUVEE": "Enregistrer l'approbation",
                        "REFUSEE": "Enregistrer le refus",
                        "COMPLEMENT_REQUIS": "Enregistrer la demande de complément",
                    }
                    if st.button(labels[classification], key=f"apply_validation_reply_{dossier.identifiant}_{message_id}", type="primary", disabled=not confirmed):
                        try:
                            updated = enregistrer_reponse_validation(dossier, classification)
                            _enregistrer_dossier(updated)
                            store.add_event(dossier.identifiant, "DECISION_HIERARCHIQUE_CONFIRMEE_PAR_PREPARATEUR", {
                                "message_id": message_id, "classification_ia": classification, "preuve": preuve,
                            }, actor="préparateur")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"La décision hiérarchique n'a pas pu être enregistrée : {exc}")
                elif classification == "AMBIGUE":
                    st.warning("La réponse est ambiguë. Le dossier reste en attente d'une clarification.")


if hasattr(st, "fragment"):
    _afficher_reponses_dossier = st.fragment(run_every="60s")(_afficher_reponses_dossier)


def _preparer_pieces_et_contact_validation(dossier: DossierApprovisionnement):
    if dossier.orientation is None:
        raise ValueError("Le niveau hiérarchique n'a pas encore été déterminé.")
    contact = resoudre_contact_hierarchique(dossier.orientation.niveau, obtenir_store())
    fichiers = _charger_pieces_jointes_dossier(dossier)
    attachments = [
        (f.nom, f.contenu, mimetypes.guess_type(f.nom)[0] or "application/octet-stream")
        for f in fichiers.values()
    ]
    return contact, attachments


def _afficher_reprise_validation_apres_complement(dossier: DossierApprovisionnement) -> None:
    """Permet d'ajouter les pièces demandées puis de relancer le même circuit."""
    st.subheader("Compléments demandés par le responsable")
    st.info("Ajoutez les pièces ou informations demandées dans la réponse reçue. Le destinataire et le niveau hiérarchique seront conservés ; vous n'aurez pas à les sélectionner de nouveau.")
    uploaded = st.file_uploader(
        "Pièce complémentaire",
        type=["pdf", "xlsx", "xls", "docx"],
        key=f"complement_validation_{dossier.identifiant}",
    )
    if uploaded is not None and st.button(
        "Enregistrer le complément", type="secondary", key=f"save_complement_validation_{dossier.identifiant}"
    ):
        try:
            fichier = preparer_fichier_importe(uploaded.name, uploaded.getvalue())
            extras = st.session_state.setdefault("documents_complementaires", {}).setdefault(dossier.identifiant, {})
            cle = f"COMPLEMENT_VALIDATION_{fichier.empreinte_sha256[:10]}"
            extras[cle] = fichier
            metas = sauvegarder_fichiers_dossier(dossier.identifiant, extras)
            store = obtenir_store()
            store.add_event(dossier.identifiant, "DOCUMENT_COMPLEMENTAIRE_AJOUTE", {
                "documents": [dict(m, type=cle) for m in metas if m.get("libelle") == cle],
                "objet": "Complément demandé par le responsable hiérarchique",
            }, actor="préparateur")
            _enregistrer_dossier(dossier)
            st.success("Pièce complémentaire enregistrée et jointe au dossier.")
            st.rerun()
        except Exception as exc:
            st.error(f"Le complément n'a pas pu être enregistré : {exc}")

    fichiers = _charger_pieces_jointes_dossier(dossier)
    complets = [f for k, f in fichiers.items() if k.startswith("COMPLEMENT_VALIDATION_")]
    if complets:
        st.caption("Complément(s) archivé(s) : " + ", ".join(f.nom for f in complets))
        if st.button("Reprendre la transmission hiérarchique", type="primary", key=f"resume_validation_{dossier.identifiant}"):
            try:
                updated = reprendre_validation_apres_complement(dossier)
                _enregistrer_dossier(updated)
                obtenir_store().add_event(dossier.identifiant, "REPRISE_VALIDATION_APRES_COMPLEMENT", {
                    "documents": [f.nom for f in complets],
                    "niveau": dossier.orientation.libelle_responsable if dossier.orientation else None,
                }, actor="préparateur")
                st.session_state.pop(f"preview_validation_{dossier.identifiant}", None)
                st.session_state.pop(f"confirm_hier_{dossier.identifiant}", None)
                st.rerun()
            except Exception as exc:
                st.error(f"La reprise n'a pas pu être préparée : {exc}")
    else:
        st.caption("Aucun complément n'a encore été archivé. Le dossier ne peut pas être retransmis.")


def _afficher_envoi_validation_automatique(dossier: DossierApprovisionnement) -> None:
    """Prépare le courrier pour le rôle déterminé et transmet depuis le parcours dossier."""
    store = obtenir_store()
    if dossier.etat in {
        EtatDossier.VALIDATION_EN_ATTENTE_REPONSE,
        EtatDossier.VALIDATION_APPROUVEE,
        EtatDossier.VALIDATION_REFUSEE,
        EtatDossier.VALIDATION_COMPLEMENT_REQUIS,
    }:
        messages = {
            EtatDossier.VALIDATION_EN_ATTENTE_REPONSE: ("info", "Demande transmise. Le dossier attend la réponse du responsable désigné."),
            EtatDossier.VALIDATION_APPROUVEE: ("success", "La réponse favorable du responsable a été enregistrée après vérification."),
            EtatDossier.VALIDATION_REFUSEE: ("error", "La demande a été refusée par le responsable."),
            EtatDossier.VALIDATION_COMPLEMENT_REQUIS: ("warning", "Le responsable demande des compléments avant de statuer."),
        }
        kind, text = messages[dossier.etat]
        getattr(st, kind)(text)
        _afficher_reponses_dossier(dossier)
        if dossier.etat is EtatDossier.VALIDATION_COMPLEMENT_REQUIS:
            _afficher_reprise_validation_apres_complement(dossier)
        return

    evenements_envoi = store.list_events(dossier.identifiant, limit=2000)
    dernier_evenement_envoi = next((
        e for e in evenements_envoi
        if e.get("event_type") in {
            "COURRIEL_VALIDATION_HIERARCHIQUE_ENVOYE",
            "REPRISE_VALIDATION_APRES_COMPLEMENT",
        }
    ), None)
    deja_envoye = bool(
        dernier_evenement_envoi
        and dernier_evenement_envoi.get("event_type") == "COURRIEL_VALIDATION_HIERARCHIQUE_ENVOYE"
    )
    if deja_envoye:
        st.info("Une demande a déjà été transmise pour ce dossier. Consultez les réponses reçues ci-dessous.")
        _afficher_reponses_dossier(dossier)
        return

    try:
        contact, attachments = _preparer_pieces_et_contact_validation(dossier)
    except LookupError as exc:
        st.warning(str(exc))
        st.caption("Les adresses des mines partenaires sont réservées aux demandes de cession. Configurez les destinataires hiérarchiques depuis la page « Destinataires des validations ».")
        return
    except ValueError as exc:
        st.error(str(exc))
        return

    if ConfigurationSMTP.depuis_env() is None:
        st.warning("La messagerie expéditrice n'est pas configurée. Le dossier est orienté, mais aucune demande n'a été transmise.")
        return

    cle_preview = f"preview_validation_{dossier.identifiant}"
    if cle_preview not in st.session_state:
        try:
            analyse_map = st.session_state.analyses_dprf.get(dossier.identifiant, {})
            analyse = next((x for x in analyse_map.values() if isinstance(x, AnalyseDPRF)), None)
            besoin = ", ".join(l.designation for l in analyse.lignes[:5]) if analyse else "Voir DPRF joint"
            message, source_redaction = preparer_courriel_validation(
                case_id=dossier.identifiant,
                reference_dossier=reference_dossier(dossier.identifiant),
                procedure=dossier.procedure.nom,
                criticite=dossier.criticite,
                montant_global=dossier.montant_global,
                niveau=contact.libelle,
                contact=contact,
                besoin=besoin,
            )
            st.session_state[cle_preview] = {
                "destinataires": contact.destinataires,
                "sujet": str(message.get("Subject", "")),
                "corps": message.get_content(),
                "source_redaction": source_redaction,
            }
        except Exception as exc:
            st.error(f"La demande n'a pas pu être préparée : {type(exc).__name__}. Le dossier reste orienté, sans transmission.")
            return

    preview = st.session_state[cle_preview]
    st.subheader("Demande de validation hiérarchique")
    st.write("Le montant détermine automatiquement le niveau et le destinataire. Aucun choix d'adresse n'est demandé au préparateur.")
    col_a, col_b = st.columns(2)
    col_a.metric("Niveau destinataire", contact.libelle)
    col_b.metric("Montant transmis", f"{dossier.montant_global:,.2f} DH".replace(",", " "))
    st.text_input("Destinataire déterminé par le rôle", value="; ".join(preview["destinataires"]), disabled=True, key=f"recipient_{dossier.identifiant}")
    st.text_input("Objet", value=preview["sujet"], disabled=True, key=f"subject_{dossier.identifiant}")
    with st.expander("Aperçu du courrier préparé", expanded=False):
        st.text_area("Contenu", value=preview["corps"], height=220, disabled=True, key=f"body_{dossier.identifiant}")
        st.caption("Rédaction : IA" if preview["source_redaction"] == "IA" else "Modèle administratif de repli utilisé ; l'IA était indisponible.")
        st.caption(f"Pièces jointes : {', '.join(a[0] for a in attachments) or 'aucune'}")

    confirmer = st.checkbox("Je confirme la transmission au responsable identifié.", key=f"confirm_hier_{dossier.identifiant}")
    if st.button("Confirmer et transmettre la demande", type="primary", disabled=not confirmer, key=f"send_hier_{dossier.identifiant}"):
        try:
            message = construire_email(
                destinataire=", ".join(preview["destinataires"]),
                expediteur=os.getenv("SMTP_FROM", "").strip() or os.getenv("SMTP_USER", "").strip(),
                sujet=preview["sujet"], corps=preview["corps"], case_id=dossier.identifiant,
                pieces_jointes=attachments,
            )
            provider_id = envoyer_courriel_validation(
                store=store, case_id=dossier.identifiant, message=message,
                contact=contact, source_redaction=preview["source_redaction"],
                attachments=[a[0] for a in attachments],
            )
            nouveau = marquer_validation_envoyee(dossier)
            _enregistrer_dossier(nouveau)
            store.add_event(dossier.identifiant, "DEMANDE_VALIDATION_TRANSMISE", {
                "message_id": provider_id, "niveau": contact.libelle,
                "destinataires": list(contact.destinataires),
            }, actor="workflow PDRC")
            st.session_state.pop(cle_preview, None)
            st.success("Le serveur de messagerie a accepté la demande. Le suivi des réponses est désormais rattaché à ce dossier.")
            st.rerun()
        except Exception as exc:
            st.error(f"La transmission n'a pas été confirmée ({type(exc).__name__}). Le dossier n'est pas passé en attente de réponse.")


def _afficher_resultat_orientation(dossier: DossierApprovisionnement) -> None:
    if dossier.orientation is None or dossier.montant_global is None:
        st.error("Le résultat d'orientation est indisponible. Vérifiez le dossier.")
        return

    st.subheader("Montant global et niveau hiérarchique identifiés")
    col_montant, col_responsable = st.columns(2)
    col_montant.metric("Montant global calculé", f"{dossier.montant_global:,.2f} DH".replace(",", " "))
    col_responsable.metric("Niveau identifié automatiquement", dossier.orientation.libelle_responsable)
    st.success(dossier.orientation.justification)
    _afficher_envoi_validation_automatique(dossier)

def _afficher_parcours_achat(dossier: DossierApprovisionnement) -> None:
    """Affiche l'étape choisie sans faire régresser l'état réel du dossier."""
    _initialiser_navigation_dossier(dossier)
    etape = int(st.session_state.etapes_par_dossier.get(dossier.identifiant, 1))
    etat = dossier.etat

    if etape == 1:
        st.subheader("Étape 1 — Constitution du dossier")
        if etat in {EtatDossier.EN_ATTENTE_DOCUMENTS, EtatDossier.DOCUMENTS_COMPLETS}:
            _afficher_documents_achat(dossier)
        else:
            _afficher_recapitulatif_documents(dossier)
            st.info(
                "Cette étape a déjà été franchie. Les pièces restent consultables ici ; "
                "le retour à cette étape ne modifie ni le statut ni les contrôles déjà enregistrés."
            )
        return

    if etape == 2:
        st.subheader("Étape 2 — Lecture et contrôles documentaires")
        if etat is EtatDossier.EN_ATTENTE_DOCUMENTS:
            st.info("Terminez d'abord la constitution du dossier pour accéder à la lecture documentaire.")
        else:
            _afficher_lecture_documents(dossier)
        return

    if etape == 3:
        st.subheader("Étape 3 — Contrôle financier et orientation")
        if etat is EtatDossier.RETOUR_CHOIX_PROCEDURE:
            _afficher_rechoix_procedure(dossier)
            return

        if dossier.procedure.code.value == "AVENANT":
            if etat is EtatDossier.DOCUMENTS_COMPLETS:
                _afficher_controle_avenant(dossier)
            elif etat is EtatDossier.EN_ATTENTE_MONTANT:
                st.success("Le contrôle du seuil de l'avenant est réussi.")
                _afficher_montant_et_orientation(dossier)
            elif dossier.resultat_avenant is not None:
                resultat = dossier.resultat_avenant
                st.metric("Taux de l'avenant", f"{resultat.taux_pourcentage:.2f} %")
                st.success("Le contrôle de l'avenant a été enregistré.")
                st.caption("Cette étape est affichée en consultation ; le statut du dossier reste inchangé.")
            else:
                st.info("Le contrôle de l'avenant sera disponible après la lecture des pièces.")
        elif etat is EtatDossier.DOCUMENTS_COMPLETS:
            _afficher_montant_et_orientation(dossier)
        elif dossier.montant_global is not None and dossier.orientation is not None:
            col1, col2 = st.columns(2)
            col1.metric("Montant global calculé", f"{dossier.montant_global:,.2f} DH".replace(",", " "))
            col2.metric("Niveau hiérarchique", dossier.orientation.libelle_responsable)
            st.info("L'orientation a déjà été enregistrée. Cette étape est consultable sans relancer le traitement.")
        else:
            st.info(f"État actuel du dossier : {etat.value.replace('_', ' ')}")
        return

    if etape == 4:
        st.subheader("Étape 4 — Validation hiérarchique")
        if etat in {
            EtatDossier.ORIENTE_VALIDATION,
            EtatDossier.VALIDATION_EN_ATTENTE_REPONSE,
            EtatDossier.VALIDATION_APPROUVEE,
            EtatDossier.VALIDATION_REFUSEE,
            EtatDossier.VALIDATION_COMPLEMENT_REQUIS,
        }:
            _afficher_resultat_orientation(dossier)
        else:
            st.info("L'étape de validation sera disponible après le contrôle financier et l'orientation.")
        return

    st.info(f"État actuel du dossier : {etat.value}")


# -----------------------------------------------------------------------------
# Parcours autonome de cession : aucune importation de fichier ni orientation
# financière. Le dossier est validé uniquement après une réponse positive.
# -----------------------------------------------------------------------------
def _afficher_parcours_cession(dossier: DossierApprovisionnement) -> None:
    if dossier.etat is EtatDossier.CESSION_A_COLLECTER:
        st.subheader("Demande de cession — collecte des informations")
        st.caption("Les cinq informations sont recueillies dans l'ordre prévu. Aucun DPRF ni montant d'achat n'est demandé.")
        with st.form(f"form_cession_{dossier.identifiant}"):
            description = st.text_input("1. Description")
            code_oracle = st.text_input("2. Code Oracle")
            code_sap = st.text_input("3. Code SAP")
            quantite_demandee = st.number_input("4. Quantité demandée", min_value=1, step=1)
            quantite_en_stock = st.number_input("5. Quantité en stock dans l'autre mine", min_value=0, step=1)
            mine_source_obj = st.selectbox(
                "Mine source (hors Sidi Chennane)",
                options=mines_sources(MINE_PRINCIPALE),
                format_func=lambda mine: mine.nom,
                help="La mine source est demandée après les cinq informations afin d'adresser le courriel.",
            )
            soumettre = st.form_submit_button("Préparer la demande de cession", type="primary")
        if soumettre:
            try:
                destinataire = _obtenir_adresse_mine_source(mine_source_obj.code)
                preparation = preparer_parcours_cession(
                    dossier,
                    description=description,
                    code_oracle=code_oracle,
                    code_sap=code_sap,
                    quantite_demandee=int(quantite_demandee),
                    quantite_en_stock=int(quantite_en_stock),
                    mine_source=mine_source_obj.nom,
                    destinataire=destinataire,
                )
                _enregistrer_dossier(preparation.dossier)
                st.session_state.preparation_cession = preparation
                obtenir_store().add_event(dossier.identifiant, "CESSION_DEMANDE_PREPAREE", {
                    "mine_source": mine_source_obj.nom,
                    "destinataire": destinataire,
                    "quantite_demandee": int(quantite_demandee),
                    "quantite_en_stock_declaree": int(quantite_en_stock),
                }, actor="workflow PDRC")
                st.rerun()
            except (TypeError, ValueError, LookupError) as exc:
                st.error(str(exc))
        return

    preparation: PreparationCession | None = st.session_state.get("preparation_cession")
    if preparation is None and dossier.demande_cession is not None and dossier.etat is EtatDossier.CESSION_PRETE_A_ENVOYER:
        demande = dossier.demande_cession
        try:
            destinataire = _obtenir_adresse_mine_source(demande.mine_source)
            courriel = generer_courriel_cession(demande, destinataire=destinataire)
            preparation = PreparationCession(
                dossier=dossier,
                tableau_recapitulatif=tuple([{
                    "Description": demande.description,
                    "Code Oracle": demande.code_oracle,
                    "Code SAP": demande.code_sap,
                    "Quantité demandée": demande.quantite_demandee,
                    "Quantité en stock": demande.quantite_en_stock,
                    "Mine source": demande.mine_source,
                }]),
                destinataire=destinataire,
                objet=courriel.objet,
                corps=courriel.corps,
            )
            st.session_state.preparation_cession = preparation
        except Exception as exc:
            st.error(f"Le contact de la mine source n'est pas disponible : {exc}")
            return

    if dossier.etat is EtatDossier.CESSION_PRETE_A_ENVOYER:
        if preparation is None or dossier.demande_cession is None:
            st.error("Les données de la demande de cession ne sont pas disponibles. Reconstituez le dossier avant de poursuivre.")
            return
        st.subheader("Demande de cession prête à transmettre")
        st.dataframe(list(preparation.tableau_recapitulatif), use_container_width=True, hide_index=True)
        if ConfigurationSMTP.depuis_env() is None:
            st.warning("Le compte expéditeur n'est pas configuré. La demande est conservée, mais aucun courriel n'a été envoyé.")
            return
        cle_preview = f"preview_cession_{dossier.identifiant}"
        if cle_preview not in st.session_state:
            demande = dossier.demande_cession
            faits = {
                "reference_dossier": reference_dossier(dossier.identifiant),
                "mine_destination": "Sidi Chennane",
                "mine_source": demande.mine_source,
                "description": demande.description,
                "code_oracle": demande.code_oracle,
                "code_sap": demande.code_sap,
                "quantite_demandee": demande.quantite_demandee,
                "quantite_en_stock_declaree": demande.quantite_en_stock,
            }
            try:
                corps = rediger_courriel_avec_ia(
                    faits_valides=faits,
                    destinataire_role=f"Préparateur / responsable de {demande.mine_source}",
                    objectif="Demande de confirmation de disponibilité et d'accord explicite pour une cession inter-mines",
                )
                source = "IA"
            except Exception:
                corps = preparation.corps
                source = "MODELE_METIER_DE_REPLI"
            st.session_state[cle_preview] = {
                "destinataire": preparation.destinataire,
                "sujet": preparation.objet,
                "corps": corps,
                "source": source,
            }
        preview = st.session_state[cle_preview]
        st.text_input("Mine source", value=dossier.demande_cession.mine_source, disabled=True, key=f"cession_mine_{dossier.identifiant}")
        st.text_input("Destinataire déterminé par la mine source", value=preview["destinataire"], disabled=True, key=f"cession_dest_{dossier.identifiant}")
        st.text_input("Objet", value=preview["sujet"], disabled=True, key=f"cession_subject_{dossier.identifiant}")
        with st.expander("Aperçu du courriel", expanded=False):
            st.text_area("Contenu", value=preview["corps"], height=220, disabled=True, key=f"cession_body_{dossier.identifiant}")
            st.caption("Rédaction IA" if preview["source"] == "IA" else "Modèle métier de repli")
        confirmer = st.checkbox("Je confirme l'envoi de cette demande à la mine source sélectionnée.", key=f"confirm_cession_send_{dossier.identifiant}")
        if st.button("Confirmer et envoyer la demande de cession", type="primary", disabled=not confirmer, key=f"send_cession_{dossier.identifiant}"):
            try:
                message = construire_email(
                    destinataire=preview["destinataire"],
                    expediteur=os.getenv("SMTP_FROM", "").strip() or os.getenv("SMTP_USER", "").strip(),
                    sujet=preview["sujet"], corps=preview["corps"], case_id=dossier.identifiant,
                )
                provider_id = envoyer_email(message)
                obtenir_store().save_mail(
                    case_id=dossier.identifiant, direction="SORTANT",
                    destinataire=preview["destinataire"], sujet=preview["sujet"],
                    corps=preview["corps"], statut="ENVOYE", provider_id=provider_id,
                )
                nouveau = marquer_cession_envoyee(dossier)
                _enregistrer_dossier(nouveau)
                obtenir_store().add_event(dossier.identifiant, "CESSION_COURRIEL_TRANSMIS", {
                    "mine_source": dossier.demande_cession.mine_source,
                    "destinataire": preview["destinataire"],
                    "message_id": provider_id,
                    "source_redaction": preview["source"],
                }, actor="workflow PDRC")
                st.session_state.pop(cle_preview, None)
                st.success("La demande de cession a été acceptée par le serveur de messagerie. Le dossier est en attente de la réponse de la mine source.")
                st.rerun()
            except Exception as exc:
                st.error(f"La demande n'a pas été transmise ({type(exc).__name__}). Le dossier reste en préparation.")
        return

    if dossier.etat is EtatDossier.CESSION_EN_ATTENTE_REPONSE:
        st.info("La demande a été transmise. La cession restera en attente jusqu'à une réponse confirmant explicitement la disponibilité ET l'accord de transfert.")
        _afficher_reponses_dossier(dossier)
        return

    if dossier.etat is EtatDossier.CESSION_VALIDEE:
        st.success("La réponse de la mine source a été vérifiée et enregistrée. La cession est validée dans le workflow.")
        if dossier.demande_cession and dossier.demande_cession.reponse:
            st.write(f"Répondant : {dossier.demande_cession.reponse.repondant}")
            st.write(f"Fonction : {dossier.demande_cession.reponse.fonction or 'Non renseignée'}")
        return

    if dossier.etat is EtatDossier.CESSION_REFUSEE:
        st.error("La réponse de la mine source est négative. La cession n'est pas validée.")
        if dossier.demande_cession and dossier.demande_cession.reponse:
            st.write("Motif / commentaire : " + (dossier.demande_cession.reponse.commentaire or "Non renseigné"))
        return

    st.info(f"État actuel du parcours de cession : {dossier.etat.value}")


def _afficher_recapitulatif_cession(dossier: DossierApprovisionnement) -> None:
    """Affiche les informations enregistrées de la cession en lecture seule."""
    demande = dossier.demande_cession
    if demande is None:
        st.info("Les informations de la demande de cession n'ont pas encore été enregistrées.")
        return
    st.dataframe([{
        "Description": demande.description,
        "Code Oracle": demande.code_oracle or "Non renseigné",
        "Code SAP": demande.code_sap or "Non renseigné",
        "Quantité demandée": demande.quantite_demandee,
        "Quantité en stock": demande.quantite_en_stock,
        "Mine source": demande.mine_source,
    }], use_container_width=True, hide_index=True)


def _afficher_parcours_cession_etape(dossier: DossierApprovisionnement) -> None:
    """Affiche la cession selon l'étape sélectionnée, sans renvoyer au début."""
    _initialiser_navigation_dossier(dossier)
    etape = int(st.session_state.etapes_par_dossier.get(dossier.identifiant, 1))

    if etape == 1:
        st.subheader("Étape 1 — Collecte des informations")
        if dossier.etat is EtatDossier.CESSION_A_COLLECTER:
            _afficher_parcours_cession(dossier)
        else:
            _afficher_recapitulatif_cession(dossier)
            st.info("Les informations de cette demande ont été enregistrées. Cette étape est consultable sans réinitialiser le dossier.")
        return

    if etape == 2:
        st.subheader("Étape 2 — Préparation et transmission")
        if dossier.etat is EtatDossier.CESSION_PRETE_A_ENVOYER:
            _afficher_parcours_cession(dossier)
        else:
            _afficher_recapitulatif_cession(dossier)
            store = obtenir_store()
            courriels = [m for m in store.list_mail(dossier.identifiant, limit=200) if m.get("direction") == "SORTANT"]
            if courriels:
                dernier = courriels[0]
                st.success("La demande de cession a déjà été transmise. Aucun nouvel envoi ne sera déclenché depuis cette étape de consultation.")
                st.write(f"**Objet transmis :** {dernier.get('sujet', '—')}")
                st.caption(f"Destinataire : {dernier.get('destinataire', '—')} · Statut : {dernier.get('statut', '—')}")
            else:
                st.info("La transmission n'a pas encore été enregistrée.")
        return

    if etape == 3:
        st.subheader("Étape 3 — Suivi de la réponse")
        if dossier.etat in {EtatDossier.CESSION_EN_ATTENTE_REPONSE, EtatDossier.CESSION_VALIDEE, EtatDossier.CESSION_REFUSEE}:
            _afficher_parcours_cession(dossier)
        else:
            st.info("Le suivi de la réponse sera disponible après la transmission de la demande.")
        return


# -----------------------------------------------------------------------------
# Point d'entrée de l'application
# -----------------------------------------------------------------------------
def main() -> None:
    _initialiser_session()
    _afficher_entete()

    with st.sidebar:
        st.header("Navigation du dossier")
        st.caption("BUREAU DES MÉTHODES · SIDI CHENNANE")
        dossier_sidebar: DossierApprovisionnement | None = st.session_state.dossier
        if dossier_sidebar is not None:
            st.write(f"Dossier : `{dossier_sidebar.identifiant[:12]}`")
            st.write(f"État : {dossier_sidebar.etat.value.replace('_', ' ')}")
            if st.button("Créer une nouvelle demande", use_container_width=True):
                _reinitialiser_dossier()
                st.rerun()

        if dossier_sidebar is None:
            st.markdown(
                "<div style='padding:.8rem 0;color:#404040;'>"
                "<span style='color:#153D63;font-weight:600;'>ESPACE DE TRAVAIL</span><br>"
                "Création et traitement des demandes"
                "</div>",
                unsafe_allow_html=True,
            )
        st.divider()

    dossier: DossierApprovisionnement | None = st.session_state.dossier
    if dossier is None:
        _afficher_demarrage()
        return

    _initialiser_navigation_dossier(dossier)
    _afficher_resume(dossier)
    st.divider()
    _afficher_navigation_etapes(dossier, "haut")
    st.divider()

    if dossier.procedure.famille_workflow is FamilleWorkflow.CESSION:
        _afficher_parcours_cession_etape(dossier)
    else:
        _afficher_parcours_achat(dossier)

    st.divider()
    _afficher_navigation_etapes(dossier, "bas")


if __name__ == "__main__":
    main()
