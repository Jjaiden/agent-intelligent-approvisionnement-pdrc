from approvisionnement.identifiants import reference_dossier


def test_reference_courte_conserve_identifiant_metier():
    assert reference_dossier("PDRC-DEMO-001") == "PDRC-DEMO-001"


def test_reference_uuid_est_raccourcie_et_stable():
    case_id = "b3b261b3-2ddb-42b0-a995-2b623ea19e0b"
    assert reference_dossier(case_id) == "PDRC-B3B261B32DDB"
    assert reference_dossier(case_id) == reference_dossier(case_id)


def test_reference_vide_est_geree():
    assert reference_dossier("") == "Dossier non identifié"
