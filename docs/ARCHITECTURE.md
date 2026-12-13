# Architecture du prototype PDRC — version 1.2.9

```text
Application Streamlit
  ├─ Accueil et tableau de bord
  ├─ Parcours dossier : achats et cession
  ├─ Configuration des destinataires hiérarchiques
  ├─ Centre de courriels
  └─ Historique et exports PDF / Excel
          │
          ▼
Services Python métier
  ├─ criticité, procédures et workflow
  ├─ pièces requises et extraction documentaire
  ├─ analyse DPRF et contrôles financiers
  ├─ contrôle avenant et hausse de consommation
  ├─ orientation hiérarchique
  ├─ configuration des contacts
  └─ parcours de cession inter-mines
          │
          ├──────── GroqCloud (fonctions IA facultatives)
          │           ├─ analyse documentaire
          │           ├─ rédaction assistée
          │           └─ compréhension des réponses de cession
          │
          ├──────── SMTP / IMAP (comptes configurés par l'utilisateur)
          ├──────── SQLite locale
          │           ├─ dossiers et événements
          │           ├─ paramètres et contacts
          │           ├─ courriels et analyses IA
          │           └─ stocks importés
          └──────── Exports PDF / Excel
```

## Principes de conception

- Streamlit constitue l'interface utilisateur principale ; aucune API FastAPI n'est livrée dans cette version.
- Python reste responsable des calculs, seuils, contrôles déterministes et transitions de workflow.
- Le modèle IA produit des constats ou des propositions ; les contrats Python vérifient leur structure et la présence des éléments de preuve attendus.
- Le préparateur reste responsable de la criticité, de la revue des constats et de la confirmation des décisions.
- Une cession exige une preuve de disponibilité et un accord explicite de transfert, puis une confirmation humaine.
- Les stocks importés sont des instantanés CSV, pas des lectures en temps réel de SAP / Oracle / ISE.
- SQLite est un stockage local de prototype. La livraison est configurée pour une démonstration locale, sans authentification applicative ni habilitations multi-utilisateurs.
- Le contenu extrait envoyé à Groq doit être considéré comme un transfert vers un fournisseur externe ; ne pas y soumettre de données confidentielles sans autorisation.
