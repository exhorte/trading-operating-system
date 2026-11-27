# 09 — Architecture cible v2 (définitive pour la transformation)

> **Complété le 2026-11-26 par `13_COMPLETE_TARGET_ARCHITECTURE.md`**, qui fait autorité sur les contextes, la topologie des processus,
> les protocoles, la gouvernance, le portefeuille et la chaîne d'ordre multi-stratégies. Ce document reste vrai pour ce qu'il décide ; ses
> écarts avec 13 sont listés en 13 §15 (dont : autorisation `DEMO` humaine seulement par défaut, protocole des hôtes par tuyau, porte de
> risque = décision du noyau).

Date : 2026-11-26. **Remplace `02_TARGET_ARCHITECTURE.md`**. Ce document-là gardait le moteur maison et prévoyait un « SDK Trading OS »
parallèle ; celui-ci adopte un **moteur principal externe**. Il s'appuie sur la Phase 0 (00–07), la revue des ADR (08) et la recherche
open source (`docs/opensource/`). Les ADR 0046 à 0050 rendent ces choix opposables.

## 1. Le changement de philosophie

Avant : un système construit autour d'une stratégie (S01), auquel on essayait d'adapter les autres.
Après : une **plateforme qui accueille des stratégies**. Une stratégie apporte sa logique, Trading OS fournit tout le reste : données,
runtime, portefeuille, risque, dimensionnement, ordres, exécution, surveillance, journal, réconciliation, reprise et sécurité.

Trois principes structurent l'ensemble :

1. **Un moteur principal : NautilusTrader v2.** Les stratégies sont des stratégies Nautilus, quel que soit l'environnement : backtest,
   simulation, paper, démo, live. Les autres cadres (Jesse, Backtrader, Freqtrade) n'entrent que par des **adaptateurs d'import**, un par un,
   quand une vraie stratégie le demande.
2. **Trading OS garde l'autorité financière.** Risque du compte et du portefeuille, règles du fournisseur, Guardian, dimensionnement,
   exécution idempotente vers MT5, `UNKNOWN` jamais rejoué, réconciliation. Ce noyau est le seul à parler au courtier.
3. **Liberté du code, frontière de l'argent.** Les agents (humains ou IA) peuvent tout faire sur le code, la recherche et les
   environnements simulés. Ils ne peuvent ni donner une autorisation d'exécution réelle, ni changer une limite de risque en exploitation,
   ni voir un secret. Cette frontière est **technique** : rôles de base de données, capacités des jetons, chemin d'ordre unique. Une consigne
   écrite ne suffit pas.

## 2. Vue d'ensemble

```text
                ┌──────────────────────────── COCKPIT (Next.js 16) ─────────────────────────────┐
                │ Command Center · Research Studio · Strategy Mgmt · Trading · Risk · Data · Agents · System │
                └───────────────▲───────────────────────────────▲───────────────────────────────┘
                                │ API (FastAPI, jetons à capacités)
┌───────────────────────────────┴──────────────── CŒUR TRADING OS (Python) ─────────────────────────────────────┐
│ PLATFORM                       RESEARCH                       AUTORITÉ FINANCIÈRE (gardée)                    │
│  registry  (stratégies,        data   (catalogue Parquet       risk       (compte, grille, fournisseur,       │
│            versions immuables)        Nautilus + manifeste)               allocation par stratégie)           │
│  importer  inspector           backtest (BacktestEngine)       execution  (idempotence, UNKNOWN, résolution)  │
│  engine/   ← SEULE frontière   lab    (Optuna, walk-forward,   positions  · guardian · reconciliation         │
│            avec Nautilus              Monte Carlo, partition   accounts / providers (ADR 0036)                │
│  deployments (env × autorisation)     finale verrouillée)      journal · audit                                │
│  runtime   (hôtes, superviseur) experiments                    mt5 transport · workers · agent MQL5           │
│ AGENTS (phase F) : registre, outils à capacités ─── aucune capacité financière ───┐                           │
└───────────────┬───────────────────────────────┬────────────────────────────────────┴───────────┬──────────────┘
                │ processus hôte par déploiement │ conteneur Docker (code importé)              │ TCP 127.0.0.1:9765
                ▼                               ▼                                                ▼
     LiveNode / BacktestEngine Nautilus   stratégie isolée (réseau coupé,              Agent MQL5 ─► MT5 ─► courtier
     + TradingOsExecutionClient           lecture seule, stdio JSON)
```

## 3. Le chemin d'un ordre (live et démo)

```text
Stratégie (Nautilus)
  └─ TradingOsStrategy.enter(side, stop, target)     la stratégie ne fixe jamais la taille
       ├─ contrôle de portefeuille et d'exposition     conflits entre stratégies, allocation
       ├─ aperçu du risque + dimensionnement           mêmes fonctions pures qu'en backtest
       └─ ordre bracket Nautilus
            └─ RiskEngine Nautilus (précision, débit, notionnel)
                 └─ ExecutionEngine Nautilus
                      └─ TradingOsExecutionClient     ADAPTATEUR → API du cœur, jeton du déploiement
                           └─ TradeIntent → Risk Engine Trading OS     DÉCISION QUI FAIT FOI
                                └─ Money management (taille recalculée, jamais agrandie)
                                     └─ Execution Engine (commande idempotente, trace)
                                          └─ Agent MQL5 → MT5 → courtier
       ◄── acquittements, remplissages, refus, réconciliation remontent vers Nautilus (OrderAccepted / Filled / Rejected)
```

Invariants :
- Le **seul** chemin vers le courtier passe par le cœur. Un déploiement n'a ni identifiant ni jeton du courtier.
- Le cœur **refait** la décision de risque : l'aperçu côté stratégie n'est qu'un aperçu. Une taille demandée peut être **réduite** ou
  refusée, jamais agrandie.
- Commande, décision de risque, ACK, résultat et réconciliation restent des enregistrements distincts. Une commande `UNKNOWN` n'est jamais
  rejouée.
- Sous `HALT`, les nouvelles entrées s'arrêtent mais la gestion des positions ouvertes continue (ADR 0033).

En **backtest** et en **paper**, le client d'exécution est celui du venue simulé de Nautilus. Les mêmes fonctions pures de risque et de
dimensionnement sont appelées par `TradingOsStrategy` : c'est ce que l'essai du 2026-11-26 a montré (21 entrées refusées par le verrou de
perte journalière, à l'intérieur de Nautilus).

## 4. Le contrat de stratégie

- **Base :** `nautilus_trader.trading.Strategy` (cycle de vie `on_start`/`on_stop`, abonnements, `on_bar`, `on_quote`, `on_order_*`,
  `on_position_*`, minuteries, cache, horloge). Pas de seconde API concurrente.
- **Ajout Trading OS :** `TradingOsStrategy`, qui hérite de la classe Nautilus et fournit :
  - `enter(side, stop, target | exit_plan, tag)`, qui dimensionne et contrôle ;
  - `risk_port` : aperçu du risque, que le backtest ou le cœur injecte ;
  - un `manifest` : instruments, unités de temps, paramètres et leur schéma, dépendances.

  Un appel direct à `submit_order` par une stratégie importée est signalé par l'inspecteur. En live, il serait de toute façon redécidé par
  le cœur.
- **Configuration :** un dataclass figé, sérialisé de façon canonique, dont l'empreinte (`config_hash`) entre dans la version. En v2, la
  `StrategyConfig` de Nautilus n'est pas héritable.
- **État :** `on_save` / `on_load` de Nautilus, gardés par Trading OS avec la version.
- **Compatibilité :** une stratégie qui a besoin d'une fonction absente (carnet profond, options) reçoit un **rapport d'incompatibilité**
  de l'inspecteur. On ne la fait jamais entrer de force.

## 5. Bibliothèque, versions, import, inspection

- **Stratégie** (identité : nom, auteur, provenance, licence, cadre d'origine) → **versions immuables** (empreinte du code, des
  dépendances verrouillées et du schéma de paramètres, version parente, auteur `human` ou `agent:<id>`) → **configurations** (paramètres,
  `config_hash`). Toute modification crée une nouvelle version. Rien n'est effacé ; une version peut être retirée.
- **Statuts d'une version :** `DRAFT → INSPECTED → BACKTESTED → VALIDATED → APPROVED → DEPLOYED`, et `RETIRED`. `APPROVED` est un geste
  humain ; c'est lui qui fait d'une stratégie importée « la stratégie de l'utilisateur » (ADR 0046).
- **Import :** ZIP, fichiers, dépôt Git (branche, commit), projet structuré. Il détecte le cadre et la stratégie, lit la licence (règles
  dans `docs/opensource/LICENSE_COMPLIANCE.md`), verrouille les dépendances et fait une analyse de sécurité statique (imports réseau,
  système, sous-processus).
- **Inspection :** analyse de l'AST (entrées, sorties, indicateurs, filtres, unités de temps, stops, cibles, paramètres), carte des règles,
  rapport de compatibilité. Les agents y ajoutent explications, faiblesses, hypothèses et suggestions de tests, toutes **tracées**.

## 6. Runtime, environnements, autorisations

| Environnement | Données | Exécution | Où vivent les résultats | Autorisation exigée |
|---|---|---|---|---|
| `BACKTEST` | catalogue historique | venue simulé Nautilus | schéma `research` | aucune |
| `SIMULATION` | rejeu historique au rythme réel | venue simulé | `research` | aucune |
| `PAPER` | live, par le cœur | venue simulé (pas d'ordre courtier) | tables du déploiement, marquées `PAPER` ; jamais le journal du compte (ADR 0041) | aucune |
| `DEMO` | live | cœur → compte démo | journal du compte | autorisation `DEMO`, donnée par Exhorte ou par un agent qui a la capacité démo |
| `LIVE` | live | cœur → compte réel | journal du compte | autorisation `LIVE` **humaine**, enregistrée, révocable, avec échéance ; aucun agent ne peut la créer |

- **Hôtes :**
  - Une stratégie de confiance (écrite dans le dépôt) tourne dans un **processus hôte par déploiement** : un LiveNode Nautilus et son client
    d'exécution.
  - Une stratégie **importée** tourne dans un **conteneur Docker** : réseau coupé, système de fichiers en lecture seule, `cap-drop ALL`,
    limites de mémoire, de CPU et de processus, utilisateur non root.
  - En backtest, tout le moteur tourne dans le conteneur. Les données sont montées en lecture seule et les résultats écrits dans un
    dossier de sortie.
  - En live, un proxy côté hôte relaie les événements de marché et reçoit les intentions par stdio (JSON par lignes, le même principe que
    les workers MT5).
- **Superviseur :** démarrage, suspension, arrêt et redémarrage par déploiement. Une exception dans un rappel de stratégie est un défaut
  remonté (Nautilus v2 la journalise et continue). Une stratégie qui ne répond plus est arrêtée, et ses positions restent gérées.
- **Le niveau du compte (ADR 0044) reste à part :** `AUTONOMOUS` ou `HALTED`. Un compte en argent réel ne démarre jamais sans geste humain.

## 7. Risque à trois niveaux

1. **Stratégie (allocation)** : risque par trade, risque ouvert, positions, budget de perte journalière, instruments autorisés. Ces valeurs
   entrent comme **plafonds supplémentaires** dans le minimum (`resolve_risk_allowance(extra_caps=…)`, déjà en place pour N8). Elles ne
   relèvent jamais une limite du compte.
2. **Compte** : les portes existantes (pertes jour, semaine et totale, grille dynamique, nombre de trades, positions, corrélation, spread,
   séance, news, connexion) et les règles du fournisseur (ADR 0036). Les valeurs de référence actuelles sont **inchangées**.
3. **Portefeuille** : agrégation du risque ouvert et de l'exposition par instrument et par devise entre stratégies. Il détecte les
   intentions contraires (deux stratégies opposées sur le même instrument) ; par défaut la seconde est refusée avec une raison.

Aucune stratégie ne lit ni n'écrit ses propres limites. Une limite d'exploitation ne change que par un geste humain enregistré.

## 8. Données

- **Recherche** : `ParquetDataCatalog` Nautilus (cotations, trades, barres, instruments) sous `var/catalog/`. Chaque jeu a un
  **manifeste** : source, terminal et serveur, instrument, période, fuseau, nombre de lignes, empreinte SHA-256, contrôles de qualité (trous,
  doublons, spreads aberrants, week-ends). Les sources : MT5 (`copy_ticks_range`, `copy_rates_range`) et l'import CSV ou Parquet.
- **Transactionnel et live** : TimescaleDB, comme aujourd'hui. Les données volumineuses de marché ne vont **pas** dans la base
  transactionnelle.
- **Partitions** : chaque jeu de recherche déclare ses fenêtres `TRAIN`, `VALIDATION` et `FINAL_TEST`. `FINAL_TEST` est **verrouillée** : tout
  accès passe par une fonction qui l'enregistre dans un registre append-only, et l'optimisation n'y a jamais accès (ADR 0047).

## 9. Laboratoire quantitatif

- **Backtest reproductible** : chaque exécution enregistre l'empreinte du code, de la configuration et des données, la version du moteur,
  les modèles de remplissage, de frais et de latence, et la graine. Deux exécutions identiques donnent le même résultat (vérifié le
  2026-11-26).
- **Coûts** :
  - spread variable : les cotations bid/ask réelles ;
  - commission : celle du porteur, mesurée (ADR 0036) ;
  - swap : module CFD de Nautilus ;
  - glissement et latence : modèles Nautilus ;
  - barre ambiguë : pessimiste par défaut, comme dans l'ADR 0026.
- **Optimisation** : Optuna (grille, aléatoire, TPE ou GP, multi-objectif), dont les études sont rangées dans PostgreSQL. Le but est la
  **robustesse**, pas le meilleur historique : chaque rapport donne le nombre d'essais, la sensibilité des paramètres, la stabilité par
  fenêtre et le Sharpe dégonflé.
- **Robustesse** :
  - walk-forward avec ré-optimisation par fenêtre (désormais permis) ;
  - Monte Carlo par blocs de jours (code existant) ;
  - tests de stress : spread ×2 et ×3, glissement, latence ;
  - sensibilité des paramètres.
- **Analytique** :
  - statistiques de l'analyseur Nautilus, plus les nôtres ;
  - explorateur de trades (chaque trade sur son graphique, lightweight-charts) ;
  - comparaisons entre stratégies et entre versions (ECharts).

## 10. Base de données (ajouts, migration additive `0007`, **écrite et testée le 2026-11-26**, pas appliquée à la vraie base)

Schéma `research` séparé, pour ne pas croiser les anciennes tables `backtest_*` / `holdout_*` encore présentes dans la vraie base.
Fichier : `python/trading_os/infrastructure/database/migrations/0007_research_schema.sql` ; tests : `python/tests/db/test_research_schema.py`.

| Table | Rôle |
|---|---|
| `strategy`, `strategy_version`, `strategy_version_status`, `strategy_config` | bibliothèque ; versions immuables ; **statut = historique** (la vue `strategy_version_current` donne le dernier) |
| `dataset`, `dataset_partition`, `final_test_access` | jeux, partitions (TRAIN < VALIDATION < FINAL_TEST dans le temps), registre append-only des accès à la partition finale |
| `experiment`, `optimization_study`, `backtest_run` | hypothèses et protocoles (immuables), études Optuna, exécutions |
| `deployment`, `deployment_authorization`, `deployment_event` | déploiements ; autorisations (écrites **seulement** par le rôle propriétaire = geste humain) ; journal |

`agent_task` et `agent_action` viennent avec le centre des agents (lot F3, migration `0008`) : leur forme dépend de ce que cet écran fera
vraiment, et une migration appliquée ne se réédite pas.

**Ce que la base refuse elle-même** (testé contre un vrai PostgreSQL) :
- Tout l'historique est en ajout seul : version, configuration, statut, jeu, partition, expérience, accès à la partition finale, événement de
  déploiement. Les autres tables (stratégie, exécution, étude, déploiement, autorisation) refusent seulement la suppression.
  Dans les deux cas, ni `UPDATE`/`DELETE` ni `TRUNCATE` ne passent.
- Partition finale : un backtest dessus exige un accès enregistré **avant**, pour ce run précis ; un essai d'optimisation ne la lit jamais ;
  un agent ne peut ni la lire, ni y mettre un run en file.
- Un déploiement `DEMO` ou `LIVE` n'est créé que pour une version `APPROVED`, ne démarre que sous une autorisation valide de son niveau
  (accordée, non révoquée, non expirée), et ne change jamais de version, de configuration, d'environnement ni de compte.
  Une autorisation ne s'édite pas : elle se révoque, une fois.
- Un run `completed` porte son manifeste (moteur, version, empreintes) : sans lui il n'est pas rejouable, donc pas un résultat.

**Rôles** (créés par la migration, sans connexion et sans mot de passe) :
- `tradingos_research` : les travailleurs de recherche. Ils enregistrent des données, des versions et des runs, finissent les runs, créent des
  déploiements simulés ; jamais d'autorisation, jamais `APPROVED`.
- `tradingos_agent` : ce que les outils d'un agent utilisent. Ils proposent versions, configurations, expériences et études, mettent des runs
  en file, créent des déploiements simulés ; ni jeu, ni partition, ni accès final, ni autorisation, ni résultat de run.
- Ni l'un ni l'autre n'atteint la moindre table hors de `research` (règles de risque, comptes, ordres, migrations) : vérifié table par table.
- Le rôle **propriétaire**, celui du cœur, garde tout : c'est le geste humain.
- Un humain crée les rôles de connexion et leurs mots de passe, hors de ce dépôt :
  `CREATE ROLE <connexion> LOGIN PASSWORD '<gardé dans le trousseau du système>' IN ROLE tradingos_agent;` Claude n'en voit jamais un.

**Ce que les services gardent** : qu'un humain soit bien derrière une approbation ou une autorisation (jeton du cockpit), l'arrêt d'un déploiement
dont l'autorisation expire en cours de route, que la partition tienne dans les dates du jeu, le contenu des colonnes JSON.

**Aucune clé étrangère** vers les tables du cœur : un `TRUNCATE ... CASCADE` de celles-ci (la fixture de tests le fait) atteindrait l'historique.

## 11. Réponses aux huit questions de la directive (§24)

1. **Ce qui est conservé.**
   - `domain/risk` (portes, grille, dimensionnement, allocation), `domain/positions` (Position Manager), Guardian.
   - `domain/execution` (états, idempotence, `UNKNOWN`, résolution par trace, validation), réconciliation.
   - `domain/accounts` et `domain/providers` (ADR 0036), transport et workers MT5 (ADR 0037), agent MQL5.
   - Lanceur, superviseur, journal, sécurité (jetons, `Origin`), TimescaleDB et ses migrations, contexte d'analyse, les tests existants.
2. **Ce qui est remplacé.**
   - `services/strategy.py` (stratégies câblées en dur) par le registre et le runtime Nautilus.
   - Le banc `domain/validation/` par les backtests Nautilus et le laboratoire.
   - S01 et S02 comme « variantes » par deux stratégies enregistrées sur `TradingOsStrategy`, qui **réutilisent** `evaluate_setup` et
     `plan_position`.
   - L'échelle des modes par les deux états de l'ADR 0044 plus les déploiements.
   - La navigation du cockpit.
3. **Ce qui est supprimé, après migration.**
   - `domain/validation/`, une fois le test de parité passé.
   - La plomberie « variante » de S02.
   - La lecture de compatibilité `SIMULATED` de `wire.py`, quand tous les agents sont en 1.15.
   - Les modes `OFF`, `OBSERVE`, `CONFIRM` et `ARMED` (ADR 0044).
   - Les anciennes tables `backtest_*` et `holdout_*`. Cette suppression est destructive : sauvegarde **et** accord explicite d'Exhorte
     d'abord.
   - L'étape « purge » de l'ADR 0045 est **annulée**.
4. **Ce qui est reconstruit.** La couche stratégie (SDK, registre, versions, import, inspection), le runtime et le superviseur des
   stratégies, le gestionnaire de déploiements, le centre de données (catalogue et manifestes), le suivi d'expériences, les écrans du
   cockpit.
5. **Ce qui est importé ou intégré.**
   - NautilusTrader v2, Optuna, Polars, PyArrow, lightweight-charts, ECharts, Docker.
   - Plus tard : Claude Agent SDK, et les adaptateurs Jesse, puis Backtrader, puis Freqtrade.
6. **Technologies nouvelles.** Un moteur à cœur Rust exposé en Python (Nautilus v2), un catalogue Parquet et Arrow, Optuna, des conteneurs
   d'isolation, et plus tard un SDK d'agents.
7. **Migrations.**
   - Base : migration additive `0007` (schéma `research` et rôles).
   - Données : historique XAUUSD importé de MT5 dans le catalogue.
   - Stratégies : S01 et S02 portées sur le SDK, avec un **test de parité** contre `evaluate_setup` sur les mêmes barres.
   - Règles de risque : inchangées.
   - Suppressions destructives : plus tard, sur accord.
   - Documentation : ADR 0046 à 0050, `CLAUDE.md`, `AGENTS.md`.
8. **Dépendances entre phases.** Détail dans `10_MIGRATION_PLAN_V2.md`.

```text
A (revue) ─► B (open source) ─► C (fondations : ADR, frontière moteur, SDK, schéma research)
                                   ├─► D (registre, import, inspection, versions)
                                   └─► E (catalogue, backtest, analytique, expériences)
                                          └─► F (laboratoire : Optuna, walk-forward, Monte Carlo, agents)
                                   D + E ───► G (runtime live, client d'exécution, déploiements, multi-stratégies)
                                   C … G ──► H (cockpit, écran par écran à mesure que l'API existe)
                                   tout ───► I (validation : simulation, puis démo) ─► J (stabilisation, nettoyage)
```
