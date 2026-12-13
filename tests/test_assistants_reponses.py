from __future__ import annotations

from approvisionnement.ia.assistants_ia import (
    classer_reponse_cession_avec_ia,
    classer_reponse_validation_avec_ia,
)


def test_cession_positive_requiert_disponibilite_et_accord(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    texte = "Le stock est disponible en quantité suffisante. Nous acceptons le transfert."
    result = classer_reponse_cession_avec_ia(texte)
    assert result.classification == "POSITIVE"
    assert result.preuve_disponibilite in texte
    assert result.preuve_accord_transfert in texte


def test_cession_disponibilite_seule_reste_ambigue(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = classer_reponse_cession_avec_ia("Le stock est disponible.")
    assert result.classification == "AMBIGUE"
    assert not result.preuve_accord_transfert


def test_reponse_hierarchique_approbation_requiert_preuve(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    texte = "Après examen, nous approuvons votre demande."
    result = classer_reponse_validation_avec_ia(texte)
    assert result.classification == "APPROUVEE"
    assert result.preuve_decision in texte


def test_reponse_hierarchique_ambigue_ne_devient_pas_approbation(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = classer_reponse_validation_avec_ia("Bien reçu, nous reviendrons vers vous.")
    assert result.classification == "AMBIGUE"
    assert result.preuve_decision == ""
