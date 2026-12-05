# 10 — Plan de migration v2

> **Le tableau des lots est remplacé le 2026-11-26 par `21_IMPLEMENTATION_MASTER_PLAN.md`** (lots C5 à U1, dépendances, chemin critique,
> critères d'acceptation) ; le classement de l'existant et l'ordre de bascule sont dans `20_MIGRATION_AND_COMPATIBILITY_PLAN.md`. Les
> règles transverses ci-dessous restent valables (21 §1 les reprend). Le tableau est gardé comme histoire.

Date : 2026-11-26. **Remplace `03_MIGRATION_PLAN.md`** (lots L0–L19). Le découpage suit les phases A à J de la directive, adapté aux
dépendances réelles. Chaque lot est développé dans le worktree `trading-operating-system-platform`, sur la branche `feat/strategy-platform`.
Il donne lieu à un **commit local** quand ses tests sont verts. Rien n'est poussé sans accord.

## Règles transverses
- **Garder vert l'existant.** La suite actuelle reste verte à chaque lot, ou un test qui échoue est corrigé ou retiré **avec sa raison**
  dans le commit.
- **Frontière unique avec Nautilus.** Seuls `trading_os/platform/engine/`, les stratégies et leurs tests importent `nautilus_trader`. Un test
  d'architecture le vérifie.
- **Version épinglée exactement** (`2.0.0rc9`). Une montée de version est un lot à part, avec le test de contrat.
- **Aucun ordre** pendant la transformation, sauf autorisation spécifique. On avance en simulation, puis en démo. L'application en marche
  (dossier principal, `main`) n'est pas touchée.
- **Validation humaine seulement pour** :
  - une migration destructive de la vraie base ;
  - la suppression de données irremplaçables ;
  - une publication, un `push` ;
  - un déploiement réel ;
  - une autorisation financière ;
  - un changement d'une limite de risque en exploitation ;
  - le premier redémarrage du cœur sur la nouvelle branche.

## Lots

| Lot | Phase | Contenu | Dépend de | État au 2026-11-26 |
|---|---|---|---|---|
| A1 | A | Revue de l'audit et des ADR (08) | — | **fait** |
| B1 | B | Recherche open source, licences, registre (`docs/opensource/`) | — | **fait** |
| B2 | B | Essais NautilusTrader v1 et v2 sur ce poste (`python/spikes/`) | — | **fait** |
| C1 | C | ADR 0046 à 0050, bandeaux sur les ADR remplacés, réécriture de `CLAUDE.md` et `AGENTS.md` | A1, B1 | **fait** |
| C2 | C | Frontière moteur `platform/engine/` : conversion instrument ↔ `Cfd`, porte de risque et de dimensionnement, constructeur de backtest et manifeste de reproductibilité ; tests | B2 | **fait (premier incrément)** |
| C3 | C | `TradingOsStrategy` (SDK) : `enter()`, manifeste, configuration figée et empreinte ; test d'architecture « seul `engine/` importe Nautilus » | C2 | **fait (premier incrément)** |
| C4 | C | Migration additive `0007` : schéma `research`, tables du §10 de 09, rôles ; tests sur base jetable | C1 | **fait le 2026-11-26** : écrite et testée sur une base jetable (89 tests) ; **pas appliquée à la vraie base** (accord d'Exhorte, lot I2). Tables des agents reportées au lot F3 (`0008`) |
| D1 | D | Registre et versions immuables (service + API), statuts, empreintes | C3, C4 | à faire |
| D2 | D | Import (ZIP, fichiers, Git), licence, dépendances verrouillées, analyse statique | D1 | à faire |
| D3 | D | Inspecteur (AST, carte des règles, compatibilité) | D2 | à faire |
| D4 | D | S01 et S02 portées sur `TradingOsStrategy`, test de parité contre `evaluate_setup` | C3 | à faire |
| E1 | E | Centre de données : import MT5 (ticks et barres) vers le catalogue, manifeste, contrôles qualité | C2 | **en partie fait le 2026-12-04** : synthétique, CSV, Parquet, qualité, catalogue, API (21 E1) ; l'import MT5 attend MetaTrader ouvert |
| E2 | E | Backtests en service (API, file d'attente, résultats dans `research`), coûts (commission mesurée, swap CFD, glissement, latence) | C2, C4, E1 | à faire |
| E3 | E | Analytique, explorateur de trades, comparaisons ; test de parité avec le banc ADR 0026, puis retrait du banc | E2, D4 | à faire |
| F1 | F | Partitions, registre `final_test_access`, protocole d'expérience | C4, E2 | à faire |
| F2 | F | Optuna (stockage PostgreSQL), walk-forward, Monte Carlo, stress, sensibilité, Sharpe dégonflé | F1 | à faire |
| F3 | F | Centre des agents : registre, outils à capacités, journal `agent_action` ; aucune capacité financière | F1, D1 | à faire (relire d'abord la documentation du SDK d'agents) |
| G1 | G | Hôtes de runtime (processus, conteneur), superviseur des stratégies | D1, C3 | à faire |
| G2 | G | `TradingOsExecutionClient` (Nautilus → API du cœur), `DataClient` (cotations du cœur) ; décisions du cœur qui font foi | G1 | à faire |
| G3 | G | Déploiements (environnements, autorisations, allocation par stratégie, conflits), multi-stratégies | G2 | à faire |
| G4 | G | Gestionnaire MT5 propriétaire du cycle de vie du terminal ; un worker de lecture ne lance plus jamais `terminal64.exe` (défaut R16) | — | à faire |
| H1–H6 | H | Cockpit : navigation, Research Studio, Strategy Management, Trading Center, Risk, Data Center, Agents, System | API correspondantes | **H0 (socle) fait le 2026-12-05** ; H1–H6 à faire |
| I1 | I | Scénario d'acceptation de bout en bout (§21 de la directive) en tests automatisés, en simulation | D–G | à faire |
| I2 | I | **Premier redémarrage du cœur** sur la branche, puis paper et démo | I1 | **accord d'Exhorte requis** |
| J1 | J | Runbooks, observabilité, nettoyage de l'ancien système (suppressions du §11.3 de 09), rapport final | I | suppressions destructives sur accord |

## Risques de migration
| Risque | Parade |
|---|---|
| Nautilus change son API avant la 2.0 finale | Épinglage exact, frontière unique, test de contrat (essai devenu test), montée de version en lot séparé |
| Divergence de résultats entre l'ancien banc et Nautilus | Test de parité (E3) avant de retirer le banc ; écarts expliqués, pas masqués |
| Une stratégie contourne `enter()` | Inspecteur (signalement) + décision du cœur qui fait foi en live + conteneur pour le code importé |
| Sur-ajustement par la nouvelle liberté d'optimisation | Partition finale verrouillée et comptée, nombre d'essais dans chaque rapport (ADR 0047) |
| L'application en marche est perturbée | Worktree séparé ; aucune modification de `main` ni de la vraie base avant I2 |
| Données réelles absentes | E1 dépend d'un MetaTrader ouvert ; jusque-là, essais sur données synthétiques **dites synthétiques** |
