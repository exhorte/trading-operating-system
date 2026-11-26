# 01 — Analyse des écarts d'architecture

> Phase 0, 2026-11-25 (origin: ai, verified: false). Compare le code réel ([00](00_CURRENT_STATE_AUDIT.md)) à la cible de la mission ([02](02_TARGET_ARCHITECTURE.md)).
> Verdicts : **Garder** (tel quel) · **Adapter** (refactoriser sans perdre ses garanties) · **Remplacer** · **Construire** (absent).

## 1. Écarts par domaine de la cible

### Research Studio

| Brique cible | Existant | Écart | Verdict |
|---|---|---|---|
| Strategy Library / Registry | rien (S01/S02 codées dans `domain/strategy/`) | tout | Construire |
| Strategy Importer | rien | tout, y compris la chaîne de sécurité | Construire |
| Strategy Inspector | rien ; les « étapes » de S01 (`SetupStage`) sont une introspection propre à S01 | analyse statique, rapport, compatibilité | Construire |
| Versioning immuable | `STRATEGY_VERSION = "1"` constant ; `trade_intents.strategy_version` en texte libre | hachage du code + de la config, version figée, référencée partout | Construire |
| Backtesting | banc ADR 0026 : rejeu S01/S02, un trade à la fois, en R | moteur événementiel générique, broker simulé, equity en devise, sizing et risque réels | Adapter (simulation de fill, rejeu sans lookahead, plan de sortie) + Construire |
| Performance Analytics | métriques en R (`metrics.py`), découpes fenêtre/heure/jour | métriques en devise documentées, 16 graphiques, Trade Explorer | Adapter + Construire |
| Robustness Lab | Monte Carlo par jours, fenêtres glissantes | OOS formel, stress tests de coûts, sensibilité des paramètres, rapport sans score opaque | Adapter + Construire |
| Comparaison de versions | **interdite** par l'ADR 0026 (« aucune fonction qui compare ») | comparaison d'expériences | Construire **après amendement** (D1) |
| Optimisation | **interdite** par les ADR 0002/0026 et `AGENTS.md` | grille, aléatoire, bayésienne, multi-objectif | Construire **après amendement** (D1) |
| Rapports de recherche / IA | IA en lecture (ADR 0005), MCP en lecture | IA qui explique (permis) et propose des hypothèses (**interdit aujourd'hui**) | Construire après D2 |

### Strategy Platform

| Brique cible | Existant | Écart | Verdict |
|---|---|---|---|
| Strategy API typée, versionnée | `TradeIntent` (sans idempotency key ni provenance), `StrategyEvaluation` | contrat d'événements complet, contexte contrôlé, manifeste | Construire (en réutilisant `TradeIntent`, élargi) |
| Adaptateurs | `Variant` (paramétrage interne de S01) | adaptateur « stratégie Python native », adaptateur S01/S02 | Construire ; S01/S02 enveloppées |
| Strategy Runtime + isolation | stratégies dans le processus du cœur | processus/conteneur par stratégie, budget, battement, arrêt forcé | Construire |
| Runtime Supervisor | superviseur du cœur (`runtime/supervisor.py`) : jobs, MT5, incidents | états CREATED…RECOVERING par instance de stratégie | Adapter (étendre) |
| Strategy State / Lifecycle | rien (S02 : `off/measure/trade`) | états d'une stratégie (IMPORTED→RETIRED) et d'un déploiement | Construire |
| Event Bus | `shared/events/dispatcher.py` (en processus) + table `events` | publication vers des runtimes externes | Adapter |

### Trading Center

| Brique cible | Existant | Écart | Verdict |
|---|---|---|---|
| Market Data Engine | `services/market_data.py` (MT5 seul) | alimenter un runtime externe ; servir le backtest depuis un jeu de données | Adapter |
| Signal → Trade Intent | `StrategyService._hand_over` | ouvert à n'importe quelle stratégie, idempotency key fournie par la stratégie | Adapter |
| Risk Engine | complet, pur, testé (`domain/risk/`) | niveau « stratégie » (allocation) en plus du niveau compte ; même code en backtest | Garder le cœur, Adapter (ajout d'un cap) |
| Money Management / sizing | `size_position` : arrondi vers le bas, refus si le lot minimum dépasse le budget | rien de fondamental | Garder |
| Execution Engine | idempotent, machine d'états, UNKNOWN jamais rejoué | rattacher la commande au déploiement ; port d'exécution simulé pour backtest/sandbox | Garder + Adapter (port) |
| Position Manager | `plan_position` pur, réutilisé par le banc | attribution par stratégie | Garder + Adapter |
| Account Guardian | complet | agrégation multi-stratégie | Garder |
| Trading Journal | événements + `closed_trades` + conformité | étapes intermédiaires, lien déploiement/version | Adapter |
| Deployment Manager | rien ; le lanceur déploie l'**EA**, pas une stratégie | tout | Construire |

### Infrastructure

| Brique cible | Existant | Écart | Verdict |
|---|---|---|---|
| Broker adapters / MT5 | `infrastructure/mt5/`, agent MQL5, `domain/providers/` | interface `ExecutionPort`/`MarketDataPort` explicite pour brancher un simulateur | Garder + Adapter |
| Database | TimescaleDB, migrateur additif, sauvegarde avant migration | schéma « recherche » séparé ; collision avec les tables héritées `backtest_*` | Adapter |
| Data Storage | séries de marché dans la base métier | jeux de données immuables (Parquet + manifeste + empreinte) | Construire |
| Scheduler | `runtime/scheduler.py` (jobs isolés, mesurés, critiques) | file de travaux longs (backtests, optimisations) hors de la boucle temps réel | Construire |
| Observability | `events` + `correlation_id`, santé, incidents, « pourquoi pas de trade » | chaîne déploiement→bougie→intent→décision→commande→position→résultat ; santé qui signale « aucun agent » | Adapter |
| Security | jetons cockpit/agent, coffre de mots de passe, aucune donnée sensible journalisée | modèle de menace du code importé | Construire |
| Deployment (application) | lanceur complet | conteneurs de stratégies | Adapter |

### Cockpit

7 écrans d'exploitation existent ; **tout le Research Studio, la gestion des stratégies et les graphiques sont à construire**. Aucune
bibliothèque de graphiques n'est installée (décision D10). Le système de design ExponentValue monochrome (ADR 0017) reste la base visuelle.

## 2. Écarts avec les ADR (ce qui bloque juridiquement la mission)

| ADR | Ce qu'il dit | Ce que la mission demande | Nature |
|---|---|---|---|
| 0001 | aucun module ne dit quoi trader ; KPI = conformité au plan | héberger des stratégies tierces qui décident des entrées | **Amender** : une stratégie importée **et approuvée par Exhorte** devient « sa » stratégie (D3) |
| 0002 | recherche d'edge close ; si elle reprend, « dépôt neuf et jeu de données neuf » | laboratoire de recherche, optimisation, évolution | **Amender** (D1) : recherche rouverte sous garde-fous ; la règle « jeu de données neuf » devient la règle OOS du laboratoire |
| 0005 | l'IA ne propose rien, même « l'IA propose, l'humain valide » | IA qui propose des hypothèses et génère des variantes | **Amender** (D2) : proposition permise **dans le laboratoire seulement**, jamais au moment d'une décision de trading |
| 0007 | Risk Engine point de contrôle unique | idem | Conforme ; à préserver |
| 0011 / 0026 | banc : une config figée, aucune comparaison, pas de table `backtest_*` | comparaisons, expériences persistées, optimisation | **Amender** (D1) |
| 0014 / 0015 / 0043 / 0044 | autonomie ; 0044 : un seul mode `AUTONOMOUS` + `HALTED` (accepté, non construit) | environnements Backtest/Paper/Demo/Live ; « aucune activation automatique d'AUTONOMOUS pendant la transformation » | **Tension** (D4, D5) : environnement ≠ mode ; voir 02 §7 |
| 0021 | un seul compte connecté à la fois | multi-comptes à terme | Compatible tant que la cible est « prévue, non activée » |
| 0041 | `PAPER` et `SIMULATED` retirés | Paper Trading, Sandbox | **Réintroduction contrôlée** : un environnement de déploiement à broker simulé, jamais un « mode » du compte réel (D5) |
| 0045 | XAUUSD seul ; purge de tous les autres actifs | plateforme multi-instruments à terme | **Tension** (D6) : moteur agnostique, XAUUSD seul instrument activé |
| `.claude/CLAUDE.md` | « ce n'est pas un backtester, ni un générateur de stratégies » | exactement cela, sous garde-fous | Réécrire après les ADR |

## 3. Ce qui facilite la transformation

1. **Le domaine est pur.** `resolve_risk_allowance`, `size_position`, les gates, `plan_position`, `next_state`, `resolve_command` sont des fonctions
   sans effet de bord : le même code peut décider en live et en backtest. C'est la condition de la parité backtest/live que la mission exige.
2. **Le chemin Strategy → Intent → Risk → Execution existe et est imposé** (refus d'un OPEN sans décision, `validation.py`).
3. **Le crochet d'allocation existe** : `resolve_risk_allowance(..., extra_caps=...)` accepte déjà des plafonds supplémentaires (utilisé par N8) —
   le plafond d'une stratégie s'y branche sans toucher aux plafonds du compte.
4. **L'attribution est possible** : chaque ordre porte la trace de son `command_id` (commentaire) ; `command_id` → `intent_id` → stratégie.
   Le compte démo est en *hedging* : une position = un ordre, l'attribution par trace est fiable (à revoir sur un compte *netting*).
5. **Le modèle « un processus isolé, un protocole JSON par lignes »** existe déjà pour MT5 (`worker.py`, `protocol.py`, `transport.py` avec
   arrêt de l'arbre) : le runtime de stratégie peut reprendre ce motif.
6. **Les invariants sont testés** (98 tests d'architecture) : on peut ajouter « aucune stratégie n'importe `infrastructure` » de la même façon.

## 4. Ce qui freine

1. **S01 est le moteur** : `StrategyService` et `replay()` appellent `evaluate_setup` directement, avec des entrées câblées (M1/H1/H4/D1/M15).
2. **Travaux décidés non faits** sur les mêmes fichiers : ADR 0044 (≈ 15 fichiers du cœur, 30 de tests, 11 du cockpit) et ADR 0045 étape 2
   (≈ 100 fichiers de tests). Les faire après la plateforme obligerait à les refaire ; les faire avant retarde la plateforme (D6, ordre en 03).
3. **L'application tourne depuis ce dossier** : changer de branche ici change le code au prochain redémarrage. Il faut un *worktree* séparé (D15).
4. **Python 3.14** dans le venv : certaines bibliothèques scientifiques (numba, parfois pyarrow) tardent à le supporter — à vérifier avant tout ajout.
5. **Données historiques pauvres** : MT5 seul, base locale lacunaire (perte du 05 au 21/11), spread historique absent.
6. **Poste unique, portable** : veille et redémarrages Windows Update arrêtent la plateforme (constaté 22/11, 24/11, 25/11) ; des backtests longs
   en concurrence avec le cœur temps réel sur la même machine sont un risque de calage (déjà observé : `scheduler_stalled` pendant des suites de tests).

## 5. Bilan : garder, refactoriser, remplacer, construire

- **Garder** : Risk Engine et sizing, machine d'états d'exécution, idempotence, UNKNOWN, réconciliation, Position Manager, Guardian, fournisseurs,
  agent MQL5 (un seul `OrderSend`), lien agent, transport MT5, lanceur, migrateur, journal d'événements, superviseur, cockpit d'exploitation.
- **Refactoriser** : `StrategyService` (devient l'hôte live d'une stratégie quelconque), banc de validation (devient le noyau du moteur de backtest
  et du laboratoire), `market_data` (ports), `autonomy` (ADR 0044), santé (agent absent = constat), journal (chaîne de corrélation complète).
- **Remplacer** : `Variant` comme mécanisme d'extension (remplacé par la Strategy API ; S01/S02 enveloppées, leur logique intacte) ;
  `STRATEGY_VERSION` constant (remplacé par la version immuable du registre).
- **Construire** : Strategy API/SDK, Registry, Importer, Inspector, Runtime isolé, Data Management, moteur de backtest événementiel et broker simulé,
  analytique et graphiques, Robustness Lab, optimisation et suivi d'expériences, Deployment Manager, multi-stratégie, Research Studio (cockpit).
