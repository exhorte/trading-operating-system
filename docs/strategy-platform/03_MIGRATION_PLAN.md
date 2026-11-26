# 03 — Plan de migration

> **Remplacé le 2026-11-26 par `10_MIGRATION_PLAN_V2.md`** (lots par phase A à J).

> Phase 0, 2026-11-25 (origin: ai, verified: false). Plan **proposé** ; il démarre après les décisions bloquantes de [07](07_DECISIONS_REQUIRED.md) (D1 à D7).

## 1. Règles transverses (valent pour chaque lot)

1. **Un ADR avant le code** (règle du dépôt) ; **tests d'abord** (rouges, puis verts) ; gates vertes à la fin de chaque lot :
   pytest complet, ruff, ruff format, mypy strict, `gen-types --check`, vitest, tsc, eslint, `next build` (`context/governance/quality_gates.md`).
2. **Développement dans un worktree séparé** (D15), sur une branche `feat/strategy-platform` : l'application qui tourne depuis le dossier actuel
   n'est jamais touchée. Rien n'est fusionné dans `main` ni redémarré sans l'accord d'Exhorte.
3. **Une version fonctionnelle à chaque lot** : chaque lot laisse le système live identique en comportement tant que le lot L13 n'est pas atteint.
4. **Jamais deux moteurs concurrents sans raison écrite** : le banc ADR 0026 devient un type d'expérience du nouveau moteur dans le même lot (L8),
   il ne coexiste pas avec lui.
5. **Migrations** : additives, rejouées d'abord sur une base jetable puis sur une **copie restaurée** de la vraie base ; jamais appliquées à la
   vraie base sans sauvegarde (`pg_dump -Fc`) et sans accord.
6. **Aucun garde-fou touché** : limites de risque, agent MQL5 (un seul `OrderSend`), plafonds ; aucun ordre, aucune activation de mode par ce programme.
7. Fin de chaque lot : `state.md` (instantané), `session-log.md` (une entrée), HANDOFF du vault, note de session.

## 2. Vue d'ensemble

| Lot | Objet | Dépend de | Touche au live ? |
|---|---|---|---|
| L0 | Gate de la Phase 0 (ces documents) et décisions D1–D7 | — | non |
| L1 | ADR directeur + amendements (0001, 0002, 0005, 0026 ; environnements ; bac à sable) ; `CLAUDE.md`/`AGENTS.md` réécrits | L0 | non |
| L2 | Worktree, branche, **ligne de base** : suites complètes rejouées, temps mesurés | L1 | non |
| L3 | Strategy API v1 (`tradingos_sdk`) + validation des intentions + tests de contrat | L2 | non |
| L4 | Adaptateur S01/S02 sur la Strategy API + non-régression bit à bit | L3 | non |
| L5 | Registre, versions immuables, cycle de vie, schéma `research` (migration 0007) | L3 | non (base jetable) |
| L6 | Data Management : jeux de données Parquet, manifeste, qualité, import MT5/CSV | L5, D9 | lecture MT5 seulement |
| L7 | Moteur de backtest v1 : événementiel, `SimulatedBroker`, même risque et sizing, equity en devise ; le banc ADR 0026 y est replié | L4, L6 | non |
| L8 | Analytique : spécification des métriques, API, Trade Explorer (API) | L7 | non |
| L9 | Runtime isolé : `ContainerHost`, suite de tests de sécurité (code hostile) | L3, D7 | non |
| L10 | Importer + Inspector : extraction sûre, licence, dépendances, AST, rapport, approbation | L5, L9 | non |
| L11 | Robustness Lab : OOS verrouillé, walk-forward, Monte Carlo étendu, sensibilité, stress, rapport de validation | L7, L8 | non |
| L12 | Refonte ADR 0044 (un seul mode) si non faite avant | L2 | **oui** (redémarrage du cœur, accord) |
| L13 | Hôte live : `StrategyService` passe par la Strategy API ; S01 tourne par `InProcessHost` ; parité live/backtest | L4, L12 | **oui** (accord) |
| L14 | Deployment Manager, allocations (plafonds de stratégie), environnement `SANDBOX` | L5, L13 | **oui** (accord) |
| L15 | Multi-stratégie : simulation → sandbox → démo | L14 | **oui** (accord par étape) |
| L16 | Optimisation et suivi d'expériences (grille, aléatoire ; bayésien après D13) | L7, L11, D1 | non |
| L17 | Cockpit : consolidation de la navigation et Command Center (les écrans sont livrés au fil des lots) | L6… | non |
| L18 | Observabilité de bout en bout + scénarios A à G automatisés | L14 | non |
| L19 | Documentation, runbooks, rapport final des fonctionnalités réellement opérationnelles | tout | non |

Les écrans du cockpit suivent leur moteur : Data Center avec L6, Library/Import/Inspector avec L5 et L10, Backtesting/Results avec L7–L8,
Robustness avec L11, Deployments/Active Strategies avec L14. La bibliothèque de graphiques (D10) entre avec L8.

## 3. Lots en détail

### L1 — ADR directeur
- **Objectif** : rendre la mission légale dans le dépôt. **Périmètre** : ADR 0046 (plateforme de stratégies : principes, frontières, ce qui ne change
  pas), 0047 (recherche encadrée : amende 0002 et 0026 ; IA de recherche : amende 0005 ; stratégie importée approuvée = stratégie de l'utilisateur :
  amende 0001/0015), 0048 (environnements de déploiement vs mode unique : amende 0041/0044), 0049 (bac à sable). Les ADR historiques ne sont pas réécrits.
- **Fichiers** : `context/adr/0046…0049`, `context/adr/README.md`, `.claude/CLAUDE.md`, `AGENTS.md`, `context/project/charter.md`.
- **Acceptation** : chaque ADR cite les décisions D d'Exhorte mot pour mot. **Risque** : écrire un ADR qui va au-delà de la décision prise.

### L2 — Ligne de base
- Worktree `..\trading-operating-system-platform` (branche `feat/strategy-platform` depuis `main`), venv propre, base de test jetable.
- Rejouer pytest complet, vitest, tsc, eslint, `next build` ; noter les durées (servira à juger l'effet des backtests sur le poste).
- **Acceptation** : tout vert, ou les échecs existants listés avant tout nouveau code.

### L3 — Strategy API v1
- **Fichiers** : `python/tradingos_sdk/` (types, `Strategy`, `StrategyContext`, intentions, manifeste), `trading_os/platform/intents.py` (validation
  hôte), `tests/unit/platform/`, `tests/architecture/test_platform_invariants.py`.
- **Tests** : version d'API incompatible, paramètres invalides, intention mal formée, NaN/inf, prix hors `tick_size`, stop du mauvais côté,
  symbole non autorisé, données manquantes, doublon (clé d'idempotence), événements désordonnés, arrêt/reprise (`snapshot_state`/`restore_state`).
- **Acceptation** : invariant « le SDK n'importe pas `trading_os` » testé et cassé exprès (mutation détectée).

### L4 — S01/S02 sur l'API
- Adaptateur qui appelle `evaluate_setup` **inchangé**. **Test clé** : sur une même série de bougies (fixtures existantes + un jeu réel XAUUSDm),
  l'adaptateur produit exactement les mêmes propositions et étapes de blocage que `StrategyService` aujourd'hui.
- **Risque** : écart subtil (bougie en formation, M15 « carte ») — la comparaison bit à bit le révèle.

### L5 — Registre
- Migration `0007_research_schema` (schéma `research`) ; machine d'états à table explicite ; hachage canonique d'un paquet ; magasin `var/strategies/`.
- **Tests** : immuabilité (même contenu → même hachage ; un octet change → nouvelle version), transitions illégales refusées, `APPROVED` impossible
  sans geste enregistré, rejeu de la migration sur la copie restaurée de la vraie base.

### L6 — Données
- `research/datasets/` : import MT5 (réutilise `export-history`), CSV, Parquet ; manifeste ; rapport de qualité ; empreinte ; catalogue.
- **Tests** : trous, doublons, bougies incomplètes, fuseau, DST, fermetures, données d'un autre courtier signalées.
- **Risque** : dépendance nouvelle (pyarrow) sous Python 3.14 — vérifiée au début du lot (D9).

### L7 — Moteur de backtest
- `research/backtest/` : boucle d'événements, `SimulatedBroker` (règles de `simulate.py` + spread variable, swap, latence, rejets, fills partiels,
  gaps), compte simulé, **`domain/risk.decide()` réel**, `size_position` réel, `plan_position` réel, enregistrement d'expérience.
  `validate` (ADR 0026) devient un type d'expérience « configuration figée » sur ce moteur ; son registre de regards est conservé.
- **Tests** : lookahead (une bougie future modifiée ne change aucune décision passée), warm-up, frontières de bougie, ambiguïté intrabar,
  spread/glissement/frais, fills partiels, drawdown, sizing, reproductibilité (deux exécutions = même hachage de résultat).
- **Acceptation** : sur S01, le moteur retrouve les résultats du banc actuel quand ses modèles sont réglés comme le banc (spread constant, etc.).

### L8 — Analytique
- Spécification écrite des métriques (formules, unités, annualisation, sans-risque, traitement des jours sans trade) ; API ; Trade Explorer.
- **Tests** : chaque métrique sur des cas calculés à la main.

### L9 — Runtime isolé
- `platform/runtime/container.py` ; image de base ; protocole JSON lignes ; délais ; états ; battement.
- **Tests de sécurité** (stratégies hostiles écrites pour le test) : lecture d'un fichier hors du code, écriture, réseau, variables d'environnement,
  `subprocess`, fork bomb, mémoire, CPU, boucle infinie, sortie géante, tentative d'appeler l'API du cœur, intention sans stop, flot d'intentions.
- **Acceptation** : chaque attaque échoue **par la frontière** (pas par la politesse du code), le cœur reste sain.

### L10 — Importer et Inspector
- Extraction sûre ; licence ; dépendances contre liste autorisée ; AST ; rapport ; approbation ; import GitHub figé sur un commit (clone sans
  exécution, sans hooks).
- **Tests** : zip-slip, lien symbolique, bombe de décompression, dépôt avec hooks, licence absente/incompatible, imports interdits, rapport stable.

### L11 — Robustness Lab
- Partition OOS verrouillée et comptée ; walk-forward avec réglage (si D1) ; Monte Carlo (ruine, distribution du drawdown) ; sensibilité ; stress.
- **Acceptation** : le rapport liste critères satisfaits / non satisfaits, limites des données, et ne produit **aucun score global**.

### L12 — Un seul mode (ADR 0044)
- Plan de l'ADR 0044 tel qu'écrit. **Touche au live** : redémarrage du cœur à planifier avec Exhorte (hors fenêtres de S01).

### L13 — Hôte live
- `StrategyService` devient l'hôte live générique ; S01 passe par l'adaptateur L4 dans `InProcessHost` ; le chemin Intent → Risk → Execution est inchangé.
- **Acceptation** : test de parité (même flux → mêmes intentions en live simulé et en backtest) ; sur la démo, S01 évalue comme avant
  (comparer `strategy_evaluations` avant/après sur une séance). **Accord** avant le redémarrage.

### L14 à L19
- **L14** : déploiements immuables, allocations comme `extra_caps`, `SANDBOX` (broker simulé sur flux live) ; aucun déploiement n'active une
  permission MT5 ; approbation humaine requise. **L15** : multi-stratégie, coexistence, attribution, d'abord simulée. **L16** : optimisation
  bornée, chaque essai est une expérience, jamais d'effet sur un déploiement. **L17** : navigation et Command Center. **L18** : chaîne de
  corrélation, constats de santé (agent absent, instance bloquée), scénarios A–G automatisés (import → … → journal, en `SANDBOX`).
  **L19** : documentation (spécifications nommées par la mission), runbooks, rapport final classé « implémenté et testé / non validé en réel /
  partiel / absent / décision humaine ».

## 4. Risques de migration

| Risque | Effet | Parade |
|---|---|---|
| Régression silencieuse de S01 en passant par l'adaptateur | la démo trade autrement | non-régression bit à bit (L4), comparaison sur une séance (L13) |
| Backtests qui saturent le poste | calage MT5, `scheduler_stalled` (déjà vu) | file de travaux à priorité basse, plafond CPU des conteneurs, pas de backtest lourd pendant les fenêtres de S01 |
| Conflit avec ADR 0044/0045 sur les mêmes fichiers | double travail, conflits de fusion | ordre fixé par D6 ; L12 avant L13 |
| Docker Desktop indisponible | runtimes de stratégies importées à l'arrêt | échec fermé : entrées bloquées, positions protégées (stops + Position Manager), constat de santé |
| Collision avec les tables héritées `backtest_*` | migration en échec ou données mélangées | schéma `research` séparé |
| Dépendances sous Python 3.14 | lot bloqué | vérification en tête de L6 et L16 ; alternatives écrites |
| Fusion dans `main` pendant que l'application tourne | code changé au redémarrage suivant | worktree ; fusion et redémarrage = gestes d'Exhorte |
