# 16 — Modèle de données et conception de la base

Date : 2026-11-26. Statut : **description et plan du schéma** (phase 4). Les migrations font foi ; ce document les décrit et fixe les
suivantes. Aucune migration n'est appliquée à la vraie base sans l'accord d'Exhorte (lot I2) et sans sauvegarde vérifiée.

---

## 1. Principes

1. **Un propriétaire par table.** Le schéma `public` est au noyau ; `research` à la plateforme non financière (bibliothèque, données,
   recherche, déploiements, travaux, agents) ; `governance` aux principaux et aux gestes ; `optuna` aux tables propres d'Optuna. Le nom
   `research` est gardé pour la plateforme entière : le renommer coûterait 89 tests pour un gain de nom.
2. **Ce qui sert de preuve est en ajout seul**, tenu par la base (déclencheurs `refuse_change` / `refuse_delete` de `0007`), pas seulement
   par le code. Une correction est une nouvelle ligne.
3. **Les tables du noyau ne sont pas référencées par clé étrangère depuis `research`** : la fixture des tests fait `TRUNCATE … CASCADE` sur
   `public`, qui atteindrait l'historique. Les liens vers le noyau (`account_id`, `command_id`) sont des identifiants vérifiés par les
   services ; les liens de `public` vers `research` (nouveaux, §4.3) sont des colonnes nullables vérifiées par déclencheur, sans clé
   étrangère.
4. **Le JSON est validé par le service** (modèles pydantic) ; la base vérifie ce qui est vital (statuts, partitions, empreintes, chemins
   relatifs, présence du manifeste).
5. **Pas de série volumineuse dans la base** : les jeux de recherche sont dans le catalogue Parquet, les sorties de runs dans le magasin
   d'artefacts ; la base garde les manifestes et les empreintes.
6. **Droits explicites.** `0007` n'a pas de `ALTER DEFAULT PRIVILEGES` : chaque migration déclare les droits de chacune de ses tables ;
   un test vérifie que toute table de `research` et `governance` a des droits déclarés pour chaque rôle (R28).
7. **Identifiants** : texte préfixé + ULID pour les nouvelles tables (15 §0) ; les identifiants existants gardent leur forme. `0007` accepte
   déjà des identifiants texte libres (sauf `strategy_id`, motif `[a-z0-9][a-z0-9_-]{0,62}`).
8. **Temps** : `timestamptz`, UTC. **Argent et volumes** des nouvelles tables : `numeric`. (`backtest_run.final_balance` de `0007` est en
   `double precision` : gardé, c'est un résumé ; le détail est dans les artefacts.)

---

## 2. Deux notions d'environnement (écart E5)

| Notion | Valeurs | Où | Sens |
|---|---|---|---|
| **Environnement du compte** | `DEMO`, `SIMULATED`, `LIVE` | `public.accounts.environment` | ce qu'est le compte chez le courtier ; `SIMULATED` = terminal simulé (`FakeMt5`), tests et développement |
| **Environnement du déploiement** | `BACKTEST`, `SIMULATION`, `PAPER`, `DEMO`, `LIVE` | `research.deployment.environment` | où et comment une version tourne (ADR 0049) |

Règle : un déploiement `DEMO` exige un compte d'environnement `DEMO`, un déploiement `LIVE` un compte `LIVE` ; un compte `SIMULATED` ne
porte jamais un déploiement `DEMO`/`LIVE`. Vérifié par le service au démarrage et à chaque intention, et par le déclencheur de §4.3. Dans le
code, les deux s'appellent `account_environment` et `deployment_environment` ; jamais `environment` seul dans un nouveau module.

---

## 3. Existant

### 3.1 Schéma `public` (migrations 0001–0006, appliquées à la vraie base)

| Table | Propriétaire | Clé | Politique d'écriture (aujourd'hui) | Rétention | Sort |
|---|---|---|---|---|---|
| `accounts` | Accounts | `account_id` | mise à jour (renommage, archivage) ; unique `(login, server)` hors archivés | permanente | gardée |
| `account_rule_versions` | Accounts / Risk | `version_id` → `accounts` | ajout seul (seul `cancelled_at` est posé) | permanente | gardée ; écriture = `finance:rules:write` + geste |
| `system_state` | Platform Core | clé | clé / valeur | — | gardée |
| `trade_intents` | Risk | `intent_id` | ajout | permanente | + colonnes de déploiement (§4.3) |
| `risk_decisions` | Risk | `decision_id` | ajout | permanente | + colonnes de déploiement (§4.3) |
| `execution_commands` | Execution | `command_id` (clé d'idempotence), `fingerprint` | état mis à jour par comparaison (`WHERE state = previous`) | permanente | + `deployment_id` (§4.3) |
| `command_transitions` | Execution | identité → `execution_commands` | ajout (convention) | permanente | **ajout seul tenu par la base** (§4.1) |
| `execution_reports` | Execution | `report_id` | ajout | permanente | gardée |
| `command_reconciliations` | Execution | `command_id` | mise à jour (upsert) | permanente | gardée |
| `position_opens`, `closed_trades`, `position_scans` | Positions | `(account_id, broker_position_id)` | ajout / upsert | permanente | gardées ; propriété par déploiement via la commande |
| `risk_lockouts`, `kill_switch_acks` | Risk | `lockout_id` | ajout + accusé | permanente | gardées |
| `trading_day_anchors`, `trading_week_anchors`, `provider_loss_references` | Risk / Providers | composites | ajout (`ON CONFLICT DO NOTHING`) | permanente | gardées |
| `trade_captures` | Journal | `(account, position, kind)` | écrit une fois (ADR 0010) | permanente | gardée |
| `setup_proposals`, `strategy_evaluations` | Strategy (historique) | composites | ajout | permanente | gardées en lecture après le portage de S01/S02 |
| `events` | Journal & Audit | `event_id` | ajout (`ON CONFLICT DO NOTHING`, convention) | permanente | **ajout seul tenu par la base** (§4.1) |
| `incidents` | Platform Core | `incident_id` | mise à jour (résolution) | permanente | gardée |
| `candles` (hypertable si TimescaleDB) | Market Data | `(symbol, timeframe, open_time)` | upsert | à définir | politique de compression (§4.5) |
| `ticks` (hypertable) | Market Data | pas de clé ; index `(symbol, ts)` | ajout | **non bornée aujourd'hui** | rétention 30 jours (§4.5) |
| `news_releases` | Market Data | `(release_id, scheduled_at)` | remplacement | — | gardée |
| `envelopes`, `legacy_execution_commands`, `account_settings`, `command_acks` | héritage .NET | — | plus écrites | — | suppression par `migrations/manual/` sur accord |
| `schema_migrations` (+ `schema_migrations_dotnet`) | migrateur | `version` | empreinte de chaque fichier ; un fichier modifié après application lève une erreur | permanente | gardée |
| `backtest_*`, `holdout_*` (vraie base seulement, absentes des migrations du dépôt) | série 1 | — | plus écrites | — | suppression sur accord, après sauvegarde (J1) ; à inventorier en I2 |

### 3.2 Schéma `research` (migration 0007, testée, non appliquée)

| Table | Clé | Liens | Verrous | Droits `tradingos_research` | Droits `tradingos_agent` |
|---|---|---|---|---|---|
| `strategy` | `strategy_id` (motif) | — | pas de suppression | INSERT | INSERT |
| `strategy_version` | `version_id` ; unique `(strategy_id, version_no)` | `strategy`, `parent_version_id` | **ajout seul** ; empreintes à 64 hex ; `artifact_path` relatif | INSERT (RLS : auteur `agent` ou `system`) | INSERT (RLS : auteur `agent`) |
| `strategy_version_status` | identité | `strategy_version` | ajout seul ; vue `strategy_version_current` | INSERT (RLS : ni `APPROVED`, ni `DEPLOYED`, ni `RETIRED`) | idem |
| `strategy_config` | `config_id` ; unique `(version_id, config_sha256)` | `strategy_version` | ajout seul | INSERT | INSERT |
| `dataset` | `dataset_id` | — | ajout seul ; `synthetic` obligatoire si source synthétique ; chemin relatif | INSERT | — |
| `dataset_partition` | `(dataset_id, partition)` | `dataset` | ajout seul ; ordre TRAIN < VALIDATION < FINAL_TEST | INSERT | — |
| `final_test_access` | identité ; unique `run_id` | partition, version, configuration | ajout seul ; motif non vide | INSERT | — |
| `experiment` | `experiment_id` | — | ajout seul ; hypothèse, protocole, essais prévus ≥ 1 | INSERT | INSERT |
| `optimization_study` | `study_id` | expérience, version, partition (TRAIN ou VALIDATION seulement) | pas de suppression | INSERT, UPDATE(statut, fin) | INSERT |
| `backtest_run` | `run_id` | expérience, étude, version, configuration, partition | pas de suppression ; `completed` ⇒ manifeste complet ; `FINAL_TEST` ⇒ accès enregistré avant, pas d'étude | INSERT, UPDATE(résultat) | INSERT (RLS : jamais `FINAL_TEST`, ni en lecture) |
| `deployment` | `deployment_id` | version, configuration | pas de suppression ; version, configuration, environnement et compte immuables ; `DEMO`/`LIVE` ⇒ version `APPROVED`/`DEPLOYED` ; `running` ⇒ autorisation valide du même niveau | INSERT, UPDATE(statut, allocation) — RLS : `BACKTEST`/`SIMULATION`/`PAPER` | idem |
| `deployment_authorization` | `authorization_id` | `deployment` | pas de suppression ; révocation une seule fois | — (propriétaire seul) | — |
| `deployment_event` | identité | `deployment` | ajout seul | — (écrit par le cœur) | — |

Ni l'un ni l'autre rôle n'atteint `public`. Les deux lisent tout `research` (sauf `FINAL_TEST` pour l'agent).

---

## 4. Migrations à venir

Numérotation **indicative tant qu'aucune n'est appliquée** ; une fois appliquée à la vraie base, une migration ne se réédite jamais
(empreinte vérifiée par le migrateur). Toutes sont **additives** ; aucune ne supprime ni ne renomme une colonne existante.

### 4.1 `0008_platform_foundation.sql` (lots C5, C6)

> **Partie 1 construite le 2026-11-28 (lot C5)**, testée sur base jetable, non appliquée à la vraie base : travaux, `dataset_status`,
> `experiment_conclusion`, schéma `optuna`, statuts resserrés, `events` et `command_transitions` en ajout seul. Précisions par rapport à
> ce qui suit : le nom d'un `kind` est contraint (`famille.nom[:variante]`) ; un travail terminé exige `finished_at` ; `dataset_status`
> n'est écrit que par le propriétaire ; `tradingos_research` ne met en file qu'au nom d'un agent ou du système, jamais d'un humain. Le
> schéma `governance` (décrit ci-dessous) vient avec le lot C6, dans une migration à part, **`0009_governance.sql`**, puisque `0008` est
> testée et commitée ; les suivantes sont renumérotées en conséquence le 2026-11-28 : agents `0010`, lien déploiement-exécution `0011`,
> rétention `0012`.

**Travaux**

```sql
CREATE TABLE research.job (
  job_id          text PRIMARY KEY,
  kind            text NOT NULL,
  payload         jsonb NOT NULL,
  status          text NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued','leased','succeeded','failed','cancelled','dead')),
  priority        integer NOT NULL DEFAULT 100,
  idempotency_key text NOT NULL,
  principal_kind  text NOT NULL CHECK (principal_kind IN ('human','agent','system')),
  principal_id    text NOT NULL,
  parent_job_id   text REFERENCES research.job (job_id),
  attempts        integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  max_attempts    integer NOT NULL DEFAULT 3 CHECK (max_attempts >= 1),
  lease_owner     text,
  lease_until     timestamptz,
  not_before      timestamptz,
  progress        jsonb NOT NULL DEFAULT '{}',
  result          jsonb,
  error           jsonb,
  correlation_id  text,
  created_at      timestamptz NOT NULL DEFAULT now(),
  started_at      timestamptz,
  finished_at     timestamptz,
  UNIQUE (kind, idempotency_key),
  CHECK ((status = 'leased') = (lease_owner IS NOT NULL AND lease_until IS NOT NULL))
);
CREATE INDEX job_ready  ON research.job (priority, created_at) WHERE status = 'queued';
CREATE INDEX job_leases ON research.job (lease_until)          WHERE status = 'leased';
-- pas de suppression (refuse_delete) ; la purge des travaux réussis de plus de 90 jours est un script manuel
```

Droits : `tradingos_research` SELECT, INSERT, UPDATE (statut, tentatives, bail, progression, résultat, erreur, horodatages) ;
`tradingos_agent` SELECT et INSERT, avec RLS : `principal_kind = 'agent'`, `principal_id = current_setting('tradingos.principal_id')`,
`priority >= 150`, `kind` dans la liste des travaux permis aux agents (`strategy.import`, `strategy.inspect`, `backtest.run`,
`study.run`, `robustness.run`, `report.render`, `data.import` hors `mt5`). Le cœur pose `tradingos.principal_id` par `SET LOCAL` en même
temps que le rôle.

**Statut des jeux** : `research.dataset_status` (identité, `dataset_id` → `dataset`, `status IN ('ARCHIVED','ACTIVE')`, acteur, motif,
horodatage) — ajout seul ; écrit par le propriétaire.

**RLS resserrée sur les statuts** : `0007` laisse `tradingos_agent` écrire `INSPECTED`, `BACKTESTED` et `VALIDATED`. Comme ces statuts
exigent des preuves vérifiées par le service (17 §1.3), `0008` restreint l'agent à `DRAFT` ; `tradingos_research` garde `INSPECTED` et
`BACKTESTED` (le worker les pose sur preuve), `VALIDATED` est posé par le propriétaire (le cœur, après contrôle des preuves).

**Conclusions d'expérience** : `research.experiment_conclusion` (identité, `experiment_id` → `experiment`, `verdict IN ('supported',
'refuted','inconclusive')`, `text`, `actor_kind`, `actor`, `is_proposal boolean` — vrai pour un agent, `recorded_at`) — ajout seul ;
INSERT pour les deux rôles (RLS : un agent n'écrit que des propositions).

**Schéma `governance`** — migration **`0009_governance.sql`** (lot C6) ; aucun droit pour `tradingos_research` ni `tradingos_agent`.
Geste renforcé = **phrase secrète seule** (décision du 2026-11-28) : pas de table WebAuthn.

| Table | Colonnes principales | Verrous |
|---|---|---|
| `principal` | `principal_id` (`human:exhorte`, `agent:agt_…`, `service:worker`), `kind`, `display_name`, `created_at`, `disabled_at` | pas de suppression |
| `capability_token` | `token_id`, `principal_id` → `principal`, `token_sha256` unique (un jeton est un secret aléatoire de 256 bits : son empreinte suffit, sans sel), `capabilities text[]` (non vide), `issued_at`, `expires_at` (> `issued_at`), `issued_gesture_id`, `revoked_at`, `revoked_by` | pas de suppression ; seule la révocation se modifie, une fois ; **déclencheur : refuse un jeton d'agent portant une capacité de la liste de refus** (la même liste que `governance/capabilities.py`, testée des deux côtés) |
| `owner_secret` | `principal_id` (clé), `passphrase_hash` (`scrypt$n$r$p$sel$empreinte`), `updated_at` | une ligne par humain ; mise à jour par le propriétaire seulement |
| `human_gesture` | `gesture_id`, `principal_id`, `op`, `target`, `payload_sha256`, `method = 'passphrase'`, `outcome IN ('verified','refused')`, `reason`, `issued_at`, `expires_at` | ajout seul ; les refus comptent pour le blocage (5 en 15 min) |
| `gesture_use` | `gesture_id` (clé → `human_gesture`), `used_at`, `used_by_op` | ajout seul ; **la clé primaire fait l'usage unique** |

**Schéma `optuna`** : `CREATE SCHEMA optuna` ; `USAGE, CREATE` pour `tradingos_research` ; Optuna y crée ses tables (`RDBStorage`,
`search_path=optuna`, hypothèse H5).

**Journaux du noyau en ajout seul** : déclencheurs ligne à ligne qui refusent `UPDATE` et `DELETE` sur `public.events` et
`public.command_transitions`, **après** vérification qu'aucun code ne les modifie (une recherche `UPDATE events` / `DELETE FROM events` dans
le dépôt fait partie du lot). `TRUNCATE` reste au seul propriétaire (la fixture des tests l'utilise). `risk_decisions` et `trade_intents`
suivront au lot G3 si la même vérification le permet (la colonne `consumed_by_command_id` sera alors la seule modifiable, une fois).

### 4.2 `0010_agents.sql` (lot F3)

| Table | Colonnes principales | Verrous | Droits agent |
|---|---|---|---|
| `research.agent` | `agent_id`, `name` unique, `principal_id` (texte, pas de clé étrangère inter-schéma), `current_profile_id`, `owner`, `created_at`, `disabled_at` | pas de suppression | SELECT (RLS : soi-même) |
| `research.agent_profile` | `profile_id`, `agent_id` → `agent`, `version_no`, `spec jsonb` (modèle, consignes, outils, budget), `spec_sha256`, `created_at` | ajout seul | SELECT (soi-même) |
| `research.agent_task` | `task_id`, `agent_id`, `parent_task_id`, `goal`, `inputs jsonb`, `budget jsonb`, `status IN ('proposed','accepted','running','awaiting_human','done','failed','rejected','cancelled')`, `created_by_kind`, `created_by`, `correlation_id`, `result jsonb`, `proposals jsonb`, `created_at`, `updated_at` | pas de suppression | SELECT (soi-même) ; INSERT de sous-tâches `proposed` |
| `research.agent_task_status` | identité, `task_id`, `status`, `actor_kind`, `actor`, `note`, `recorded_at` | ajout seul | — |
| `research.agent_action` | `action_id`, `task_id`, `agent_id`, `tool`, `capability`, `request_sha256`, `request_summary jsonb` (≤ 8 Kio), `response_status`, `response_summary jsonb`, `objects text[]`, `job_ids text[]`, `started_at`, `finished_at` | ajout seul ; **écrit par le cœur seulement** | SELECT (soi-même) |

### 4.3 `0011_deployment_execution_link.sql` (lots G2, G3)

| Changement | Détail | Pourquoi |
|---|---|---|
| `public.trade_intents` + `deployment_id text`, `strategy_version_id text`, `risk_fraction numeric` (nullables) | `NULL` = stratégie historique du cœur | traçabilité de l'intention |
| `public.risk_decisions` + `deployment_id text`, `binding text`, `consumed_by_command_id text UNIQUE` | une décision sert une commande au plus | invariant « décision non consommée » (15 §1.12) |
| `public.execution_commands` + `deployment_id text` + index | — | propriété des positions, sorties limitées au déploiement |
| Déclencheur sur `public.execution_commands` (INSERT) | si `deployment_id` n'est pas nul : le déploiement existe, est `DEMO` ou `LIVE`, et son compte est celui de la commande ; sinon refus | **aucun remplissage simulé dans le journal d'un compte** (ADR 0041), tenu par la base |
| `research.deployment` + `priority integer NOT NULL DEFAULT 100`, `instruments text[] NOT NULL DEFAULT '{}'`, `host_kind text CHECK (host_kind IN ('process','container'))` | — | portefeuille, hébergement |
| `research.deployment_state` | `(deployment_id, seq)` clé, `state jsonb` (≤ 1 Mio), `state_sha256`, `schema_version`, `saved_at` | ajout seul ; les 50 derniers gardés (purge manuelle) |
| `research.paper_fill` | `fill_id`, `deployment_id`, `client_order_id`, `instrument`, `side`, `qty numeric`, `price numeric`, `commission numeric`, `ts`, `position_ref` | ajout seul ; RLS : déploiement `PAPER` seulement |

### 4.4 `0012_market_retention.sql` (lot J1)
Si TimescaleDB est présente : politique de rétention de 30 jours sur `ticks`, compression des segments de `candles` de plus de 30 jours.
**Sur accord** (c'est une suppression de données de marché live ; les jeux de recherche, eux, sont dans le catalogue).

### 4.5 Procédure d'application (remplace l'application au démarrage, 13 A9)
1. `python -m trading_os db status` liste ce qui attend.
2. `python -m trading_os db migrate` : sauvegarde `pg_dump` **vérifiée** (restauration d'essai), puis migrations, chacune dans sa
   transaction, sous verrou consultatif (existant).
3. `serve` refuse de démarrer (`migration_pending`) tant qu'une migration attend.
4. Sur la vraie base : seulement sur accord d'Exhorte (lot I2), la première fois `0007` à `0011` ensemble ou une par une, selon ce qui est
   construit.

---

## 5. Entités, de bout en bout

| Entité | Table(s) | Identifiant | Relations | Contraintes et index clés | Historique et modification | Suppression | Qui écrit | Rétention |
|---|---|---|---|---|---|---|---|---|
| Données de marché live | `candles`, `ticks`, `news_releases` | composites | `symbol` | index `(symbol, ts)` | upsert / ajout | rétention des ticks (§4.4) | cœur | ticks 30 j ; bougies permanentes (compressées) |
| Données de recherche | `research.dataset`, `dataset_partition`, `dataset_status` + catalogue | `ds_…` | partitions ; runs | empreinte du contenu ; chemin relatif ; partitions ordonnées | immuable ; archivage par historique | jamais pour un jeu référencé | workers | tant qu'un run le cite |
| Comptes | `accounts`, `account_rule_versions` | `account_id`, `version_id` | règles → compte | unique `(login, server)` | règles en ajout seul | archivage | cœur (humain) | permanente |
| Risque | `trade_intents`, `risk_decisions`, `risk_lockouts`, ancres | `intent_id`, `decision_id` | décision → intention ; commande → décision | décision consommée une fois (§4.3) | ajout | non | cœur | permanente |
| Stratégies et versions | `research.strategy`, `strategy_version`, `strategy_version_status` | `strategy_id`, `ver_…` | version → stratégie, parent | empreintes ; unique `(strategy_id, version_no)` | versions et statuts en ajout seul | non | cœur, workers, agents (RLS) | permanente |
| Configurations | `research.strategy_config` | `cfg_…` | → version | unique `(version_id, config_sha256)` | ajout seul | non | idem | permanente |
| Expériences | `research.experiment`, `experiment_conclusion` | `exp_…` | runs, études | essais prévus ≥ 1 | ajout seul ; la conclusion est une ligne à part (`experiment_conclusion`), une proposition d'agent reste marquée comme telle | non | cœur, agents (proposition) | permanente |
| Backtests | `research.backtest_run` (+ artefacts `runs/<run_id>/`) | `run_…` | version, configuration, partition, expérience, étude | `completed` ⇒ manifeste ; `FINAL_TEST` ⇒ accès | statut et résultat posés une fois par le worker | non | workers | permanente (artefacts : tant que la version n'est pas retirée et pas citée) |
| Études | `research.optimization_study` + schéma `optuna` | `study_…` | expérience, version, partition | TRAIN/VALIDATION seulement | statut | non | workers | permanente |
| Résultats et rapports | artefacts + `backtest_run.summary` | empreinte | run | empreinte vérifiée | immuables | non | workers | idem |
| Déploiements | `research.deployment`, `deployment_event`, `deployment_state` | `dep_…` | version, configuration, compte | immuables sur l'essentiel ; `DEMO`/`LIVE` ⇒ `APPROVED` | événements en ajout seul ; statut et allocation modifiables (allocation `DEMO`/`LIVE` : humain) | non | cœur | permanente |
| Autorisations | `research.deployment_authorization` | `auth_…` | → déploiement | échéance > octroi ; révocation une fois | non modifiable sauf révocation | non | propriétaire seul (geste humain) | permanente |
| Ordres (commandes) | `execution_commands`, `command_transitions`, `execution_reports`, `command_reconciliations` | `command_id` | → décision, → déploiement | idempotence ; transitions légales ; déclencheur de §4.3 | transitions en ajout seul | non | cœur | permanente |
| Positions | `position_opens`, `closed_trades`, `position_scans` | `(account_id, broker_position_id)` | → commande (trace) | — | ajout / upsert | non | cœur | permanente |
| Remplissages paper | `research.paper_fill` | `fill_…` | → déploiement `PAPER` | RLS | ajout seul | non | cœur | permanente |
| Événements | `events` | `event_id` | `correlation_id` | unique | ajout seul (§4.1) | non | cœur | permanente |
| Travaux | `research.job` | `job_…` | parent | unique `(kind, idempotency_key)` | statut | non (purge manuelle > 90 j des réussis) | cœur, workers, agents (RLS) | 90 j pour les réussis |
| Agents | `research.agent`, `agent_profile` | `agt_…` | profils | nom unique | profils en ajout seul | non | cœur (humain) | permanente |
| Tâches | `research.agent_task`, `agent_task_status` | `task_…` | → agent, parent | — | statut + historique en ajout seul | non | cœur, agents (sous-tâches) | permanente |
| Actions | `research.agent_action` | `act_…` | → tâche | taille des résumés bornée | ajout seul | non | **cœur seulement** | permanente |
| Audit | `events`, `governance.human_gesture`, `gesture_use`, `research.final_test_access`, `agent_action`, `deployment_event`, `command_transitions` | — | — | — | ajout seul | non | cœur | permanente |
| Principaux et jetons | `governance.*` | `tok_…`, `ges_…` | jeton → principal | jeton haché ; liste de refus en base | révocation une fois | non | propriétaire | permanente |

---

## 6. Diagramme des relations (plateforme)

```mermaid
erDiagram
  STRATEGY ||--o{ STRATEGY_VERSION : a
  STRATEGY_VERSION ||--o{ STRATEGY_VERSION_STATUS : "historique"
  STRATEGY_VERSION ||--o{ STRATEGY_CONFIG : a
  STRATEGY_VERSION ||--o| STRATEGY_VERSION : parent
  DATASET ||--o{ DATASET_PARTITION : découpe
  DATASET ||--o{ DATASET_STATUS : historique
  DATASET_PARTITION ||--o{ FINAL_TEST_ACCESS : "FINAL_TEST seulement"
  EXPERIMENT ||--o{ EXPERIMENT_CONCLUSION : conclut
  EXPERIMENT ||--o{ OPTIMIZATION_STUDY : contient
  EXPERIMENT ||--o{ BACKTEST_RUN : contient
  OPTIMIZATION_STUDY ||--o{ BACKTEST_RUN : essais
  STRATEGY_CONFIG ||--o{ BACKTEST_RUN : paramètre
  DATASET_PARTITION ||--o{ BACKTEST_RUN : lit
  STRATEGY_CONFIG ||--o{ DEPLOYMENT : déploie
  DEPLOYMENT ||--o{ DEPLOYMENT_AUTHORIZATION : autorise
  DEPLOYMENT ||--o{ DEPLOYMENT_EVENT : journal
  DEPLOYMENT ||--o{ DEPLOYMENT_STATE : état
  DEPLOYMENT ||--o{ PAPER_FILL : "PAPER"
  JOB ||--o{ JOB : enfants
  AGENT ||--o{ AGENT_PROFILE : versions
  AGENT ||--o{ AGENT_TASK : reçoit
  AGENT_TASK ||--o{ AGENT_ACTION : journal
```

Liens vers le noyau, sans clé étrangère (vérifiés par service ou déclencheur) : `deployment.account_id → public.accounts`,
`public.execution_commands.deployment_id → research.deployment`, `public.risk_decisions.deployment_id`, `public.trade_intents.deployment_id`.

---

## 7. Magasins hors base

| Magasin | Organisation | Manifeste en base | Règles |
|---|---|---|---|
| Catalogue `var/catalog/<dataset_id>/` | Parquet simple (zstd), un fichier par jour UTC, plus `manifest.json` (empreinte, colonnes, lignes) ; **écart du lot E1** : pas de `ParquetDataCatalog` Nautilus, pour garder la frontière de l'ADR 0050 — le moteur convertit à la lecture (E2) | `research.dataset` (`content_sha256`, `quality`, `source_detail`, fuseau, nombre de lignes, bornes) | écrit une fois ; jamais modifié ; partitions de recherche = fenêtres de dates sur un même jeu |
| Artefacts de stratégie `var/artifacts/strategies/<sha256>/` | copie de l'arbre retenu à l'import (ou du dossier maison au moment de l'enregistrement) | `strategy_version` (`code_sha256`, `dependencies_sha256`, `manifest`, `artifact_path`) | lecture seule ; l'empreinte couvre chemins et contenus (`code_hash`, existant) |
| Sorties de runs `var/artifacts/runs/<run_id>/` | `orders`, `fills`, `positions`, `equity`, `decisions` en Parquet + `result.json` | `backtest_run.manifest` (dont les empreintes des fichiers) | écrites par le worker après validation ; jamais par l'exécuteur directement dans ce dossier |
| Rapports `var/artifacts/reports/` | HTML, Markdown, JSON | travail `report.render` | reconstructibles |

### 7.1 Manifeste d'un run (contenu minimal, `schemaVersion = 1`)
`engine{name, version}`, `platform{os, python, arch}`, `strategy{versionId, codeSha256, depsSha256, manifestSha256, class}`,
`config{configId, sha256, params}`, `data{datasetId, contentSha256, partition, window, mode}`, `instrument{symbol, brokerSymbol, spec}`,
`venue{…}`, `costs{commission, swap, slippage, latency, ambiguousBar}`, `risk{profileSha256, allocation}`, `seed`, `notModelled[]`,
`warnings[]` (`bars_mode`, `synthetic_data`, `low_sample`), `outputs{name: sha256}`. Le `manifest_sha256` est l'empreinte du JSON canonique
de cet objet. **Deux runs de même manifeste doivent donner les mêmes sorties** (test golden).

---

## 8. Index et performance

Volumétrie attendue sur le poste : des milliers de versions et de runs, des dizaines de milliers d'essais d'optimisation, quelques
centaines de déploiements ; aucune table de `research` ne dépasse quelques millions de lignes. Index à créer avec les migrations :
`backtest_run (version_id, status)`, `backtest_run (experiment_id)`, `backtest_run (study_id)`, `strategy_version (strategy_id, version_no)`
(unique, existant), `deployment (environment, status)`, `deployment (account_id) WHERE account_id IS NOT NULL`, `deployment_event
(deployment_id, occurred_at)`, `agent_action (task_id, started_at)`, `job` (§4.1), `execution_commands (deployment_id)`. Les requêtes
d'analytique lisent les Parquet des artefacts (Polars), pas la base.

---

## 9. Rétention et nettoyage

| Donnée | Règle | Qui décide |
|---|---|---|
| Historique financier (`public`, sauf ticks) | jamais supprimé | — |
| Ticks live | 30 jours (§4.4) | Exhorte (accord du lot J1) |
| Jeux de recherche non référencés | supprimables après archivage | Exhorte |
| Artefacts d'une version `RETIRED` sans run cité ni déploiement | supprimables | Exhorte |
| Travaux réussis | 90 jours | automatique (script) |
| États sauvegardés de déploiement | 50 derniers par déploiement | automatique |
| Images Docker de versions retirées | supprimables | automatique (`docker image prune` filtré par étiquette) |
| Sauvegardes | 14 quotidiennes + 8 hebdomadaires | automatique ; copie hors poste : Exhorte |
