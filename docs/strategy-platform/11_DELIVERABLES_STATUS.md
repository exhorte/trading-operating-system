# 11 — État des livrables (directive §22)

Mis à jour le 2026-11-26 (fin de journée, après la conception intégrale). Chaque livrable reçoit un des quatre niveaux exigés par la
directive :
- **IT** : implémenté et testé ;
- **INV** : implémenté mais non validé ;
- **PI** : partiellement implémenté ;
- **NI** : non implémenté.

Pour un document, « IT (document) » veut dire écrit et relu, pas construit. Le lot qui fait avancer un livrable renvoie à
`21_IMPLEMENTATION_MASTER_PLAN.md` (qui remplace le tableau des lots de 10).

## Conception (mission « Conception intégrale », 2026-11-26)

| Livrable | Niveau | Document |
|---|---|---|
| État de référence | IT (document) | `12_ARCHITECTURE_REDESIGN_BASELINE.md` |
| Architecture cible complète | IT (document) | `13_COMPLETE_TARGET_ARCHITECTURE.md` (complète 09) |
| Arborescence cible | IT (document) | `14_TARGET_REPOSITORY_STRUCTURE.md` |
| Contrats et interfaces (ports, SDK, protocole des hôtes, travaux, API, événements, erreurs) | IT (document) | `15_MODULE_CONTRACTS_AND_INTERFACES.md` |
| Modèle de données et migrations `0008`–`0012` | IT (document) | `16_DATA_MODEL_AND_DATABASE_DESIGN.md` |
| Parcours de bout en bout (flux 1 à 8, arrêt, reprise) | IT (document) | `17_END_TO_END_WORKFLOWS.md` |
| Architecture du cockpit (17 écrans) | IT (document) | `18_COCKPIT_PRODUCT_ARCHITECTURE.md` |
| Sécurité et gouvernance | IT (document) | `19_SECURITY_AND_GOVERNANCE_ARCHITECTURE.md` |
| Migration et compatibilité (REUSE / REFACTOR / REPLACE / RETIRE, parités) | IT (document) | `20_MIGRATION_AND_COMPATIBILITY_PLAN.md` |
| Plan maître (lots, chemin critique, gates) | IT (document) | `21_IMPLEMENTATION_MASTER_PLAN.md` |
| ADR | IT (document) | 0046 à 0050 ; **0051** (architecture, processus), **0052** (capacités, geste renforcé — mécanisme réservé à Exhorte), **0053** (chaîne d'ordre, portefeuille) |

## Plateforme

| Livrable | Niveau | Ce qui existe / ce qui manque | Lot |
|---|---|---|---|
| Open Source Ecosystem Research, Dependency Register, License Compliance | IT (document) | `docs/opensource/` (registre et décisions complétés le 2026-11-26) | — |
| Socle (file de travaux, artefacts, `serve` sans migration) | **IT** (2026-11-28) | `serve` refuse une migration en attente ; `db migrate` exige `--backup` (archive contrôlée) ou une raison écrite ; file `research.job` (bail, idempotence, tentatives bornées, `SKIP LOCKED`, `NOTIFY`) et `python -m trading_os worker` (rôle `tradingos_research`, priorité basse, fenêtres de calme) ; `ArtifactStore` (empreinte, écrit une fois, liens et jonctions refusés) ; `shared/hashing.py` ; identifiants ULID ; tests d'architecture (noyau indépendant, aucun cycle nouveau). Le seul type de travail déclaré est `system.noop` : les autres viennent avec leurs lots. Le cœur n'écoute pas encore `NOTIFY` (E2) | C5 |
| Gouvernance (principaux, capacités, geste renforcé) | NI | conçue (19, ADR 0052) | C6 |
| Strategy API (SDK) | **PI** | `TradingOsStrategy.enter()`, dimensionnement imposé, décisions et défauts enregistrés ; testé en backtest. Manquent : manifeste `strategy.toml`, paramètres typés, sorties, état, vue du compte | C3-b |
| Risk Integration | **PI** | `LocalRiskGate` : verrous, allocation, dimensionnement. **Manque la décision complète du noyau** (12 E2) ; décision du cœur en live ; portefeuille | C7, G2, G3 |
| Strategy Registry, Versioning | NI (schéma IT) | tables `0007` testées ; aucun service | D1 |
| Strategy Importer | NI | conçu (15 §1.3, 17 §2) | D2 |
| Strategy Inspector | NI | conçu | D3 |
| S01 / S02 sur le SDK | NI | conçu, parités P2/P3 (20 §5) | D4 |
| Strategy Adapters | NI | Jesse, puis Backtrader, Freqtrade, à la demande | D5 |
| Data Center | NI | conçu (15 §1.5, §6.3) | E1 |
| Backtesting Engine | **PI** | `run_backtest` : bid/ask, bracket, glissement à graine, manifeste, risque partiel ; testé (contrat). Manquent : commission par lot, swap, latence, barres, exécuteur séparé, service | E2 |
| Performance Analytics, Trade Explorer | **PI** / NI | statistiques de l'analyseur Nautilus dans le rapport ; formules définies (15 §1.7) | E3 |
| Experiment Tracking | **PI** (schéma IT) | tables et partition finale verrouillée en base ; aucun service | F1 |
| Optimization Engine, Robustness Lab | NI | Optuna installé ; Monte Carlo du banc à reprendre | F2 |
| AI Agent Architecture | NI (conçue) | ADR 0048, 0052 ; 15 §1.13, 16 §4.2, 19 §5 | F3 |
| Strategy Runtime | NI | conçu (protocole des hôtes, 15 §4) | G1, G2 |
| Deployment Manager | NI (schéma IT) | tables et verrous `0007` ; aucun service | G3 |
| Portfolio Management, Multi-strategy | NI | conçu (ADR 0053, `domain/portfolio`) | G3 |
| Gestionnaire de terminaux MT5 (R16) | NI | conçu (13 A10) | G4 |
| Un seul mode (ADR 0044) | NI | accepté, à construire | K1 |
| Nouveau Cockpit | NI | conçu (18) ; bibliothèques choisies | H0–H6 |
| Database Schema, Migrations | **IT (schéma `research`, `0008` partie 1) / non appliquées** | `0007` et `0008` partie 1 (travaux, historique des jeux, conclusions, schéma `optuna`, statuts resserrés, `events` et `command_transitions` en ajout seul) testées sur base jetable ; `0009` (gouvernance, C6), `0010`–`0012` conçues | C6, F3, G2, J1, I2 |
| Tests | **PI** | 20 tests de plateforme + 89 de `0007`, verts le 2026-11-26 ; suite complète 4 000 passés (même jour) | chaque lot |
| Documentation | **PI** | conception complète (12–21) ; charte et `context/README.md` avec bandeau, réécriture au lot J1 | J1 |
| Operational Runbooks | NI | — | J1 |
| Project State | **PI** | `session-log.md` à jour ; `state.md` porte une note vers 12 et 21 | J1 |
