"""Composants visuels partagés par les pages Streamlit du prototype."""

import streamlit as st
from .configuration import charger_configuration


def configurer_page(titre: str, icone: str = "📦") -> None:
    charger_configuration()

    st.set_page_config(
        page_title=f"{titre} | Assistant PDRC",
        page_icon=icone,
        layout="wide",
    )

    st.markdown(
        """
        <style>

        /* =====================================================
           TYPOGRAPHIE GÉNÉRALE
           ===================================================== */

        html,
        body,
        [data-testid="stApp"],
        [data-testid="stMarkdownContainer"],
        p,
        li,
        label,
        input,
        textarea,
        select,
        option,
        [data-testid="stWidgetLabel"],
        [data-testid="stCaptionContainer"],
        [data-testid="stMetricValue"],
        [data-testid="stMetricLabel"] {
            font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
            font-size: 10pt !important;
            color: #404040;
        }

        h1,
        h2,
        h3,
        [data-testid="stHeading"] {
            font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
            font-size: 12pt !important;
            color: #404040 !important;
            font-weight: 600 !important;
        }


        /* =====================================================
           STRUCTURE GÉNÉRALE
           ===================================================== */

        [data-testid="stAppViewContainer"] {
            background: #FFFFFF;
        }

        .block-container {
            max-width: 1180px;
            padding-top: 1.7rem;
            padding-bottom: 2.5rem;
        }

        [data-testid="stSidebar"] {
            background: #F5F5F5;
            border-right: 1px solid #BFBFBF;
        }


        /* =====================================================
           BOUTONS PRINCIPAUX
           ===================================================== */

        /* Boutons principaux de l'application */
        button[kind="primary"],
        [data-testid="stBaseButton-primary"] {
            background-color: #153D63 !important;
            border: 1px solid #153D63 !important;
            color: #FFFFFF !important;
            font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
        }

        /* Forcer le texte intérieur des boutons principaux */
        button[kind="primary"] *,
        [data-testid="stBaseButton-primary"] * {
            color: #FFFFFF !important;
            -webkit-text-fill-color: #FFFFFF !important;
            font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
            opacity: 1 !important;
        }


        /* =====================================================
           BOUTONS D'ENREGISTREMENT DES FORMULAIRES
           Exemple : "Enregistrer cette adresse"
           ===================================================== */

        [data-testid="stFormSubmitButton"] button,
        [data-testid="stFormSubmitButton"] [data-testid="stBaseButton-primary"] {
            background-color: #153D63 !important;
            border: 1px solid #153D63 !important;
            color: #FFFFFF !important;
            font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
            opacity: 1 !important;
        }

        /* Texte et éléments internes du bouton */
        [data-testid="stFormSubmitButton"] button *,
        [data-testid="stFormSubmitButton"] [data-testid="stBaseButton-primary"] * {
            color: #FFFFFF !important;
            -webkit-text-fill-color: #FFFFFF !important;
            font-family: "Tw Cen MT", "Trebuchet MS", sans-serif !important;
            opacity: 1 !important;
        }

        /* État au survol */
        [data-testid="stFormSubmitButton"] button:hover,
        [data-testid="stFormSubmitButton"] button:hover *,
        [data-testid="stFormSubmitButton"] [data-testid="stBaseButton-primary"]:hover,
        [data-testid="stFormSubmitButton"] [data-testid="stBaseButton-primary"]:hover * {
            background-color: #1B4A76 !important;
            color: #FFFFFF !important;
            -webkit-text-fill-color: #FFFFFF !important;
            border-color: #1B4A76 !important;
        }

        /* État actif et focus */
        [data-testid="stFormSubmitButton"] button:focus,
        [data-testid="stFormSubmitButton"] button:active,
        [data-testid="stFormSubmitButton"] [data-testid="stBaseButton-primary"]:focus,
        [data-testid="stFormSubmitButton"] [data-testid="stBaseButton-primary"]:active {
            background-color: #153D63 !important;
            color: #FFFFFF !important;
            border-color: #153D63 !important;
        }


        /* =====================================================
           SECTIONS DU PROTOTYPE
           ===================================================== */

        .pdr-section {
            background: #153D63;
            border-radius: 8px;
            padding: 1rem 1.2rem;
            margin-bottom: 1rem;
        }

        .pdr-section h2 {
            color: #FFFFFF !important;
            margin: 0 !important;
        }


        /* =====================================================
           INDICATEURS
           ===================================================== */

        [data-testid="stMetric"] {
            border: 1px solid #D2D2D2;
            border-top: 3px solid #153D63;
            border-radius: 8px;
            padding: 10px;
        }


        /* =====================================================
           ICÔNES STREAMLIT
           ===================================================== */

        .material-symbols-rounded,
        .material-symbols-outlined,
        .material-icons,
        [data-testid="stIconMaterial"] {
            font-family: "Material Symbols Rounded", "Material Icons", sans-serif !important;
        }

        </style>
        """,
        unsafe_allow_html=True,
    )


def entete(titre: str, sous_titre: str) -> None:
    html = (
        '<div style="background:linear-gradient(110deg,#153D63,#1B4A76);'
        'border-radius:9px;padding:1.1rem 1.4rem;margin-bottom:1.1rem;">'

        '<div style="font-family:Tw Cen MT,sans-serif;'
        'color:#BFBFBF;font-size:10pt;">'
        'BUREAU DES MÉTHODES · PDRC · PROTOTYPE MULTI-MINES'
        '</div>'

        '<div style="font-family:Tw Cen MT,sans-serif;'
        'color:#FFFFFF;font-size:12pt;font-weight:700;">'
        f'{titre}'
        '</div>'

        '<div style="font-family:Tw Cen MT,sans-serif;'
        'color:#BFBFBF;font-size:10pt;">'
        f'{sous_titre}'
        '</div>'

        '</div>'
    )

    st.markdown(html, unsafe_allow_html=True)