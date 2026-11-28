# 13 — Architecture cible complète de la plateforme Trading OS

Date : 2026-11-26. Statut : **référence de la cible** (mission « Conception intégrale », phase 1). Auteur : Claude Code, sur le mandat
technique de la directive du 2026-11-26 ; décisions financières et produit réservées à Exhorte (§14).

**Rapport avec 09.** `09_TARGET_ARCHITECTURE_V2.md` reste vrai pour ce qu'il décide (moteur, contrat de stratégie, environnements,
risque à trois niveaux, schéma `research`). Ce document le **complète et fait autorité** sur ce que 09 laissait ouvert : contextes
bornés, topologie des processus, protocoles, file de travaux, gouvernance, portefeuille, chaîne d'ordre multi-stratégies. Les écarts avec 09
sont listés au §15. Les détails sont répartis ainsi, sans doublon :

| Sujet | Document qui fait autorité |
|---|---|
| Ce qui existe le 2026-11-26 | `12_ARCHITECTURE_REDESIGN_BASELINE.md` |
| Contextes, processus, communication, frontières (ce document) | `13_COMPLETE_TARGET_ARCHITECTURE.md` |
| Arborescence, fichiers, règles d'import | `14_TARGET_REPOSITORY_STRUCTURE.md` |
| Contrats, API, événements, protocoles | `15_MODULE_CONTRACTS_AND_INTERFACES.md` |
| Tables, migrations, rôles, rétention | `16_DATA_MODEL_AND_DATABASE_DESIGN.md` |
| Parcours de bout en bout | `17_END_TO_END_WORKFLOWS.md` |
| Cockpit | `18_COCKPIT_PRODUCT_ARCHITECTURE.md` |
| Capacités, rôles, isolation, secrets, incidents | `19_SECURITY_AND_GOVERNANCE_ARCHITECTURE.md` |
| Classement de l'existant, ordre de migration, parité | `20_MIGRATION_AND_COMPATIBILITY_PLAN.md` |
| Lots, dépendances, chemin critique, critères | `21_IMPLEMENTATION_MASTER_PLAN.md` (remplace le tableau des lots de 10) |

---

## 1. Ce que ce document décide

| # | Décision | Pourquoi |
|---|---|---|
| A1 | **Monolithe modulaire, plusieurs processus.** Un seul cœur Python porte l'autorité financière et l'API ; les calculs lourds et le code des stratégies tournent dans des processus séparés qu'il supervise ou qui tirent leurs travaux de la base. | Le cœur reste le seul à parler au courtier (ADR 0046) ; un backtest qui sature la mémoire ou une stratégie qui plante ne fait pas tomber le cœur (risque A2.6 de 04). |
| A2 | **Deux familles de contextes** : le **noyau financier** (comptes, fournisseurs, risque, portefeuille, exécution, positions, Guardian, réconciliation, journal) et la **plateforme** (stratégies, données, recherche, analytique, runtime, déploiements, agents). Le noyau ne dépend jamais de la plateforme ; il expose des **ports** qu'elle implémente ou appelle. | Garder la frontière de l'argent lisible dans le code, et pas seulement dans les documents. |
| A3 | **Protocole des hôtes v1** : un hôte de stratégie (processus ou conteneur) parle au cœur en **JSON par lignes sur stdin/stdout**, tuyaux possédés par le superviseur. Ni port, ni jeton, ni réseau. | Même principe que les workers MT5 (ADR 0037) ; un conteneur `--network none` reste joignable ; l'identité de l'hôte vient du tuyau, elle ne peut pas être usurpée. |
| A4 | **File de travaux dans PostgreSQL** (`research.job`, `FOR UPDATE SKIP LOCKED`, bail, tentatives, clé d'idempotence) + `LISTEN/NOTIFY` pour réveiller. **Pas de courtier de messages.** | Le besoin mesuré est de quelques dizaines de travaux par heure sur un poste. Redis, RabbitMQ ou Celery ajouteraient un service à exploiter sans gain. À revoir seulement au-delà d'une machine. |
| A5 | **Décision de risque en deux temps.** Un **aperçu** dans le processus de la stratégie (mêmes fonctions pures), puis la **décision qui fait foi** dans le cœur. Une commande `OPEN` porte l'identifiant d'une `RiskDecision` approuvée, non expirée, du même déploiement. | Parité backtest/live sans faire confiance au processus de la stratégie (09 §3, étendu). |
| A6 | **Le portefeuille est du noyau** (`domain/portfolio/`) : agrégation, conflits, budget, priorité. Il entre dans le minimum du Risk Engine comme une porte de plus. | Une limite de portefeuille est une limite financière : elle ne peut pas vivre dans un module que les agents écrivent. |
| A7 | **Trois magasins de données** : TimescaleDB (transactionnel et live), catalogue Parquet de Nautilus (jeux de recherche immuables), magasin d'artefacts adressé par empreinte (code des stratégies, rapports, sorties de runs). | Pas de séries volumineuses dans la base métier ; tout résultat se retrouve par son empreinte. |
| A8 | **Principaux et capacités** : chaque appel à l'API vient d'un principal typé (`human`, `agent:<id>`, `service:<nom>`) qui porte des capacités. La transaction d'un principal non humain prend le rôle PostgreSQL correspondant (`SET LOCAL ROLE`). Les gestes financiers exigent un **geste humain renforcé** (§9). | Les rôles de la migration `0007` deviennent effectifs dans l'architecture réelle, pas seulement dans les tests. |
| A9 | **Les migrations ne s'appliquent plus au démarrage du cœur.** `serve` refuse de démarrer si une migration attend ; `db migrate` est un geste explicite, précédé d'une sauvegarde vérifiée. | Constaté : le premier `serve` sur la branche appliquerait `0007` à la vraie base sans accord (`runtime/engine.py`, `prepare()`). |
| A10 | **Le gestionnaire de terminaux MT5 possède le cycle de vie de `terminal64.exe`.** Un worker de lecture vérifie que le terminal tourne **avant** `initialize`, vérifie après qu'il n'en est pas devenu le parent, et sinon se retire et ouvre un incident. | Défaut R16 (ADR 0050 §7). |

---

## 2. Vision fonctionnelle

La plateforme fait passer une stratégie par une chaîne unique, où chaque étape produit un enregistrement immuable que la suivante cite :

```text
 CONSTRUIRE            RECHERCHER                  VALIDER                DÉCIDER           OPÉRER                     APPRENDRE
 import / écriture ─► backtests, optimisation ─► walk-forward, robustesse ─► APPROVED ─► déploiement ─► exécution ─► analytique, journal
 (version immuable)   (runs reproductibles)      (partition finale comptée)  (humain)   (env × autorisation)  (noyau)   (retour vers la recherche)
```

Ce que l'utilisateur doit pouvoir faire, et le contexte qui le porte :

| Capacité | Contexte |
|---|---|
| Importer un ZIP, un dossier, un dépôt Git ; écrire une stratégie dans le dépôt | Strategy Platform |
| Comprendre une stratégie (règles, paramètres, compatibilité, licence, sécurité) | Strategy Platform (inspecteur) + agents |
| Constituer et contrôler des jeux de données (ticks, barres, bid/ask, sessions) | Data Center |
| Backtester une version sur un jeu, avec des coûts explicites | Research Lab (backtest) + Engine |
| Optimiser, valider hors échantillon, éprouver (walk-forward, Monte Carlo, stress) | Research Lab |
| Lire les résultats, comparer, explorer chaque trade | Analytics |
| Approuver une version | Strategy Platform + Governance (geste humain) |
| Déployer en simulation, paper, démo, live ; suspendre, arrêter, remplacer | Deployment Manager + Strategy Runtime |
| Faire tourner plusieurs stratégies sur un ou plusieurs comptes | Portfolio + Risk + Execution |
| Surveiller, être prévenu, reprendre après incident | Platform Core (supervision) + Guardian |
| Confier des tâches de recherche et de code à des agents, tracées | AI Agent Center + Governance |

---

## 3. Principes d'architecture

1. **Une seule autorité financière : le noyau, dans le processus du cœur.** Aucun autre processus n'a d'identifiant ni de jeton du courtier ;
   aucun autre processus ne peut écrire une règle de risque, une autorisation ou une commande.
2. **Un seul moteur : NautilusTrader v2**, derrière `trading_os/platform/engine/` (ADR 0050). Les autres cadres entrent par des adaptateurs
   d'import, jamais comme second chemin d'exécution.
3. **Le domaine est pur.** `domain/` n'importe ni l'infrastructure, ni les services, ni la plateforme, ni Nautilus (test d'architecture).
4. **Tout ce qui sert de preuve est immuable et adressé par empreinte** : version, configuration, jeu, partition, expérience, manifeste de
   run, autorisation. Modifier, c'est créer une nouvelle ligne.
5. **Refus par défaut.** Donnée inconnue, règle absente, autorisation expirée, hôte silencieux, version non approuvée : l'entrée est refusée
   avec un code stable ; la gestion des positions ouvertes continue (ADR 0033).
6. **Les processus non fiables n'ont que des entrées et des sorties** : un hôte ou un exécuteur de backtest reçoit des fichiers en lecture
   seule et un tuyau ; il n'a ni base, ni réseau, ni secret.
7. **Le cockpit ne connaît que l'API**, jamais l'organisation interne du code Python. Ses types sont générés depuis le cœur.
8. **Le plus simple qui tienne.** Pas de courtier de messages, pas de micro-services, pas d'ORM, pas de second magasin d'expériences, tant
   qu'un besoin mesuré ne l'exige pas.
9. **La reproductibilité passe avant la vitesse.** Un run sans manifeste complet n'est pas un résultat (ADR 0047).
10. **Les agents sont des principaux comme les autres**, avec moins de capacités. Leur limite est tenue par le code, les rôles de base et
    l'absence de chemin, jamais par une consigne seule (ADR 0048).

---

## 4. Contextes bornés

Chaque contexte a un propriétaire unique de ses données. Un autre contexte lit par un port ou par l'API, jamais en écrivant ses tables.

| Contexte | Responsabilité | Données dont il est propriétaire | Autorité | Package (14) | Processus |
|---|---|---|---|---|---|
| **Platform Core** | configuration, identifiants, horloge et temps de marché, erreurs, événements internes, cycle de vie, ordonnanceur, file de travaux, santé, journalisation | `system_state`, `incidents`, `research.job` | technique | `shared/`, `runtime/`, `app/` | tous |
| **Governance** | principaux, capacités, jetons, gestes humains renforcés, journal d'audit consultable | schéma `governance` | **gardien des gestes** | `governance/` | cœur |
| **Accounts & Providers** | comptes, identification, règles du fournisseur, politique effective (ADR 0036) | `accounts`, `account_rule_versions`, `provider_loss_references` | **financière** | `domain/accounts`, `domain/providers`, `services/` | cœur |
| **Market Data (live)** | ticks, bougies, spreads, spécifications de symbole, sessions, calendrier, lecture MT5 | `candles`, `ticks`, `news_releases` | technique | `domain/market`, `infrastructure/mt5`, `infrastructure/news` | cœur + workers MT5 |
| **Risk & Money Management** | portes, grille, budgets, dimensionnement, verrous, kill switch, décision de risque | `trade_intents`, `risk_decisions`, `risk_lockouts`, ancres | **financière** | `domain/risk`, `services/risk.py` | cœur |
| **Portfolio** | agrégation de l'exposition, budget par stratégie, conflits, priorité, propriété des positions | vues sur commandes et positions ; allocation lue des déploiements | **financière** | `domain/portfolio`, `services/portfolio.py` | cœur |
| **Execution & Broker** | intentions → commandes idempotentes, machine à états, `UNKNOWN`, envois, ACK, rapports, réconciliation, agent MQL5, gestionnaire de terminaux | `execution_commands`, `command_transitions`, `execution_reports`, `command_reconciliations` | **financière** | `domain/execution`, `services/execution.py`, `infrastructure/mt5` | cœur |
| **Positions & Guardian** | Position Manager, Guardian, protection sous `HALT` | `position_opens`, `closed_trades`, `position_scans` | **financière** | `domain/positions`, `domain/guardian` | cœur |
| **Journal & Audit** | fil intention → décision → commande → résultat, faits capturés, conformité | `events`, `trade_captures` | financière (lecture) | `domain/journal`, `app/audit.py` | cœur |
| **Strategy Platform** | identité, versions immuables, configurations, artefacts, import, inspection, licence, statuts, approbation | `research.strategy*`, artefacts `strategies/` | plateforme | `platform/strategies`, `platform/sdk` | cœur (API) + workers (import, inspection) |
| **Engine Integration** | la seule frontière Nautilus : instruments, risque local, backtest, nœud live, clients d'exécution et de données | aucune (sans état) | plateforme | `platform/engine` | exécuteurs, hôtes |
| **Data Center** | sources, connecteurs, normalisation, qualité, catalogue, manifestes, partitions, données synthétiques | `research.dataset*`, catalogue `var/catalog/` | plateforme | `platform/data` | workers |
| **Research Lab** | runs, coûts, expériences, optimisation, walk-forward, Monte Carlo, stress, sensibilité, partition finale | `research.experiment`, `optimization_study`, `backtest_run`, `final_test_access`, schéma `optuna` | plateforme | `platform/research` | cœur (API) + workers |
| **Analytics** | métriques (formules), explorateur de trades, comparaisons, rapports | dérivées des sorties de runs et du journal (aucune table propre, sauf cache) | plateforme | `platform/analytics` | cœur |
| **Strategy Runtime** | hôtes (processus, conteneur), protocole, superviseur des stratégies, battement, état sauvegardé | `research.deployment_event` (écrit via Deployments) | plateforme | `platform/hosting` | cœur + hôtes |
| **Deployment Manager** | déploiements, environnements, autorisations, allocation, cycle de vie, remplacement, échéance | `research.deployment*` | plateforme ; **autorisation = geste humain** | `platform/deployments` | cœur |
| **AI Agent Center** | registre d'agents, profils, tâches, outils déclarés, exécution, journal des actions | `research.agent*` | plateforme | `platform/agents`, `mcp/` | runtime d'agents |
| **Cockpit** | navigation, écrans, gestes humains, rendu | aucune | interface | `app/`, `components/`, `lib/` (racine) | Next.js |

Le contexte « Autonomie » d'avant disparaît : l'ADR 0044 le réduit à l'**état du compte** (`AUTONOMOUS` / `HALTED`), porté par Risk &
Accounts ; les déploiements portent le reste (ADR 0049).

### 4.1 Carte des dépendances permises

```mermaid
flowchart TB
  subgraph UI[Cockpit]
    COCKPIT[Next.js]
  end
  subgraph API[API FastAPI]
    ROUTERS[routers par contexte]
  end
  subgraph PLATFORM[Plateforme — non financière]
    STRAT[Strategy Platform]
    DATA[Data Center]
    LAB[Research Lab]
    ANA[Analytics]
    DEP[Deployment Manager]
    HOST[Strategy Runtime]
    AGENTS[AI Agent Center]
    ENGINE[Engine Integration — seule frontière Nautilus]
    SDK[SDK de stratégie]
  end
  subgraph KERNEL[Noyau financier]
    RISK[Risk & Money Mgmt]
    PORT[Portfolio]
    EXEC[Execution & Broker]
    POS[Positions & Guardian]
    ACC[Accounts & Providers]
    JOUR[Journal & Audit]
    MKT[Market Data live]
  end
  GOV[Governance]
  CORE[Platform Core: shared, runtime]

  COCKPIT -->|REST + WS| ROUTERS
  ROUTERS --> PLATFORM
  ROUTERS --> KERNEL
  ROUTERS --> GOV
  DEP -->|port DeploymentGate| KERNEL
  HOST -->|protocole des hôtes| ENGINE
  HOST -->|intentions, commandes| EXEC
  LAB --> ENGINE
  LAB --> DATA
  LAB --> STRAT
  ANA --> LAB
  AGENTS -->|API seulement| ROUTERS
  ENGINE --> SDK
  ENGINE -->|fonctions pures de risque| RISK
  RISK --> PORT
  RISK --> ACC
  EXEC --> RISK
  POS --> EXEC
  KERNEL --> CORE
  PLATFORM --> CORE
  GOV --> CORE
```

Règles (vérifiées par des tests d'architecture, liste en 14 §5) :
- `domain/` n'importe rien d'autre que `shared/` et la bibliothèque standard, pydantic compris.
- Le noyau (`domain/`, `services/` financiers) n'importe **jamais** `platform/`. Ce dont il a besoin de la plateforme passe par un port qu'il
  définit (`DeploymentGate`, §8) et que `platform/deployments` implémente.
- `platform/engine/` et le code des stratégies sont les seuls à importer `nautilus_trader`.
- `platform/engine/` peut appeler les **fonctions pures** du risque (`domain/risk`) ; il n'appelle jamais un service du noyau.
- `platform/agents/` n'importe aucun service : un agent n'agit que par l'API.
- Les stratégies importent `trading_os.platform.sdk` et `nautilus_trader`, rien d'autre de Trading OS (les stratégies maison S01/S02
  ont en plus droit aux fonctions pures de `domain/strategy`, jusqu'à leur déplacement, 20 §4).

---

## 5. Topologie des processus (architecture physique)

```mermaid
flowchart LR
  subgraph WIN[Poste Windows]
    L[Lanceur TradingOS.bat]
    C[Cœur Python\nAPI + noyau + déploiements\n127.0.0.1:8000]
    R[Workers de lecture MT5\nun par terminal]
    H1[Hôte de stratégie maison\nprocessus, venv]
    W[Workers de recherche\nN processus]
    X1[Exécuteur de backtest\nprocessus éphémère]
    K[Cockpit Next.js\n127.0.0.1:3000]
    AG[Runtime d'agents\nplus tard, F3]
    MT5[Terminal MT5 + agent MQL5]
  end
  subgraph DOCKER[Docker Desktop / WSL2]
    DB[(TimescaleDB\n127.0.0.1:5433)]
    H2[Hôte de stratégie importée\n--network none]
    X2[Exécuteur de backtest importé\n--network none]
  end
  L --> C & W & K & DB
  C -->|stdio JSON| R
  C -->|stdio JSON, protocole des hôtes| H1
  C -->|docker run -i, stdio JSON| H2
  W -->|stdin spec / stdout résultat| X1
  W -->|docker run -i| X2
  C <-->|SQL rôle propriétaire| DB
  W <-->|SQL rôle tradingos_research| DB
  K -->|REST + WS, jeton + Origin| C
  AG -->|REST, jeton à capacités| C
  MT5 -->|TCP 9765, JSON par lignes| C
  R -->|API MetaTrader5| MT5
```

| Processus | Lancé par | Rôle en base | Réseau | Secrets | Ce qu'il fait | Ce qu'il ne fait jamais |
|---|---|---|---|---|---|---|
| **Cœur** (`python -m trading_os serve`) | lanceur | propriétaire (`tradingos`) ; `SET LOCAL ROLE` pour les principaux non humains | 127.0.0.1:8000 (API), 127.0.0.1:9765 (agent MQL5) | jeton du cockpit, jeton de l'agent, clé FRED | API, noyau financier, déploiements, superviseur des stratégies, gestionnaire de terminaux, ordonnanceur, mise en file | calcul lourd (backtest, optimisation), exécution de code importé |
| **Worker de lecture MT5** | cœur (ADR 0037) | aucun | aucun | aucun | lectures en liste blanche, `copy_ticks_range` / `copy_rates_range` pour le Data Center | lancer `terminal64.exe` (A10), écrire un ordre |
| **Hôte de stratégie maison** | superviseur du cœur | aucun | aucun | aucun | `TradingNode` Nautilus + `TradingOsExecutionClient` + `TradingOsDataClient`, une stratégie, un déploiement | parler au courtier, lire la base, lire `.env` |
| **Hôte de stratégie importée** | superviseur du cœur, `docker run -i` | aucun | `--network none` | aucun | idem, dans un conteneur durci (19 §6) | idem, et toute écriture hors `tmpfs` |
| **Worker de recherche** (`python -m trading_os worker`) | lanceur (N, réglable) | `tradingos_research` | sortant seulement pour `strategy.import` (clone Git) et `strategy.build_image` (PyPI, dans le conteneur de construction) ; jamais pour exécuter du code importé | URL de sa connexion | prend les travaux (import, inspection, données, backtest, étude, rapport), lance les exécuteurs, enregistre les résultats | écrire une autorisation, poser `APPROVED`, toucher `public` |
| **Exécuteur de backtest** | worker | aucun | aucun (conteneur : `--network none`) | aucun | un run : spécification sur stdin, résultat sur stdout, fichiers dans un dossier de sortie | lire autre chose que ses montages |
| **Runtime d'agents** (lot F3) | lanceur, à la demande | aucun (passe par l'API) | 127.0.0.1 vers le cœur ; sortant vers le fournisseur du modèle | son jeton à capacités | exécute les tâches d'agents avec les outils déclarés | capacité `finance:*`, `approve`, `authorize`, `secrets` |
| **Cockpit** | lanceur | aucun | 127.0.0.1:3000 | jeton du cockpit côté serveur | affiche, envoie les gestes humains | évaluer une règle |
| **TimescaleDB** | lanceur (Docker) | — | 127.0.0.1:5433 | — | stockage | — |
| **Terminal MT5 + agent MQL5** | humain ou lanceur (`mt5 start`) | — | courtier | identifiants du courtier (dans MT5) | exécute les commandes du cœur | décider |

Ressources (risque A2.6 de 04) : les workers de recherche tournent en priorité basse (`BELOW_NORMAL_PRIORITY_CLASS`), leur nombre et la
concurrence des exécuteurs sont bornés (`RESEARCH_MAX_PARALLEL`, défaut : cœurs − 2), et une **fenêtre de calme** suspend la prise de
nouveaux travaux lourds pendant les fenêtres de trading des déploiements `DEMO`/`LIVE` actifs (réglable, désactivée en l'absence de
déploiement réel).

---

## 6. Communication et intégration

| Canal | Protocole | Sens | Garanties | Contrat |
|---|---|---|---|---|
| Cockpit ↔ cœur | REST (opérations nommées, types générés) + un WebSocket `/ws` | bidirectionnel | jeton + `Origin` ; instantané en première trame ; file bornée ; événements de cycle de vie jamais jetés | 15 §6, §7 |
| Agents ↔ cœur | REST, jeton à capacités ; outils MCP au-dessus | agent → cœur | chaque appel journalisé (`agent_action`) ; rôle `tradingos_agent` en base | 15 §6.12, 19 §5 |
| Cœur ↔ hôte de stratégie | **Protocole des hôtes v1** : JSON par lignes, stdin/stdout | bidirectionnel | ordre total par tuyau, `seq` croissant, battement, taille de ligne bornée (1 Mio), version de schéma ; tuyau fermé = hôte mort | 15 §4 |
| Worker ↔ exécuteur | `RunSpec` JSON sur stdin, `RunResult` JSON sur stdout, artefacts dans le dossier de sortie | worker → exécuteur → worker | délai par run ; sortie validée par schéma avant toute écriture en base | 15 §5 |
| Cœur / workers ↔ file de travaux | SQL (`research.job`, `SKIP LOCKED`), `NOTIFY tradingos_jobs` | les deux | au moins une fois + clé d'idempotence = effet une fois ; bail renouvelé, travail repris si le bail expire | 15 §3.3, 16 §4.1 |
| Cœur ↔ agent MQL5 | TCP 127.0.0.1:9765, JSON par lignes, protocole v1 existant | bidirectionnel | jeton de l'agent ; idempotence aux deux bouts ; `UNKNOWN` jamais rejoué | `context/realtime/mt5_wire_protocol.md` (inchangé) |
| Cœur ↔ worker MT5 | JSON par lignes sur tuyaux (ADR 0037) | cœur → worker | liste blanche ; annulation tue l'arbre | inchangé, plus A10 |
| Événements internes | dispatcher en processus + table `events` (ajout seul) | publication | `event_id` unique, persistance comptée (`audit.lost`), corrélation | 15 §7 |

**Pas de courtier de messages.** Un événement d'un processus non cœur remonte soit par son tuyau (hôtes), soit par la base (statut d'un
travail, `NOTIFY`). Le cœur reste le seul émetteur vers le cockpit. À reconsidérer si : plusieurs machines, plus de 50 hôtes, ou un débit
mesuré qui dépasse ce que `NOTIFY` et les tuyaux tiennent.

---

## 7. Le chemin d'un ordre, plusieurs stratégies, environnement `DEMO` ou `LIVE`

```mermaid
sequenceDiagram
  autonumber
  participant S as Stratégie (TradingOsStrategy)
  participant G as Aperçu du risque (LocalRiskGate, dans l'hôte)
  participant N as Nautilus (RiskEngine, ExecutionEngine)
  participant X as TradingOsExecutionClient (hôte)
  participant P as Protocole des hôtes (tuyau)
  participant D as DeploymentGate (cœur)
  participant R as Risk Engine + Portfolio (cœur)
  participant E as Execution Engine (cœur)
  participant A as Agent MQL5 → MT5 → courtier

  S->>G: enter(side, stop, cible) — vue du compte poussée par le cœur
  G-->>S: aperçu : taille t0 ou refus (code stable)
  S->>N: ordre bracket, quantité t0
  N->>X: SubmitOrderList
  X->>P: intent.submit {intentId, deploymentId, side, entry, stop, cible, t0}
  P->>D: déploiement RUNNING ? autorisation valide ? instrument permis ?
  D-->>R: oui → TradeIntent (origine = déploiement)
  R->>R: min(allocation stratégie, compte, fournisseur, portefeuille) → taille t1 ≤ t0
  R-->>E: RiskDecision approuvée (decisionId, t1, durée de vie existante 60 s) ou refusée
  E->>E: commande OPEN PENDING persistée, avec decisionId et deploymentId
  E->>A: execution.order (id = commandId)
  A-->>E: ACK, puis rapport
  E-->>P: intent.decided / order.accepted / order.updated(t1) / order.filled / order.rejected
  P-->>X: événements
  X-->>N: OrderAccepted, OrderUpdated, OrderFilled ou OrderRejected
  N-->>S: on_order_* / on_position_*
```

Invariants (tous testés, 15 §4.5) :
- **Aucun `OPEN` sans `RiskDecision` approuvée**, du même déploiement, non expirée, non consommée (une décision sert une seule commande).
- La taille de la décision qui fait foi est **inférieure ou égale** à celle de l'aperçu ; si elle est inférieure, l'hôte reçoit
  `order.updated` avant tout remplissage, de sorte que la quantité de l'ordre Nautilus égale toujours celle de la commande.
- Un refus du cœur arrive à la stratégie comme un `OrderRejected` portant le code de refus ; un `UNKNOWN` du cœur laisse l'ordre
  Nautilus `ACCEPTED` jusqu'à la réconciliation, qui produit un remplissage ou une annulation — **jamais un renvoi**.
- Les sorties (stop, cible, `MODIFY`, `CLOSE`) suivent le même chemin, sans décision d'entrée ; sous `HALTED` elles passent (ADR 0033),
  les entrées non.
- Le cœur ignore toute quantité ou tout prix de stop que l'hôte enverrait hors du schéma : la stratégie dit où entrer et où se protéger,
  le noyau dit combien.

En `BACKTEST`, `SIMULATION` et `PAPER`, le même code tourne avec le venue simulé de Nautilus : l'aperçu **est** la décision. **Condition :
l'aperçu doit appeler la même décision que le cœur** (`domain/risk/decision.decide` sur un `TradingContext` reconstruit), ce qui n'est pas
encore le cas : `LocalRiskGate` (lot C2) n'applique que les verrous, l'allocation et le dimensionnement ; les portes de risque ouvert,
corrélation, positions, spread, séance, coût, fournisseur et N8 y manquent (constat du 12 §3). Le lot C7 (21) corrige cet écart avant tout
run qui sert de preuve. En `PAPER`, les remplissages sont enregistrés à part (`research.paper_fill`), jamais
dans le journal d'un compte (ADR 0041, 0049).

---

## 8. Le risque, de la demande à l'acceptation

| Niveau | Qui le fixe | Où il vit | Peut-il augmenter la taille ? |
|---|---|---|---|
| 1. Demandé par la stratégie | la stratégie : stop, cible, et facultativement `risk_fraction ∈ ]0, 1]` | appel `enter()` | **non** : une fraction ne fait que réduire |
| 2. Allocation de la stratégie | Exhorte, dans le déploiement : risque par trade, risque ouvert, budget de perte journalière, positions, instruments | `research.deployment.allocation` | non : plafond supplémentaire |
| 3. Autorisé par le compte | règles du compte versionnées, grille dynamique, budgets, verrous (ADR 0019, 0025, 0031) | `account_rule_versions`, `domain/risk` | non |
| 4. Autorisé par le fournisseur | règles du fournisseur sourcées, planchers FTMO (ADR 0036) | `domain/providers` | non |
| 5. Autorisé par le portefeuille | budget de risque ouvert agrégé, exposition par instrument et par direction, conflits, priorité | `domain/portfolio` | non |
| **Accepté** | le Risk Engine du cœur | `risk_decisions` | — |

`risque_accepté = min(niveau 2, 3, 4, 5) × risk_fraction`, puis
`volume = arrondi_inférieur(min(volume_du_risque, volume_max_ordre_compte, volume_max_fournisseur, volume_max_déploiement), pas)`.
Un volume sous le lot minimum est un **refus** (`sizing:below_min_volume`), jamais un arrondi vers le haut. Une donnée manquante à
n'importe quel niveau est un refus. Les valeurs de référence actuelles des règles ne changent pas (charte, ADR 0019) : ce document ne
fixe aucun chiffre.

**Le port `DeploymentGate`.** Défini par le noyau (`domain/portfolio/ports.py`), implémenté par `platform/deployments`. Il répond, pour un
`deploymentId` : statut, environnement, compte lié, autorisation valide jusqu'à quand, allocation, instruments permis, priorité. Le noyau
l'appelle à chaque intention ; une réponse absente ou en retard vaut refus. C'est la seule dépendance du noyau vers la plateforme, et elle
est inversée.

---

## 9. Frontières de confiance

```mermaid
flowchart TB
  Z0["Z0 — Humain (cockpit, geste renforcé)"]
  Z1["Z1 — Noyau financier (cœur)"]
  Z2["Z2 — Services de plateforme (cœur, hors noyau)"]
  Z3["Z3 — Workers de recherche (rôle research)"]
  Z4["Z4 — Bac à sable : hôtes et exécuteurs de code importé (aucun réseau, aucun secret)"]
  Z5["Z5 — Agents (jeton à capacités, rôle agent)"]
  Z6["Z6 — Externe : MT5, courtier, fournisseur du modèle"]
  Z0 -->|approuver, autoriser, régler une limite| Z1
  Z2 -->|ports| Z1
  Z3 -->|SQL limité au schéma research| Z2
  Z4 -->|tuyau seulement| Z2
  Z5 -->|API seulement| Z2
  Z1 -->|seul chemin| Z6
```

| Geste | Qui peut | Comment c'est tenu |
|---|---|---|
| Envoyer un ordre au courtier | le noyau seul, pour un déploiement autorisé | seul le cœur a le lien de l'agent MQL5 ; commande liée à une décision et à un déploiement |
| Approuver une version (`APPROVED`) | humain, geste renforcé | capacité `strategy:approve` non attribuable à un agent ; RLS de `0007` ; geste renforcé (19 §4) |
| Accorder une autorisation `DEMO` | humain ; un agent jamais (choix plus strict que 09 §6, voir §15) | rôle propriétaire seul en base ; geste renforcé |
| Accorder une autorisation `LIVE` | humain, geste renforcé, échéance obligatoire | idem + vérification du compte réel |
| Changer une règle de risque ou de compte | humain, geste renforcé | rôles ; API ; journal |
| Lire `FINAL_TEST` | humain ou worker, pour un run précis, avec motif | une seule fonction, ligne `final_test_access` d'abord (déclencheur de `0007`) |
| Lire un secret | le cœur seul | aucun secret dans un environnement d'hôte, de worker, d'exécuteur ou d'agent |

Le **geste humain renforcé** est une preuve de présence en plus du jeton du cockpit : WebAuthn avec l'authentificateur du poste
(Windows Hello) en cible, phrase secrète d'Exhorte, stockée hachée, en attendant. Un agent qui lirait le jeton du cockpit ne pourrait
toujours pas approuver ni autoriser (19 §4). **Le choix du mécanisme revient à Exhorte** (§14).

---

## 10. Données

| Magasin | Contenu | Pourquoi là | Écrit par | Rétention |
|---|---|---|---|---|
| TimescaleDB, schéma `public` | noyau : comptes, règles, intentions, décisions, commandes, rapports, positions, verrous, événements, incidents ; marché live (`candles`, `ticks`) | transactionnel, contraintes, requêtes du cockpit | cœur | historique financier : jamais supprimé ; `ticks` : 30 jours (politique à créer, 16 §4.4) |
| TimescaleDB, schéma `research` | plateforme : stratégies, versions, configurations, jeux, partitions, accès final, expériences, études, runs, déploiements, autorisations, événements de déploiement, travaux, agents, remplissages paper | relations et verrous en base | cœur, workers, (agents par l'API) | ajout seul pour l'historique (déclencheurs) |
| TimescaleDB, schéma `governance` | principaux, jetons hachés, gestes renforcés, clés WebAuthn | gestes humains vérifiables | cœur seul | jamais supprimé ; jetons révoqués gardés |
| TimescaleDB, schéma `optuna` | tables propres d'Optuna (`RDBStorage`) | reprise d'une étude, parallélisme | workers | avec l'étude |
| Catalogue Parquet `var/catalog/` | ticks, cotations bid/ask, barres, instruments de recherche, par jeu | format lu par le moteur, volumineux | workers (Data Center) | un jeu référencé par un run n'est jamais supprimé ; les autres, sur décision |
| Magasin d'artefacts `var/artifacts/` | code des stratégies importées (`strategies/<sha256>/`), sorties de runs (`runs/<run_id>/` : ordres, remplissages, positions, courbe, rapport), rapports | gros, immuables, adressés par empreinte | workers, cœur | lié à la vie de la version ou du run |

Ce qui est transactionnel : tout ce qui décide ou autorise (règles, décisions, commandes, autorisations, statuts) et tout ce qui sert d'index
(runs, jeux, versions). Ce qui est artefact : tout ce qui est volumineux et se relit (séries, journaux de remplissages d'un backtest, code,
rapports). Un artefact est cité en base par son empreinte SHA-256 et son chemin relatif ; la base ne contient jamais un chemin absolu.

---

## 11. Cycles de vie (résumé ; schémas et transitions en 15 et 16)

| Objet | États |
|---|---|
| Version de stratégie | `DRAFT → INSPECTED → BACKTESTED → VALIDATED → APPROVED → DEPLOYED`, `RETIRED` (historique en ajout seul, 0007) |
| Jeu de données | l'import en cours est un **travail** (`data.import`) ; la ligne `research.dataset` n'existe qu'une fois les données écrites et contrôlées (immuable, `0007`) ; un contrôle `fail` ne crée pas de jeu ; `ARCHIVED` / réactivé par une ligne d'historique (`research.dataset_status`, 16 §4.1) |
| Expérience | `REGISTERED → RUNNING → CONCLUDED` ou `ABANDONED` ; hypothèse et protocole immuables |
| Run de backtest | `queued → running → completed` ou `failed` (`0007` ; une annulation est un `failed` avec `error = 'cancelled'`) |
| Travail (`research.job`) | `queued → leased → succeeded` ou `failed` (tentatives) / `cancelled` ; `dead` après N échecs |
| Déploiement | statut persisté (`0007`) : `created → running ⇄ suspended → stopped` ; `failed`. Les phases transitoires (`starting`, `stopping`, arrêt d'urgence) sont des états de l'hôte et des événements (`deployment_event.kind`), pas des statuts |
| Autorisation | `granted` → `expired` (par l'horloge) ou `revoked` (une fois) |
| Hôte de stratégie | `spawning → handshaking → ready → running → draining → exited` ; `faulted` |
| Tâche d'agent | `proposed → accepted → running → done` / `failed` / `rejected` ; `awaiting_human` pour tout geste réservé |
| Commande d'exécution | les onze états existants (`context/execution/state-machine.md`, inchangé) |

---

## 12. Observabilité et exploitation

- **Santé** : `GET /api/system/health` (ouvert) et `/api/system/status` gagnent les composants de la plateforme : file de travaux
  (profondeur, plus vieux travail, travaux morts), workers (vivants, bail), hôtes (par déploiement : battement, retard, défauts), catalogue
  (espace disque), Docker (joignable), gestionnaire de terminaux (terminal possédé, agent attaché).
- **Incidents** : le superviseur existant gagne les incidents `host_silent`, `host_faulted`, `authorization_expiring` (24 h et 1 h avant),
  `authorization_expired`, `job_dead`, `terminal_orphaned` (A10), `migration_pending`, `backup_stale`.
- **Journaux** : un fichier par processus sous `var/logs/` (le cœur et le cockpit gardent `var/launcher/logs/`), JSON par lignes, champ
  `correlationId` partout ; aucun secret (test d'architecture existant étendu aux nouveaux modèles).
- **Sauvegardes** : `pg_dump` planifié et vérifié (restauration d'essai mensuelle), obligatoire et vérifié avant toute migration ; manifeste
  du catalogue sauvegardé avec la base ; les artefacts sont reconstructibles depuis leur source ou sauvegardés par empreinte. Détail : 19 §9,
  lot J1.
- **Runbooks** : démarrage, arrêt, reprise après veille ou redémarrage du poste, incident d'hôte, `UNKNOWN` qui ne se résout pas,
  restauration, rotation des jetons (lot J1).

---

## 13. Hypothèses à vérifier (aucune ne bloque la conception)

| # | Hypothèse | Comment la vérifier | Lot | Repli si elle tombe |
|---|---|---|---|---|
| H1 | Un `ExecutionClient` et un `DataClient` Python s'écrivent en v2 rc9 et tournent dans un `TradingNode` sous Windows | essai minimal avec un faux cœur sur le tuyau (test de contrat) | G2-a | client d'exécution « mince » : l'hôte n'utilise pas de `TradingNode` mais un `BacktestEngine` piloté pas à pas par les données live (même stratégie, même SDK) |
| H2 | Le venue simulé de Nautilus accepte des données live pour le `PAPER` | même essai, en mode paper | G2-a | `PAPER` par simulation de remplissage dans l'hôte, au prix du carnet L1 de la cotation |
| H3 | Un backtest donne le même manifeste et les mêmes nombres sous Windows (processus) et Linux (conteneur) | rejouer le test de contrat dans le conteneur | G1-b | le manifeste note la plateforme ; la parité est exigée par plateforme, pas entre plateformes |
| H4 | `SET LOCAL ROLE` fonctionne avec le pool psycopg (rôle remis à la fin de la transaction) | test sur base jetable | C5 (21) — **vérifiée le 2026-11-28** (`tests/db/test_database_roles.py`) | une connexion dédiée par rôle (pools séparés) |
| H5 | Optuna `RDBStorage` accepte un schéma dédié (`options=-csearch_path=optuna`) | test sur base jetable | F2 | stockage en mémoire + persistance de chaque essai dans `backtest_run` |
| H6 | WebAuthn (Windows Hello) fonctionne sur `http://127.0.0.1:3000` (contexte considéré sûr par les navigateurs) | essai dans le navigateur d'Exhorte | C6 (21) | phrase secrète hachée (Argon2id) comme seul geste renforcé |
| H7 | On peut empêcher `mt5.initialize` de lancer un terminal (vérification du processus avant, du parent après) | essai avec MetaTrader fermé | G4 | le worker de lecture n'appelle `initialize` que sur ordre du gestionnaire, qui garantit le terminal ; incident sinon |
| H8 | Les wheels Linux de Nautilus 2.0.0rc9 s'installent dans l'image de l'hôte | construction de l'image | G1-b | hôtes de code importé seulement après la 2.0 finale |

---

## 14. Décisions réservées à Exhorte (aucune ne bloque la conception ni les lots sans argent réel)

1. Le mécanisme du geste humain renforcé : WebAuthn (Windows Hello) ou phrase secrète, ou les deux (recommandation : les deux, WebAuthn en
   premier).
2. Le droit pour un agent d'accorder une autorisation `DEMO` : 09 §6 le permettait avec une « capacité démo » ; ce document le **refuse par
   défaut** (seul un humain autorise un compte de courtier, même démo). Exhorte peut rouvrir ce droit ; le modèle de capacités le permet
   sans changer le code (19 §3).
3. Le premier redémarrage du cœur sur la branche et l'application de `0007` (puis `0008`) à la vraie base (lot I2).
4. Les valeurs d'allocation par stratégie des premiers déploiements `DEMO` (aucune valeur n'est fixée ici).
5. La suppression des anciennes tables `backtest_*` / `holdout_*` et du banc `domain/validation/` (après parité, sauvegarde).

---

## 15. Ce qui change par rapport à 09

| 09 disait | 13 décide | Raison |
|---|---|---|
| Un proxy côté hôte relaie les événements « par stdio » pour les conteneurs ; processus hôte pour le code maison | **Un seul protocole pour tous les hôtes** (stdio JSON), processus ou conteneur | une seule implémentation, une seule série de tests |
| `TradingOsExecutionClient` → « API du cœur, jeton du déploiement » | → **tuyau** du superviseur, sans jeton | pas de jeton à voler, identité par construction |
| Autorisation `DEMO` donnée « par Exhorte ou par un agent qui a la capacité démo » | humaine seulement, par défaut | un compte démo reste un compte de courtier ; rouvrable (§14.2) |
| Portefeuille : « agrégation entre stratégies » sans place précise | `domain/portfolio` dans le noyau, port `DeploymentGate` | limite financière = noyau |
| File d'exécution des backtests « en service » | `research.job` + workers + exécuteurs éphémères | isolation des pannes et des ressources |
| Rien sur les migrations au démarrage | `serve` n'applique plus de migration (A9) | constat du 2026-11-26 |
| `agent_task`, `agent_action` au lot F3, « forme à définir » | forme définie (16 §4.2), migration `0010` au lot F3 | les contrats sont posés avant le code |
| Écrans : 8 espaces | 17 écrans dans 4 espaces de travail (18) | demande de la mission |
