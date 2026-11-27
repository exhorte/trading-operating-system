# ADR 0048 — Agents libres sur le code et la recherche, frontière technique sur l'argent

Date : 2026-11-26. Statut : **accepté** (directive du 2026-11-26, §3 ; consigne d'Exhorte : « ne pas confondre autonomie des agents et
autorité financière »). **Remplace** l'ADR 0005 (l'IA reste en lecture).

## Contexte
L'ADR 0005 empêchait toute IA de proposer quoi que ce soit, au motif que le sentiment n'est pas une direction et qu'une prévision ignore
les chocs macro. La directive veut des agents qui explorent, codent, testent, expérimentent et comparent. Elle veut aussi que l'autorité
financière leur reste fermée, et que cette fermeture **ne dépende pas d'une instruction**.

## Décision
1. **Ce qu'un agent peut faire**, dans les environnements non réels :
   - lire tout le dépôt ;
   - créer, modifier et supprimer du code dans des branches ;
   - installer des dépendances ;
   - écrire et lancer des tests ;
   - importer et inspecter des stratégies, créer des versions et des variantes ;
   - lancer des backtests, des optimisations et des campagnes ;
   - comparer, rédiger des rapports, proposer des ADR et des architectures ;
   - déployer en `BACKTEST`, `SIMULATION` ou `PAPER`.
2. **Ce qu'aucun agent ne peut faire.** Le code l'empêche (ce n'est pas une simple consigne) :
   - créer, prolonger ou relever une autorisation d'exécution `LIVE` ;
   - changer une limite de risque d'exploitation, une règle de compte ou un plafond de fournisseur ;
   - lire un secret (mot de passe du courtier, jetons du cœur, `.env`) ;
   - désactiver le journal d'audit, le Risk Engine ou l'arrêt d'urgence ;
   - envoyer un ordre autrement que par un déploiement autorisé.

   L'approbation d'une version (`APPROVED`) et l'autorisation `LIVE` sont des **gestes humains**.
3. **Comment c'est tenu.**
   - **Rôles PostgreSQL** : `tradingos_agent` n'a aucun droit d'écriture sur les autorisations, les règles de risque ni les règles de
     compte.
   - **Jetons à capacités** : un agent reçoit `code`, `research` et `deploy:simulated`, jamais `finance:*`.
   - **Chemin d'ordre unique** : seul le cœur parle au courtier, sur un déploiement autorisé.
   - **Isolation** : les conteneurs n'ont ni réseau ni secret.

   Un agent peut **proposer** une évolution de ces protections (code, tests, ADR). Sa mise en exploitation suit une validation humaine
   explicite.
4. **Traçabilité.** Toute proposition et toute action d'agent est enregistrée (`agent_task`, `agent_action`) : auteur, entrée, sortie,
   versions touchées.
5. **Mise en garde gardée de l'ADR 0005.** Une stratégie écrite par un agent est une stratégie comme une autre et passe la même validation
   (ADR 0047). Sentiment et prévision de séries ne valent pas direction sans preuve hors échantillon.

## Conséquences
- Le centre des agents (phase F) est construit sur ces capacités. Les outils exposés aux agents sont déclarés dans un registre, avec leur
  capacité.
- Claude Code, qui développe ce dépôt, suit les mêmes limites que les agents intégrés : aucun ordre réel, aucune autorisation `LIVE`, aucun
  secret lu, aucun `push` ni aucune publication sans accord.

## Avancement
- **2026-11-26, lot C4** : la migration `0007` (non appliquée à la vraie base) construit la frontière côté base de données, et 89 tests contre un vrai PostgreSQL la prouvent.
  - Les rôles `tradingos_research` et `tradingos_agent` n'ont ni connexion ni mot de passe, et n'atteignent aucune table hors du schéma `research`.
  - Un agent ne peut ni écrire une autorisation, ni poser `APPROVED`, ni créer ou démarrer un déploiement `DEMO` ou `LIVE`.
  - Il ne peut ni lire ni mettre en file un run sur la partition finale, ni y enregistrer un accès.
  - Il ne peut ni créer un jeu ou une partition, ni écrire un résultat de run.
- Pas encore fait : les jetons à capacités de l'API et les tables des agents (`agent_task`, `agent_action`, lot F3).
