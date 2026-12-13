"""Assistants IA complémentaires au parcours PDRC.

IA 2 : rédaction contextualisée des courriels/courriers à partir de faits validés.
IA 3 : lecture des réponses de cession et extraction de preuves explicites.
Aucune fonction ne transmet un message ou ne valide une cession automatiquement.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Mapping


MODELE_PAR_DEFAUT = "openai/gpt-oss-120b"


def _extraire_phrase_preuve(texte: str, mots_cles: tuple[str, ...]) -> str:
    """Retourne une phrase exacte du message qui contient un indice demandé."""
    phrases = [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", texte or "") if x.strip()]
    for phrase in phrases:
        normalisee = phrase.casefold()
        if any(mot.casefold() in normalisee for mot in mots_cles):
            return phrase[:1200]
    return ""


def extraire_reponse_recente(texte: str) -> str:
    """Isole la nouvelle réponse et écarte le fil cité/les anciens messages.

    Le message complet reste archivé. Seule cette partie est utilisée pour la
    classification afin de ne pas confondre le texte initial du BDM avec la
    décision du responsable.
    """
    if not isinstance(texte, str):
        return ""
    texte = texte.replace("\r\n", "\n").replace("\r", "\n")
    lignes = []
    marqueurs = (
        re.compile(r"^\s*>"),
        re.compile(r"^\s*on .{0,180}\bwrote:\s*$", re.IGNORECASE),
        re.compile(r"^\s*on .{0,180}\ba écrit\s*:?\s*$", re.IGNORECASE),
        re.compile(r"^\s*le .{0,180}\ba écrit\s*:?\s*$", re.IGNORECASE),
        re.compile(r"^\s*-{2,}\s*(original message|message d'origine|message transféré)", re.IGNORECASE),
        re.compile(r"^\s*(begin forwarded message|début du message transféré)", re.IGNORECASE),
        re.compile(r"^\s*from:\s+", re.IGNORECASE),
        re.compile(r"^\s*de:\s+[^ ]+@", re.IGNORECASE),
    )
    for ligne in texte.split("\n"):
        # Gmail/Outlook peuvent coller l'en-tête de citation à la fin d'une ligne.
        inline = re.search(r"\s+(?:On .{0,180}\bwrote:|Le .{0,180}\ba écrit\s*:)", ligne, re.IGNORECASE)
        if inline:
            ligne = ligne[:inline.start()]
            if ligne.strip():
                lignes.append(ligne.strip())
            break
        if any(m.search(ligne) for m in marqueurs):
            break
        # Les blocs de citations commencent généralement après une ligne vide.
        if ligne.lstrip().startswith(">"):
            break
        lignes.append(ligne.rstrip())
    reponse = "\n".join(lignes).strip()
    # Les références de suivi présentes dans un ancien message ne sont pas une réponse.
    reponse = re.sub(r"(?im)^\s*référence de suivi\s*:\s*\[CASE_ID:[^\]]+\]\s*$", "", reponse)
    return reponse.strip()


def _normaliser_texte_decision(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.casefold())
    return "".join(c for c in texte if not unicodedata.combining(c))


class AssistantIAIndisponible(RuntimeError):
    pass


def _client(client: Any | None = None):
    if client is not None:
        return client
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise AssistantIAIndisponible("GROQ_API_KEY n'est pas configurée.")
    try:
        from groq import Groq
    except ImportError as exc:
        raise AssistantIAIndisponible("Installe le SDK officiel : pip install -r requirements-ai.txt") from exc
    return Groq(api_key=key, base_url="https://api.groq.com", timeout=60.0, max_retries=2)


def _texte(reponse: Any) -> str:
    choices = getattr(reponse, "choices", None)
    if not choices:
        raise AssistantIAIndisponible("Le modèle n'a retourné aucun choix.")
    content = getattr(getattr(choices[0], "message", None), "content", None)
    if not isinstance(content, str) or not content.strip():
        raise AssistantIAIndisponible("Réponse IA vide.")
    return content.strip()


def rediger_courriel_avec_ia(*, faits_valides: Mapping[str, Any], destinataire_role: str,
                             objectif: str, client: Any | None = None,
                             modele: str | None = None) -> str:
    """Produit un brouillon administratif contextualisé, sans envoi automatique."""
    prompt = (
        "Rédige un courriel administratif professionnel, naturel et soigné en français, au nom du Bureau des Méthodes d'un site minier. "
        "Le ton doit être courtois, précis, fluide et institutionnel, sans lourdeur ni répétitions. Structure le message en paragraphes courts : "
        "salutation adaptée, objet de la transmission, récapitulatif lisible des informations utiles, demande explicite au destinataire, "
        "puis formule de politesse et signature fonctionnelle. Présente les données du dossier sous forme de puces sobres. "
        "Évite les formulations artificielles comme 'niveau destinataire', les commentaires internes, les consignes entre crochets, "
        "les caractères Markdown (**), et la répétition du case_id technique/UUID dans le corps si la référence dossier suffit. "
        "Utilise exclusivement les faits du JSON fourni. N'invente ni nom, ni adresse, ni référence, ni quantité, ni montant, ni date, "
        "ni pièce jointe, ni validation déjà obtenue. Si une donnée est absente, omets-la ou emploie une formulation neutre. "
        "Pour une demande de cession, demande explicitement la confirmation séparée de la quantité réellement disponible et de l'accord de transfert. "
        "Pour une demande de validation d'achat, présente le dossier comme soumis à examen et rappelle que la décision appartient au responsable habilité. "
        "Retourne uniquement le corps du courriel, sans objet d'email ni commentaire préalable.\n"
        f"Destinataire fonctionnel : {destinataire_role}\nObjectif : {objectif}\nFaits validés : "
        + json.dumps(dict(faits_valides), ensure_ascii=False, default=str)
    )
    try:
        response = _client(client).chat.completions.create(
            model=modele or os.getenv("GROQ_MODEL") or MODELE_PAR_DEFAUT,
            messages=[
                {"role": "system", "content": "Tu es un assistant de rédaction administrative PDRC. Tu ne prends aucune décision et tu n'envoies aucun message."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_completion_tokens=1100,
        )
        return _texte(response)
    except AssistantIAIndisponible:
        raise
    except Exception as exc:
        raise AssistantIAIndisponible(f"Rédaction IA indisponible : {type(exc).__name__}: {exc}") from exc


@dataclass(frozen=True, slots=True)
class ClassificationReponseIA:
    classification: str
    preuve_disponibilite: str
    preuve_accord_transfert: str
    explication: str
    revue_humaine_requise: bool = True


def _contient_une_expression(texte: str, expressions: tuple[str, ...]) -> bool:
    """Recherche une expression après normalisation des accents et de la casse."""
    normalise = _normaliser_texte_decision(texte)
    return any(_normaliser_texte_decision(expression) in normalise for expression in expressions)


def _preuve_disponibilite_positive(phrase: str) -> bool:
    normalisee = _normaliser_texte_decision(phrase)
    expressions_negatives = (
        "indisponible", "pas disponible", "non disponible", "stock epuise",
        "quantite insuffisante", "aucune quantite", "rupture de stock",
        "ne reste plus", "n'est plus disponible", "n est plus disponible",
    )
    if any(expression in normalisee for expression in expressions_negatives):
        return False
    expressions_positives = (
        "stock disponible", "stock est disponible", "quantite disponible",
        "quantite transferable", "quantite transferable", "disponible en stock",
        "est disponible", "sont disponibles", "reste disponible",
        "nous disposons de", "nous avons en stock", "il reste en stock",
        "est en stock", "sont en stock",
    )
    return any(expression in normalisee for expression in expressions_positives)


def _preuve_disponibilite_negative(phrase: str) -> bool:
    normalisee = _normaliser_texte_decision(phrase)
    expressions = (
        "indisponible", "pas disponible", "non disponible", "stock epuise",
        "quantite insuffisante", "aucune quantite", "rupture de stock",
        "ne reste plus", "n'est plus disponible", "n est plus disponible",
    )
    return any(expression in normalisee for expression in expressions)


def _preuve_accord_positive(phrase: str) -> bool:
    normalisee = _normaliser_texte_decision(phrase)
    expressions_negatives = (
        "refus", "ne pouvons pas", "pas d'accord", "non accepte",
        "non acceptee", "ne donne pas son accord", "n'autorise pas",
        "n autorise pas", "impossible de transferer",
    )
    if any(expression in normalisee for expression in expressions_negatives):
        return False
    expressions_positives = (
        "accord de transfert", "accordons le transfert", "acceptons le transfert",
        "transfert accepte", "je confirme la cession", "je confirme cette cession",
        "nous confirmons la cession", "je valide la cession", "j'accepte la cession",
        "j accepte la cession", "nous acceptons la cession", "cession acceptee",
        "je donne mon accord pour la cession", "mon accord pour le transfert",
        "j'accepte le transfert", "j accepte le transfert", "nous autorisons le transfert",
    )
    return any(expression in normalisee for expression in expressions_positives)


def _preuve_accord_negative(phrase: str) -> bool:
    normalisee = _normaliser_texte_decision(phrase)
    expressions = (
        "refusons le transfert", "transfert refuse", "refuse la cession",
        "cession refusee", "ne pouvons pas transferer", "pas d'accord pour le transfert",
        "ne donne pas son accord", "impossible de transferer",
    )
    return any(expression in normalisee for expression in expressions)


def _extraire_preuve_cession(texte: str, type_preuve: str) -> str:
    """Extrait une phrase justificative uniquement dans la réponse récente."""
    phrases = [
        phrase.strip()
        for phrase in re.split(r"(?<=[.!?])\s+|\n+", texte or "")
        if phrase.strip()
    ]
    for phrase in phrases:
        if type_preuve == "disponibilite":
            if _preuve_disponibilite_positive(phrase) or _preuve_disponibilite_negative(phrase):
                return phrase[:1200]
        elif type_preuve == "accord":
            if _preuve_accord_positive(phrase) or _preuve_accord_negative(phrase):
                return phrase[:1200]
    return ""


def _determiner_classification_cession(preuve_dispo: str, preuve_accord: str) -> str:
    """Applique les deux exigences métier à partir des preuves exactes extraites."""
    if (
        (preuve_dispo and _preuve_disponibilite_negative(preuve_dispo))
        or (preuve_accord and _preuve_accord_negative(preuve_accord))
    ):
        return "NEGATIVE"

    if (
        preuve_dispo and _preuve_disponibilite_positive(preuve_dispo)
        and preuve_accord and _preuve_accord_positive(preuve_accord)
    ):
        return "POSITIVE"

    return "AMBIGUE"


def _explication_cession(preuve_dispo: str, preuve_accord: str, classification: str) -> str:
    if classification == "NEGATIVE":
        return "Le message indique une indisponibilité du stock ou un refus du transfert. Une vérification du préparateur reste nécessaire."
    if preuve_accord and _preuve_accord_positive(preuve_accord) and not (
        preuve_dispo and _preuve_disponibilite_positive(preuve_dispo)
    ):
        return "Un accord concernant la cession est exprimé, mais la disponibilité réelle et la quantité transférable ne sont pas confirmées."
    if preuve_dispo and _preuve_disponibilite_positive(preuve_dispo) and not (
        preuve_accord and _preuve_accord_positive(preuve_accord)
    ):
        return "La disponibilité du stock est mentionnée, mais l'accord explicite de transfert n'est pas confirmé."
    if not preuve_dispo and not preuve_accord:
        return "Le message ne confirme explicitement ni la disponibilité réelle du stock ni l'accord de transfert."
    return "Les deux conditions semblent présentes. Le préparateur doit vérifier le message avant d'enregistrer la décision."


def classer_reponse_cession_avec_ia(texte_reponse: str, client: Any | None = None,
                                   modele: str | None = None) -> ClassificationReponseIA:
    """Analyse seulement la réponse récente et exige deux preuves explicites."""
    if not isinstance(texte_reponse, str) or not texte_reponse.strip():
        raise ValueError("La réponse reçue doit contenir du texte.")

    # Point essentiel : ne jamais analyser les messages précédents cités,
    # qui peuvent contenir les informations initiales de la demande.
    message_recent = extraire_reponse_recente(texte_reponse)
    if not message_recent:
        raise ValueError("La réponse récente ne contient pas de texte exploitable.")

    preuve_dispo_locale = _extraire_preuve_cession(message_recent, "disponibilite")
    preuve_accord_locale = _extraire_preuve_cession(message_recent, "accord")

    # L'IA peut proposer des citations, mais elles doivent être exactes et
    # provenir exclusivement du nouveau message, jamais du fil cité.
    try:
        response = _client(client).chat.completions.create(
            model=modele or os.getenv("GROQ_MODEL") or MODELE_PAR_DEFAUT,
            messages=[
                {"role": "system", "content": (
                    "Tu analyses UNIQUEMENT la réponse récente d'un responsable à une demande de cession inter-mines. "
                    "Ignore tout historique antérieur : il n'est pas inclus dans le texte à analyser. "
                    "La disponibilité réelle d'une quantité transférable et l'accord explicite de transfert sont deux preuves distinctes. "
                    "Une phrase comme 'Je confirme la cession' peut constituer une preuve d'accord de cession, mais ne prouve pas la disponibilité du stock. "
                    "Une phrase comme 'Je valide' est trop vague. "
                    "Ne déduis jamais une quantité disponible à partir du message initial de demande. "
                    "POSITIVE uniquement si les deux conditions sont explicitement présentes dans cette réponse récente. "
                    "NEGATIVE si cette réponse récente exprime explicitement une indisponibilité ou un refus. "
                    "AMBIGUE dans tous les autres cas. Retourne deux citations exactes du texte : "
                    "preuve_disponibilite et preuve_accord_transfert. Si une preuve manque, retourne une chaîne vide. "
                    "Aucune validation automatique. Retourne uniquement un JSON."
                )},
                {"role": "user", "content": (
                    f"Réponse récente du responsable :\n{message_recent}\n\n"
                    "Retourne un JSON avec classification, preuve_disponibilite, "
                    "preuve_accord_transfert et explication."
                )},
            ],
            response_format={"type": "json_object"},
            temperature=0,
            max_completion_tokens=600,
        )
        data = json.loads(_texte(response))
        dispo_ia = str(data.get("preuve_disponibilite", "") or "").strip()
        accord_ia = str(data.get("preuve_accord_transfert", "") or "").strip()
        if dispo_ia not in message_recent or not (
            _preuve_disponibilite_positive(dispo_ia) or _preuve_disponibilite_negative(dispo_ia)
        ):
            dispo_ia = ""
        if accord_ia not in message_recent or not (
            _preuve_accord_positive(accord_ia) or _preuve_accord_negative(accord_ia)
        ):
            accord_ia = ""

        preuve_dispo = dispo_ia or preuve_dispo_locale
        preuve_accord = accord_ia or preuve_accord_locale
    except Exception:
        # En cas d'indisponibilité du service, les règles locales restent
        # prudentes et n'utilisent que la réponse récente.
        preuve_dispo = preuve_dispo_locale
        preuve_accord = preuve_accord_locale

    classification = _determiner_classification_cession(preuve_dispo, preuve_accord)
    explication = _explication_cession(preuve_dispo, preuve_accord, classification)
    return ClassificationReponseIA(
        classification,
        preuve_dispo,
        preuve_accord,
        explication,
        True,
    )

@dataclass(frozen=True, slots=True)
class ClassificationReponseValidationIA:
    classification: str
    preuve_decision: str
    explication: str
    revue_humaine_requise: bool = True


def _extraire_phrase_refus_validation(texte: str) -> str:
    """Extrait la phrase exacte qui porte un refus de validation."""
    motifs = (
        r"\bnon\s+(?:valide|valider|validons|validez|approuve|approuver)\b",
        r"\bpas\s+(?:valide|valider|validons|validez|approuve|approuver)\b",
        r"\bne\s+pas\s+(?:valider|valide|approuver|approuve)\b",
        r"\bne\s+(?:valide|valider|validons|validez|approuve|approuver)\s+pas\b",
        r"\bne\s+(?:peux|peut|pouvons|pouvez|pourrons)\s+pas\s+(?:valider|approuver)\b",
        r"\brefus(?:e|er|ee|es|ons|ez)?\b",
        r"\bavis defavorable\b",
        r"\bdemande rejetee\b",
        r"\bne donne pas son accord\b",
    )
    for phrase in [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", texte or "") if x.strip()]:
        normalisee = " ".join(_normaliser_texte_decision(phrase).split())
        if any(re.search(motif, normalisee) for motif in motifs):
            return phrase[:1200]
    return ""


def _classification_validation_locale(texte: str) -> tuple[str, str]:
    texte = extraire_reponse_recente(texte)
    t = " ".join(_normaliser_texte_decision(texte).split())
    complement = any(x in t for x in (
        "sous reserve", "complement", "merci de fournir", "veuillez completer",
        "dossier incomplet", "informations supplementaires", "a completer",
    ))

    # La négation doit être traitée avant toute recherche de mots positifs :
    # « non valider » contient le fragment « valide », mais exprime un refus.
    phrase_refus = _extraire_phrase_refus_validation(texte)
    if phrase_refus:
        return "REFUSEE", "La réponse contient une formulation négative explicite de validation : « " + phrase_refus + " »."

    # Les confirmations courtes sont interprétées dans le contexte d'une réponse
    # à une demande hiérarchique de validation. Un « Je confirme » isolé est
    # proposé comme favorable, mais reste soumis à confirmation humaine.
    # En revanche, « je confirme la réception » n'est qu'un accusé de réception.
    phrases_confirmation = [
        " ".join(_normaliser_texte_decision(x).split())
        for x in re.split(r"(?<=[.!?])\s+|\n+", texte or "") if x.strip()
    ]
    confirmation_courte = any(re.fullmatch(
        r"(?:bonjour[, ]*)?je confirme(?:[, ]*(?:merci|cordialement))?[,;.!?]*",
        phrase,
    ) for phrase in phrases_confirmation)
    confirmation_positive = confirmation_courte or bool(re.search(
        r"\b(?:c'est|cela est|cest)\s+confirm(?:e|ee|er|es)\b|"
        r"\b(?:validation|approbation|demande)\s+confirm(?:e|ee|er|es)\b|"
        r"\bje confirme (?:la validation|l'approbation|votre demande|le dossier|la procedure|cette procedure|votre procedure)\b", t
    ))
    approbation = confirmation_positive or any(x in t for x in (
        "approuve", "approuvons", "valide", "validons", "avis favorable", "bon pour accord",
        "accord donne", "je donne mon accord", "nous donnons notre accord",
    ))
    if any(x in t for x in (
        "ce n'est pas confirme", "c'est pas confirme", "pas confirme", "non confirme",
        "validation non confirmee", "approbation non confirmee",
    )):
        approbation = False
    if complement:
        return "COMPLEMENT_REQUIS", "La réponse semble demander une réserve ou un complément avant décision."
    if approbation:
        if confirmation_courte:
            return (
                "APPROUVEE",
                "La réponse contient une confirmation affirmative courte (« Je confirme »). "
                "Dans le contexte de cette demande de validation, elle est proposée comme favorable ; "
                "la confirmation du préparateur reste obligatoire.",
            )
        return "APPROUVEE", "La réponse contient un indice explicite d'approbation."
    return "AMBIGUE", "La réponse ne permet pas d'identifier une décision hiérarchique explicite."


def classer_reponse_validation_avec_ia(
    texte_reponse: str, client: Any | None = None, modele: str | None = None,
) -> ClassificationReponseValidationIA:
    """Classe une réponse de validation hiérarchique et conserve une preuve textuelle.

    La classification reste une proposition : le statut du dossier ne change
    qu'après confirmation explicite du préparateur dans le workflow.
    """
    if not isinstance(texte_reponse, str) or not texte_reponse.strip():
        raise ValueError("La réponse reçue doit contenir du texte.")
    texte_reponse = extraire_reponse_recente(texte_reponse)
    if not texte_reponse.strip():
        raise ValueError("Aucune nouvelle réponse n'a été trouvée avant le message cité.")
    fallback, raison = _classification_validation_locale(texte_reponse)
    if fallback == "REFUSEE":
        preuve_refus = _extraire_phrase_refus_validation(texte_reponse)
        return ClassificationReponseValidationIA(
            "REFUSEE", preuve_refus,
            "La réponse exprime un refus explicite de validation. La décision reste soumise à la revue humaine.",
            True,
        )
    if fallback == "APPROUVEE":
        preuve = _extraire_phrase_preuve(texte_reponse, (
            "approuve", "approuvé", "validé", "valide", "avis favorable", "bon pour accord",
            "accord donné", "accord donne", "c'est confirmer", "c'est confirmé",
            "validation confirmée", "validation confirmee", "approbation confirmée",
            "approbation confirmee", "je confirme", "je confirme la validation", "je confirme l'approbation",
            "je confirme la procédure", "je confirme cette procédure", "je confirme votre procédure",
        ))
        if not preuve and re.search(r"\bc['’]est\s+confirm(?:e|ée|er|ees)\b", texte_reponse, re.IGNORECASE):
            preuve = texte_reponse.strip()[:1200]
        if preuve:
            return ClassificationReponseValidationIA(
                "APPROUVEE", preuve, raison, True,
            )
    try:
        response = _client(client).chat.completions.create(
            model=modele or os.getenv("GROQ_MODEL") or MODELE_PAR_DEFAUT,
            messages=[
                {"role": "system", "content": (
                    "Tu analyses une réponse d'un responsable hiérarchique à une demande d'examen/validation PDRC. "
                    "Classe en APPROUVEE uniquement si une approbation explicite est écrite ; REFUSEE uniquement "
                    "si un refus explicite est écrit ; COMPLEMENT_REQUIS si une réserve ou des pièces/informations "
                    "supplémentaires sont demandées ; AMBIGUE dans les autres cas. "
                    "N'infère jamais l'approbation à partir d'une formule polie. Retourne une citation exacte du message "
                    "qui fonde la classification, ou une chaîne vide si aucune preuve. Aucun statut n'est modifié."
                )},
                {"role": "user", "content": (
                    "Analyse ce message et retourne un JSON avec classification, preuve_decision, explication.\n"
                    + texte_reponse
                )},
            ],
            response_format={"type": "json_object"},
            temperature=0,
            max_completion_tokens=500,
        )
        data = json.loads(_texte(response))
        label = str(data.get("classification", "AMBIGUE")).upper()
        if label not in {"APPROUVEE", "REFUSEE", "COMPLEMENT_REQUIS", "AMBIGUE"}:
            label = "AMBIGUE"
        proof = str(data.get("preuve_decision", ""))
        if not proof or proof not in texte_reponse:
            label = "AMBIGUE"
            proof = ""
        proof_norm = proof.casefold()
        preuve_refus = _extraire_phrase_refus_validation(texte_reponse)
        if preuve_refus:
            return ClassificationReponseValidationIA(
                "REFUSEE", preuve_refus,
                "La réponse contient une négation explicite de validation ; celle-ci prévaut sur les mots positifs isolés.",
                True,
            )
        if label == "APPROUVEE" and (
            not any(x in proof_norm for x in (
                "approuv", "valid", "favorable", "bon pour accord", "accord donne", "accord donné",
            ))
            or any(x in proof_norm for x in (
                "pas approuv", "pas approuve", "non approuv", "n'est pas approuve",
                "n'est pas approuvé", "ne peut pas approuver", "refus",
            ))
        ):
            label = "AMBIGUE"
        if label == "REFUSEE" and not any(x in proof.casefold() for x in (
            "refus", "défavorable", "defavorable", "rejet", "ne donne pas son accord",
        )):
            label = "AMBIGUE"
        if label == "COMPLEMENT_REQUIS" and not any(x in proof.casefold() for x in (
            "complément", "complement", "sous réserve", "sous reserve", "à compléter",
            "a completer", "merci de fournir", "veuillez fournir", "document manquant",
            "information supplémentaire", "information supplementaire",
        )):
            label = "AMBIGUE"
        return ClassificationReponseValidationIA(
            label, proof, str(data.get("explication", raison)), True
        )
    except Exception:
        preuve = _extraire_phrase_preuve(texte_reponse, (
            "approuvé", "approuve", "approuvons", "validé", "valide", "validons", "avis favorable",
            "bon pour accord", "accord donné", "accord donne", "c'est confirmer", "c'est confirmé",
            "validation confirmée", "validation confirmee", "je confirme la validation",
            "je confirme la procédure", "je confirme cette procédure", "je confirme votre procédure", "refusé",
            "refuse", "défavorable", "defavorable", "rejet", "sous réserve",
            "sous reserve", "complément", "complement", "à compléter", "a completer",
        ))
        return ClassificationReponseValidationIA(fallback, preuve, f"Suggestion locale à confirmer : {raison}", True)
