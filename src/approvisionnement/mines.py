"""Référentiel des quatre mines du prototype PDRC.

Les trois adresses partenaires sont celles communiquées par l'utilisatrice pour
les essais de courriels. Leur rattachement fonctionnel et la disponibilité des
boîtes doivent être confirmés par leurs propriétaires avant un envoi réel.
Les informations de stock ne sont jamais supposées en temps réel : elles sont
issues des imports CSV ou des réponses reçues.
"""
from __future__ import annotations

from dataclasses import dataclass
import unicodedata


@dataclass(frozen=True, slots=True)
class Mine:
    code: str
    nom: str
    region: str
    role: str
    aliases: tuple[str, ...] = ()
    email_contact: str = ""
    email_statut: str = "À confirmer"


MINES: tuple[Mine, ...] = (
    Mine("SID", "Sidi Chennane", "Région de Khouribga", "Site principal", ("SC",)),
    Mine(
        "SDD", "Sidi Daoui", "Région de Khouribga", "Mine partenaire", (),
        "fatimaezzahraeigourzal91@gmail.com", "Adresse de test fournie — propriétaire à confirmer",
    ),
    Mine(
        "MEA", "Merah Lahrrach (MEA)", "Région de Khouribga", "Mine partenaire",
        ("Merah El Ahrarach", "Merah El Ahrache"),
        "afaf.krouit04@gmail.com", "Adresse de test fournie — propriétaire à confirmer",
    ),
    Mine(
        "BA", "Béni Amir", "Province de Khouribga", "Mine partenaire", ("Beni Amir",),
        "ezzahraefatimaezzahrae@gmail.com", "Adresse de test fournie — propriétaire à confirmer",
    ),
)
MINE_PRINCIPALE = "SID"


def normaliser_texte(valeur: str) -> str:
    texte = unicodedata.normalize("NFKD", str(valeur)).encode("ascii", "ignore").decode("ascii")
    return " ".join(texte.casefold().replace("-", " ").split())


def obtenir_mine(code_ou_nom: str) -> Mine:
    cible = normaliser_texte(code_ou_nom)
    for mine in MINES:
        if cible in {normaliser_texte(mine.code), normaliser_texte(mine.nom)}:
            return mine
        if any(cible == normaliser_texte(alias) for alias in mine.aliases):
            return mine
    raise ValueError(f"Mine inconnue dans le référentiel du prototype : {code_ou_nom!r}.")


def mines_sources(code_destination: str = MINE_PRINCIPALE) -> tuple[Mine, ...]:
    destination = obtenir_mine(code_destination)
    return tuple(mine for mine in MINES if mine.code != destination.code)


def valider_mine_source(code_ou_nom: str, code_destination: str = MINE_PRINCIPALE) -> Mine:
    source = obtenir_mine(code_ou_nom)
    destination = obtenir_mine(code_destination)
    if source.code == destination.code:
        raise ValueError("La mine source doit être différente de la mine destinataire.")
    return source
