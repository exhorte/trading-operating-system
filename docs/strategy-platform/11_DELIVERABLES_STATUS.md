# 11 — État des livrables (directive §22)

Mis à jour le 2026-11-26. Chaque livrable reçoit un des quatre niveaux exigés par la directive :
- **IT** : implémenté et testé ;
- **INV** : implémenté mais non validé ;
- **PI** : partiellement implémenté ;
- **NI** : non implémenté.

Le lot qui doit le faire avancer renvoie à `10_MIGRATION_PLAN_V2.md`.

| Livrable | Niveau | Ce qui existe / ce qui manque | Lot |
|---|---|---|---|
| Nouvelle architecture | IT (document) | `09_TARGET_ARCHITECTURE_V2.md` | — |
| ADR actualisés | IT (document) | 0046 à 0050 ; bandeaux sur 0001, 0002, 0005, 0026, 0036, 0037, 0041, 0044, 0045 ; index | — |
| Open Source Ecosystem Research | IT (document) | `docs/opensource/OPEN_SOURCE_ECOSYSTEM_RESEARCH.md`, essais mesurés | — |
| Dependency Register | IT (document) | `docs/opensource/DEPENDENCY_REGISTER.md` (versions et commits) | — |
| License Compliance Report | IT (document) | `docs/opensource/LICENSE_COMPLIANCE.md` | — |
| Strategy API | **PI** | `TradingOsStrategy` : `enter()`, dimensionnement et risque imposés, journal des décisions, défauts des rappels enregistrés ; testé en backtest. Manquent : manifeste de stratégie, schéma de paramètres, état sauvegardé | C3, D1 |
| Strategy Registry, Versioning | NI | — | D1 |
| Strategy Importer | NI | — | D2 |
| Strategy Inspector | NI | — | D3 |
| Strategy Runtime | NI | Le runtime de backtest existe (Nautilus) ; pas d'hôte live ni de superviseur | G1 |
| Strategy Adapters | NI | Jesse, Backtrader, Freqtrade : à la demande | après D2 |
| Data Center | NI | Sources identifiées (MT5, CSV, Parquet), catalogue retenu | E1 |
| Backtesting Engine | **PI** | `run_backtest` : cotations bid/ask, ordres bracket, glissement à graine fixe, manifeste de reproductibilité, risque Trading OS appliqué ; testé (contrat). Manquent : commission par lot, swap, latence, barres seules, file d'exécution en service | C2, E2 |
| Performance Analytics | **PI** | Statistiques de l'analyseur Nautilus récupérées dans le rapport ; pas d'écran ni de statistiques de robustesse | E3 |
| Trade Explorer | NI | — | E3, H |
| Robustness Lab | NI | Le Monte Carlo par blocs existant (ADR 0026) sera réutilisé | F2 |
| Optimization Engine | NI | Optuna installé et épinglé, pas encore branché | F2 |
| Experiment Tracking | NI | Conçu (schéma `research`) | C4, F1 |
| Deployment Manager | NI | Conçu (ADR 0049) | G3 |
| Risk Integration | **PI** | Porte de risque `LocalRiskGate` = Risk Engine et dimensionnement existants, allocation par stratégie ; testée en unitaire et dans le moteur. Manquent : décision du cœur en live, agrégation de portefeuille | C2, G2, G3 |
| Portfolio Management, Multi-strategy | NI | — | G3 |
| AI Agent Architecture | NI (conçue) | ADR 0048 ; registre et capacités au lot F3 | F3 |
| Nouveau Cockpit | NI | Bibliothèques choisies (lightweight-charts, ECharts) | H |
| Database Schema, Migrations | NI (conçus) | `09` §10 ; migration `0007` à écrire | C4 |
| Tests | **PI** | 20 tests nouveaux (unitaires, architecture, contrat moteur), verts ; la suite existante est relancée à chaque lot | chaque lot |
| Documentation | **PI** | Phase 0 (00–07), 08 à 11, `docs/opensource/`, `CLAUDE.md` et `AGENTS.md` réécrits ; charte avec bandeau (réécriture au lot J1) | J1 |
| Operational Runbooks | NI | — | J1 |
| Project State | **PI** | `session-log.md` à jour ; `state.md` sera réécrit quand la plateforme aura un premier écran | J1 |
