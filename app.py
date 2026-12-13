from __future__ import annotations

import base64
import sys
from pathlib import Path

from xlsxwriter import color

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st
from approvisionnement.configuration import charger_configuration
from approvisionnement.persistance import obtenir_store
from approvisionnement.mines import MINES

charger_configuration()
st.set_page_config(page_title="Assistant intelligent PDRC", page_icon="⛏️", layout="wide")

image_path = ROOT / "assets" / "reseau_mines_schematic.jpg"
image_uri = ""
if image_path.exists():
    image_uri = "data:image/jpeg;base64," + base64.b64encode(image_path.read_bytes()).decode("ascii")

st.markdown(f"""
<style>
:root {{ --pdr-navy:#153D63; --pdr-grey:#BFBFBF; --pdr-text:#404040; }}
html, body, [data-testid="stApp"], [data-testid="stAppViewContainer"],
p, li, label, input, textarea, select, option,
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"],
[data-testid="stCaptionContainer"], [data-testid="stMetricValue"],
[data-testid="stMetricLabel"] {{
  font-family:"Tw Cen MT","Trebuchet MS",sans-serif !important;
  font-size:10pt !important; color:var(--pdr-text);
}}
h1,h2,h3,[data-testid="stHeading"] {{
  font-family:"Tw Cen MT","Trebuchet MS",sans-serif !important;
  font-size:12pt !important; color:var(--pdr-text) !important;
}}
[data-testid="stAppViewContainer"] {{background:#fff;}}
.block-container {{max-width:1240px;padding-top:1.4rem;padding-bottom:2.5rem;}}
[data-testid="stSidebar"] {{background:#F5F5F5;border-right:1px solid #BFBFBF;}}
button[kind="primary"],[data-testid="stBaseButton-primary"] {{
 background:#153D63 !important;border:1px solid #153D63 !important;color:#BFBFBF !important;
 font-family:"Tw Cen MT",sans-serif !important;font-size:10pt !important;
}}
button[kind="primary"] *,
button[kind="primary"] p,
button[kind="primary"] span {{color: #FFFFFF !important;-webkit-text-fill-color: #FFFFFF !important;font-family: "Tw Cen MT", sans-serif !important;}}.
material-symbols-rounded,.material-symbols-outlined,.material-icons,[data-testid="stIconMaterial"] {{
 font-family:"Material Symbols Rounded","Material Icons",sans-serif !important;
}}
.material-symbols-rounded,.material-symbols-outlined,[data-testid="stIconMaterial"] {{
 color:#153D63 !important;
}}
[data-testid="stPageLink"] a {{
 border:1px solid #D5DDE4 !important;
 border-left:3px solid #153D63 !important;
 border-radius:8px !important;
 background:#F7F9FB !important;
 color:#153D63 !important;
 padding:.62rem .78rem !important;
 text-decoration:none !important;
}}
[data-testid="stPageLink"] a:hover {{
 background:#EEF3F7 !important;
 border-color:#153D63 !important;
}}
[data-testid="stPageLink"] [data-testid="stIconMaterial"] {{
 color:#153D63 !important;
}}
[data-testid="stSidebarNav"] [data-testid="stIconMaterial"] {{
 color:#153D63 !important;
}}
.pdr-hero {{position:relative;overflow:hidden;border-radius:16px;min-height:370px;
 background-image:linear-gradient(90deg,rgba(10,31,51,.92) 0%,rgba(10,31,51,.72) 44%,rgba(10,31,51,.18) 100%),url('{image_uri}');
 background-size:cover;background-position:center;display:flex;align-items:center;padding:2.2rem;margin-bottom:1.2rem;}}
.pdr-copy {{max-width:570px;position:relative;z-index:2;}}
.pdr-kicker {{font-size:10pt;color:#BFBFBF;letter-spacing:.09em;text-transform:uppercase;margin-bottom:.6rem;}}
.pdr-title {{font-size:12pt;font-weight:700;color:#fff;line-height:1.1;margin-bottom:.65rem;}}
.pdr-subtitle {{font-size:10pt;color:#E4EAF0;line-height:1.5;}}
.pdr-dot {{position:absolute;width:10px;height:10px;border-radius:50%;background:#D6F4FF;box-shadow:0 0 0 5px rgba(110,205,245,.18),0 0 22px 6px rgba(110,205,245,.8);animation:pdrpulse 2.8s ease-out infinite;}}
.pdr-dot.d1 {{left:31%;top:41%;}} .pdr-dot.d2 {{left:75%;top:36%;animation-delay:.6s;}}
.pdr-dot.d3 {{left:84%;top:74%;animation-delay:1.2s;}} .pdr-dot.d4 {{left:51%;top:58%;animation-delay:1.8s;}}
@keyframes pdrpulse {{0%{{transform:scale(.9);opacity:.95;}}70%{{transform:scale(1.65);opacity:.35;}}100%{{transform:scale(.9);opacity:.95;}}}}
.pdr-mine-chip {{display:inline-block;border:1px solid #CBD5DE;border-radius:30px;padding:.35rem .7rem;margin:.15rem .25rem .15rem 0;background:#F7F9FB;color:#153D63;font-size:10pt;}}
[data-testid="stMetric"] {{border:1px solid #D5D5D5;border-top:3px solid #153D63;border-radius:8px;padding:10px 12px;}}
</style>
""", unsafe_allow_html=True)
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

store = obtenir_store()
cases = store.list_cases(limit=1000)
open_cases = sum(1 for c in cases if c.get("statut") not in {
    "VALIDATION_APPROUVEE", "VALIDATION_REFUSEE", "CESSION_VALIDEE", "CESSION_REFUSEE"
})
cession_cases = sum(1 for c in cases if c.get("procedure_code") == "CESSION")

st.markdown(f"""
<div class="pdr-hero">
  <span class="pdr-dot d1"></span><span class="pdr-dot d2"></span>
  <span class="pdr-dot d3"></span><span class="pdr-dot d4"></span>
  <div class="pdr-copy">
    <div class="pdr-kicker">Bureau des Méthodes · Mine de Sidi Chennane</div>
    <div class="pdr-title">Assistant intelligent<br>Approvisionnement PDRC</div>
    <div class="pdr-subtitle">Constituer les dossiers, sécuriser les contrôles documentaires et coordonner les validations au sein du réseau des mines.</div>
  </div>
</div>
""", unsafe_allow_html=True)
mine_chips = "".join(f'<span class="pdr-mine-chip">{m.nom}</span>' for m in MINES)
c1, c2, c3 = st.columns(3)
c1.metric("Dossiers enregistrés", len(cases))
c2.metric("Dossiers en cours", open_cases)
c3.metric("Parcours de cession", cession_cases)

st.markdown("### Espaces opérationnels")
st.markdown(
    "Consolidez les demandes, contrôlez les pièces justificatives et suivez les validations depuis un espace opérationnel unique."
)

# Les accès sont présentés dans l'ordre naturel de traitement d'une demande.
def _carte_page(chemin: str, titre: str, description: str, icone: str) -> None:
    with st.container(border=True):
        st.page_link(chemin, label=titre, icon=icone, use_container_width=True)
        st.caption(description)

st.markdown("#### 01 · Préparation et suivi des demandes")
col_a, col_b = st.columns(2, gap="medium")
with col_a:
    _carte_page(
        "pages/1_Parcours_dossier.py",
        "Dossiers d'approvisionnement",
        "Créer une demande, définir sa criticité, déposer le DPRF et constituer les pièces requises.",
        ":material/folder_open:",
    )
with col_b:
    _carte_page(
        "pages/2_Tableau_de_bord.py",
        "Suivi opérationnel",
        "Visualiser les dossiers, les montants calculés, les statuts et les validations en attente.",
        ":material/dashboard:",
    )

st.markdown("#### 02 · Correspondances et paramétrage des validations")
col_c, col_d = st.columns(2, gap="medium")
with col_c:
    _carte_page(
        "pages/4_Centre_courriels.py",
        "Courriers et correspondances",
        "Consulter les transmissions, les réponses reçues et leur rattachement aux dossiers.",
        ":material/mail:",
    )
with col_d:
    _carte_page(
        "pages/3_Configuration_validations.py",
        "Destinataires des validations",
        "Modifier les adresses e-mail des responsables BDM, N-2, N-1 et Chef de mine / Directeur de Site.",
        ":material/contact_mail:",
    )

st.markdown("#### 03 · Traçabilité et rapports")
with st.container():
    _carte_page(
        "pages/6_Historique_et_exports.py",
        "Traçabilité et rapports PDF / Excel",
        "Consulter le journal des opérations et produire un rapport détaillé par dossier.",
        ":material/description:",
    )

st.divider()
st.markdown("### Cycle opérationnel")
steps = st.columns(5)
for col, title, desc in zip(steps,
    ["01 · Cadrage", "02 · Constitution", "03 · Contrôles", "04 · Analyse assistée", "05 · Traçabilité"],
    ["Criticité et procédure applicables.", "DPRF et pièces justificatives du dossier.", "Calculs, seuils et exigences documentaires.", "Analyse des écarts intégrée au parcours.", "Historique complet et rapports PDF / Excel."]):
    with col:
        st.markdown(f"**{title}**")
        st.caption(desc)

