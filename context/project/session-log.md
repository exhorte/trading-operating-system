# Journal de session

Append-only, la plus récente en haut. Une entrée par session, courte — le
détail vit dans la fiche de chaque outil (`context/product/tools/*.md`) et
dans `git log`. Voir ADR 0008 pour ce que ce fichier est et n'est pas.

---

## 2026-12-05 (**lot K1-b : le cockpit et le runbook sans échelle**)

- Branche poussée (`9db0f71..1df0bc3`, K1-a en ligne).
- Cockpit : règles du compte (le plafond n'est plus décrit ; il est reporté tel quel, sans effet), centre système et journal en « état », « Pourquoi pas de trade ? » sous l'opération `account_state_why_no_trade`, commentaires et aides relus.
- Runbook : « Démarrer, arrêter et reprendre » réécrit (deux états, démo `AUTONOMOUS`, réel `HALTED` jusqu'à reprise, routes `410`, réglages lus sans effet) ; `autonomy-modes.md` marqué remplacé pour l'échelle.
- Trouvé : le commit K1-a poussé avait un test vitest rouge (un message changé après le dernier `vitest run`) ; corrigé ici.

---

## 2026-12-05 (**lot K1-a : un seul mode, AUTONOMOUS ou HALTED**)

- Décisions d'Exhorte avant de construire : démo `AUTONOMOUS` au démarrage, compte réel `HALTED` tant qu'une personne ne l'a pas repris dans le processus (phrase secrète) ; un seul état par processus (celui du compte actif) ; deux lots, K1-a (cœur) puis K1-b (cockpit).
- `domain/account_state/` et `AccountStateService` remplacent l'échelle, le bail, le plafond et la promotion ; superviseur sans `DISARM` (un défaut bloque les entrées) ; démarrage sans cible ; pilote « rattacher et tenir ».
- API : `/api/accounts/{id}/state|halt|resume` (geste renforcé) ; routes de l'échelle en `410 gone` ; `/api/autonomy/halt` et `/state` en alias jusqu'à J1 ; événement `account.state_changed`. `TRADING_MODE`, `AUTOPILOT_TARGET`, `maxMode` lus sans effet (journal, santé, `doctor`).
- Trouvé en route : deux collisions de noms de schémas (`AccountStatus` des comptes, `AccountState` de l'instantané WebSocket) cassaient `gen-types` : renommés `AccountStateStatus` et `AccountLiveState`. Un ordre envoyé par une personne en `AUTONOMOUS` est enregistré `confirm`.
- Cockpit : état `AUTONOMOUS`/`HALTED`, écran Démarrage sans échelon (démarrer, arrêter, reprendre par geste). Reste K1-b : passe complète, runbook.

---

## 2026-12-05 (**lot H0 : le socle du cockpit**)

- Branche poussée (`674cdfc..45cc02f`, E1 en ligne). `npm ci` dans le worktree ; lightweight-charts 5.3.0 et ECharts 6.1.0 épinglés ; jsdom et Testing Library en dépendances de test.
- Navigation en quatre espaces et un centre (18 §2.1) avec les seuls écrans existants ; graphiques (mention TradingView visible, couleurs par jetons), badges (environnement et autorisation toujours ensemble), `DataTable` + `useCursorList`, `useJob`.
- Geste renforcé dans le cockpit : `lib/gestures` (empreinte des octets exacts envoyés, en-tête `X-TradingOS-Gesture`) et `gesture-dialog` ; branché sur le formulaire des règles du compte, que le cœur refusait depuis C6.
- Trouvé en route : D1 avait donné deux modèles `VersionStatus` ; les types générés renommaient celui des comptes et `tsc` cassait. Celui des stratégies s'appelle `StrategyVersionStatus` ; un test refuse désormais un type nommé d'après son module.
- Vérifié : `tsc`, `eslint`, vitest 264, `next build`. Non vérifié dans un navigateur contre le vrai cœur.

---

## 2026-12-04 (**lot E1 : le Data Center, sans MetaTrader**)

- `platform/data/` : connecteurs `synthetic` (marche aléatoire à graine, seulement marché ouvert), `csv` (dont l'export MT5) et `parquet` ; normalisation UTC ; contrôle qualité au fil de l'eau (`fail` ⇒ pas de jeu) ; calendrier New York (rollover 17 h, week-end) ; catalogue Parquet par jour + manifeste et empreinte, fichiers en lecture seule, quota disque (`research_catalog_quota_gb`).
- Import = travail `data.import` (worker de recherche, rôle `tradingos_research`) ; même contenu = même jeu ; synthétique marqué et refusé comme preuve (`synthetic_data_not_evidence`). Partitions d'une personne, une fois, dans l'ordre ; aperçu jamais dans `FINAL_TEST`.
- API `/api/data` (10 routes). Écart : pas de `ParquetDataCatalog` Nautilus (frontière ADR 0050), noté en 16 §7 et REUSE_DECISIONS.
- Reste E1-MT5 (connecteur `mt5`, `/data/instruments`) : MetaTrader fermé.

---

## 2026-12-04 (**lot D1 : le registre des stratégies**)

- `platform/strategies/` : un dossier de stratégie devient un artefact immuable (`var/artifacts/strategies/<sha256>/`) ; manifeste lu
  sur la copie, schéma des paramètres extrait dans un **processus enfant** (`-I -B`, délai) : le code d'une stratégie ne tourne pas
  dans le cœur. Même code = même version (verrou consultatif par stratégie), version créée `DRAFT` par son auteur.
- Échelle des statuts dans `lifecycle.py` ; `APPROVED` = `strategy:approve` + geste renforcé, consommé seulement si la transition est
  permise ; `RETIRED` = `strategy:retire` ; `VALIDATED` refusé `evidence_missing` jusqu'aux lots E ; les statuts de preuve sont
  enregistrés par les services (`record_status`), jamais par un agent.
- Configurations : `jsonschema` contre le schéma stocké (déclaré dans `pyproject.toml`, REUSE_DECISIONS), défauts complétés,
  `config_sha256` identique à celui du SDK.
- API 15 §6.2 : 9 routes (`api/routes/strategies.py`), capacités déclarées, types du cockpit régénérés ;
  `python -m trading_os strategies register-builtin` (le gabarit seulement s'il est nommé).
- Vérifié : suite complète **4 419 passés, 16 ignorés** ; ruff et mypy propres. Acceptation sur `_template` (S01 attend D4).

Pas fait : import, inspection, source, diff, déclaration de licence (D2, D3) ; aucun enregistrement dans la vraie base.

Prochain : E1 (données synthétiques et CSV) et H0 (cockpit), puis K1 (un seul mode) et D4 (S01 et S02 portées).

---

## 2026-12-02 (**lot C3-b : le SDK complet des stratégies**)

- `platform/sdk/params.py` (`StrategyParams` figé, schéma JSON, empreintes, hors bornes refusé `params_invalid`) et `manifest.py`
  (`strategy.toml` lu strictement, durée de chauffe ISO 8601, dépendances épinglées et hachées, `load_entrypoint` qui refuse de mêler
  deux artefacts) — tous deux lisibles sans Nautilus (test d'architecture).
- `TradingOsStrategy` : paramètres validés à la construction, `enter(…, exit_plan=, risk_fraction=, tag=)` (stop et cible du mauvais
  côté refusés sans ordre), `ExitPlan` (cible et/ou durée maximale ; sans cible, le stop est posé au remplissage), `exit()` et
  `move_stop()` (jamais plus loin du prix, une seule sortie en vol, refus codés, journal `management`), état JSON ≤ 1 Mio avec version de
  schéma, vue du compte injectable (`AccountView` ; `EngineAccountView` compte désormais toutes les positions ouvertes du compte).
  Porte de risque : `risk_fraction` appliquée après les plafonds (`strategy_risk_fraction`).
- `python/strategies/_template` (croisement de moyennes, **squelette, pas une stratégie à exploiter**), test « une stratégie n'importe
  que le SDK ». Contrat 15 §2, §8, §9 aligné.
- **Réparé** : `docs/strategy-platform/21_IMPLEMENTATION_MASTER_PLAN.md` avait été abîmé au commit du lot C6 (`237c23e`) — chaque « g »
  remplacé par « e ». Reconstruit depuis `e1a5cdb` plus les deux vrais changements de C6 (vérifié : la reconstruction, abîmée de la même
  façon, redonne exactement le fichier commité). Aucun autre fichier de ce commit n'était touché.

**Lot G4 (gestionnaire de terminaux MT5), même jour** :
- `infrastructure/mt5/terminal_manager.py` : table des processus Windows (Toolhelp, `ctypes`, sans dépendance) et règle A10 appliquée
  **dans le worker** autour de chaque `initialize` : sans MetaTrader ouvert (au chemin du compte), refus `terminal_not_running` et le
  paquet n'est même pas appelé ; tout `terminal64.exe` descendant du worker est fermé aussitôt et l'appel échoue `terminal_orphaned`
  (R16). La sonde du lanceur passe par le même worker (R27).
- Codes transmis par le répartiteur, refus nommés dans `Mt5Client.connect`, constat du superviseur du même nom (entrées bloquées,
  nouvel essai), code de la dernière erreur gardé par `AccountService.last_error_code`.
- R26 : seul `POST /api/accounts/{id}/connect` (une personne) et la découverte peuvent connecter le terminal à un compte
  (`may_switch_account`, `by_person`). **Changement de comportement** : le pilote, le superviseur et la séquence de démarrage ne
  passent plus le mot de passe du coffre ni ne demandent de changement de compte ; un terminal sur un autre compte est refusé.
- Non éprouvé contre un vrai MetaTrader (fermé) ; tests avec une fausse table et un faux paquet, plus une lecture réelle de la table.

C3-b et G4 commités ensemble (`6b81f7a`, local), suite complète verte (4159 réussis, 16 ignorés).

**Lot C7 (décision complète dans la porte), même jour** :
- `platform/engine/context.py` : le `TradingContext` que le cœur construirait, depuis l'instantané simulé (positions ouvertes et leurs
  stops, risque ouvert et corrélé, transactions du jour, série de pertes) ; ce qui ne se rejoue pas est listé dans `NOT_MODELLED`
  (calendrier, connexion, agent, interrupteurs, règles du fournisseur, symboles permis) ; fenêtres, plafond de spread et N8 rejoués
  seulement si `SimulatedAccountRules` les donne.
- `LocalRiskGate` n'a plus de logique propre : il appelle `domain/risk/decision.decide`, la fonction de `RiskService.review`. L'allocation
  et la fraction de risque de la stratégie sont deux `RiskInputs.extra_caps` (dans le minimum, jamais une hausse). Refus `locked:`,
  `allowance:`, `sizing:` (termes de l'ordre) et nouveau `check:` ; `EntryDecision.reasons` et `.decision` gardent tout.
  **Changements de comportement en backtest** : porte de coût (0,25 par défaut), cible du mauvais côté, risque ouvert et corrélé *après*
  l'entrée, dimensionnement sur min(solde, équité), allowance arrondie au plancher après la fraction.
- Parité P1 : 200 situations tirées (83 approbations, 13 sortes de refus), mêmes approbation, volume et raisons que `decide` sur le
  contexte du cœur — **transcrit de `RiskService._build`**, pas le service en base. Test moteur : une 2ᵉ entrée refusée
  `open_risk_too_high` parce que la 1ʳᵉ est vue avec son stop.

Pas fait : vraie base. Branche poussée sur demande d'Exhorte (`237c23e..7fbc556`).

**Lot G2-a (essai du client live), même jour** : `DataClient` et `ExecutionClient` Python dans un `LiveNode` rc9 sous Windows, contre un
faux cœur dans un processus séparé (lignes JSON sur un tuyau), avec le vrai `TradingOsStrategy` : entrée avec cible (liste de 3 ordres),
remplissage, position, sortie, enfants annulés ; refus du cœur reçu comme `OrderRejected` avec sa raison ; `PAPER` par le client `Sandbox`
de Nautilus sur les cotations du tuyau. **H1 et H2 vraies, aucun repli** (rapport 22). L'essai est le test de contrat
`test_live_client_contract.py` (clients d'essai dans `tests/support/`, pas en production). Appris : `on_quote`, `client_order_ids()`,
`add_simulated_exec_client` avec un modèle de frais, panique Rust = processus tué (un hôte par processus). Reste à G2 : réconciliation,
protocole réel, remplissage des stops.

Prochain : D1 (registre), avec E1 et H0 en parallèle.

## 2026-11-28 (**lot C6 : la gouvernance**)

Décision d'Exhorte : le geste renforcé est **la phrase secrète seule** (ADR 0052, documents mis à jour, `e1a5cdb`). Puis, sur la branche :
- Migration `0009_governance.sql` : principaux, jetons (empreinte seule, liste de refus des agents tenue aussi par un déclencheur,
  révocation une fois), phrase hachée (`scrypt`), gestes et usage unique ; aucun droit pour les deux rôles de `0007`.
- `governance/` : capacités (catalogue complété : `read:market`, `read:system`, `finance:accounts:write`, `finance:execution:submit`,
  `finance:risk:evaluate`, `governance:gesture`, `governance:passphrase`), principaux, phrase, jetons, service.
- API : chaque opération déclare sa capacité (`x-capability`), vérifiée avant toute lecture (route non déclarée = refusée) ; jetons
  d'agents `tosa_…` sans `Origin` (refusés avec une origine étrangère) ; leurs requêtes sous `tradingos_agent` (variable de contexte du
  pool) ; routes `/api/governance/*` ; geste exigé sur `POST /api/accounts/{id}/rules` ; un jeton s'émet au terminal (`governance issue-token`, après la phrase), jamais par l'API (invariant des secrets).
- CLI `governance set-passphrase` / `status` / `issue-token`. Types du cockpit régénérés.
- Conséquence connue : le formulaire des règles du cockpit est refusé (`gesture_required`) jusqu'au dialogue de geste du lot H0.

Pas fait : vraie base, `serve`, `push`. Prochain : C3-b (SDK complet) et G4, puis C7.

## 2026-11-27 et 28 (**lot C5 : le socle de la plateforme**)

Sur l'accord d'Exhorte (« oui, lance C5 »), après les commits du lot C4 (`ecbb4a1`) et de la conception (`e64873a`) :
- `serve` ne migre plus : il refuse de démarrer (`migration_pending`) si une migration attend ou a dérivé ; `db migrate` exige
  `--backup <pg_dump -Fc>` (archive contrôlée : présente, non vide, signature `PGDMP`, moins de 6 h) ou `--no-backup "<raison>"` ; le
  lanceur passe la sauvegarde qu'il vient de prendre (`e7c1b8c`).
- Migration `0008` partie 1 : `research.job`, `dataset_status`, `experiment_conclusion`, schéma `optuna`, statuts au-dessus de `DRAFT`
  retirés aux agents (et `VALIDATED` aux workers), `events` et `command_transitions` en ajout seul. Trois tests de `0007` adaptés.
- `runtime/jobs/` (types, file, worker, fenêtres de calme), `python -m trading_os worker` sous le rôle `tradingos_research`, priorité
  basse ; `ArtifactStore` (jonctions et liens refusés) ; `shared/hashing.py` ; identifiants ULID ; `transaction(role=…)` (H4 vérifiée) ;
  tests d'architecture « noyau indépendant » et « aucun cycle nouveau » (25 cycles connus figés) ; `pandas` déclaré.
- La gouvernance aura sa migration `0009` ; agents, lien et rétention deviennent `0010`, `0011`, `0012`.
- Constat : Docker Desktop était arrêté ; PostgreSQL 19 local suffit aux tests (grappe jetable de la suite).

Pas fait : aucune migration de la vraie base, aucun redémarrage du cœur, aucun `push`. Prochain lot : C6 (gouvernance).

## 2026-11-26, soir (**conception intégrale de la plateforme : documents 12 à 21, ADR 0051 à 0053**)

Mission d'Exhorte « Conception intégrale de la nouvelle plateforme Trading OS » : concevoir tout le système avant de poursuivre D1, D2…
Aucun code modifié ; tests de la plateforme et de `0007` relancés (109 passés).

Fait, sur la branche `feat/strategy-platform` :
- État de référence vérifié (12) : 3 commits locaux, lot C4 non commité, 0007 non appliquée. Constats : **le premier `serve` sur la branche
  appliquerait `0007`** (le cœur migre au démarrage) ; **la porte de risque de la plateforme n'est pas la décision du noyau** (portes
  manquantes en backtest) ; le README d'état cité par le HANDOFF n'existe pas.
- Architecture complète (13), arborescence (14), contrats (15 : ports, SDK, protocole des hôtes sur tuyaux, travaux, API, événements,
  erreurs), données (16 : migrations `0008`–`0011`), parcours (17), cockpit à 17 écrans (18), sécurité et gouvernance (19), migration (20),
  plan maître (21, remplace le tableau des lots de 10).
- ADR **0051** (processus, protocole des hôtes, file de travaux dans PostgreSQL, plus de migration au démarrage), **0052** (principaux,
  capacités, geste humain renforcé ; mécanisme réservé à Exhorte), **0053** (aperçu / décision qui fait foi, portefeuille dans le noyau).

Pas fait : aucun commit (C4 et conception attendent la réponse d'Exhorte), aucun lot de code, vraie base et `main` non touchées.
Prochain lot : C5 (socle).

## 2026-11-26 (**plateforme de stratégies : phases A et B, fondations C ; moteur principal NautilusTrader v2**)

Directive d'Exhorte « Master Directive — Radical Platform Transformation » et ses trois consignes : comparer réellement les moteurs, un seul
moteur principal plus des adaptateurs, autonomie des agents séparée de l'autorité financière.

Fait, sur la branche `feat/strategy-platform` (worktree `trading-operating-system-platform`) :
- Revue des ADR visés (08).
- Recherche open source : 41 dépôts lus par l'API GitHub, versions lues sur PyPI, registre, licences, décisions (`docs/opensource/`).
- Essai de NautilusTrader **v1.231 et v2.0.0rc9** sur ce poste, avec des cotations synthétiques de l'or et notre Risk Engine qui décide
  dans le moteur. La v2 est 8 fois plus rapide et reproductible.
- ADR **0046 à 0050** ; 0001, 0002, 0005 et 0026 remplacés ; 0036, 0037, 0041, 0044 et 0045 amendés ou complétés.
- `CLAUDE.md` et `AGENTS.md` réécrits ; architecture cible v2 (09), plan v2 (10), état des livrables (11).
- Code : `trading_os/platform/` — frontière moteur (instrument ↔ `Cfd`, porte de risque, backtest reproductible, manifeste),
  `TradingOsStrategy` (la stratégie ne choisit jamais la taille ; une exception de rappel fait échouer le backtest). 20 tests verts,
  `mypy` et `ruff` propres.

Pas fait : la vraie base n'est pas touchée, l'application est arrêtée (demande du 25/11), aucun ordre, aucun `push`.

Demande d'Exhorte (prompt maître « Transformation radicale de Trading OS ») : commencer exclusivement par la Phase 0. Fait : audit du code réel,
analyse des écarts, architecture cible, plan de migration en lots L0–L19, revue des risques, analyse des six projets de référence (licences vérifiées
par l'API GitHub), matrice des fonctionnalités, décisions D1–D16 — `docs/strategy-platform/00…07`. **Bloquant** : la mission contredit les ADR
0001, 0002, 0005 et 0026 et touche 0041, 0044, 0045 (D1 à D7 à trancher). Constaté en lecture : `agentsConnected: 0` depuis le redémarrage de
MetaTrader à 17:35 (Paris). Aucun test rejoué, aucun commit, aucun processus touché.

## 2026-11-22 (**poste réinstallé : code, base et environnement restaurés ; aucun changement de code**)

Demande d'Exhorte : après la réinstallation, réparer Docker, les dépendances, l'environnement, MT5 et la connexion, et rendre le projet prêt. Aucun ordre, armement ni clic de cockpit de ma part ; l'application a été lancée ensuite (07:24, hors de cette session) : le pilote a rattaché la démo et le système est stable en `OBSERVE` (plafond du compte restauré = `OBSERVE`), 0 commande, 0 agent. Le pilote ré-attachait le compte alors que `launcher mt5 start` l'exige détaché (R16) : **traité ensuite** (ADR 0043, « Avancement » du 2026-11-22) — un détachement humain met le pilote en pause (avant d'agir, rendu si refusé), la santé expose `autopilot.active`, `mt5 start` a une porte `AUTOPILOT_PAUSED` ; tests écrits d'abord, verts ; jamais éprouvé sur un vrai MetaTrader ; le cœur en marche garde l'ancien code jusqu'à son redémarrage. pytest complet après correctif : **3 866 passés, 15 ignorés, 0 échec en 16 min 6 s** (3 855 avant).
- **Ensuite, à la demande d'Exhorte** : jonction `MQL5\Experts\TradingOsAgent` recréée vers `tools\mt5-execution-agent` ; preset `TradingOS-XAUUSDm.set` (généré avec `build_preset`/`render_set` du projet, listes de logins vides, plafond de spread `XAUUSDm=0.40`) ; **`TradingOS.bat` lance Docker Desktop s'il ne répond pas** (`scripts/TradingOS.Docker.ps1`, avant `Full` et `Infrastructure` seulement ; ADR 0038 A11 dans l'autre sens ; tests écrits d'abord, rouges puis verts : `test_docker_script.py` + invariant élargi, 99 tests de l'enveloppe et des invariants verts, ruff, mypy 271 fichiers ; suite complète non rejouée depuis). **`mt5 deploy` (UNCHANGED, registre seulement) et `mt5 prepare` rejoués** sur sa demande : preset géré + `startup.ini` écrits, `mt5 start --dry-run` à 7 portes vertes sur 9 (restent le worker attaché et le pilote actif : détacher le compte met le pilote en pause) ; aucun terminal fermé ni lancé.

- **Trouvé** : le dossier du code était revenu à `main` (`9dbc774`) alors que l'index gardait tout le travail non commité des ADR 0038 à 0043 (240 fichiers) ; Docker vierge (base perdue), Node et `.venv` absents, MT5 réinstallé sans l'agent ; le registre du lanceur gardait l'ancien profil Windows.
- **Fait** : sauvegardes (`refs/backup/*`) puis code resynchronisé depuis la copie Drive de l'ancien portable (identique à l'index ; le résidu `cli/live_report.py`, commande supprimée le 14/11, retiré) ; Node 26, `python/.venv` 3.14 (`-e ".[dev,mcp]"`), `npm ci` ; volume Docker recréé et **dump du 2026-11-05 restauré** (image TimescaleDB 2.28.2 pour la restauration, puis `ALTER EXTENSION UPDATE` → 2.32.1) ; migration 0006 appliquée ; `dataPath` du terminal corrigé dans `var/launcher/terminals.json`.
- **Vérifié** : `launcher doctor`, vitest 232, `tsc`, `eslint`, `next build`, ruff, mypy 271 fichiers, `gen-types --check`, 14 tests MT5 réels en lecture seule, cœur lancé sous `OBSERVE` / `OFF` forcés (santé `ok`) puis arrêté ; **pytest complet : 3 855 passés, 15 ignorés (contrats MT5, lancés à part) en 13 min 34 s**, sur un serveur TimescaleDB jetable distinct de la vraie base.
- **Perdu** : la base du 05 au 21/11 ; en base le plafond du compte est `OBSERVE` et les limites `configured: false` (réglages du 14/11 à refaire). Le `.env` a `AUTOPILOT_TARGET=AUTONOMOUS` : à décider avant `TradingOS.bat`.

- **Suite du jour (décisions d'Exhorte)** : plafond `AUTONOMOUS` posé par l'API (`rules-e642a18a821e`, le cockpit ne règle pas ce champ), puis 20 trades par jour (`rules-2c2afadec6ce`) ; jeton de l'agent écrit à la main ; preset `TradingOS-XAUUSDm.set` complet ; système en `AUTONOMOUS` à 11:10 (clic « DÉMARRER LE SYSTÈME ») ; **ADR 0044** (un seul mode, à construire) et **ADR 0045** (XAUUSD seul : seuils de S01 et `.env` faits, purge à faire) ; commits `000efec` et `cd36007` (non poussés : pas d'identifiants GitHub) ; cœur redémarré à 12:14 sur XAUUSD après `pg_dump` — le pilote attend S01 (marché de l'or fermé).

---

## 2026-11-14 (suite : **ADR 0043 — le système est autonome une fois lancé ; S01 sur BTCUSD ; cockpit de 13 à 6 écrans**)

Demande d'Exhorte : positions prises automatiquement par l'agent selon les règles définies, jamais à la main ; phase BTC définitive, pas un test ; « ne t'arrête pas avant que le système fonctionne » ; supprimer ce qui est de trop (algorithme de Musk).

- **Trouvé** : le cœur et le cockpit mouraient avec la session qui les lançait (job Windows) ; après redémarrage, `OFF` et aucun compte rattaché ; seuils de S01 en pips, absurdes sur un BTC à 68 000 $ ; le source de l'agent du dépôt avait été passé en `CONFIRM` par MetaEditor à travers la jonction.
- **Construit** (ADR 0043) : processus détachés du job ; **pilote automatique** (`AUTOPILOT_TARGET`) ; S01 multi-symboles avec seuils par symbole (BTCUSD posés par la géométrie de l'EURUSD) ; marché surveillé = symboles de la stratégie ; `launcher mt5 build --mode confirm` et déploiement CONFIRM ; route `GET /api/system/autopilot`.
- **Sur le vrai système** : `.env` (`AUTONOMOUS`, `BTCUSD`, pilote `AUTONOMOUS`), plafond du compte `AUTONOMOUS`, fenêtre `test_btc` retirée, agent CONFIRM 1.15 compilé par le lanceur et déployé, source du dépôt remis en `OBSERVE`. **Le pilote a mis le système en `AUTONOMOUS` en une minute, sans geste** ; préparation 16/16, autorisation d'exécuter permise. Aucun ordre encore : S01 attend sa fenêtre (lundi 02:00 heure de New York).
- **Supprimé** : 6 écrans, 23 composants et bibliothèques orphelins, un formulaire d'ajout en doublon, la chaîne de liaison du Compte, deux commandes (`weekly-review`, `live-report`) ; 90 copies `(1)` archivées hors du code. Vérifications sans exclusion : ruff, mypy, types, `tsc`, eslint, vitest 232, **pytest complet 3 852 passés (3 attentes corrigées puis vertes), 12 min 39 s**.

---

## 2026-11-14 (**ADR 0042 : feu vert général au développement — restrictions propres à Claude retirées**)

Décision d'Exhorte, mot pour mot : « supprimer toutes les restrictions que je t'ai attribuées sur l'ensemble du projet, les retirer complètement, et je te donne feu vert sur l'ensemble du développement ». ADR 0042 écrit et indexé ; `.claude/CLAUDE.md` (« Direction non négociable » : deux règles remplacées, les accords nommés gardés comme histoire), `context/security/security_principles.md`, `docs/architecture/python-native-architecture.md`, le README de l'agent, le HANDOFF et la mémoire de Claude disent la nouvelle règle. **Restent** : décisions de produit et barrières du code (changées par ADR) ; jamais d'ordre, d'armement ni de mode automatique sur un compte en argent réel, jamais de vrai mot de passe, pas de push du vault sans demande explicite, règles d'auteur unique des commits. ADR et journaux antérieurs inchangés.

---

## 2026-11-13 (**ADR 0041 : PAPER et SIMULATED retirés, OBSERVE gardé ; agent 1.15 compilé sur copie**)

Sur la demande d'Exhorte (« supprimer complètement le mode OBSERVE et tout système de simulation »), **périmètre précisé par sa réponse** : « Retirer PAPER et SIMULATED, garder OBSERVE ». Aucun garde-fou, mode, ordre, position, compte ni agent déployé touché ; rien commité ; l'application n'a été ni arrêtée ni redémarrée.

- **Construit, tests d'abord** (`test_ladder_without_paper.py`, `test_no_simulated_outcome.py`, `test_agent_no_simulation.py`) : échelle `OFF → OBSERVE → CONFIRM → ARMED → AUTONOMOUS` (+ `HALTED`), `TRADING_MODE=PAPER` refusé avec un message ; en `OFF`/`OBSERVE`/`HALTED` un ordre est **refusé `MODE_NOT_PERMITTING`** et enregistré REJECTED (plus de `ObserveSender`, `PaperSender`, `CommandState.SIMULATED`, `SIMULATED_LOCALLY`, `REPORT_SIMULATED`, `CloseAllItemStatus.SIMULATED`, `simulated_only`, compteur `simulated` des mesures live) ; fermeture globale : refus `AGENT_OBSERVE` par position, action `ENABLE_AGENT` ; durées des mesures live limitées aux commandes envoyées ; critères de passage sans barreau PAPER.
- **Agent 1.15** : refuse `AGENT_OBSERVE` après la validation et avant l'acquittement, plus de `MODE_PAPER`, plus de rapport `SIMULATED` ; compilé par `launcher mt5 build` (0 erreur, 0 avertissement, OBSERVE compilé, un seul `OrderSend`) ; **rien n'a été écrit dans MetaTrader** : le 1.14 déployé reste en place. Le fil lit un rapport `SIMULATED` d'un agent avant 1.15 comme un `FAILED` codé `AGENT_OBSERVE` (sinon il aurait été ignoré en silence).
- **Mesuré avant d'agir** : la vraie base n'a aucune commande ni occurrence de PAPER/SIMULATED, le `.env` ne fixe pas `TRADING_MODE` : aucune migration, aucun démarrage bloqué.
- **Corrigé en route** : trois tests d'API que j'avais passés sur OBSERVE par erreur (le Risk Engine n'y approuve aucune décision) remis sur CONFIRM ; version attendue de l'agent 1.15 dans `test_agent_telemetry.py`.
- **Cœur redémarré à la demande d'Exhorte** (dry-run d'abord, puis `launcher stop` et `launcher start` : base, schéma à jour, cœur, cockpit) : journal sans erreur, plafond `OBSERVE`, mode `OFF`, agent 1.14 reconnecté seul, **aucun compte rattaché** (à rattacher par lui). MetaTrader, l'agent et les positions n'ont pas été touchés.
- **À toi** : rattacher la démo, déployer/attacher le 1.15 si tu le veux, C10 (commit).

---

## 2026-11-12 (**lanceur I4 à I10 : compilation et déploiement de l'agent, preset, démarrage contrôlé, lecture du cœur, System Center, agent 1.14 ; premier démarrage réel**)

Sur la consigne d'Exhorte d'enchaîner jusqu'à I10 sans rien demander. Aucun garde-fou, mode, ordre, position ni compte touché ; rien commité.

- **Construit, tests d'abord** : `launcher mt5 build | builds | deploy | prepare | start | status | verify` ; `shared/{agent_compat,ea_readiness}.py` ; `services/system_center.py` et routes `/api/system/center`, `/api/system/mt5/terminals` ; page `/system` du cockpit ; agent MQL5 **1.14** (télémétrie en lecture, ADR 0040). ~900 tests ciblés, `vitest` 297, `tsc`, `eslint`, `ruff`, `mypy` propres ; 4 mutations d'architecture détectées.
- **Joué pour de vrai** : enregistrement du terminal (déclarations posées par moi, **produit non déclaré**), `build` (MetaEditor réel, 0/0), `deploy` (1.14 à la place du 1.13, sauvegardé), `prepare`, `start --dry-run` (8 portes OK, première lecture réelle d'un terminal ouvert), **premier démarrage réel du lanceur** (base, cœur, cockpit), `status`/`verify` contre le vrai cœur. **L'application est en marche.**
- **Pas fait** : le redémarrage réel de MetaTrader (ma commande envoyait la phrase de confirmation à la place d'Exhorte : refusée par le contrôle de permissions, non contournée) ; donc R1 (`/config` et `common.ini`), WebRequest, `hello` 1.14 et `EA_READY` non vérifiés sur le live.
- **Trouvé** : 66 copies `* (1)` non suivies (2026-11-11) cassent 4 tests d'architecture et le contrôle de types de `next build` ; non touchées.

## 2026-11-08 (**application arrêtée à la demande d'Exhorte, premier arrêt réel par le lanceur ; documents et mémoire mis à jour avant `/clear`**)

Aucun garde-fou, mode, ordre, position ni agent touché ; rien commité.

- **Arrêt** (« arrête l'application ») : avant, cœur (pid 1668), cockpit (pid 7900) et base `healthy`, santé `ok`, `mt5Workers` 24 / 23 / 1. Ordre : `launcher adopt cockpit`, `adopt core`, `stop --dry-run --include-database`, `stop --include-database`. Résultat : cockpit arrêté de force, **cœur arrêté par la demande polie bien qu'adopté**, base `docker stop` (code 0). Après : ports 3000, 8000, 9765 et 5433 libres, aucun worker ni processus du projet, `dossier-db-1` et MetaTrader 5 (pid 59540) intacts, `var/launcher/state.json` vide, séquence dans `var/launcher/events-20261108.jsonl`.
- **Corrigé** : le texte « un processus adopté est arrêté de force » était inexact (le cœur ne l'a pas été) → diagnostic (`doctor.py`, remède `NOT_OWNED`), runbook et ADR 0038 (« Avancement ») disent maintenant : arrêt poli d'abord, forcé seulement si le processus ne le prend pas, le rapport le dit. Tests du diagnostic : 79 verts ; `ruff` propre.
- **Non analysé** : `mt5Workers` 16 → 24 lancés pendant la nuit ; MetaTrader redémarré (pid 59540 à 01:58). À rapprocher de la validation 3 de l'ADR 0037.
- **Documents mis à jour** : `HANDOFF.md` (point 6 « Où on en est »), `Suivi.md`, `plan-reprise-2026-11-01.md` (§0 ligne Q, §2 Q, §3, §4), `state.md`, `roadmap.md`, cette entrée, la note `06_session_memory/2026-11-08-arret-application-et-mise-a-jour-des-documents.md`, et la mémoire de Claude.
- **Reste** : C10 (commit local), premier démarrage réel du lanceur (accord), suite pytest complète à rejouer poste libre, I4.

## 2026-11-07 (**audit du déploiement MT5, ADR 0039 et 0040 acceptés, incréments I2b (`TradingOS.bat`, modes, `launcher doctor`) et I3 (découverte et registre des terminaux MT5)**)

Mission « Trading OS Launcher + MT5 Deployment Manager » (Phases 0 et 1). Aucun garde-fou, mode, ordre, processus relancé ni agent touché ; rien commité.

- **Audit** (`docs/architecture/MT5_DEPLOYMENT_AUDIT.md`, lecture seule) : le brief recoupe l'ADR 0038 (déjà accepté) ; `scripts/` ne contient que `start.ps1` ; `ACCOUNT_IDENTITY_UNVERIFIED` n'existe pas ; `hello.symbol` = premier symbole de la liste blanche, pas celui du graphique ; un produit déduit du seul suffixe est `PROBABLE` et exécutable (`identity.py:325`). Poste : MT5 ouvert (pid 1872) avec un worker du cœur rattaché (`mt5Workers` 15 / 14 / 1), aucun EA attaché, `var/launcher/` vide, `launcher status` et `plan` lus (aucune écriture).
- **Décisions d'Exhorte** (« Oui, valider ») : C1 à C5 et C7 aux valeurs recommandées. **C6 ensuite tranché : option (b)** (« Oui, option (b) ») — pour `EA_READY`, produit déduit du suffixe + déclaration identique d'Exhorte = vert avec `PRODUCT_UNCONFIRMED` ; sans déclaration `PRODUCT_UNDECLARED`, déclaration différente `PRODUCT_MISMATCH` ; `identity.py` et `executable` inchangés (ADR 0039 § 9). **Ouverte** : C10 (commit local de I1 + I2).
- **ADR 0039** (déploiement MT5 : machine à états hybride, registre et isolation des terminaux, réconciliation d'attachement, `doctor`, modes, compatibilité, cockpit en lecture) et **ADR 0040** (agent 1.14, télémétrie en lecture) : rédigés, **proposés**, deux lignes dans `context/adr/README.md`. L'écrire n'est pas le construire.
- **ADR 0039 et 0040 acceptés par Exhorte** (« Oui, accepter ») ; l'accepter n'autorise pas à construire l'agent 1.14.
- **I2b construit (non commité)** : `TradingOS.bat` + `scripts/TradingOS.Launcher.ps1` et `launcher doctor` (pur, lecture seule). Tests écrits avant le code ; 418 tests ciblés verts, dont 58 d'enveloppe sur de vrais PowerShell 5.1 et 7 (faux paquet, chemin à espaces) ; `ruff`, `mypy`, `gen-types --check` propres ; suite complète : 3 282 passés, 15 ignorés en 18 min 37 s (lancée avant les derniers ajustements des messages de `doctor` et de la pause du `.bat` ; les 418 tests ciblés du lanceur et de l'architecture ont été rejoués après, verts). Mutation : sans BOM, PowerShell 5.1 écrit « incrÃ©ments ». Trois défauts trouvés et corrigés en route : `doctor` conseillait `adopt database` (refusé par le code) ; la pause du `.bat` par `cmd /c` faisait attendre une touche à tout utilisateur de terminal et a bloqué un test (arrêté, aucun orphelin) → pause seulement sans argument ; un test d'accents trop faible. Lu sur le poste réel en lecture seule (`Doctor` code 0, `Stop -DryRun`, `MT5`, `Doctor -Json` sous 5.1) : `var/launcher/` vide, cœur et cockpit non touchés.
- **I3 construit (non commité)** : `launcher mt5 detect | list | plan | register`, découverte en lecture seule (installations, dossiers de données par `origin.txt`, instances, jonction de l'agent, EA tiers), registre `terminals.json`, verrou par terminal, états d'opération. Tests d'abord ; 603 tests ciblés verts (lanceur hors enveloppe, architecture, CLI, types générés) et 43 tests d'enveloppe verts sous PowerShell 7 et sous Windows PowerShell 5.1 ; trois mutations d'architecture détectées ; suite complète : **non terminée** — le poste était saturé (CPU à 100 %, 216 Mo de mémoire libre sur 16 Go) et la suite, à ≈ 12 % après plus d'une demi-heure, a été arrêtée par mes soins ; la dernière suite complète, avant l'I3, était verte (3 282 passés, 15 ignorés) ; **à rejouer poste libre**. **Lu sur le poste réel** (lecture seule) : `detect` = l'audit du 2026-11-06, rien enregistré. **Défaut trouvé et corrigé** : `doctor` signalait le cockpit « sans réponse » alors qu'il répondait (5 s la première fois sous charge, sonde à 3 s) → une seconde tentative après une erreur de transport. Aussi : tests d'enveloppe répartis (tous sous PowerShell 7, un sous-ensemble sous 5.1) pour tenir en temps.
- **Non vérifié / non fait** : `Full`, `Infrastructure` et un `Stop` réel (accord d'Exhorte) ; `register` sur le poste réel ; un second terminal ou un portable réels ; la pause du double-clic dans une vraie fenêtre ; tout ce qui touche MT5 (`/config`, WebRequest, fermeture contrôlée d'un terminal ouvert, verrou du `.ex5`) ; les fonctions MQL5 de l'ADR 0040.

## 2026-11-06 (**application relancée, audit et ADR 0038 du lanceur MT5, incrément I1 en lecture seule**)

Trois demandes d'Exhorte dans la même session, aucune ne touche un garde-fou, un mode, l'agent MQL5 ni le chemin d'exécution ; aucun ordre, aucun bouton cliqué.

- **Relance** (« redémarrer toute l'application ») : elle était entièrement arrêtée (arrêt voulu du 2026-11-05 au soir). Base démarrée (journal : arrêt propre), 0001 à 0006 appliquées, aucune migration en attente ; cœur ouvert depuis `04_code\python` dans sa fenêtre, puis `start.ps1` (jeton de l'agent, cockpit). Santé `ok`, ports 3000 / 5433 / 8000 / 9765 à l'écoute.
- **Audit du lanceur** (`context/execution/launcher-mt5-integration-audit.md`, lecture seule) : `start.ps1` sans arrêt, sans registre de PID, sans journal, sans identification du propriétaire d'un port, rien pour MT5 ; cause racine du piège du dossier courant (installation éditable du venv vers `C:\Dev\…`, disparu) ; un seul MT5, ouvert, sans EA attaché ; `[Experts] Enabled=0` ; liste WebRequest codée, illisible. **Non vérifié** : `/config` (risque pour la liste WebRequest), WebRequest, lancement de MT5 par le worker, verrou du `.ex5`.
- **ADR 0038** (`context/adr/0038-…`), **accepté** : lanceur en Python avec enveloppe PowerShell ; processus reconnus et arrêtés seulement s'ils sont possédés ; déploiement de l'EA par copie avec manifeste ; preset et `[StartUp]` sans jeton, identifiant ni permission ; `READY_NOT_ARMED` en lecture ; System Center en lecture. Agent 1.14 et actions de processus du cockpit : ADR fils.
- **Incrément I1** (lecture seule) : `python/trading_os/launcher/` et `python -m trading_os launcher plan|status`. Tests écrits avant le code ; deux règles cassées exprès sont détectées. Lus sur le poste réel : base, cœur (pid 1668) et cockpit (pid 7900) reconnus, « rien à faire », rien écrit. Aucun processus lancé ni arrêté, aucun code MT5.
- **Vérifié (I1)** : pytest **3 058 passés, 15 ignorés** (15 min 47 s) = 2 920 + 138 tests du lanceur (dont 8 invariants d'architecture) ; `ruff check`, `ruff format --check` (375 fichiers), `mypy trading_os` (238 fichiers), `gen-types --check` propres. `vitest`, `tsc`, `eslint` et `next build` non relancés (aucun fichier du cockpit changé).
- **Incrément I2** (sur le go d'Exhorte) : `launcher start | stop | adopt`, verrou, registre étendu aux conteneurs, `starter` / `stopper` / `adopt` / `actions`, et `process_control` (le seul module qui termine un processus). Tests écrits avant le code ; monde simulé ; **vrais processus factices** pour le lancement détaché, l'arrêt poli, l'arrêt d'un arbre ; deux règles cassées exprès détectées. **Mesuré** : arrêt poli = Ctrl+Break envoyé au groupe du processus (Ctrl+C désactivable et hérité ; Ctrl+Break envoyé à toute la console tuait l'aide) ; un processus adopté n'est pas chef de groupe, son arrêt est forcé. Sur le poste réel : `plan`, `stop --dry-run` lus ; `start` sur l'application déjà en place n'a rien changé (faux « Docker ne répond pas » une fois sous charge → deux tentatives de `docker info`). **Non joué pour de vrai** : démarrage réel du cœur et du cockpit par le lanceur, arrêt réel d'un processus possédé, sauvegarde réelle (accord d'Exhorte requis : cela arrête son application). **Suite complète : 3 146 passés, 15 ignorés** (38 min 49 s, poste chargé) = 2 920 + 226 tests du lanceur ; 3 tests ajoutés ensuite (deuxième tentative de `docker info`) : 229 tests ciblés du lanceur verts ; `ruff`, `ruff format`, `mypy` propres. **Non commité.**

## 2026-11-05 (suite : **validation 2 de l'ADR 0037 — cœur réel redémarré, sans ordre**)

Sur accord d'Exhorte (« Oui, redémarrer »). Départ : mode `OFF`, plafond `OBSERVE`, 0 position, 0 ordre, 0 commande d'exécution ; l'ancien cœur (ancien code) avait **22 processus worker vivants** (11 paires, deux de plus que quelques heures avant).

- Arbre de la fenêtre du cœur arrêté (tous les workers avec lui : 0 restant, ports 8000 et 9765 libres), cœur relancé depuis `04_code\python` dans une fenêtre « Trading OS - coeur » : répond en 8 s, `mt5Workers` présent (0 vivant), santé `ok`.
- Démo rattachée **sans mot de passe** : `mt5Workers` 1 lancé / 0 terminé / 1 vivant, 2 processus. **Quatre `POST /reconnect` successifs** : lancés 2 à 5, terminés 1 à 4, **vivants = 1 à chaque fois**, une seule paire de processus à la fin.
- Après ~90 s : santé `ok`, aucune tâche en échec ni en retard, lectures fraîches, 80 cotes écrites / 0 perdue, 0 commande d'exécution, mode `OFF`, plafond `OBSERVE`, 0 agent, 0 position, journal sans WARNING ni ERROR. Un seul incident, `mt5_disconnected` de 2,3 s, ouvert pendant les rattachements manuels (le superviseur voit le compte déconnecté entre `disconnect` et `connect`), résolu seul.
- **Limites** : le chemin de l'**annulation** (le défaut d'origine) n'est éprouvé qu'en simulation ; le cœur réel n'a montré que le cycle normal, sur ~90 s. Le compteur `mt5Workers` dira si une panne naturelle fuit encore (validation 3, après métriques). Aucun bouton d'exécution cliqué, aucun mode relevé.

## 2026-11-05 (suite : **cycle de vie des workers MT5 — ADR 0037**)

Demande d'Exhorte : « écris l'ADR, puis corrige la fuite de workers MT5 », avec trois validations distinctes et **pas d'`armed` ni d'`autonomous` avant que ce défaut soit corrigé et validé**.

- **ADR 0037** (`context/adr/0037-cycle-de-vie-des-workers-mt5.md`) : une annulation termine le worker et son arbre ; `shutdown` ne démarre jamais de worker ; `connect()` nettoie sur annulation ; un compteur `mt5Workers` en lecture seule dans la santé. Il laisse **ouverts** le délai du job `supervisor` (30 s, contre 60 s pour `initialize`) et le déclencheur des coupures. Coût connu noté : un appel sain annulé force un rattachement (seules l'échéance d'un job et l'arrêt du cœur annulent un appel).
- **Code** : `infrastructure/mt5/transport.py` (`WorkerLedger`/`WORKERS`, `_kill_tree`, `_kill` borné à 10 s, annulation, `shutdown`), `services/accounts.py` (`connect()`), `api/schemas/system.py` et `api/routes/system.py` (`mt5Workers`), `lib/api/generated.ts` régénéré (+7 lignes). Aucun garde-fou, aucun chemin d'exécution, aucun mode touchés.
- **Tests** (écrits avant le correctif, rouges, puis verts) : `test_mt5_worker_process.py` (annulation, délai dépassé, fermeture : le worker et ses enfants disparaissent, le compteur revient à sa base ; `shutdown`), `test_accounts_service.py` (`connect()` annulé), `test_system_routes.py` (le champ).
- **Vérifié (validation 1)** : pytest **2 920 passés, 15 ignorés** (18 min 4 s), `ruff check` et `ruff format --check` (356 fichiers), `mypy trading_os`, `gen-types --check`, `tsc`, `eslint`, `vitest` 270 ; aucun worker simulé resté vivant. `next build` non lancé.
- **Pas fait** : validation 2 (cœur réel : redémarrage contrôlé, `mt5Workers.alive` = 1, sans ordre) et validation 3 (cause des coupures, après métriques). Le cœur en marche exécute l'ancien code et garde 16 processus worker orphelins, non nettoyés. **Commité et poussé sur `main` le 2026-11-05.**

## 2026-11-05 (**cœur relancé, migration 0006 sur la vraie base, démo relue ; l'écran Compte affiche la commission du compte**)

Reprise après un `/clear`. Cœur (pid 25028) et cockpit déjà relancés dans leurs propres fenêtres PowerShell : rien à redémarrer. Sauvegarde `exports/backups/tradingos-20261105-105328.dump` faite avant ; **migration 0006 appliquée** à la vraie base (`db status` : 0001 à 0006).

- **Démo Exness relue avec le code de l'ADR 0036 sur le vrai terminal** (trois `GET` en lecture seule, aucun ordre, aucun bouton) : `EXNESS` et `EXNESS_STANDARD` confirmés, exécutable, planchers 9 500 $ (jour, 00:00 `Europe/Prague`) et 9 000 $ (maximal), commission **documentaire** 0 $/lot. Non vérifié : `floatingPl`/`realizedPl`/`commissions`/`swaps` reviennent `null` ; rien sur un terminal FTMO.
- **Écart d'affichage corrigé** : l'écran Compte montrait la commission du **registre** (5 $/lot, `accounts_rules`) alors que le cœur applique la commission **du compte** (`risk.py` appelle `refresh_commission()` avant `effective()`). `RulesCard` reçoit maintenant la commission du profil (`accounts_profile`) et `commissionRow` (`lib/accounts/provider-view.ts`) dit le chiffre en vigueur, sa provenance (mesurée, documentaire, supposée) et, s'il diffère, la règle stockée « non utilisée ». Aucune règle, aucun calcul ni garde-fou touché ; la règle stockée de la démo (5 $/lot) n'est pas modifiée.
- **Tests de contrat MT5 relancés sur le vrai terminal** (`MT5_LIVE_TESTS=1`, `-m live_mt5`, lecture seule) : **14 passés, 1 ignoré exprès** en 15,8 s, le cœur étant attaché au même terminal ; ce passage n'a ouvert aucun incident. `symbol_select` étant dans la liste blanche, le test peut ajouter un symbole à la Market Watch (ni ordre ni changement de compte). Identification : `productConfidence: CONFIRMED` vient du contrat FTMO déclaré (`identity.py:280`), le produit Exness Standard n'est déduit que du suffixe `m`. Incidents du superviseur depuis le redémarrage (UTC, résolus seuls) : `tick_writer` bloqué 17 s à 10:10:34 ; `mt5_disconnected` à 10:54:36, 12:36:33 et 12:37:48 (jusqu'à 5 min 36 s) ; 8 ticks perdus sur 13 802. **Analysés ensuite** (lecture seule, détail dans `HANDOFF.md`) : chaque série est un `RECONNECT` du superviseur ; **défaut reproduit** avec la vraie classe de transport et le backend simulé — le job `supervisor` (timeout 30 s, `engine.py:167`) annule une reconnexion plus lente que 30 s alors qu'un `initialize` peut durer 60 s, et `SubprocessTransport.call()` ne tue pas son worker à l'annulation : 8 paires de processus restées vivantes après la panne de 12:36-12:43 ; déclencheur non prouvé (coïncide avec le lancement d'applications lourdes). Rien corrigé, rien tué.
- **Vérifié** : vitest **270 passés** (265 + 5 nouveaux), `tsc` et `eslint` propres ; ligne rendue lue dans un Chrome headless en temps réel (« aucune · documentaire … · règle stockée : $5.00 par lot, non utilisée »). `next build` **non lancé** (le `next dev` tourne dans le même dossier) ; pytest non relancé (aucun fichier Python changé). **Commité et poussé sur `main` le 2026-11-05.**

## 2026-11-03 (suite : **plusieurs environnements, une seule plateforme — ADR 0036**)

Demande d'Exhorte (mission « finaliser l'intégration multi-environnements, le Risk Engine et l'exécution live ») : Exness Standard et FTMO sur le même cœur, le même Risk Engine, la même stratégie ; identification automatique du compte et de son produit ; règles du fournisseur par produit avec leur provenance ; politique effective (la plus stricte l'emporte) ; puis ticks, coûts, latences, exécution, résilience, cockpit, démarrage automatique de MT5.

- **Audit d'abord** (`context/execution/audit-multi-environnements-2026-11-03.md`, rien modifié pour l'écrire) : un produit FTMO **fabriqué** par défaut (2-Step de 10 000 $) ; une commission de 5 $/lot **appliquée à la démo Exness Standard** par le profil FTMO répété ; des limites FTMO mesurées contre l'équité de minuit **du serveur** alors que FTMO les construit sur le **solde de 00:00 CE(S)T** ; aucune règle de news, de pause ni de requêtes par produit ; une spécification de symbole sans swap, remplissage ni mode d'exécution.
- **Sources officielles lues le 2026-11-03** : FTMO (objectifs, spécifications, news, week-end, pratiques interdites, infrastructure) par extraction du texte ; **Exness : les trois pages répondent HTTP 403**, valeurs de la mission recoupées par un résumé de recherche ; MetaTrader : pages de propriétés de symbole, du paquet Python et de `CopyTicksRange`, et constantes du paquet installé lues hors connexion. `OnTradeTransaction`, `MqlTradeResult`, `OrderSend` **non consultées**.
- **Construit (étapes 1 à 7 de la mission)** : `domain/providers/` (`rules` — 8 jeux de règles versionnés avec sources ; `identity` ; `profile` ; `loss_floors` ; `restrictions` ; `commission` ; `context`), `domain/market/instrument.py` (`InstrumentSpecification`, `missing`), `domain/risk/effective.py` (politique effective), signature et résolution de produit dans `ProviderProfile`, `FtmoChallenge.variant` et le type `instant`, `ProviderContext` dans le Risk Engine (contrôles `provider_*`, `gate-provider-loss`, budgets `provider_*_budget`, `instrument_specification_missing`), `services/providers.py` (identification en cache, références de minuit **persistées** et **reconstruites** depuis l'historique des deals, budget de requêtes, commission du porteur), migration `0006_provider_loss_references` (append-only), `GET /api/accounts/{id}/{profile,effective-policy,provider-loss}`.
- **Retiré** : le challenge FTMO par défaut (`profiles._build_ftmo`) ; la commission de 5 $/lot appliquée à un compte Exness Standard (la mesure, puis la documentation, puis l'hypothèse **étiquetée**). Trois tests amendés : le défaut FTMO, `provider_ceilings` (le funded 1-Step est désormais sourcé : 3 % / 10 %, Swing reste non sourcé), le terminal simulé qui rapporte maintenant la société du compte.
- **Ne fait que resserrer** : aucun garde-fou touché ; sans `ProviderContext` le moteur répond comme avant ; l'agent MQL5 reste compilé `OBSERVE` ; aucun ordre, aucun terminal lancé, aucun clic sur un bouton d'exécution.
- **Pas fait** : étapes 8 à 11 et 13 (ticks à la milliseconde, latences et coûts, états `PLACED`/`PARTIALLY_FILLED`, résilience, démarrage automatique) et les vues de marché du cockpit ; **aucune vérification sur un terminal FTMO** (aucun n'existe ici) ; la démo Exness n'a pas été relue avec le nouveau code (identification attendue `CONFIRMED`, **non vérifiée sur le live**) ; la commission supposée de 5 $/lot est toujours écrite dans les règles stockées de la démo (elle n'est plus utilisée).
- **Questions à Exhorte** (ADR 0036, interprétations) : montant de la perte maximale glissante du 1-Step, fuseau du jour FTMO sur un vrai terminal, pages Exness à relire, calendrier restreint FTMO à fournir, produit FTMO à déclarer, prudences personnelles (30 min avant une pause, 90 % des requêtes).
- **Vérifié** : pytest **2 915 passés, 15 ignorés** (les 15 sont les contrats de terminal `live_mt5`, ignorés sans `MT5_LIVE_TESTS=1`) en 14 min 29 s — contre 2 674 avant la mission ; `ruff check`, `ruff format --check`, `mypy trading_os` (228 fichiers) propres ; `gen-types --check` à jour ; cockpit : `vitest` 265 passés, `tsc`, `eslint`, `next build` ok. **Commité et poussé sur `main` le 2026-11-04** (un commit « plusieurs environnements », avec L1 de l'ADR 0035 qui n'était pas encore commité). Les refus du fournisseur sont aussi des lignes bloquées `provider:<code>` du modèle de risque : « Pourquoi pas de trade ? » les affiche (sans ouvrir de verrou).

## 2026-11-03 (**mise en service sur la démo, puis « développement piloté par le live » — ADR 0035**)

Demandes d'Exhorte : arrêter les projets en cours et libérer les ports, lancer l'application ; remettre en route l'agent d'exécution ; puis exigence prioritaire de développer à partir des données réelles du marché et du courtier plutôt que du mode `OBSERVE` et des simulations.

- **Mis en service** : conteneurs `dossier-db-1` et `e-commerce-db-1` arrêtés (`docker stop`, rien supprimé) ; base `tradingos-timescaledb` recréée sur le port par défaut 5433 (même volume, sauvegarde `exports/backups/tradingos-20261103-142401.dump`, comptages identiques sur 39 tables) ; migration 0005 appliquée ; cœur 8000, cockpit 3000.
- **Défauts trouvés** : (1) `scripts/start.ps1` ouvre la fenêtre du cœur depuis `04_code`, or `python -m trading_os` ne s'importe que depuis `04_code\python` — le cœur ne démarre pas (contournement : ouvrir la fenêtre dans `python\`) ; **non corrigé**, c'est un changement de code. (2) La jonction `MQL5\Experts\TradingOsAgent` pointait vers `C:\Dev\...` (disparu) : MT5 ne voyait pas l'agent — repointée vers `tools\mt5-execution-agent`. (3) Le `.ex5` datait du 26/09 — agent **recompilé en 1.13** (0 erreur, 0 avertissement, `OBSERVE`), `*.ex5` est gitignoré.
- **ADR 0035** : méthode pilotée par le live (preuve = fait observé au courtier, boucle courte, rien de validé sans réponse réelle), `OBSERVE` redevient un mode de diagnostic ; **aucun garde-fou touché**, Claude ne déclenche toujours aucun ordre. Mesures de base dans `context/execution/live-baseline-2026-11-03.md` (13 contrôles sur 16 verts, flux de cotes et bougies à jour, écarts G1 à G5). Incréments L1 à L5 proposés.
- **L1 construit (« oui, construire L1 »)** : `domain/telemetry/live_metrics.py` (distributions à rang le plus proche, durées des commandes sans les `SIMULATED`, liste de ce qui n'est pas mesuré), `services/live_metrics.py` (retard de réception depuis les événements, spread et cadence depuis les ticks stockés, lien agent), `GET /api/system/live-metrics`, `python -m trading_os live-report`, une requête SQL (`percentile_disc`, aucune migration). Mesuré sur la démo : l'or à 59 cotes/min, presque le plafond d'un sondage à 1 Hz (justifie L2) ; l'agent envoie `latencyMs = 0` en constante (la latence au repos n'est pas mesurable sans changer l'agent, L1b). Le cœur a été redémarré deux fois pour charger le code (autonomie retombée à `OFF`, compte rattaché de nouveau par l'API, sans mot de passe).
- **Contrat du terminal joué en vrai (« oui, les lancer »)** : `MT5_LIVE_TESTS=1`, 14 passés et 1 ignoré exprès contre la démo (lecture seule, aucun ordre) — première vérification d'un vrai MT5 depuis la migration ; le cœur est resté sain pendant l'essai. La suite complète : 2 674 passés, 15 ignorés avant cet essai.
- **Pas fait** : l'agent n'est pas attaché dans MT5 (geste d'Exhorte) ; aucun ordre, aucun clic sur un bouton d'exécution ; rien commité.

## 2026-11-02 (suite 9 : **« Fermer toutes les positions » et « Démarrer le système » — ADR 0034**)

Demande d'Exhorte (mission « rendre le Trading OS opérationnel depuis le cockpit ») : un bouton qui ferme toutes les positions du compte MT5 sélectionné, dans tous les modes, et un bouton qui démarre l'application et le système de trading avec une progression contrôlée jusqu'à l'autorisation de prendre des positions ; correspondance de l'échelle d'autonomie avec celle du plan ; ne pas inventer un second chemin d'exécution.

- **Constat avant d'écrire** : `CLOSE` humain, idempotence, `UNKNOWN` et passage sous `HALTED` existaient (ADR 0023, 0033). Manquaient : la route des sorties humaines en `OFF`/`OBSERVE`/`PAPER` (la commande était seulement enregistrée), « Disable Trading » qui refusait aussi une fermeture, l'orchestration d'un lot, et tout l'écran. Le moteur lance déjà tous ses jobs au démarrage du cœur : « démarrer » **vérifie et fait monter l'autonomie**, ce n'est pas un second lanceur.
- **Construit** : routage des sorties humaines dans tous les modes (`ExecutionService._route_for`, `validate`) ; `CloseAllService` (prévisualisation, lot de `CLOSE`/`CANCEL` à identifiants déterministes, événement `execution.close_all_requested` écrit avant le premier envoi, rapport dérivé des commandes et du courtier — survit à un redémarrage) ; `StartupService` (treize étapes, 22 conditions, `begin`/`authorize_automatic`) ; `domain/autonomy/plan_modes.py` ; 7 routes ; événements `system.start_*` ; écran `/demarrage`, dialogue de fermeture, barre de contrôle du Command Center. Dépôt : requête `with_id_prefix`, aucune migration.
- **Défaut trouvé par un test et corrigé** : la vérification avant `CONFIRM` lisait un rapport de préparation en cache (2 s) — elle est recalculée à cet instant.
- **Deux tests de l'ADR 0033 amendés** (ils encodaient « OFF/OBSERVE : enregistré seulement » et « Disable Trading refuse une fermeture sous arrêt »), et la garde `FORBIDDEN_WORDS` du contrat OpenAPI (qui interdisait `close-all`) : exactement les quatre routes de la famille sont autorisées, tout autre raccourci reste interdit.
- **Pas fait, volontairement** : aucun changement de l'agent MQL5 (toujours `OBSERVE`, donc `SIMULATED`) ; les positions d'un autre numéro magique restent à fermer dans MT5 ; pas d'annulation automatique des ordres sous arrêt ni de liquidation automatique sous arrêt. Claude n'a cliqué aucun des boutons : contrôle visuel en lecture seule sur un cœur jetable (terminal simulé, base éphémère, arrêtés ensuite).
- **Vérifié** : voir `state.md` (pytest, cockpit, build). **Commité (`0537d49`) puis fusionné et poussé sur `main` (`8e9e938`, 2026-11-03)** ; la branche de travail a été supprimée.

## 2026-11-02 (suite 8 : **sous `HALTED`, les fermetures et annulations passent — ADR 0033, agent 1.13**)

Demande, mot pour mot : « Laisser passer » (réponse à : un arrêt `HALTED` doit-il laisser passer fermetures et annulations ou tout refuser ?).

- **Trois verrous levés ensemble** (en lever un seul laissait l'ordre de fermeture mourir plus loin) : la validation du cœur (`HALTED` ne refuse plus une sortie **humaine**), le routage (`HALTED` = « enregistré seulement », donc une sortie humaine part désormais vers l'agent comme en `CONFIRM`),
  l'arrêt local de l'agent (`AdmitCommand` et `ExecuteOrder` ne refusent plus une sortie pour `IsHalted()` ; version **1.13**, compilée sur copie, 0 erreur).
- **Ce qui reste refusé sous arrêt** : ouvertures, `MODIFY` (un resserrement de stop n'est pas une « fermeture »), toute commande **automatique**. Le Guardian et le Position Manager n'agissent toujours pas d'eux-mêmes pendant un arrêt. Mort-subite, identité, compte, péremption, `InpClosableLogins`, mode `OBSERVE` compilé : inchangés.
- **Vérifié** : tests de validation, de service (arrêt du système et arrêt local de l'agent, OFF/OBSERVE inchangés), d'architecture de l'agent (deux mutations détectées) ; suite complète : voir la note de session. **Pas commité.**

## 2026-11-02 (suite 7 : **Account Guardian complet, ADR 0032 — incrément E du plan de reprise**)

Demande, mot pour mot : « Oui, le Guardian ». Plan §9 : le Guardian surveille aussi spread, glissement, connexion MT5, santé de l'agent et du courtier, exposition par symbole, et peut demander une réconciliation.

- **Construit** : `domain/guardian/watch.py` (pur) et `GuardianReport.watch` — équité, solde, usage des limites, exposition par symbole (rapportée, pas limitée : ADR 0022), spread contre **le plafond de l'utilisateur**, glissement des fills `LIMIT` contre
  **le seuil de coût du compte**, six constats de santé, « une entrée serait-elle autorisée ? » lu sur le Risk Engine. Alertes (spread, glissement, santé seulement tant que le cœur est exposé). **Demande de réconciliation** (commande en doute, passes
  illisibles, agent reconnecté, sortie refusée pour de bon), au plus une fois par minute. Option **désactivée par défaut** : annuler les ordres du cœur dont le symbole a un spread au-dessus du plafond (`GUARDIAN_CANCEL_ORDERS_ON_WIDE_SPREAD`).
- **Non modifié, à trancher par Exhorte** : un système `HALTED` refuse toujours toute commande, fermetures comprises. Aucune position n'est jamais fermée pour un spread.
- **Vérifié** : tests du Guardian (23 purs + 19 de service), ruff, mypy, `gen-types` régénéré, cockpit (vitest 231, tsc, eslint) ; suite Python complète : voir la note de session. **Pas commité.**

## 2026-11-02 (suite 6 : **agent MQL5 1.12, fenêtres par stratégie, N8 — après les trois décisions d'Exhorte**)

Demande, mot pour mot : « Je valide les décisions suivantes. Tu peux poursuivre directement l'implémentation » — (1) agent MQL5 : « `ExecuteOrder` doit devenir l'unique point d'envoi » ;
(2) « New York AM : 08:30–11:00 » pour S02, Londres inchangée, la fenêtre 07:00–10:00 de S01 conservée, tout configurable en `America/New_York` ; (3) N8 : « 0,1 % unité minimale de granularité »,
« réduire, jamais augmenter », ne rien inventer. « Ne passe pas en trading réel automatique. »

- **Agent 1.12 (ADR 0029).** `LIMIT`, `MODIFY`, `CLOSE`, `PARTIAL_CLOSE`, `CANCEL` derrière un seul `ExecuteOrder` ; `TradeCommand` + `BuildTradeRequest` (sans envoi) ; validation locale à cinq natures, rejouée dans
  `ExecuteOrder` ; `OrderCheck` avant `OrderSend` pour les deals et les ordres en attente ; ligne `UNKNOWN` enrichie (nature, stop, cible) et réconciliation qui **observe** (ordre actif, stop en vigueur, transaction de sortie,
  historique d'ordre) sans jamais renvoyer. Compilé sur une copie (agent et script) : 0 erreur, 0 avertissement. Test d'architecture réécrit, 6 mutations détectées. Cœur : statuts `SUBMITTED/MODIFIED/CLOSED/CANCELLED`
  → `EXECUTED` ; un `LIMIT` posé n'attend pas de position. **Aucun ordre envoyé, mode toujours `OBSERVE` compilé.**
- **Fenêtres (ADR 0030).** Trois copies des heures de S01 trouvées (précondition de S01 dont S02 héritait, enveloppe du compte, tests) ; chaque stratégie a maintenant les siennes ; S02 = 02–05 / 08:30–11:00 NY.
  Le compte démo enregistré garde 07–10 (geste d'Exhorte dans Settings).
- **N8 (ADR 0031).** La note chiffre ses déclencheurs de réduction (perte, 5 gains, équité sous le départ) mais pas « la plus petite unité » : mécanisme construit, **désactivé et inerte** jusqu'à `RISK_N8_MINIMUM_PERCENT`.
- **Vérifié** : suites ciblées vertes, ruff, mypy, `gen-types --check` à jour, cockpit (vitest 231, tsc, eslint) ; suite Python complète : voir la note de session. **Pas commité.**

## 2026-11-01 (suite 5 : **audit contre le plan de mission, corrections, mise à jour pour /clear**)

Demandes, mot pour mot : « assure toi d'avoir respecer ce plan : …\01_context\plan trading operating system.md » ; puis « avant de continuer met ajour les fichier de suivi, memoire ainsi que
les plan du projet afin que /clear le context et qu'on continue ». Le plan est la mission du 2026-11-01 (principes, risque, stratégie ICT, exécution, Guardian, phases 0 à 7).

**Constat** : le plan n'était **pas** entièrement respecté. Le défaut principal : S02 (phase 2) avait été écrite **sans lire** les notes N1–N8 de `07_trading_strategy/` que le §5 du plan rend
prioritaires, et plusieurs de ses choix les contredisaient (entrée au CE au lieu du bord du FVG, dealing range 1H au lieu de la carte M15, prix et non zone en Discount/Premium, cible sans la
condition des 50 %).

**Corrigé** (rien de commité) : S02 suit N5/N6 (`Variant` : `use_map_timeframe`, `poi_location`, `target_beyond_equilibrium`, `entry_spread_offset`, `entry_fraction = 0` ; S01 inchangée à l'octet) et
`StrategyService`/le banc de validation lisent la carte M15 ; fiche `S02-strategie-ict-2022.md` (explicite / déduit / interprété / non spécifié) ; ADR 0024 amendé ; le Guardian retire les ordres en attente
**même sans position** (plan §6.5) et passe le système en `HALTED` **en dernier recours** (§9) ; le Position Manager annule un ordre dont l'objectif est atteint avant le remplissage (N6, §5.3).
Mesuré : pytest 2 417 passés / 15 ignorés, ruff, mypy, `gen-types --check` propres.

**Écarts restants** (consignés dans `02_plan/plan-reprise-2026-11-01.md`, nouveau) : agent MQL5 (§8.3), détection en M5 (§4), horaires New York 07:00–10:00 contre 08:30–11:00, N8, Guardian incomplet (§9),
spread historique (§12), nettoyage/phase 0 (§17), correspondance de l'échelle d'autonomie (§18), README, projets de référence (§14-16).

**Mise à jour pour /clear** : `HANDOFF.md` réécrit à neuf ; `Suivi.md`, `state.md`, `roadmap.md`, la note de session `06_session_memory/2026-11-01-phases-2-a-7.md`, `02_plan/README.md` et la mémoire de l'assistant mis à jour.

---

## 2026-11-01 (suite 4 : **limites corrigées, puis phases 2 à 7 de la mission côté cœur**)

Demandes, mot pour mot : « Corriger maintenant ces deux écarts (limite par symbole, limite hebdomadaire) ? pour le symbole j'aimerais
qu'il y ai aucune limite un symbole peut etre prise dans autant de position simultaner que possible je laisse definir la limite
hebdomadaire » ; « ensuite continue la suite des phases restante jusqu'a la fin ». Les phases 2 à 7 étaient nommées par l'accord de la
mission (chacune « après son ADR ») : un ADR précède chaque lot.

**Fait** — rien de commité, aucun ordre, `OBSERVE`, aucune connexion au courtier :
- **ADR 0022** : plus de limite de positions par symbole (le champ n'était appliqué nulle part, il est retiré ; les profils déjà
  enregistrés qui le portent se relisent) ; la **perte hebdomadaire** est un champ de Settings (aperçu en montant). Types régénérés.
- **ADR 0023, phase 3 (côté cœur)** : validation de `LIMIT` / `MODIFY` / `CLOSE` / `PARTIAL_CLOSE` / `CANCEL` (un stop ne s'éloigne
  jamais du prix), lignes du fil, expéditeurs agent et papier, **Position Manager** (break-even à +1 R sur le stop initial, partiel et
  suivi désactivés, fin de séance, ordres périmés annulés, stop remis), contrôle d'autonomie « gestion des positions » branché sur lui.
  **L'agent MQL5 n'est pas modifié** : il n'annonce aucune de ces capacités, donc rien de nouveau n'atteint un courtier.
- **ADR 0024, phase 2** : S02 = le pipeline de S01 avec un biais H4 + H1 et une entrée `LIMIT` (`Variant`, S01 inchangée
  à l'octet — golden vectors verts) ; *corrigé ensuite, voir « suite 5 » : elle suit N5/N6* ; `STRATEGY_S02=off|measure|trade`, `off` par défaut ; table `strategy_evaluations` (migration 0005).
- **ADR 0025, phase 4** : Account Guardian (limite atteinte → positions du cœur fermées ; position du cœur sans stop 30 s → fermée ;
  positions externes jamais touchées ; constat de reprise) ; `GET /api/guardian`.
- **ADR 0026, phase 5** : banc de validation `python -m trading_os validate` (une configuration figée, coûts et plan de sortie réels,
  métriques en R, fenêtres glissantes, Monte Carlo par blocs de jours, registre des regards) — **amende l'ADR 0002 de façon bornée**.
- **ADR 0027, phase 6** : critères de passage de chaque mode, mesurés, **consultatifs** (`GET /api/autonomy/promotion`).
- **ADR 0028, phase 7** : « Pourquoi pas de trade ? » (`GET /api/why-no-trade`) et son panneau sur le tableau de bord.

**Écarts relevés en route** : un système `HALTED` refuse toute commande, fermetures comprises (règle antérieure, non modifiée — ADR 0025) ;
un stop retiré chez le courtier sous un mode automatique arrête déjà le système (réconciliation) ; la migration 0005 sera appliquée à la
vraie base au prochain `serve` (additive : une table).

**Pas fait** : gestionnaires MQL5 (`modify`, `close`, `cancel`, `limit`) ; mesure de S01/S02 sur de vraies bougies ; arrêts 20 R / 50 trades
(ADR 0015) ; page dédiée au Guardian et aux critères de passage ; retrait de `set_active`.

---

## 2026-11-01 (suite 3 : **échelle de l'interface, diagnostic de la prise de position, limites expliquées**)

Demandes, mot pour mot : « peut tu augmenter legerement la taille du text et des icons de la plateform » ; « pourquoi le system de
prise de position n'est il pas operationnel » ; « Peux-tu me donner plus de détails concernant les limites que je dois rédiger ? ».

**Fait** : `html { font-size: 106.25 % }` (17 px), tailles en pixels fixes converties en `rem` (commit `d433f7b`, mesuré sans débordement
à 375 px). Diagnostic lu sur le cœur : mode `OFF`, plafond `OBSERVE`, **5 contrôles d'autonomie sur 16 échouent** (pas d'agent
connecté : kill switch et battement ; S01 sans évaluation ; S01 sans sortie, TD-09 ; limites non écrites). Le `.ex5` de l'agent
(2026-09-26) est plus ancien que sa source 1.11 ; le protocole ne porte que `OPEN` au marché. Limites expliquées avec les valeurs
en vigueur. **Trouvé en relisant** : `max_positions_per_symbol` n'est appliqué nulle part ; la limite hebdomadaire et la grille ne
sont pas dans le formulaire de Settings ; les arrêts 20 R / 50 trades de l'ADR 0015 ne sont pas construits.

**Mesuré** : pytest 2 238 passés, 15 ignorés (passage complet de fin de journée) ; vitest 223 ; tsc, eslint, ruff, mypy propres. PR n°2 : 5 commits, fusionnable. Suivi, HANDOFF et notes
de session du vault remis à jour.

---

## 2026-11-01 (suite 2 : **un seul compte connecté, formulaire sur Account, plus d'écrans muets**)

Demande, mot pour mot : « pourquoi les donner ne s'afiche pas et pourquoi j'ai pas de formulaire pour entree mes identifiant du
coutier et me connecter a un compte et le formulaire de connexion doit menssioner un choix de compte a ajouter entre exness et
FTMO et uniquement un compte doit etre connecter a la fois » (ADR 0021).

**Cause** : aucun compte n'était enregistré (0 ligne en base) ; chaque écran montrait des squelettes qui ne se remplissent jamais, et
le formulaire était en bas de Settings. **Fait** : le cœur refuse un second compte connecté (`another_account_connected`) ; le
formulaire (choix Exness / FTMO en deux cartes) est sur Account et remplace tout écran qui lit un compte quand aucun n'est
connecté ; entrée « Connecter un compte » dans le menu ; « Rendre actif » supprimé. La démo Exness est enregistrée et rattachée
depuis le formulaire (sans mot de passe) : les données s'affichent. Mesuré : pytest (tous dossiers relancés) vert, 223 tests vitest,
tsc, eslint, ruff, mypy ; les 11 écrans répondent 200. **Reste** : retirer `set_active` (route, schéma, types) dans un lot à part.

---

## 2026-11-01 (suite : **connexion par identifiants, lecture chez le courtier, application lancée**)

Demandes, mot pour mot : « Arrete tout autre processsus et lance l'application », « Construi le formulaire de connexion
demandant les identifiant reel soit FTM ou exness », « Extraire tout les informations liers compte (le capital, l'effet de
levier, ..., ) directement chez le courtier une fois que nous avons les identifiants », « Etant donner que les regle sont les
meme pour les deux courtier on peut utilise exness pour tester le profil FTMO pour l'instant ». Réalise l'incrément **I3** de
l'ADR 0013 (accord nommé du 2026-09-25), ADR 0020.

**Fait** — rien de commité, aucun ordre, `OBSERVE` :
- Formulaire « Connecter un compte » (Settings) → `POST /api/accounts/discover` : lit société, levier, solde, équité, marge, mode,
  symboles (suffixe, lot min, contrat, tick, spread) ; capital initial **proposé puis confirmé** par l'utilisateur ; fournisseur
  reconnu depuis les noms du courtier ; profil FTMO répétable sur une démo (`rules_profile`, démo seulement).
- Migrateur : l'ancienne table `schema_migrations` de l'ère .NET est **renommée, pas vidée** (remplace la modification non
  commitée destructive). Schéma 0001 à 0004 appliqué à la vraie base **après sauvegarde `pg_dump -Fc` relue** (30,7 Mo,
  `exports/backups/`) ; données intactes.
- Application lancée sur **3001 / 8001 / 5434** : l'arrêt des conteneurs d'autres projets qui tiennent 3000, 8000 et 5433 a été
  **refusé par la couche de permissions** et n'a pas été contourné ; la base du projet (conteneur recréé, volume intact) lit
  `TRADINGOS_DB_PORT`.
- Vérifié dans le navigateur intégré, sans mot de passe, sur la démo Exness : toutes les valeurs lues sont les vraies.

**Pas fait** : le chemin avec mot de passe n'est éprouvé que contre le terminal simulé (ADR 0013 : l'essai réel est à
l'utilisateur) ; « Enregistrer et rattacher » non cliqué ; `scripts/start.ps1` inchangé (ports par défaut).

---

## 2026-11-01 (**phase 0 et phase 1 de la mission « Trading OS autonome » : Risk Engine, ADR 0019**)

Demande, mot pour mot (extraits de la mission) : « Faire évoluer Trading Operating System vers une plateforme de trading
algorithmique autonome, fiable et entièrement pilotée par Python », « Remplace les anciennes valeurs de risque par les
nouvelles règles » (§6), « Les modifications doivent être appliquées directement dans le projet » (§17). La mission nomme
aussi une stratégie S02 (ICT 2022), des ordres LIMIT/MODIFY/CLOSE/PARTIAL_CLOSE, un banc de backtest et un compte FTMO :
**c'est l'accord explicite demandé par `.claude/CLAUDE.md` pour ces élargissements, mais chacun se construit dans son
incrément, après son ADR** — seul le risque (ADR 0019) est construit ici.

**Fait** — branche `refactor/python-native-architecture`, **rien de commité, rien de déployé, aucun ordre** :
- Constat Git vérifié : `origin/main` **contient** la migration (PR #1, `44e797c`) ; seul le `main` local est en retard.
- ADR 0019 + `domain/risk/dynamic_risk.py` : grille de risque (+1 % → 1,5 % … −5 % arrêt), déclencheur 200 $, plafonds
  (profil, budgets jour / semaine / total restants) ; le risque d'un trade est le **minimum**, avec tous les plafonds pesés
  et enregistrés dans `RiskDecision.allowance`. Nouvelles portes `gate-weekly-loss` et `gate-performance-stop` (verrous
  persistants). Défauts : 15 trades/jour, 5 positions, perte hebdomadaire 10 %. Ancre de semaine persistée (migration 0004).
- Plafonds contractuels du fournisseur (FTMO 2-Step Challenge) appliqués aux règles effectives.
- Cockpit : types générés + fixtures mis à jour (le front n'affiche pas encore la semaine ni l'allocation).

**Défaut trouvé en vérifiant, corrigé** : la reconstruction d'historique au démarrage ne remontait qu'au début de la
*journée* ; un cœur lancé en milieu de semaine aurait sous-estimé la perte hebdomadaire. Elle remonte au début de la semaine.

**Mesuré** : pytest 2197 passés / 10 ignorés (`live_mt5`) ; ruff, mypy strict propres ; vitest 171/171, tsc, eslint propres.

**Ouvert** : voir « Points ouverts » de `context/domain/risk_rules.md` (déclencheur 200 $ sans effet tel qu'écrit, grille non
monotone, plafond de risque ouvert à 2 %). `migrate.py` non commité : non touché.

---

## 2026-10-09 (**fin de la migration Python : API, cockpit, capture graphique supprimée, agent 1.11, suppression du Gateway .NET**)

Demandes, mot pour mot : « reprends la migration python », « continu », puis en cours de route
« nous allons ajouter une modification on suprimant totalement la fonction de capture graphique, image du
graphique , capture de l'image de la transaction et juste garder les donner » (ADR 0018), puis, avec le texte
de la mission (`restructuration.md`) : « assure toi que cette restructuration soit completement mis en place
ainsi que la supressio total de l'ensemble du .NET Gateway ainsi que tout les elements lier a lui ».

**Fait** — branche `refactor/python-native-architecture`, commits **locaux** (rien de poussé, rien de déployé) :
- **API et flux** : FastAPI (garde jeton + Origin sur chaque requête, lectures comprises), WebSocket `/ws`
  (instantané, abonnement, contre-pression), 59 opérations, types TypeScript **générés** depuis les schémas du
  cœur ; S01 et l'analyse portés avec vecteurs d'or ; CLI et serveur MCP en lecture seule.
- **Cockpit** réécrit sur `lib/api` + `lib/websocket` + un store pur : plus de SignalR, plus de Risk Engine dans
  l'onglet, plus de source « mock » (le cœur a un mode simulé, `MT5_ENABLED=false`). Settings édite les limites de
  chaque compte, avec aperçu et report au prochain jour de trading ; le dossier d'un trade est une page de chiffres.
- **ADR 0018** : plus aucune capture graphique, on garde les chiffres (migration 0003 additive, script manuel pour
  la colonne de fenêtre).
- **Agent 1.11** : interrupteur d'homme mort (`DEAD_MAN`), capacité `dead_man`, `InpGatewayHost/Port` →
  `InpCoreHost/Port`, `gatewaySilentMs` → `coreSilentMs` ; compile à 0 erreur / 0 avertissement ; ses garanties
  structurelles sont des tests qui lisent sa source (éprouvés par mutation).
- **Suppression radicale** : `backend/` (.NET), `tools/mt5-observer/`, `scripts/start-live.ps1`, le service
  `backend` de Docker (et le conteneur et l'image `tradingos-backend` de la machine), les documents qui ne
  décrivaient que cela ; `docker-compose.yml` ne porte plus que la base ; `scripts/start.ps1` remplace le lanceur
  (`-Simulated`, `-Plan`). Les exports de bougies de l'observateur, que Git ne peut pas rendre, ont été **déplacés**
  dans `exports/observer-2026-09/` (gitignoré). Documentation vivante réécrite ; ADR, fiches et archives amendés
  par une note datée.

**Défauts trouvés en vérifiant pour de vrai, corrigés** : un verrou « Max drawdown guard » ouvert avant la première
lecture d'un compte ; le jeton du WebSocket écrit en clair dans le journal d'uvicorn ; un fichier de types généré
différemment selon les tests déjà exécutés ; un journal qui demandait 90 jours à une lecture limitée à 31 et affichait
« 0 / 3 » au lieu de tirets ; la confirmation d'un enregistrement de limites perdue avec le formulaire ; une
métrique « niveaux enregistrés » qui comptait des lignes et pas des stops ; deux contrastes sous 4,5 : 1.

**Vérifié** : 2094 tests Python, `ruff`, `mypy --strict` ; 171 tests Vitest, `tsc`, `eslint`, `next build` ;
12 écrans × clair/sombre × bureau/mobile dans un vrai Chrome contre le vrai cœur (terminal simulé) ; le parcours des
limites de bout en bout ; l'agent compilé par MetaEditor. **Non vérifié** : tout contre un vrai terminal MT5, un vrai
agent attaché, la vraie base `tradingos` (migrations 0001–0003 jamais appliquées dessus), `scripts/start.ps1` hors
`-Plan`. Rapport : `docs/architecture/python-native-migration-report.md`.

**À l'utilisateur** : relire et fusionner ; sauvegarder la base ; premier essai réel en `OBSERVE` (état,
« Prochaine action ») ; décider du sort des tables héritées (`db manual drop_legacy_tables`). Rien dans cette
session n'a relevé le plafond de mode, armé quoi que ce soit ni envoyé une commande.

---

## 2026-10-09 (**reprise de la migration Python** : réconciliation, autonomie, FRED, journal, runtime)

Demande, mot pour mot : « reprends la migration python » (2026-10-08, 17:50), puis
« continu ». Le sujet était sans ambiguïté ; l'état réel a pourtant été relu avant
d'agir (arbre propre sur la branche de refonte, aucun travail en cours, branche de
migration ancêtre directe). `refactor/python-native-architecture` a été avancée en
*fast-forward* sur le sommet de la refonte (`f364122`, ascendance vérifiée, aucun
fichier modifié) et l'arbre principal y a été basculé : le cockpit redessiné y est
intact.

**Fait** — cinq commits **locaux** (rien de poussé, rien de déployé) :
- `efde785` **réconciliation** : la trace de commande (`TOS ` + 16 hex de SHA-256, le
  calcul de l'EA) rattache une position, un ordre ou un deal à sa commande ; une
  commande UNKNOWN se règle depuis les données du courtier, par la même porte que
  l'agent ; un fill dont le rapport n'est pas arrivé n'est plus « inattendu » ;
  une position qui contredit une commande FAILED est la pire trouvaille.
- `bc96a20` **autonomie** : démarre toujours OFF (seul un HALT survit), monter est écrit
  avant d'être vrai, descendre n'attend jamais la base, fenêtre ARMED renouvelée par
  l'humain, readiness exigée en continu, arrêt idempotent.
- `c97ad69` **actualités FRED** : inconnu ≠ vide, un échec ne vide jamais le cache.
- `03a7f41` **journal** : captures T05 écrites par les événements, conformité T07 jugée
  côté serveur, dossier d'un trade de l'intention à la sortie.
- `9da8445` **runtime** : ordonnanceur, superviseur, moteur, readiness des 16 contrôles,
  conteneur.

**Défauts trouvés par des tests, corrigés** : la clé API FRED restait attachée à
l'exception (`__context__`) bien que le message soit assaini — l'erreur est maintenant
levée hors du `except` ; `RiskService.review` n'ajoutait `system_degraded` que si la
décision était approuvée ; une réconciliation illisible effaçait un constat critique (et
résolvait son incident) ; `ExecutionService.last_error` ne s'effaçait jamais ; le
rétro-remplissage de 1500 bougies coûtait 2,6 s à chaque banc de test (désormais réglable).

**Jugements à confirmer** (consignés dans `migration-map.md` §10) : UNKNOWN → SAFE +
RECONCILE et non HALT ; position inattendue → HALT ; terminal perdu → DISARM après 60 s ;
fenêtre ARMED renouvelée par l'humain ; « hors session » jugé avec les killzones du compte.

**Vérifié** : 653 tests (652 en suite complète + 1), `ruff`, `mypy --strict` sur 109 fichiers ;
banc du cœur complet avec une vraie prise TCP d'agent. **Non vérifié** : tout contre un vrai
terminal MT5, un vrai EA, la vraie base `tradingos` ou TimescaleDB (le cluster de test est
un PostgreSQL 18 nu) ; il n'existe pas encore d'API : le cockpit ne peut pas s'y brancher.

---

## 2026-10-08 (**refonte visuelle « ExponentValue Monochrome » : les 12 écrans, ADR 0017**)

Demande, mot pour mot : « nous somme entrain de redesigner la plateform en
appliquant le skills ui-redesign-from-reference en mode par defaut j'ai
recement clear la session pour nettoyer le context qui a atteint sa limite
peut tu analyse ou nous en somme et continu le redesigne ». Aucun modèle
visuel n'est fourni : le skill s'applique en mode par défaut. Un « continu »
nu avait d'abord été lu comme la reprise de la migration Python (dernier point
de reprise en mémoire) ; l'utilisateur a précisé, et rien n'avait été modifié.

**Où en était la refonte** (reconstitué depuis git et le rendu réel, le
contexte de la session précédente ayant été vidé) : jetons, coque, primitives et
8 écrans sur 12 faits, `tsc`/`eslint`/tests propres, tout **non commité** sur
`feat/ui-redesign-exponentvalue` (coupée le 2026-10-08 à 05:10 du sommet de la
branche de migration, `66d4274`). Restaient `/journal`, `/analyse`,
`/journal/[id]`, `/settings`, `loading`/`error`/`EmptyState`. L'ADR 0017 était
cité dans le code et le CSS **sans exister** ; `design_system.md` décrivait
encore l'ancien système menthe.

**Fait** : les quatre écrans (composition « liste » pour le journal, « résultats /
détail » pour l'analyse et la capture, « formulaire avec aperçu » pour Settings),
`EmptyState` illustré, `loading`/`error` à la silhouette d'un écran, `FilterBar`,
neuf composants de présentation nouveaux (journal, analyse, réglages) ; ADR 0017,
`design_system.md` réécrit, index des ADR. **Aucune logique métier modifiée** (le journal garde son propre fetch) ; seuls
écarts d'affichage : `formatQuote` (paires forex à 5 décimales), calendrier lundi
d'abord, « aucune capture » distingué de « capture illisible ».

**Défauts trouvés par la mesure, corrigés** :
- `muted-foreground` sur `muted` à 4,40:1 (pastilles grises) → `#6c6c75` ; les
  numéros de jour des calendriers teintés, à 4,40:1 aussi ;
- `/settings` débordait de 155 px sur mobile (grille sans colonne explicite) ;
- le graphique de capture avait une largeur fixe de 720 px (il suit maintenant son
  conteneur, et ne se démonte plus sur une mesure nulle passagère) ;
- des informations coupées par une ellipse : valeur-clé `$10,15…`, symbole `EURU…`,
  titres de panneau, instructions de la liaison MT5, codes de verrou — le bandeau
  et l'en-tête de carte mobile passent à la ligne, les valeurs s'enroulent ;
- en-tête de tableau grisé sur noir (la `className` d'une colonne allait aussi à
  son en-tête) ; « 0 / 0 » et « +$0.00 » en vert sur un journal vide ; « Failed to
  fetch » brut ; libellés anglais ; espaces perdues par le compilateur JSX après
  `{expr}` sur du texte multi-ligne (trois messages : `/journal`, `/market-context`,
  `/account`).

**Vérifié** : `tsc`, `eslint`, vitest (51 fichiers, 332 tests), `next build` (15
pages). 12 routes × (1440×900 clair, 1440×900 sombre, 375×812 clair, 375×812
sombre) = 48 chargements, huit détecteurs à zéro : débordement horizontal, thème
appliqué, squelettes bloqués, messages console, textes tronqués, espaces
manquantes, contraste réel AA de chaque texte rendu (détecteur lui-même éprouvé
sur des témoins illisibles), titre `h1` (avant : un débordement, trois écrans sans
titre). 15 contrôles d'interaction : bascule de thème et rechargement sans flash,
tiroir mobile (arrêt d'urgence présent — jamais cliqué), filtres du journal
cohérents entre panneau et tableau, anneaux de focus. Contrastes des 44 paires de
jetons, deux thèmes : toutes ≥ 4,5:1. États rempli, vide et backend éteint vus sur
les écrans alimentés par HTTP.

**Non vérifié** : le cockpit contre le vrai backend (éteint depuis le 2026-09-28) et
en source `backend` (SignalR) — seule la source mock a tourné ; les écrans HTTP
l'ont été contre un faux serveur en lecture seule à données synthétiques (aucun
numéro de compte réel). Piège rencontré : un build échouait sur
`.next/dev/types/validator.ts`, fichier généré corrompu par deux régénérations
simultanées — se règle en supprimant `.next/dev/types`.

**Commit et suivi, sur demande de l'utilisateur** (« commit tout en un seul commit
et push me egalement a jour les fichier de suivis du projet ») : un seul commit de
la refonte sur `feat/ui-redesign-exponentvalue`, avec la mise à jour des fichiers
de suivi — `state.md` (qui ignorait la migration Python), les fiches T05, T06 et
T07, le tableau §10 de `migration-map.md` (resté à « ⏳ » partout : il dit
maintenant l'état réel, 463 tests verts), l'étude de connexion (hors dépôt) et
l'index des ADR. Le push de cette branche publie aussi les **14 commits locaux
antérieurs** (snapshot de migration, I0–I2, ADR 0015 accepté, 7 commits Python) :
balayés avant envoi (motifs de secrets, e-mails, chemins personnels, fichiers
`.env` / presets / sauvegardes) sans rien trouver ; le login du compte de démo
Exness y figure, comme déjà dans `origin/main`. À décider : la fusion dans
`main`, et les points laissés ouverts par le design (ADR 0017).

## 2026-09-26, suite (**règles déduites de SCALP et de Marco ; spread sans plafond fixe ; relevé de spread corrigé**)

Demande : analyser *The SCALP Trading System* et *Liquidity Trap Strategy
(Marco Trades)*, puis en déduire les règles de spread, de risque et de
drawdown. En cours de route, décision de l'utilisateur, mot pour mot :
« peutit changement ne pas definir de regle de lmite de spread laisser et
s'adapter au regle du broker ».

**Lecture de Claude, à confirmer** : pas de plafond fixe par symbole ; seule
reste la porte de coût de S01 (`c` ≤ 0,25 du stop, spread lu en direct), à
la décision et au remplissage. Elle s'adapte déjà au courtier. La retirer
changerait S01. À construire avec le code (I6/I7) : la ligne « spread » de
l'ADR 0015, le contrôle de l'agent (`SPREAD_LIMIT_MISSING` → contrôle
relatif depuis le stop de la commande), la gate de spread du Risk Engine.

**Relevé de spread corrigé.** Le « EURUSDm 2,0 pips sans variation sur 9 h »
de l'entrée précédente date d'un samedi : `spread_log.jsonl` contient 3 684
relevés et une seule cotation bid/ask par symbole (marché fermé). Mesure
refaite depuis l'historique de ticks du courtier (démo Exness-MT5Trial9, 20
jours ouvrés du 31/08 au 25/09, un relevé par minute, lecture seule, nouveau
`tools/mt5-observer/spread_history.py`) : EURUSDm 0,8 pip, GBPUSDm 1,0 pip,
XAUUSDm 0,26 $, identiques dans toutes les minutes des killzones (pics
d'or à 08:30 NY) ; rollover EURUSDm jusqu'à 12,4 pips. Commission 0 sur
les 22 deals ; exécution au marché. Flux de démo à spread fixe : le compte
réel reste à mesurer.

**Analyse** : `02_Plan_Projet/regles-deduites-scalp-marco-2026-09-26.md`.
Points saillants : les chiffres du SCALP ne tiennent pas ensemble (50 % de
réussite en 1:3 à 1–4 trades par semaine donnerait 4 à 17 % par mois, pas
2 à 4 %) ; plancher de stop EURUSD 3,2 pips à 0,8 pip de spread ; à 0,1 %
par trade, la perte du jour (5 %) et la perte totale (10 % = 100 R) ne
peuvent être atteintes que par un dysfonctionnement. Huit décisions sont
soumises à l'utilisateur ; rien n'est décidé à sa place.

**Trouvé en chemin** :
- l'ADR 0015 (« sans clic » après la perte du jour) contredit T02c (accusé
  obligatoire pour tout verrou non chronométré) ;
- la barrière de l'agent `InpMaxOpenPositions = 3` rend inopérante la
  limite de 7 positions ; `InpMaxVolumePerOrder = 1.0` correspond à 0,1 %
  d'un compte de 40 000 $ sur EURUSD ;
- `resolve_broker_symbol("XAUUSD")` (`log_spread.py`) retient `XAUUSD247m`
  (contrat 24/7) et non `XAUUSDm` ; `spread_history.py` exige le nom exact.

Contrôles : `py_compile` sur `tools/mt5-observer/*.py`, unittest 34/34.

**Validation, mot pour mot** : « je valide tes decisions implemente les
parametre directement dna sle fichier […]\MQL5\Experts\TradingOsAgent\ea1.set
afin que je le load et l'integre dans lEA dans MT5 ». Lecture de Claude : là
où l'analyse proposait une valeur, c'est elle qui est retenue — porte de
coût de S01 seule pour le spread ; 2 positions et 4 trades par jour au lieu
de 7 et 7 ; pertes du jour (5 %) et totale (10 %) levées seulement par
accusé ; arrêts de stratégie à 20 R et à 50 trades ; taille coût compris,
ré-entrée 0,05 %, buffer du stop = max(1 pip, spread), 2 pertes de suite
dans la journée = fin de journée. **ADR 0015 amendé** (section
« Amendement »). Restent ouverts : capital de référence, plafond de stop à
7 pips, demi-heure de Francfort, spread du compte réel.

**Preset de l'agent** `tools/mt5-execution-agent/ea1.set` (gitignoré, UTF-16
comme MT5 l'écrit), aligné sur l'agent 1.10 : `InpMaxOpenPositions=2` ;
`InpMaxSpreadCsv=EURUSDm=0.01,XAUUSDm=10` (aucun plafond effectif ; sans
effet tant que `g_mode` est figé à OBSERVE) ; `InpMaxSpreadPoints` retiré
(n'existe plus depuis I1) ; `InpTradableLogins` et `InpClosableLogins`
explicitement vides ; `InpReportReplayMinutes=60`. `InpAccountId` recopié
sans être lu ni affiché. `InpMaxVolumePerOrder` reste à 1.0 jusqu'au capital
de référence (capital / 40 000 lot). Le reste des règles n'a pas d'entrée
dans l'EA : Risk Engine et configuration de l'autonomie, I6/I7 (ADR 0010 :
l'EA n'est pas le cerveau). Rien de commité.

## 2026-09-26 (**ADR 0015 accepté ; limites du compte réel ; S01 confirmée**)

Reprise au point d'arrêt (étude, « Suivi d'avancement »). Réponse de
l'utilisateur, mot pour mot :
1. « J'approuve l'ADR 0015 » ;
2. limites pour le compte réel : « risque par trade: 0.1% du capital »,
   « Daily loss 5.0% », « Max drawdown 10.0% », « nombre maximal de
   trades et de positions, 7 », « spread maximal par symbole, » (sans
   valeur), « heures de trading : session de London kill zone et de New
   york am / kill zone » ;
3. « je confirme S01 ».

**ADR 0015 accepté.** Conséquences écrites : charte v3 (principe 6),
`.claude/CLAUDE.md` (accords I3 à I8 ; Claude ne déclenche jamais d'ordre),
roadmap et catalogue (le bot autonome sort des exclusions). Rien
d'autonome n'existe encore dans le code : `g_mode` reste
`const MODE_OBSERVE`.

**Lecture des valeurs par Claude**, à corriger si elle est fausse :

| Limite | Valeur | Lecture |
|---|---|---|
| Risque par trade | 0,1 % | du solde au moment de l'ordre, comme le calcul de taille actuel |
| Perte du jour | 5 % | (équité à l'ancre du jour − équité) / capital de référence, comme la gate actuelle |
| Perte totale | 10 % | (capital de référence − équité) / capital de référence |
| Trades par jour | 7 | « trades et positions, 7 » lu comme 7 et 7 |
| Positions ouvertes | 7 | idem |
| Spread maximal | **manque** | par symbole ; l'autonomie refuse de démarrer sans |
| Fenêtres | killzones de S01 | Londres 02:00–05:00 et NY AM 07:00–10:00, heure de New York (`lib/setup/preconditions.ts`) |
| Stratégie | S01 | EURUSD seul ; XAUUSD suppose des seuils relatifs à l'ATR, non décidé |

**Manque aussi le capital de référence du compte réel** (Settings). Il est
vide pour Exness : les 10 % se mesurent alors depuis le solde au démarrage
du Risk Engine, un plancher qui glisse. L'autonomie refusera de démarrer
sans lui.

Spreads mesurés sur ce terminal (démo Exness, symboles `m`) : EURUSDm
2,0 pips (20 points) sans variation sur 9 h le 2026-09-12, killzone de
Londres comprise ; XAUUSDm 0,26 $ (260 points à 3 décimales) au p95 sur
214 000 ticks, killzones comprises. Un compte réel d'un autre type peut
différer.

**Trouvé en vérifiant** : la gate de spread du cockpit lit le seul symbole
de l'observateur (l'or, choisi par `start-live`) et calcule
`(ask − bid) / 0,01` (`lib/realtime/signalr-client.ts:473-476`). Sur
XAUUSDm, 0,26 $ donne 26, sous la limite de 40. Elle ne dit donc rien
d'EURUSD, et sur EURUSDm le même calcul donnerait 0 : **ce n'est pas une
gate par symbole**. À refaire avec le seuil par symbole (I1 dans l'agent,
puis le Risk Engine côté serveur en I6), l'unité fixée symbole par symbole.

**I0 terminé côté code** (détail : fiche EA-05 ; tableau des portes :
`context/security/security_principles.md`). Hub et écritures `/api` :
jeton du cockpit et Origin autorisée sur chaque requête, WebSockets seuls,
`AllowedHosts` loopback, jeton masqué dans les logs. Cockpit : `next dev`
sur `127.0.0.1`, `proxy.ts` refuse tout Host hors loopback, jeton remis
aux seuls scripts de la page. Observateur : jeton exigé, navigateurs
refusés ; le Gateway n'écrit plus un `agent.disconnected` toutes les 3 s
quand l'observateur est arrêté. `start-live.ps1` crée les jetons dans
`.env` (jamais affichés) et gagne `-Build`. Gates vertes (`dotnet test`
94/94, vitest 312/312, unittest 31/31, `tsc`, lint, `next build`).
Vérifié en réel sur une instance isolée, observateur réel compris ; le
conteneur n'est **pas encore reconstruit** (geste de l'utilisateur).
Trouvé en chemin : `start-live.ps1` ne se lisait pas sous Windows
PowerShell 5.1 (UTF-8 sans BOM, défaut antérieur) — corrigé ; un premier
démarrage de `next dev` après l'ajout de `proxy.ts` a servi 404 partout
sauf `/`, disparu au redémarrage, jamais revu (noté au runbook). Le jeton
de l'agent (9765) passe à I1.

**I1 terminé côté code** (détail : fiche EA-05, README de l'agent). Agent
1.10 : identité tirée du login du terminal (`InpAccountId` facultatif,
refus sans détacher), halt local persistant (bouton, `control.halt` qui
ne peut que le poser, fichier), instance unique, spread maximal par symbole
en unités de prix, jeton de la passerelle lu dans `MQL5\Files`, permissions
et EA étrangers publiés, store par login, trace d'ordre courte, rapports
renvoyés à la reconnexion. Passerelle : jeton de l'agent, ping et halt,
état de l'agent, `SubmitCommand` refuse un agent en halt. Harnais
`scripts/dev-submit-command.ts`. **Trouvé et corrigé** : les ids courtier
partaient en nombres alors que le contrat dit chaînes — le rapport du
premier vrai remplissage aurait été jeté ; la trace `"TradingOS " +
commandId` dépassait ce qu'un courtier garde (réconciliation aveugle) ; le
fil du cockpit ignorait les refus. Barrière vérifiée par lecture : un seul
`OrderSend(`, `g_mode` constante OBSERVE jamais affectée. Gates vertes
(MetaEditor 0/0, `dotnet test` 109/109, vitest 316/316, unittest 31/31,
`tsc`, lint, `next build`). **Rien n'est déployé** : le geste de
l'utilisateur (`start-live -Build`, réattacher l'EA avec
`InpMaxSpreadCsv`) précède les étapes 2 à 6 du README.

**I2 terminé côté code** (détail : fiche T12, incrément 3). L'observateur
publie type de compte, levier, hedging ou netting et permissions — jamais
le nom du titulaire (testé) — et s'arrête si le login du terminal change ;
la passerelle transmet ces champs et l'état de l'agent (instantané du hub,
`execution.agent.status` sur changement) ; le cockpit se remet à zéro au
changement de compte ; Account affiche la chaîne complète. Vérifié en
préversion mock (rendu). Gates vertes (vitest 332/332, `dotnet test`
116/116, unittest 34/34, `tsc`, lint, `next build`). D13 (réglages par
compte) reporté à I7.

## 2026-09-25 (**étude connexion/pilotage de l'agent ; I0 côté Gateway**)

Demande : connexion au compte MT5 depuis l'application, bouton pour
démarrer l'agent, prise de positions autonome, clôture de toutes les
positions — « je prends la responsabilité de tous les risques ». Étude de
conception en lecture seule (16 agents) :
`02_Plan_Projet/etude-connexion-pilotage-agent-2026-09-25.md`. Tout est
faisable ; chaque élargissement heurte une règle écrite (CLAUDE.md, ADR
0003, 0010) et demande un accord nommé ; aucune logique d'entrée validée
n'existe (S01 : 0 proposition). Plan en 9 incréments, I0 à I8.

L'utilisateur a dit « lance de I0 à I8 ». Commencé par I0 (aucune règle à
changer). Pour I3 à I8, les accords nommés restent à donner (CLAUDE.md :
un accord « explicite et séparé », qui ne se déduit d'aucune consigne
générale).

**I0, fait** : trois défauts du Gateway corrigés avant que les étapes 2 et
3 du README ne les rencontrent (détail dans la fiche EA-05) : BOM devant la
première commande (prouvé), registre d'agents global, rapports mal typés
qui mettaient la base « en panne ». `dotnet test` 75/75.

**Gestes Docker, faits par l'utilisateur** (l'outil me les refusait) :
- base recréée sur le vrai volume, liée à `127.0.0.1` (piège de volume :
  voir runbook). Vérifié : 26 tables identiques au relevé d'avant ; seules
  `envelopes` et `news_releases` ont grossi ;
- backend reconstruit : `/health` montre les nouveaux champs ;
- agent reconnecté au nouveau code : une instance, 12 heartbeats par minute.

Restent dans I0 : le hub (jeton, Origin) et `next dev` en loopback.

**Accords nommés donnés** (mot pour mot) :
- « J'approuve l'ADR 0013 (connexion depuis l'application) » ;
- « J'approuve l'ADR 0014, volet armement » ;
- « J'autorise EA-08 : fermeture globale, démo Exness d'abord ; je lève la
  décision du 2026-09-17 » ;
- « J'autorise EA-07 jusqu'à CONFIRM sur la démo Exness ».

**Paires (décision de l'utilisateur)** : XAUUSD et EURUSD ; GBPUSD mis de
côté pour plus tard. Appliqué à la liste de l'EA, à `start-live` et au
relevé de spread. S01 garde EURUSD seul : sa fiche exclut XAUUSD tant que
ses seuils ne sont pas relatifs à l'ATR. Autre défaut trouvé : un seuil de
spread unique (`InpMaxSpreadPoints = 50`) refuserait tout ordre XAUUSDm
(spread normal d'environ 200 points). À traiter par symbole dans I1.

**Argent réel (demande de l'utilisateur)** : passer directement au réel,
développement et tests sur fonds réels, plus de restriction sur la prise
de position ni sur le pouvoir de l'agent. Noté comme son intention. Claude
décline deux choses :
- un mode qui ouvre des positions seul : aucune logique d'entrée n'existe
  (S01 n'a jamais rien proposé) et Claude n'invente pas de stratégie ; ce
  serait l'ADR 0015 le jour où la question se pose ;
- retirer les garde-fous contre les bugs (volume maximum, stop
  obligatoire, liste de symboles, instance unique, idempotence) : ils ne
  changent rien au réalisme des données.

Le compte de la première exécution réelle reste à fixer au moment
d'I5 et I6 : les accords disent « démo Exness d'abord », la demande dit
« réel directement ».

**Arrêt de session** : tout est commité et poussé. Pour reprendre, lire la
section « Suivi d'avancement » en tête de l'étude
(`02_Plan_Projet/etude-connexion-pilotage-agent-2026-09-25.md`) : état
d'I0 à I8, étapes de reprise dans l'ordre, points ouverts. Au moment de
l'arrêt, la base et le backend tournent, l'agent est connecté,
l'observateur Python est arrêté.

**Suite, le soir.** Gestes de l'utilisateur, vérifiés à 23:52 :
- preset passé à `XAUUSDm,EURUSDm` ;
- agent rattaché, sur un graphique XAUUSDm (une instance, 12 heartbeats
  par minute) ;
- copie périmée supprimée.

**Décision de l'utilisateur** : le but de l'agent est une application
autonome, qui exécute des ordres selon la stratégie configurée, sans son
intervention. Les garde-fous doivent être cohérents avec l'autonomie. Pour
I5, le compte réel, « plus de démo ».

Claude révise sa position : il s'agit d'exécuter la stratégie de
l'utilisateur (S01), pas d'en inventer une. **ADR 0015 rédigé, statut
proposé.** Il retire, en mode autonome, les garde-fous qui demandent une
intervention humaine (validation de chaque ordre, bail renouvelé par
l'onglet). Il garde les limites automatiques : risque par trade, stop chez
le courtier, pertes maximales qui suspendent l'autonomie, maximums, arrêt
d'urgence, homme mort, et le Risk Engine côté serveur.

Il attend de l'utilisateur :
- son accord nommé ;
- les valeurs de ses limites ;
- sa confirmation de la stratégie.

Trajectoire révisée, I6 à I8 : Risk Engine côté serveur et taille depuis
les spécifications du courtier, configuration de la stratégie, puis
activation (étude, section « Suivi d'avancement »).

**Arrêt de session (2026-09-26, peu après minuit)** : ADR 0015 et ces
mises à jour sont commités et poussés. Pour reprendre, lire la section
« Suivi d'avancement » de l'étude. Deux choses sont en attente :
- de l'utilisateur, sur l'ADR 0015 : son accord nommé, ses limites et sa
  confirmation de la stratégie ;
- de Claude : finir I0 (jeton et Origin sur le hub, `next dev` en
  loopback), puis I1.

L'observateur Python est toujours arrêté.

## 2026-09-24, suite (**EA-05 connecté pour la première fois** — bug de framing corrigé)

Demandes : relancer la base TradingOS et arrêter `e-commerce-db-1` ;
expliquer l'erreur 4014 à l'attache de l'agent ; vérifier sa connexion,
corriger, recompiler ; commit + push.

**Base** : `e-commerce-db-1` arrêté (code 0), `tradingos-timescaledb`
relancé, sain en 6 s. Arrêté depuis 11:19 UTC (3 h 33), le backend s'est
reconnecté seul. `PersistenceWriter` a perdu 1362 événements en un seul bloc
au début de la coupure (11:19–11:28 UTC : données de marché et snapshots —
aucune position ouverte, aucun trade ce jour-là) ; les ~9 000 suivants,
restés en file, ont été écrits.

**EA-05, trois obstacles successifs, détail dans sa fiche** : presets à
`InpMagicNumber=0` (refus attendu) ; `SocketConnect` en 4014 — liste
d'adresses autorisées de MT5 vide, `127.0.0.1` ajouté par l'utilisateur ;
puis connexion TCP établie sans qu'un seul message soit lu : `SendRawLine`
retirait le `\n` de chaque ligne, depuis le premier commit de l'agent
(2026-09-12). Corrigé ; après réattache, **étape 1 du README passée pour la
première fois, avec traces** (agent reconnu par la Gateway, heartbeats en
base). Ce bug rendait impossible la vérification consignée le 2026-09-12 —
le constat « non corroborée » du 2026-09-23 est confirmé.

**Trouvé, non corrigé (tâches proposées à part)** : `/health.dbError` n'est
jamais effacé après rétablissement ; `Mt5AgentServer` désinscrit un agent
par clé de compte sans vérifier que c'est sa connexion (deux instances — le
cas s'est produit — ou reconnexion rapide ⇒ agent affiché déconnecté).

Docs : README de l'agent (prérequis 4014, une instance par terminal,
recompilation ⇒ réattacher, étape 1 corrigée — l'EA n'affiche que son
premier échec, un onglet Experts muet ne prouve rien), runbook (bascule du
port 5433, perte au début d'une coupure de base).

Gates : MetaEditor `0 errors, 0 warnings`. Seul le `.mq5` a changé côté code
— gates TS/C#/Python non relancées, rien de leur périmètre n'a bougé.

## 2026-09-24 (**refonte visuelle du cockpit sur shadcn/ui — ADR 0012** ; T12 commité)

Demande : améliorer le dashboard d'après une maquette
(`05_screenchot/dashboar.jpg`) — icônes modernes et lisibles, Settings en
bas de la barre latérale, cartes qui remplissent l'espace, barre du haut
réduite au seul compte, palette discrète, bibliothèque shadcn/ui.

**T12 d'abord commité** (`1e8b19b`, sur accord) pour que la refonte ait son
propre commit. **Décision de l'utilisateur** : l'arrêt d'urgence va en bas
de la barre latérale (options : barre latérale / menu du compte / Command
Center seul).

**Livré** : shadcn/ui installé par sa CLI (jamais `init`, qui aurait réécrit
les jetons) ; jetons renommés dans 40 fichiers (`muted`/`accent`
entraient en conflit avec shadcn) ; `Card` → `Panel` dans 27 fichiers ;
nouvelle coque (barre latérale repliable, en-tête titre + compte) ; Command
Center, Pré-vol et Positions recomposés ; champs, boutons et barres au
format shadcn. **Rien de sécurité n'a été retiré, tout a été placé** :
conformité (T07) en tête du Command Center, publication/blackout (T03) et
arrêt d'urgence (T02a) en bas de la barre latérale sur tout écran, liaison
et persistance sur la pastille du compte. ADR 0012 amende l'ADR 0003
(dépendances front, densité).

**Défaut trouvé en vérifiant, corrigé** : `useJournalWindow` transformait un
refus (503) en historique vide — donc 100 % de conformité affichés base
arrêtée, contraire à son propre contrat. Vu à l'écran : la base TradingOS a
été arrêtée en cours de session (arrêt propre, code 0) au profit de
`e-commerce-db-1` — pas par moi ; la vérification a continué en mock, et les
états d'échec ont pu être vus pour de vrai.

Gates : `tsc`, `eslint`, `next build` propres ; 303 tests Vitest. Lenteur de
la machine notée (build 2 min 40 ; hydratation en dev jusqu'à 30 s).

---

## 2026-09-23 (**T12 incrément 2 — écrans Account et Settings ; environnement réel préparé ; l'agent EA-05 n'a jamais tourné dans le terminal**)

Demandes : « la partie connexion aux comptes propfirm ou FTMO et celui d'un
broker ou Exness à travers deux nouvelles interfaces Account et Settings »,
puis en cours de route « met en place l'environnement pour recevoir mes
données réelles des deux côtés pour se connecter et rendre l'EA
opérationnel ». Fiches : T12 (incrément 2), EA-05 (entrée du jour).

**Frontières posées avant tout code** : « connexion » ne sera jamais un
formulaire d'identifiants (ADR 0003, `.claude/CLAUDE.md`) ; « EA
opérationnel » = agent EA-05 connecté en mode observe — rendre `CONFIRM`
atteignable reste EA-07, pas déduit d'une demande générale.

**Account & Settings.** La décision T12 n°6 (configuration par commit,
tranchée à l'ingénierie) est révisée par l'utilisateur : les *faits* d'un
compte — challenge FTMO, capital de référence Exness, reconnaissance du
broker — s'éditent dans Settings, sous un verrou anti-tilt décidé par le
backend au moment d'écrire (immédiat seulement si aucune séance n'est en
cours, sur aucun compte ; sinon au prochain jour de trading). Les *règles*
restent dans le code. Vérifié en réel : écriture reportée, annulation,
diffusion d'un onglet à l'autre, refus 400/404/409 ; données de test
supprimées ensuite. Deux défauts vus à l'écran, corrigés.

**Une affirmation de ma propre fiche, corrigée dans la session** : « aucune
course » sur l'ancre du jour était faux — l'ancre venait de la base, écrite
de façon asynchrone. Elle vient maintenant de l'événement et ne recule jamais
au sein d'un compte (`nextDayAnchor`, testé). Le même mécanisme touche
probablement T02a (compteur de trades lu contre l'ancre de la veille à minuit
serveur → faux verrou « max trades » possible) : plausible, **non vérifié**,
signalé à part.

**Environnement réel** : `scripts/start-live.ps1` (base, backend, observer
sur le symbole du terminal détecté par `probe_terminal.py`, cockpit ; S01 en
option) — exécuté jusqu'à l'étape MT5, fermé. Agent EA-05 installé par
jonction dans le terminal, recompilé 0/0, barrière relue dans le code.

**Trouvé en le préparant — inconfortable, vérifié deux fois** :
`TradingOsAgent` n'a jamais été chargé dans ce terminal (journaux MT5 du
18/05 au 18/09 : seuls deux EA tiers, en juillet), et la base n'a aucune
trace du chemin d'exécution depuis sa création (0 commande, accusé, rapport,
scan). La vérification réelle d'EA-05 du 2026-09-12, consignée sur
déclaration, n'est pas corroborée : à refaire.

**Machine** : Smart App Control désactivé — `dotnet test` passe en natif ;
`e-commerce-db-1` (autre projet) partage le port 5433 avec TradingOS —
arrêté pour la vérification, le choix de celui qui tourne revient à
l'utilisateur.

Gates : `tsc`, `eslint`, `next build` propres ; **303 tests** Vitest (+34) ;
`dotnet build` 0/0, **`dotnet test` 58/58** (+24) ; Python 23/23 (+6) ;
MetaEditor 0/0. Non commité.

---

## 2026-09-21 (**T12 incrément 1 — profils FTMO / Exness, et une faille du Risk Engine corrigée**)

Demande : « une configuration interne de connexion propfirm FTMO ou un compte
direct Exness ». Fiche : `context/product/tools/T12-prop-firm-control-center.md`.

**Ce que « connexion » veut dire ici, établi avant tout code** : l'observer
appelle `mt5.initialize()` sans identifiant et suit le terminal que le trader
a ouvert. Aucun mot de passe broker n'a sa place dans l'application — ni
utile, ni permis (`.claude/CLAUDE.md`). Le cockpit reconnaît la firme au nom
du broker que MT5 transmet ; aucun numéro de compte n'entre dans le code.

**Faille trouvée en lisant le code, pas en la cherchant** : la perte max
était mesurée depuis le solde au moment où le cockpit s'était connecté,
remis à zéro à chaque resynchro. Chez FTMO elle se mesure depuis la taille du
challenge, fixe. Sur 10 000 $, −600 $ le jour 1 puis cockpit rouvert : le
gate autorisait un plancher à 8 460 $ au lieu de 9 000 $. Corrigé dans
`recomputeRisk` ; la perte journalière n'avait pas ce défaut (ancre T02a).
C'est la règle qui a clôturé le challenge 511333949 — compte jamais relié à
ce système, l'outil n'y est pour rien, mais il ne l'aurait pas empêché.

Trois décisions validées : un compte à la fois (le multi-compte simultané
reste T11) ; gabarit FTMO 2-Step 10 000 $, règles **sourcées par les exports
MetriX de l'utilisateur** (EA-04 les avait laissées en `TODO` faute de
source) ; Exness en direct à 5 %/10 %, choix de l'utilisateur contre une
recommandation à 3 %/8 %, appliqué tel quel.

**Vérifié contre FTMO lui-même** : les quatre journées réelles de 511333949
(« Résumé quotidien ») redonnent exactement les quatre verdicts de FTMO. Deux
autres trous bouchés au passage : les trades `XAUUSD` (nommage FTMO)
sautaient en silence le contrôle de taille ; le mock se disait « 100k » face
à un challenge configuré à 10 000 $.

**Non vu à l'écran** : le tableau des objectifs rempli — backend et base à
l'arrêt toute la session (`Exited (255)`, non relancés sans accord). Vus :
les états « non reconnu » et FTMO de `/comptes`, et le Command Center.

Gates : `tsc`, `eslint`, `next build` propres, **269 tests** (+22). Non
commité.

---

## 2026-09-20 (suite — **écran « Analyse de compte » livré** : le modèle FTMO adapté, discipline en tête, sans conseil)

Enchaîné sur la refonte d'architecture ci-dessous, sur demande directe
(« fait l'écran analyse de compte »). `/analyse`, neuvième écran.

**Une tension de fiche levée explicitement, pas contournée.** La fiche T08
(Décision 1) a écarté une page cockpit pour la revue hebdomadaire : « un
document qui se lit une fois et se garde… ce serait un second /journal ».
Cet écran est un autre objet, et la distinction est écrite dans
`information_architecture.md` : T08 rend **une semaine dans un fichier**,
`/analyse` lit **n'importe quelle plage à l'écran**, et calcule surtout des
dimensions que T08 n'a jamais eues — durée de trade, taille de position,
jour d'ouverture *contre* jour de fermeture, heure d'entrée, sens. Pas de
table de trades : sur ce point la fiche avait raison, `/journal` la porte
déjà.

**Trois écarts délibérés avec le modèle FTMO**, tous tenus par du code :
discipline avant P&L dans l'ordre de lecture (ADR 0001) ; **aucun conseil**
— FTMO clôt ses blocs par « focus only on those particular trades that
turned out successful for you », soit la sélection a posteriori qui a mis
fin à la recherche d'edge (ADR 0002), et un test interdit ce registre
(`narrative.test.ts`, « never gives trading advice ») ; aucune table de
trades.

**Ce qui a été mutualisé plutôt que recopié** — c'était la troisième copie
dans chaque cas : `lib/journal/types.ts` (forme d'un trade clôturé, T08 y
est branché), `lib/journal/use-journal-window.ts` (couple trades +
lockouts), `lib/compliance/summarize.ts` (chiffres de conformité, purs),
`lib/compliance/labels.ts`. `useComplianceRate` n'est plus qu'une politique
de fenêtre glissante par-dessus.

**Vérifié contre les vraies données, pas seulement en tests.** Les fonctions
pures exécutées sur le compte 477029930 (2026-06-01 → 2026-09-21) : 9
trades, +$25,27 net, 33 % de conformité, 6 `LOCKOUT_ACTIVE` — les quatre
recoupent exactement T08 et `state.md`. Et **chaque ventilation somme au
même net** : durée (−0,90 + 53,45 − 27,28), taille (0,30 + 52,25 − 27,28),
sens (53,20 − 27,93) = +25,27. T08 relancé après le déplacement de type :
fichier régénéré identique à la référence du 2026-09-17.

**Préversion mock alignée sur un compte réel, dans la foulée et sur demande.**
Le mock servait `account-001`, qui n'existe dans aucune base : `/journal`,
`/positions`, `/analyse` et le badge de conformité y étaient vides en
permanence. `lib/mock/initial-snapshot.ts` lit désormais
`NEXT_PUBLIC_MOCK_ACCOUNT_ID`, défaut `"account-001"`.

**Variable d'environnement et pas constante, délibérément** :
`.claude/CLAUDE.md` pose « Aucun identifiant de compte n'est jamais demandé,
stocké ou partagé », et le coder en dur l'aurait poussé sur le remote.
`.env*` est gitignoré, `.env.example` documente la variable sans valeur. Quand
elle est renseignée, le libellé du compte passe à « Compte réel — flux
simulé » : l'equity et les positions restent scriptées, seul le côté journal
devient réel, et le mélange doit rester visible.

**Ce que l'activation a révélé immédiatement** : `/risk` est passé de « 100 %
conforme, 0 verrou » à **33 % hors cadre, 6 trades non conformes sur 9, et
cinq verrous réels** — kill switch du 2026-09-15 (3 min, acquitté) et quatre
« Daily loss guard » du 2026-09-14 (19 h 17, acquittés). La trace exacte des
deux incidents de Vague 1, affichée sans qu'on la cherche. Un écran de
discipline qui affiche 100 % parce qu'il n'a rien à lire est pire qu'un écran
vide.

**Le rendu peuplé de `/analyse` est donc vérifié** : les nombres à l'écran
sont identiques à ceux calculés hors-écran (9 trades, +$25,27, 56 % de
réussite, rapport 1.49 ; ventilations durée/taille/sens sommant toutes à
+25,27).

Gates : `tsc` clean, `eslint` clean, **247 tests verts** (+29).

---

## 2026-09-20 (**refonte de l'architecture d'information du cockpit** — le Command Center passe de ~104 valeurs à ~25, trois écrans vides sont remplis, deux sont supprimés)

Session d'interface, déclenchée par une remarque de l'utilisateur : « le
command center semble très chargé, trop d'information, difficile de se fixer
ou trouver une information directement ».

**Diagnostic chiffré avant de toucher quoi que ce soit** : ~104 valeurs
distinctes dans un viewport, et surtout quatre horizons de temps mélangés
(maintenant / aujourd'hui / ce mois / structure de marché) sans qu'aucune
question ne soit posée. En parallèle, cinq des dix entrées de navigation
étaient des placeholders « not built yet ».

**Règle retenue, validée par l'utilisateur : un écran, une question.** Le
détail et la cartographie complète sont dans le nouveau
`context/frontend/information_architecture.md` — ce fichier ne le répète pas.

- **Command Center** : ligne de verdict « Armé / Pas armé » en tête, quatre
  KPI au lieu de huit (les quatre retirés étaient des composantes d'une même
  question, désormais la tuile « Marge avant verrou »), positions ouvertes.
- **Trois écrans vides remplis** avec ce qui en sortait : `/market-context`,
  `/risk` (renommé « Risque & Discipline »), `/agents` (« Agents & Audit »).
  Rien n'a été perdu dans le déplacement.
- **Deux écrans supprimés** : `/settings` (rien à configurer) et `/replay`
  (attend le pipeline analytics). `PnlCalendar` supprimé aussi — `/journal`
  a déjà un `MonthCalendar` plus riche, alimenté par la base.

**Trois surfaces de données trouvées sans aucun écran**, en cartographiant
les endpoints backend contre leurs consommateurs front : `/api/audit/recent`
(zéro consommateur — la piste d'audit d'un système qui se revendique
auditable vivait derrière `curl`), l'historique des lockouts, et le
calendrier FRED réduit à un chip. Les trois ont servi à donner du contenu
propre aux écrans receveurs.

**Deux duplications supprimées** : la règle « armé / pas armé » (deux copies)
vit maintenant dans `lib/cockpit/verdict.ts`, pur et testé (8 tests) ; le
calcul du taux de conformité T07 dans `lib/compliance/use-compliance-rate.ts`,
un fetch pour le badge et la nouvelle jauge.

**Un bug backend trouvé en vérifiant, pas en cherchant** : `Cockpit:DashboardOrigin`
n'acceptait qu'une seule origine (`http://localhost:3000`), donc **tout panneau
adossé à HTTP était cassé sur le port 3001** — le preview mock déclaré dans
`.claude/launch.json`. Journal, positions et badge de conformité y échouaient
en CORS opaque, ce qu'on lisait depuis des semaines comme « pas de données ».
La config accepte désormais une liste ; `docker-compose.yml` déclare 3000 et
3001. Conteneur reconstruit, en-tête vérifié.

**Analyse des modèles de référence** (`05_screenchot/`, demandée en début de
session) dans `context/frontend/visual_reference_ftmo_journal.md` : le journal
type TradeZella, et les deux exports FTMO (Analyse de compte, Account MetriX).
Le MetriX est le plus proche de notre produit — sa jauge de discipline est
l'ancêtre direct de `DisciplineGauge`, re-pointée sur le taux de conformité
T07 plutôt que sur le P&L.

Vérifié : `tsc` clean, `eslint` clean, 218 tests verts, les huit écrans
rendus à l'écran sur le port 3001. **Non vérifié** : `dotnet test` reste
bloqué par Smart App Control (runbook §2) — le changement C# est couvert par
`dotnet build` et par la vérification de l'en-tête CORS en direct.

---

## 2026-09-20 (**bilan de la killzone NY AM du 18/09** — S01 refuse pour une raison de marché ; tout est à l'arrêt)

Suite du 2026-09-18, après `1210fae` (poussé : correctif `connectionGate` +
pipeline S01 débloqué, voir les deux entrées ci-dessous).

**Relance du pipeline après un redémarrage de session.** État trouvé : un
worker survivant — une seule chaîne de processus, pas de doublon — mais
l'exportateur mort, donc un worker qui relisait depuis ~8 min un instantané
figé. Tout ce qui portait `run-setup-detection` arrêté, puis exportateur et
worker relancés ; vérifié par l'heure de création et le PID parent de
chaque chaîne (une instance de chaque). C'est l'envers du piège noté plus
bas (`TaskStop` ne tue pas l'arbre) : ce que la fin d'une session laisse
vivant est imprévisible, un composant peut survivre pendant que l'autre est
mort.

**Killzone NY AM du 2026-09-18 (11:00→14:00 UTC), un seul worker : 356
évaluations, toutes bloquées à `range_location`** (étape 2/9), sur EURUSDm
et GBPUSDm — « price is discount, need premium for a sell » : biais baissier,
donc vente uniquement au-dessus de l'équilibre du dealing range 1H, et le
prix est resté en dessous toute la killzone. Aucun rejet
`precondition_calendar` : la gate FRED, débloquée le matin même, ne bloque
plus. La killzone de Londres du même jour avait atteint `sweep` (étape 4/9),
donc franchi l'étape 2 à ce moment-là.

**Ce que ça établit, et ce que ça n'établit pas.** Le refus est compatible
avec la règle de S01 ; « le marché n'a pas donné le retracement » est
l'hypothèse la plus simple, **pas une vérification** — je ne l'ai pas
recoupée avec un recalcul indépendant du dealing range sur les bougies H1
brutes. Les étapes 5 à 9 (déplacement/MSS, entrée, stop, portes de coût et
de R:R, sorties) n'ont toujours jamais été atteintes ; les seuils de S01
(`c = 0,25`, 1:3, corps 1,5 × ATR) restent posés, pas mesurés.

**Fausse alerte de mon propre moniteur, corrigée.** Il annonçait « dernière
évaluation il y a 702 min » alors que le pipeline était sain (`event_at` à
1-2 min) : `${latest_event% *}` ne retirait pas un suffixe de fuseau mais
**l'heure**, ne laissant que la date — donc « depuis minuit ». Le format
réel de Postgres (`2026-09-18 11:41:00+00`) se lit directement avec
`date -d`. À retenir : tester l'arithmétique d'une alerte sur la vraie
sortie de la source, pas sur le format qu'on croit recevoir.

**État constaté le 2026-09-20 à 12:28 UTC (dimanche, marchés fermés) : tout
est à l'arrêt.** Les deux conteneurs sont sortis en code 255 environ 12 h
plus tôt (arrêt non propre de Docker Desktop ou de la machine, cause non
investiguée), MT5 est fermé, plus aucun observer, exportateur ou worker.
Git propre sur `1210fae`. Rien n'a été relancé : marchés fermés, et MT5
demande une ouverture manuelle.

Fichiers de suivi mis à jour dans le même passage : `state.md`, fiche EA-02,
index des fiches, `roadmap.md` (note T09), `runbook.md` (emplacement de la
clé FRED corrigé, nouvelle section 5 « Pipeline de détection S01 », ordre de
redémarrage après arrêt non propre), `03_Suivi_Projet/Suivi.md`. Rien de
committé. **Question ouverte, ajoutée à `state.md`** : superviser le
pipeline EA-02 ? Le critère de réussite de S01 mesure un échantillon de
séances, et chaque arrêt silencieux en perd.

---

## 2026-09-18 (suite — **S01 s'exécute enfin** : trois gates structurellement fermées, trouvées et corrigées)

Demande initiale : « analyser la stratégie de l'EA, trouver les faiblesses
dans ses prises de position, optimiser ses gains ». Deux corrections de
cadrage avant tout diagnostic. D'abord, **l'EA n'a pas de stratégie** :
`TradingOsAgent.mq5` est un exécutant (connexion, heartbeat, validation,
accusé), son `OrderSend` reste mort. La stratégie, c'est S01, détectée par
EA-01/EA-02. Ensuite, « optimiser les gains » est fermé par ADR 0001 (le KPI
est la conformité, pas le P&L) et ADR 0002 — dit une fois, sans y revenir,
et la suite a montré qu'il n'y avait de toute façon rien à régler.

**Le détecteur n'avait jamais rien proposé, et aucune des trois causes
n'était la stratégie.** Détail complet dans `state.md` (« Ce qui bloque ») :
gate calendrier sans données (370 évaluations sur 370 tuées le 15/09),
exportateur écrivant dans un dossier que personne ne lit (instantané figé
depuis trois jours), et surtout **H4/D1 agrégées depuis 25 h de M1 → 2
bougies D1**, alors que `dailyBias` a besoin d'au moins 5 bougies par
timeframe pour un seul swing : le bras D1 renvoyait `neutral`
inconditionnellement, l'étape 1 était infranchissable quoi que fasse le
marché. Le commentaire de l'exportateur affirmait le contraire sans que
personne ne l'ait mesuré.

Correctif retenu par l'utilisateur parmi deux options : **bougies natives
MT5** (H1/H4/D1, 500/300/300) plutôt qu'augmenter `--bars` — plus juste, la
journée D1 étant celle du broker et non un bucket UTC (même distinction que
l'ancre T02a). Révise la décision « agrège M1 → H1/H4/D1 » de la fiche
EA-02.

**Résultat vérifié en direct** : l'entonnoir passe de « jamais démarré » à
`sweep`, étape 4/9 — biais H4/D1 validé, dealing range H1 ancré, liquidité
cartographiée, et le refus porte désormais sur une condition de marché.
Premier refus légitime de l'histoire du projet.

**Deux erreurs de ma part dans cette session, corrigées et notées** : (1)
j'ai affirmé que les killzones étaient en UTC fixe — faux,
`lib/setup/preconditions.ts` fait bien du NY DST-aware via `Intl` ; j'avais
déduit au lieu de lire. (2) J'ai lancé l'exportateur avec le mauvais
`--out-dir`, en suivant ma propre note mémoire qui était fausse — note
corrigée. **Piège d'outillage** : `TaskStop` ne tue que le shell, pas
l'arbre `node`/`python` ; quatre workers ont tourné en concurrence sur la
même clé primaire, la base affichant le verdict du plus rapide et non celui
du code courant. Tout chiffre d'entonnoir lu avant le nettoyage est à jeter.

Gates : `tsc`, `lint`, `py_compile` verts. Rien de committé.

---

## 2026-09-18 (**bug de `connectionGate` corrigé** — le gate lisait l'observer, pas l'agent d'exécution)

« Phase suivante » : T10 était la suite sans réserve, mais avant de l'ouvrir
j'ai saisi l'occasion notée dans `state.md` — vérifier enfin à l'écran, avec
le vrai backend (possible depuis sa conteneurisation), les pages jamais vues
rendues avec de vraies données. `/journal` (T06/T07) est correct : les 6
violations de lockout, les P&L exacts, les ventilations, les liens Capture.

**Mais `/preflight` affichait « Execution agent — connected » alors que
`/health` répondait `agentConnected: false`** et qu'aucun agent EA-05 n'était
connecté — seul l'observer Python tournait. Cause confirmée en lisant le
code : le tableau `agents` envoyé au cockpit n'est alimenté **que** par le
hello de l'observer (`Mt5ObserverClient` appelle `SetHello` ;
`Mt5AgentServer` ne touche jamais `GatewayState`), et `recomputeRisk()`
dérivait `agentConnected` de ce tableau. Le gate répondait donc « le flux de
marché est up », lu comme « un ordre peut atteindre MT5 ». Pas seulement
cosmétique : ce booléen alimente `evaluateRiskState`, donc le Risk Engine
lui-même. Sans conséquence live tant qu'`OrderSend` reste fermé, mais
c'était exactement la fausse confiance que T09 existait pour supprimer.

Le mock l'avait masqué (`mockAgents()` fabrique un agent « connected ») —
la vérification d'origine de T09, faite en mode mock, ne pouvait pas voir le
câblage réel. Leçon qui vaut au-delà de ce bug : le mode mock débloque le
rendu, il ne vérifie pas le câblage.

Correctif et détail complet dans la fiche T09 (entrée 2026-09-18) :
`Mt5AgentServer.IsConnected` devient une donnée de premier ordre
(`CockpitSnapshotDto.ExecutionAgentConnected` + nouvel événement
`execution.agent.connection` diffusé depuis un `ConnectionChanged` qui
n'était que loggé), `executionAgentConnected` dans le store en fail-closed,
et deux libellés qui présentaient l'observer comme un agent d'exécution
corrigés (`AgentHealthPanel`, tuile KPI).

**Vérifié contre le vrai backend, pas en mock** : `/preflight` affiche
désormais « no agent connected » et 3 points bloquants au lieu de 2,
l'observer toujours connecté et les autres gates sur de vraies valeurs.
Gates vertes (tsc, lint, vitest 210/210, `dotnet build` 0/0, `next build`) ;
`dotnet test` toujours bloqué par Smart App Control.

T10 n'est pas commencé — cette correction a pris la place de la phase.

---

## 2026-09-17 (suite — **backend conteneurisé**, contourne le blocage Smart App Control)

Demande explicite (« mets le backend dans Docker ») après le backend resté
down à la fin de l'entrée précédente. Périmètre confirmé avant de coder :
« le backend » = `TradingOs.Host` (+ Gateway/Persistence/Contracts, ses
dépendances de projet) — l'observer Python et MT5 restent natifs sur
Windows, jamais conteneurisés (MT5 ne tourne pas dans un conteneur Linux).

Deux pièges réseau trouvés en lisant le code avant d'écrire le Dockerfile,
tous deux corrigés avant le premier `docker compose up` :

1. **`Mt5AgentServer` liait `IPAddress.Loopback` en dur** et `Program.cs`
   appelait `app.Run("http://localhost:5080")` en dur — dans un conteneur,
   le loopback interne n'est joignable par aucun port publié (Docker route
   vers l'interface du conteneur, pas vers son 127.0.0.1). Nouveau
   paramètre optionnel sur `Mt5AgentServer` (`bindAddress`, défaut
   `IPAddress.Loopback` — inchangé pour le run natif) et `Cockpit:ListenUrl`
   / `Cockpit:AgentBindAny` (nouvelles clés de config, défauts identiques au
   comportement natif). Seul `docker-compose.yml` les bascule à `0.0.0.0` /
   `true` ; le port publié côté hôte reste restreint à `127.0.0.1` dans les
   deux cas, même posture qu'avant.
2. **Conflit de réseau Docker** : `tradingos-timescaledb` tournait déjà sous
   un nom de projet compose différent
   (`trading_operating_system_algorithmique_default`, confirmé par
   `docker inspect`, pas deviné), pas celui que ce dossier (`04_code`)
   aurait produit par défaut. `docker-compose.yml` pointe désormais
   `networks.default` dessus en réseau externe — `backend` peut résoudre
   `timescaledb` par son nom sans recréer le conteneur existant ni toucher
   à son volume de données. `docker compose up -d --no-deps backend` évite
   par ailleurs tout conflit de nom de conteneur à chaque démarrage.

Nettoyage additionnel : l'image runtime (`aspnet:10.0`, Debian slim)
n'embarque pas `libgssapi-krb5-2` — Npgsql le sonde par défaut avant de
retomber sur l'authentification par mot de passe réellement configurée ; la
connexion marchait déjà mais loggait une fausse alerte (« cannot open
shared object file ») à chaque tentative. Ajouté au Dockerfile, logs
propres depuis.

**Vérifié en direct, de bout en bout, avec de vraies données** — pas
seulement les gates : `docker compose up -d --no-deps --build backend` →
`/health` répond `db: "ok"` → observer Python lancé (MT5 déjà ouvert,
compte 477029930) → `docker logs` : « MT5 observer connected » →
`persisted` passe de 3 à 186 → cockpit natif (`NEXT_PUBLIC_REALTIME_SOURCE
=backend`, `.env.local` intact) : compte réel affiché (Exness Technologies
Ltd, XAUUSDm), 33 % conformité (7j), `WS connected`, `Persistance OK`,
9 gates du Risk Engine rendus avec les vraies valeurs. Négociation SignalR
(`/hub/cockpit/negotiate`) et endpoints REST tous 200. `dotnet build`
natif toujours vert (0 erreur/warning) — seule l'exécution native reste
bloquée par Smart App Control, sans rapport avec ce changement.

`context/infrastructure/runbook.md` mis à jour (section 2 restructurée,
point de fragilité ajouté). Le blocage backend noté dans l'entrée
précédente est résolu par ce chemin, pas par un changement côté Windows.

---

## 2026-09-17 (suite — **T02c livré**, durcissement du lockout ; backend réel resté down)

« Phase suivante » relancé après T09 : l'incident de lockout du 2026-09-17
(voir entrée T15 ci-dessous et `state.md`) était resté sans réponse deux
choix de suite d'affilée — signalé cette fois plutôt que réavancé par
défaut. Traité avant toute nouvelle phase, sur demande explicite (« On
durcit le verrou, pas juste un ralentisseur »).

Vérifié en direct contre la base avant de proposer quoi que ce soit (pas
seulement relayé depuis `state.md`) : les 6 trades EURUSDm pendant lockout
confirmés exacts (`risk_lockouts`, `position_opens`, `closed_trades`) —
P&L cumulé +$0,30, donc pas une question d'argent. Un point relevé en plus,
jamais documenté avant : sur le lot du 14, plusieurs trades s'enchaînent en
moins d'une minute (47 s, 67 s) juste après le déclenchement — un rythme
proche du mode d'échec que T02 cible, sans martingale (taille constante).

Un vrai mur (refermer une position automatiquement) exigerait `OrderSend`
donc EA-07 — refusé explicitement comme option : préconditions non remplies
et circularité (Vague 1 n'est pas close à cause de cet incident précis,
s'en servir pour ouvrir la barrière aurait été l'inverse de la logique
voulue). Décision retenue : « Durcir sans exécuter » — détail complet
(conception, décisions validées, incréments, vérification) dans
`T02-lockout.md`, section T02c.

**Découverte d'environnement, sans rapport avec le code** : Smart App
Control (Windows) bloque le chargement de tout binaire .NET fraîchement
recompilé sur cette machine — confirmé par le journal Code Integrity
(« did not meet the Enterprise signing level requirements »), pas une
vérification en cours, un refus déterministe. `dotnet build` reste propre
(0 erreur) ; `dotnet test` et le backend réel (`dotnet run`) ne le sont pas.
En arrêtant l'ancien process pour débloquer le build (piège DLL verrouillée
connu, voir `reference_local_environment`), j'ai perdu la capacité de le
relancer — le backend est resté down à la fin de la session, en attente
d'une décision de l'utilisateur (ajuster Smart App Control, signer les
builds de dev, ou faire tourner le backend en conteneur). Aucun impact sur
MT5 ni le trading manuel — uniquement le pont cockpit ↔ MT5.

Gates vertes : tsc, lint, vitest (210/210), `dotnet build`, `next build`,
`python -m py_compile`. Vérifié visuellement en mode mock (nouvelle config
`cockpit-dev-mock` dans `.claude/launch.json`, port 3001, `.env.local` de
l'utilisateur intact) : les deux nouvelles bannières et le kill switch
d'origine se comportent comme prévu.

Ne change pas la conclusion sur Vague 1 : toujours ouverte, le durcissement
prévient une récidive mais ne referme pas ce qui s'est déjà passé.

---

## 2026-09-17 (suite — **T09 livré** ; premier rendu vérifié à l'écran depuis T05)

Choisi avec sa suite pré-autorisée (« Vague 3 — T09/T10, puis T19 »).

**La cartographie a réduit l'outil avant d'écrire une ligne.** Trois des
promesses de la fiche d'origine existaient déjà : `evaluateRiskState`
exécute 8 gates tout seul, `RiskStatusPanel` les affiche déjà un par un, et
`evaluateSignalRisk` refuse déjà sur le premier gate bloqué — « tant que
tout n'est pas vert, le Risk Engine refuse » était **déjà vrai**. Restaient
un gate manquant, un verdict agrégé et une page.

**Le gate manquant était un vrai trou** : jusqu'ici le Risk Engine
approuvait un ordre sans jamais vérifier qu'un agent d'exécution était
joignable — `CockpitHub` ne le découvrait qu'à l'envoi
(`AGENT_UNREACHABLE`), après approbation. `connectionGate` comble ça, en
gate d'entrée (pas un lockout de compte). Champ `agentConnected` **non
nullable** à dessein, contre la convention des voisins : la connexion est
toujours connue, il n'y a pas de « n/a » honnête à rapporter. Le rendre
requis a fait remonter ses 6 sites d'appel par le typage.

Deux items de la fiche d'origine retirés ou reformulés (« plan écrit » —
T04, mort ; « verrous armés » → « aucun lockout actif »), un reporté
(normes de spread par heure : n'existent que dans `analyze_spread.py`,
explicitement marqué throwaway Phase 0), un seuil non dupliqué (blackout
news gardé à 30 min, celui de la policy, plutôt que les 60 de la fiche —
deux chiffres pour une règle, c'est deux vérités).

**Limite énoncée dans l'UI, pas seulement dans la fiche** : le verdict ne
porte que sur ce qui passe par ce système ; un ordre saisi directement dans
MT5 n'est contraint par aucun de ces points. Les 6 trades des 2026-09-14/15
sont exactement ce cas — « Armé » ne doit pas laisser croire davantage.

**Déblocage méthodologique, qui vaut au-delà de T09.** Premier rendu
réellement vérifié à l'écran depuis T05 : un serveur de dev lancé en mode
`mock` sur un port séparé (`.env.local` de l'utilisateur laissé intact)
affiche les pages **sans backend ni agent MT5**. C'est exactement ce qui
bloquait depuis T06 (`useCockpit().account` reste null sans flux live, donc
squelette perpétuel). Les deux états de `/preflight` vus pour de vrai :
`Armé` (9 gates au vert, dont `Execution agent — connected`) puis, en
basculant temporairement le mock, `Pas armé` (pastille rouge, point
bloquant listé) — puis reverté. **T06 et T07, jamais vus, peuvent être
vérifiés de la même façon.**

Trouvaille d'environnement au passage, sans rapport avec le code : 404 sur
`/preflight` *et* `/journal` (route pourtant livrée et vue plus tôt) alors
que `/` répondait 200 — un `.next` périmé, laissé par des `npm run build`
de production intercalés entre des serveurs de dev. `rm -rf .next` répare.

---

## 2026-09-17 (suite — **T08 livré**, revue hebdomadaire ; **Vague 2 complète**)

Choisi par défaut sur « phase suivante » (dernier des quatre outils de
Vague 2 identifiés ; le second incident de lockout signalé juste avant est
resté sans réponse de l'utilisateur, noté comme toujours ouvert dans
`state.md` plutôt que relancé). Fiche écrite en corrigeant deux formulations
T04 de catalogue.md : « ticket pré-trade » en regard des pires trades →
lien vers la capture T05 ; « comparaison plan/exécution » → abandonnée,
pas remplacée (la donnée qu'elle comparait n'existe plus).

Quatre décisions validées (« valide les quatre, enchaîne sur les
incréments ») : sortie Markdown, pas une page cockpit ni un PDF ;
génération à la demande (aucune planification n'existe dans ce dépôt,
catalogue.md accepte explicitement « CLI ») ; pires trades par P&L le plus
négatif ; comparaison plan/exécution abandonnée.

Trois incréments, gates vertes (tsc, lint, vitest 206/206, `next build`) :
calcul pur (`tools/weekly-review/stats.ts`) ; rendu Markdown pur
(`render.ts`) ; script + `npm run weekly-review` + `weekly-reviews/`
ignoré par git (données personnelles générées, pas du code). Au passage :
`tools/mcp-server/backend-client.ts` déplacé vers
`tools/shared/backend-client.ts`, réutilisé à l'identique par T15 et T08 —
T15 revérifié après coup (même handshake MCP qu'à sa livraison, toujours
vert).

**Vérifié contre de vraies données, document généré relu.**
`TRADING_OS_ACCOUNT_ID=477029930 npm run weekly-review -- --from=2026-09-14 --to=2026-09-16`
contre le backend réel : 9 trades, P&L net +$25,27, 6 violations
`LOCKOUT_ACTIVE` — exactement la somme des deux incidents connus (5 + 1).
Fichier Markdown relu ligne par ligne : ventilation par symbole, taux de
conformité (33 %), 3 pires trades avec liens de capture, tout correct.

**Vague 2 est maintenant complète** : T06, T07, T15, T08 tous livrés. Son
critère de sortie (roadmap.md — taux de conformité affiché automatiquement
en haut du cockpit) est rempli par `ComplianceBadge` (T07). `state.md`
reconsolidé au passage (la section « En une phrase » avait accumulé le
détail de quatre livraisons consécutives — recentrée sur l'instantané,
l'historique reste dans ce journal et dans chaque fiche).

---

## 2026-09-17 (**T15 livré** — serveur MCP ; second incident de lockout découvert en testant)

Session redémarrée (Docker/backend retombés, rien perdu — le commit
`1299753` était déjà poussé). Choix explicite après reprise : T15 plutôt que
T08. Fiche écrite en cartographiant d'abord ce qui existe déjà : aucune
nouvelle donnée nécessaire, tout passe déjà par du REST
(`/api/journal/trades`, `/api/risk/lockouts`, `/api/candles`,
`/api/setup-proposals`, `/api/execution/divergence`) — la seule vraie
question était où vit la logique de conformité T07, puisqu'elle n'est
persistée nulle part (calculée côté navigateur, à la demande).

Quatre décisions validées (« valide les quatre, enchaîne sur les
incréments ») : Node/TS via `tsx` (déjà une dépendance,
`scripts/run-setup-detection.ts` en est le patron), jamais Python (réservé
à MT5, ADR 0010) ni un service C# séparé — pour pouvoir **importer**
`lib/compliance/` directement plutôt que la réécrire dans un troisième
langage ; toujours via l'API REST existante, jamais Postgres/MT5 en
direct ; le serveur expose des faits, jamais une métrique de performance
pré-calculée (même ligne qu'ADR 0011) ; taille hors politique hors
périmètre (balance courante absente du REST).

Quatre incréments, gates vertes (tsc, lint, vitest 206/206, `next build`) :
squelette + `get_trades`/`get_lockouts`/`get_candles` ;
`get_setup_proposals`/`get_execution_divergence` ; `get_compliance_violations`
(import direct de `lib/compliance/evaluate.ts`) ; `tools/mcp-server/README.md`
+ `npm run mcp`.

**Vérifié par un vrai handshake MCP**, pas seulement les gates : messages
JSON-RPC construits à la main (`initialize`, `tools/call`), backend et
TimescaleDB relancés après le redémarrage de session, les 6 outils appelés
contre le vrai compte (477029930) et leurs réponses inspectées.

**En testant `get_compliance_violations` sur toute la plage 2026-09-14/15
plutôt que sur un seul trade, 5 positions EURUSDm de plus ressortent
ouvertes pendant un lockout actif** — la gate « Daily loss guard » du
2026-09-14 (`lockout-mu1af4l7-8lbceb`, verrouillée 13:37:28, jamais
acquittée avant le lendemain 08:54:25) : 3225706315, 3225729956, 3225966706,
3226050174, 3226089957. Jamais documenté avant ce jour — le seul incident
connu jusqu'ici était le trade isolé du 2026-09-15. Vérifié à la main
contre les horodatages bruts avant d'être retenu comme un fait, pas une
suspicion : une position XAUUSDm ouverte une seconde avant le
déclenchement du lockout (3225577967) n'est, à raison, pas comptée —
signe que la détection ne sur-déclenche pas. Ni un bug de T15 ni de T07 :
un fait réel, resté invisible parce que personne n'avait encore posé cette
question précise sur toute la plage. `state.md` mis à jour en conséquence
(« Ce qui bloque » — l'ampleur du problème double, pas la conclusion :
Vague 1 était déjà ouverte).

---

## 2026-09-16 (suite — **T07 livré**, tracker d'erreurs et taux de conformité)

Choisi explicitement après T06 (question ouverte : T07/T15/T08, tous
débloqués par T06). Fiche écrite en vérifiant chaque violation de la
taxonomie réduite (déjà posée par une session antérieure après le retrait
de T04) une par une plutôt qu'en bloc :

- Lockout actif, fenêtre de session : détectables proprement, données déjà
  là (`risk_lockouts`, `DEFAULT_SESSION_WINDOWS`).
- Taille hors politique : détectable, mais **pas** avec
  `evaluateSignalRisk` (`lib/risk/sizing.ts`) — cette fonction code en dur
  le facteur XAUUSD (« 1.00 price move on 1.0 lot ≈ 100 USD ») et aurait
  donné un faux verdict sur la majorité des trades réels, tous
  EURUSD/GBPUSD. La bonne formule passe par `symbolMetadata`
  (`lib/market/symbols/registry.ts`, tick size/value).
- Stop déplacé après l'entrée : pas détectable du tout — rien ne trace les
  modifications de position (`execution.modify` existe dans le protocole
  wire, jamais câblé).

Trois décisions soumises et validées (« valide les trois, enchaîne sur les
incréments ») : deux violations ce tour (lockout, session) ; taille
construite quand même avec la balance courante comme approximation de la
balance au moment du trade (pas de suivi historique de `account.snapshot`,
séparable plus tard si besoin) ; stop déplacé reporté, hors périmètre.

Quatre incréments, gates vertes à chaque étape (tsc, lint, `dotnet build`
0 warning, `dotnet test` 34, vitest 206 — 22 nouveaux, `next build`) :

1. `lib/compliance/violations.ts` — trois détecteurs purs, testés contre le
   **vrai** lockout kill-switch du 2026-09-15 (`lockout-mu2h6tvb-8qosw0`,
   requêté en base pour construire le fixture) : le trade EURUSDm de
   09:36:00 ressort bien en violation.
2. `lib/compliance/evaluate.ts` + `GET /api/risk/lockouts`
   (`RiskLockoutHistoryRepository`, nouveau — `RiskTodayRepository` ne
   couvre que « maintenant ») + colonne Violations sur `/journal`. Bug
   trouvé en écrivant l'intégration : `closed_trades.symbol` est le nom
   broker (`EURUSDm`), pas le canonique qu'attend `symbolMetadata` — le
   type `ComplianceTradeInput.symbol` est `SymbolCode | null`, et seul le
   contrôle de taille se désactive sur un symbole non résolu, jamais
   lockout/session avec lui.
3. `ComplianceBadge` dans `TopCommandBar` — fenêtre glissante de 7 jours,
   indépendante du filtre de `/journal`, même détecteurs.
4. Taille hors politique : déjà branchée depuis l'incrément 2 (conçue avec
   dès le départ) — rien à ajouter, seulement vérifié.

**Vérifié contre de vraies données.** `GET /api/risk/lockouts` appelé
directement contre la base réelle : retrouve le lockout kill-switch, et au
passage les 4 lignes « Daily loss guard » dupliquées à 73 ms d'intervalle du
2026-09-14 (artefact historique de l'ancien bug de course, corrigé le
2026-09-15 — sans conséquence ici). `ComplianceBadge` chargé dans le
navigateur intégré : rendu correct de son état « Conformité — » (aucun
compte connecté), aucune erreur console nouvelle. Même limite que T06 :
jamais vu rendu avec de vraies données à l'écran.

---

## 2026-09-16 (suite — **T06 livré**, journal auto-alimenté)

Choisi explicitement par l'utilisateur (« phase suivante » posée en question
ouverte après EA-06 : Vague 2/T06 préféré à EA-07 ou à la clôture de
Vague 1). Fiche écrite, trois décisions soumises et validées (« valide les
trois, enchaîne sur les incréments ») :

1. P&L réalisé par trade + calendrier P&L : oui, ce sont des faits sur des
   trades déjà pris. Expectancy/profit factor/taux de réussite/courbe
   d'équité : non dans ce tour — exactement le vocabulaire qu'[ADR 0011](../adr/0011-banc-de-replay.md)
   bannit pour le banc de replay, et ce que le charter écarte déjà comme KPI.
2. Aucune nouvelle table — vue de lecture pure sur `closed_trades`/
   `position_opens`/`trade_captures`/`setup_proposals` : ce que backlog.md
   décrivait comme « nouveau modèle de données à construire » existait déjà,
   éclaté sur quatre tables.
3. Lien Capture uniquement quand une ligne `trade_captures` existe —
   jamais un lien mort (deux trades du 2026-09-14 ont perdu leur capture de
   sortie pour de bon, voir le journal T05).

Quatre incréments, gates vertes à chaque étape (tsc, lint, `dotnet build`
0 warning, `dotnet test` 34, vitest 184, `next build`) :

1. `JournalRepository.GetTradesAsync` + `GET /api/journal/trades` —
   `LEFT JOIN` partout, pas l'`INNER JOIN` du précédent le plus proche
   (`SetupProposalRepository.GetClosedTradesAsync`) : un trade reste visible
   même sans `position_opens` ou sans capture.
2. `/journal` : table filtrable (dates, symbole côté client), lien Capture
   conditionnel.
3. Calendrier + ventilations (symbole, session, heure d'entrée, jour de la
   semaine), agrégées côté TypeScript depuis la même liste — aucun nouvel
   endpoint par vue.
4. Enrichissement EA-02 — trouvaille en cours de route : une fonction pure
   de rapprochement existait déjà, `lib/setup/reconciliation.ts::reconcile`
   (tolérance 5 min), déjà utilisée par `/setups`. Réutilisée telle quelle
   après avoir commencé à en écrire une seconde à 30 min — jetée avant
   d'aller plus loin.

**Vérifié contre de vraies données, au-delà des gates.** TimescaleDB
redémarrée (arrêtée depuis 6 h), backend relancé, `GET /api/journal/trades`
appelé directement contre les trades réels du 2026-09-14/15 (accountId
477029930) : jointures correctes, `entryPrice`/`stopLoss` bien `null` sur le
seul trade sans capture, et — trouvaille en vérifiant — **tous les autres
trades réels ont `stopLoss: 0`** (jamais posé pendant cette période
OBSERVE), donc la colonne R multiple est vide sur les données actuelles :
honnête, pas une régression. `GET /api/setup-proposals` ne renvoie que des
`blocked` (cohérent avec le taux d'accord EA-02 toujours à 0/595) : rien à
accrocher pour l'incrément 4 aujourd'hui, vérifié comme vide plutôt que
supposé.

**Non vérifié : le rendu dans un navigateur.** `/journal` chargé dans le
navigateur intégré — aucune erreur console, l'état de chargement s'affiche
correctement — mais aucun agent MT5 n'est connecté à ce backend fraîchement
relancé, donc `useCockpit().account` reste `null` indéfiniment (même
comportement que toute autre page du cockpit sans connexion live). Table,
calendrier et ventilations jamais vus rendus à l'écran avec des données
réelles.

---

## 2026-09-16 (**EA-06 livré** — résolution `UNKNOWN`, positions externes, surface cockpit)

Fiche écrite et deux décisions soumises la veille (« lance EA-06
maintenant ») ; validées telles que proposées ce jour (« valide les deux,
enchaîne sur les incréments ») : comportement par défaut `WARN` sur une
position externe (l'exposition est déjà comptée sans distinction via
`PositionsTotal()`, ce qui manque est l'attribution, pas une barrière de
plus), et logique de réconciliation dans l'agent MQL5 (seul endroit avec un
accès direct à `HistoryDealsGet`/`PositionsGet`, même raisonnement que
l'observer Python pour `scan_missed_round_trips`).

Quatre incréments, gates vertes à chaque étape :

1. **Wire** — `Mt5ReconciledMessage`/`Mt5PositionScannedMessage` dans
   `mt5-wire.ts` + miroirs C#. Un message par position, jamais un tableau
   (`JsonLite.mqh` ne lit que du plat).
2. **Résolution `UNKNOWN`** — `CommandStore.mqh` gagne
   `CommandStoreFindUnknown` (énumération, n'existait pas). L'agent cherche
   par `InpMagicNumber` + `"TradingOS "+commandId` dans le commentaire du
   deal/ordre, lit toujours `DEAL_POSITION_ID`, jamais un ticket — le piège
   du 2026-09-05 revérifié à la main. Déclenché sur le heartbeat et sur
   toute connexion. Écart assumé par rapport au brouillon de la fiche :
   `not_found` n'abandonne jamais (pas de plafond à 3 tentatives, pas de
   `RECONCILIATION_PENDING`) — détail dans le journal de la fiche.
3. **Positions externes** — `ScanOpenPositions`, `isExternal` sur magic
   number seul, `POSITION_IDENTIFIER` jamais un ticket. Corrigé au passage
   un commentaire d'EA-05 qui annonçait à tort qu'EA-06 exclurait les
   positions externes du compte `PositionsTotal()` — c'est l'inverse de la
   décision validée ; le compte n'a pas bougé.
4. **Persistance + cockpit** — `command_reconciliations`/`position_scans`
   (upsert, pas d'accumulation — `envelopes` porte déjà l'historique
   complet) ; `GET /api/execution/divergence` ; `/positions` sort de son
   placeholder (il réservait déjà ce texte à « reconciliation state »).
   Nommé « divergence », pas « réconciliation », pour ne pas percuter le
   sens qu'EA-02 donne déjà à ce mot (`SetupProposalRepository`).

Gates : MetaEditor 0/0 à chaque incrément MQL5, tsc, lint, `dotnet build`
(0 warning), `dotnet test` (34), vitest (184), `next build`.

**Deux limites assumées, pas cachées** (détail : journal de la fiche EA-06) :
la propagation du commentaire de commande jusqu'au deal MT5 est une
hypothèse jamais vérifiée en réel — `OrderSend` n'a encore jamais tourné ;
et le scénario « mort de l'agent entre `OrderSend` et l'accusé » n'a été
vérifié que par lecture du code (même méthode que l'incrément 6 d'EA-05),
jamais par un test exécuté — aucun harnais MQL5 n'existe dans ce dépôt.

Seul l'incrément 3 produit du trafic réel dès aujourd'hui (`PositionsTotal()`
ne dépend pas du mode) ; l'incrément 2 reste sans trafic tant qu'`OrderSend`
est inatteignable. `OrderSend` lui-même : vérifié inchangé après les 4
incréments (un seul site d'appel, `g_mode` toujours `const MODE_OBSERVE`).
`state.md` : plus de « prochaine action » construite — le projet passe en
observation jusqu'à ce que les préconditions d'EA-07 se remplissent par de
vrais trades.

---

## 2026-09-15 (suite — rendu T05 réparé, course de lockout corrigée, **EA-05 incrément 6 livré**)

**Rendu des captures, réparé et vérifié à l'écran.** Deux défauts, pas un.
(1) Le viewer demandait le timeframe déclaré par la capture — « M15 », hérité
de l'observer XAUUSD — pour un symbole qui n'a que du M1 en base. Corrigé
dans `app/(cockpit)/journal/[brokerPositionId]/page.tsx` : si le store n'a
rien au timeframe déclaré, il le rebâtit depuis le M1 avec `aggregateCandles`
(la fonction pure et testée d'EA-02). Le repli vit côté TypeScript et pas
dans le `/api/candles` en C# parce que l'ADR 0004 interdit de réimplémenter
le moteur d'analyse dans un autre langage. (2) Une fois les bougies là, elles
restaient invisibles : les marqueurs `SL 0` / `TP 0` — MT5 écrit 0 pour « pas
de stop posé », pas « stop à zéro » — tiraient `computePriceScale` de 0 à
1,1534 et écrasaient 24 bougies en une bande d'un pixel. `buildMarkers`
n'émet plus de ligne pour un niveau absent : une ligne absente se lit
correctement comme « aucun stop ». Vérifié sur la position 3230177984 :
24 bougies M15 agrégées depuis 361 M1, entrée, sortie, overlay order-block.
Premier rendu T05 jamais validé visuellement sur EURUSD.

**Course sur le registre de lockout, corrigée.** Les 4 lignes « Daily loss
guard » à 73 ms d'intervalle du 2026-09-14 : `detectNewLockout` est
correctement edge-triggered sur son entrée, mais l'appelant lui passait un
`activeLockout` périmé — le store n'apprend l'existence du lockout qu'au
retour de l'écho du hub, et les ticks continuent de déclencher des recalculs
pendant ce temps. Ajout d'un `lockoutPublishPending` dans
`signalr-client.ts`, remis à false dès que l'écho atterrit, donc il ne peut
jamais masquer un verrou réellement nouveau. Logique pure inchangée.

**EA-05 incrément 6 — livré, sur accord explicite et séparé.** L'utilisateur
l'a demandé nommément après que j'aie refusé de l'inclure dans une demande
générale de clôture la veille ; c'est le feu vert que la fiche attendait.

Le dépôt contient désormais **un** `OrderSend`, et un seul. Vérifié en lisant
le code, comme la fiche l'impose, pas en me croyant : `grep` sur tout le
dépôt → un seul site d'appel ; il est dans `ExecuteOrder` dont la première
instruction sort si le mode n'est pas `CONFIRM` ; `ExecuteOrder` n'a qu'un
appelant, lui-même derrière un test de mode ; et `g_mode` est déclaré une
fois en `const … = MODE_OBSERVE` et **jamais affecté nulle part**. Le chemin
est donc prouvablement mort dans ce build — écrire la voie et pouvoir
l'emprunter sont deux accords distincts, et le second (EA-07) n'est pas
demandé ni rempli.

Idempotence traitée à l'endroit qui compte : `UNKNOWN` écrit sur disque
**avant** l'appel broker, résultat réel réécrit après — un agent qui meurt
au milieu laisse `UNKNOWN`, et le rejeu retourne `DUPLICATE` sans jamais
renvoyer d'ordre. Un refus broker est un résultat définitif (`FAILED`), pas
une ambiguïté. Trouvé au passage : `tp` n'était parsé nulle part dans
`HandleOrderCommand` alors que le wire l'envoie — ajouté.

Corrections exigées par l'ADR 0010 faites dans la foulée : `README.md` et
`.claude/CLAUDE.md` ne prétendent plus qu'aucun appel de trade n'existe — ils
décrivent la barrière, et CLAUDE.md gagne une consigne explicite de ne pas
l'élargir sans accord séparé. `charter.md` n'a pas eu à bouger : son principe
6 (« aucun ordre n'est envoyé sans qu'un humain l'ait déclenché ») reste vrai.

Gates : `MetaEditor64.exe /compile` → **0 errors, 0 warnings** ; lint, tsc,
184 tests TS, `npm run build`, `py_compile`, `dotnet build` (0 warning),
`dotnet test` (34). Prochaine action passée à EA-06 dans `state.md`.

---

## 2026-09-15 (kill switch réel, correctif T05 confirmé, gap de rendu trouvé — Vague 1 toujours ouverte)

Reprise après redémarrage complet de session (docker/backend/observer/worker
tous tombés avec la session précédente) — toute la chaîne relancée et
revérifiée avant tout diagnostic, pas supposée repartie seule.

**Reset de minuit** : confirmé que le mécanisme est bien côté client, comme
prévu la veille. `dayAnchorStartsAtUtc` avait basculé côté serveur
(2026-09-15T00:00:00Z), mais le lockout *Daily loss guard* est resté marqué
actif jusqu'à la reconnexion du cockpit — personne n'était là au moment de
la bascule. Levé automatiquement (`next-day-reset`) à la reconnexion.

**Kill switch testé pour de vrai par l'utilisateur.** Cycle complet tracé en
base : verrouillage 09:34:44 UTC (`risk_lockouts`, raison « Kill switch
manuel ») → acquittement 09:37:15 (`kill_switch_acks`) → levée 09:37:18
(`cleared_by = kill-switch-ack`, seul chemin qui existe dans le code pour ce
type de lockout). Ferme la case correspondante de la checklist T02a/T02b —
la seule qui ne dépendait que de l'utilisateur.

**Trouvé en vérifiant la clôture de Vague 1** : une position EURUSDm a été
ouverte à 09:36:00 UTC — **pendant** la fenêtre du lockout kill-switch
(09:34:44 → 09:37:18), fermée 60 s plus tard à 09:37:00, avant même
l'acquittement. C'est exactement la situation que le critère de sortie
reformulé la veille interdit. Constat neutre, pas une remontrance : la vague
reste ouverte, et c'est le critère qui fonctionne, pas un échec à cacher.

**Correctif T05 (course entrée/sortie) confirmé en conditions réelles.** Le
même trade (60 s, plus rapide que les deux qui avaient échoué le
2026-09-14) a ses deux captures — entrée et sortie — vérifiées via l'API.
Le correctif tient en production, pas seulement aux gates.

**Trouvé en vérifiant le rendu, jamais fait avant** : `/journal/3230177984`
affiche « No candles in the captured window » sur les deux captures. Cause
identifiée : `candles` ne porte que du M1 pour EURUSDm/GBPUSDm (pipeline
EA-02) et que du M15 pour XAUUSDm (seul symbole que diffuse
`mt5_observer.py`). Le rendu de capture demande du M15 dans la fenêtre —
absent pour tout symbole hors XAUUSD, donc pour tout le périmètre réel de
S01 (EURUSD/GBPUSD). Les faits sont bien écrits ; seul le rendu échoue.
Non corrigé — décision de conception à prendre (agréger le M1 à la volée
côté rendu, ou persister le M15 depuis le worker EA-02), pas un correctif
d'une ligne. Détail dans le journal de `T05-captures-auto.md`.

**Précision trouvée sur la barrière EA-07** : T02a (kill switch, daily loss
guard) a tourné en réel plusieurs fois. **T02b — la pause temporisée de
30 min sur deux pertes consécutives — n'a elle jamais été déclenchée** :
un seul trade perdant est survenu à ce jour, jamais deux d'affilée
(`risk_lockouts` : zéro ligne avec `until` renseigné). La barrière d'EA-07
n'est donc que partiellement remplie, pas entièrement comme on aurait pu le
lire trop vite dans le state.md d'avant cette entrée.

**EA-02, état chiffré** : 595 évaluations à ce jour, **zéro** `proposed`.
Toutes bloquées avant la séquence S01 elle-même (fenêtre horaire, lockout,
ou biais H4/D1 non aligné). Le taux d'accord reste à l'état de pipeline
fonctionnel, pas de mesure — sans changement de fond depuis la veille.

**Explicitement pas touché, sur demande de « clôturer toutes les phases
ouvertes »** : EA-05 incrément 6 (`OrderSend`). Aucune formulation de
demande de clôture globale ne vaut accord explicite séparé pour celui-ci —
c'est la règle elle-même (ADR 0010, fiche EA-05) et elle ne se déduit pas.
Toujours pas donné.

`state.md` mis à jour en conséquence (bloque désormais sur trois points
précis plutôt qu'un vague « rien n'est vérifié ») ; `context/product/tools/T05-captures-auto.md`
complété (correctif confirmé + gap de rendu trouvé) ; `03_Suivi_Projet/Suivi.md`
resynchronisé dans la foulée.

---

## 2026-09-14 (suite — correctif calendrier EA-02, recadrage post-T01/T04)

Quatre tâches enchaînées après « à part attacher l'EA, que peut-on faire
pour avancer maintenant ».

**1. Correctif fail-closed du gate calendrier, worker EA-02.** Trouvé en
vérifiant ce qui bloquerait réellement `run-setup-detection.ts` une fois le
lockout levé : `upcomingReleases(client)` faisait un `SELECT` brut sur
`news_releases` et renvoyait `[]` si la table était vide — jamais `null`.
`isNewsBlackout(now, [], ...)` avec un tableau vide renvoie `false` (pas de
blackout). Résultat : la précondition calendrier **ne bloquait jamais rien**
dans ce worker, contrairement au vrai gate T03 côté backend .NET
(`NewsCalendarRepository.GetUpcomingOrNullAsync`, qui distingue correctement
« jamais synchronisé » de « synchronisé, rien à venir » via
`SELECT EXISTS(...)`). Corrigé en miroir exact de ce mécanisme :
`upcomingReleases` renvoie maintenant `null` si la table est vide, et
l'appelant bloque explicitement (`precondition_calendar`,
« FRED calendar never synced — fail-closed ») avant même d'appeler
`isNewsBlackout`. Pas de test dédié (le script fait de l'I/O Postgres directe,
même statut que le reste des composants socket/DB du dépôt). Effet non
observable en direct cette session : à l'heure du correctif (16h UTC), la
précondition de fenêtre horaire bloque déjà avant d'atteindre le calendrier —
se vérifiera à la prochaine fenêtre Londres ou NY AM.

**2. Recadrage T06/T07 post-retrait de T04.** La fiche d'origine de T06
dépendait explicitement du contexte du ticket T04 (setup déclaré, biais,
confiance, invalidation — capturés avant que le résultat ne biaise le
souvenir). Sans T04, ce contexte n'existe plus : T06 redevient un journal des
faits d'exécution (base + captures T05 + `setup_proposals` d'EA-02 en
approximation machine, jamais l'intention humaine), pas des intentions.
Conséquence en cascade sur T07 : sa taxonomie fermée comptait *« trade hors
plan »* et *« absence de ticket »* — toutes deux supposent un plan déclaré.
Redéfini vers ce qui reste mesurable sans déclaration : stop déplacé, taille
hors politique, trade pendant lockout, trade hors fenêtre. Écrit dans
`context/product/backlog.md` et `context/project/roadmap.md`.

**3. Critère de sortie de Vague 1 reformulé.** L'original (« dimensionner,
armer et journaliser via le cockpit ») n'a plus de sens sans T01/T04. Nouveau
critère, sur ce qui reste (T02/T03/T05, une couche passive) pendant une
séance réelle : kill switch déclenché et acquitté pour de vrai, capture
entrée+sortie sur chaque trade sans exception, aucune règle de risque active
contournée en tradant directement dans MT5. Décision prise par moi, à
l'instruction explicite de l'utilisateur (« enchaîne jusqu'à la fin ») —
signalée comme telle, pas illustrée comme si elle allait de soi. Noté
explicitement : la séance du jour même ne remplit pas ce critère (deux trades
EURUSD pendant un lockout actif), donc ne clôt pas la vague — le critère
fonctionne, il ne s'auto-valide pas complaisamment.

**4. `roadmap.md` nettoyé** : lignes T01/T04 marquées retirées, table Vague 2
mise à jour, `03_Suivi_Projet/Suivi.md` corrigé sur son unique mention de T04
(reste de la staleness de ce fichier hors périmètre — il datait du
2026-09-11, avant toute la séance EA-05 ; son propre en-tête dit que le dépôt
fait foi en cas de divergence).

Gates vertes (tsc, lint, 184 tests TS — inchangé, aucune logique pure
touchée). Worker EA-02 relancé sur le code à jour.

---

## 2026-09-14 (suite — retrait du pipeline Signal → RiskDecision → Command factice)

Trouvé en répondant à « à quoi sert l'interface Signals » : `signalr-client.ts`
(le client **réel**, pas mock) démarrait sans condition, à chaque connexion,
une boucle Phase 09 vieille d'avant le pivot — toutes les 30s, elle fabriquait
un faux `StrategySignal` à partir du **vrai** contexte de marché et du **vrai**
état de compte, le faisait juger par le **vrai** Risk Engine, et — si approuvé
— soumettait une **vraie** `PlaceOrderCommand` via `connection.invoke("SubmitCommand", ...)`,
le même chemin que l'agent EA-05 réel. Vérifié en base avant toute suppression :
309 lignes dans `strategy_signals`/`risk_decisions`, 0 dans `execution_commands`
— aucune n'avait encore atteint la soumission, mais rien ne l'empêchait
structurellement. Aucun risque financier dans tous les cas (EA-05 est
`OBSERVE` figé, pas d'`OrderSend`), mais de quoi polluer une vraie séance de
vérification EA-05 avec des rapports `SIMULATED` fantômes.

**Erreur évitée en creusant avant de couper** : la fiche EA-03 documente
`lib/execution/command-builder.ts::buildPlaceOrderCommand` comme *« seule
porte d'entrée d'une commande, dérivée d'une RiskDecision approuvée »* — ce
n'est pas un reliquat de la boucle factice, c'est le protocole réel qu'EA-05
consomme en aval. Conservés intacts : `command-builder.ts` (+ test),
`lib/domain/execution.ts`, `lib/domain/strategy.ts` (type dont
`buildPlaceOrderCommand` dépend), `lib/contracts/commands.ts`,
`CockpitHub.SubmitCommand`, et tout l'audit `CommandRow`/`AckRow`/`ReportRow`
(`execution_commands`, `command_acks`, `execution_reports` — ce dernier sert
la télémétrie EA-05 réelle, `execution.order.simulated` alimente les deux).

Retiré, précisément : la boucle elle-même (`startSignalLoop`/`runDecisionLoop`
+ `submitCommand`/`onAckTimeout`/`pendingAcks`, glue client-side propre à son
rythme de fake-submit, pas documentée comme protocole par EA-03) des deux
clients (réel et mock — sans UI pour l'afficher, le générateur mock devenait
lui aussi sans objet) ; `StrategySignal`/`RiskDecisionView`/`ExecutionCommandView`
(lecture-modèle dashboard, `signalId`-shaped, distincts du `StrategySignal`
domaine que `command-builder.ts` garde) ; les pages/composants `/signals`,
`signal-queue.tsx` (+ son point de montage sur Command Center) ; `SignalRow`/
`DecisionRow` et leurs tables `strategy_signals`/`risk_decisions` (`DROP
TABLE`-ées en local) ; les entrées `strategy.signal.created`/`risk.decision.made`
de la liste blanche `CockpitHub.PublishableTypes` et de `EventType`. Trouvé et
nettoyé au passage : `journal.ticket.created` traînait encore dans `envelope.ts`
depuis le retrait de T04 — oublié la première fois.

Gates vertes (lint, tsc, 184 tests TS — 202 au départ de la séance, T01/T04 et
ceci expliquent la baisse —, build, `dotnet build`, `dotnet test` 34).
Backend et cockpit relancés sur le code à jour.

---

## 2026-09-14 (retrait T01/T04, correctif T05, séance réelle EA-02)

Séance avec trading réel en parallèle (compte démo 477029930), pipeline
EA-02 tournant en continu. Trois choses faites, dans l'ordre où elles sont
arrivées :

**Correctif T05** — `TradeCaptureRepository.RecordExitAsync` no-opait
silencieusement sur deux trades EURUSDm réels (47 s et 2 min 13 de durée de
vie), alors que `closed_trades` les avait bien. Cause : `RecordEntryAsync`
et `RecordExitAsync` sont dispatchées fire-and-forget depuis
`GatewayBridgeService`, chacune sur sa propre connexion, sans garantie
d'ordre — sur un aller-retour assez rapide, l'exit peut chercher la ligne
'entry' avant que son insert ait committé. Corrigé par une relecture bornée
(5 tentatives, 200 ms d'écart) dans `FindEntryWithRetryAsync` — le cas
« aucune entrée n'existera jamais » (position antérieure au backend, ex. la
position backfillée le même jour) continue de no-oper exactement comme
avant, une fois le budget de tentatives épuisé. Gates vertes. Pas de test
dédié ajouté — même précédent que le reste des classes socket/DB de ce
fichier, vérifiées en intégration.

**Retrait T01 + T04** — décision explicite de l'utilisateur, pas la mienne :
panneau de sizing et ticket pré-trade supprimés du cockpit, ainsi que toute
la chaîne qui les portait (`lib/domain/ticket.ts`, le chemin
`journal.ticket.created` de bout en bout côté TS et C#, la table
`pretrade_tickets`). Détail complet dans le journal des fiches T01 et T04.
Rien d'autre n'en dépendait — vérifié par grep avant de couper, pas supposé.
Gates vertes après coup (lint, tsc, 193 tests TS, build, `dotnet build`/`test`
36). Conséquence non résolue dans cette entrée : le critère de sortie de la
Vague 1 (« séance 100% cockpit ») perd deux de ses trois outils — à
retrancher ou reformuler la prochaine fois que la clôture de vague est
rediscutée.

**Trading réel pendant la séance** — 5 puis plusieurs trades supplémentaires
pris directement dans MT5 (XAUUSDm et EURUSDm), aucun via le cockpit. Un
trade (position 3225412263, TP-gagnant) manqué par l'observer parce qu'il a
tourné entièrement avant que `mt5_observer.py` soit relancé en session
précédente — backfillé dans `closed_trades`/`position_opens` à partir de
`mt5.history_deals_get()`, valeurs identiques à ce que l'observer aurait
écrit (`sum_realized_pnl`/`weighted_exit_price` recalculés à la main). Un
lockout *Daily loss guard* s'est déclenché en réel (13:37:28) sur la perte
flottante d'une position XAUUSDm — confirmé qu'il n'existe aucun clear
manuel pour ce type de lockout (`acknowledgeLockout` est câblé en dur sur
`kill-switch-ack`), seulement `shouldAutoClearForNewDay` au prochain
rollover UTC, et seulement si le cockpit est ouvert à ce moment pour
l'évaluer. Aucun des trades du jour n'avait de stop-loss — le critère « R
cohérent » de la checklist T02a/T02b reste donc non vérifiable, pas par
manque de code mais par absence de stop sur les trades réels.

---

## 2026-09-12 (EA-05 — incréments 2–5 livrés, en attente avant l'exécution)

Agent MQL5. Cartographie avant code a trouvé un trou structurel que le
prompt de lancement ne nommait pas : aucun point d'écoute Gateway n'existait
pour un agent entrant (`Mt5ObserverClient` ne fait que dialer *vers*
l'observer Python). Trouvé aussi un conflit documentaire :
`context/realtime/mt5_agent_realtime_lifecycle.md` décrit une architecture
sidecar pré-pivot, obsolète, contredisant `mt5_wire_protocol.md`. Deux
décisions validées avec l'utilisateur : TCP brut (pas WSS) entre l'agent et
le Gateway, et le nouveau point d'écoute dans le périmètre de cette fiche.

Livré : `Mt5AgentServer.cs` (nouveau, jamais fusionné avec l'observer),
`CockpitHub`/`GatewayBridgeService`/`Program.cs` branchés,
`tools/mt5-execution-agent/TradingOsAgent.mq5` + deux includes (JSON plat
maison, persistance `commandId → résultat` sur disque), toutes les
barrières locales de `safety.md` sauf l'exécution elle-même. **Aucun
`OrderSend` dans le fichier.** Correction en route : `Mt5ExecutionMode`
portait encore `"live"` (vocabulaire pré-ADR 0010) — renommé `"confirm"`,
renommage pur vérifié sans effet de bord.

Nouvelle gate ajoutée : compilation MQL5 headless via `MetaEditor64.exe`
(trouvé installé localement), 0 erreur sur le premier essai.

Ouvert : incréments 2–5 vérifiés seulement par compilation au moment
d'écrire ce qui précède. **Mise à jour même session** — l'utilisateur a
testé les incréments 2 à 5 contre un vrai terminal, tout est vert (procédure
du README de l'outil suivie). L'incrément 6 (exécution) reste soumis à un
accord explicite séparé, distinct de cette vérification, conformément à
l'ADR 0010 — pas encore donné.

---

## 2026-09-12 (EA-04 — livré)

Profils de compte, modèle de coût, registre de symboles. Cartographie avant
code : `TradingAccount`/`AccountKind` (`lib/domain/account.ts`) existaient
déjà mais n'étaient utilisés nulle part ; `RiskProfile` demandé par le prompt
de lancement est le même concept que `RiskPolicy` existant. La porte de coût
d'EA-01 attendait déjà `costThreshold`/`commission` en paramètres — seul
`scripts/run-setup-detection.ts` les codait en dur.

Trois décisions validées avec l'utilisateur avant code : réutiliser
`AccountKind` plutôt qu'un second axe `AccountType`, `XAUUSDm` comme symbole
XAUUSD canonique (`XAUUSD247m` documenté à part), et une structure FTMO avec
placeholders `TODO(FTMO-rules)` documentés plutôt que des chiffres devinés —
le compte FTMO n'existe pas encore.

Livré : `lib/market/symbols/registry.ts` (canonique↔broker, réutilise
`SymbolMetadata`), `lib/accounts/{types,cost-model,ftmo,real,registry}.ts`,
`defaultRiskPolicy` étendu avec un paramètre `registry` optionnel (signature
compatible, les cinq appelants réels dont T01 sont inchangés puisque le
registre réel est vide), et le câblage réel dans
`scripts/run-setup-detection.ts`. T01 vérifié inchangé — cette fiche rend la
*policy* multi-compte, pas le *sizing* multi-symbole (hors périmètre,
assumé).

Ouvert : `ACCOUNT_PROFILES` reste vide tant qu'un compte FTMO ou réel n'est
pas confirmé ; les valeurs FTMO/real restent des placeholders à renseigner
depuis la source officielle avant d'enregistrer un compte.

---

## 2026-09-12 (EA-03 — livré)

Protocole d'exécution et machine à états, sans MQL5 ni réseau. Cartographie
avant code : le chemin `RiskDecision → Command → ACK → Report` existait déjà
au niveau wire, mais sans machine à états nommée, sans `UNKNOWN`, sans
`ACCOUNT_MISMATCH`, sans `protocolVersion` explicite sur la commande.

Décision d'architecture validée avec l'utilisateur : la machine à états (12
états, `transition()` pure) vit dans `lib/domain/execution-state.ts`, pas
dans `lib/contracts/execution/` — écart assumé au texte du prompt de
lancement, par cohérence avec l'ADR 0004. `lib/contracts/execution/` porte le
vocabulaire de rejet typé (`ACCOUNT_MISMATCH` en premier) et la règle
d'idempotence (`recordOrReplay`, testée : un rejeu ne ré-exécute jamais).
Trois documents `context/execution/{protocol,state-machine,safety}.md`
écrits. `CockpitHub.SubmitCommand` non branché — posé pour EA-05/EA-06.

Ouvert : le branchement réel (persistance de l'état par `commandId`,
vérification `ACCOUNT_MISMATCH` contre un agent réel, résolution
d'`UNKNOWN`) attend l'agent MQL5 (EA-05) et la réconciliation (EA-06).

---

## 2026-09-12 (EA-02 — livré côté code)

Écart trouvé avant tout code : la chaîne temps réel ne fournit ni le
multi-symbole ni le M1 nécessaires à S01 (un seul symbole, M15, en dur).
Architecture validée avec l'utilisateur : `tools/mt5-observer/export_m1_candles.py`
(nouveau, ne touche pas `mt5_observer.py`) + `scripts/run-setup-detection.ts`
(worker `npx tsx`, Postgres direct pour les pré-conditions T02a/T02b/T03).

Dix incréments livrés et vérifiés de bout en bout contre le terminal démo
réel : extension d'EA-01 (`evaluateSetup`), agrégation M1→H1/H4/D1,
killzones NY (DST-aware, valeurs ICT provisoires), export Python, table
`setup_proposals`, worker de détection, endpoint .NET + rapprochement,
panneau cockpit (`/setups`) — observé dans Chrome avec de vraies données.

Quatre défauts réels trouvés en testant (pas en relisant) : double comptage
de volume dans l'agrégation de bougies ; un bug de mapping Dapper
(`DateTimeOffset` dans un record lu, même classe de bug que celui déjà
documenté dans `/api/audit/recent` le 2026-07-12) ; `closed_trades` sans
heure d'ouverture (jointure `position_opens` ajoutée) ; un appariement de
rapprochement premier-arrivé-premier-servi au lieu du plus proche
globalement. Détail complet dans `EA-02-observe-taux-accord.md`.

Gates verts : lint, tsc, 165 tests TS, build, dotnet build/test (38,
inchangé). Non fait : le critère de réussite de S01 (taux d'accord sur un
échantillon de séances) — demande de faire tourner le worker plusieurs
séances réelles, pas du code qui manque.

---

## 2026-09-12 (EA-01 — livré)

`lib/setup/` : neuf modules purs (bias, dealing-range, liquidity, sweep,
displacement, poi, stop, gates, proposal) détectant la séquence S01 sur des
bougies, sans réseau ni exécution. `SetupProposal` (nouveau, distinct de
`StrategySignal`) dans `lib/domain/setup.ts`. 36 tests dédiés, 143 au total
dans le dépôt, quatre gates vertes (lint, tsc, test, build). `lib/analysis/`
et `lib/risk/` non modifiés ; `lib/strategy/` n'existe pas.

Défaut trouvé et corrigé en construisant : calculer le pool de liquidité sur
des bougies qui contiennent déjà la bougie du sweep se contredit tout seul
(`detectLiquidity` marque le niveau « balayé » avant que `detectSweep` ait pu
tester la réintégration). Corrigé en séparant l'entrée en `contextCandles` /
`reactionCandles`. Détail complet et cinq autres décisions dans la fiche
`EA-01-detection-s01.md`.

Prochaine étape : EA-02 (mode OBSERVE + taux d'accord machine/humain) —
voir `02_Plan_Projet/prompt-claude-code-vague-ea.md`.

---

## 2026-09-12 (Phase 0 — préalables et mesure)

Aucun code de production, conformément au bloc Phase 0 de
`02_Plan_Projet/prompt-claude-code-vague-ea.md`.

Écrits : `tools/mt5-observer/log_spread.py` (échantillonnage jetable du
spread EURUSD/GBPUSD toutes les 5 s, JSONL local, ne touche pas à
`mt5_observer.py`), `analyze_spread.py` (médiane/p90/p99/max par tranche de
15 min en heure de New York), `list_symbols.py` (résolution des suffixes
broker). Testés en syntaxe et sur un JSONL synthétique.

Bloqué : le terminal MT5 local est lancé mais pas connecté à un compte
(`mt5.initialize()` échoue avec `Authorization failed`) — aucun identifiant
n'est demandé ni stocké ici (charte). `context/domain/symbols-broker.md` est
créé avec la structure attendue et un statut « en attente » ; la connexion
manuelle puis `list_symbols.py` restent à faire pour le remplir, et
`log_spread.py` doit tourner au moins cinq séances avant de calibrer le
seuil de `c`.

Tags d'archive : confirmé via `git ls-remote --tags origin` que
`archive/pre-pivot-2026-09-04` et `archive/pivot-commits-2026-09-04`
n'existaient que localement. Poussés sur `origin` après confirmation.

---

## 2026-09-11 (suite — cadrage EA)

Aucun code. Interview de cadrage sur une proposition d'évolution arrivée de
l'extérieur (`01_Recherche/EA_implementation.md`) : ajouter un agent d'exécution
MT5 et deux profils de compte séparés, FTMO et réel.

Décisions prises : l'EA passe en priorité **devant** la clôture de la Vague 1,
qui attend ; construction jusqu'au mode CONFIRM seulement, AUTO explicitement
exclu ; v1 sur EURUSD/GBPUSD ; stratégie unique synthétisée depuis trois systèmes
réellement tradés (SCALP, Liquidity Trap, FULL 1:20RR), régime de sortie hybride ;
banc de replay autorisé en dépôt séparé, sans aucune métrique de performance.

Écrit : **ADR 0009** (dette de T05, en attente depuis le 05/09), **ADR 0010**
(le Trading OS exécute, l'EA est un agent), **ADR 0011** (banc de replay ≠
backtester), **fiche S01** (stratégie « Sweep aligné »).

Ouvert : les vérifications listées en fin de S01 — le spread réel contre un SL de
3 à 7 pips en tête, parce qu'il peut invalider le régime de sortie — puis les
fiches EA-01 à EA-06.

---

## 2026-09-11 (suivi)

Aucun code. Six jours sans session depuis le 2026-09-05 : la clôture de la
Vague 1 n'a pas été faite. Mise à jour de `state.md` — « Ce qui bloque »
nomme désormais le seul point ouvert, la validation contre un vrai terminal
MT5 — et remplissage de `03_Suivi_Projet/Suivi.md`, vide depuis la création
du dossier.
Ouvert : ADR 0009 (faits capturés / rendu à la demande), puis la séance
réelle de bout en bout qui clôt la vague.

---

## 2026-09-05 (revue T05)

Deux défauts trouvés en revue sur `tools/mt5-observer/mt5_observer.py`
(T05, livré dans la session précédente), corrigés avant tout usage réel —
détail complet dans `context/product/tools/T05-captures-auto.md` :

1. **Mauvais identifiant comme clé** — le diff et
   `history_deals_get(position=...)` utilisaient `p.ticket` au lieu de
   `p.identifier` (`POSITION_IDENTIFIER`, égal à `DEAL_POSITION_ID`). Les deux
   coïncident dans le cas courant (d'où le bug invisible) mais divergent sur
   des opérations de service côté broker — le jour où ça arrive sur une
   position vivante : fausse clôture, fausse ouverture, `tradesToday` faussé,
   capture d'entrée sur le mauvais trade, entrée parasite dans la série de
   pertes consécutives.
2. **Trade ouvert-et-fermé entre deux sondages invisible** — le sondage à
   2 s ne peut voir un aller-retour plus court : le ticket/identifiant
   n'entre jamais dans `_known_position_ids`, donc ne peut jamais en sortir
   côté diff. Exactement les scalps courts et les stops touchés
   immédiatement — les trades qui pèsent le plus sur les métriques de
   discipline.

Corrections : `identifier` partout où une position est clé ; nouvelle
fonction `scan_missed_round_trips` (balayage des deals de sortie récents à
chaque poll, reconstruit `opened`+`closed` pour tout `position_id` fermé
jamais vu ouvert — `stopLoss`/`takeProfit` à `0.0`, la convention MT5
elle-même pour « pas de stop », pas une valeur inventée, puisque les deals ne
portent pas ces champs). 7 tests ajoutés (17 au total côté observer),
`unittest.mock` stdlib, aucune nouvelle dépendance. `python -m py_compile`
et `python -m unittest` verts ; aucun changement côté TS/C#.

---

## 2026-09-05 (suite 3)

Outil : T05 (livré) — captures automatiques entrée/sortie. **La Vague 1 est
entièrement livrée** (T01–T05) ; reste la clôture de vague elle-même.

Décision d'architecture rediscutée en session et inversée par rapport à la
fiche initiale : la fiche proposait un rendu côté serveur .NET (SVG ou PNG).
L'utilisateur a signalé le défaut de raisonnement — porter `lib/analysis/` en
C# pour dessiner créerait une seconde source de vérité (contraire à l'ADR
0004), et le cockpit devra de toute façon savoir rendre un graphique pour
T06. Conception retenue : **le serveur capture des faits immuables et bornés
(fenêtre, prix), le cockpit rend l'image à la demande** avec
`analyzeMarketContext` — jamais une image pré-calculée. Candidat ADR identifié
pour la clôture de vague (le principe dépasse ce seul outil).

Deux trouvailles ont élargi le périmètre au-delà de la fiche :
- Le vrai événement de fill est `journal.position.opened`/`journal.trade_closed`
  (T02a/T02b), pas les rapports SIMULATED de la boucle de décision transitoire.
- `journal.position.opened` était détecté côté navigateur (T02a) — un trade
  manuel pris sans onglet cockpit ouvert ne déclenchait ni le comptage
  `tradesToday` ni, pour T05, la capture d'entrée. Migré côté Gateway (même
  schéma que la fermeture T02b : un seul diff `positions.snapshot` calcule
  ouvertures et fermetures, `seed_known_positions` évite tout événement
  fantôme au démarrage). Corrige un vrai bug T02a en le faisant.

Ajouts : `exitPrice` sur `journal.trade_closed`/`closed_trades` (moyenne
pondérée par volume, même risque de piège que T02b si on prenait un seul
deal) ; table `trade_captures` (écrite par une réplique dédiée hors pipeline
`PersistenceWriter` — l'écriture de la ligne 'exit' doit relire la ligne
'entry' d'abord, un envelope ne mappe pas vers deux tables) ; premier
endpoint de lecture par plage sur `candles` ; `lib/journal/chart-scale.ts`
(pur, testé) + `components/journal/trade-chart.tsx` (SVG) + viewer minimal
`/journal/[brokerPositionId]` (pas le journal complet — T06 reste le stub).

Gates tous verts : `npm run lint`, `npx tsc --noEmit`, `npm test` (107,
+6), `npm run build`, `dotnet build`, `dotnet test` (38, inchangé — glue DB
non testée en unitaire, même convention qu'ailleurs), `python -m unittest`
(10, +6). Non vérifié : la chaîne complète contre un terminal MT5 réel (pas
d'extension Chrome connectée, même limite qu'en T02/T03).

---

## 2026-09-05 (suite 2)

Outil : T03 (livré) — gate calendrier économique FRED. Vague 1 : reste T05.

Suivi `02_Plan_Projet/prompt-claude-code-vague-1.md`. Trois décisions
proposées avant code, validées par l'utilisateur :
- **Liste blanche à 5, sans ISM** — vérifié que l'ISM a fait retirer toutes
  ses séries de FRED en 2016 (litige de licence), aucun `release_id` de
  remplacement n'existe. CPI (10), NFP (50), PCE (54), Retail Sales (9),
  FOMC (101) — chaque ID confirmé individuellement sur `fred.stlouisfed.org`.
- **Clé FRED côté backend .NET, jamais `.env.local`** — le fetch se fait
  serveur pour ne jamais exposer la clé dans le bundle navigateur ; déviation
  assumée de la fiche initiale.
- **Cache en table Postgres** `news_releases`, écrite directement par
  `NewsCalendarRepository` (hors pipeline `PersistenceWriter`, qui suppose un
  envelope → une ligne — un rafraîchissement remplace tout un `release_id`
  d'un coup).

Trouvaille en cours de route qui a changé la conception : FRED ne renvoie
qu'une **date**, jamais une heure de publication. Résolu en combinant la
date FRED avec l'heure de publication officielle et stable de chaque série
(8h30 ET pour CPI/NFP/PCE/Retail Sales, 14h00 ET pour FOMC), convertie en UTC
réel via `TimeZoneInfo`/`America/New_York` (jamais un offset figé — testé
contre un vrai communiqué FOMC daté du 10/12/2025).

Deuxième trouvaille, plus subtile : un backend qui vient de démarrer, avant
son premier fetch FRED réussi, a une table vide — si ça se traduisait par
« calendrier connu, rien à venir », la gate s'ouvrirait à tort au boot,
exactement le fail-open que l'outil doit empêcher. Résolu en distinguant
`null` (jamais synchronisé, gate refuse) de `[]` (synchronisé, rien à venir,
gate ouverte) — `NewsCalendarRepository.GetUpcomingOrNullAsync`.

`newsBlackoutMinutes` passé de 15 à 30 dans `defaultRiskPolicy` (lu depuis la
policy, jamais codé en dur). Chip permanent dans `TopCommandBar` (pas dans un
onglet, comme exigé).

Gates tous verts (`npm run lint`, `npx tsc --noEmit`, `npm test` — 101 tests,
`npm run build`, `dotnet build`, `dotnet test` — 38 tests). Non vérifié :
mise à jour du badge après hydratation et cycle FRED réel contre une vraie
clé API — pas d'extension Chrome connectée cette session (même limite qu'en
T02a/b) ; confirmé seulement par `curl` que le rendu serveur ne plante pas et
affiche honnêtement l'état fail-closed avant hydratation.

---

## 2026-09-05 (suite)

Outil : T02b (livré) — historique des deals MT5 et pause de 30 min sur deux
pertes consécutives, dernier morceau de T02. T02 est maintenant entièrement
livré.

Ce qui a changé, en suivant le plan écrit en session précédente
(`context/product/tools/T02-lockout.md`) sans déviation :
- **Observer** — `poll_positions()` (un seul appel `positions_get()` par
  tick, détecte les fermetures par diff de tickets) + `sum_realized_pnl` /
  `build_position_closed`, extraites en fonctions pures et testées
  (`tools/mt5-observer/test_mt5_observer.py`, stdlib `unittest`) : le test
  reproduit le piège signalé en revue (position gagnante fermée en deux
  deals partiels, le dernier négatif après swap — la somme doit rester
  positive).
- **Wire + Gateway** — `Mt5PositionClosedMessage` (TS/C#), publié en direct
  par le Gateway sous `journal.trade_closed` (comme `risk.day_anchor.resolved`,
  jamais via `PublishEvent`).
- **Persistance** — table `closed_trades`, sans scope de journée (la traîne
  de pertes consécutives ne se réinitialise pas à minuit, contrairement à
  `tradesToday`).
- **`GET /api/risk/today`** — étendu avec `consecutiveLosses` /
  `lastConsecutiveLossAt` ; `activeLockout` filtre désormais aussi
  `until IS NULL OR until > now()`.
- **`lib/risk/lockout.ts`** — `detectConsecutiveLossPause` (déclenché
  spécifiquement sur le gate `gate-consec-loss`, pas sur `mode === "locked"`
  en général) et `isLockoutExpired` extraite séparément ; `applyActiveLockout`
  prend maintenant un `now` obligatoire.
- **Cockpit** — chrono de la pause dans `RiskStatusPanel` (`setInterval` 1s
  local, dérivé de `risk.lockoutUntil`, aucun nouvel état dans le store).

Gates tous verts (`npm run lint`, `npx tsc --noEmit`, `npm test` — 84 tests,
`npm run build`, `dotnet build`, `dotnet test` — 35 tests, `python -m
py_compile`). Non vérifié en session : la chaîne complète contre un
terminal MT5 réel (pas d'extension Chrome connectée, même limite qu'en T02a).

---

## 2026-09-05

Outils : T01 (livré), T04 (livré), T02a (livré, T02b reste ouvert).

Ce qui a changé :
- **T01** — panneau de sizing permanent dans le cockpit, appelle
  `evaluateSignalRisk` sans le modifier. Trois défauts corrigés en revue
  avant tout commit : budget de perte quotidien calculé sur le solde
  restant (pas le total), `null` affiché comme « — » jamais « 0 % », R
  cible qui refuse un TP du mauvais côté de l'entrée.
- **T04** — ticket pré-trade en 4 boutons, publié via `PublishEvent`
  (pas de nouvel endpoint). Confirmation par écho (pas par soumission) après
  revue des trois refus silencieux de `PublishEvent` ; badge de persistance
  ajouté au cockpit pour le cas qu'aucun écho ne couvre (écriture perdue
  après diffusion).
- **T02a** — ancre de journée (minuit serveur, offset MT5 résolu
  dynamiquement), `tradesToday` réel (comptage de positions, pas de P&L),
  état verrouillé stocké dans un ledger (jamais dérivé), kill switch réel
  (verrouillage + bandeau + accusé de réception journalisé, aucun
  `close_all` simulé). Plan initial (7 incréments) coupé en T02a/T02b en
  revue : un seul verrou (pertes consécutives) a besoin de l'historique des
  deals MT5, les quatre autres non.
- **Gouvernance** — ADR 0008 : réintroduction bornée d'un journal de
  session (ce fichier), `state.md` redevient un instantané.

Ouvert : T02b (deal history MT5, verrou de pertes consécutives — plan détaillé
dans `context/product/tools/T02-lockout.md`). Rien n'est commité pour T04/T02a
au moment de cette entrée.
