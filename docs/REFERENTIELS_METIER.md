# Référentiels métier retenus pour le prototype

Ce fichier distingue les exigences tirées des documents fournis et les choix de conception du prototype.

## Sources fournies

1. Rapport PFA « Gestion des Pièces de Rechange à la Mine de Sidi Chennane », chapitre 6, pages imprimées 45 à 55 : expression du besoin, procédures, documents associés, calcul du dossier, seuils d'orientation et parcours de cession.
2. Cahier des charges fonctionnel et technique de l'Agent intelligent d'approvisionnement PDRC, version 1.0 : périmètre de l'agent, workflow, documents, cession, API, persistance et contraintes d'intégration.
3. Cahier fonctionnel « Module IA 1 — Analyse intelligente PDRC », version de travail 1.0 : compréhension des documents, comparaison sémantique, analyse de justifications, preuves et limites d'autonomie.
4. Capture fournie dans la conversation : noms des mines Sidi Daoui, Merah Lahrrach (MEA) et Béni Amir.

## Règles métier codées

- Le choix de la criticité reste au préparateur.
- Les degrés 1 à 5 suivent les procédures d'achat configurées ; le degré 6 est un parcours autonome de cession.
- Le montant du DPRF est recalculé par Python à partir des lignes structurées ; il est comparé au montant déclaré.
- L'avenant est contrôlé séparément : ratio de l'avenant au montant initial, admissible jusqu'à 20 % inclus ; au-delà, retour au choix de procédure.
- La hausse de consommation est une autre règle : comparaison du montant courant à la moyenne des trois derniers exercices ; une hausse strictement supérieure à 20 % déclenche une lettre justificative. Cette règle ne doit pas être confondue avec le seuil de l'avenant.
- La cession ne passe pas par le calcul de montant ou la hiérarchie d'achat ; une confirmation positive doit couvrir disponibilité et acceptation du transfert.

## Choix de conception à confirmer

- Les frontières exactes des seuils de délégation hiérarchique ne sont pas détaillées sans ambiguïté dans les éléments de référence. Le prototype utilise : `<1 MDH` BDM ; `1 à <2 MDH` N-2 ; `2 à 5 MDH inclus` N-1 ; `>5 MDH` Directeur de Site. Cette convention doit être validée par le référent métier.
- La moyenne arithmétique des trois montants annuels précédents est utilisée comme base de comparaison de la hausse de consommation. Si la règle interne OCP emploie une autre base (cumul, moyenne pondérée, consommation physique), elle doit être substituée après confirmation.
- Les contacts e-mail partenaires sont les trois adresses fournies par l'utilisatrice, affectées dans l'ordre de la liste aux trois mines partenaires. L'affectation et la propriété de chaque boîte sont à confirmer.
- L'illustration d'accueil est une représentation schématique du réseau, pas une carte géographique ni une source de coordonnées.


## Périmètre de la livraison 1.2.9

Le cahier des charges initial mentionne une API d'intégration. Cette API FastAPI n'est pas utilisée par les interfaces Streamlit finales et a été retirée de la livraison académique 1.2.9 afin de réduire les composants non exploités. Les fonctionnalités métier utiles restent accessibles depuis l'application Streamlit.
