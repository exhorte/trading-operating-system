# 06 — Matrice des fonctionnalités

> Phase 0, 2026-11-25 (origin: ai, verified: false). Une ligne = une capacité nommée par la mission ou présente dans le code.
> « Preuve » = où le code le montre (chemins relatifs à `python/trading_os/` sauf mention). Les tests n'ont **pas** été rejoués dans cette session.

**Légende** — **IT** implémenté et testé · **NV** implémenté, jamais validé en réel · **P** partiel · **IN** inactif · **S** simulé seulement ·
**A** absent · **DA** documenté (mission) mais absent du code · **O** obsolète · **C** contradictoire · **X** décidé à retirer, non fait.

## Trading Center (existant)

| Capacité | État | Preuve / remarque |
|---|---|---|
| Lecture du marché MT5 (ticks, bougies, spécifications) | IT | `services/market_data.py`, `infrastructure/mt5/` ; 14 tests de contrat réels (HANDOFF) |
| Horloge du courtier mesurée | IT | `Mt5Client.measure_server_offset` |
| Sessions par fuseau explicite (NY, DST) | IT | `domain/market/sessions.py` |
| Calendrier de news, échec fermé | IT | `services/news.py`, `news_gate` |
| TradeIntent (contrat) | P | `domain/strategy/intent.py` : pas de clé d'idempotence fournie par la stratégie, pas de provenance des données |
| Risk Engine niveau compte | IT | `domain/risk/` (239 tests) |
| Grille dynamique, arrêt à −5 % | IT | `dynamic_risk.py` (grille non monotone, telle qu'écrite : point ouvert) |
| 15 trades/jour, 5 positions, 5 %/jour, 10 %/semaine | IT / **C** | défauts du code `policy.py` ; la démo est à **20 trades/jour** (règles en base, décision du 22/11) |
| Plus stricte des règles externes (fournisseurs) | IT / NV | `domain/providers/`, `effective.py` ; FTMO jamais vu sur un vrai terminal |
| N8 (réduction du risque) | IN | `domain/risk/n8.py`, désactivé et inerte (ADR 0031) |
| Sizing broker-aware, arrondi vers le bas, refus si métadonnées manquantes | IT | `domain/risk/sizing.py` |
| Risque niveau stratégie (allocation) | A | crochet `extra_caps` existant, non utilisé à cette fin |
| Agrégation multi-stratégie | A | une seule stratégie active à la fois |
| Exécution idempotente | IT | `domain/execution/idempotency.py` |
| Machine d'états des commandes, UNKNOWN jamais rejoué | IT | `domain/execution/state.py` |
| Résolution d'UNKNOWN par la trace | IT | `domain/execution/resolution.py` |
| Refus d'un OPEN sans décision de risque | IT | `domain/execution/validation.py` l. 225–264 |
| Ordres MARKET/LIMIT/MODIFY/CLOSE/PARTIAL_CLOSE/CANCEL | NV | cœur + agent 1.15 (ADR 0023, 0029) ; jamais chez un courtier |
| Envoi réel d'un ordre de bout en bout | NV | aucun ordre jamais envoyé (HANDOFF) |
| Position Manager (BE +1 R, fin de séance, ordres périmés) | IT / NV | `domain/positions/manager.py` ; valeurs posées par Claude, à relire |
| Account Guardian complet | IT / NV | `domain/guardian/`, `services/guardian.py` |
| HALT sans fermeture, sorties permises sous arrêt | IT | ADR 0033, `validation.py` |
| Fermer toutes les positions (geste explicite) | NV | `domain/execution/close_all.py` |
| Réconciliation (positions, commandes) | IT / NV | `services/reconciliation.py`, `domain/positions/reconciliation.py` |
| Démarrage contrôlé (13 étapes) | IT | `services/startup.py` |
| Pilote automatique vers AUTONOMOUS | IT | `services/autopilot.py` (ADR 0043) — actif sur la démo |
| Échelle OFF→OBSERVE→CONFIRM→ARMED→AUTONOMOUS | **X** | `domain/autonomy/state.py` ; ADR 0044 : un seul mode + HALTED (accepté, non construit) |
| Plafond `maxMode` / `TRADING_MODE` | **X** / C | défaut `OBSERVE` dans le code, `AUTONOMOUS` sur la démo |
| Mode PAPER / état SIMULATED | O | retirés (ADR 0041) ; `wire.py` lit encore le rapport SIMULATED des agents < 1.15 |
| Agent MQL5, un seul `OrderSend` | IT (structure) / NV | `tools/mt5-execution-agent/TradingOsAgent.mq5` l. 1566 ; tests d'architecture |
| Mode compilé de l'agent vs mode du cœur | C | source `OBSERVE`, build déployé `CONFIRM`, cœur `AUTONOMOUS` |
| Superviseur, incidents, battement | IT | `runtime/supervisor.py`, `services/…` ; santé lue |
| Constat « aucun agent relié » | **A** | santé `ok`, `findings: []` avec `agentsConnected: 0` (2026-11-25) |
| « Pourquoi pas de trade ? » | IT | `domain/autonomy/why.py` |
| Journal (événements, corrélation par intent) | IT / P | table `events` + `correlation_id` ; étapes intermédiaires non gardées ; pas de `deployment_id` |
| Lanceur, doctor, déploiement de l'EA | IT / NV | `launcher/` ; `mt5 start` réel jamais joué |
| Plusieurs comptes simultanés | A (voulu) | ADR 0021 : un seul compte connecté |
| Plusieurs instruments | **X** / C | S01 supporte des échelles par symbole ; ADR 0045 : XAUUSD seul, purge non faite (EURUSD dans ~100 fichiers de tests) |

## Strategy Platform

| Capacité | État | Preuve / remarque |
|---|---|---|
| Stratégie S01 | IT / NV | `domain/strategy/s01/` ; aucune proposition exécutée sur la démo |
| Stratégie S02 | IN | `domain/strategy/s02/` (variante de S01), `STRATEGY_S02=off` |
| Strategy API générique, événementielle, versionnée | DA | `Variant` paramètre S01 seulement |
| StrategyContext contrôlé | DA | la stratégie reçoit des entrées câblées par `StrategyService` |
| Événements d'ordre/position vers la stratégie | DA | — |
| Adaptateurs (Python natif, MQL5, Pine) | DA | — |
| Runtime de stratégie isolé | DA | stratégies dans le processus du cœur |
| États d'une instance (CREATED…RECOVERING) | DA | — |
| Battement par stratégie, silencieuse vs bloquée | P | `StrategyService.readiness` : « silencieuse depuis N s sur un marché ouvert » |
| Snapshot/restore d'état de stratégie | A | S01 est sans état (recalcule sur l'historique) |

## Research Studio

| Capacité | État | Preuve / remarque |
|---|---|---|
| Bibliothèque / registre de stratégies | DA | — |
| Versions immuables (hachage code + config) | DA | `STRATEGY_VERSION = "1"` constant |
| Import (fichier, ZIP, GitHub) | DA | — |
| Inspection (fonctionnelle, technique, quantitative) | DA | — |
| Inspection assistée par IA | DA / **C** | ADR 0005 interdit toute proposition par l'IA |
| Rejeu sans lookahead (HTF clos) | IT | `domain/validation/replay.py` |
| Simulation d'exécution pessimiste | P | `simulate.py` : un trade à la fois ; spread constant ; pas de swap, latence, rejets, fills partiels, gaps |
| Backtest générique (toute stratégie) | DA | `replay()` appelle `evaluate_setup` de S01 |
| Equity en devise, sizing, risque compte en backtest | DA | résultats en R seulement |
| Reproductibilité (empreinte, registre des regards) | P | empreinte de config + `exports/validation/ledger.jsonl` ; pas de hachage de données ni de version du moteur |
| Métriques de performance | P | `metrics.py` : WR, espérance, PF, DD, série — en R ; pas de Sharpe/Sortino/Calmar, frais, durée, MAE/MFE |
| Découpes par session/heure/jour | P | `breakdown`, `by_window`, `by_hour_utc`, `by_weekday` |
| Graphiques (16 de la mission), Trade Explorer | DA | aucune bibliothèque de graphiques au cockpit |
| Monte Carlo | IT (périmètre ADR 0026) | `montecarlo.py` : journées tirées avec remise, graine fixe |
| Walk-forward | P (voulu) | contrôle de stabilité d'une config fixe ; aucun réglage par fenêtre (ADR 0026) |
| OOS verrouillé | A | registre des regards seulement |
| Sensibilité des paramètres, stress tests | DA / **C** | balayage de paramètres interdit (ADR 0002/0026) |
| Comparaison d'expériences / de versions | DA / **C** | interdit (ADR 0026 : « aucune fonction qui compare ») |
| Optimisation (grille, aléatoire, bayésienne, multi-objectif) | DA / **C** | interdit (ADR 0002, `AGENTS.md`) |
| Banc lancé sur de vraies bougies | A | jamais fait (HANDOFF) |
| Gestion de jeux de données (manifeste, qualité, version) | DA | CLI `export-history` / `import-candles` seulement |
| Tables `backtest_*` / `holdout_*` de l'ancienne ère | O | présentes dans la vraie base ; le script `migrations/manual/drop_legacy_tables.sql` ne couvre que `envelopes`, `legacy_execution_commands`, `account_settings`, pas ces tables-là |

## Déploiement, multi-stratégie, cockpit, qualité

| Capacité | État | Preuve / remarque |
|---|---|---|
| Deployment Manager (versions, environnements, allocations) | DA | — |
| Environnements Backtest / Paper / Demo / Live | DA / C | PAPER retiré (ADR 0041) ; un seul mode (ADR 0044) |
| Multi-stratégie simultanée | DA | S01 et S02 peuvent tourner ensemble mais sans allocation ni attribution par déploiement |
| Cockpit d'exploitation (7 écrans) | IT | `app/(cockpit)/` ; vitest (20 fichiers) |
| Research Studio, Strategy Management, Data Center (UI) | DA | — |
| Types d'API générés depuis l'OpenAPI | IT | `gen-types --check` |
| Tests d'architecture (invariants) | IT | 98 tests, `tests/architecture/` |
| Tests de sécurité (code importé) | DA | — |
| Tests end-to-end (scénarios A–G) | DA | — |
| Migrations versionnées, additives, sauvegarde avant | IT | `infrastructure/database/migrate.py`, lanceur |
| Sauvegarde planifiée de la base | A | perte du 05 au 21/11 |
| Serveur MCP en lecture | IT | `trading_os/mcp/`, invariant testé |
