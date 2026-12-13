"""Validation technique et métadonnées des fichiers justificatifs importés.

Ce module ne lit pas le contenu des documents. Il vérifie le nom, le format,
la présence de contenu et la taille, puis calcule une empreinte SHA-256.
Le contenu binaire peut être archivé dans le stockage local du dossier pour permettre sa reprise.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import PurePath
import re

FORMATS_AUTORISES = frozenset({".pdf", ".xlsx", ".xls", ".docx", ".doc"})
TAILLE_MAX_FICHIER_OCTETS = 20 * 1024 * 1024


@dataclass(frozen=True)
class FichierImporte:
    """Représente un fichier accepté par le formulaire d'importation."""

    nom: str
    extension: str
    taille_octets: int
    empreinte_sha256: str
    contenu: bytes

    @property
    def taille_mo(self) -> float:
        return self.taille_octets / (1024 * 1024)

    def resume(self) -> dict[str, str]:
        """Retourne les métadonnées non sensibles à afficher dans l'interface."""
        return {
            "Document": self.nom,
            "Format": self.extension.lstrip(".").upper(),
            "Taille": f"{self.taille_mo:.2f} Mo",
        }


def preparer_fichier_importe(
    nom_fichier: str,
    contenu: bytes,
    *,
    taille_max_octets: int = TAILLE_MAX_FICHIER_OCTETS,
) -> FichierImporte:
    """Valide un fichier et retourne ses métadonnées ainsi que ses octets.

    Raises:
        TypeError: si les paramètres ne sont pas du type attendu.
        ValueError: si le nom, l'extension, le contenu ou la taille est invalide.
    """
    if not isinstance(nom_fichier, str):
        raise TypeError("Le nom du fichier doit être une chaîne de caractères.")
    if not isinstance(contenu, bytes):
        raise TypeError("Le contenu du fichier doit être fourni sous forme binaire.")
    if not isinstance(taille_max_octets, int) or isinstance(taille_max_octets, bool):
        raise TypeError("La limite de taille doit être un entier positif.")
    if taille_max_octets <= 0:
        raise ValueError("La limite de taille doit être strictement positive.")

    nom_nettoye = nom_fichier.strip()
    if not nom_nettoye:
        raise ValueError("Le nom du fichier est obligatoire.")

    # Ne conserve jamais un chemin fourni par le navigateur : uniquement le nom.
    nom_nettoye = nom_nettoye.replace("\\", "/").split("/")[-1].strip()
    if not nom_nettoye or nom_nettoye in {".", ".."}:
        raise ValueError("Le nom du fichier est invalide.")

    extension = PurePath(nom_nettoye).suffix.lower()
    if extension not in FORMATS_AUTORISES:
        formats = ", ".join(sorted(FORMATS_AUTORISES))
        raise ValueError(f"Format non pris en charge. Formats acceptés : {formats}.")
    if not contenu:
        raise ValueError("Le fichier est vide. Sélectionnez un document contenant des données.")
    if len(contenu) > taille_max_octets:
        limite_mo = taille_max_octets / (1024 * 1024)
        raise ValueError(f"Le fichier dépasse la taille maximale autorisée de {limite_mo:g} Mo.")

    return FichierImporte(
        nom=nom_nettoye,
        extension=extension,
        taille_octets=len(contenu),
        empreinte_sha256=sha256(contenu).hexdigest(),
        contenu=contenu,
    )


def _repertoire_dossier(case_id: str, base_dir: str | None = None) -> "Path":
    from pathlib import Path
    import os
    import re
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("L'identifiant de dossier est obligatoire pour le stockage des pièces.")
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", case_id.strip())
    root = Path(base_dir) if base_dir else Path(__file__).resolve().parents[2] / "data" / "cases"
    return root.expanduser().resolve() / safe_id / "documents"


def sauvegarder_fichiers_dossier(case_id: str, documents: dict[str, FichierImporte], base_dir: str | None = None) -> list[dict[str, str | int]]:
    """Persiste les octets localement et retourne leurs métadonnées traçables."""
    repertoire = _repertoire_dossier(case_id, base_dir)
    repertoire.mkdir(parents=True, exist_ok=True)
    metadata: list[dict[str, str | int]] = []
    for libelle, fichier in documents.items():
        if not isinstance(fichier, FichierImporte):
            raise TypeError("Chaque document doit être un FichierImporte.")
        nom = PurePath(fichier.nom).name
        libelle_safe = re.sub(r"[^A-Za-z0-9_-]+", "_", str(libelle)).strip("_")[:32] or "piece"
        nom_stockage = f"{libelle_safe}_{fichier.empreinte_sha256[:12]}_{nom}"
        cible = repertoire / nom_stockage
        temporaire = cible.with_suffix(cible.suffix + ".tmp")
        temporaire.write_bytes(fichier.contenu)
        temporaire.replace(cible)
        metadata.append({
            "libelle": str(libelle), "nom": nom, "nom_stockage": nom_stockage, "extension": fichier.extension,
            "taille_octets": fichier.taille_octets, "sha256": fichier.empreinte_sha256,
        })
    return metadata


def charger_fichiers_dossier(case_id: str, metadata: list[dict], base_dir: str | None = None) -> dict[str, FichierImporte]:
    """Recharge les pièces locales et revérifie leur empreinte SHA-256."""
    repertoire = _repertoire_dossier(case_id, base_dir)
    result: dict[str, FichierImporte] = {}
    for item in metadata or []:
        nom = PurePath(str(item.get("nom", ""))).name
        nom_stockage = PurePath(str(item.get("nom_stockage", nom))).name
        libelle = str(item.get("libelle", "")).strip()
        if not nom or not nom_stockage or not libelle:
            continue
        path = (repertoire / nom_stockage).resolve()
        if repertoire.resolve() not in path.parents or not path.is_file():
            continue
        fichier = preparer_fichier_importe(nom, path.read_bytes())
        expected = str(item.get("sha256", ""))
        if expected and fichier.empreinte_sha256 != expected:
            continue
        result[libelle] = fichier
    return result
