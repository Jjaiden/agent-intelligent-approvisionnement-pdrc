from approvisionnement.ia.assistants_ia import _classification_validation_locale


def test_ne_confond_pas_un_refus_formule_avec_approbation_negation():
    classification, _ = _classification_validation_locale("Votre dossier n'est pas approuvé à ce stade.")
    assert classification == "REFUSEE"


def test_reconnait_demande_de_complement_avant_approbation():
    classification, _ = _classification_validation_locale("Merci de fournir le devis signé avant décision.")
    assert classification == "COMPLEMENT_REQUIS"


def test_reconnait_confirmation_courte_avec_faute_legere(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = classer_reponse_validation_avec_ia("C'est confirmer")
    assert result.classification == "APPROUVEE"
    assert result.preuve_decision == "C'est confirmer"
    assert result.revue_humaine_requise is True


def test_confirmation_negative_ne_devient_pas_approbation():
    classification, _ = _classification_validation_locale("Ce n'est pas confirmé.")
    assert classification == "AMBIGUE"


def test_historique_cite_ignore_pour_classification(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    texte = (
        "Bien reçu.\n\nOn Sun, Nov 22, 2026, 7:11 PM preparateur@example.com wrote:\n"
        "> Votre dossier est approuvé.\n> Référence de suivi : [CASE_ID:ABC-123]"
    )
    result = classer_reponse_validation_avec_ia(texte)
    assert result.classification == "AMBIGUE"
    assert result.preuve_decision == ""


import pytest

@pytest.mark.parametrize("reponse", [
    "Non valider",
    "Ne pas valider",
    "Je ne valide pas cette demande.",
    "Nous ne pouvons pas valider le dossier.",
    "Dossier non validé.",
    "Demande refusée.",
])
def test_formulations_negatives_ne_sont_jamais_des_approbations(reponse, monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = classer_reponse_validation_avec_ia(reponse)
    assert result.classification == "REFUSEE"
    assert result.preuve_decision.strip() in reponse
    assert result.revue_humaine_requise is True


def test_la_negation_precede_un_indice_positif_dans_la_meme_phrase(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = classer_reponse_validation_avec_ia("Non valider, je confirme cette décision.")
    assert result.classification == "REFUSEE"
    assert result.preuve_decision == "Non valider, je confirme cette décision."


def test_je_confirme_la_procedure_est_une_confirmation_favorable(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    texte = "Je confirme la procédure."
    resultat = classer_reponse_validation_avec_ia(texte)

    assert resultat.classification == "APPROUVEE"
    assert resultat.preuve_decision == texte
    assert resultat.revue_humaine_requise is True


def test_je_confirme_la_reception_reste_ambigue():
    classification, _ = _classification_validation_locale("Je confirme la réception.")
    assert classification == "AMBIGUE"


def test_je_confirme_la_reception_reste_ambigue_dans_le_classement_complet(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    resultat = classer_reponse_validation_avec_ia("Je confirme la réception.")

    assert resultat.classification == "AMBIGUE"
    assert resultat.preuve_decision == ""
    assert resultat.revue_humaine_requise is True


def test_je_ne_confirme_pas_la_procedure_ne_devient_pas_une_approbation(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    resultat = classer_reponse_validation_avec_ia("Je ne confirme pas la procédure.")

    assert resultat.classification == "AMBIGUE"
    assert resultat.preuve_decision == ""
    assert resultat.revue_humaine_requise is True
from approvisionnement.ia.assistants_ia import _classification_validation_locale


def test_ne_confond_pas_un_refus_formule_avec_approbation_negation():
    classification, _ = _classification_validation_locale("Votre dossier n'est pas approuvé à ce stade.")
    assert classification == "REFUSEE"


def test_reconnait_demande_de_complement_avant_approbation():
    classification, _ = _classification_validation_locale("Merci de fournir le devis signé avant décision.")
    assert classification == "COMPLEMENT_REQUIS"


def test_reconnait_confirmation_courte_avec_faute_legere(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = classer_reponse_validation_avec_ia("C'est confirmer")
    assert result.classification == "APPROUVEE"
    assert result.preuve_decision == "C'est confirmer"
    assert result.revue_humaine_requise is True


def test_confirmation_negative_ne_devient_pas_approbation():
    classification, _ = _classification_validation_locale("Ce n'est pas confirmé.")
    assert classification == "AMBIGUE"


def test_historique_cite_ignore_pour_classification(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    texte = (
        "Bien reçu.\n\nOn Sun, Nov 22, 2026, 7:11 PM preparateur@example.com wrote:\n"
        "> Votre dossier est approuvé.\n> Référence de suivi : [CASE_ID:ABC-123]"
    )
    result = classer_reponse_validation_avec_ia(texte)
    assert result.classification == "AMBIGUE"
    assert result.preuve_decision == ""


import pytest

@pytest.mark.parametrize("reponse", [
    "Non valider",
    "Ne pas valider",
    "Je ne valide pas cette demande.",
    "Nous ne pouvons pas valider le dossier.",
    "Dossier non validé.",
    "Demande refusée.",
])
def test_formulations_negatives_ne_sont_jamais_des_approbations(reponse, monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = classer_reponse_validation_avec_ia(reponse)
    assert result.classification == "REFUSEE"
    assert result.preuve_decision.strip() in reponse
    assert result.revue_humaine_requise is True


def test_la_negation_precede_un_indice_positif_dans_la_meme_phrase(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = classer_reponse_validation_avec_ia("Non valider, je confirme cette décision.")
    assert result.classification == "REFUSEE"
    assert result.preuve_decision == "Non valider, je confirme cette décision."


def test_je_confirme_la_procedure_est_une_confirmation_favorable(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    texte = "Je confirme la procédure."
    resultat = classer_reponse_validation_avec_ia(texte)

    assert resultat.classification == "APPROUVEE"
    assert resultat.preuve_decision == texte
    assert resultat.revue_humaine_requise is True


def test_je_confirme_la_reception_reste_ambigue():
    classification, _ = _classification_validation_locale("Je confirme la réception.")
    assert classification == "AMBIGUE"


def test_je_confirme_la_reception_reste_ambigue_dans_le_classement_complet(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    resultat = classer_reponse_validation_avec_ia("Je confirme la réception.")

    assert resultat.classification == "AMBIGUE"
    assert resultat.preuve_decision == ""
    assert resultat.revue_humaine_requise is True


def test_je_ne_confirme_pas_la_procedure_ne_devient_pas_une_approbation(monkeypatch):
    from approvisionnement.ia.assistants_ia import classer_reponse_validation_avec_ia

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    resultat = classer_reponse_validation_avec_ia("Je ne confirme pas la procédure.")

    assert resultat.classification == "AMBIGUE"
    assert resultat.preuve_decision == ""
    assert resultat.revue_humaine_requise is True
