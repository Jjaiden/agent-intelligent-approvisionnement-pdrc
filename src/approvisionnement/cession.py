"""Workflow métier de la demande de cession de pièces de rechange.

Le parcours de cession est indépendant du parcours documentaire d'achat :
- aucun DPRF ni justificatif n'est importé ;
- les cinq informations sont collectées dans l'ordre défini ;
- la mine source est demandée séparément pour adresser le message ;
- ce module prépare le courriel et suit la réponse, mais ne l'envoie pas ;
- la cession est validée uniquement après une réponse positive enregistrée.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum


ORDRE_INFORMATIONS_CESSION: tuple[str, ...] = (
    "description",
    "code_oracle",
    "code_sap",
    "quantite_demandee",
    "quantite_en_stock",
)

LIBELLES_INFORMATIONS_CESSION: dict[str, str] = {
    "description": "Description",
    "code_oracle": "Code Oracle",
    "code_sap": "Code SAP",
    "quantite_demandee": "Quantité demandée",
    "quantite_en_stock": "Quantité en stock",
}


class EtatCession(str, Enum):
    PREPAREE = "PREPAREE"
    EN_ATTENTE_REPONSE = "EN_ATTENTE_REPONSE"
    VALIDEE = "VALIDEE"
    REFUSEE = "REFUSEE"


@dataclass(frozen=True)
class ReponseCession:
    confirmation_positive: bool
    repondant: str
    fonction: str = ""
    commentaire: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.confirmation_positive, bool):
            raise TypeError("confirmation_positive doit être un booléen.")
        if not isinstance(self.repondant, str) or not self.repondant.strip():
            raise ValueError("Le nom du répondant doit être renseigné.")
        if not isinstance(self.fonction, str):
            raise TypeError("La fonction du répondant doit être une chaîne de caractères.")
        if not isinstance(self.commentaire, str):
            raise TypeError("Le commentaire doit être une chaîne de caractères.")


@dataclass(frozen=True)
class DemandeCession:
    description: str
    code_oracle: str
    code_sap: str
    quantite_demandee: int
    quantite_en_stock: int
    mine_source: str
    etat: EtatCession = EtatCession.PREPAREE
    reponse: ReponseCession | None = None


@dataclass(frozen=True)
class CourrielPrepare:
    destinataire: str
    objet: str
    corps: str


def _texte_obligatoire(valeur: object, libelle: str) -> str:
    if not isinstance(valeur, str) or not valeur.strip():
        raise ValueError(f"{libelle} doit être renseigné.")
    return valeur.strip()


def _quantite_entiere(valeur: object, libelle: str, *, autoriser_zero: bool) -> int:
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise TypeError(f"{libelle} doit être un nombre entier.")
    if autoriser_zero and valeur < 0:
        raise ValueError(f"{libelle} ne peut pas être négative.")
    if not autoriser_zero and valeur <= 0:
        raise ValueError(f"{libelle} doit être strictement positive.")
    return valeur


def creer_demande_cession(
    *,
    description: str,
    code_oracle: str,
    code_sap: str,
    quantite_demandee: int,
    quantite_en_stock: int,
    mine_source: str,
) -> DemandeCession:
    """Crée une demande après collecte des cinq informations obligatoires.

    ``mine_source`` est une information de routage complémentaire, demandée
    après les cinq informations imposées, pour identifier l'autre mine à
    contacter. Les noms officiels des trois mines restent à paramétrer.

    Si la quantité en stock est inférieure à la quantité demandée, la fonction
    conserve l'information et la signale dans le courriel : aucune règle du
    processus fourni n'impose ici un rejet automatique.
    """
    description_val = _texte_obligatoire(description, "La description")
    oracle_val = _texte_obligatoire(code_oracle, "Le code Oracle")
    sap_val = _texte_obligatoire(code_sap, "Le code SAP")
    mine_val = _texte_obligatoire(mine_source, "La mine source")

    if mine_val.casefold() == "sidi chennane":
        raise ValueError(
            "La mine source doit être l'une des trois autres mines, pas Sidi Chennane."
        )

    qte_demandee = _quantite_entiere(
        quantite_demandee, "La quantité demandée", autoriser_zero=False
    )
    qte_stock = _quantite_entiere(
        quantite_en_stock, "La quantité en stock", autoriser_zero=True
    )

    return DemandeCession(
        description=description_val,
        code_oracle=oracle_val,
        code_sap=sap_val,
        quantite_demandee=qte_demandee,
        quantite_en_stock=qte_stock,
        mine_source=mine_val,
    )


def generer_tableau_recapitulatif(
    demande: DemandeCession,
) -> list[dict[str, str | int]]:
    """Retourne le tableau récapitulatif dans l'ordre métier demandé."""
    if not isinstance(demande, DemandeCession):
        raise TypeError("demande doit être une instance de DemandeCession.")
    return [
        {
            "Description": demande.description,
            "Code Oracle": demande.code_oracle,
            "Code SAP": demande.code_sap,
            "Quantité demandée": demande.quantite_demandee,
            "Quantité en stock": demande.quantite_en_stock,
            "Mine source": demande.mine_source,
        }
    ]


def generer_courriel_cession(
    demande: DemandeCession,
    *,
    destinataire: str = "",
    nom_mine_destination: str = "Sidi Chennane",
) -> CourrielPrepare:
    """Prépare un brouillon de courriel ; aucun envoi réel n'est effectué."""
    if not isinstance(demande, DemandeCession):
        raise TypeError("demande doit être une instance de DemandeCession.")
    if not isinstance(destinataire, str):
        raise TypeError("Le destinataire doit être une chaîne de caractères.")
    destination = _texte_obligatoire(nom_mine_destination, "La mine destinataire")

    objet = f"Demande de cession de pièce – {demande.description}"
    lignes = [
        "Bonjour,",
        "",
        (
            f"Dans le cadre d'un besoin de maintenance de la mine {destination}, "
            f"nous souhaitons vérifier la possibilité d'une cession depuis le stock "
            f"de {demande.mine_source}."
        ),
        "",
        "Données de la demande :",
        f"- Description : {demande.description}",
        f"- Code Oracle : {demande.code_oracle}",
        f"- Code SAP : {demande.code_sap}",
        f"- Quantité demandée : {demande.quantite_demandee}",
        f"- Quantité indiquée en stock : {demande.quantite_en_stock}",
        "",
    ]
    if demande.quantite_en_stock < demande.quantite_demandee:
        lignes.extend(
            [
                "Attention : la quantité indiquée en stock est inférieure à la quantité demandée.",
                "Merci de préciser la quantité effectivement transférable.",
                "",
            ]
        )
    lignes.extend(
        [
            "Merci de confirmer la disponibilité réelle de la pièce et votre accord sur le transfert,",
            "en précisant toute réserve éventuelle.",
            "",
            "Cordialement,",
            "Préparateur matériel – Mine de Sidi Chennane",
        ]
    )
    return CourrielPrepare(
        destinataire=destinataire.strip(), objet=objet, corps="\n".join(lignes)
    )


def marquer_courriel_envoye(demande: DemandeCession) -> DemandeCession:
    """Passe la demande en attente après confirmation de l'envoi par la messagerie."""
    if not isinstance(demande, DemandeCession):
        raise TypeError("demande doit être une instance de DemandeCession.")
    if demande.etat is not EtatCession.PREPAREE:
        raise ValueError("Seule une demande préparée peut être marquée comme envoyée.")
    return replace(demande, etat=EtatCession.EN_ATTENTE_REPONSE)


def enregistrer_reponse(
    demande: DemandeCession, reponse: ReponseCession
) -> DemandeCession:
    """Enregistre la réponse et valide uniquement si elle est positive."""
    if not isinstance(demande, DemandeCession):
        raise TypeError("demande doit être une instance de DemandeCession.")
    if demande.etat is not EtatCession.EN_ATTENTE_REPONSE:
        raise ValueError(
            "La demande doit être en attente de réponse avant d'enregistrer une réponse."
        )
    if not isinstance(reponse, ReponseCession):
        raise TypeError("reponse doit être une instance de ReponseCession.")

    nouvel_etat = (
        EtatCession.VALIDEE if reponse.confirmation_positive else EtatCession.REFUSEE
    )
    return replace(demande, etat=nouvel_etat, reponse=reponse)


def obtenir_etat_libelle(etat: EtatCession) -> str:
    """Retourne le libellé français d'un état de cession."""
    libelles = {
        EtatCession.PREPAREE: "Demande préparée – courriel à envoyer",
        EtatCession.EN_ATTENTE_REPONSE: "En attente de réponse de la mine source",
        EtatCession.VALIDEE: "Cession confirmée – procédure validée",
        EtatCession.REFUSEE: "Cession refusée ou stock non disponible",
    }
    return libelles[etat]
