from __future__ import annotations

import pytest

from approvisionnement.contacts_validation import resoudre_contact_hierarchique
from approvisionnement.persistance import PDRCStore
from approvisionnement.validation import NiveauValidation


def test_ne_reutilise_pas_les_adresses_des_mines_pour_la_hierarchie(tmp_path, monkeypatch):
    store = PDRCStore(tmp_path / "contacts.sqlite3")
    store.upsert_contact(
        mine_code="SDD", mine_name="Sidi Daoui", nom="Contact test",
        fonction="Préparateur matériel", email="mine@example.com",
    )
    monkeypatch.delenv("EMAIL_VALIDATION_BDM", raising=False)
    with pytest.raises(LookupError):
        resoudre_contact_hierarchique(NiveauValidation.RESPONSABLES_BDM, store)


def test_resout_le_role_bdm_dans_le_repertoire_de_sidi_chennane(tmp_path, monkeypatch):
    store = PDRCStore(tmp_path / "contacts.sqlite3")
    store.upsert_contact(
        mine_code="SID", mine_name="Sidi Chennane", nom="Responsable BDM",
        fonction="Responsables du BDM", email="bdm@example.com",
    )
    monkeypatch.delenv("EMAIL_VALIDATION_BDM", raising=False)
    result = resoudre_contact_hierarchique(NiveauValidation.RESPONSABLES_BDM, store)
    assert result.destinataires == ("bdm@example.com",)
    assert result.libelle == "Responsables du BDM"


def test_variable_env_prioritaire_sur_le_repertoire(tmp_path, monkeypatch):
    store = PDRCStore(tmp_path / "contacts.sqlite3")
    store.upsert_contact(
        mine_code="SID", mine_name="Sidi Chennane", nom="BDM",
        fonction="Responsables BDM", email="bdm-db@example.com",
    )
    monkeypatch.setenv("EMAIL_VALIDATION_BDM", "bdm-env@example.com")
    result = resoudre_contact_hierarchique(NiveauValidation.RESPONSABLES_BDM, store)
    assert result.destinataires == ("bdm-env@example.com",)
    assert result.source == ".env:EMAIL_VALIDATION_BDM"


def test_adresse_configuree_dans_interface_prioritaire_sur_env(tmp_path, monkeypatch):
    from approvisionnement.contacts_validation import enregistrer_adresses_validation
    store = PDRCStore(tmp_path / "contacts_settings.sqlite3")
    monkeypatch.setenv("EMAIL_VALIDATION_N1", "ancienne-env@example.com")
    enregistrer_adresses_validation(NiveauValidation.N1, "nouveau@example.com; copie@example.com", store)
    result = resoudre_contact_hierarchique(NiveauValidation.N1, store)
    assert result.destinataires == ("nouveau@example.com", "copie@example.com")
    assert result.source == "configuration de l'application"


def test_adresses_validation_refuse_format_invalide(tmp_path):
    from approvisionnement.contacts_validation import enregistrer_adresses_validation
    store = PDRCStore(tmp_path / "contacts_invalides.sqlite3")
    with pytest.raises(ValueError, match="invalide"):
        enregistrer_adresses_validation(NiveauValidation.N2, "adresse-invalide", store)


def test_parametre_applicatif_persiste_apres_reouverture(tmp_path):
    from approvisionnement.contacts_validation import enregistrer_adresses_validation
    path = tmp_path / "contacts_persistants.sqlite3"
    store = PDRCStore(path)
    enregistrer_adresses_validation(NiveauValidation.DIRECTEUR_SITE, "chef.mine@example.com", store)
    reopened = PDRCStore(path)
    result = resoudre_contact_hierarchique(NiveauValidation.DIRECTEUR_SITE, reopened)
    assert result.destinataires == ("chef.mine@example.com",)


@pytest.mark.parametrize("niveau,email", [
    (NiveauValidation.RESPONSABLES_BDM, "bdm2@example.com"),
    (NiveauValidation.N2, "n2@example.com"),
    (NiveauValidation.N1, "n1@example.com"),
    (NiveauValidation.DIRECTEUR_SITE, "chef.site@example.com"),
])
def test_configuration_interface_resolue_pour_chaque_niveau(tmp_path, monkeypatch, niveau, email):
    from approvisionnement.contacts_validation import enregistrer_adresses_validation
    store = PDRCStore(tmp_path / f"{niveau.value.replace('-', '_')}.sqlite3")
    _, env_key, _ = __import__("approvisionnement.contacts_validation", fromlist=["CONFIGURATION_NIVEAUX"]).CONFIGURATION_NIVEAUX[niveau]
    monkeypatch.delenv(env_key, raising=False)
    enregistrer_adresses_validation(niveau, email, store)
    assert resoudre_contact_hierarchique(niveau, store).destinataires == (email,)
