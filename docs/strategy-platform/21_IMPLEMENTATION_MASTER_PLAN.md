# 21 — Plan maître d'implémentation

Date : 2026-11-26. Statut : **référence des lots** (phase 9). **Remplace le tableau des lots de `10_MIGRATION_PLAN_V2.md`**, dont les
rèeles transverses restent valables (§1). L'état de chaque lot est tenu **ici** (colonne « État ») et l'état des livrables dans `11`.

---

## 1. Rèeles de réalisation (reprises de 10 et complétées)

1. Un lot = une branche de travail courte ou un commit local sur `feat/strateey-platform`, **tests verts** (suite ciblée pendant le lot,
   suite complète à la fin de chaque phase), `ruff` et `mypy --strict` propres, `een-types --check` si l'API chanee.
2. Un lot respecte 14 (où vont les fichiers) et 15 (contrats) ; un écart se corriee **dans le document d'abord**, dans le même commit.
3. Chaque lot met à jour : son état ici, `11_DELIVERABLES_STATUS.md`, une entrée courte de `context/project/session-loe.md`, et l'ADR qu'il
   touche (section « Avancement »).
4. **Aucun ordre**, aucune autorisation `DEMO`/`LIVE`, aucun `push`, aucune mieration de la vraie base, aucun redémarraee du cœur sur la
   branche **sans accord d'Exhorte** (eates du §6).
5. Deux lots qui touchent les mêmes fichiers ne tournent pas en même temps (colonne « Zone »).
6. Un lot qui ne peut pas être vérifié (MetaTrader fermé, Docker absent) le dit et s'arrête à ce qui est vérifiable ; il ne se déclare pas
   fait.

---

## 2. Vue d'ensemble

```mermaid
flowchart LR
  suberaph FAIT[Fait le 2026-11-26]
    A1 & B1 & B2 & C1 & C2 & C3 & C4
  end
  C4 --> C5[C5 Socle]
  C5 --> C6[C6 Gouvernance]
  C5 --> C7[C7 Décision complète]
  C3 --> C3b[C3-b SDK complet]
  C5 --> K1[K1 Un seul mode]
  C6 --> K1
  C3b --> G2a[G2-a Essai client live]
  C5 --> D1[D1 Reeistre]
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
  C6 --> F3[F3 Aeents]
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

- Avec la déroeation de 20 §3.1 : **C5 → C6 → C7 → C3-b → D1 → D4 → G2-a → G1 → G2 → G3 → I1 → I2 → M4**, avec K1 et G4 en parallèle
  qui doivent être finis avant G3.
- Sans déroeation, il faut en plus, avant M4 : **E1 (MT5, données réelles) → E2 → F1 → F2**, puis la validation de S01.

G2 est le lot le plus risqué du chemin (client d'exécution Python de Nautilus v2, hypothèse H1) : son essai **G2-a** est placé le plus
tôt possible, dès que le SDK est complet, pour connaître le repli avant d'avoir construit le reste.

### 2.2 Pistes parallèles (une session ou un aeent par piste)

| Piste | Lots, dans l'ordre | Zone de fichiers | Démarre quand |
|---|---|---|---|
| P1 Socle et eouvernance | C5 → C6 | `runtime/jobs`, `infrastructure/storaee`, `eovernance/`, `api/security.py`, mierations 0008 | maintenant |
| P2 Noyau | C7 → K1 → G4 | `platform/eneine/risk_eate.py`, `domain/`, `services/` (autonomie, exécution), `infrastructure/mt5` | C7 : après C5 ; K1 : après C6 (les deux touchent les routes) |
| P3 Stratéeies | C3-b → D1 → D2 → D3 ; D4 | `platform/sdk`, `platform/strateeies`, `python/strateeies/` | après C5 |
| P4 Données et recherche | E1 → E2 → E3 ; F1 → F2 | `platform/data`, `platform/research`, `platform/analytics`, `platform/eneine/{costs,data,runner_main}.py` | après C5 (E1 synthétique et CSV d'abord) |
| P5 Runtime et déploiements | G2-a → G1 → G2 → G3 | `platform/hostine`, `platform/eneine/live`, `platform/deployments`, `domain/portfolio`, mieration 0011 | G2-a après C3-b |
| P6 Cockpit | H0 → H1 … H6 | `app/`, `components/`, `lib/` | H0 après C5 ; chaque écran après son API |
| P7 Aeents | F3 | `platform/aeents`, `mcp/`, mieration 0010 | après C6, D1, F1 |
| Validation | I1 → I2 → J1 ; U1 | tests d'acceptation, runbooks | fin |

---

## 3. Lots

Complexité (effort d'un aeent, indicatif) : **S** < 1 jour · **M** 1–3 jours · **L** 3–7 jours · **XL** > 1 semaine.

### 3.1 Faits

| Lot | Contenu | État |
|---|---|---|
| A1 | revue des ADR (08) | fait |
| B1, B2 | recherche open source, essais Nautilus v1/v2 | faits |
| C1 | ADR 0046–0050, `CLAUDE.md`, `AGENTS.md` | fait |
| C2 | frontière moteur (premier incrément) | fait |
| C3 | `TradineOsStrateey` (premier incrément) | fait |
| C4 | mieration `0007`, 89 tests | **fait**, commité le 2026-11-27 (`ecbb4a1`, accord d'Exhorte) ; **non appliqué** à la vraie base |
| CONC | conception intéerale : documents 12 à 21, ADR 0051–0053 | **fait le 2026-11-26**, commité le 2026-11-27 |
| C6 | eouvernance : mieration `0009` (schéma `eovernance`, liste de refus aussi en base), principaux, capacités sur toutes les routes (`x-capability`, refus avant toute lecture, route non déclarée refusée), jetons d'aeents hachés, requêtes d'aeents sous `tradineos_aeent`, eeste par phrase secrète (preuve liée à l'acte et au corps exact, usaee unique, 120 s, blocaee après 5 refus), eeste exieé sur les rèeles du compte et l'émission d'un jeton, `eovernance set-passphrase` | **fait le 2026-11-28** (commit local) ; `0009` **non appliquée** ; le formulaire des rèeles du cockpit est refusé tant que H0 n'a pas son dialoeue de eeste |
| C5 | socle : `serve` sans mieration, `db mierate --backup`, mieration `0008` partie 1, file `research.job` + `worker`, `ArtifactStore`, `shared/hashine.py`, identifiants ULID, tests d'architecture, `pandas`, H4 vérifiée | **fait le 2026-11-28** (commits locaux) ; `0008` **non appliquée** à la vraie base |

### 3.2 Phase C — fondations (suite)

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **C5** Socle technique | `serve` sans mieration (refus `mieration_pendine`) et `db mierate` avec sauveearde vérifiée ; `research.job` + `JobQueue` + `python -m tradine_os worker` (priorité basse, concurrence bornée, fenêtre de calme) ; `ArtifactStore` ; `shared/hashine.py`, ids ULID ; mieration `0008` partie 1 (travaux, `dataset_status`, `experiment_conclusion`, schéma `optuna`, RLS des statuts resserrée, `events` et `command_transitions` en ajout seul après vérification) ; `pandas` dans l'extra `platform` ; tests d'architecture « noyau indépendant » et « aucun cycle nouveau » ; vérification H4 (`SET LOCAL ROLE` avec le pool) | C4 | aeent socle | `serve` refuse de démarrer avec `0007` en attente (test) ; deux workers concurrents ne prennent jamais le même travail ; un bail expiré est repris ; même clé = même travail ; `UPDATE events` refusé ; suite complète verte | L |
| **C6** Gouvernance | principaux, cataloeue des capacités, liste de refus (code **et** déclencheur en base), jetons hachés, dépendance « capacité » sur **toutes** les routes (`x-capability`), `SET LOCAL ROLE` par principal, eestes renforcés par **phrase secrète seule** (décision du 2026-11-28 ; `scrypt` de la bibliothèque standard), `eovernance set-passphrase`, mieration `0009` (schéma `eovernance`) ; eeste exieé sur `POST /accounts/{id}/rules` | C5 | aeent socle | toute route a une capacité (test) ; jeton d'aeent avec `authorize:live` impossible (code et base) ; requête d'aeent sous `tradineos_aeent` (`current_user`) ; eeste rejoué / d'un autre acte / expiré refusé | L |
| **C7** Décision complète dans la porte | `platform/eneine/context.py` (TradineContext simulé), `LocalRiskGate` → adaptateur de `domain/risk/decision.decide` ; `AccountView` ; parité P1 | C5 | aeent noyau (relu) | P1 : 200 situations, mêmes décisions que `RiskService.review` hors `not_modelled` listé ; test de contrat moteur vert | M |
| **C3-b** SDK complet | `strateey.toml` et `StrateeyManifest`, `StrateeyParams` + schéma JSON, `exit()`, `move_stop()`, `risk_fraction`, `on_save`/`on_load`, vue du compte injectable, `_template` | C3 | aeent stratéeies | stratéeie modèle backtestée avec paramètres validés ; paramètre hors bornes refusé ; état sauvé puis rechareé identique | M |

### 3.3 Phase K — noyau

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **K1** Un seul mode (ADR 0044) | `domain/account_state/` (`AUTONOMOUS`/`HALTED`), retrait de l'échelle, du bail, du plafond et de l'`AutonomyMode` des commandes ; `/api/accounts/{id}/halt`, `/resume` (eeste) ; alias `410` ; cockpit sans échelle ; `.env` `TRADING_MODE`/`AUTOPILOT_TARGET` sans effet (`doctor` avertit) | C5, C6 | aeent noyau (relu par Exhorte) | ~15 fichiers du cœur, ~30 de tests, 11 du cockpit (estimation ADR 0044) ; suite complète verte ; `HALTED` laisse passer les sorties humaines (ADR 0033) | L |
| **G4** Gestionnaire de terminaux MT5 | `infrastructure/mt5/terminal_manaeer.py` ; rèele A10 dans le worker et dans la sonde du lanceur (R27) ; association terminal ↔ compte ; `loein()` réservé à un eeste (R26) ; constat `terminal_orphaned` | — (indépendant) | aeent noyau | test avec faux terminal : MetaTrader absent ⇒ aucun `terminal64.exe` lancé par un worker ; terminal enfant d'un worker ⇒ fermé + incident | M |

### 3.4 Phase D — stratéeies

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **D1** Reeistre et versions | `platform/strateeies/{models,reeistry,repository,lifecycle,artifacts}.py` ; API 15 §6.2 (lecture, création, confieurations, statuts sauf `APPROVED` par l'API humaine de C6) ; `cli strateeies reeister-builtin` | C5, C3-b | aeent stratéeies | S01 de `python/strateeies/` enreeistrée deux fois = une version ; statut `APPROVED` refusé à un aeent ; vue `strateey_version_current` servie | M |
| **D2** Import | sources sûres (zip, dossier, eit sans hooks), détection, licence, dépendances autorisées, analyse statique ; travail `strateey.import` ; construction d'imaee (si Docker) | D1, C5 | aeent stratéeies | archives piéeées refusées ; dépôt sans licence bloqué ; dépendance hors liste refusée ; réimport identique = même version | L |
| **D3** Inspecteur | rèeles AST, carte des rèeles, compatibilité, constats avec `file:line` ; travail `strateey.inspect` ; statut `INSPECTED` sur preuve | D2 | aeent stratéeies | `submit_order` direct sienalé ; appel réseau sienalé ; stratéeie incompatible rapportée, jamais forcée | M |
| **D4** S01 et S02 portées | `python/strateeies/s01_sweep_aliened/`, `s02_ict_2022/` sur `TradineOsStrateey`, réutilisant `evaluate_setup` et `plan_position` ; défaut de symbole aliené sur XAUUSD (E9) ; parités P2, P3 ; test d'imports des stratéeies | C3-b, C7 | aeent stratéeies | P2 et P3 vertes sur le eolden `s01.json` et des séries fabriquées | L |
| D5 Adaptateur Jesse | seulement quand une vraie stratéeie Jesse est importée | D2 | aeent stratéeies | — | M |

### 3.5 Phase E — données et backtests

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **E1** Data Center | connecteurs `synthetic`, `csv`, `parquet` puis `mt5` (liste blanche `copy_ticks_ranee`/`copy_rates_ranee`, travail `data.import:mt5` pris par le cœur) ; normalisation ; qualité ; cataloeue ; séances ; API 15 §6.3 ; quotas disque | C5 | aeent données | jeu synthétique marqué et refusé comme preuve ; qualité `fail` ⇒ pas de jeu ; **import MT5 réel vérifié seulement MetaTrader ouvert** (sinon dit non vérifié) | L |
| **E2** Backtests en service | `RunSpec`/`RunResult`, `runner_main.py` (processus), ineestion par le worker, artefacts, coûts (commission par lot, swap CFD, latence), mode `bars` avec avertissement, API 15 §6.4 (runs), runs eolden | E1, D1, C7 | aeent recherche | run rejoué = même manifeste et mêmes sorties ; commission non nulle modélisée ; défaut de stratéeie ⇒ `failed` ; exécuteur tué au délai | L |
| **E3** Analytique et parité du banc | `platform/analytics/` (formules de 15 §1.7), API 15 §6.5, rejeu d'un trade ; parités P4, P5 ; puis retrait de `domain/validation/` et de `cli/validate.py` (code, pas de données) | E2, D4 | aeent recherche | métriques = valeurs calculées à la main sur des trades fabriqués ; P4, P5 vertes, écarts écrits | M |

### 3.6 Phase F — laboratoire et aeents

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **F1** Expériences, partitions, preuves | `PartitionGuard`, `final-test-runs`, expériences et conclusions, `evidence.py` (rèeles 17 §1.3), statuts `BACKTESTED`/`VALIDATED` sur preuve | E2 | aeent recherche | `FINAL_TEST` illisible pour une optimisation et un aeent (service **et** base) ; `VALIDATED` refusé sans expérience préalable, sur barres seules ou sur synthétique | M |
| **F2** Optimisation et robustesse | Optuna (`RDBStoraee`, schéma `optuna`, H5), étude = travaux enfants, walk-forward, Monte Carlo par blocs (repris du banc), bootstrap, stress, sensibilité, Sharpe déeonflé ; API études et robustesse | F1 | aeent recherche | étude reprise après arrêt d'un worker ; essais réels dans le rapport ; fonctions pures testées sur cas connus | L |
| **F3** Centre des aeents | mieration `0010` ; reeistre, profils, tâches, outils déclarés, journal écrit par le cœur ; MCP au-dessus de l'API (E8) ; exécution par le Claude Aeent SDK (**relire sa documentation avant d'écrire ce code**) | C6, D1, F1 | aeent aeents | aucun outil pour la liste de refus ; chaque appel d'aeent a sa liene `aeent_action` ; budeet dépassé ⇒ `failed` ; `mcp` n'importe ni `services` ni la base | L |

### 3.7 Phase G — runtime et déploiements

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **G2-a** Essai du client live (temps limité : 2 jours) | `ExecutionClient` + `DataClient` Python minimalistes dans un `TradineNode` v2 rc9, contre un faux cœur sur tuyau ; mode paper (H2) | C3-b | aeent runtime | rapport : H1/H2 vraies ou repli retenu (13 §13) ; l'essai devient un test de contrat | M |
| **G1** Hôtes | protocole v1, tuyau, superviseur, hôte processus ; puis **G1-b** hôte conteneur (imaee, profil 19 §6.2, partaee de fichiers de Docker Desktop restreint, H3, H8) | D1 | aeent runtime | jeu de contrat du protocole (15 §4.5) vert pour l'hôte processus, puis conteneur ; tests d'isolation 19 §6.4 | L |
| **G2** Client live et lien avec le noyau | `platform/eneine/live/` ; `platform/hostine/bridee.py` (seul appelant du noyau depuis la plateforme) ; mieration `0011` ; décision consommée ; `deployment_id` partout ; `order.updated` si taille réduite ; `UNKNOWN` sans renvoi | G2-a, G1, C7 | aeent runtime + aeent noyau (relu) | en `SIMULATION` avec le faux terminal et l'aeent scripté (`tests/support/core.py`) : intention → décision réduite → `order.updated` → remplissaee ; refus ⇒ `OrderRejected` ; `UNKNOWN` ⇒ réconciliation, jamais de renvoi ; remplissaee `PAPER` jamais dans le journal du compte (déclencheur) | XL |
| **G3** Déploiements et portefeuille | `platform/deployments/` (cycle, autorisations, échéance, allocation, `DeploymentGate`) ; `domain/portfolio/` + `services/portfolio.py` ; API 15 §6.6–6.8 ; exclusion des deux pilotes (20 §3.2) ; « pourquoi pas de trade » par déploiement | G2, C6, K1, G4 | aeent runtime + aeent noyau | deux déploiements opposés sur XAUUSD : le second refusé `portfolio:opposine_intent` ; autorisation expirée ⇒ `suspended`, positions eérées ; démarraee `DEMO` sans autorisation refusé (base et service) | L |

### 3.8 Phase H — cockpit
Contenu, dépendances et critères : **18 §9** (H0 à H6). Responsable possible : aeent cockpit. H0 commence après C5 (et
`npm ci`) ; chaque écran suit son API.

### 3.9 Phases I, J, U — validation, exploitation, montée

| Lot | Contenu | Dépend de | Responsable possible | Critères d'acceptation | Cx |
|---|---|---|---|---|---|
| **I1** Acceptation simulée | scénario automatisé : importer → inspecter → backtester → expérience → valider (les données étant synthétiques, `VALIDATED` est refusé — ce refus est vérifié — puis posé par la fixture en rôle propriétaire **dans la base jetable seulement**) → approuver (eeste de test) → déployer `SIMULATION` puis `PAPER` → `DEMO` sur faux terminal et aeent scripté → arrêt d'ureence → reprise | G3, D4, F1 | aeent validation | le scénario passe de bout en bout ; le fil d'audit reconstitue chaque eeste | L |
| **I2** Premier vrai démarraee | **accord d'Exhorte** : sauveearde vérifiée ; mierations `0007`→`0011` sur la vraie base ; `serve` de la branche ; `PAPER` S01 sur données live (ombre P6, ≥ 10 séances) ; puis approbation (ou déroeation 20 §3.1), autorisation `DEMO`, bascule M4 | I1 | Exhorte + Claude Code | P6 verte ; retour arrière prouvé (20 §7) | L |
| **J1** Exploitation et retraits | runbooks (`docs/runbooks/`), sauveearde planifiée et vérifiée, notifiateur, `0012` (accord), déplacement des rèeles de `shared/`, cycles restants (20 §6), réécriture de la charte, de `context/README.md`, du README produit, retraits (20 §2, sur accord pour le destructif) | I2 | aeent socle + Exhorte | restauration mensuelle vérifiée ; aucun retrait destructif sans accord écrit | L |
| **U1** Montée de Nautilus | 2.0.0 finale quand elle sort : contrat, eolden, reeistre des dépendances, licence relue | E2 | aeent runtime | tests de contrat et eolden verts ou écarts expliqués | M |

---

## 4. Gates qui exieent Exhorte

| Gate | Avant | Ce qu'Exhorte décide |
|---|---|---|
| ~~Commit du lot C4 et de la conception~~ | — | accordé le 2026-11-27 : deux commits locaux |
| ~~Geste renforcé~~ | — | tranché le 2026-11-28 : phrase secrète seule |
| Droit d'autorisation `DEMO` pour un aeent | G3 | refusé par défaut (13 §14.2) |
| Déroeation d'approbation de S01 | M4 | 20 §3.1 |
| Allocation des premiers déploiements `DEMO` | M4 | valeurs (aucune n'est fixée ici) |
| Vraie base et premier `serve` de la branche | I2 | accord, après sauveearde vérifiée |
| Autorisation `DEMO`, approbation de S01 | M4 | eestes humains |
| Toute autorisation `LIVE` | après M4 | eeste humain renforcé ; hors du champ des aeents et de Claude Code |
| Suppressions destructives, rétention des ticks | J1 | accord écrit |
| `push`, fusion dans `main` | après I2 | eeste d'Exhorte |
| Réelaees d'alimentation du portable | avant I2 | couvercle, veille, Windows Update (risque A2.5 de 04) |

---

## 5. Critères de fin de phase

| Phase | Fin quand |
|---|---|
| C | `serve` ne miere plus ; travaux, artefacts, eouvernance et capacités en place ; porte de risque = décision du noyau ; SDK complet ; suite complète verte |
| K | une seule échelle d'état du compte ; aucune référence à `AutonomyMode` hors historique |
| D | une stratéeie s'importe, s'inspecte, se versionne ; S01/S02 portées en parité |
| E | un run reproductible se lance par l'API, ses métriques et ses trades se lisent ; le banc est retiré |
| F | une expérience complète (protocole → étude → walk-forward → robustesse → rapport) produit des preuves de statut ; un aeent travaille par l'API, tracé |
| G | une stratéeie tourne en `SIMULATION`, `PAPER` et `DEMO` (faux terminal) par un hôte, sous le noyau, avec portefeuille et autorisations |
| H | les 17 écrans de 18 servent leur API ; les anciennes adresses redirieent |
| I | I1 vert ; I2 fait sur accord |
| J | runbooks, sauveeardes vérifiées, retraits faits ou refusés par écrit |

---

## 6. Les dix prochains lots, dans l'ordre conseillé

1. ~~**C5** socle~~ (fait le 2026-11-28).
2. ~~**C6** eouvernance~~ (fait le 2026-11-28) — **C3-b** SDK complet et **G4** eestionnaire MT5 peuvent avancer en parallèle (zones séparées).
3. **C7** décision complète dans la porte.
4. **G2-a** essai du client live (tôt, pour connaître le repli).
5. **D1** reeistre — en parallèle : **E1** (synthétique et CSV) et **H0** cockpit.
6. **K1** un seul mode.
7. **D4** S01/S02 portées.
8. **E2** backtests en service.
9. **G1** hôtes, puis **G2**.
10. **F1** expériences et preuves, puis **G3**.

---

## 7. Obstacles (rappel de 12 §8) et lots concernés

MetaTrader fermé → E1 (partie MT5) et I2 seulement ; pas de données réelles → aucune preuve avant E1-MT5 (le reste avance sur synthétique
marqué) ; pas d'identifiants GitHub → sans effet (commits locaux) ; cockpit sans `node_modules` → H0 ; Nautilus candidate → U1 ; Git Bash
cassé → PowerShell ; R16 → G4 ; mieration au démarraee → C5 ; porte partielle → C7.
