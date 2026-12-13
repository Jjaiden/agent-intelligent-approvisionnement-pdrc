from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st
from approvisionnement.presentation import configurer_page, entete
from approvisionnement.persistance import obtenir_store
from approvisionnement.validation import NiveauValidation
from approvisionnement.contacts_validation import (
    enregistrer_adresses_validation,
    valeur_initiale_contact,
    enregistrer_adresses_cession,
    valeur_initiale_contact_mine_source,
)

configurer_page("Configuration des validations", "✉️")
entete(
    "Destinataires des validations hiérarchiques",
    "Gestion des adresses e-mail utilisées pour les demandes d'examen et de validation des dossiers PDRC",
)
store = obtenir_store()

st.markdown(
    "Les niveaux hiérarchiques restent déterminés automatiquement à partir du montant du dossier. "
    "Cette page permet uniquement de modifier les adresses e-mail destinataires ; elle ne change ni les seuils, "
    "ni le circuit d'approbation."
)

roles = [
    (NiveauValidation.RESPONSABLES_BDM, "Responsable du BDM", "Montant inférieur à 1 MDH", "EMAIL_VALIDATION_BDM"),
    (NiveauValidation.N2, "Responsable N-2", "De 1 MDH à moins de 2 MDH", "EMAIL_VALIDATION_N2"),
    (NiveauValidation.N1, "Responsable N-1", "De 2 MDH à 5 MDH inclus", "EMAIL_VALIDATION_N1"),
    (NiveauValidation.DIRECTEUR_SITE, "Chef de mine / Directeur de Site", "Montant strictement supérieur à 5 MDH", "EMAIL_VALIDATION_DIRECTEUR_SITE"),
]

st.subheader("Adresses par niveau hiérarchique")
st.caption("Vous pouvez saisir plusieurs destinataires en les séparant par un point-virgule ou une virgule.")

for niveau, titre, seuil, env_key in roles:
    with st.container(border=True):
        col_titre, col_seuil = st.columns([2, 1])
        col_titre.markdown(f"**{titre}**")
        col_seuil.caption(seuil)
        valeur = valeur_initiale_contact(niveau, store)
        with st.form(key=f"form_contact_{niveau.value}"):
            emails = st.text_input(
                "Adresse(s) e-mail",
                value=valeur,
                placeholder="prenom.nom@ocpgroup.ma; equipe@ocpgroup.ma",
                help="Une ou plusieurs adresses. Séparez-les par un point-virgule ou une virgule.",
                key=f"input_contact_{niveau.value}",
            )
            col_save, col_source = st.columns([1, 3])
            enregistrer = col_save.form_submit_button("Enregistrer cette adresse", type="primary", use_container_width=True)
            col_source.caption(f"Paramètre : {env_key}")
        if enregistrer:
            try:
                adresses = enregistrer_adresses_validation(niveau, emails, store)
                # Invalider les aperçus non envoyés afin qu'ils utilisent les nouvelles adresses.
                for key in list(st.session_state):
                    if key.startswith(("preview_validation_", "confirm_hier_")):
                        st.session_state.pop(key, None)
                st.success(f"Adresse(s) enregistrée(s) pour {titre} : {' ; '.join(adresses)}")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

st.divider()
st.subheader("Destinataires des demandes de cession")
st.markdown(
    "Configurez les adresses des responsables de chaque mine partenaire. "
    "Lorsqu'une mine est choisie comme source dans une demande de cession, "
    "le courriel est adressé automatiquement aux contacts enregistrés ici."
)
st.caption("Vous pouvez saisir plusieurs adresses par mine, séparées par un point-virgule ou une virgule.")

from approvisionnement.mines import mines_sources, MINE_PRINCIPALE

for mine in mines_sources(MINE_PRINCIPALE):
    with st.container(border=True):
        st.markdown(f"**{mine.nom}**")
        valeur = valeur_initiale_contact_mine_source(mine.code, store)
        with st.form(key=f"form_cession_{mine.code}"):
            emails = st.text_input(
                "Adresse(s) e-mail des responsables",
                value=valeur,
                placeholder="responsable@exemple.ma; copie@exemple.ma",
                help="Ces adresses seront utilisées lorsque cette mine sera sélectionnée comme source de cession.",
                key=f"input_cession_{mine.code}",
            )
            enregistrer = st.form_submit_button(
                "Enregistrer les destinataires", type="primary", use_container_width=True
            )
        if enregistrer:
            try:
                adresses = enregistrer_adresses_cession(mine.code, emails, store)
                for key in list(st.session_state):
                    if key.startswith(("preview_cession_", "confirm_cession_send_")):
                        st.session_state.pop(key, None)
                st.success(f"Destinataires enregistrés pour {mine.nom} : {' ; '.join(adresses)}")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

st.caption(
    "Les adresses déjà définies dans le référentiel des mines et les contacts existants sont conservés "
    "comme valeurs de secours. Une adresse enregistrée dans cette section devient prioritaire."
)

st.divider()
st.subheader("Rappel du circuit automatique")
st.table([
    {"Montant du dossier (DH)": "0 à moins de 1 000 000", "Destinataire": "Responsable du BDM"},
    {"Montant du dossier (DH)": "1 000 000 à moins de 2 000 000", "Destinataire": "Responsable N-2"},
    {"Montant du dossier (DH)": "2 000 000 à 5 000 000 inclus", "Destinataire": "Responsable N-1"},
    {"Montant du dossier (DH)": "Strictement supérieur à 5 000 000", "Destinataire": "Chef de mine / Directeur de Site"},
])
st.caption("Une modification d'adresse s'applique aux prochaines demandes de validation préparées. Les courriels déjà envoyés et leur historique ne sont pas modifiés.")
