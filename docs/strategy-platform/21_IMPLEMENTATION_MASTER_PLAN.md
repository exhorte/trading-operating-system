# 21 — Plan maître d'implémentation

Date : 2026-11-26. Statut : **référence des lots** (phase 9). **Remplace le tableau des lots de `10_MIGRATION_PLAN_V2.md`**, dont les
règles transverses restent valables (§1). L'état de chaque lot est tenu **ici** (colonne « État ») et l'état des livrables dans `11`.

---

## 1. Règles de réalisation (reprises de 10 et complétées)

1. Un lot = une branche de travail courte ou un commit local sur `feat/strategy-platform`, **tests verts** (suite ciblée pendant le lot,
   suite complète à la fin de chaque phase), `ruff` et `mypy --strict` propres, `gen-types --check` si l'API change.
2. Un lot respecte 14 (où vont les fichiers) et 15 (contrats) ; un écart se corrige **dans le document d'abord**, dans le même commit.
3. Chaque lot met à jour : son état ici, `11_DELIVERABLES_STATUS.md`, une entrée courte de `context/project/session-log.md`, et l'ADR qu'il
   touche (section « Avancement »).
4. **Aucun ordre**, aucune autorisation `DEMO`/`LIVE`, aucun `push`, aucune migration de la vraie base, aucun redémarrage du cœur sur la
   branche **sans accord d'Exhorte** (gates du §6).
5. Deux lots qui touchent les mêmes fichiers ne tournent pas en même temps (colonne « Zone »).
6. Un lot qui ne peut pas être vérifié (MetaTrader fermé, Docker absent) le dit et s'arrête à ce qui est vérifiable ; il ne se déclare pas
   fait.

---

## 2. Vue d'ensemble

```mermaid
flowchart LR
  subgraph FAIT[Fait le 2026-11-26]
    A1 & B1 & B2 & C1 & C2 & C3 & C4
  end
  C4 --> C5[C5 Socle]
  C5 --> C6[C6 Gouvernance]
  C5 --> C7[C7 Décision complète]
  C3 --> C3b[C3-b SDK complet]
  C5 --> K1[K1 Un seul mode]
  C6 --> K1
  C3b --> G2a[G2-a Essai client live]
  C5 --> D1[D1 Registre]
  C3b --> D1
  D1 --> D2[D2 Import] --> D3[D3 Inspecteur]
  C3b --> D4[D4 S01 S02 portées]
  C7 --> D4
  C5 --> E1[E1 Data Center]
  E1 --> E2[E2 Backtests en service]
  D1 --> E2
  C7 --> E2
  E2 --> E3[E3 Analytique + parité banc]
  D4 --> E3
  E2 --> F1[F1 Expériences, partitions, preuves]
  F1 --> F2[F2 Optimisation, robustesse]
  C6 --> F3[F3 Agents]
  F1 --> F3
  D1 --> G1[G1 Hôtes]
  G2a --> G2[G2 Client live + lien noyau]
  G1 --> G2
  C7 --> G2
  G2 --> G3[G3 Déploiements + portefeuille]
  C6 --> G3
  K1 --> G3
  G4[G4 Gestionnaire MT5] --> G3
  G3 --> I1[I1 Acceptation simulée]
  D4 --> I1
  F1 --> I1
  I1 --> I2{{I2 Accord : vraie base, PAPER, DEMO}}
  I2 --> J1[J1 Exploitation, retraits]
  C5 --> H0[H0 Cockpit socle] --> H1 & H2 & H3 & H4 & H5 & H6
```

### 2.1 Chemin critique
Objectif de référence : **S01 pilotée par la plateforme sur la démo** (étape M4 de 20).

- Avec la dérogation de 20 §3.1 : **C5 → C6 → C7 → C3-b → D1 → D4 → G2-a → G1 → G2 → G3 → I1 → I2 → M4**, avec K1 et G4 en parallèle
  qui doivent être finis avant G3.
- Sans dérogation, il faut en plus, avant M4 : **E1 (MT5, données réelles) → E2 → F1 → F2**, puis la validation de S01.

G2 est le lot le plus risqué du chemin (client d'exécution Python de Nautilus v2, hypothèse H1) : son essai **G2-a** est placé le plus
tôt possible, dès que le SDK est complet, pour connaître le repli avant d'avoir construit le reste.

### 2.2 Pistes parallèles (une session ou un agent par piste)

| Piste | Lots, dans l'ordre | Zone de fichiers | Démarre quand |
|---|---|---|---|
| P1 Socle et gouvernance | C5 → C6 | `runtime/jobs`, `infrastructure/storage`, `governance/`, `api/security.py`, migrations 0008 | maintenant |
| P2 Noyau | C7 → K1 → G4 | `platform/engine/risk_gate.py`, `domain/`, `services/` (autonomie, exécution), `infrastructure/mt5` | C7 : après C5 ; K1 : après C6 (les deux touchent les routes) |
| P3 Stratégies | C3-b → D1 → D2 → D3 ; D4 | `platform/sdk`, `platform/strategies`, `python/strategies/` | après C5 |
| P4 Données et recherche | E1 → E2 → E3 ; F1 → F2 | `platform/data`, `platform/research`, `platform/analytics`, `platform/engine/{costs,data,runner_main}.py` | après C5 (E1 synthétique et CSV d'abord) |
| P5 Runtime et déploiements | G2-a → G1 → G2 → G3 | `platform/hosting`, `platform/engine/live`, `platform/deployments`, `domain/portfolio`, migration 0011 | G2-a après C3-b |
| P6 Cockpit | H0 → H1 … H6 | `app/`, `components/`, `lib/` | H0 après C5 ; chaque écran après son API |
| P7 Agents | F3 | `platform/agents`, `mcp/`, migration 0010 | après C6, D1, F1 |
| Validation | I1 → I2 → J1 ; U1 | tests d'acceptation, runbooks | fin |

---

## 3. Lots

Complexité (effort d'un agent, indicatif) : **S** < 1 jour · **M** 1–3 jours · **L** 3–7 jours · **XL** > 1 semaine.

### 3.1 Faits

| Lot | Contenu | État |
|---|---|---|
| A1 | revue des ADR (08) | fait |
| B1, B2 | recherche open source, essais Nautilus v1/v2 | faits |
| C1 | ADR 0046–0050, `CLAUDE.md`, `AGENTS.md` | fait |
| C2 | frontière moteur (premier incrément) | fait |
| C3 | `TradingOsStrategy` (premier incrément) | fait |
| C4 | migration `0007`, 89 tests | **fait**, commité le 2026-11-27 (`ecbb4a1`, accord d'Exhorte) ; **non appliqué** à la vraie base |
| CONC | conception intégrale : documents 12 à 21, ADR 0051–0053 | **fait le 2026-11-26**, commité le 2026-11-27 |
| C6 | gouvernance : migration `0009` (schéma `governance`, liste de refus aussi en base), principaux, capacités sur toutes les routes (`x-capability`, refus avant toute lecture, route non déclarée refusée), jetons d'agents hachés, requêtes d'agents sous `tradingos_agent`, geste par phrase secrète (preuve liée à l'acte et au corps exact, usage unique, 120 s, blocage après 5 refus), geste exigé sur les règles du compte et l'émission d'un jeton, `governance set-passphrase` | **fait le 2026-11-28** (commit local) ; `0009` **non appliquée** ; le formulaire des règles du cockpit est refusé tant que H0 n'a pas son dialogue de geste |
| C5 | socle : `serve` sans migration, `db migrate --backup`, migration `0008` partie 1, file `research.job` + `worker`, `ArtifactStore`, `shared/hashing.py`, identifiants ULID, tests d'architecture, `pandas`, H4 vérifiée | **fait le 2026-11-28** (commits locaux) ; `0008` **non appliquée** à la vraie base |
| C3-b | SDK complet : `strategy.toml` lu strictement (`StrategyManifest`, `load_entrypoint` qui refuse de mêler deux artefacts), `StrategyParams` (modèle figé, schéma JSON, empreintes, hors bornes refusé), `enter(…, exit_plan=, risk_fraction=, tag=)` (stop et cible du bon côté, sinon refus), `ExitPlan` (cible et/ou durée maximale ; stop posé au remplissage), `exit()` et `move_stop()` (jamais plus loin du prix, refus codés, une seule sortie en vol), état JSON (`on_save`/`on_load`, ≤ 1 Mio, version de schéma), vue du compte injectable (`AccountView`, `EngineAccountView` qui compte toutes les positions ouvertes), `python/strategies/_template`, test « une stratégie n'importe que le SDK » ; manifeste et paramètres lisibles sans le moteur | **fait le 2026-12-02** (commit local) ; contrat 15 §2 aligné |
| G4 | gestionnaire de terminaux : `infrastructure/mt5/terminal_manager.py` (table des processus Toolhelp par `ctypes`, sans dépendance) ; règle A10 **dans le worker** autour de chaque `initialize` (refus `terminal_not_running` sans terminal ouvert, au chemin du compte ; tout `terminal64.exe` descendant du worker fermé aussitôt, appel en échec `terminal_orphaned`) — la sonde du lanceur passe par le même worker (R27) ; codes transmis au cœur, constat du superviseur `terminal_not_running` / `terminal_orphaned` (entrées bloquées, nouvel essai) ; `login` réservé à une demande d'une personne (`may_switch_account`, route `connect` seulement ; les rattachements automatiques ne passent plus d'identifiants, R26) | **fait le 2026-12-02** (commit local) ; jamais éprouvé contre un vrai MetaTrader (fermé) |
| C7 | décision complète dans la porte : `platform/engine/context.py` (`TradingContext` simulé, `NOT_MODELLED` déclaré), `LocalRiskGate` adaptateur de `domain/risk/decision.decide` (même fonction que `RiskService.review`), positions ouvertes et stops dans la vue du compte, allocation et fraction de risque en `extra_caps`, préfixe `check:` ; parité P1 sur 200 situations (83 approbations, 13 sortes de refus) | **fait le 2026-12-02** (commit local) ; parité mesurée contre une transcription de `RiskService._build`, pas contre le service en base |
| G2-a | essai du client live : `DataClient` et `ExecutionClient` Python dans un `LiveNode` rc9 sous Windows, contre un faux cœur (processus séparé, lignes JSON sur un tuyau) ; `PAPER` par le client `Sandbox` ; rapport 22 ; l'essai est devenu le test de contrat `test_live_client_contract.py` | **fait le 2026-12-02** (commit local) : **H1 et H2 vraies, aucun repli** ; réconciliation au démarrage, protocole réel et remplissage des stops restent à G1/G2 |
| D1 | registre et versions : `platform/strategies/{models,artifacts,lifecycle,repository,registry}.py` ; un dossier devient un artefact immuable, son schéma de paramètres est lu dans un **processus enfant** ; même code = même version (verrou consultatif) ; API 15 §6.2 (9 routes) ; `python -m trading_os strategies register-builtin` ; `jsonschema` déclaré | **fait le 2026-12-04** (commit local) : enregistrée deux fois = une version ; `APPROVED` refusé à un agent par le registre **et** par la base ; vue `strategy_version_current` servie. **Écart** : S01 n'est pas encore portée (D4) — l'acceptation est faite sur `_template` ; import, inspection, source, diff, licence restent à D2/D3 |
| E1 | Data Center, partie sans MetaTrader : `platform/data/` (connecteurs `synthetic`, `csv` (dont l'export MT5), `parquet` ; normalisation en UTC ; contrôle qualité au fil de l'eau ; calendrier de séance New York ; catalogue Parquet par jour avec manifeste et empreinte ; quota disque) ; travail `data.import` dans un worker de recherche ; API 15 §6.3 sauf `/data/instruments` | **fait le 2026-12-04** (commit local) : synthétique marqué et refusé comme preuve, qualité `fail` ⇒ pas de jeu ; **reste E1-MT5** (connecteur `mt5`, `/data/instruments`), MetaTrader ouvert |
| H0 | socle du cockpit : `npm ci` ; navigation en quatre espaces et un centre (écrans existants, routes actuelles, aucun espace vide affiché) ; `components/charts/` (lightweight-charts 5.3.0 avec mention TradingView visible, ECharts 6.1.0 importé par morceaux, couleurs par jetons) ; `components/badges/` (environnement et autorisation toujours ensemble, vérifié par test) ; `DataTable` + `useCursorList` ; `useJob` ; `gesture-dialog` + `lib/gestures` (empreinte des octets exacts du corps), **branché sur le formulaire des règles du compte** ; `components.json` corrigé (`lib/utils.ts`, `@/lib/hooks`) ; collision de noms `VersionStatus` (D1) corrigée dans les types générés, avec un test | **fait le 2026-12-05** (commit local) : `tsc`, `eslint`, vitest (264), `next build` verts ; **non vérifiés** : le formulaire des règles dans un navigateur contre le vrai cœur, et un `npx shadcn add` réel |

### 3.2 Phase C — fondations (suite)

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **C5** Socle technique | `serve` sans migration (refus `migration_pending`) et `db migrate` avec sauvegarde vérifiée ; `research.job` + `JobQueue` + `python -m trading_os worker` (priorité basse, concurrence bornée, fenêtre de calme) ; `ArtifactStore` ; `shared/hashing.py`, ids ULID ; migration `0008` partie 1 (travaux, `dataset_status`, `experiment_conclusion`, schéma `optuna`, RLS des statuts resserrée, `events` et `command_transitions` en ajout seul après vérification) ; `pandas` dans l'extra `platform` ; tests d'architecture « noyau indépendant » et « aucun cycle nouveau » ; vérification H4 (`SET LOCAL ROLE` avec le pool) | C4 | agent socle | `serve` refuse de démarrer avec `0007` en attente (test) ; deux workers concurrents ne prennent jamais le même travail ; un bail expiré est repris ; même clé = même travail ; `UPDATE events` refusé ; suite complète verte | L |
| **C6** Gouvernance | principaux, catalogue des capacités, liste de refus (code **et** déclencheur en base), jetons hachés, dépendance « capacité » sur **toutes** les routes (`x-capability`), `SET LOCAL ROLE` par principal, gestes renforcés par **phrase secrète seule** (décision du 2026-11-28 ; `scrypt` de la bibliothèque standard), `governance set-passphrase`, migration `0009` (schéma `governance`) ; geste exigé sur `POST /accounts/{id}/rules` | C5 | agent socle | toute route a une capacité (test) ; jeton d'agent avec `authorize:live` impossible (code et base) ; requête d'agent sous `tradingos_agent` (`current_user`) ; geste rejoué / d'un autre acte / expiré refusé | L |
| **C7** Décision complète dans la porte | `platform/engine/context.py` (TradingContext simulé), `LocalRiskGate` → adaptateur de `domain/risk/decision.decide` ; `AccountView` ; parité P1 | C5 | agent noyau (relu) | P1 : 200 situations, mêmes décisions que `RiskService.review` hors `not_modelled` listé ; test de contrat moteur vert | M |
| **C3-b** SDK complet | `strategy.toml` et `StrategyManifest`, `StrategyParams` + schéma JSON, `exit()`, `move_stop()`, `risk_fraction`, `on_save`/`on_load`, vue du compte injectable, `_template` | C3 | agent stratégies | stratégie modèle backtestée avec paramètres validés ; paramètre hors bornes refusé ; état sauvé puis rechargé identique | M |

### 3.3 Phase K — noyau

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **K1** Un seul mode (ADR 0044) | `domain/account_state/` (`AUTONOMOUS`/`HALTED`), retrait de l'échelle, du bail, du plafond et de l'`AutonomyMode` des commandes ; `/api/accounts/{id}/halt`, `/resume` (geste) ; alias `410` ; cockpit sans échelle ; `.env` `TRADING_MODE`/`AUTOPILOT_TARGET` sans effet (`doctor` avertit) | C5, C6 | agent noyau (relu par Exhorte) | ~15 fichiers du cœur, ~30 de tests, 11 du cockpit (estimation ADR 0044) ; suite complète verte ; `HALTED` laisse passer les sorties humaines (ADR 0033) | L |
| **G4** Gestionnaire de terminaux MT5 | `infrastructure/mt5/terminal_manager.py` ; règle A10 dans le worker et dans la sonde du lanceur (R27) ; association terminal ↔ compte ; `login()` réservé à un geste (R26) ; constat `terminal_orphaned` | — (indépendant) | agent noyau | test avec faux terminal : MetaTrader absent ⇒ aucun `terminal64.exe` lancé par un worker ; terminal enfant d'un worker ⇒ fermé + incident | M |

### 3.4 Phase D — stratégies

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **D1** Registre et versions | `platform/strategies/{models,registry,repository,lifecycle,artifacts}.py` ; API 15 §6.2 (lecture, création, configurations, statuts sauf `APPROVED` par l'API humaine de C6) ; `cli strategies register-builtin` | C5, C3-b | agent stratégies | S01 de `python/strategies/` enregistrée deux fois = une version ; statut `APPROVED` refusé à un agent ; vue `strategy_version_current` servie | M |
| **D2** Import | sources sûres (zip, dossier, git sans hooks), détection, licence, dépendances autorisées, analyse statique ; travail `strategy.import` ; construction d'image (si Docker) | D1, C5 | agent stratégies | archives piégées refusées ; dépôt sans licence bloqué ; dépendance hors liste refusée ; réimport identique = même version | L |
| **D3** Inspecteur | règles AST, carte des règles, compatibilité, constats avec `file:line` ; travail `strategy.inspect` ; statut `INSPECTED` sur preuve | D2 | agent stratégies | `submit_order` direct signalé ; appel réseau signalé ; stratégie incompatible rapportée, jamais forcée | M |
| **D4** S01 et S02 portées | `python/strategies/s01_sweep_aligned/`, `s02_ict_2022/` sur `TradingOsStrategy`, réutilisant `evaluate_setup` et `plan_position` ; défaut de symbole aligné sur XAUUSD (E9) ; parités P2, P3 ; test d'imports des stratégies | C3-b, C7 | agent stratégies | P2 et P3 vertes sur le golden `s01.json` et des séries fabriquées | L |
| D5 Adaptateur Jesse | seulement quand une vraie stratégie Jesse est importée | D2 | agent stratégies | — | M |

### 3.5 Phase E — données et backtests

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **E1** Data Center | connecteurs `synthetic`, `csv`, `parquet` puis `mt5` (liste blanche `copy_ticks_range`/`copy_rates_range`, travail `data.import:mt5` pris par le cœur) ; normalisation ; qualité ; catalogue ; séances ; API 15 §6.3 ; quotas disque | C5 | agent données | jeu synthétique marqué et refusé comme preuve ; qualité `fail` ⇒ pas de jeu ; **import MT5 réel vérifié seulement MetaTrader ouvert** (sinon dit non vérifié) | L |
| **E2** Backtests en service | `RunSpec`/`RunResult`, `runner_main.py` (processus), ingestion par le worker, artefacts, coûts (commission par lot, swap CFD, latence), mode `bars` avec avertissement, API 15 §6.4 (runs), runs golden | E1, D1, C7 | agent recherche | run rejoué = même manifeste et mêmes sorties ; commission non nulle modélisée ; défaut de stratégie ⇒ `failed` ; exécuteur tué au délai | L |
| **E3** Analytique et parité du banc | `platform/analytics/` (formules de 15 §1.7), API 15 §6.5, rejeu d'un trade ; parités P4, P5 ; puis retrait de `domain/validation/` et de `cli/validate.py` (code, pas de données) | E2, D4 | agent recherche | métriques = valeurs calculées à la main sur des trades fabriqués ; P4, P5 vertes, écarts écrits | M |

### 3.6 Phase F — laboratoire et agents

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **F1** Expériences, partitions, preuves | `PartitionGuard`, `final-test-runs`, expériences et conclusions, `evidence.py` (règles 17 §1.3), statuts `BACKTESTED`/`VALIDATED` sur preuve | E2 | agent recherche | `FINAL_TEST` illisible pour une optimisation et un agent (service **et** base) ; `VALIDATED` refusé sans expérience préalable, sur barres seules ou sur synthétique | M |
| **F2** Optimisation et robustesse | Optuna (`RDBStorage`, schéma `optuna`, H5), étude = travaux enfants, walk-forward, Monte Carlo par blocs (repris du banc), bootstrap, stress, sensibilité, Sharpe dégonflé ; API études et robustesse | F1 | agent recherche | étude reprise après arrêt d'un worker ; essais réels dans le rapport ; fonctions pures testées sur cas connus | L |
| **F3** Centre des agents | migration `0010` ; registre, profils, tâches, outils déclarés, journal écrit par le cœur ; MCP au-dessus de l'API (E8) ; exécution par le Claude Agent SDK (**relire sa documentation avant d'écrire ce code**) | C6, D1, F1 | agent agents | aucun outil pour la liste de refus ; chaque appel d'agent a sa ligne `agent_action` ; budget dépassé ⇒ `failed` ; `mcp` n'importe ni `services` ni la base | L |

### 3.7 Phase G — runtime et déploiements

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **G2-a** Essai du client live (temps limité : 2 jours) | `ExecutionClient` + `DataClient` Python minimalistes dans un `TradingNode` v2 rc9, contre un faux cœur sur tuyau ; mode paper (H2) | C3-b | agent runtime | rapport : H1/H2 vraies ou repli retenu (13 §13) ; l'essai devient un test de contrat | M |
| **G1** Hôtes | protocole v1, tuyau, superviseur, hôte processus ; puis **G1-b** hôte conteneur (image, profil 19 §6.2, partage de fichiers de Docker Desktop restreint, H3, H8) | D1 | agent runtime | jeu de contrat du protocole (15 §4.5) vert pour l'hôte processus, puis conteneur ; tests d'isolation 19 §6.4 | L |
| **G2** Client live et lien avec le noyau | `platform/engine/live/` ; `platform/hosting/bridge.py` (seul appelant du noyau depuis la plateforme) ; migration `0011` ; décision consommée ; `deployment_id` partout ; `order.updated` si taille réduite ; `UNKNOWN` sans renvoi | G2-a, G1, C7 | agent runtime + agent noyau (relu) | en `SIMULATION` avec le faux terminal et l'agent scripté (`tests/support/core.py`) : intention → décision réduite → `order.updated` → remplissage ; refus ⇒ `OrderRejected` ; `UNKNOWN` ⇒ réconciliation, jamais de renvoi ; remplissage `PAPER` jamais dans le journal du compte (déclencheur) | XL |
| **G3** Déploiements et portefeuille | `platform/deployments/` (cycle, autorisations, échéance, allocation, `DeploymentGate`) ; `domain/portfolio/` + `services/portfolio.py` ; API 15 §6.6–6.8 ; exclusion des deux pilotes (20 §3.2) ; « pourquoi pas de trade » par déploiement | G2, C6, K1, G4 | agent runtime + agent noyau | deux déploiements opposés sur XAUUSD : le second refusé `portfolio:opposing_intent` ; autorisation expirée ⇒ `suspended`, positions gérées ; démarrage `DEMO` sans autorisation refusé (base et service) | L |

### 3.8 Phase H — cockpit
Contenu, dépendances et critères : **18 §9** (H0 à H6). Responsable possible : agent cockpit. H0 commence après C5 (et
`npm ci`) ; chaque écran suit son API.

### 3.9 Phases I, J, U — validation, exploitation, montée

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **I1** Acceptation simulée | scénario automatisé : importer → inspecter → backtester → expérience → valider (les données étant synthétiques, `VALIDATED` est refusé — ce refus est vérifié — puis posé par la fixture en rôle propriétaire **dans la base jetable seulement**) → approuver (geste de test) → déployer `SIMULATION` puis `PAPER` → `DEMO` sur faux terminal et agent scripté → arrêt d'urgence → reprise | G3, D4, F1 | agent validation | le scénario passe de bout en bout ; le fil d'audit reconstitue chaque geste | L |
| **I2** Premier vrai démarrage | **accord d'Exhorte** : sauvegarde vérifiée ; migrations `0007`→`0011` sur la vraie base ; `serve` de la branche ; `PAPER` S01 sur données live (ombre P6, ≥ 10 séances) ; puis approbation (ou dérogation 20 §3.1), autorisation `DEMO`, bascule M4 | I1 | Exhorte + Claude Code | P6 verte ; retour arrière prouvé (20 §7) | L |
| **J1** Exploitation et retraits | runbooks (`docs/runbooks/`), sauvegarde planifiée et vérifiée, notifiateur, `0012` (accord), déplacement des règles de `shared/`, cycles restants (20 §6), réécriture de la charte, de `context/README.md`, du README produit, retraits (20 §2, sur accord pour le destructif) | I2 | agent socle + Exhorte | restauration mensuelle vérifiée ; aucun retrait destructif sans accord écrit | L |
| **U1** Montée de Nautilus | 2.0.0 finale quand elle sort : contrat, golden, registre des dépendances, licence relue | E2 | agent runtime | tests de contrat et golden verts ou écarts expliqués | M |

---

## 4. Gates qui exigent Exhorte

| Gate | Avant | Ce qu'Exhorte décide |
|---|---|---|
| ~~Commit du lot C4 et de la conception~~ | — | accordé le 2026-11-27 : deux commits locaux |
| ~~Geste renforcé~~ | — | tranché le 2026-11-28 : phrase secrète seule |
| Droit d'autorisation `DEMO` pour un agent | G3 | refusé par défaut (13 §14.2) |
| Dérogation d'approbation de S01 | M4 | 20 §3.1 |
| Allocation des premiers déploiements `DEMO` | M4 | valeurs (aucune n'est fixée ici) |
| Vraie base et premier `serve` de la branche | I2 | accord, après sauvegarde vérifiée |
| Autorisation `DEMO`, approbation de S01 | M4 | gestes humains |
| Toute autorisation `LIVE` | après M4 | geste humain renforcé ; hors du champ des agents et de Claude Code |
| Suppressions destructives, rétention des ticks | J1 | accord écrit |
| `push`, fusion dans `main` | après I2 | geste d'Exhorte |
| Réglages d'alimentation du portable | avant I2 | couvercle, veille, Windows Update (risque A2.5 de 04) |

---

## 5. Critères de fin de phase

| Phase | Fin quand |
|---|---|
| C | `serve` ne migre plus ; travaux, artefacts, gouvernance et capacités en place ; porte de risque = décision du noyau ; SDK complet ; suite complète verte |
| K | une seule échelle d'état du compte ; aucune référence à `AutonomyMode` hors historique |
| D | une stratégie s'importe, s'inspecte, se versionne ; S01/S02 portées en parité |
| E | un run reproductible se lance par l'API, ses métriques et ses trades se lisent ; le banc est retiré |
| F | une expérience complète (protocole → étude → walk-forward → robustesse → rapport) produit des preuves de statut ; un agent travaille par l'API, tracé |
| G | une stratégie tourne en `SIMULATION`, `PAPER` et `DEMO` (faux terminal) par un hôte, sous le noyau, avec portefeuille et autorisations |
| H | les 17 écrans de 18 servent leur API ; les anciennes adresses redirigent |
| I | I1 vert ; I2 fait sur accord |
| J | runbooks, sauvegardes vérifiées, retraits faits ou refusés par écrit |

---

## 6. Les dix prochains lots, dans l'ordre conseillé

1. ~~**C5** socle~~ (fait le 2026-11-28).
2. ~~**C6** gouvernance~~ (fait le 2026-11-28) — ~~**C3-b** SDK complet~~ et ~~**G4** gestionnaire MT5~~ (faits le 2026-12-02).
3. ~~**C7** décision complète dans la porte~~ (fait le 2026-12-02).
4. ~~**G2-a** essai du client live~~ (fait le 2026-12-02 : H1 et H2 vraies).
5. ~~**D1** registre~~ (fait le 2026-12-04) ; ~~**E1** synthétique, CSV, Parquet~~ (fait le 2026-12-04) ; ~~**H0** socle du cockpit~~ (fait le 2026-12-05) — **E1-MT5** attend MetaTrader ouvert ; ensuite K1 et D4, puis H1 et H2 (écrans du registre et des données, leurs API existent).
6. ~~**K1** un seul mode~~ (K1-a cœur et K1-b cockpit faits le 2026-12-05 ; alias retirés au lot J1).
7. **D4** S01/S02 portées.
8. **E2** backtests en service.
9. **G1** hôtes, puis **G2**.
10. **F1** expériences et preuves, puis **G3**.

---

## 7. Obstacles (rappel de 12 §8) et lots concernés

MetaTrader fermé → E1 (partie MT5) et I2 seulement ; pas de données réelles → aucune preuve avant E1-MT5 (le reste avance sur synthétique
marqué) ; pas d'identifiants GitHub → sans effet (commits locaux) ; cockpit sans `node_modules` → H0 ; Nautilus candidate → U1 ; Git Bash
cassé → PowerShell ; ~~R16 → G4~~ ; migration au démarrage → C5 ; ~~porte partielle → C7~~.
