# Agent intelligent d’accompagnement à l’approvisionnement PDRC

**Prototype académique – Bureau des Méthodes, Mine de Sidi Chennane**

## 1. Présentation du projet

Cette application accompagne le préparateur dans la constitution, le contrôle et le suivi des dossiers d’approvisionnement en pièces de rechange et consommables (PDRC).

Elle regroupe dans un même environnement les contrôles métier, l’analyse documentaire assistée par intelligence artificielle, la gestion des validations hiérarchiques, les échanges par courriel et le suivi des dossiers.

Les contrôles chiffrés et les règles d’orientation sont exécutés par Python. L’intelligence artificielle intervient en complément pour faciliter l’examen des documents et la compréhension des échanges. La décision finale reste sous la responsabilité du préparateur.

Il s’agit d’un prototype académique destiné à la démonstration. Il ne constitue pas un système officiellement homologué par OCP et ne remplace pas les procédures internes.

## 2. Parcours d’approvisionnement

Le préparateur sélectionne la criticité du besoin. L’application détermine ensuite le parcours documentaire correspondant.

| Criticité | Procédure | Principales pièces attendues |
|---|---|---|
| 1 | NORMALE | DPRF |
| 2 | ACC – Accord-cadre | DPRF et lettre de confirmation du montant |
| 3 | CONSULTATION RESTREINTE | DPRF et lettre de consultation |
| 4 | GRÉ À GRÉ | DPRF, lettre justificative et devis fournisseur |
| 5 | AVENANT | DPRF, lettre justificative et contrôle du ratio |
| 6 | CESSION | Parcours spécifique de cession inter-mines |

Les pièces attendues et les règles associées sont centralisées dans `src/approvisionnement/procedures.py`.

### Constitution et contrôle du dossier

Les documents PDF, XLSX, XLS et DOCX peuvent être importés pour constituer le dossier. Les contrôles automatisés portent notamment sur les références, les quantités, les prix unitaires, les montants et la cohérence des données du DPRF.

Le montant du dossier est recalculé à partir des lignes structurées du DPRF. Lorsque le total général déclaré n'est pas détecté, le montant recalculé peut être retenu pour l'orientation, sous réserve qu'il soit positif et qu'aucune anomalie financière bloquante ne soit constatée.

La présence d'un document ne garantit pas la conformité de son contenu. Les informations manquantes ou les incohérences sont signalées selon leur niveau d'importance.

### Contrôles métier

Deux contrôles de 20 % sont appliqués indépendamment :

- **Avenant :** comparaison du montant de l'avenant avec le montant initial de la commande. Le seuil de 20 % inclus est admissible dans le prototype ; un dépassement bloque le parcours.
- **Hausse de consommation :** une consommation courante supérieure de plus de 20 % à la moyenne des trois exercices précédents entraîne une demande de lettre justificative lorsque les données nécessaires sont disponibles.

Ces règles correspondent au paramétrage du prototype et doivent être confirmées par le référent métier avant toute utilisation opérationnelle.

## 3. Circuit de validation hiérarchique

L'orientation est déterminée à partir du montant calculé du dossier.

| Montant du dossier | Niveau de validation proposé |
|---|---|
| 0 DH < montant < 1 MDH | BDM |
| 1 MDH ≤ montant < 2 MDH | N-2 |
| 2 MDH ≤ montant ≤ 5 MDH | N-1 |
| Montant > 5 MDH | Directeur de Site / Chef de mine |

La page **Configuration des validations** permet de gérer les adresses électroniques des quatre niveaux : BDM, N-2, N-1 et Directeur de Site.

Les adresses peuvent être modifiées depuis l'interface et sont conservées dans la base de données locale. Elles sont prioritaires sur les valeurs définies dans le fichier `.env`.

La modification des destinataires ne change ni les seuils financiers, ni les règles d'affectation, ni l'ordre du circuit de validation.

## 4. Gestion des cessions inter-mines

Le parcours de cession permet de solliciter une autre mine lorsqu'un article est recherché. Le préparateur renseigne les informations relatives à l'article, sa référence et la quantité demandée, puis sélectionne la mine concernée.

La recherche de disponibilité s'appuie sur les relevés de stock importés dans l'application. Elle ne repose pas sur une connexion en temps réel à SAP, Oracle ou ISE.

### Gestion des destinataires

La configuration des cessions est indépendante du circuit hiérarchique d'approvisionnement. Pour chacune des trois mines partenaires, la page de configuration permet d'enregistrer une ou plusieurs adresses électroniques des responsables concernés.

Lorsqu'une mine est sélectionnée dans une demande de cession, l'application récupère automatiquement les adresses qui lui sont associées. Les adresses enregistrées depuis l'interface sont prioritaires ; les contacts définis dans `src/approvisionnement/mines.py` restent disponibles comme valeurs de référence et de secours.

### Traitement des réponses

Les courriels reçus sont rattachés au dossier afin de faciliter leur consultation et leur suivi. L'analyse assistée par IA peut examiner le contenu de la réponse et relever les éléments relatifs à la disponibilité de l'article et à l'accord de transfert.

Une réponse ambiguë ou incomplète peut faire apparaître un avertissement invitant à demander une clarification. Cette analyse reste une aide à la décision : elle ne bloque pas la validation et ne décide pas automatiquement de l'issue de la cession.

**Le préparateur conserve la responsabilité de la décision finale et confirme manuellement la validation du dossier.**

## 5. Apport de l'intelligence artificielle

L'application utilise le fournisseur GroqCloud pour proposer trois fonctions complémentaires :

1. **Analyse documentaire :** examen des pièces, recherche d'incohérences et présentation de constats accompagnés d'éléments justificatifs disponibles.
2. **Assistance à la rédaction :** préparation de projets de courriers à partir des informations du dossier, avec vérification par le préparateur avant envoi.
3. **Analyse des réponses de cession :** identification des éléments exprimant une disponibilité, un accord de transfert ou un besoin de clarification.

L'IA ne remplace pas les contrôles Python. Les calculs financiers, les seuils, les règles d'orientation et les changements de statut restent sous le contrôle de l'application et du préparateur.

Les résultats de l'analyse doivent être interprétés comme une aide à l'examen du dossier et non comme une certification de conformité.

**Confidentialité :** lorsque l'analyse IA est activée, le texte extrait des documents est transmis au fournisseur Groq configuré. L'utilisation de documents confidentiels ou de données personnelles réelles nécessite une autorisation préalable et une vérification des conditions de traitement applicables.

## 6. Interfaces disponibles

L'application est organisée autour des espaces suivants :

| Espace | Fonction |
|---|---|
| Accueil | Vue générale et accès aux fonctionnalités |
| Dossiers d'approvisionnement | Création des dossiers, import des pièces, contrôles, analyse, orientation et cession |
| Tableau de bord | Suivi synthétique des dossiers enregistrés |
| Configuration des validations | Gestion des destinataires hiérarchiques et des contacts de cession par mine |
| Centre de courriels | Consultation des transmissions et des réponses associées aux dossiers |
| Historique et exports | Consultation de l'historique et génération de rapports PDF et Excel |

L'analyse IA est intégrée au parcours du dossier. Les fonctions de cession inter-mines sont accessibles depuis le parcours dédié.

## 7. Messagerie et paramètres

Les échanges électroniques reposent sur SMTP pour l'envoi et IMAP pour la réception. Une boîte de messagerie autorisée doit être configurée.

Le fichier `.env` contient notamment les paramètres suivants :

- `GROQ_API_KEY` : clé nécessaire à l'utilisation des fonctions IA.
- `SMTP_USER`, `SMTP_PASSWORD` et `SMTP_FROM` : paramètres d'envoi.
- `IMAP_USER` et `IMAP_PASSWORD` : paramètres de réception.

Les paramètres de messagerie doivent être vérifiés avant tout envoi réel. Selon la configuration du compte Gmail, un mot de passe d'application peut être nécessaire.

Les scripts disponibles dans `scripts/` permettent notamment de diagnostiquer la messagerie, de tester le fournisseur IA et de lancer les évaluations.

## 8. Données et limites du prototype

Les principales données métier sont conservées localement dans SQLite, dans le fichier `data/pdrc_prototype.sqlite3`, créé automatiquement au premier lancement.

Les rapports PDF et Excel sont produits à partir des informations enregistrées et des résultats disponibles dans l'application.

Le prototype présente les limites suivantes :

- Les relevés de stock sont importés ponctuellement ; aucune synchronisation en temps réel avec un ERP n'est disponible.
- Aucune connexion opérationnelle à SAP, Oracle, ISE ou à une plateforme OCP n'est intégrée.
- L'application ne dispose pas d'un système complet d'authentification et de gestion des habilitations multi-utilisateurs.
- Les règles métier et les seuils doivent être validés par les responsables concernés avant toute utilisation réelle.

Pour la démonstration, l'application doit être exécutée localement et ne doit pas être exposée sur Internet ou sur un réseau non maîtrisé.

## 9. Installation et lancement sous Windows

**Prérequis :** Python 3.11 ou 3.12, PowerShell et une connexion Internet pour installer les dépendances.

Depuis le dossier principal du projet, exécuter :

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\installer_windows.ps1
.\.venv\Scripts\Activate.ps1
python -m streamlit run app.py
```

Pour lancer les tests automatisés :

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest -q
```

Le script d'installation crée le fichier `.env` depuis `.env.example` uniquement si celui-ci n'existe pas déjà.

**Précaution :** avant toute mise à jour, sauvegarder la base SQLite et conserver le fichier `.env` existant. Ne pas supprimer le dossier `data` si les dossiers enregistrés doivent être préservés.

## 10. Organisation du projet

```text
agent_pdrc_livraison/
├── app.py
├── pages/                   # Interfaces de l'application
├── src/approvisionnement/   # Règles métier, IA, messagerie et persistance
├── tests/                   # Tests automatisés
├── scripts/                 # Installation, diagnostic et lancement
├── docs/                    # Documentation et référentiels métier
├── examples/                # Jeux de données et scénarios d'évaluation
├── templates/               # Modèles d'import
├── assets/                  # Ressources visuelles
├── data/                    # Base de données SQLite locale
├── reports/                 # Rapports générés
├── .env.example
└── requirements.txt
```

Les règles métier et les conventions retenues pour le fonctionnement du prototype sont détaillées dans `docs/REFERENTIELS_METIER.md`.