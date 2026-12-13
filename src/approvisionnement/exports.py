"""Exports PDF et Excel de la traçabilité d'un dossier PDRC.

Les rapports sont constitués à partir des données réellement présentes dans
SQLite : dossier, événements, pièces déclarées, courriels et analyses IA.
Aucune donnée absente n'est inventée. Les binaires originaux ne sont pas
archivés dans SQLite et ne sont donc pas intégrés automatiquement aux exports.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
import math
from io import BytesIO
import json
from typing import Any, Mapping
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
import xlsxwriter


NAVY = "153D63"
GREY = "BFBFBF"
DARK = "404040"
LIGHT = "F1F4F7"


def _json_obj(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _cell(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def _mapping(value: Any, label: str = "Valeur") -> dict[str, Any]:
    """Normalise une donnée structurée sans supposer qu'elle est un dict."""
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, str):
        return {"nom": value, "libelle": label}
    return {}


def _list_of_mappings(value: Any, label: str = "Valeur") -> list[dict[str, Any]]:
    """Accepte les listes d'objets et les anciennes listes de chaînes."""
    if not isinstance(value, (list, tuple)):
        return []
    return [_mapping(item, label) for item in value]


def _list_of_values(value: Any) -> list[Any]:
    return list(value) if isinstance(value, (list, tuple)) else ([value] if isinstance(value, str) and value else [])


def _report_data(store: Any, case_id: str) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    dossier = store.get_case(case_id)
    if dossier is None:
        raise ValueError(f"Dossier introuvable : {case_id}")
    events = list(reversed(store.list_events(case_id, limit=2000)))
    mails = list(reversed(store.list_mail(case_id, limit=2000)))
    analyses = list(reversed(store.list_ai_analyses(case_id, limit=500)))
    return dossier, events, mails, analyses


def _details_event(event: Mapping[str, Any]) -> dict[str, Any]:
    return _mapping(event.get("detail"))


def _date_lisible(value: Any) -> str:
    if value in (None, ""):
        return "Date non renseignée"
    texte = str(value)
    try:
        dt = datetime.fromisoformat(texte.replace("Z", "+00:00"))
        try:
            from zoneinfo import ZoneInfo
            dt = dt.astimezone(ZoneInfo("Africa/Casablanca"))
        except Exception:
            pass
        return dt.strftime("%d/%m/%Y à %H:%M")
    except (ValueError, TypeError):
        return texte


def _montant_lisible(value: Any) -> str:
    if value in (None, ""):
        return "Non renseigné"
    try:
        montant = Decimal(str(value).replace("\u00a0", "").replace(" ", "").replace(",", "."))
        if not montant.is_finite():
            return str(value)
        texte = f"{montant:,.2f}".replace(",", " ").replace(".", ",")
        return f"{texte} DH"
    except (InvalidOperation, ValueError, TypeError):
        return str(value)


def _statut_lisible(value: Any) -> str:
    return {
        "EN_ATTENTE_DOCUMENTS": "En attente des documents",
        "DOCUMENTS_COMPLETS": "Dossier complet - pièces reçues",
        "ORIENTE_VALIDATION": "Orienté vers le niveau de validation",
        "VALIDATION_EN_ATTENTE_REPONSE": "En attente de la réponse du valideur",
        "VALIDATION_APPROUVEE": "Validation approuvée",
        "VALIDATION_REFUSEE": "Validation refusée",
        "VALIDATION_COMPLEMENT_REQUIS": "Complément demandé",
        "EN_COURS": "En cours de traitement",
        "BROUILLON": "Brouillon",
        "ANNULE": "Annulé",
    }.get(str(value or ""), str(value or "Non renseigné").replace("_", " ").capitalize())



def _statut_courriel_lisible(value: Any) -> str:
    return {
        "ENVOYE": "Envoyé", "ENVOYÉ": "Envoyé", "RECU": "Reçu", "REÇU": "Reçu",
        "BROUILLON": "Brouillon", "ECHEC": "Échec", "ERREUR": "Erreur d'envoi",
        "EN_ATTENTE": "En attente",
    }.get(str(value or "").upper(), str(value or "Non renseigné").replace("_", " ").capitalize())


def _libelle_anomalie(value: Any) -> str:
    code = str(value or "")
    return {
        "ARTICLE_DUPLIQUE": "Article potentiellement répété",
        "MONTANT_INCOHERENT": "Écart entre les montants",
        "QUANTITE_INCOHERENTE": "Quantité à vérifier",
        "CODE_ARTICLE_MANQUANT": "Code article non renseigné",
    }.get(code, code.replace("_", " ").capitalize() if code else "Point à vérifier")

def _procedure_lisible(value: Any) -> str:
    return {
        "NORMALE": "Procédure normale",
        "ACC": "Achat sur accord-cadre (ACC)",
        "CONSULTATION_RESTREINTE": "Consultation restreinte",
        "GRE_A_GRE": "Gré à gré",
        "AVENANT": "Avenant",
        "CESSION": "Cession",
    }.get(str(value or ""), str(value or "Non renseignée").replace("_", " ").capitalize())


def _niveau_attention_lisible(value: Any) -> str:
    texte = str(value or "Information").replace("_", " ").lower()
    return {
        "bloquant": "Bloquant",
        "avertissement": "À vérifier",
        "warning": "À vérifier",
        "information": "Information",
        "mineur": "Information",
        "majeur": "Important",
        "critique": "Critique",
    }.get(texte, texte.capitalize())


def _nettoyer_reponse_courriel(value: Any, limite: int = 650) -> str:
    """Retire les fils cités courants pour ne garder que la réponse récente."""
    texte = str(value or "").replace("\r", "\n").strip()
    marqueurs = (
        "\nOn ", "\nLe ", "\nDe :", "\nFrom:", "\n-----Original Message-----",
        "\n________________________________", "\n> ",
    )
    positions = [texte.find(m) for m in marqueurs if texte.find(m) >= 0]
    if positions:
        texte = texte[:min(positions)].strip()
    # Enlève les préfixes de réponse les plus fréquents.
    while texte.casefold().startswith(("re:", "tr:")):
        texte = texte.split(":", 1)[-1].strip()
    return texte[:limite] + ("…" if len(texte) > limite else "")



def _libelle_evenement(value: Any) -> str:
    texte = str(value or "")
    return {
        "CHANGEMENT_STATUT": "Statut mis à jour",
        "DOSSIER_CREE": "Dossier créé",
        "DOCUMENTS_IMPORTES": "Documents ajoutés",
        "DOCUMENT_COMPLEMENTAIRE_AJOUTE": "Pièce complémentaire ajoutée",
        "LECTURE_DOCUMENTS": "Lecture des documents",
        "CONTROLE_DPRF": "Contrôle du DPRF",
        "ORIENTATION_CALCULEE_AUTOMATIQUEMENT": "Orientation calculée",
        "ANALYSE_IA_EFFECTUEE": "Analyse documentaire IA",
        "ANALYSE_IA_INDISPONIBLE": "Analyse IA indisponible",
        "COURRIEL_VALIDATION_HIERARCHIQUE_ENVOYE": "Demande de validation envoyée",
        "DEMANDE_VALIDATION_TRANSMISE": "Demande de validation envoyée",
        "REPONSE_VALIDATION_ANALYSEE_IA": "Réponse du valideur",
        "REPONSE_CESSION_ANALYSEE_IA": "Réponse relative à la cession",
        "REPONSE_ANALYSE_INDISPONIBLE": "Réponse à vérifier manuellement",
        "DECISION_HIERARCHIQUE_CONFIRMEE_PAR_PREPARATEUR": "Décision confirmée par le préparateur",
        "DECISION_CESSION_CONFIRMEE_PAR_PREPARATEUR": "Décision de cession confirmée",
        "REPRISE_VALIDATION_APRES_COMPLEMENT": "Reprise de la validation",
        "CONTROLE_CONSOMMATION_3_ANS": "Contrôle de consommation",
        "CONTROLE_AVENANT": "Contrôle de l'avenant",
        "GESTION_PIECES_MODIFIEE": "Pièces du dossier modifiées",
        "DOCUMENT_REMPLACE": "Document remplacé",
        "TOUTES_PIECES_SUPPRIME": "Pièces supprimées",
        "CESSION_DEMANDE_PREPAREE": "Demande de cession préparée",
        "CESSION_COURRIEL_TRANSMIS": "Demande de cession envoyée",
    }.get(texte, texte.replace("_", " ").capitalize())

def _resume_evenement(event: Mapping[str, Any]) -> str:
    """Transforme les événements techniques en phrases compréhensibles."""
    type_evt = str(event.get("event_type", ""))
    detail = _details_event(event)
    if type_evt == "CHANGEMENT_STATUT":
        avant = _statut_lisible(detail.get("ancien_statut")) if detail.get("ancien_statut") else "Création"
        apres = _statut_lisible(detail.get("nouveau_statut"))
        return f"Statut du dossier : {avant} → {apres}."
    if type_evt == "DOSSIER_CREE":
        return f"Dossier créé. Criticité : {detail.get('criticite', 'non renseignée')}. Procédure : {_procedure_lisible(detail.get('procedure'))}."
    if type_evt == "DOCUMENTS_IMPORTES":
        docs = _list_of_mappings(detail.get("documents"), "Pièce")
        noms = [str(x.get("nom") or x.get("type") or "Document") for x in docs]
        return "Documents ajoutés : " + (", ".join(noms) if noms else "import effectué") + "."
    if type_evt == "DOCUMENT_COMPLEMENTAIRE_AJOUTE":
        docs = _list_of_mappings(detail.get("documents"), "Pièce")
        noms = [str(x.get("nom") or x.get("type") or "Document") for x in docs]
        return "Pièce complémentaire ajoutée : " + (", ".join(noms) if noms else "ajout enregistré") + "."
    if type_evt == "LECTURE_DOCUMENTS":
        nb = detail.get("extractions_reussies", 0)
        return f"Lecture des documents terminée : {nb} extraction(s) réussie(s)."
    if type_evt == "CONTROLE_DPRF":
        bloquants = detail.get("nombre_bloquants", 0)
        avert = detail.get("nombre_avertissements", 0)
        return f"Contrôle du DPRF : {bloquants} anomalie(s) bloquante(s), {avert} avertissement(s)."
    if type_evt == "ORIENTATION_CALCULEE_AUTOMATIQUEMENT":
        return f"Orientation calculée automatiquement : {detail.get('niveau') or 'niveau non précisé'} pour {_montant_lisible(detail.get('montant_global_dh'))}."
    if type_evt == "ANALYSE_IA_EFFECTUEE":
        return f"Analyse documentaire IA réalisée : {detail.get('nombre_constats', 0)} constat(s) relevé(s)."
    if type_evt == "ANALYSE_IA_INDISPONIBLE":
        return "Analyse documentaire IA non réalisée : le service IA n'a pas répondu. Les contrôles automatiques Python restent disponibles."
    if type_evt == "ANALYSE_IA_LANCEE_DANS_PARCOURS":
        return "Analyse documentaire IA enregistrée dans le parcours."
    if type_evt == "COURRIEL_VALIDATION_HIERARCHIQUE_ENVOYE" or type_evt == "DEMANDE_VALIDATION_TRANSMISE":
        dest = detail.get("destinataires") or []
        if isinstance(dest, str):
            dest = [dest]
        niveau = detail.get("niveau")
        return f"Demande de validation envoyée{(' au niveau ' + str(niveau)) if niveau else ''}{(' à ' + ', '.join(map(str, dest))) if dest else ''}."
    if type_evt in {"REPONSE_VALIDATION_ANALYSEE_IA", "REPONSE_CESSION_ANALYSEE_IA"}:
        classe = str(detail.get("classification") or "AMBIGUE")
        libelle = {"APPROUVEE": "réponse interprétée comme favorable", "REFUSEE": "réponse interprétée comme un refus", "COMPLEMENT_REQUIS": "complément demandé", "AMBIGUE": "réponse ambiguë"}.get(classe, classe.replace("_", " ").lower())
        preuve = str(detail.get("preuve_decision") or detail.get("preuve_accord_transfert") or "").strip()
        return f"Réponse du valideur analysée : {libelle}." + (f" Extrait : « {preuve[:220]} »" if preuve else "")
    if type_evt == "REPONSE_ANALYSE_INDISPONIBLE":
        return "La réponse reçue n'a pas pu être classée automatiquement ; une vérification manuelle est nécessaire."
    if type_evt == "DECISION_HIERARCHIQUE_CONFIRMEE_PAR_PREPARATEUR":
        return "Décision proposée par l'analyse confirmée par le préparateur après vérification."
    if type_evt == "DECISION_CESSION_CONFIRMEE_PAR_PREPARATEUR":
        return "Décision relative à la cession confirmée par le préparateur."
    if type_evt == "REPRISE_VALIDATION_APRES_COMPLEMENT":
        return "Le circuit de validation a repris après réception d'un complément."
    if type_evt == "CONTROLE_CONSOMMATION_3_ANS":
        return "Contrôle de l'évolution de la consommation sur trois exercices réalisé."
    if type_evt == "CONTROLE_AVENANT":
        return "Contrôle des éléments de l'avenant réalisé."
    if type_evt == "GESTION_PIECES_MODIFIEE":
        return "La liste des pièces du dossier a été modifiée."
    if type_evt == "DOCUMENT_REMPLACE":
        return "Un document du dossier a été remplacé."
    if type_evt == "TOUTES_PIECES_SUPPRIME":
        return "Les pièces du dossier ont été supprimées."
    if type_evt == "CESSION_DEMANDE_PREPAREE":
        return "La demande de cession a été préparée."
    if type_evt == "CESSION_COURRIEL_TRANSMIS":
        return "La demande relative à la cession a été envoyée par courriel."
    return type_evt.replace("_", " ").capitalize() + "."


def _p(value: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(value or "—")).replace("\n", "<br/>"), style)


def generer_rapport_pdf(store: Any, case_id: str) -> bytes:
    """Génère un rapport de lecture métier : synthèse, contrôles, décisions et chronologie."""
    dossier, events, mails, analyses = _report_data(store, case_id)
    payload = _json_obj(dossier.get("payload"))
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=16*mm, leftMargin=16*mm,
        topMargin=15*mm, bottomMargin=17*mm,
        title=f"Rapport de traitement PDRC - {case_id}",
        author="Assistant intelligent PDRC - Prototype",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="PDRTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=colors.HexColor("#"+NAVY), alignment=TA_LEFT, spaceAfter=2*mm))
    styles.add(ParagraphStyle(name="PDRSub", parent=styles["BodyText"], fontName="Helvetica", fontSize=9, leading=12, textColor=colors.HexColor("#66717C"), spaceAfter=4*mm))
    styles.add(ParagraphStyle(name="PDRH2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=colors.HexColor("#"+NAVY), spaceBefore=5*mm, spaceAfter=2.5*mm, keepWithNext=True))
    styles.add(ParagraphStyle(name="PDRH3", parent=styles["Heading3"], fontName="Helvetica-Bold", fontSize=9.5, leading=12, textColor=colors.HexColor("#"+DARK), spaceBefore=2*mm, spaceAfter=1*mm, keepWithNext=True))
    styles.add(ParagraphStyle(name="PDRBody", parent=styles["BodyText"], fontName="Helvetica", fontSize=9.2, leading=13, textColor=colors.HexColor("#"+DARK), spaceAfter=1.8*mm))
    styles.add(ParagraphStyle(name="PDRSmall", parent=styles["BodyText"], fontName="Helvetica", fontSize=8.2, leading=10.5, textColor=colors.HexColor("#"+DARK), spaceAfter=1*mm))
    styles.add(ParagraphStyle(name="PDRLabel", parent=styles["BodyText"], fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.HexColor("#"+NAVY)))
    styles.add(ParagraphStyle(name="PDRTableHeader", parent=styles["BodyText"], fontName="Helvetica-Bold", fontSize=7.8, leading=10, textColor=colors.white))
    styles.add(ParagraphStyle(name="PDRCallout", parent=styles["BodyText"], fontName="Helvetica-Bold", fontSize=10, leading=14, textColor=colors.HexColor("#"+DARK), spaceAfter=1*mm))

    def section(title: str) -> None:
        story.append(Paragraph(escape(title), styles["PDRH2"]))

    story: list[Any] = []
    status = _statut_lisible(dossier.get("statut"))
    story.append(Paragraph("RAPPORT DE TRAITEMENT DU DOSSIER", styles["PDRTitle"]))
    story.append(Paragraph(f"Dossier PDRC {escape(str(case_id))} · Généré le {_date_lisible(datetime.now().astimezone().isoformat())}", styles["PDRSub"]))

    # Bandeau de résultat immédiatement compréhensible.
    status_color = colors.HexColor("#E8F2EA") if "approuvée" in status.lower() else colors.HexColor("#F1F4F7")
    status_table = Table([[Paragraph("SITUATION ACTUELLE", styles["PDRLabel"]), Paragraph(escape(status), styles["PDRCallout"])]], colWidths=[42*mm, 132*mm])
    status_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), status_color), ("BOX", (0,0), (-1,-1), .6, colors.HexColor("#C8D5DF")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"), ("LEFTPADDING", (0,0), (-1,-1), 8), ("RIGHTPADDING", (0,0), (-1,-1), 8),
        ("TOPPADDING", (0,0), (-1,-1), 7), ("BOTTOMPADDING", (0,0), (-1,-1), 7),
    ]))
    story.append(status_table)

    # Données essentielles du dossier.
    section("1. Fiche du dossier")
    summary = [
        ["Mine / site", str(dossier.get("mine_name") or "Non renseigné"), "Montant total", _montant_lisible(dossier.get("montant_global"))],
        ["Procédure", _procedure_lisible(dossier.get("procedure_code")), "Criticité", str(dossier.get("criticite") or "Non renseignée")],
        ["Créé le", _date_lisible(dossier.get("created_at")), "Mis à jour le", _date_lisible(dossier.get("updated_at"))],
    ]
    summary_tbl = Table([[ _p(c, styles["PDRLabel"] if i in (0,2) else styles["PDRBody"]) for i,c in enumerate(row)] for row in summary], colWidths=[29*mm, 58*mm, 29*mm, 58*mm])
    summary_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), colors.HexColor("#EEF2F5")), ("BACKGROUND", (2,0), (2,-1), colors.HexColor("#EEF2F5")),
        ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#D5DADF")), ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING", (0,0), (-1,-1), 6), ("RIGHTPADDING", (0,0), (-1,-1), 6),
        ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 5),
    ]))
    story.append(summary_tbl)

    # Données métiers directement exploitables.
    dprf_events = [e for e in events if e.get("event_type") == "CONTROLE_DPRF"]
    read_events = [e for e in events if e.get("event_type") == "LECTURE_DOCUMENTS"]
    orientation_events = [e for e in events if e.get("event_type") == "ORIENTATION_CALCULEE_AUTOMATIQUEMENT"]
    section("2. Résultat des contrôles")
    if dprf_events:
        d = _details_event(dprf_events[-1])
        bloquants = int(d.get("nombre_bloquants") or 0)
        avertissements = int(d.get("nombre_avertissements") or 0)
        controle_status = str(d.get("statut") or "Contrôle effectué")
        control_data = [
            [_p("Contrôle DPRF", styles["PDRLabel"]), _p(controle_status, styles["PDRBody"])],
            [_p("Anomalies bloquantes", styles["PDRLabel"]), _p(str(bloquants), styles["PDRBody"])],
            [_p("Avertissements", styles["PDRLabel"]), _p(str(avertissements), styles["PDRBody"])],
        ]
        ct = Table(control_data, colWidths=[58*mm, 116*mm])
        ct.setStyle(TableStyle([("GRID",(0,0),(-1,-1),.35,colors.HexColor("#D5DADF")),("BACKGROUND",(0,0),(0,-1),colors.HexColor("#EEF2F5")),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("PADDING",(0,0),(-1,-1),5)]))
        story.append(ct)
        detail = d.get("anomalies", [])
        anomalies = _list_of_mappings(detail, "Anomalie")
        if anomalies:
            story.append(Paragraph("Points relevés pendant le contrôle", styles["PDRH3"]))
            for idx, item in enumerate(anomalies, 1):
                niveau = _niveau_attention_lisible(item.get("Niveau") or item.get("niveau_attention"))
                titre = _libelle_anomalie(item.get("Code") or item.get("titre") or f"Point {idx}")
                constat = item.get("Constat") or item.get("description") or item.get("message") or "Aucun détail disponible."
                lignes = item.get("Lignes concernées") or item.get("lignes_concernees")
                extra = f" Lignes concernées : {lignes}." if lignes else ""
                story.append(Paragraph(f"<b>{idx}. {escape(str(titre))} ({escape(niveau)})</b> - {escape(str(constat))}{escape(extra)}", styles["PDRBody"]))
        else:
            story.append(Paragraph("Aucune anomalie détaillée n'a été enregistrée par le contrôle DPRF.", styles["PDRBody"]))
    else:
        story.append(Paragraph("Aucun résultat de contrôle DPRF n'est enregistré dans l'historique du dossier.", styles["PDRBody"]))

    # Calcul et cohérence du montant issus de l'extraction.
    financial_rows = []
    for event in read_events:
        dd = _details_event(event)
        for analyse in _list_of_mappings(dd.get("analyses_dprf"), "Analyse DPRF"):
            if analyse.get("montant_calcule") not in (None, ""):
                financial_rows.append(analyse)
    if financial_rows:
        fin = financial_rows[-1]
        story.append(Paragraph("Vérification du montant", styles["PDRH3"]))
        coherent = fin.get("montants_coherents")
        resultat_fin = "Montants cohérents" if coherent is True else ("Écart à examiner" if coherent is False else "Cohérence non déterminée")
        fin_data = [
            ["Montant calculé à partir des lignes", _montant_lisible(fin.get("montant_calcule"))],
            ["Montant déclaré dans le DPRF", _montant_lisible(fin.get("montant_declare"))],
            ["Écart constaté", _montant_lisible(fin.get("ecart"))],
            ["Conclusion", resultat_fin],
        ]
        ft = Table([[_p(x, styles["PDRLabel"] if i == 0 else styles["PDRBody"]) for i,x in enumerate(row)] for row in fin_data], colWidths=[87*mm, 87*mm])
        ft.setStyle(TableStyle([("GRID",(0,0),(-1,-1),.35,colors.HexColor("#D5DADF")),("BACKGROUND",(0,0),(0,-1),colors.HexColor("#EEF2F5")),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("PADDING",(0,0),(-1,-1),5)]))
        story.append(ft)

    # Orientation hiérarchique.
    if orientation_events:
        orient = _details_event(orientation_events[-1])
        story.append(Paragraph("Circuit de validation", styles["PDRH3"]))
        story.append(Paragraph(f"Le montant du dossier a conduit à l'orientation vers : <b>{escape(str(orient.get('niveau') or 'Niveau non précisé'))}</b>. Le montant pris en compte est <b>{escape(_montant_lisible(orient.get('montant_global_dh')))}</b>.", styles["PDRBody"]))

    # Pièces fournies / manquantes : liste lisible, une ligne par document.
    section("3. Documents reçus")
    supplied = _list_of_values(payload.get("documents_fournis"))
    missing = _list_of_values(payload.get("documents_manquants"))
    doc_rows: list[list[Any]] = [["Document", "Résultat de lecture", "Taille"]]
    metas = _list_of_mappings(_list_of_values(payload.get("documents_meta")) + _list_of_values(payload.get("documents_complementaires_meta")), "Pièce")
    extracted_by_name: dict[str, dict[str, Any]] = {}
    for event in read_events:
        dd = _details_event(event)
        for item in _list_of_mappings(dd.get("extractions"), "Extraction"):
            extracted_by_name[str(item.get("nom") or item.get("document") or "")] = item
    seen_names: set[str] = set()
    for meta in metas:
        nom = str(meta.get("nom") or meta.get("libelle") or "Document")
        seen_names.add(nom)
        extraction = extracted_by_name.get(nom, {})
        if extraction.get("erreur"):
            lecture = "Lecture impossible : " + str(extraction.get("erreur"))[:120]
        elif extraction:
            lecture = "Texte extrait" + (" - extraction partielle" if extraction.get("tronque") else " - extraction complète")
        else:
            lecture = "Document enregistré"
        taille = meta.get("taille_octets")
        doc_rows.append([nom, lecture, f"{taille} octets" if taille not in (None, "") else "Non précisée"])
    for event in events:
        if event.get("event_type") == "DOCUMENTS_IMPORTES":
            for meta in _list_of_mappings(_details_event(event).get("documents"), "Pièce"):
                nom = str(meta.get("nom") or meta.get("type") or "Document")
                if nom in seen_names:
                    continue
                seen_names.add(nom)
                extraction = extracted_by_name.get(nom, {})
                lecture = "Texte extrait" if extraction and not extraction.get("erreur") else ("Lecture à vérifier" if extraction else "Document enregistré")
                taille = meta.get("taille_octets")
                doc_rows.append([nom, lecture, f"{taille} octets" if taille not in (None, "") else "Non précisée"])
    if len(doc_rows) == 1 and supplied:
        for item in supplied:
            doc_rows.append([str(item), "Pièce déclarée fournie", "Non précisée"])
    if len(doc_rows) > 1:
        wrapped = [[_p(c, styles["PDRTableHeader"] if r == 0 else styles["PDRSmall"]) for c in row] for r,row in enumerate(doc_rows)]
        dt = Table(wrapped, colWidths=[83*mm, 66*mm, 25*mm], repeatRows=1)
        dt.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#"+NAVY)),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#D5DADF")),("VALIGN",(0,0),(-1,-1),"TOP"),("PADDING",(0,0),(-1,-1),5)]))
        story.append(dt)
    else:
        story.append(Paragraph("Aucun nom de document n'est enregistré dans les métadonnées du dossier.", styles["PDRBody"]))
    if missing:
        story.append(Paragraph("<b>Pièces encore manquantes :</b> " + escape(", ".join(map(str, missing))), styles["PDRBody"]))
    elif supplied or metas or doc_rows:
        story.append(Paragraph("Aucune pièce manquante n'est signalée dans les données enregistrées.", styles["PDRSmall"]))

    # Les échanges commencent sur une nouvelle page pour ne pas séparer
    # l'historique des messages de la lecture de la réponse et de la décision.
    story.append(PageBreak())
    # Courriels : historique synthétique et non répétitif.
    section("4. Échanges de validation")
    if mails:
        mail_rows: list[list[Any]] = [["Date", "Échange", "Adresse", "Objet / contenu utile", "Statut"]]
        for m in mails:
            direction = str(m.get("direction") or "")
            sens = "Envoyé" if direction.upper() == "SORTANT" else "Réponse reçue" if direction.upper() == "ENTRANT" else direction.capitalize()
            contenu = str(m.get("sujet") or "")
            if direction.upper() == "ENTRANT":
                extrait = _nettoyer_reponse_courriel(m.get("corps"), 260)
                if extrait:
                    contenu = (contenu + "\n" if contenu else "") + extrait
            mail_rows.append([_date_lisible(m.get("created_at")), sens, str(m.get("destinataire") or ""), contenu, _statut_courriel_lisible(m.get("statut"))])
        wrapped = [[_p(c, styles["PDRTableHeader"] if r == 0 else styles["PDRSmall"]) for c in row] for r,row in enumerate(mail_rows)]
        mt = Table(wrapped, colWidths=[28*mm, 24*mm, 38*mm, 67*mm, 17*mm], repeatRows=1)
        mt.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#"+NAVY)),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#D5DADF")),("VALIGN",(0,0),(-1,-1),"TOP"),("PADDING",(0,0),(-1,-1),4)]))
        story.append(mt)
    else:
        story.append(Paragraph("Aucun courriel lié à ce dossier n'est enregistré.", styles["PDRBody"]))

    response_events = [e for e in events if e.get("event_type") in {"REPONSE_VALIDATION_ANALYSEE_IA", "REPONSE_CESSION_ANALYSEE_IA", "REPONSE_ANALYSE_INDISPONIBLE"}]
    decision_events = [e for e in events if e.get("event_type") in {"DECISION_HIERARCHIQUE_CONFIRMEE_PAR_PREPARATEUR", "DECISION_CESSION_CONFIRMEE_PAR_PREPARATEUR"}]
    if response_events:
        rd = _details_event(response_events[-1])
        classe = str(rd.get("classification") or "AMBIGUE")
        classe_text = {"APPROUVEE": "Réponse interprétée comme favorable", "REFUSEE": "Réponse interprétée comme un refus", "COMPLEMENT_REQUIS": "Complément demandé", "AMBIGUE": "Réponse ambiguë"}.get(classe, classe.replace("_", " ").capitalize())
        decision_block: list[Any] = [Paragraph(f"<b>Lecture de la réponse :</b> {escape(classe_text)}.", styles["PDRBody"])]
        preuve = rd.get("preuve_decision") or rd.get("preuve_accord_transfert")
        if preuve:
            decision_block.append(Paragraph(f"<b>Extrait utile :</b> « {escape(str(preuve)[:400])} »", styles["PDRBody"]))
        explication = rd.get("explication")
        if explication:
            decision_block.append(Paragraph(escape(str(explication)), styles["PDRSmall"]))
        if decision_events:
            decision_block.append(Paragraph("<b>Contrôle humain :</b> le préparateur a confirmé la décision dans l'application.", styles["PDRBody"]))
        else:
            decision_block.append(Paragraph("<b>Contrôle humain :</b> la décision proposée doit être vérifiée et confirmée par un responsable habilité.", styles["PDRBody"]))
        story.append(KeepTogether(decision_block))

    # Analyse documentaire IA : distinguer clairement indisponibilité et absence d'analyse.
    section("5. Analyse documentaire par intelligence artificielle")
    if analyses:
        for idx, a in enumerate(analyses, 1):
            result = _json_obj(a.get("resultat"))
            resume = result.get("resume")
            statut_ia = str(result.get("statut") or "Analyse enregistrée").replace("_", " ").capitalize()
            story.append(Paragraph(f"<b>Analyse {idx} :</b> {escape(statut_ia)} · {_date_lisible(a.get('created_at'))}.", styles["PDRBody"]))
            if resume:
                story.append(Paragraph(escape(str(resume)), styles["PDRBody"]))
            constats = _list_of_mappings(result.get("constats"), "Constat")
            if constats:
                for n, c in enumerate(constats, 1):
                    niveau = _niveau_attention_lisible(c.get("niveau_attention"))
                    story.append(Paragraph(f"<b>{n}. {escape(str(c.get('titre') or 'Point relevé'))} - {escape(niveau)}</b>", styles["PDRBody"]))
                    if c.get("description"):
                        story.append(Paragraph(escape(str(c.get("description"))), styles["PDRBody"]))
                    if c.get("recommandation"):
                        story.append(Paragraph("<b>Action proposée :</b> " + escape(str(c.get("recommandation"))), styles["PDRBody"]))
                    preuves = _list_of_mappings(c.get("preuves"), "Preuve")
                    for preuve in preuves:
                        source = preuve.get("id_source") or preuve.get("type_source") or "Document"
                        extrait = preuve.get("extrait")
                        if extrait:
                            story.append(Paragraph(f"<i>Source : {escape(str(source))} - {escape(str(extrait)[:260])}</i>", styles["PDRSmall"]))
            else:
                story.append(Paragraph("Aucun point particulier n'a été détaillé par l'analyse IA.", styles["PDRSmall"]))
            limites = _list_of_values(result.get("limites"))
            if limites:
                story.append(Paragraph("<b>Limites signalées :</b> " + escape("; ".join(map(str, limites))), styles["PDRSmall"]))
            story.append(Paragraph("Cette analyse constitue une aide à la lecture ; elle ne remplace pas les contrôles métier ni la décision d'un responsable.", styles["PDRSmall"]))
    else:
        unavailable = [e for e in events if e.get("event_type") == "ANALYSE_IA_INDISPONIBLE"]
        if unavailable:
            reason = _details_event(unavailable[-1]).get("raison", "indisponibilité du service")
            reason_txt = "Le fournisseur d'IA a atteint une limite temporaire d'utilisation." if "Limite" in str(reason) else "Le service d'analyse IA n'a pas pu traiter les documents."
            story.append(Paragraph(f"<b>Analyse IA non réalisée.</b> {reason_txt}", styles["PDRBody"]))
            story.append(Paragraph("Les contrôles automatiques Python, notamment la lecture du DPRF et le calcul des montants, ont toutefois été exécutés lorsqu'ils sont indiqués dans la section 2. L'absence d'analyse IA ne signifie donc pas que le dossier n'a fait l'objet d'aucun contrôle.", styles["PDRBody"]))
        else:
            story.append(Paragraph("Aucun résultat d'analyse documentaire IA n'est enregistré pour ce dossier.", styles["PDRBody"]))

    # Chronologie lisible : descriptions, pas de JSON brut.
    section("6. Chronologie du traitement")
    if events:
        timeline_rows: list[list[Any]] = [["Date", "Étape", "Ce qui s'est passé"]]
        for event in events:
            type_evt = str(event.get("event_type", ""))
            if type_evt in {"COURRIEL_VALIDATION_HIERARCHIQUE_ENVOYE", "DEMANDE_VALIDATION_TRANSMISE"}:
                # Une seule ligne de transmission si les deux événements décrivent le même envoi.
                if type_evt == "COURRIEL_VALIDATION_HIERARCHIQUE_ENVOYE" and any(x.get("event_type") == "DEMANDE_VALIDATION_TRANSMISE" for x in events):
                    continue
            timeline_rows.append([_date_lisible(event.get("created_at")), _libelle_evenement(type_evt), _resume_evenement(event)])
        wrapped = [[_p(c, styles["PDRTableHeader"] if r == 0 else styles["PDRSmall"]) for c in row] for r,row in enumerate(timeline_rows)]
        tt = Table(wrapped, colWidths=[34*mm, 48*mm, 92*mm], repeatRows=1)
        tt.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#"+NAVY)),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#D5DADF")),("VALIGN",(0,0),(-1,-1),"TOP"),("PADDING",(0,0),(-1,-1),4)]))
        story.append(tt)
    else:
        story.append(Paragraph("Aucun événement n'est enregistré pour ce dossier.", styles["PDRBody"]))

    section("7. À retenir")
    conclusion = f"Le dossier est actuellement au statut : {status.lower()}. "
    if orientation_events:
        conclusion += f"Il a été orienté vers {str(_details_event(orientation_events[-1]).get('niveau') or 'le niveau de validation indiqué')}. "
    if dprf_events:
        dlast = _details_event(dprf_events[-1])
        if int(dlast.get("nombre_bloquants") or 0) == 0:
            conclusion += "Le contrôle DPRF ne signale aucune anomalie bloquante. "
        else:
            conclusion += f"Le contrôle DPRF signale {dlast.get('nombre_bloquants')} anomalie(s) bloquante(s). "
    if not analyses and any(e.get("event_type") == "ANALYSE_IA_INDISPONIBLE" for e in events):
        conclusion += "L'analyse documentaire IA est restée indisponible et n'a pas contribué à la décision."
    story.append(Paragraph(escape(conclusion), styles["PDRBody"]))
    story.append(Paragraph("Les informations de ce rapport proviennent des données enregistrées dans l'application. Les documents originaux ne sont pas intégrés au PDF. Les interprétations automatiques doivent être contrôlées par un utilisateur habilité ; seule une décision humaine confirmée fait foi.", styles["PDRSmall"]))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#"+GREY))
        canvas.line(16*mm, 13*mm, A4[0]-16*mm, 13*mm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#"+DARK))
        canvas.drawString(16*mm, 8*mm, "Assistant intelligent PDRC · Rapport de traitement")
        canvas.drawRightString(A4[0]-16*mm, 8*mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()

def generer_rapport_excel(store: Any, case_id: str) -> bytes:
    dossier, events, mails, analyses = _report_data(store, case_id)
    payload = _json_obj(dossier.get("payload"))
    buffer = BytesIO()
    wb = xlsxwriter.Workbook(buffer, {"in_memory": True})
    fmt_title = wb.add_format({"bold": True, "font_name": "Tw Cen MT", "font_size": 14, "font_color": "#FFFFFF", "bg_color": "#"+NAVY, "valign": "vcenter"})
    fmt_head = wb.add_format({"bold": True, "font_name": "Tw Cen MT", "font_color": "#FFFFFF", "bg_color": "#"+NAVY, "border": 1, "text_wrap": True})
    fmt_label = wb.add_format({"bold": True, "font_name": "Tw Cen MT", "font_color": "#"+NAVY, "bg_color": "#EEF2F5", "border": 1})
    fmt_text = wb.add_format({"font_name": "Tw Cen MT", "font_size": 10, "font_color": "#"+DARK, "valign": "top", "text_wrap": True, "border": 1})
    fmt_num = wb.add_format({"font_name": "Tw Cen MT", "font_size": 10, "font_color": "#"+DARK, "num_format": "#,##0.##;[Red]-#,##0.##;–", "valign": "top", "border": 1})
    fmt_money = wb.add_format({"font_name": "Tw Cen MT", "font_size": 10, "font_color": "#"+DARK, "num_format": "#,##0.00 \"DH\";[Red]-#,##0.00 \"DH\";–", "valign": "top", "border": 1})

    sh = wb.add_worksheet("Synthese")
    sh.merge_range("A1:D1", "RAPPORT DE TRAÇABILITÉ — DOSSIER PDRC", fmt_title)
    sh.set_row(0, 26)
    infos = [
        ("Identifiant", dossier.get("case_id")), ("Mine", dossier.get("mine_name")),
        ("Criticité", dossier.get("criticite")), ("Procédure", dossier.get("procedure_code")),
        ("Statut", dossier.get("statut")), ("Montant global", dossier.get("montant_global")),
        ("Créé le", dossier.get("created_at")), ("Mis à jour le", dossier.get("updated_at")),
        ("Pièces fournies", ", ".join(map(str, payload.get("documents_fournis", [])))),
        ("Pièces manquantes", ", ".join(map(str, payload.get("documents_manquants", [])))),
    ]
    for r, (label, value) in enumerate(infos, start=2):
        sh.write(r, 0, label, fmt_label)
        if label == "Montant global" and value not in (None, ""):
            try:
                montant = Decimal(str(value).replace("\u00a0", "").replace(" ", "").replace(",", "."))
                if montant.is_finite():
                    sh.merge_range(r, 1, r, 3, float(montant), fmt_money)
                else:
                    sh.merge_range(r, 1, r, 3, _cell(value), fmt_text)
            except (InvalidOperation, ValueError, TypeError):
                sh.merge_range(r, 1, r, 3, _cell(value), fmt_text)
        else:
            sh.merge_range(r, 1, r, 3, _cell(value), fmt_text)
    sh.set_column("A:A", 24); sh.set_column("B:D", 26); sh.freeze_panes(2, 0)

    def write_sheet(name: str, headers: list[str], rows: list[list[Any]], widths: list[int]):
        ws = wb.add_worksheet(name)
        ws.freeze_panes(1, 0); ws.autofilter(0, 0, max(0, len(rows)), len(headers)-1)
        for col, header in enumerate(headers): ws.write(0, col, header, fmt_head)
        for r, row in enumerate(rows, start=1):
            for c, val in enumerate(row):
                if isinstance(val, bool):
                    ws.write_boolean(r, c, val, fmt_text)
                elif isinstance(val, (int, float, Decimal)) and not isinstance(val, bool):
                    numeric = float(val)
                    if math.isfinite(numeric):
                        ws.write_number(r, c, numeric, fmt_num)
                    else:
                        ws.write_string(r, c, _cell(val), fmt_text)
                else:
                    # Les codes SAP/Oracle et identifiants restent des chaînes :
                    # ne jamais convertir arbitrairement les textes numériques.
                    ws.write_string(r, c, _cell(val), fmt_text)
        for c, width in enumerate(widths): ws.set_column(c, c, width)
        ws.set_row(0, 30)
        return ws

    write_sheet("Historique", ["Date", "Événement", "Acteur", "Détail"],
                [[e.get("created_at"), e.get("event_type"), e.get("actor"), e.get("detail")] for e in events], [23, 32, 18, 72])
    docs_rows = []
    document_meta = _list_of_mappings(_list_of_values(payload.get("documents_meta")) + _list_of_values(payload.get("documents_complementaires_meta")), "Pièce")
    for meta in document_meta:
        docs_rows.append([dossier.get("created_at"), meta.get("nom"), meta.get("libelle"), meta.get("taille_octets"), meta.get("sha256"), "Fichier archivé localement"])
    for e in events:
        if e.get("event_type") in {"DOCUMENTS_IMPORTES", "DOCUMENT_COMPLEMENTAIRE_AJOUTE", "LECTURE_DOCUMENTS"}:
            detail = _json_obj(e.get("detail"))
            for doc in _list_of_mappings(detail.get("documents"), "Pièce"):
                docs_rows.append([e.get("created_at"), doc.get("nom"), doc.get("type", doc.get("libelle")), doc.get("taille_octets"), doc.get("sha256"), "importé / journalisé"])
            if not detail.get("documents"):
                docs_rows.append([e.get("created_at"), "", "", "", "", e.get("detail")])
    write_sheet("Documents", ["Date", "Fichier", "Type", "Taille (octets)", "SHA-256", "Événement"], docs_rows, [23, 36, 24, 18, 68, 42])
    write_sheet("Courriels", ["Date", "Sens", "Destinataire / expéditeur", "Objet", "Statut", "Corps"],
                [[m.get("created_at"), m.get("direction"), m.get("destinataire"), m.get("sujet"), m.get("statut"), m.get("corps")] for m in mails], [23, 13, 36, 42, 22, 80])
    ai_rows = []
    for a in analyses:
        result = _json_obj(a.get("resultat"))
        for c in _list_of_mappings(result.get("constats"), "Constat"):
            ai_rows.append([a.get("created_at"), a.get("modele"), a.get("prompt_version"), result.get("statut"), c.get("categorie"), c.get("niveau_attention"), c.get("titre", c.get("nom")), c.get("description", c.get("nom")), c.get("recommandation"), c.get("preuves")])
        if not _list_of_values(result.get("constats")):
            ai_rows.append([a.get("created_at"), a.get("modele"), a.get("prompt_version"), result.get("statut"), "", "", "Aucun constat", result.get("resume"), "Revue humaine requise", ""])
    write_sheet("Analyses IA", ["Date", "Modèle", "Prompt", "Statut", "Catégorie", "Attention", "Titre", "Description", "Action proposée", "Preuves"], ai_rows, [23, 28, 20, 20, 25, 22, 35, 70, 70, 75])
    wb.close()
    return buffer.getvalue()
