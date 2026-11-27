# 20 — Plan de migration et de compatibilité

Date : 2026-11-26. Statut : **référence du classement de l'existant et de l'ordre de bascule** (phase 8). Les lots cités sont définis en
21. Remplace les §11.1 à §11.3 de 09 pour le classement (les réponses de 09 restent vraies, ce document les précise par composant).

---

## 1. Principes

1. **Construire à côté, brancher par étapes** (motif de l'étrangleur) : la plateforme grandit dans la branche sans changer le comportement
   du noyau, puis prend le relais d'une fonction à la fois, derrière un test de parité.
2. **Jamais deux pilotes sur un compte.** Pendant la bascule, l'ancien chemin de S01 (`services/strategy.py`) et un déploiement de S01 ne
   tournent jamais en même temps sur le même compte : exclusion vérifiée par le code (§3, étape M4).
3. **Parité avant retrait.** Rien n'est retiré tant que son remplaçant n'a pas montré qu'il retrouve ses résultats sur les mêmes entrées,
   écarts expliqués.
4. **Données : rien n'est perdu.** Migrations additives ; suppression seulement après sauvegarde vérifiée et accord d'Exhorte ; règles de
   risque inchangées.
5. **`main` et la vraie base ne bougent pas** avant le lot I2 (accord d'Exhorte) ; la fusion de la branche est le geste d'Exhorte.
6. **Une abstraction ancienne qui complique la plateforme se retire** (échelle des modes, banc figé) ; un code ancien qui marche et protège
   l'argent se garde tel quel.

---

## 2. Classement de l'existant

**REUSE** : gardé tel quel (au plus, des ajouts). **REFACTOR** : logique gardée, implémentation changée. **REPLACE** : remplacé par une
autre solution. **RETIRE** : retiré après migration et validation.

| Composant | Où | Classe | Ce qui change | Lot | Condition de passage |
|---|---|---|---|---|---|
| Risk Engine (portes, grille, budgets, verrous, N8, kill switch) | `domain/risk/`, `services/risk.py` | **REUSE** | ajouts : `deployment_id` dans l'intention, `binding`, porte du portefeuille dans le minimum, décision consommée | G2, G3 | tests existants verts ; aucune valeur de règle changée |
| Money management (dimensionnement, allocation) | `domain/risk/sizing.py`, `evaluate.py`, `dynamic_risk.py` | **REUSE** | `risk_fraction` (réduit seulement) ; allocation de stratégie par `extra_caps` (existant) | C7, G3 | idem |
| Porte de risque de la plateforme | `platform/engine/risk_gate.py` | **REFACTOR** | devient un adaptateur de `domain/risk/decision.decide` sur un contexte simulé (E2 de 12) | C7 | parité porte ↔ `RiskService.review` sur 200 entrées fabriquées |
| Account Guardian | `domain/guardian/`, `services/guardian.py` | **REUSE** | connaît la propriété des positions par déploiement (alerte, pas de changement d'action) | G3 | tests existants |
| Position Manager | `domain/positions/manager.py`, `services/position_manager.py` | **REUSE** | gère aussi les positions des déploiements (le plan de sortie vient du déploiement) ; ne dépend pas de l'hôte | G3 | une position d'un déploiement est gérée hôte arrêté |
| Execution Engine | `domain/execution/`, `services/execution.py`, `senders.py` | **REUSE** + extension | `deployment_id`, décision non consommée ; disparition de `AutonomyMode` dans la commande (ADR 0044) | K1, G2 | tests existants + nouveaux invariants |
| Agent MQL5 1.15 et protocole v1 | `tools/mt5-execution-agent/`, `infrastructure/mt5/ea_link.py`, `wire.py` | **REUSE** | aucun changement de protocole ; la plateforme passe par le cœur | — | — |
| Workers de lecture MT5 | `infrastructure/mt5/worker.py`, `transport.py`, `client.py` | **REFACTOR** | règle A10 (jamais parent de `terminal64.exe`), `copy_ticks_range` / `copy_rates_range` en liste blanche pour le Data Center, `login()` réservé à un geste humain (R26) | G4, E1 | test avec faux terminal |
| Gestionnaire de terminaux | — | **nouveau** (complète ADR 0037) | possède le cycle de vie du terminal, associe terminal ↔ compte | G4 | MetaTrader fermé ⇒ aucun lancement implicite |
| Réconciliation | `domain/positions/reconciliation.py`, `domain/execution/resolution.py`, `services/reconciliation.py` | **REUSE** | rapporte le déploiement propriétaire d'un écart | G3 | tests existants |
| Profils de compte | `domain/accounts/` | **REUSE** | rien | — | — |
| Règles des fournisseurs, politique effective (ADR 0036) | `domain/providers/`, `domain/risk/effective.py` | **REUSE** | la politique effective est montrée avant une autorisation `LIVE` | G3, H5 | — |
| Échelle d'autonomie (OFF → … → AUTONOMOUS), bail d'armement, plafond | `domain/autonomy/`, `services/autonomy.py`, `services/autopilot.py`, `readiness.py`, `promotion.py` | **REPLACE** | état du compte `AUTONOMOUS` / `HALTED` (ADR 0044) + déploiements (ADR 0049) ; la readiness devient les contrôles de démarrage d'un déploiement (17 §6) | K1 | tests réécrits verts ; cockpit sans échelle |
| Lanceur (plan, status, doctor, start, stop, adopt, MT5) | `launcher/` | **REUSE** + extension | démarre aussi les workers de recherche ; sauvegarde planifiée ; `doctor` vérifie Docker (partage de fichiers), migrations en attente, sauvegarde récente ; plus de `db migrate` implicite au démarrage | C5, J1 | tests du lanceur verts |
| Superviseur | `runtime/supervisor.py` | **REUSE** + extension | nouveaux constats (hôtes, travaux, autorisations, terminal orphelin, migrations) | G1, C5 | — |
| Ordonnanceur | `runtime/scheduler.py` | **REUSE** | tâches périodiques nouvelles (échéance des autorisations, expiration des baux) | C5, G3 | — |
| Cycle de vie du cœur | `runtime/engine.py` | **REFACTOR** | plus de migration au démarrage (13 A9) ; démarre le superviseur des hôtes | C5, G1 | `serve` refuse une migration en attente |
| Analyse de marché ICT/SMC | `domain/market/analysis/` | **REUSE** | utilisée par S01/S02 portées ; offerte aux stratégies maison | D4 | — |
| S01 et S02 | `domain/strategy/s01`, `s02`, `services/strategy.py` | **REFACTOR** puis **REPLACE** | portées en `python/strategies/` sur `TradingOsStrategy`, en **réutilisant** `evaluate_setup` et `plan_position` ; l'exécution câblée de `services/strategy.py` est remplacée par des déploiements ; le code pur rejoint la stratégie au lot J1 | D4, G3, J1 | parité des setups ; ombre `PAPER` (§5) |
| Ancien moteur de validation (banc) | `domain/validation/`, `cli/validate.py` | **RETIRE** | remplacé par les runs Nautilus et le laboratoire ; son Monte Carlo par blocs est **repris** dans `platform/research/robustness/monte_carlo.py` | E3, F2 | parité banc ↔ Nautilus sur les mêmes bougies, écarts expliqués |
| Critères de passage (consultatifs) | `domain/autonomy/promotion.py` | **REPLACE** | règles de statut (17 §1.3) | F1, K1 | — |
| « Pourquoi pas de trade ? » | `domain/autonomy/why.py`, `services/why.py` | **REFACTOR** | par déploiement : raisons de l'hôte, du `DeploymentGate`, du risque | G3, H5 | — |
| Événements et journal | `shared/events/`, `domain/events.py`, `app/audit.py` | **REUSE** + extension | familles nouvelles (15 §7.2) ; `events` en ajout seul tenu par la base | C5 et suivants | test d'unicité étendu |
| Sécurité de l'API (jeton + `Origin`) | `api/security.py` | **REUSE** + extension | principaux et capacités, `SET LOCAL ROLE` | C6 | toute route déclare une capacité |
| Génération des types | `devtools/` | **REUSE** | — | — | — |
| Migrateur, pool, dépôts | `infrastructure/database/` | **REUSE** | dépôts des nouveaux contextes dans leurs paquets | — | — |
| Serveur MCP | `mcp/` | **REFACTOR** | au-dessus de l'API avec un jeton d'agent (12 E8) | F3 | aucun import de `services` ni de la base |
| Règles dans `shared/` | `shared/ea_readiness.py`, `agent_compat.py` | **REFACTOR** | déplacées dans `domain/` | J1 | — |
| `scripts/start.ps1` | `scripts/` | **RETIRE** | quand `mt5 prepare` écrit le jeton de l'agent | J1 | — |
| Lecture `SIMULATED` de `wire.py` | `infrastructure/mt5/wire.py` | **RETIRE** | quand tous les agents sont en 1.15 | J1 | — |
| Frontière moteur, manifeste, `run_backtest` | `platform/engine/` | **REUSE** + extension | coûts, barres, exécuteur séparé, live | E2, G2 | test de contrat vert |
| `TradingOsStrategy` | `platform/sdk/strategy.py` | **REFACTOR** (additif) | manifeste, paramètres, sorties, état, vue du compte | C3-b | test de contrat vert |
| Schéma `research` (`0007`) | migration | **REUSE** | complété par `0008`–`0010` | C5… | 89 tests verts |
| Ancien cockpit (7 écrans) | `app/(cockpit)/…` | **REFACTOR** | socle gardé (client API, temps réel, design) ; navigation refaite ; `/setups` retiré après D4/G3 ; `/risk`, `/account`, `/settings`, `/system`, `/journal` déplacés (redirections) | H0–H6 | 18 |
| Tables héritées `envelopes`, `legacy_execution_commands`, `account_settings`, `command_acks` | `public` | **RETIRE** | scripts `migrations/manual/` existants | J1 | sauvegarde + accord |
| Tables `backtest_*`, `holdout_*` (vraie base) | `public` | **RETIRE** | inventaire au lot I2, script manuel | J1 | sauvegarde + accord |

---

## 3. Ordre de migration

```mermaid
flowchart LR
  M0[M0 Socle sans effet sur le noyau\nC5 C6 C7 C3-b] --> M1[M1 Un seul mode\nK1]
  M0 --> M2[M2 Bibliothèque et recherche\nD1-D4 E1-E3 F1-F2]
  M1 --> M3[M3 Runtime en simulation et paper\nG1 G2 G3 G4]
  M2 --> M3
  M3 --> M4[M4 Bascule de S01\nombre PAPER, puis DEMO]
  M2 --> M5[M5 Cockpit\nH0-H6]
  M3 --> M5
  M4 --> M6[M6 Retraits\nJ1, sur accord]
  M5 --> M6
```

| Étape | Ce qui se passe | Effet sur l'application en marche (`main`) | Accord d'Exhorte |
|---|---|---|---|
| **M0** | socle, gouvernance, porte de risque complète, SDK complet | aucun (branche) | non |
| **M1** | ADR 0044 construit : `AUTONOMOUS` / `HALTED`, plus de modes ; cockpit sans échelle | aucun tant que la branche n'est pas fusionnée | non (ADR déjà accepté) |
| **M2** | stratégies enregistrées, données, backtests, expériences, robustesse ; S01/S02 portées et en parité | aucun | non |
| **M3** | hôtes, client d'exécution, déploiements, portefeuille, gestionnaire de terminaux ; essais en `SIMULATION` et `PAPER` sur faux terminal | aucun | non |
| **I1** | scénario d'acceptation automatisé de bout en bout | aucun | non |
| **I2** | premier `serve` de la branche sur la vraie base ; migrations `0007`→`0010` ; `PAPER` sur données live | la branche remplace `main` sur le poste pendant l'essai (`main` reste intact, retour possible) | **oui** |
| **M4** | S01 en `PAPER` à côté de l'ancien S01 sur la démo (ombre, §5.4), puis bascule : déploiement S01 `DEMO`, ancien chemin coupé | la démo est pilotée par la plateforme | **oui** (autorisation `DEMO`, approbation de S01, dérogation éventuelle §3.1) |
| **M5** | nouveau cockpit, écran par écran, à mesure que l'API existe | — | non |
| **M6** | retraits (banc, modes, tables héritées, scripts) | — | **oui** pour tout ce qui est destructif |

### 3.1 Décision à prendre par Exhorte pour M4
La base n'accepte un déploiement `DEMO` que d'une version `APPROVED` ; 17 §1.3 n'accepte `APPROVED` qu'après `VALIDATED`. S01 tourne
aujourd'hui sur la démo **sans** validation au sens de l'ADR 0047, et sa validation exige des données réelles (E1, MetaTrader ouvert) et le
laboratoire (F1, F2). **Recommandation** : permettre une approbation **par dérogation** depuis `BACKTESTED`, pour `DEMO` seulement, marquée
sur la version (`note` du statut : « dérogation : stratégie héritée déjà en exploitation démo »), visible partout, jamais valable pour
`LIVE`. Sans cette décision, M4 attend la fin de F2 sur données réelles. Les deux voies sont prévues dans 21.

### 3.2 Exclusion des deux pilotes (M4)
`services/strategy.py` refuse d'évaluer S01 sur un compte où un déploiement de la stratégie `s01-sweep-aligned` est `running`, et le
Deployment Manager refuse de démarrer ce déploiement tant que l'ancien chemin est actif sur ce compte (réglage `STRATEGY_S01_SYMBOLS` non
vide). Test : les deux ne peuvent jamais être vrais ensemble.

---

## 4. Compatibilité

| Surface | Règle pendant la migration |
|---|---|
| API | additive ; les routes de l'échelle des modes (`/api/autonomy/arm`, `/renew`, `/disarm`) répondent `410 gone` avec le chemin nouveau après K1, puis disparaissent au lot J1 ; `halt` devient `/api/accounts/{id}/halt` (l'ancien chemin reste un alias jusqu'à J1) |
| Événements | `autonomy.*` émis jusqu'à K1, puis remplacés par `account.state_changed` ; aucun type existant ne change de forme |
| Base | additive ; aucune colonne existante ne change de sens ; l'environnement du compte et celui du déploiement restent deux colonnes (16 §2) |
| Protocole de l'agent MQL5 | inchangé (v1) ; aucun redéploiement de l'agent n'est requis par la plateforme |
| Lanceur | commandes existantes inchangées ; ajouts : `worker`, `backup` |
| `.env` | `TRADING_MODE` et `AUTOPILOT_TARGET` deviennent sans effet après K1 (avertissement de `doctor`), retirés au lot J1 ; `STRATEGY_S01_SYMBOLS` reste tant que l'ancien chemin de S01 existe |
| Cockpit | anciennes adresses redirigées (18) ; `generated.ts` régénéré à chaque lot |

---

## 5. Tests de parité

| # | Parité | Entrées | Critère | Lot |
|---|---|---|---|---|
| P1 | Porte de risque de la plateforme ↔ `RiskService.review` | 200 situations fabriquées (verrous, budgets, spread, séance, corrélation, positions, fournisseur, N8) | même `approved`, même volume, même raison principale ; les écarts dus à `not_modelled` (calendrier, connexion) listés et exclus explicitement | C7 |
| P2 | S01 portée ↔ `evaluate_setup` | mêmes bougies (golden `s01.json` + séries fabriquées) | mêmes setups (heure, sens, entrée, stop, cible), dans le même ordre | D4 |
| P3 | S02 portée ↔ `evaluate_setup` + `s02_variant` | idem | idem | D4 |
| P4 | Banc ADR 0026 ↔ run Nautilus | mêmes bougies, mode `bars`, mêmes coûts | mêmes trades (entrée, sortie, résultat en R) ; écarts expliqués (prix moyen contre bid/ask, intrabarre) ; tolérance écrite dans le test | E3 |
| P5 | `compute_metrics` du banc ↔ `platform/analytics/metrics.py` | mêmes trades | mêmes valeurs (à 1e-9 près) pour les métriques communes | E3 |
| P6 | Ombre : S01 en `PAPER` (plateforme) ↔ S01 historique sur la démo | données live, au moins 10 séances ouvrées | mêmes propositions (heure à la minute, sens, niveaux) ; tailles comparées (décision du cœur) | M4 (I2) |
| P7 | Décision en live ↔ aperçu de l'hôte | intentions réelles en `PAPER`/`DEMO` | décision du cœur ≤ aperçu ; écarts comptés par déploiement et affichés | G2, M4 |

---

## 6. Cycles d'import connus (12 E11) et leur traitement

| Cycle | Traitement | Lot |
|---|---|---|
| `execution/commands.py` → `autonomy.state` (chaque commande porte un mode) | disparaît avec l'échelle des modes | K1 |
| `accounts ↔ autonomy` | idem | K1 |
| `accounts ↔ providers` | types communs de l'identification dans un module neutre `domain/accounts/identity_types.py` | J1 |
| `execution ↔ positions`, `risk → positions → execution → risk` | types partagés (identifiants de position, trace) dans `domain/primitives.py` | J1 |
| `services ↔ runtime`, `app ↔ runtime` | le superviseur reçoit ses services par injection depuis `app/container.py` ; `runtime` n'importe plus `app` | J1 |
| `app ↔ api` | accepté (racine de composition) | — |

Un test d'architecture fige la liste actuelle : **aucun cycle nouveau** n'est admis (lot C5).

---

## 7. Retour arrière

| Étape | Retour arrière |
|---|---|
| M0–M3, M5 | la branche n'est pas fusionnée : `main` reste l'application ; rien à défaire sur le poste |
| I2 (migrations sur la vraie base) | restauration du dump vérifié pris par `db migrate` (procédure 19 §9) ; les migrations étant additives, l'ancien code de `main` fonctionne aussi sur la base migrée (à vérifier par un test : suite de `main` contre une base migrée en `0010`) |
| M4 (bascule de S01) | arrêter le déploiement S01 (`drain`), réactiver `STRATEGY_S01_SYMBOLS` : l'ancien chemin reprend ; les positions ouvertes restent gérées par le noyau dans les deux cas |
| Montée de Nautilus (U1) | réinstaller la version précédente (empreinte dans chaque manifeste) |
| M6 (retraits) | seulement après sauvegarde ; un retrait de code se défait par Git ; un retrait de table, par restauration |

---

## 8. Fusion dans `main`

La branche `feat/strategy-platform` est fusionnée dans `main` **par Exhorte**, après : I1 vert ; I2 essayé sur le poste avec retour
arrière prouvé ; suite complète verte (Python, cockpit, `tsc`, `eslint`, `next build`) ; HANDOFF à jour. Claude Code ne pousse rien et
ne fusionne rien (`.claude/CLAUDE.md`). Jusque-là, des corrections urgentes de l'application en marche se font sur `main` et sont
rapatriées dans la branche par fusion, jamais l'inverse.
