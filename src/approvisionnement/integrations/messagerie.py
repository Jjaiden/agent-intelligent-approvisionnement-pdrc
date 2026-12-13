"""Messagerie SMTP/IMAP pour le prototype PDRC.

L'envoi est toujours déclenché explicitement par un utilisateur. La réception
et la classification d'une réponse de cession ne valident jamais le transfert
à elles seules : une confirmation humaine est obligatoire.
"""
from __future__ import annotations

import email
import imaplib
import os
import re
import smtplib
from dataclasses import dataclass
from email import policy
from email.message import EmailMessage
from email.header import decode_header, make_header
from email.utils import parseaddr, make_msgid
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable


CASE_TOKEN_RE = re.compile(r"\[CASE_ID:([^\]]+)\]", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ConfigurationSMTP:
    host: str
    port: int
    utilisateur: str
    mot_de_passe: str
    expediteur: str
    use_ssl: bool = False
    use_starttls: bool = True
    timeout: float = 25.0

    @classmethod
    def depuis_env(cls) -> "ConfigurationSMTP | None":
        host=os.getenv("SMTP_HOST","").strip(); user=os.getenv("SMTP_USER","").strip()
        password=os.getenv("SMTP_PASSWORD",""); sender=os.getenv("SMTP_FROM","").strip()
        if not all((host,user,password,sender)): return None
        return cls(host,int(os.getenv("SMTP_PORT","587")),user,password,sender,
                   os.getenv("SMTP_USE_SSL","false").casefold() in {"1","true","yes"},
                   os.getenv("SMTP_USE_STARTTLS","true").casefold() in {"1","true","yes"},
                   float(os.getenv("SMTP_TIMEOUT","25")))


@dataclass(frozen=True, slots=True)
class ConfigurationIMAP:
    host: str
    port: int
    utilisateur: str
    mot_de_passe: str
    boite: str = "INBOX"
    timeout: float = 25.0

    @classmethod
    def depuis_env(cls) -> "ConfigurationIMAP | None":
        vals=[os.getenv(k,"").strip() for k in ("IMAP_HOST","IMAP_USER","IMAP_PASSWORD")]
        if not all(vals): return None
        return cls(vals[0],int(os.getenv("IMAP_PORT","993")),vals[1],os.getenv("IMAP_PASSWORD",""),
                   os.getenv("IMAP_FOLDER","INBOX"),float(os.getenv("IMAP_TIMEOUT","25")))


@dataclass(frozen=True, slots=True)
class MessageEntrant:
    message_id: str
    expediteur: str
    sujet: str
    date: str
    corps: str
    case_id: str | None
    classification_suggeree: str
    justification_classification: str


class _HTMLVersTexte(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]
    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"br", "p", "div", "blockquote", "li"}:
            self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag.lower() in {"p", "div", "blockquote", "li"}:
            self.parts.append("\n")
    def handle_data(self, data):
        self.parts.append(data)
    def texte(self):
        return re.sub(r"[ \t]+", " ", "".join(self.parts)).strip()


def extraire_case_id(texte: str) -> str | None:
    m=CASE_TOKEN_RE.search(texte or "")
    return m.group(1).strip() if m else None


def construire_email(*, destinataire: str, expediteur: str, sujet: str, corps: str,
                     case_id: str, cc: Iterable[str] = (),
                     pieces_jointes: Iterable[tuple[str, bytes, str]] = ()) -> EmailMessage:
    if not destinataire or "@" not in destinataire: raise ValueError("Une adresse destinataire valide est obligatoire.")
    if not expediteur or "@" not in expediteur: raise ValueError("Une adresse expéditeur valide est obligatoire.")
    if not case_id.strip(): raise ValueError("case_id est obligatoire pour assurer la traçabilité.")
    if not sujet.strip() or not corps.strip(): raise ValueError("L'objet et le corps du courriel sont obligatoires.")
    msg=EmailMessage(); msg["From"]=expediteur; msg["To"]=destinataire
    cc_list=[x.strip() for x in cc if x and x.strip()]
    if cc_list: msg["Cc"] = ", ".join(cc_list)
    # La fonction peut recevoir un brouillon déjà préparé : rendre l'ajout du
    # marqueur idempotent évite les CASE_ID répétés entre préparation et envoi.
    sujet_nettoye = CASE_TOKEN_RE.sub("", sujet).strip()
    sujet_nettoye = re.sub(r"\s+", " ", sujet_nettoye)
    msg["Subject"] = f"[CASE_ID:{case_id}] {sujet_nettoye}"
    msg["Message-ID"] = make_msgid(domain="pdrc.local")
    corps_nettoye = re.sub(
        r"(?im)^\s*Référence de suivi\s*:\s*\[CASE_ID:[^\]]+\]\s*$",
        "", corps or "",
    ).rstrip()
    msg.set_content(corps_nettoye + f"\n\nRéférence de suivi : [CASE_ID:{case_id}]\n")
    for nom, contenu, mime_type in pieces_jointes:
        if not isinstance(contenu, bytes) or not contenu:
            raise ValueError(f"La pièce jointe {nom!r} est vide ou invalide.")
        type_principal, _, sous_type = (mime_type or "application/octet-stream").partition("/")
        if not sous_type:
            type_principal, sous_type = "application", "octet-stream"
        msg.add_attachment(contenu, maintype=type_principal, subtype=sous_type, filename=Path(nom).name)
    return msg


def sauvegarder_brouillon(msg: EmailMessage, dossier: str | Path) -> Path:
    path=Path(dossier); path.mkdir(parents=True,exist_ok=True)
    ident=re.sub(r"[^A-Za-z0-9_-]+","_",str(msg.get("Subject","brouillon")))[:90]
    cible=path/f"{ident}.eml"
    index=1
    while cible.exists(): cible=path/f"{ident}_{index}.eml"; index+=1
    cible.write_bytes(msg.as_bytes(policy=policy.SMTP))
    return cible


def envoyer_email(msg: EmailMessage, configuration: ConfigurationSMTP | None = None) -> str:
    config=configuration or ConfigurationSMTP.depuis_env()
    if config is None: raise RuntimeError("SMTP non configuré. Le message doit être conservé en brouillon.")
    if config.use_ssl:
        with smtplib.SMTP_SSL(config.host,config.port,timeout=config.timeout) as smtp:
            smtp.login(config.utilisateur,config.mot_de_passe); smtp.send_message(msg)
    else:
        with smtplib.SMTP(config.host,config.port,timeout=config.timeout) as smtp:
            smtp.ehlo()
            if config.use_starttls: smtp.starttls(); smtp.ehlo()
            smtp.login(config.utilisateur,config.mot_de_passe); smtp.send_message(msg)
    return str(msg.get("Message-ID", "envoye"))


def tester_connexion_smtp(configuration: ConfigurationSMTP | None = None) -> str:
    """Teste la connexion et l'authentification SMTP sans envoyer de message."""
    config = configuration or ConfigurationSMTP.depuis_env()
    if config is None:
        raise RuntimeError("SMTP non configuré : renseigne SMTP_HOST, SMTP_USER, SMTP_PASSWORD et SMTP_FROM.")
    if config.use_ssl:
        with smtplib.SMTP_SSL(config.host, config.port, timeout=config.timeout) as smtp:
            smtp.login(config.utilisateur, config.mot_de_passe)
            return f"Connexion SMTP authentifiée : {config.host}:{config.port}"
    with smtplib.SMTP(config.host, config.port, timeout=config.timeout) as smtp:
        smtp.ehlo()
        if config.use_starttls:
            smtp.starttls(); smtp.ehlo()
        smtp.login(config.utilisateur, config.mot_de_passe)
        return f"Connexion SMTP authentifiée : {config.host}:{config.port}"


def tester_connexion_imap(configuration: ConfigurationIMAP | None = None) -> str:
    """Teste la connexion et l'authentification IMAP sans lire ni modifier les messages."""
    config = configuration or ConfigurationIMAP.depuis_env()
    if config is None:
        raise RuntimeError("IMAP non configuré : renseigne IMAP_HOST, IMAP_USER et IMAP_PASSWORD.")
    client = imaplib.IMAP4_SSL(config.host, config.port, timeout=config.timeout)
    try:
        client.login(config.utilisateur, config.mot_de_passe)
        status, _ = client.select(config.boite, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Impossible d'ouvrir la boîte IMAP {config.boite}.")
        return f"Connexion IMAP authentifiée : {config.host}:{config.port} · {config.boite}"
    finally:
        try:
            client.logout()
        except Exception:
            pass


def _decode_header(value: str | None) -> str:
    if not value: return ""
    try: return str(make_header(decode_header(value)))
    except Exception: return value


def _corps_message(msg: email.message.Message) -> str:
    """Extrait le corps une seule fois, en privilégiant text/plain à text/html."""
    parties = []
    for part in (msg.walk() if msg.is_multipart() else [msg]):
        if part.get_content_disposition() == "attachment":
            continue
        ctype = part.get_content_type()
        if ctype not in {"text/plain", "text/html"}:
            continue
        try:
            contenu = part.get_content()
        except Exception:
            payload = part.get_payload(decode=True) or b""
            contenu = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if ctype == "text/html":
            parser = _HTMLVersTexte(); parser.feed(str(contenu)); contenu = parser.texte()
        parties.append((ctype, str(contenu).strip()))
    plain = [txt for ctype, txt in parties if ctype == "text/plain" and txt]
    if plain:
        return "\n".join(plain)
    html = [txt for ctype, txt in parties if ctype == "text/html" and txt]
    return "\n".join(html)


def suggerer_classification_cession(texte: str) -> tuple[str,str]:
    t=" ".join((texte or "").casefold().split())
    neg_dispo=any(x in t for x in ("stock indisponible","stock est indisponible","le stock est indisponible","pas disponible","non disponible","stock épuisé","stock epuise","quantité insuffisante","quantite insuffisante"))
    neg_transfert=any(x in t for x in ("transfert refusé","transfert refuse","ne pouvons pas transférer","ne pouvons pas transferer","pas d'accord pour le transfert","transfert non accepté","transfert non accepte"))
    pos_dispo=any(x in t for x in ("stock disponible","stock est disponible","le stock est disponible","disponibilité confirmée","disponibilite confirmee","quantité disponible","quantite disponible"))
    pos_transfert=any(x in t for x in ("transfert accepté","transfert accepte","accord de transfert","accordons le transfert","nous acceptons le transfert"))
    if (neg_dispo or neg_transfert) and (pos_dispo or pos_transfert):
        return "AMBIGUE", "La réponse comporte des indices contradictoires ; une clarification humaine est nécessaire."
    if neg_dispo or neg_transfert:
        return "NEGATIVE_SUGGEREE", "Un refus ou une indisponibilité est explicitement mentionné. Confirmer le sens avec le répondant."
    if pos_dispo and pos_transfert:
        return "POSITIVE_SUGGEREE", "La disponibilité et l'accord de transfert semblent tous deux explicitement mentionnés ; validation humaine obligatoire."
    return "A_CLARIFIER", "La réponse ne confirme pas clairement à la fois la disponibilité et l'accord de transfert."


def synchroniser_reponses_imap(configuration: ConfigurationIMAP | None = None, limit: int = 50) -> list[MessageEntrant]:
    config=configuration or ConfigurationIMAP.depuis_env()
    if config is None: raise RuntimeError("IMAP non configuré. Renseigne IMAP_HOST, IMAP_USER et IMAP_PASSWORD.")
    client=imaplib.IMAP4_SSL(config.host,config.port,timeout=config.timeout)
    result=[]
    try:
        client.login(config.utilisateur,config.mot_de_passe)
        status,_=client.select(config.boite)
        if status!="OK": raise RuntimeError(f"Impossible d'ouvrir la boîte {config.boite}.")
        status,data=client.search(None,"UNSEEN")
        if status!="OK": raise RuntimeError("La recherche des courriels non lus a échoué.")
        ids=(data[0].split() if data and data[0] else [])[-limit:]
        for mid in ids:
            status,parts=client.fetch(mid,"(RFC822)")
            if status!="OK": continue
            raw=next((part[1] for part in parts if isinstance(part,tuple) and isinstance(part[1],bytes)),None)
            if not raw: continue
            msg=BytesParser(policy=policy.default).parsebytes(raw)
            sujet=_decode_header(msg.get("Subject")); corps=_corps_message(msg)
            case_id=extraire_case_id(sujet+"\n"+corps)
            classification,raison=suggerer_classification_cession(corps)
            result.append(MessageEntrant(str(mid.decode() if isinstance(mid,bytes) else mid),
                parseaddr(msg.get("From",""))[1],sujet,str(msg.get("Date","")),corps,case_id,classification,raison))
            # Marquer comme lu après récupération réussie pour éviter de réimporter le même message.
            try:
                client.store(mid, "+FLAGS", "\\Seen")
            except Exception:
                pass
    finally:
        try: client.logout()
        except Exception: pass
    return result


def creer_brouillon_cession(case_id: str, mine_source: str, mine_destination: str,
                            description: str, code_oracle: str, code_sap: str,
                            quantite_demandee: int, quantite_en_stock: int,
                            destinataire: str, expediteur: str = "preparateur@exemple.local") -> EmailMessage:
    sujet=f"Demande de cession inter-mines - {description}"
    corps=(f"Bonjour,\n\nDans le cadre d'un besoin de maintenance à la mine {mine_destination}, "
           f"nous sollicitons votre confirmation pour une éventuelle cession depuis le stock de {mine_source}.\n\n"
           f"Article : {description}\nCode Oracle : {code_oracle}\nCode SAP : {code_sap}\n"
           f"Quantité demandée : {quantite_demandee}\nQuantité annoncée en stock : {quantite_en_stock}\n\n"
           "Merci de confirmer explicitement la disponibilité réelle de la quantité transférable et votre accord sur le transfert. "
           "En cas de disponibilité partielle, veuillez indiquer la quantité réellement transférable.\n\nCordialement,\nPréparateur matériel")
    return construire_email(destinataire=destinataire,expediteur=expediteur,sujet=sujet,corps=corps,case_id=case_id)


def creer_brouillon_validation(case_id: str, mine: str, procedure: str, besoin: str,
                               montant_ht: str, niveau: str, destinataire: str,
                               expediteur: str = "preparateur@exemple.local") -> EmailMessage:
    sujet=f"Demande d'examen et de validation - {besoin}"
    corps=(f"Bonjour,\n\nNous vous transmettons pour examen le dossier d'approvisionnement {case_id}.\n\n"
           f"Mine : {mine}\nProcédure : {procedure}\nBesoin : {besoin}\nMontant global déclaré : {montant_ht}\n"
           f"Niveau d'orientation calculé : {niveau}\n\nLes pièces justificatives sont à consulter dans le dossier de référence. "
           "Cette transmission constitue une demande d'examen ; la décision relève de votre responsabilité.\n\nCordialement,\nBureau des Méthodes")
    return construire_email(destinataire=destinataire,expediteur=expediteur,sujet=sujet,corps=corps,case_id=case_id)
