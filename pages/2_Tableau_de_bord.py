from __future__ import annotations
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
import pandas as pd
import streamlit as st
from approvisionnement.presentation import configurer_page, entete
from approvisionnement.persistance import obtenir_store
from approvisionnement.mines import MINES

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
configurer_page("Tableau de bord", "📊")
entete("Tableau de bord opérationnel", "Vue synthétique des demandes, des alertes et des activités")
store=obtenir_store(); cases=store.list_cases(); mails=store.list_mail(limit=1000); analyses=store.list_ai_analyses(limit=1000)
col1,col2,col3,col4=st.columns(4)
col1.metric("Dossiers enregistrés",len(cases))
col2.metric("En attente",sum("ATTENTE" in c["statut"] for c in cases))
col3.metric("Messages tracés",len(mails))
col4.metric("Analyses IA",len(analyses))
st.subheader("Réseau des mines configuré")
st.dataframe([{"Code":m.code,"Mine":m.nom,"Périmètre":m.region,"Rôle":m.role} for m in MINES],use_container_width=True,hide_index=True)
st.subheader("Derniers dossiers enregistrés")
if cases:
    df=pd.DataFrame([{ "Identifiant":c["case_id"],"Mine":c["mine_name"],"Criticité":c["criticite"],"Procédure":c["procedure_code"],"Statut":c["statut"],"Montant (DH)":c["montant_global"] or "—","Mis à jour":c["updated_at"]} for c in cases])
    st.dataframe(df,use_container_width=True,hide_index=True)
else:
    st.info("Aucun dossier n'a encore été enregistré dans la base SQLite. Créez une demande depuis la page principale.")
st.subheader("Activité récente")
if cases:
    recent=[]
    for c in cases[:10]:
        for e in store.list_events(c["case_id"],limit=5):
            recent.append({"Dossier":c["case_id"],"Événement":e["event_type"],"Acteur":e["actor"],"Date":e["created_at"],"Détail":e["detail"]})
    if recent: st.dataframe(pd.DataFrame(recent).sort_values("Date",ascending=False),use_container_width=True,hide_index=True)
