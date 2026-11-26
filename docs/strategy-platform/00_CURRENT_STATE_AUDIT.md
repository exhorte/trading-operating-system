# 00 — Audit de l'état actuel (Phase 0)

> Mission « Transformation radicale de Trading OS » — Phase 0. Rédigé le 2026-11-25 par Claude Code (origin: ai, verified: false).
> **Aucun code n'a été modifié.** Lecture du dépôt, comptages par commande, une lecture `GET /api/system/health` (seule route ouverte sans jeton).
> Les autres documents : [01 Gap analysis](01_ARCHITECTURE_GAP_ANALYSIS.md) · [02 Cible](02_TARGET_ARCHITECTURE.md) · [03 Migration](03_MIGRATION_PLAN.md) ·
> [04 Risques](04_RISK_AND_SECURITY_REVIEW.md) · [05 Références](05_REFERENCE_PROJECTS_ANALYSIS.md) · [06 Matrice](06_FEATURE_MATRIX.md) · [07 Décisions](07_DECISIONS_REQUIRED.md)

## 1. Méthode et limites

- **Lu** : `README.md`, `AGENTS.md`, `.claude/CLAUDE.md`, ADR 0001, 0002, 0005, 0026, 0044, 0045 en entier, la liste des 45 ADR, le HANDOFF du vault, et le code des
  modules cités ci-dessous (stratégie, risque, exécution, banc de validation, moteur, migrations, sécurité, transport MT5).
- **Mesuré** (PowerShell, 2026-11-25) : arborescence et lignes par paquet, nombre de fonctions de test par dossier, tables des migrations,
  dépendances (`pyproject.toml`, `package.json`), état Git (`main` = `origin/main` = `22826d1`, arbre propre, `git ls-files -d` vide),
  santé du cœur en marche.
- **Non fait dans cette session** : aucune suite de tests rejouée (dernier pytest complet connu : 3 866 passés / 15 ignorés le 2026-11-22,
  d'après le HANDOFF), aucun appel authentifié à l'API (le jeton du cockpit est dans `.env`, qu'on ne lit pas), aucun contact avec MT5.
- Ce qui suit distingue **ce que le code fait** (lu) de **ce que les documents affirment**. Quand seul un document l'affirme, c'est dit.

## 2. Synthèse

Trading OS est aujourd'hui un **système d'exécution autonome mono-stratégie, mono-compte, mono-instrument**, d'une qualité d'ingénierie élevée
sur tout ce qui protège le capital (risque, exécution idempotente, réconciliation, Guardian, lanceur), mais **sans aucune couche « plateforme
de stratégies »** : pas d'API de stratégie, pas de registre, pas d'import, pas de bac à sable, pas de moteur de backtest au sens de la mission,
pas de gestion de jeux de données, pas d'analytique graphique. Les deux stratégies (S01, S02) sont du code du cœur, appelé directement.

Les ADR fondateurs **interdisent explicitement** une partie de ce que la mission demande (optimisation, balayage de paramètres, IA qui propose) :
voir [07](07_DECISIONS_REQUIRED.md), décisions D1 à D3. Ces ADR doivent être amendés par Exhorte avant toute construction de ces briques.

Le système **tourne en ce moment** (cœur démarré le 2026-11-25 à 11:09 UTC, santé `ok`, aucune tâche en échec) mais la santé lue à 16:35 UTC
indique **`agentsConnected: 0`** : aucun agent d'exécution MQL5 n'est relié au cœur depuis que MetaTrader 5 a redémarré à 17:35 (heure de Paris).
Aucun ordre ne peut donc partir. Ce n'est pas un effet de cet audit ; c'est à vérifier dans MetaTrader (voir §11).

## 3. Topologie réelle

| Processus | Rôle | Où (code) | Preuve |
|---|---|---|---|
| `tradingos-timescaledb` (Docker, 127.0.0.1:5433) | PostgreSQL 17 + TimescaleDB, tout l'état métier et les séries `candles`/`ticks` | `docker-compose.yml`, `infrastructure/database/` | compose lu ; santé `database.up` |
| Cœur Python (FastAPI, 127.0.0.1:8000) | domaine, services, 16 tâches périodiques, API REST + WebSocket | `python/trading_os/` (≈ 39 000 lignes) | santé lue (16 jobs, 0 échec) |
| Lien agent (TCP 127.0.0.1:9765) | canal authentifié par jeton vers l'agent MQL5 | `infrastructure/mt5/ea_link.py`, `wire.py` | `access.agentLinkGuarded: true` |
| Workers MT5 (sous-processus) | lecture du terminal par le paquet `MetaTrader5`, un appel à la fois, tués sur délai/annulation (ADR 0037) | `infrastructure/mt5/transport.py`, `worker.py` | `mt5Workers` 2 lancés / 1 vivant |
| Agent MQL5 1.15 (dans `terminal64.exe`) | seul point d'envoi d'ordres (`OrderSend`, ligne 1566), mode compilé | `tools/mt5-execution-agent/` (≈ 3 150 lignes MQL5) | source : `g_mode = MODE_OBSERVE` (l. 111) ; build déployé `CONFIRM` d'après le HANDOFF |
| Cockpit Next.js 16.2.10 (127.0.0.1:3000, `next dev`) | 7 écrans, lecture + gestes protégés par jeton et `Origin` | `app/`, `components/`, `lib/` | `package.json`, routes listées |
| Lanceur | démarrage/arrêt/adoption, doctor, déploiement de l'EA | `python/trading_os/launcher/` (≈ 7 800 lignes), `TradingOS.bat` | ADR 0038–0040 |
| Serveur MCP (optionnel) | lecture seule pour un assistant IA | `trading_os/mcp/` | test d'invariant « tout outil MCP est en lecture » |

C'est déjà un **monolithe modulaire** avec isolation par processus là où elle est justifiée (workers MT5, agent dans le terminal) — la forme
que la mission recommande.

## 4. Inventaire du cœur Python

Lignes mesurées le 2026-11-25 (docstrings comprises).

| Paquet | Fichiers / lignes | Contenu | État |
|---|---|---|---|
| `domain/risk` | 14 / 2 374 | gates, grille dynamique, sizing, exposition, verrous, N8, politique effective | implémenté, testé (239 tests) |
| `domain/execution` | 12 / 1 321 | commandes, machine d'états, idempotence, résolution UNKNOWN, validation, fermeture globale | implémenté, testé ; **jamais éprouvé chez un courtier** |
| `domain/providers` | 8 / 1 690 | identification du compte, règles Exness/FTMO versionnées et sourcées, planchers de perte | implémenté ; FTMO jamais vu sur un vrai terminal |
| `domain/positions` | 4 / 685 | Position Manager pur (`plan_position`), réconciliation | implémenté, testé |
| `domain/guardian` | 4 / 328 | limites, positions sans stop, spread, glissement, demande de réconciliation | implémenté, testé |
| `domain/strategy` | 3 / 68 | `TradeIntent`, `StrategyEvaluation` | implémenté (contrat minimal) |
| `domain/strategy/s01` | 14 / 1 065 | S01 « sweep aligné » : biais, dealing range, liquidité, sweep, displacement, POI, stop, gates | implémenté ; aucun trade réel |
| `domain/strategy/s02` | 3 / 62 | S02 = **variante de S01** (`Variant`), off par défaut | implémenté, inactif (`STRATEGY_S02=off`) |
| `domain/market` (+ `analysis`) | 19 / 1 377 | sessions (NY, DST), instrument, calendrier, ATR, structure, liquidité, PD arrays | implémenté |
| `domain/validation` | 7 / 794 | banc ADR 0026 : rejeu, simulation d'un trade, métriques en R, Monte Carlo par jours, fenêtres glissantes | implémenté ; **jamais lancé sur de vraies bougies** (HANDOFF) |
| `domain/autonomy` | 7 / 670 | échelle OFF→…→AUTONOMOUS + HALTED, préparation, « pourquoi pas de trade » | implémenté ; **à réduire** (ADR 0044 accepté, non construit) |
| `domain/accounts`, `journal`, `system`, `telemetry` | 16 / 1 489 | comptes, profils, anti-tilt, conformité, centre système, mesures live | implémenté |
| `services` | 24 / 7 619 | orchestration (risque 586, exécution 742, démarrage 687, comptes 645…) | implémenté |
| `runtime` | 5 / 857 | moteur, ordonnanceur (jobs isolés et mesurés), superviseur, battement | implémenté |
| `infrastructure` | 27 / 4 734 | base (pool, migrateur, 8 dépôts), MT5 (client, transport, lien agent, faux terminal), news FRED, coffre de secrets | implémenté |
| `api` | 24 / 2 162 | 10 routeurs REST, schémas, WebSocket | implémenté |
| `launcher` | 39 / 7 839 | lanceur et déploiement MT5 | implémenté ; `mt5 start` réel **jamais joué** (HANDOFF) |
| `app`, `cli`, `shared`, `mcp`, `devtools` | 26 / 3 239 | conteneur DI, réglages, CLI (`serve`, `db`, `validate`, `export-history`, `import-candles`, `gen-types`…) | implémenté |

## 5. Le chemin réel d'une décision (lu dans le code)

1. `services/market_data.py` lit le terminal (ticks chaque seconde, bougies toutes les 5 s), upsert des bougies closes, publie `CandleClosed`.
2. `services/strategy.py::StrategyService` marque le symbole « à évaluer » sur chaque **M1 close** ; le job `strategy` (5 s) appelle `evaluate()`.
3. Préconditions (fenêtre de la stratégie, déjeuner NY, calendrier FRED, verrou, trades du jour) puis `evaluate_setup(SetupProposalInput, Variant)`
   — **appel direct d'une fonction de S01**, avec des entrées câblées en dur (M1, H1, H4, D1, M15, tick, spec, commission).
4. Chaque évaluation est enregistrée (`strategy_evaluations`), proposée ou bloquée avec son étape : c'est la mesure de l'ADR 0011.
5. Une proposition fraîche devient un `TradeIntent` (id = id du setup, persisté avant tout), publié avec `correlation_id = intent_id`.
6. `RiskService.review()` → `domain/risk/decision.py` : gates + allocation dynamique + sizing broker-aware ; décision persistée, expirante.
7. Seule une décision approuvée va à `ExecutionService.submit()` (commande idempotente `cmd-<intent>`, empreinte SHA-256 du contenu).
   `domain/execution/validation.py` **refuse un OPEN sans décision de risque valide** (l. 225–264 : absente, autre compte, expirée, côté inversé, stop élargi).
8. La route dépend du mode d'autonomie (`route_for`) ; la commande part par le lien agent ; ACK, rapport, puis réconciliation par la trace
   (commentaire = hachage du `command_id`, numéro magique) — `domain/execution/resolution.py`. **UNKNOWN ne rejoue jamais** (`state.py`).

Ce chemin respecte déjà la règle centrale de la mission (« Strategy → Intent → Risk → Execution, jamais Strategy → Execution »). Ce qui manque
est la généralisation : n'importe quelle stratégie, isolée, versionnée, branchée au même chemin.

## 6. Couche stratégie : ce qui existe vraiment

- **Pas d'interface de stratégie.** `StrategyDefinition` (id, version `"1"`, `Variant`, `needs_d1`, `acts`) et `Variant` (fonctions de biais et
  drapeaux) paramètrent **le pipeline de S01** ; S02 n'est qu'une autre `Variant`. Une stratégie d'une autre famille ne peut pas s'y brancher.
- **Version non immuable** : `STRATEGY_VERSION = "1"` est une constante ; aucun hachage de code ni de configuration n'est enregistré.
- **Exécution dans le processus du cœur**, sans isolation (acceptable pour du code maison relu, inacceptable pour du code importé).
- **Paramètres** : `S01Config` / `S02Config` (pydantic) avec échelles par symbole (`XAUUSD_SCALE`), réglables par variables d'environnement.
- **Pas d'événements d'ordre/position vers la stratégie** : la stratégie ne voit que des bougies ; la gestion de position est faite par le cœur
  (Position Manager : break-even +1 R, fin de séance, ordres périmés).

## 7. Backtesting : ce qui existe vraiment (banc ADR 0026)

| Capacité | Présent ? | Détail |
|---|---|---|
| Rejeu bougie par bougie comme en live | oui | `replay.py` : M1 close par M1 close, HTF **clos** seulement (`bisect_right` sur les clôtures) |
| Simulation d'exécution | partielle | un trade à la fois, `LIMIT` rempli quand l'ask traverse, stop avant cible dans la bougie, invalidation, expiration |
| Coûts | partiels | spread **constant**, commission, glissement des stops ; **pas** de swap, latence, rejets, fills partiels, gaps modélisés |
| Plan de sortie réel | oui | `plan_position` du Position Manager réutilisé |
| Comptabilité | **en R seulement** | pas d'equity en devise, pas de sizing, pas de risque compte, pas de positions simultanées |
| Métriques | partielles | win rate, espérance, PF, DD en R, série de pertes, découpe par fenêtre/heure/jour |
| Monte Carlo | oui | tirage de journées avec remise, graine fixe |
| Walk-forward | contrôle de stabilité seulement | fenêtres glissantes d'une config fixe, aucun réglage (voulu par l'ADR 0026) |
| Registre des regards | oui | `exports/validation/ledger.jsonl` |
| Généricité | **non** | `replay()` appelle `evaluate_setup` de S01 directement |
| Persistance des résultats | non | rapport JSON ; l'ADR 0026 interdit toute table `backtest_*` |

## 8. Données de marché

- **Seule source : MT5** (`services/market_data.py` : « no vendor data »). Ticks et bougies dans des hypertables TimescaleDB (`candles`,
  `ticks`) **dans la même base que l'état métier** ; écriture des ticks par file bornée (perte comptée, jamais bloquante).
- CLI : `export-history` (MT5 → fichier), `import-candles`, `spreads`, `list-symbols`. **Aucun catalogue de jeux de données**, aucune empreinte,
  aucun rapport de qualité, aucune version.
- Horloge du courtier mesurée sur un tick frais (`measure_server_offset`) ; sessions en heure de New York avec DST (`domain/market/sessions.py`).
- Perte historique : la base du 2026-11-05 au 2026-11-21 est perdue (HANDOFF) — l'historique local n'est pas une source fiable de recherche.

## 9. Persistance et migrations

- Migrateur maison (`infrastructure/database/migrate.py`) : fichiers numérotés, SHA-256 vérifié, une transaction par fichier, verrou
  consultatif, **additif seulement** ; le destructif vit dans `migrations/manual/` et n'est lancé que par une commande explicite. Pas de
  `down` : la réversibilité passe par la sauvegarde `pg_dump` (faite par le lanceur avant toute migration en attente).
- Tables : 0001 (héritées : `envelopes`, `candles`, `ticks`, `closed_trades`, `setup_proposals`…), 0002 (`accounts`, `account_rule_versions`,
  `trade_intents`, `risk_decisions`, `execution_commands`, `command_transitions`, `events` avec `correlation_id` indexé, `incidents`), 0004–0006.
- **Tables `backtest_*` et `holdout_*` de l'ancienne ère encore présentes dans la vraie base** (HANDOFF) : collision de noms possible avec
  toute nouvelle table de backtest.

## 10. Cockpit et tests

- Cockpit : Next.js **16.2.10** (l'`AGENTS.md` prévient que cette version casse des conventions : lire `node_modules/next/dist/docs/` avant
  de coder), React 19.2, Tailwind 4, Radix, **aucune bibliothèque de graphiques**. Écrans : Command Center, Compte, Journal (+ détail),
  Risque, Réglages, Setups, Système. Types de l'API générés depuis l'OpenAPI (`gen-types --check`). 20 fichiers de test vitest.
- Tests Python : **140 fichiers, 2 381 fonctions de test** (comptées ; 3 866 cas une fois paramétrés au dernier passage complet), dont
  98 tests d'architecture qui imposent des invariants (un seul `OrderSend`, agent sans simulation, MCP en lecture, un seul module qui tue un
  processus, règles des fournisseurs sourcées). Tests « db » sur PostgreSQL jetable ; 15 tests de contrat MT5 réels, lancés à part.

## 11. État vivant observé (2026-11-25, 16:35 UTC)

`GET /api/system/health` : `status ok`, base `up`, 16 jobs sans échec ni retard, 19 342 ticks écrits / 0 perdu, `mt5Workers` 1 vivant,
`autopilot.active: true`, **`agentsConnected: 0`**, `findings: []`.

- **Aucun agent MQL5 relié** (relu à 16:47 UTC : toujours 0). `agentsConnected` compte les agents reliés au lien 9765
  (`ea_link.registered_logins`). Le processus `terminal64.exe` actuel a démarré à **16:35:00 UTC (17:35 Paris)**, 37 s avant la première lecture ;
  la note de session du matin dit l'agent relié et le pilote `AUTONOMOUS` à 12:10. Qui a relancé MetaTrader (Exhorte, ou le worker du cœur par
  `mt5.initialize`, qui peut ouvrir le terminal **sans** l'EA — risque R16 de l'audit du lanceur) n'est pas établi. À vérifier dans MetaTrader
  (EA attaché au graphique XAUUSDm, « Algo Trading » autorisé). Non investigué plus loin (exigerait le jeton du cockpit).
- **Défaut d'observabilité** : la santé du cœur dit `ok` sans constat, et `launcher doctor` classe « aucun agent » en simple information
  (`CORE_NO_AGENT`, « normal tant que l'EA n'est pas attaché »), alors que le pilote vise `AUTONOMOUS` et qu'aucun ordre ne peut partir.

## 12. Classement (détail par fonctionnalité dans [06](06_FEATURE_MATRIX.md))

- **Implémenté et testé** : Risk Engine, sizing, exécution idempotente, machine d'états, UNKNOWN, réconciliation, Position Manager, Guardian,
  fournisseurs, lanceur, migrateur, journal d'événements, superviseur.
- **Implémenté, jamais validé en réel** : envoi d'un ordre de bout en bout (aucun ordre n'a jamais atteint le courtier), `mt5 start`, FTMO.
- **Partiel** : banc de validation (R seulement, une stratégie câblée), journal (étapes intermédiaires non gardées), multi-environnements (étapes 8–13).
- **Inactif** : S02 (`off`), N8 (désactivé, inerte).
- **À retirer (décidé, non fait)** : modes `OFF/OBSERVE/CONFIRM/ARMED` et plafond (ADR 0044) ; autres actifs que XAUUSD (ADR 0045, étape 2).
- **Contradictoire** : agent compilé `CONFIRM` pendant que le cœur est `AUTONOMOUS` (effet sur un vrai ordre jamais vu) ; défaut de code
  `max_mode = OBSERVE` contre la décision « plafond toujours AUTONOMOUS » ; `max_trades_per_day = 15` par défaut contre 20 dans les règles de la démo.
- **Documenté mais absent** : tout ce que la mission nomme Strategy API, Registry, Importer, Inspector, Runtime, Data Management, Backtesting
  Engine, Analytics, Robustness Lab, Optimization, Deployment Manager, multi-stratégie.
- **Obsolète** : tables héritées (`envelopes`, `legacy_execution_commands`, `account_settings`, `backtest_*`, `holdout_*`) ; `scripts/start.ps1`
  (remplacé par le lanceur, gardé en repli) ; lecture du rapport `SIMULATED` des agents < 1.15 dans `wire.py`.
