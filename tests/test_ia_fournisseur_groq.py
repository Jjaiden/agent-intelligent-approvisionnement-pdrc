import json
from types import SimpleNamespace

import pytest

from approvisionnement.ia.analyse.fournisseur_groq import (
    ConfigurationFournisseurGroqErreur,
    ErreurFournisseurGroq,
    FournisseurGroq,
    ReponseFournisseurGroqErreur,
    SCHEMA_RESULTAT_GROQ,
    URL_API_GROQ,
)


REPONSE_VALIDE = {
    "version_schema": "1.0",
    "case_id": "PDRC-GROQ-001",
    "statut": "ANALYSE_COMPLETE",
    "resume": "Analyse fictive de validation du connecteur.",
    "constats": [],
    "limites": [],
    "revue_humaine_requise": True,
}


class FauxCompletions:
    def __init__(self, response=None, error=None):
        self.response = response or REPONSE_VALIDE
        self.error = error
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        message = SimpleNamespace(content=json.dumps(self.response), refusal=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])


class FauxClient:
    def __init__(self, completions):
        self.chat = SimpleNamespace(completions=completions)


def test_url_api_groq_ne_duplique_pas_le_prefixe_openai_v1():
    # Le SDK officiel Groq ajoute lui-même /openai/v1 aux endpoints Chat Completions.
    assert URL_API_GROQ == "https://api.groq.com"


def test_fournisseur_groq_envoie_le_payload_et_retourne_un_objet_json():
    completions = FauxCompletions()
    fournisseur = FournisseurGroq(client=FauxClient(completions))

    resultat = fournisseur.analyser({"case_id": "PDRC-GROQ-001", "documents": []})

    assert resultat == REPONSE_VALIDE
    assert completions.kwargs["model"] == "openai/gpt-oss-120b"
    assert completions.kwargs["reasoning_effort"] == "medium"
    assert completions.kwargs["response_format"]["json_schema"]["strict"] is True
    assert '"case_id":"PDRC-GROQ-001"' in completions.kwargs["messages"][1]["content"]


def test_fournisseur_refuse_un_payload_sans_case_id():
    fournisseur = FournisseurGroq(client=FauxClient(FauxCompletions()))
    with pytest.raises(ValueError, match="case_id"):
        fournisseur.analyser({"documents": []})


def test_fournisseur_refuse_un_payload_non_mapping():
    fournisseur = FournisseurGroq(client=FauxClient(FauxCompletions()))
    with pytest.raises(TypeError, match="Mapping"):
        fournisseur.analyser(["pas", "un", "objet"])


def test_fournisseur_refuse_une_cle_api_absente():
    with pytest.raises(ConfigurationFournisseurGroqErreur, match="GROQ_API_KEY"):
        FournisseurGroq(api_key="", client=None)


def test_fournisseur_convertit_les_erreurs_api_en_erreur_controlee():
    fournisseur = FournisseurGroq(
        client=FauxClient(FauxCompletions(error=RuntimeError("erreur réseau simulée")))
    )
    with pytest.raises(ErreurFournisseurGroq, match="RuntimeError"):
        fournisseur.analyser({"case_id": "PDRC-GROQ-001"})


def test_fournisseur_refuse_une_reponse_sans_choix():
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kwargs: SimpleNamespace(choices=[])
    )))
    fournisseur = FournisseurGroq(client=client)
    with pytest.raises(ReponseFournisseurGroqErreur, match="sans choix"):
        fournisseur.analyser({"case_id": "PDRC-GROQ-001"})


def test_fournisseur_refuse_une_reponse_tronquee():
    completions = FauxCompletions()
    original_create = completions.create

    def create_truncated(**kwargs):
        original_create(**kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content=json.dumps(REPONSE_VALIDE), refusal=None),
                finish_reason="length",
            )]
        )

    completions.create = create_truncated
    fournisseur = FournisseurGroq(client=FauxClient(completions))
    with pytest.raises(ReponseFournisseurGroqErreur, match="tronquée"):
        fournisseur.analyser({"case_id": "PDRC-GROQ-001"})


def test_schema_strict_contient_tous_les_champs_requis_et_objets_fermes():
    def verifier(objet):
        if objet.get("type") == "object":
            assert objet["additionalProperties"] is False
            assert set(objet["required"]) == set(objet["properties"])
            for enfant in objet["properties"].values():
                verifier(enfant)
        elif objet.get("type") == "array":
            verifier(objet["items"])

    verifier(SCHEMA_RESULTAT_GROQ)


def test_fournisseur_groq_se_raccorde_au_service_ia_existant():
    from approvisionnement.ia.analyse import DossierAnalyseEntree, ResultatAnalyse
    from approvisionnement.ia.analyse.service import ServiceAnalyseIntelligente

    reponse = dict(REPONSE_VALIDE)
    reponse["case_id"] = "PDRC-TEST-001"
    completions = FauxCompletions(response=reponse)
    fournisseur = FournisseurGroq(client=FauxClient(completions))
    service = ServiceAnalyseIntelligente(fournisseur)
    dossier = DossierAnalyseEntree(
        case_id="PDRC-TEST-001",
        criticite=1,
        procedure_code="NORMALE",
    )

    resultat = service.analyser(dossier)

    assert isinstance(resultat, ResultatAnalyse)
    assert resultat.case_id == dossier.case_id
    assert resultat.revue_humaine_requise is True


def test_fournisseur_replie_en_json_object_si_le_json_schema_echoue():
    class CompletionsAlternes:
        def __init__(self):
            self.appels = []

        def create(self, **kwargs):
            self.appels.append(kwargs)
            if len(self.appels) == 1:
                raise RuntimeError("json_validate_failed: failed to validate JSON")
            message = SimpleNamespace(content=json.dumps(REPONSE_VALIDE), refusal=None)
            return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])

    completions = CompletionsAlternes()
    fournisseur = FournisseurGroq(client=FauxClient(completions))
    assert fournisseur.analyser({"case_id": "PDRC-GROQ-001"}) == REPONSE_VALIDE
    assert len(completions.appels) == 2
    assert completions.appels[0]["response_format"]["type"] == "json_schema"
    assert completions.appels[1]["response_format"]["type"] == "json_object"


def test_fournisseur_lit_la_limite_de_tokens_depuis_env(monkeypatch):
    monkeypatch.setenv("GROQ_MAX_COMPLETION_TOKENS", "2048")
    fournisseur = FournisseurGroq(client=FauxClient(FauxCompletions()))
    assert fournisseur.max_completion_tokens == 2048
