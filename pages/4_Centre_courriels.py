from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st
from approvisionnement.presentation import configurer_page, entete
from approvisionnement.identifiants import reference_dossier
from approvisionnement.persistance import obtenir_store
from approvisionnement.workflow_reponses import synchroniser_et_traiter_reponses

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
configurer_page("Centre de courriels", "mail")
entete(
    "Correspondances et suivi des décisions",
    "Historique des transmissions et réponses rattachées aux dossiers PDRC",
)
store = obtenir_store()

st.info("Les demandes hiérarchiques et les demandes de cession sont préparées depuis le parcours du dossier. Cet espace centralise les échanges et les réponses reçues.")

if st.button("Synchroniser les nouvelles réponses", type="primary"):
    try:
        nouvelles = synchroniser_et_traiter_reponses(store, limit=50)
        st.success(f"Synchronisation terminée : {len(nouvelles)} nouveau(x) message(s) récupéré(s).")
        st.rerun()
    except Exception as exc:
        st.error(f"La synchronisation n'a pas abouti ({type(exc).__name__}). Le compte expéditeur/récepteur doit être vérifié par l'administrateur.")

cases = store.list_cases(limit=500)
if not cases:
    st.info("Aucune correspondance : aucun dossier n'est encore enregistré.")
    st.stop()

case_options = [{"case_id": "TOUS", "mine_name": "Tous les dossiers", "procedure_code": "", "statut": ""}] + cases
selected = st.selectbox(
    "Périmètre des correspondances",
    options=case_options,
    format_func=lambda c: "Tous les dossiers" if c["case_id"] == "TOUS" else f"{reference_dossier(c['case_id'])} · {c['procedure_code']} · {c['statut']}",
)
case_id = None if selected["case_id"] == "TOUS" else selected["case_id"]
messages = store.list_mail(case_id=case_id, limit=300)
if not messages:
    st.info("Aucun courriel enregistré pour cette sélection.")
else:
    st.subheader("Historique des correspondances")
    for message in messages:
        direction = "Envoyé" if message.get("direction") == "SORTANT" else "Reçu"
        title = f"{direction} · {message.get('sujet', 'Sans objet')} · {message.get('created_at', '')}"
        with st.expander(title, expanded=False):
            st.write(f"**Dossier :** {reference_dossier(message['case_id']) if message.get('case_id') not in (None, 'NON_RATTACHE') else 'Non rattaché'}")
            st.write(f"**Destinataire / expéditeur :** {message.get('destinataire', '—')}")
            st.write(f"**Statut :** {message.get('statut', '—')}")
            st.write(message.get("corps", ""))
            if message.get("direction") == "ENTRANT" and message.get("case_id") not in (None, "NON_RATTACHE"):
                events = store.list_events(message["case_id"], limit=1000)
                analysis = next((e.get("detail", {}) for e in events if e.get("event_type") in {"REPONSE_CESSION_ANALYSEE_IA", "REPONSE_VALIDATION_ANALYSEE_IA"} and str((e.get("detail", {}) or {}).get("message_id", "")) == str(message.get("provider_id", ""))), None)
                if analysis:
                    st.markdown(f"**Lecture proposée :** {analysis.get('classification', 'À examiner')}")
                    st.caption(analysis.get("explication", ""))
                    if analysis.get("preuve_decision"):
                        st.code(analysis["preuve_decision"])
                    if analysis.get("preuve_disponibilite"):
                        st.markdown("**Preuve de disponibilité :**")
                        st.code(analysis["preuve_disponibilite"])
                    if analysis.get("preuve_accord_transfert"):
                        st.markdown("**Preuve d'accord de transfert :**")
                        st.code(analysis["preuve_accord_transfert"])
                    st.caption("La décision définitive est enregistrée dans le Parcours dossier après vérification humaine.")

st.divider()
