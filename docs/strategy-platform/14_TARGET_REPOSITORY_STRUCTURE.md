# 14 — Arborescence cible du dépôt

Date : 2026-11-26. Statut : **référence de l'organisation du code** (phase 2). Un fichier nouveau va là où ce document le dit ; un dossier
absent d'ici ne se crée pas sans mettre ce document à jour dans le même commit.

## 0. Décisions d'organisation

| # | Décision | Pourquoi |
|---|---|---|
| S1 | **On ne déménage pas le noyau.** `domain/`, `services/`, `infrastructure/` gardent leur place et leurs noms ; ils forment le noyau financier. | 4 000 tests et des centaines d'imports ; un déménagement n'apporte rien à la sécurité ni à la vitesse, et casserait l'historique Git des fichiers les plus sensibles. |
| S2 | **Les nouveaux contextes sont des tranches verticales** sous `trading_os/platform/<contexte>/` : modèles, service, dépôt et règles du contexte au même endroit. | Un agent qui construit un contexte travaille dans un seul dossier ; les frontières se testent par dossier. |
| S3 | **Les routes HTTP restent dans `api/routes/`**, un fichier par contexte ; elles ne contiennent aucune règle, seulement la traduction HTTP ↔ service et la capacité exigée. | Une seule façon d'exposer, un seul endroit pour la sécurité de l'API, génération des types inchangée. |
| S4 | **Le code des stratégies vit hors du paquet `trading_os`**, dans `python/strategies/<nom>/` (stratégies maison) ou dans le magasin d'artefacts (importées). | Une stratégie ne doit dépendre que du SDK et de Nautilus ; un dossier séparé rend la règle testable et fait de chaque stratégie un artefact adressable. |
| S5 | **Le cockpit reste à la racine** (`app/`, `components/`, `lib/`). | Le déplacer sous `web/` toucherait le lanceur, les scripts, les configurations Next et ESLint, sans gain. |
| S6 | **Gouvernance = paquet de premier niveau** (`trading_os/governance/`). | Elle sert l'API, le noyau et la plateforme ; la mettre sous `platform/` la rendrait dépendante de la plateforme. |
| S7 | **La file de travaux vit dans `runtime/jobs/`**, le magasin d'artefacts et l'isolation Docker dans `infrastructure/`. | Ce sont des mécanismes d'exécution et des adaptateurs du monde, pas des contextes métier. |
| S8 | Pas de dossier `core/`, `common/`, `utils/`, `helpers/`, `managers/` ni `interfaces/` génériques. | Ces noms attirent le code sans propriétaire. Un port vit dans le contexte qui en a besoin. |

---

## 1. Vue d'ensemble

```text
trading-operating-system-platform/          (racine du dépôt de code)
├── python/                                  cœur, plateforme, workers, tests
│   ├── pyproject.toml
│   ├── trading_os/                          le paquet
│   ├── strategies/                          stratégies maison (artefacts), NOUVEAU
│   ├── tests/
│   └── spikes/                              essais figés (nautilus_xauusd), lecture seule
├── app/ · components/ · lib/                cockpit Next.js (routes en 18 §2.2, composants en 18 §4.2)
├── docker/                                  images des hôtes et des exécuteurs, NOUVEAU
├── tools/mt5-execution-agent/               agent MQL5 (inchangé)
├── scripts/                                 entrées PowerShell du lanceur (inchangé)
├── docs/                                    strategy-platform/, opensource/, architecture/, runbooks/ (NOUVEAU, J1)
├── context/                                 mémoire durable du projet (ADR, domaine, exécution…)
├── var/                                     état d'exécution, ignoré par Git (voir §4)
├── exports/                                 sauvegardes, exports (ignoré par Git)
├── TradingOS.bat · docker-compose.yml · package.json · next.config.ts · proxy.ts · …
```

---

## 2. Le paquet `python/trading_os/`

```text
trading_os/
├── __main__.py                  → cli.main
├── shared/                      PLATFORM CORE — bibliothèque sans état métier
│   ├── errors.py                erreurs de base, codes stables
│   ├── ids.py                   identifiants ; + new_id(prefix) en ULID préfixé (NOUVEAU)
│   ├── time.py                  Clock, horloge de marché, conversions ns ↔ datetime
│   ├── numbers.py
│   ├── hashing.py               canonical_json, sha256 (DÉPLACÉ depuis platform/engine/manifest, qui le réexporte)
│   ├── logging.py               journal JSON, masquage des secrets
│   └── events/                  base, dispatcher, registre (EVENT_REGISTRY)
├── runtime/                     PLATFORM CORE — cycle de vie des processus
│   ├── engine.py                démarrage et arrêt du cœur (sans migration, 13 A9)
│   ├── scheduler.py · supervisor.py · heartbeat.py
│   ├── process.py               NOUVEAU : priorité basse d'un worker (C5) ; lancer et tuer un arbre de processus (G1, repris de mt5/transport)
│   └── jobs/                    NOUVEAU
│       ├── kinds.py             registre : kind → schéma du payload et du résultat, exécutant
│       ├── queue.py             JobQueue sur PostgreSQL (SKIP LOCKED, bail, NOTIFY)
│       ├── worker.py            boucle d'un worker : claim, heartbeat, exécute, succeed/fail
│       └── quiet_window.py      fenêtre de calme pendant le trading réel
├── app/                         RACINES DE COMPOSITION (le seul endroit qui câble)
│   ├── config.py                Settings
│   ├── container.py             câblage du cœur
│   ├── worker_container.py      câblage d'un worker de recherche (NOUVEAU)
│   ├── main.py                  create_app (FastAPI)
│   └── audit.py                 AuditTrail
├── governance/                  NOUVEAU — principaux, capacités, gestes humains
│   ├── principals.py            Principal, types
│   ├── capabilities.py          catalogue (19 §3) + liste de refus des agents (constante)
│   ├── authorizer.py            require(principal, capability, target)
│   ├── tokens.py                émission, hachage, vérification, révocation
│   ├── passphrase.py            hachage scrypt de la phrase secrète (bibliothèque standard)
│   ├── gestures.py              preuve liée à l'acte, usage unique, blocage après refus
│   ├── db_roles.py              principal → rôle PostgreSQL (SET LOCAL ROLE)
│   └── repository.py            schéma governance
├── domain/                      NOYAU FINANCIER — pur, sans E/S
│   ├── primitives.py · events.py
│   ├── accounts/ · providers/ · market/ (+ analysis/) · risk/ · execution/ · positions/ · guardian/ · journal/ · system/ · telemetry/
│   ├── portfolio/               NOUVEAU : exposure.py, conflicts.py, budget.py, gate.py (PortfolioGate), ports.py (DeploymentGate)
│   ├── account_state/           NOUVEAU au lot K1 : AUTONOMOUS | HALTED (remplace autonomy/)
│   ├── autonomy/                RETIRÉ au lot K1 (échelle des modes)
│   ├── strategy/                S01/S02 purs + TradeIntent ; S01/S02 rejoignent python/strategies/ au lot J1
│   └── validation/              RETIRÉ après parité (lot E3)
├── services/                    NOYAU FINANCIER — orchestration, processus du cœur seulement
│   ├── risk.py · execution.py · senders.py · reconciliation.py · position_manager.py · guardian.py · accounts.py · providers.py · …
│   ├── portfolio.py             NOUVEAU : livre d'exposition, appelle domain/portfolio
│   └── strategy.py              REFACTORISÉ (G3) : n'exécute plus S01/S02 câblées ; reçoit les intentions des hôtes
├── infrastructure/              ADAPTATEURS DU MONDE
│   ├── database/                pool.py, migrate.py, migrations/ (0001…), migrations/manual/, repositories/ (noyau)
│   ├── mt5/                     client, worker, transport, protocol, ea_link, wire, fake
│   │   └── terminal_manager.py  NOUVEAU (G4) : possède le cycle de vie de terminal64.exe
│   ├── news/ · security/ (credentials, keyring)
│   ├── storage/                 NOUVEAU : artifacts.py (ArtifactStore), layout.py (chemins de var/)
│   └── docker/                  NOUVEAU : sandbox.py (profil 19 §6.2), images.py (construction), runner.py (docker run -i)
├── platform/                    PLATEFORME — non financière
│   ├── engine/                  SEULE FRONTIÈRE NAUTILUS
│   │   ├── __init__.py          version épinglée (existant)
│   │   ├── instruments.py · manifest.py · risk_gate.py · backtest.py   (existants)
│   │   ├── context.py           NOUVEAU (C7) : TradingContext simulé pour decide()
│   │   ├── costs.py             NOUVEAU (E2) : modèles de coûts → Nautilus
│   │   ├── data.py              NOUVEAU (E2) : catalogue → flux du moteur (quotes, bars)
│   │   ├── runner_main.py       NOUVEAU (E2) : entrée de l'exécuteur de backtest (RunSpec → RunResult)
│   │   └── live/                NOUVEAU (G2) : node.py, execution_client.py, data_client.py, host_main.py
│   ├── sdk/                     API PUBLIQUE DES STRATÉGIES
│   │   ├── strategy.py          TradingOsStrategy (existant, étendu)
│   │   ├── manifest.py          StrategyManifest + lecture de strategy.toml (NOUVEAU)
│   │   ├── params.py            StrategyParams, schéma JSON (NOUVEAU)
│   │   ├── account_view.py      AccountView simulée / poussée (NOUVEAU)
│   │   └── exits.py             ExitPlan (NOUVEAU)
│   ├── strategies/              STRATEGY PLATFORM (NOUVEAU)
│   │   ├── models.py · registry.py · repository.py · lifecycle.py (règles de statut) · artifacts.py
│   │   ├── importer/            sources.py (zip, dossier, git sûrs), detect.py, license.py, deps.py, static_scan.py
│   │   ├── inspector/           ast_rules.py, compatibility.py, report.py
│   │   └── adapters/            jesse.py, backtrader.py, freqtrade.py (un par un, à la demande)
│   ├── data/                    DATA CENTER (NOUVEAU)
│   │   ├── models.py · service.py · repository.py
│   │   ├── connectors/          mt5.py, csv.py, parquet.py, synthetic.py
│   │   ├── normalize.py · quality.py · catalog.py · partitions.py (PartitionGuard) · sessions.py
│   ├── research/                RESEARCH LAB (NOUVEAU)
│   │   ├── models.py · repository.py
│   │   ├── backtests.py (service) · runs.py (côté worker : spécification, ingestion du résultat)
│   │   ├── costs.py · experiments.py · optimization.py (Optuna) · evidence.py (preuves d'un statut)
│   │   ├── robustness/          walk_forward.py, monte_carlo.py, bootstrap.py, stress.py, sensitivity.py, deflated_sharpe.py
│   │   └── reports.py
│   ├── analytics/               ANALYTICS (NOUVEAU)
│   │   ├── metrics.py · trades.py · equity.py · breakdowns.py · compare.py · replay.py · service.py
│   ├── hosting/                 STRATEGY RUNTIME (NOUVEAU)
│   │   ├── protocol.py          messages du protocole des hôtes v1 (pydantic)
│   │   ├── channel.py           JSON par lignes sur tuyaux
│   │   ├── supervisor.py        HostSupervisor
│   │   ├── launch.py            processus ou conteneur
│   │   └── bridge.py            côté cœur : données → hôtes, intentions → noyau, événements → hôtes
│   ├── deployments/             DEPLOYMENT MANAGER (NOUVEAU)
│   │   ├── models.py · service.py · authorizations.py · gate.py (DeploymentGate) · allocation.py · expiry.py · repository.py
│   └── agents/                  AI AGENT CENTER (NOUVEAU, F3)
│       ├── registry.py · profiles.py · tasks.py · tools.py (registre des outils) · journal.py · repository.py
│       └── runner/              exécution des tâches (Claude Agent SDK), processus séparé
├── api/                         HTTP ET WEBSOCKET (traduction seulement)
│   ├── security.py              jeton + Origin (existant) ; + dépendance « capacité » et principal
│   ├── routes/                  existants + strategies.py, data.py, research.py, analytics.py, deployments.py, portfolio.py,
│   │                            runtime.py, jobs.py, governance.py, agents.py, audit.py
│   ├── schemas/ · websocket/
├── cli/                         + worker, governance (enroll, rotate), strategies (register-builtin), data, research
├── launcher/                    + gestion des workers de recherche, sauvegarde planifiée
├── mcp/                         REFACTORISÉ (F3) : publie les outils du registre, appelle l'API avec le jeton de l'agent
└── devtools/                    gen-types
```

```text
python/strategies/               STRATÉGIES MAISON — chaque dossier est un artefact
├── s01_sweep_aligned/
│   ├── strategy.toml            manifeste (15 §2.2)
│   ├── s01/strategy.py          class S01Strategy(TradingOsStrategy)
│   ├── s01/params.py            class S01Params (pydantic figé)
│   └── tests/                   tests de la stratégie, dont parité (D4)
├── s02_ict_2022/                idem
└── _template/                   squelette d'une nouvelle stratégie (copié par `cli strategies new`)
```

---

## 3. Responsabilités par dossier

Colonnes : responsabilité · contient · ne contient pas · dépend de · utilisé par · tests nécessaires.

### 3.1 Platform Core

| Chemin | Responsabilité | Contient | Ne contient pas | Dépend de | Utilisé par | Tests |
|---|---|---|---|---|---|---|
| `shared/` | briques sans état métier | erreurs, ids, temps, hachage, journal, événements | règle de trading, E/S, configuration | stdlib, pydantic | tout | unitaires ; architecture : `shared` n'importe aucun autre paquet `trading_os` |
| `runtime/engine.py` | démarrer et arrêter le cœur | ordre de démarrage, enregistrement des tâches périodiques, `recover()` | migration (A9), règle métier | `app.container` (inversion prévue en J1), services | `serve` | intégration (existant) ; « refuse une migration en attente » |
| `runtime/jobs/` | exécuter des travaux longs ailleurs que dans le cœur | file, worker, registre des kinds, fenêtre de calme | la logique d'un travail (elle est dans le contexte qui le déclare) | base, `shared` | cœur (mise en file), workers | `tests/db/test_job_queue.py` (bail, reprise, concurrence, idempotence) |
| `runtime/process.py` | lancer et tuer des arbres de processus sous Windows | `spawn`, `kill_tree`, priorité basse | quoi lancer | stdlib | MT5, hébergement, workers | unitaires sous Windows |
| `app/` | câbler | conteneurs du cœur et du worker, `create_app` | logique | tout | entrées CLI | intégration (existant) |

### 3.2 Gouvernance

| Chemin | Responsabilité | Contient | Ne contient pas | Dépend de | Utilisé par | Tests |
|---|---|---|---|---|---|---|
| `governance/` | qui peut faire quoi, et la preuve qu'un humain l'a voulu | principaux, capacités, liste de refus, jetons hachés, gestes, correspondance des rôles | règles de risque, autorisations de déploiement (elles sont des objets du Deployment Manager, protégés par la gouvernance) | `shared`, base | `api/security.py`, `platform/deployments`, `platform/strategies`, `mcp` | unitaires (liste de refus, jetons, gestes rejoués) ; base (schéma `governance`) ; architecture (chaque route déclare une capacité) |

### 3.3 Noyau financier

| Chemin | Responsabilité | Contient | Ne contient pas | Dépend de | Utilisé par | Tests |
|---|---|---|---|---|---|---|
| `domain/risk/` | décider si et combien | portes, grille, budgets, dimensionnement, verrous, `decide` | E/S, connaissance des déploiements autre que `DeploymentStanding` | `domain/*`, `shared` | `services/risk.py`, `platform/engine` (fonctions pures) | unitaires (existants) |
| `domain/portfolio/` (NOUVEAU) | agréger et arbitrer entre stratégies | exposition, conflits, budget, priorité, `DeploymentGate` (port) | allocation elle-même (lue par le port), accès base | `domain/risk`, `domain/positions` | `services/portfolio.py`, `services/risk.py` | unitaires : conflit, budget épuisé, priorité, inconnu = refus |
| `domain/execution/`, `positions/`, `guardian/` | commandes, états, réconciliation, protection | existants + `deployment_id` | — | `domain/*` | services | existants + propriété par déploiement |
| `domain/account_state/` (K1) | `AUTONOMOUS` / `HALTED` | état, transitions, ce que `HALTED` permet (sorties) | l'échelle des modes | `domain/*` | risque, exécution | unitaires |
| `services/` | orchestrer le noyau dans le cœur | un service par capacité | code de la plateforme (interdit d'importer `platform/`) | domaine, infrastructure, `runtime` | api, runtime, plateforme (par ports) | existants ; architecture : `services` n'importe pas `platform` |
| `infrastructure/database/` | persistance | pool, migrateur, migrations, dépôts du noyau | dépôts des contextes de plateforme (ils vivent dans leur contexte) | psycopg | tout ce qui persiste | `tests/db/` |
| `infrastructure/mt5/` | parler à MT5 | lecture (worker), lien de l'agent, gestionnaire de terminaux | décision | MetaTrader5 (worker seul) | services, Data Center (via travail `data.import:mt5`) | existants + A10 (faux terminal) |
| `infrastructure/storage/` (NOUVEAU) | ranger les artefacts par empreinte | `ArtifactStore`, chemins de `var/` | logique de contexte | stdlib | strategies, research, data | unitaires (empreinte, lecture seule, chemins relatifs) |
| `infrastructure/docker/` (NOUVEAU) | isoler du code non relu | profil durci, construction d'image, lancement `-i` | choix de ce qui est isolé | Docker CLI | hosting, workers | intégration marquée `docker` : réseau, écriture, environnement, ressources (19 §6.4) |

### 3.4 Plateforme

| Chemin | Responsabilité | Contient | Ne contient pas | Dépend de | Utilisé par | Tests |
|---|---|---|---|---|---|---|
| `platform/engine/` | toute la relation avec Nautilus | conversion, porte de risque (adaptateur de `decide`), backtest, coûts, données, nœud live, clients | règles de risque propres, accès base, réseau | `nautilus_trader`, `platform/sdk`, `domain/risk` (pur), `domain/market` (spécifications) | exécuteurs, hôtes, `platform/research` (par `RunSpec`) | contrat (existant), golden, architecture (seul importateur de Nautilus avec les stratégies) |
| `platform/sdk/` | ce qu'une stratégie peut utiliser | classe de base, manifeste, paramètres, vue du compte, sorties | quoi que ce soit qui touche la base, le réseau ou le noyau | Nautilus, `platform/engine` (types) | stratégies, inspecteur | unitaires ; contrat |
| `platform/strategies/` | bibliothèque des stratégies | registre, versions, statuts, artefacts, import, inspection, adaptateurs | exécution d'une stratégie (c'est `hosting` ou un exécuteur) ; décision d'approbation (c'est un geste) | base, `infrastructure/storage`, `governance`, `platform/sdk` (lecture des manifestes) | api, workers, research, deployments | unitaires (import sûr : zip-slip, liens, taille ; licence ; analyse statique) ; base ; travail `strategy.import` |
| `platform/data/` | données de recherche | connecteurs, normalisation, qualité, catalogue, partitions, séances | données live (noyau), écriture dans `public` | polars, pyarrow, catalogue Nautilus (via `platform/engine/data.py` pour l'écriture au format du moteur) | research, api, workers | unitaires (qualité sur jeux fabriqués) ; `PartitionGuard` ; base |
| `platform/research/` | runs, expériences, études, robustesse | services, ingestion des résultats, Optuna, fonctions pures de robustesse, preuves de statut | exécution du moteur dans le processus du cœur | strategies, data, `runtime/jobs`, `platform/engine` (seulement `runner_main` par processus) | api, workers, analytics | unitaires (robustesse pure) ; contrat `RunSpec/RunResult` ; base |
| `platform/analytics/` | lire les résultats | métriques (formules de 15 §1.7), trades, courbe, répartitions, comparaison, rejeu | calcul de risque, écriture | polars, research (sorties), journal du noyau (lecture) | api | unitaires sur jeux de trades fabriqués, valeurs attendues à la main |
| `platform/hosting/` | faire vivre une stratégie hors du cœur | protocole, tuyau, superviseur, lancement, pont côté cœur | décision de risque, ordre au courtier (elle appelle le noyau par le pont) | `runtime/process`, `infrastructure/docker`, `services` (risque, exécution) **par le pont seulement** | deployments | contrat du protocole (faux cœur, faux hôte) ; intégration |
| `platform/deployments/` | déploiements et autorisations | cycle de vie, autorisations, allocation, échéance, `DeploymentGate` | ordre, règle de risque | base, `governance`, `hosting` | api, noyau (par le port) | base (existant + service) ; échéance en cours de route |
| `platform/agents/` | agents IA de la plateforme | registre, profils, tâches, outils déclarés, journal | droit financier ; import d'un service du noyau | base, `governance`, api (client) | mcp, runtime d'agents | liste de refus ; journal écrit par le cœur ; budget |

**Exception assumée** : `platform/hosting/bridge.py` est le **seul** module de `platform/` qui appelle des services du noyau (`RiskService`,
`ExecutionService`, `PortfolioService`), et seulement par leurs méthodes publiques. Un test d'architecture le vérifie.

### 3.5 Interfaces

| Chemin | Responsabilité | Contient | Ne contient pas | Tests |
|---|---|---|---|---|
| `api/routes/<contexte>.py` | HTTP ↔ service | validation d'entrée, capacité exigée, appel de service, conversion de sortie | règle, SQL | tests d'API par contexte ; surface figée ; capacités déclarées |
| `api/websocket/` | flux du cockpit | instantané, abonnements, contre-pression | — | existants |
| `cli/` | commandes humaines et du lanceur | argparse, sous-commandes | logique (appelle les services) | existants |
| `mcp/` | outils des agents | publication du registre d'outils, appel de l'API | accès direct à la base (E8) | outil = appel API avec jeton ; refus d'une capacité absente |

---

## 4. Données d'exécution (`var/`, ignoré par Git)

```text
var/
├── catalog/<dataset_id>/                 ParquetDataCatalog Nautilus d'un jeu (immuable)
├── artifacts/
│   ├── strategies/<sha256>/              code d'une version importée (lecture seule)
│   ├── runs/<run_id>/                    orders.parquet, fills.parquet, positions.parquet, equity.parquet, decisions.parquet, result.json
│   └── reports/<sha256>.<ext>
├── sandbox/
│   ├── runs/<run_id>/out/                dossier de sortie monté dans un exécuteur (quota)
│   └── hosts/<deployment_id>/            journaux bruts d'un hôte
├── logs/                                 core, workers, hôtes (JSON par lignes)
├── launcher/                             existant
└── rules-backup/                         existant
```

Chemins **relatifs** en base (contrainte de `0007` : pas de lecteur, pas de `..`). Le partage de fichiers de Docker Desktop est restreint à
`var/sandbox/`, `var/catalog/` et `var/artifacts/` (19 §6.4).

---

## 5. Tests d'architecture (à écrire ou étendre)

| Règle | Test | État |
|---|---|---|
| Seuls `platform/engine/`, `platform/sdk/` et `python/strategies/` importent `nautilus_trader` | `tests/architecture/test_engine_boundary.py` | existe (à étendre à `python/strategies/`) |
| `domain/` n'importe que `domain/` et `shared/` | idem | existe (partiel : `domain` n'importe pas `platform`) → généraliser |
| `services/` et `domain/` n'importent jamais `platform/` | `test_kernel_independence.py` | à écrire (C5) |
| Seul `platform/hosting/bridge.py` appelle un service du noyau depuis `platform/` | idem | à écrire (G2) |
| Aucun module de `platform/` n'importe `infrastructure/mt5` ni `services/senders` | idem | à écrire (C5) |
| `platform/agents/` et `mcp/` n'importent ni `services/` ni `infrastructure/database` | `test_agents_through_api.py` | à écrire (F3) |
| Une stratégie de `python/strategies/` n'importe de `trading_os` que `platform.sdk` (et, jusqu'au lot J1, `domain.strategy` pour S01/S02) | `test_strategy_imports.py` | à écrire (D4) |
| Chaque route déclare une capacité | `tests/unit/api/test_capabilities_declared.py` | à écrire (C6) |
| Aucun nouveau cycle d'import entre paquets | `test_no_new_cycles.py` (liste des cycles connus figée, 12 E11) | à écrire (C5) |
| Un seul `OrderSend` dans l'agent | existant | existe |
| Aucun champ d'événement ou de manifeste ne porte un secret | existant | à étendre aux nouveaux modèles |

---

## 6. Ce qu'on ne crée pas

- Pas de second paquet de modèles « partagés » entre le cockpit et Python : les types du cockpit sont **générés**.
- Pas de couche « repository générique » ni d'ORM : un dépôt par contexte, en SQL explicite (`LiteralString`), comme le noyau.
- Pas de dossier par motif de conception (`factories/`, `adapters/` génériques) : un adaptateur vit dans le contexte qu'il adapte.
- Pas de micro-service : un contexte est un paquet, pas un processus ; seuls les processus du 13 §5 existent.
- Pas de moteur, de base ou de bibliothèque de graphiques en plus sans ligne dans `docs/opensource/REUSE_DECISIONS.md`.
