from approvisionnement.contacts_validation import resoudre_contact_mine_source
from approvisionnement.persistance import PDRCStore


def test_resout_role_avec_accents_pour_mine_source(tmp_path):
    store = PDRCStore(tmp_path / "contacts.sqlite3")
    store.upsert_contact(
        mine_code="SDD", mine_name="Sidi Daoui", nom="Contact stock",
        fonction="Préparateur matériel", email="preparateur@sidi-daoui.test",
    )
    assert resoudre_contact_mine_source("SDD", store) == "preparateur@sidi-daoui.test"


def test_refuse_sidi_chenane_comme_source_de_cession(tmp_path):
    store = PDRCStore(tmp_path / "contacts.sqlite3")
    try:
        resoudre_contact_mine_source("SID", store)
    except ValueError as exc:
        assert "source de cession" in str(exc)
    else:
        raise AssertionError("Sidi Chennane ne doit pas être une mine source de cession.")


def test_configuration_interface_prioritaire_sur_contact_et_referentiel(tmp_path):
    from approvisionnement.contacts_validation import enregistrer_adresses_cession

    store = PDRCStore(tmp_path / "cession_settings.sqlite3")
    store.upsert_contact(
        mine_code="SDD", mine_name="Sidi Daoui", nom="Contact stock",
        fonction="Préparateur matériel", email="ancien-contact@example.com",
    )
    adresses = enregistrer_adresses_cession(
        "SDD", "responsable@example.com; copie@example.com", store
    )

    assert adresses == ("responsable@example.com", "copie@example.com")
    assert resoudre_contact_mine_source("SDD", store) == "responsable@example.com, copie@example.com"


def test_configuration_des_trois_mines_est_independante(tmp_path):
    from approvisionnement.contacts_validation import enregistrer_adresses_cession

    store = PDRCStore(tmp_path / "cession_independante.sqlite3")
    enregistrer_adresses_cession("SDD", "sdd@example.com", store)
    enregistrer_adresses_cession("MEA", "mea@example.com", store)
    enregistrer_adresses_cession("BA", "ba@example.com", store)

    assert resoudre_contact_mine_source("SDD", store) == "sdd@example.com"
    assert resoudre_contact_mine_source("MEA", store) == "mea@example.com"
    assert resoudre_contact_mine_source("BA", store) == "ba@example.com"


def test_prefill_cession_utilise_adresse_historique_si_aucun_contact(tmp_path):
    from approvisionnement.contacts_validation import valeur_initiale_contact_mine_source

    store = PDRCStore(tmp_path / "cession_prefill.sqlite3")
    assert valeur_initiale_contact_mine_source("SDD", store) == "fatimaezzahraeigourzal91@gmail.com"
    assert valeur_initiale_contact_mine_source("MEA", store) == "afaf.krouit04@gmail.com"
    assert valeur_initiale_contact_mine_source("BA", store) == "ezzahraefatimaezzahrae@gmail.com"


def test_configuration_cession_refuse_adresse_invalide_et_mine_principale(tmp_path):
    import pytest
    from approvisionnement.contacts_validation import enregistrer_adresses_cession

    store = PDRCStore(tmp_path / "cession_validation.sqlite3")
    with pytest.raises(ValueError, match="invalide"):
        enregistrer_adresses_cession("SDD", "adresse-invalide", store)
    with pytest.raises(ValueError, match="Sidi Chennane"):
        enregistrer_adresses_cession("SID", "sid@example.com", store)
