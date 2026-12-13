from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st
import pandas as pd
from approvisionnement.presentation import configurer_page, entete
from approvisionnement.identifiants import reference_dossier
from approvisionnement.persistance import obtenir_store
from approvisionnement.exports import generer_rapport_pdf, generer_rapport_excel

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
configurer_page("Traçabilité et exports", "📑")
entete("Traçabilité des procédures et réalisations", "Historique du dossier, échanges, contrôles et analyses IA — export PDF et Excel")
store = obtenir_store()
cases = store.list_cases(limit=1000)
if not cases:
    st.info("Aucun dossier n'est encore enregistré. Créez un dossier pour constituer son historique.")
    st.stop()

case = st.selectbox("Choisir le dossier à exporter", cases,
    format_func=lambda c: f"{reference_dossier(c['case_id'])} · {c['mine_name']} · criticité {c['criticite']} · {c['statut']}")
case_id = case["case_id"]
payload = case.get("payload", {}) or {}
events = list(reversed(store.list_events(case_id, limit=2000)))
mails = list(reversed(store.list_mail(case_id, limit=2000)))
analyses = list(reversed(store.list_ai_analyses(case_id, limit=500)))

c1,c2,c3,c4 = st.columns(4)
c1.metric("Événements", len(events)); c2.metric("Courriels", len(mails)); c3.metric("Analyses IA", len(analyses)); c4.metric("Pièces déclarées", len(payload.get("documents_fournis", [])))

st.subheader("Synthèse du dossier")
st.dataframe([{
    "Référence": reference_dossier(case.get("case_id", "")), "Mine": case.get("mine_name"),
    "Criticité": case.get("criticite"), "Procédure": case.get("procedure_code"),
    "Statut": case.get("statut"), "Montant global (DH)": case.get("montant_global"),
    "Création": case.get("created_at"), "Mise à jour": case.get("updated_at"),
}], use_container_width=True, hide_index=True)

st.subheader("Journal chronologique")
if events:
    st.dataframe([{"Date": e.get("created_at"), "Événement": e.get("event_type"),
                   "Acteur": e.get("actor"), "Détail": str(e.get("detail", {}))} for e in events],
                 use_container_width=True, hide_index=True)
else:
    st.caption("Aucun événement complémentaire n'est enregistré.")

st.subheader("Générer les rapports de traçabilité")
col_pdf, col_xlsx = st.columns(2)
with col_pdf:
    try:
        pdf_bytes = generer_rapport_pdf(store, case_id)
        st.download_button("Exporter le rapport PDF", pdf_bytes,
            file_name=f"rapport_PDRC_{case_id}.pdf", mime="application/pdf", type="primary", use_container_width=True)
    except Exception as exc:
        st.error(f"Génération PDF impossible : {exc}")
with col_xlsx:
    try:
        xlsx_bytes = generer_rapport_excel(store, case_id)
        st.download_button("Exporter le classeur Excel", xlsx_bytes,
            file_name=f"traceabilite_PDRC_{case_id}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary", use_container_width=True)
    except Exception as exc:
        st.error(f"Génération Excel impossible : {exc}")

