# 02 — Architecture cible

> **Remplacé le 2026-11-26 par `09_TARGET_ARCHITECTURE_V2.md`** : ce document gardait le moteur maison ; la v2 adopte NautilusTrader v2 comme moteur principal (ADR 0050).

> Phase 0, 2026-11-25 (origin: ai, verified: false). **Proposition**, soumise aux décisions de [07](07_DECISIONS_REQUIRED.md) ; rien n'est construit.
> Principe : *rethink the architecture, preserve the guarantees, rebuild the experience* — on garde tout ce qui protège le capital (01 §5),
> on généralise la couche stratégie, on ajoute la recherche.

## 1. Forme générale

Un **monolithe modulaire** Python (le cœur actuel, étendu) + des **processus isolés** seulement là où la sécurité l'exige :

```
 ┌─────────────────────────── COCKPIT (Next.js) ─────────────────────────────┐
 │ Command Center · Research Studio · Strategies · Trading · Risk · Data · System │
 └───────────────▲─────────────────────────────────────────▲──────────────────┘
                 │ REST + WebSocket (jeton + Origin)        │
 ┌───────────────┴──────────── CŒUR (un processus) ────────┴──────────────────┐
 │ research/      registry · importer · inspector · datasets · backtest ·        │
 │                analytics · robustness · experiments · optimization · reports  │
 │ platform/      strategy host · runtime supervisor · deployments · allocations │
 │ domain/        risk · execution · positions · guardian · providers · market   │  ← inchangé dans ses garanties
 │ services/      market data · risk · execution · reconciliation · journal …    │
 │ runtime/       engine · scheduler (temps réel) · job queue (travaux longs)    │
 └──────┬──────────────────────┬────────────────────────────┬────────────────────┘
        │ JSON lines (stdio)   │ JSON lines (stdio)          │ TCP 127.0.0.1:9765 (jeton)
 ┌──────┴───────┐   ┌──────────┴───────────┐        ┌────────┴─────────┐
 │ Runtime de   │   │ Workers MT5 (lecture) │        │ Agent MQL5 1.15+ │──▶ Courtier
 │ stratégie    │   │  existant, ADR 0037   │        │ seul OrderSend   │
 │ (conteneur)  │   └──────────────────────┘        └──────────────────┘
 └──────────────┘          TimescaleDB (état métier + séries live) · var/datasets/ (Parquet immuables)
```

- Les **backtests et optimisations** tournent dans des runtimes isolés aussi (même code de stratégie), lancés par une **file de travaux**
  distincte de l'ordonnanceur temps réel, avec priorité basse et un plafond de parallélisme — jamais dans la boucle des jobs critiques.
- Le cœur reste **le seul** à parler à la base, aux secrets, à MT5 et à l'agent.

## 2. Paquets et règles de dépendance

```
python/
  tradingos_sdk/            # Strategy API — paquet séparé, aucune dépendance au cœur (pydantic seulement)
  trading_os/
    domain/                 # existant ; + domain/strategy/api.py (types partagés réexportés par le SDK)
    platform/               # nouveau : host, runtime (in-process / container), supervisor, deployments, allocations
    research/               # nouveau : registry, importer, inspector, datasets, backtest, analytics, robustness, experiments, optimization
    services/ infrastructure/ api/ runtime/ launcher/ …   # existants
```

Invariants, **imposés par des tests d'architecture** (comme les 98 actuels) :

1. `tradingos_sdk` n'importe rien de `trading_os`. Une stratégie n'importe que `tradingos_sdk` (+ bibliothèques autorisées par son manifeste).
2. `research/` n'importe ni `infrastructure/mt5`, ni le lien agent, ni `services/execution` : la recherche ne peut pas envoyer d'ordre.
3. `research/backtest` réutilise `domain/risk`, `domain/positions`, `domain/execution/state` — **pas de copie** du Risk Engine.
4. Aucun module ne crée de processus hors `launcher/process_control.py` et `platform/runtime/` (règle étendue).
5. Le seul `OrderSend` reste dans l'agent ; le seul chemin vers l'agent reste `ExecutionService`.

## 3. Strategy API v1 (`tradingos_sdk`)

Contrat **événementiel, typé (pydantic), versionné** (`api_version = "1.0"`, semver ; un runtime refuse une version majeure inconnue).

```python
class Strategy(Protocol):                 # une classe par stratégie, sans état global
    manifest: StrategyManifest             # identité, paramètres (schéma), instruments, timeframes, warm-up
    def initialize(self, ctx: StrategyContext) -> None: ...
    def on_bar(self, bar: BarEvent, ctx: StrategyContext) -> Sequence[Intent]: ...          # bougie CLOSE uniquement
    def on_tick(self, tick: TickEvent, ctx: StrategyContext) -> Sequence[Intent]: ...        # optionnel (manifeste)
    def on_order_update(self, ev: OrderUpdate, ctx: StrategyContext) -> Sequence[Intent]: ...
    def on_position_update(self, ev: PositionUpdate, ctx: StrategyContext) -> Sequence[Intent]: ...
    def on_timer(self, ev: TimerEvent, ctx: StrategyContext) -> Sequence[Intent]: ...
    def snapshot_state(self) -> dict[str, JsonValue]: ...    # état sérialisable, pour reprise contrôlée
    def restore_state(self, state: dict[str, JsonValue]) -> None: ...
    def on_shutdown(self) -> None: ...
```

- **Retour = intentions, jamais d'effet.** Les méthodes sont appelées par l'hôte ; elles rendent des objets. Pas d'appel réseau, de fichier, d'horloge système.
- **`StrategyContext` (lecture seule)** : `history(symbol, timeframe, n)` (bougies **closes** au temps simulé ou réel, jamais au-delà),
  indicateurs fournis par la plateforme, `instrument(symbol)` (tick size/value, digits, volumes, stops level), `clock.now()` (temps de
  l'environnement), `params` (figés pour la session), `positions()` / `orders()` **de cette stratégie seulement**, `log()`.
  Jamais : connexion broker, secrets, base, commandes d'exécution, positions des autres stratégies, solde exact du compte (une allocation, au plus).
- **Intentions** :
  - `EntryIntent` = `TradeIntent` actuel élargi : `intent_id`, **`idempotency_key`** (fournie par la stratégie, stable pour un même setup),
    `strategy_id`, `strategy_version_id` (immuable), `symbol`, `side`, `entry_type` (MARKET/LIMIT/STOP), `entry_price`, `stop_loss` (**obligatoire**),
    `take_profit`, `expires_at`, `invalidation` (optionnelle), `data_provenance` (horodatage et source de la bougie déclenchante, id du jeu de données
    en backtest), `metadata` (bornée), `created_at`. **Pas de volume** : le Risk Engine dimensionne.
  - `ModifyIntent` (stop/target ; un stop ne s'éloigne jamais — règle existante de l'agent), `ExitIntent` (totale/partielle), `CancelIntent`.
- **Validation côté hôte** (avant le Risk Engine) : schéma, nombres finis, côté du stop, prix arrondis au `tick_size`, symbole autorisé par le
  déploiement, clé d'idempotence déjà vue → ignorée, événement hors ordre → refusé et journalisé. Ce sont les tests §5.4 de la mission.
- **S01 et S02 deviennent des stratégies du SDK** par un adaptateur qui appelle `evaluate_setup` inchangé ; leurs résultats doivent rester
  identiques au bit près (test de non-régression : même suite de bougies → mêmes propositions qu'aujourd'hui).

## 4. Paquet de stratégie et registre

- **Paquet** : un dossier ou un ZIP contenant `tradingos-strategy.toml` (id, nom, auteur, source, licence SPDX, `api_version`, point d'entrée,
  dépendances épinglées, instruments, timeframes, warm-up, schéma des paramètres et valeurs par défaut), le code, une licence.
- **Version immuable** : `strategy_version_id` = hachage SHA-256 du contenu normalisé du paquet ; enregistre aussi le hachage de la config par défaut,
  le commit/tag si import GitHub, les dépendances résolues, la version de l'API, la date, la provenance, le motif. Le code est copié dans un
  magasin en lecture seule (`var/strategies/<hash>/`) ; **un backtest ou un déploiement ne référence que ce hachage**.
- **Cycle de vie** (machine d'états à table explicite, comme `domain/execution/state.py`) :
  `IMPORTED → INSPECTING → (INSPECTION_FAILED | INCOMPATIBLE | COMPATIBLE) → REGISTERED → BACKTESTING → BACKTESTED → VALIDATING →
  (VALIDATION_FAILED | VALIDATED) → APPROVED → RETIRED`. `APPROVED` exige un **geste humain** enregistré ; aucune transition automatique n'y mène.
  Les états `DEPLOYING/RUNNING/PAUSED/STOPPED` appartiennent au **déploiement** (§9), pas à la stratégie : une version peut avoir plusieurs déploiements.

## 5. Import et inspection

Chaîne : acquisition (fichier `.py`, ZIP, dossier, GitHub figé sur un commit) → extraction sûre (taille, nombre de fichiers, chemins, liens
symboliques refusés) → licence (fichier + SPDX) → dépendances (déclarées ; résolues contre une **liste autorisée**) → analyse statique **AST
uniquement** (imports, appels système, réseau, fichiers, `eval/exec`, `ctypes`, `importlib`, globals mutables) → détection du point d'entrée et
conformité à la Strategy API → rapport d'import → **approbation humaine** → registre. **Aucune exécution** du code importé avant l'approbation ;
même le test fonctionnel tourne dans le bac à sable.

L'inspecteur produit un rapport structuré : règles identifiables (paramètres, timeframes, instruments, stops, cibles, sessions) **reliées à des
lignes de code** ; ce qui ne peut pas être établi statiquement est marqué « non établi ». Une couche IA (D2) peut rédiger le résumé, à partir de ce
rapport et du code, chaque affirmation citant sa source ; elle n'approuve rien.

## 6. Runtime de stratégie

- **Deux hôtes derrière une interface** : `InProcessHost` (stratégies maison du dépôt — S01, S02 — et tests) et `ContainerHost` (tout code importé).
  Le code importé ne tourne **jamais** dans le processus du cœur.
- **Conteneur** (D7, recommandé) : Docker Desktop (déjà requis par la base), image de base épinglée, dépendances installées **à la construction**
  depuis des wheels vérifiés par hachage, puis `--network none`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, utilisateur
  non root, `--memory`, `--cpus`, `--pids-limit`, `tmpfs` borné, code monté en lecture seule, aucun volume de secrets. Dialogue par stdin/stdout en
  lignes JSON (même motif que `infrastructure/mt5/worker.py`). Délai par appel ; dépassement ⇒ conteneur tué (`docker kill`) et état `UNHEALTHY`.
- **États d'une instance** : `CREATED → STARTING → INITIALIZING → READY → RUNNING ⇄ PAUSED → STOPPING → STOPPED` ; `CRASHED`, `UNHEALTHY`,
  `RECOVERING` (reprise depuis le dernier `snapshot_state`, après réconciliation des positions de la stratégie).
- **Battement** : chaque appel rend aussi un accusé ; un compteur « barres reçues / barres traitées / intentions » distingue une stratégie
  **silencieuse** (traite, ne propose rien) d'une stratégie **bloquée** (ne traite plus).
- **Défaillance** : une instance `CRASHED`/`UNHEALTHY` ⇒ ses nouvelles entrées sont bloquées, ses positions restent protégées par leurs stops chez
  le courtier et par le Position Manager du cœur (qui ne dépend d'aucune stratégie), incident ouvert, reprise par geste ou politique bornée.

## 7. Environnements, ports d'exécution, et le mode unique

Un **environnement** dit *où* une stratégie s'exécute ; il est un attribut du **déploiement**, pas un mode du compte.

| Environnement | Données | Exécution | Horloge | Autorisation |
|---|---|---|---|---|
| `BACKTEST` | jeu de données figé | `SimulatedBroker` | simulée | aucune (recherche) |
| `SANDBOX` (paper) | flux MT5 live | `SimulatedBroker` | réelle | geste de déploiement |
| `DEMO` | flux MT5 live | agent MQL5 → compte démo | réelle | geste de déploiement |
| `LIVE` | flux MT5 live | agent MQL5 → compte réel | réelle | geste de déploiement **+ geste de lancement par Exhorte** (règle ADR 0043/0044 gardée) |

- Les trois chemins partagent : la Strategy API, la validation des intentions, **le même Risk Engine** (`domain/risk`), le même sizing, le même
  Position Manager, la même machine d'états des commandes. Seul change l'implémentation de deux ports : `MarketDataPort` (jeu de données | MT5)
  et `ExecutionPort` (`SimulatedBroker` | `ExecutionService` → agent).
- **Réconciliation avec l'ADR 0044** (D5) : le système live garde **un seul mode, `AUTONOMOUS`, plus `HALTED`** ; le contrôle humain passe par
  l'**approbation d'une version** et le **geste de déploiement**, une fois — ensuite le déploiement trade seul. `SANDBOX` n'est pas le retour du
  mode `PAPER` (ADR 0041) : c'est un broker simulé, jamais branché au compte.
- **`HALTED`** bloque toutes les nouvelles entrées de tous les déploiements ; il laisse passer les sorties, modifications protectrices et
  annulations (ADR 0033) ; « fermer toutes les positions » reste un geste distinct, explicite, journalisé (ADR 0034).

## 8. Risque à deux niveaux

- **Niveau compte (inchangé)** : grille dynamique, budgets jour/semaine/total, positions simultanées, trades par jour, exposition ouverte et
  corrélée, règles du fournisseur (la plus stricte gagne). C'est la frontière ultime.
- **Niveau stratégie (nouveau)** : allocation du déploiement — risque max par trade, risque ouvert max, positions max, trades/jour max, instruments
  autorisés. Implémenté comme des `AppliedCap` passés à `resolve_risk_allowance(extra_caps=…)` et des gates supplémentaires **en plus** des gates
  du compte : une allocation ne peut qu'abaisser. L'agrégation compte toutes les positions et ordres en attente de toutes les stratégies.
- **En backtest**, le même `decide()` est appelé avec un état de compte simulé : un backtest mesure le système tel qu'il tournerait, risque compris.
- Aucune valeur existante ne change (15 trades/jour par défaut dans le code, 20 dans les règles de la démo, 5 positions, 5 %/10 %, grille) ; voir D8.

## 9. Déploiements et multi-stratégie

- **Déploiement** = (`strategy_version_id`, hachage des paramètres, compte, instrument(s), timeframe, environnement, allocation, profil de risque).
  Immuable : changer un paramètre crée un nouveau déploiement. Cycle : `REQUESTED → COMPATIBILITY_CHECK → RISK_PROFILE_CHECK → DEPLOYING →
  INITIALIZING → READY → RUNNING → (PAUSED | STOPPED | FAILED)`. Le déploiement **n'active jamais** « Algo Trading » ni une permission de MT5.
- **Attribution** : `execution_commands.deployment_id` ; la trace dans le commentaire de l'ordre reste la preuve côté courtier. Sur un compte
  *netting* l'attribution par position n'est pas garantie : coexistence de deux stratégies sur un même symbole **refusée** sur ce type de compte.
- **Conflits** : intentions opposées sur le même symbole dans la même fenêtre → la seconde est refusée par une gate de coexistence
  (politique configurable plus tard) ; doublons → clé d'idempotence. Activation multi-stratégie : d'abord en `BACKTEST` et `SANDBOX`, puis `DEMO`.

## 10. Données (Data Management)

- **Live** : inchangé (TimescaleDB, `candles`, `ticks`, file d'écriture bornée).
- **Recherche** : jeux de données **immuables** en Parquet (`var/datasets/<dataset_id>/<version>/`) + manifeste (source, courtier, serveur, compte de
  provenance, symbole, timeframe, fuseau, période, nombre de lignes, colonnes bid/ask/spread si disponibles, SHA-256, rapport de qualité : trous,
  doublons, bougies incomplètes, heures de fermeture, sauts d'horloge). Catalogue en base (schéma `research`). Import : MT5 (`export-history`
  existant), CSV, Parquet. Une donnée d'un courtier n'est valable que pour ce courtier : le manifeste le dit, l'analyse l'affiche.
- **Partition OOS** : pour chaque jeu de données utilisé en validation, une période finale est **verrouillée** (hachée, comptée à chaque lecture,
  comme le registre de l'ADR 0026) ; l'optimiseur n'y a jamais accès.

## 11. Backtest, analytique, robustesse, optimisation

- **Moteur** événementiel, M1 d'abord (le tick quand des données tick existent) ; règles de remplissage reprises de `domain/validation/simulate.py`
  (ask qui traverse pour un achat limite, stop avant cible dans une bougie, pas de cible sur la bougie de remplissage, invalidation) et étendues :
  spread **variable** depuis le jeu de données ou un modèle déclaré, commission, swap, glissement, latence, rejets, fills partiels, gaps,
  fermetures de marché, contraintes de volume. **Comptabilité en devise du compte** avec le sizing réel, positions simultanées, equity point par point.
- **Biais** : bougies closes seulement (déjà la règle), warm-up déclaré au manifeste et vérifié, **analyse de lookahead et récursive** (rejouer
  sur des données tronquées et comparer les intentions — méthode inspirée de Freqtrade, réimplémentée), sessions par fuseau explicite (DST).
- **Expérience** : un enregistrement = stratégie + version + hachage config + jeu de données + hachage + moteur + modèles de coûts/exécution +
  profil de risque + période + graine + résultats + journaux. Grandes séries (equity, trades) en Parquet référencé ; métriques en base.
- **Analytique** : métriques documentées (formules dans la spécification), en devise **et** en R ; découpes session (Asie, Londres, NY, recouvrement,
  killzones configurables), jour, heure, direction, régime ; Trade Explorer ; comparaison d'expériences aux conditions identiques seulement.
- **Robustesse** : OOS, walk-forward (réglage sur fenêtre d'apprentissage puis test sur la suivante — **après D1** ; l'actuel « contrôle de
  stabilité » reste), Monte Carlo (existant, étendu à la ruine et au drawdown), sensibilité (zones stables, pas un optimum), stress de coûts.
  **Rapport par critères**, sans score global.
- **Optimisation** (après D1) : grille et aléatoire d'abord (bibliothèque standard), bayésienne plus tard (D13) ; budget borné ; multi-objectif ;
  chaque essai est une expérience ; aucune sortie d'optimisation ne modifie un déploiement.

## 12. Observabilité et chaîne de corrélation

`deployment_id → runtime_instance_id → bougie (horodatage, source) → intent_id → risk decision_id (+ raisons) → command_id → ACK → broker
order/position id → closed trade → résultat`. Tout passe par la table `events` existante (`correlation_id` = `intent_id`, déjà en place) ; on y
ajoute `deployment_id` et `strategy_version_id`. La santé publie un constat quand un déploiement `RUNNING` n'a pas d'agent relié (le défaut vu en
00 §11), quand une instance est silencieuse ou bloquée, quand la file de travaux longs retarde un job critique.

## 13. Base de données

- **Nouveau schéma PostgreSQL `research`** (évite la collision avec les tables héritées `backtest_*`/`holdout_*` du schéma `public`) :
  `strategies`, `strategy_versions`, `strategy_imports` (rapports), `datasets`, `dataset_versions`, `dataset_quality_reports`, `experiments`
  (backtests, validations, essais d'optimisation : une table, un type), `experiment_metrics`, `experiment_artifacts` (chemins Parquet + hachages),
  `optimization_studies`, `oos_reads` (registre des lectures), `research_reports`.
- **Schéma `public`, additif** : `deployments`, `deployment_transitions`, `allocations`, `runtime_instances`, `runtime_events` ; colonnes
  `deployment_id` / `strategy_version_id` ajoutées à `trade_intents`, `risk_decisions`, `execution_commands`, `events`.
- Contraintes : clés étrangères vers `strategy_versions` (jamais vers une version mutable), unicité des clés d'idempotence par déploiement,
  index temporels. Migrations 0007+ additives ; le destructif reste manuel ; sauvegarde avant chaque migration (déjà automatique au lanceur).

## 14. Cockpit

Navigation de la mission, construite **par vagues** qui suivent les moteurs (un écran n'apparaît que quand son moteur existe) : Overview (les
écrans actuels), puis Data Center, Strategy Library + Import + Inspector, Backtesting + Results + Trade Explorer, Robustness, Deployments +
Active Strategies + Runtime Monitoring, Optimization, Comparison, Reports. Graphiques : D10. Aucune logique métier dans le frontend : chaque
chiffre vient de l'API (les types générés depuis l'OpenAPI restent la règle).
