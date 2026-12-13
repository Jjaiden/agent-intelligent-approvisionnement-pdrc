from types import SimpleNamespace

from approvisionnement.ia.assistants_ia import rediger_courriel_avec_ia, classer_reponse_cession_avec_ia


class FakeCompletions:
    def __init__(self, content): self.content = content; self.calls = []
    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


class FakeClient:
    def __init__(self, content): self.completions = FakeCompletions(content)
    @property
    def chat(self): return SimpleNamespace(completions=self.completions)


def test_redaction_ia_retourne_un_brouillon_sans_envoi():
    client = FakeClient("Bonjour, merci de confirmer la disponibilité et l'accord de transfert.\nCordialement.")
    text = rediger_courriel_avec_ia(faits_valides={"case_id":"PDRC-1"},
        destinataire_role="Responsable mine", objectif="Demande de cession", client=client)
    assert "confirmer" in text
    assert client.completions.calls[0]["model"]


def test_classification_positive_exige_deux_preuves_exactes():
    client = FakeClient('{"classification":"POSITIVE","preuve_disponibilite":"Le stock est disponible en quantité suffisante.","preuve_accord_transfert":"Nous acceptons le transfert.","explication":"Les deux conditions sont confirmées."}')
    message = "Le stock est disponible en quantité suffisante. Nous acceptons le transfert."
    result = classer_reponse_cession_avec_ia(message, client=client)
    assert result.classification == "POSITIVE"
    assert result.preuve_disponibilite in message
    assert result.preuve_accord_transfert in message
    assert result.revue_humaine_requise is True


def test_classification_positive_sans_preuve_accord_devient_ambigue():
    client = FakeClient('{"classification":"POSITIVE","preuve_disponibilite":"Le stock est disponible.","preuve_accord_transfert":"","explication":"Accord non explicite."}')
    result = classer_reponse_cession_avec_ia("Le stock est disponible.", client=client)
    assert result.classification == "AMBIGUE"
