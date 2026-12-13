import pytest
from approvisionnement.stocks import lire_stock_csv


def test_import_stock_csv_normalise_la_mine():
    text="mine,code_article,code_oracle,code_sap,designation,quantite,unite\nSidi Daoui,A-1,O-1,S-1,Roulement,5,Pce\n"
    rows,code=lire_stock_csv(text)
    assert code=="SDD" and rows[0]["quantite"]==5


def test_stock_csv_refuse_plusieurs_mines_dans_un_fichier():
    text="mine,code_article,designation,quantite\nSidi Daoui,A-1,Roulement,5\nBéni Amir,A-2,J oint,3\n"
    with pytest.raises(ValueError,match="une seule mine"): lire_stock_csv(text)
