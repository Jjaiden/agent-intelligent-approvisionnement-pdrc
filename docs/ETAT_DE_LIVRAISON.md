# État de livraison — Prototype PDRC, version 1.2.9

| Composant | État dans cette livraison | Réserve |
|---|---|---|
| Six procédures / parcours | Présent | Règles frontières à faire confirmer |
| Lecture et contrôle DPRF | Présent | Dépend de la structure et de la qualité du fichier |
| Recalcul du montant à partir des lignes DPRF | Présent | Si extraction structurée fiable et montant calculé positif |
| Contrôle avenant 20 % | Présent | Calcul Python ; règle métier à confirmer |
| Contrôle hausse de consommation >20 % sur trois ans | Présent | Règle paramétrée ; source interne à confirmer |
| Orientation hiérarchique | Présent | Convention aux frontières à confirmer |
| Analyse IA documentaire | Présent, facultatif | Qualité à réévaluer sur le benchmark de 24 scénarios |
| Rédaction assistée des courriels | Présent, facultatif | Relecture et confirmation du préparateur |
| Compréhension IA des réponses de cession | Présent, facultatif | Suggestion ; confirmation humaine obligatoire |
| Cession inter-mines | Présent dans le parcours dossier | Stock par imports ; destinataires de test à confirmer |
| Configuration des quatre niveaux hiérarchiques | Présent | Adresses à renseigner et vérifier |
| SMTP / IMAP | Code présent | Nécessite des identifiants fournis par l'utilisateur |
| Export PDF et Excel | Présent | Restitue les données enregistrées et disponibles |
| API FastAPI autonome | Retirée | Non utilisée par l'application Streamlit livrée |
| Connexion directe SAP / Oracle / ISE | Non incluse | Hors périmètre du prototype |
| Authentification et habilitations multi-utilisateurs | Non incluses | Usage local de démonstration uniquement |
| Prévisions OPEX / prix | Exclues | Hors périmètre de cette livraison |
| Comparaison multicritère des offres | Exclue | Hors périmètre de cette livraison |

## Tests et validation

La suite automatisée couvre les règles métier, les procédures, la persistance, la messagerie, les exports et les contrats IA. Un test automatisé réussi ne remplace pas un test de connexion SMTP/IMAP, une vérification fonctionnelle dans le navigateur, un benchmark de qualité IA ou une validation par le référent métier.

## Sécurité de la livraison

- Aucun fichier `.env` réel ni base SQLite personnelle n'est distribué.
- Le fichier `.env.example` contient uniquement des paramètres de démonstration sans secrets.
- Le dossier `data` est livré vide ; la base est créée automatiquement au lancement.
- Le dossier `.venv`, les caches et les sauvegardes temporaires sont exclus.
- Ne pas activer les courriels ni l'envoi de contenu à un fournisseur IA avant d'avoir configuré les comptes et vérifié l'autorisation de traitement des données.
