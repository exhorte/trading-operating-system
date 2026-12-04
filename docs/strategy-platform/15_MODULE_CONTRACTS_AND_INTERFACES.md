# 15 — Contrats des modules et interfaces

Date : 2026-11-26. Statut : **référence des contrats** (phase 3). Ce document fixe ce que chaque module promet aux autres : ports Python,
SDK, protocoles entre processus, API HTTP, événements, codes d'erreur et tests de contrat. Un agent qui construit un module s'y tient ; une
modification d'un contrat se fait **ici d'abord**, dans le même commit que le code.

Les noms Python sont indicatifs à l'intérieur d'un module ; **les noms des messages, routes, champs JSON, états et codes d'erreur sont
normatifs**.

---

## 0. Conventions communes

| Sujet | Règle |
|---|---|
| Identifiants | texte, préfixe + ULID : `stg_…` (stratégie), `ver_…`, `cfg_…`, `ds_…`, `exp_…`, `study_…`, `run_…`, `job_…`, `dep_…`, `auth_…`, `agt_…`, `task_…`, `act_…`, `tok_…`, `ges_…`. Les identifiants existants du noyau (`command_id`, `decision_id`, `intent_id`, `account_id`) gardent leur format. Un ULID est triable par date. |
| Temps | UTC partout. JSON : ISO 8601 avec `Z` (`2026-11-26T15:00:00.123Z`). Interne moteur : entiers en **nanosecondes** UTC (`ts_ns`). Une heure locale (séance, plancher FTMO) est toujours accompagnée de son fuseau IANA. |
| Argent, prix, volumes | JSON : nombres décimaux en **texte** pour l'argent et les volumes des nouveaux contrats (`"0.15"`) ; prix en nombre avec `digits` connus. Python : `Decimal` aux frontières, `float` admis dans les calculs purs existants. |
| Empreintes | SHA-256 en hexadécimal minuscule, JSON canonique (`platform/engine/manifest.canonical_json` : clés triées, séparateurs compacts, UTF-8). |
| Casse JSON | `camelCase` (comme l'existant : `occurredAt`, `correlationId`). |
| Version de schéma | chaque message de protocole porte `v` ; chaque manifeste porte `schemaVersion` ; chaque événement porte son `type` stable. |
| Corrélation | `correlationId` relie un fil de bout en bout ; il est créé par le premier acteur (intention, travail, tâche d'agent) et recopié partout. |
| Idempotence | toute création venant d'un client porte une clé (`Idempotency-Key` en HTTP, `idempotencyKey` dans un travail, `intentId` dans le protocole). Même clé + même contenu = même réponse ; même clé + contenu différent = `409 idempotency_conflict`. |
| Erreurs | corps `{ "code": "<code_stable>", "message": "<texte>", "details": { … } }` (format déjà lu par `lib/api/client.ts`). Codes au §8. |
| Refus par défaut | une donnée absente (`null`) n'est jamais remplacée par zéro ; un champ inconnu dans un message entrant est une erreur, pas un champ ignoré. |

---

## 1. Ports internes (Python)

Un **port** est un `Protocol` défini par le module qui en a besoin ; l'implémentation vit ailleurs. Liste des ports qui franchissent une
frontière de contexte.

### 1.1 Platform Core (`shared/`, `runtime/`)

```python
class Clock(Protocol):                      # existant (shared)
    def now(self) -> datetime: ...          # UTC, tz-aware

class JobQueue(Protocol):                   # runtime/jobs — nouveau
    async def enqueue(self, kind: JobKind, payload: BaseModel, *, principal: Principal,
                      idempotency_key: str, priority: int = 100, not_before: datetime | None = None,
                      parent_job_id: str | None = None, correlation_id: str | None = None) -> JobRef: ...
    async def claim(self, kinds: Sequence[JobKind], worker_id: str, lease: timedelta) -> ClaimedJob | None: ...
    async def heartbeat(self, job_id: str, worker_id: str, progress: JobProgress | None = None) -> None: ...  # prolonge le bail
    async def succeed(self, job_id: str, worker_id: str, result: BaseModel) -> None: ...
    async def fail(self, job_id: str, worker_id: str, error: JobError, *, retryable: bool) -> None: ...
    async def cancel(self, job_id: str, principal: Principal) -> None: ...

class ArtifactStore(Protocol):              # infrastructure/storage — nouveau
    def put_tree(self, kind: ArtifactKind, source: Path) -> ArtifactRef: ...   # copie, calcule l'empreinte, rend {sha256, relPath}
    def put_file(self, kind: ArtifactKind, source: Path) -> ArtifactRef: ...
    def path(self, ref: ArtifactRef) -> Path: ...                              # lecture seule
    def verify(self, ref: ArtifactRef) -> bool: ...
```

Garanties de `JobQueue` : au moins une exécution ; un travail dont le bail expire redevient `queued` (tentative + 1) ; au-delà de
`max_attempts` il passe `dead` et ouvre un incident ; `succeed` sur un travail déjà terminé est ignoré (idempotent) ; le résultat est
validé contre le schéma de son `kind` avant écriture.

### 1.2 Governance (`governance/`)

```python
@dataclass(frozen=True)
class Principal:
    kind: Literal["human", "agent", "service"]
    id: str                                   # "exhorte", "agt_…", "core", "worker:2", "host:dep_…"
    capabilities: frozenset[Capability]

class Authorizer(Protocol):
    def require(self, principal: Principal, capability: Capability, *, target: str | None = None) -> None: ...  # lève CapabilityMissing

class HumanGestureVerifier(Protocol):
    async def challenge(self, principal: Principal, act: GestureAct) -> GestureChallenge: ...  # act = {op, target, payloadSha256}
    async def verify(self, principal: Principal, act: GestureAct, proof: GestureProof) -> HumanGesture: ...  # usage unique, 120 s

def db_role_for(principal: Principal) -> str | None: ...   # "tradingos_agent" pour un agent ; None pour le propriétaire
```

### 1.3 Strategy Platform (`platform/strategies/`)

```python
class StrategyRegistry(Protocol):
    async def register(self, ident: StrategyIdentity, *, principal: Principal) -> Strategy: ...
    async def create_version(self, strategy_id: str, artifact: ArtifactRef, manifest: StrategyManifest, *,
                             parent_version_id: str | None, principal: Principal) -> StrategyVersion: ...   # statut DRAFT
    async def add_config(self, version_id: str, params: Mapping[str, Any], *, principal: Principal) -> StrategyConfig: ...
    async def set_status(self, version_id: str, status: VersionStatus, *, reason: str, principal: Principal,
                         gesture: HumanGesture | None = None) -> None: ...   # APPROVED exige gesture (19 §4)
    async def get_version(self, version_id: str) -> StrategyVersionView: ...
    async def list_versions(self, query: VersionQuery) -> Page[StrategyVersionView]: ...

class Importer(Protocol):                     # exécuté par un worker (travail strategy.import)
    def import_source(self, source: ImportSource, limits: ImportLimits) -> ImportReport: ...

class Inspector(Protocol):                    # exécuté par un worker (travail strategy.inspect)
    def inspect(self, artifact: Path, manifest: StrategyManifest, engine: EngineCapabilities) -> InspectionReport: ...
```

`ImportSource` = `{kind: zip|directory|git, location, ref?, subdir?}` ; `ImportLimits` = taille totale, nombre de fichiers, profondeur,
taille d'un fichier. `ImportReport` = framework détecté, classes de stratégie trouvées, licence (`spdx`, `status`), dépendances déclarées
et verrouillées, constats de sécurité statique, fichiers retenus, artefact créé, ou refus avec code. `InspectionReport` = règles
(entrées, sorties, filtres, indicateurs, unités de temps, stops, cibles), paramètres et leurs bornes, appels interdits (`submit_order`
direct, réseau, sous-processus, fichiers), compatibilité avec le moteur (`compatible` / `incompatible` + raisons), chaque constat avec
`file:line`.

### 1.4 Engine Integration (`platform/engine/`) — seule frontière Nautilus

```python
PINNED_NAUTILUS_VERSION = "2.0.0rc9"          # existant
def assert_pinned_engine() -> str: ...         # existant

@dataclass(frozen=True)
class InstrumentMapping: ...                   # existant : lots ↔ unités, prix, Cfd

class RiskGate(Protocol):                      # existant
    def decide(self, snapshot: AccountSnapshot, request: EntryRequest) -> EntryDecision: ...

class AccountView(Protocol):                   # nouveau : d'où vient la vue du compte
    def snapshot(self) -> AccountSnapshot: ...  # backtest : portefeuille Nautilus ; live : dernière vue poussée par le cœur

def run_backtest(spec: RunSpec, strategy_factory: StrategyFactory) -> BacktestReport: ...   # étend l'existant (§5)
def build_live_node(cfg: HostConfig, channel: HostChannel, strategy_factory: StrategyFactory) -> LiveNodeHandle: ...  # lot G2

ENGINE_CAPABILITIES: EngineCapabilities       # ce que le moteur sait faire : types de données, ordres, venues, modèles de coûts
```

Politique de version : la version est épinglée exactement ; une montée est un lot à part qui doit faire passer **tous** les tests de
`tests/integration/platform/` (test de contrat) et rejouer les runs de référence (`tests/golden/platform/`) à l'identique ou avec des
écarts expliqués ; retour arrière = réinstaller la version précédente, dont l'empreinte reste dans chaque manifeste.

### 1.5 Data Center (`platform/data/`)

```python
class Connector(Protocol):
    source: DataSourceKind                    # mt5 | csv | parquet | synthetic
    def describe(self) -> SourceDescription: ...                       # terminal, serveur, symboles disponibles
    def fetch(self, req: FetchRequest) -> Iterator[pa.RecordBatch]: ... # par blocs, horodatages UTC ns

class QualityChecker(Protocol):
    def check(self, batches: Iterable[pa.RecordBatch], spec: InstrumentSpec, sessions: SessionCalendar) -> QualityReport: ...

class Catalog(Protocol):
    def write(self, dataset_id: str, batches: Iterable[pa.RecordBatch], kind: DataKind) -> CatalogWrite: ...   # empreinte des fichiers
    def open(self, dataset_id: str, window: TimeWindow) -> DataHandle: ...                                     # lecture seule

class PartitionGuard(Protocol):               # la seule fonction qui lit une partition (ADR 0047)
    async def open_partition(self, dataset_id: str, partition: PartitionName, *, purpose: ReadPurpose,
                             run_id: str, principal: Principal, reason: str | None = None) -> DataHandle: ...
```

`PartitionGuard` refuse `FINAL_TEST` si `purpose` est `optimization_trial` ou `walk_forward`, si le principal est un agent, ou si aucune
ligne `final_test_access` n'a été écrite pour ce `run_id` ; il écrit cette ligne lui-même quand un humain le demande avec un motif.
`QualityReport` = trous (au-delà de la séance attendue), doublons, horodatages non croissants, cotations croisées (`ask < bid`), spreads
aberrants (> k × médiane glissante), week-ends et jours fériés, changements de spécification ; verdict `pass` / `warn` / `fail` ; un jeu en
`fail` n'est jamais `AVAILABLE`.

### 1.6 Research Lab (`platform/research/`)

```python
class BacktestService(Protocol):
    async def submit(self, req: BacktestRequest, *, principal: Principal) -> BacktestRunView: ...  # crée run queued + travail
    async def get(self, run_id: str) -> BacktestRunView: ...

class ExperimentService(Protocol):
    async def register(self, exp: ExperimentDraft, *, principal: Principal) -> Experiment: ...    # hypothèse, protocole, essais prévus
    async def conclude(self, experiment_id: str, conclusion: Conclusion, *, principal: Principal) -> None: ...

class OptimizationService(Protocol):
    async def start_study(self, req: StudyRequest, *, principal: Principal) -> StudyView: ...      # partition TRAIN ou VALIDATION seulement

# Fonctions pures (platform/research/robustness/) — testées sans moteur
def walk_forward_windows(span: TimeWindow, train: timedelta, test: timedelta, step: timedelta, anchored: bool) -> list[WfWindow]: ...
def monte_carlo_day_blocks(daily_returns: Sequence[float], n: int, block_days: int, seed: int) -> McResult: ...  # reprend ADR 0026
def bootstrap_trades(trade_returns: Sequence[float], n: int, seed: int) -> BootstrapResult: ...
def deflated_sharpe(sharpe: float, n_trials: int, skew: float, kurtosis: float, n_obs: int, sharpe_var_trials: float) -> float: ...
def parameter_sensitivity(results: Mapping[ParamPoint, float]) -> SensitivityReport: ...
def stress_variants(base: CostModels) -> list[CostModels]: ...   # spread ×2, ×3 ; glissement ; latence
```

Modèles de coûts (`platform/research/costs.py`, traduits pour le moteur par `platform/engine/`) :

| Modèle | Paramètres | Défaut | Limite dite |
|---|---|---|---|
| Spread | cotations bid/ask réelles ; en barres : spread de la barre ou constant déclaré | données | en barres, le spread intrabarre est inconnu |
| Commission | par lot et par aller-retour, mesurée sur le compte (ADR 0036) | 0 (Exness Standard) | refusée tant que non modélisée (existant) → lot E2 |
| Swap | taux long / court par nuit, jour triple, heure de rollover | lus de la spécification MT5 | module CFD de Nautilus, paramètres à vérifier (13 H) |
| Glissement | probabiliste, graine fixe | 0 | modèle simple, pas de carnet profond |
| Latence | délai d'insertion, de modification, d'annulation | 0 | constant ou aléatoire à graine |
| Barre ambiguë | stop avant cible si les deux sont dans la barre | pessimiste (ADR 0026) | seulement en mode barres |

Mode de données d'un run : `quotes` (bid/ask, référence), `trades`, `bars` (OHLC). **Un run en barres porte l'avertissement
`bars_mode`** dans son manifeste et dans tout écran qui l'affiche ; il ne peut pas servir seul à passer `VALIDATED` (règle du §1.3 de 17).

### 1.7 Analytics (`platform/analytics/`)

Fonctions pures sur la liste des trades fermés et la courbe de capital d'un run ou d'un déploiement. Formules normatives :

| Métrique | Formule | Limite |
|---|---|---|
| Rendement net | `Σ pnl_net` (après commission et swap) | dépend du capital initial déclaré |
| Courbe de capital | `equity_t = capital_initial + Σ_{u≤t} pnl_net_u` (réalisé ; option : + latent marqué au bid/ask) | échantillonnage à la clôture des trades par défaut |
| Drawdown max | `max_t (max_{u≤t} equity_u − equity_t)`, en monnaie et en % du pic | sensible à l'échantillonnage |
| Profit factor | `Σ gains / |Σ pertes|` ; indéfini si aucune perte | instable sur peu de trades |
| Espérance | `moyenne(pnl_net)` et en R : `moyenne(R)` | — |
| R-multiple | `pnl_net / risque_initial`, risque initial = `|entrée − stop initial| × volume × valeur du point` | indéfini sans stop initial (refusé par la plateforme) |
| Taux de réussite | `n(pnl_net > 0) / n` | — |
| Gain / perte moyens | `moyenne(pnl | >0)`, `moyenne(pnl | <0)` | — |
| Sharpe | `moyenne(r_j) / écart-type(r_j) × √252`, `r_j` rendements **journaliers** du capital | non défini sous 20 jours ; annualisation conventionnelle |
| Sortino | `moyenne(r_j) / écart-type(min(r_j, 0)) × √252` | idem |
| Sharpe dégonflé | Bailey & López de Prado, avec le **nombre réel d'essais** de l'expérience | exige le nombre d'essais : toujours connu (ADR 0047) |
| Recovery factor | `rendement net / drawdown max` | — |
| MAE / MFE | pire et meilleure excursion pendant la vie du trade, en prix et en R | exige les cotations du run |
| Durée | `sortie − entrée` | — |
| Répartitions | par séance (fuseau du marché), jour de semaine, instrument, sens, `tag` de setup | échantillons petits signalés (`n < 30`) |
| Sous-performance | périodes où le drawdown dépasse son 90ᵉ centile Monte Carlo | dépend du Monte Carlo |

Chaque métrique affichée porte `n` (nombre de trades ou de jours) ; sous un seuil (30 trades, 20 jours), elle porte `lowSample: true`.
Aucun « score global » n'est calculé.

### 1.8 Strategy Runtime (`platform/hosting/`)

```python
class HostSupervisor(Protocol):
    async def spawn(self, deployment: DeploymentView, launch: HostLaunch) -> HostHandle: ...   # processus ou conteneur
    async def stop(self, deployment_id: str, *, mode: Literal["drain", "now"]) -> None: ...
    def status(self, deployment_id: str) -> HostStatus: ...

class HostChannel(Protocol):                  # le tuyau, des deux côtés
    async def send(self, msg: HostMessage) -> None: ...
    def __aiter__(self) -> AsyncIterator[HostMessage]: ...
```

### 1.9 Deployment Manager (`platform/deployments/`)

```python
class DeploymentService(Protocol):
    async def create(self, req: DeploymentRequest, *, principal: Principal) -> Deployment: ...      # created
    async def start(self, deployment_id: str, *, principal: Principal, gesture: HumanGesture | None) -> None: ...
    async def pause(self, deployment_id: str, *, reason: str, principal: Principal) -> None: ...
    async def resume(self, deployment_id: str, *, principal: Principal) -> None: ...
    async def stop(self, deployment_id: str, *, mode: Literal["drain", "now"], principal: Principal) -> None: ...
    async def emergency_stop_all(self, *, principal: Principal) -> None: ...
    async def replace(self, deployment_id: str, new_version_id: str, new_config_id: str, *, principal: Principal) -> Deployment: ...

class AuthorizationService(Protocol):
    async def grant(self, deployment_id: str, level: Literal["DEMO", "LIVE"], expires_at: datetime, *,
                    principal: Principal, gesture: HumanGesture) -> Authorization: ...
    async def revoke(self, authorization_id: str, *, reason: str, principal: Principal) -> None: ...
```

`replace` crée un **nouveau** déploiement (un déploiement ne change jamais de version, 0007), le démarre quand l'ancien est vide de
positions ou quand l'humain choisit « transférer la gestion », puis arrête l'ancien. Retour arrière = `replace` vers la version précédente.

### 1.10 Noyau : ports vers la plateforme (`domain/portfolio/ports.py`)

```python
@dataclass(frozen=True)
class DeploymentStanding:
    deployment_id: str
    status: Literal["created", "running", "suspended", "stopped", "failed"]   # statuts de 0007 ; seul "running" admet une entrée
    host_state: Literal["spawning", "handshaking", "ready", "running", "draining", "exited", "faulted"] | None
    environment: Literal["PAPER", "DEMO", "LIVE"]
    account_id: str | None
    authorization_valid_until: datetime | None   # None = aucune autorisation valide
    allocation: StrategyAllocation               # plafonds (§3 de 16) ; tout champ None = pas de plafond propre, le compte décide
    instruments: frozenset[str]
    priority: int

class DeploymentGate(Protocol):
    def standing(self, deployment_id: str) -> DeploymentStanding | None: ...   # None = inconnu = refus
```

### 1.11 Noyau : Risk Engine et Portfolio (existant étendu)

- `TradeIntent` (existant) gagne : `deployment_id: str | None` (None = stratégie historique du cœur), `strategy_version_id`,
  `risk_fraction: Decimal` (défaut 1, ≤ 1), `preview_volume: Decimal` (indicatif, jamais une demande).
- `RiskDecision` (existant, durée de vie 60 s par `DEFAULT_DECISION_TTL`, déjà vérifiée par l'exécution) gagne : `deployment_id`,
  `consumed_by_command_id` (posé une seule fois), `binding` (la limite qui a décidé : `strategy_allocation`, `account:<porte>`,
  `provider:<règle>`, `portfolio:<règle>`).
- **Une seule décision, deux contextes.** L'aperçu de l'hôte et le backtest appellent `domain/risk/decision.decide(ctx, intent, review)`
  sur un `TradingContext` construit depuis la vue simulée ou poussée (lot C7) ; `LocalRiskGate` devient un adaptateur de cette fonction et
  cesse d'avoir sa propre logique. Ce qui ne se rejoue pas (calendrier, connexion du courtier) reste déclaré dans `not_modelled`.
  **Fait (C7, 2026-12-02)** : `platform/engine/context.py` (`build_context`, `SimulatedAccountRules` pour les fenêtres, le plafond de
  spread et N8 quand on veut les rejouer, `NOT_MODELLED`) ; `AccountSnapshot` porte les positions ouvertes avec leur stop et les
  derniers résultats réalisés ; l'allocation et la fraction de risque de la stratégie sont deux `RiskInputs.extra_caps` (le minimum, jamais
  une hausse) ; `EntryDecision.reasons` et `.decision` gardent la décision du cœur entière.
- `PortfolioGate.evaluate(intent, standing, book) -> PortfolioVerdict` (nouveau, pur) : budget de risque ouvert agrégé par compte et par
  stratégie, exposition par instrument et par direction, conflit (intention opposée à une position ou une intention ouverte d'un autre
  déploiement sur le même instrument et le même compte → refus `portfolio:opposing_intent` par défaut), priorité (à budget insuffisant, le
  déploiement de priorité plus haute passe). Il rend un plafond de risque (`extra_caps`) ou un refus.
- Propriété d'une position : la commande qui l'a ouverte porte `deployment_id` ; la position en hérite par la trace de la commande
  (existant). Une position sans propriétaire connu n'est gérée que par le Guardian.

### 1.12 Noyau : Execution Engine (existant étendu)

- `ExecutionService.submit(ExecutionRequest(…, risk_decision_id=…))` exige déjà, pour `OPEN`, une décision persistée, approuvée, non
  expirée et concordante (`domain/execution/validation.py`). Il gagne : même `deployment_id`, décision **non consommée**, et marque la
  décision consommée **dans la même transaction** que la création de la commande `PENDING`.
- Les commandes de sortie (`MODIFY`, `CLOSE`, `PARTIAL_CLOSE`, `CANCEL`) d'un déploiement ne touchent que ses propres positions
  (`deployment_id` de la position = celui de la commande), sauf geste humain ou Guardian.

### 1.13 AI Agent Center (`platform/agents/`)

```python
class ToolSpec(BaseModel):
    name: str                  # "research.submit_backtest@v1"
    capability: Capability
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    cost_class: Literal["cheap", "job", "expensive"]

class AgentTaskService(Protocol):
    async def create(self, task: TaskDraft, *, principal: Principal) -> AgentTask: ...
    async def transition(self, task_id: str, to: TaskStatus, *, principal: Principal, note: str | None = None) -> None: ...

class ActionJournal(Protocol):       # écrit par le cœur (middleware de l'API), jamais par l'agent
    async def record(self, action: AgentAction) -> None: ...
```

---

## 2. Strategy API et SDK (`platform/sdk/`)

### 2.1 La classe de base

```python
class TradingOsStrategy(nautilus_trader.trading.Strategy):
    params_model: ClassVar[type[StrategyParams] | None]        # modèle des paramètres de la classe
    manifest: ClassVar[StrategyManifest | None]                # lu depuis strategy.toml (version du schéma d'état)
    params: StrategyParams | None                              # validé à la construction (InvalidParamsError sinon)

    def __init__(self, *, mapping, risk_gate, initial_balance, params=None, account_view: AccountView | None = None): ...
    def enter(self, side: Side, stop_loss: float, take_profit: float | None = None, *,
              exit_plan: ExitPlan | None = None, risk_fraction: float = 1.0, tag: str | None = None) -> EntryDecision: ...
    def exit(self, position_id: str, *, reason: str) -> ManagementResult: ...        # fermeture par la stratégie (par le cœur en live)
    def move_stop(self, position_id: str, new_stop: float) -> ManagementResult: ...  # jamais plus loin du prix (règle du noyau)
    def open_position_ids(self) -> list[str]: ...              # ses positions ouvertes, les plus anciennes d'abord
    decisions: list[RecordedDecision]                          # existant
    management: list[ManagementResult]                         # chaque sortie et chaque déplacement de stop, faits ou refusés
    faults: list[StrategyFault]                                # existant

@dataclass(frozen=True)
class ExitPlan:
    take_profit: float | None = None                           # au moins l'un des deux
    max_duration: timedelta | None = None                      # sortie au temps ; sans cible, le stop est posé au remplissage

class AccountView(Protocol):                                   # injectable ; défaut : EngineAccountView (portefeuille du moteur)
    def snapshot(self, now: datetime) -> AccountSnapshot: ...
    def entry_submitted(self, now: datetime) -> None: ...
    def position_closed(self, realized_pnl: float) -> None: ...

    # rappels Nautilus habituels : on_start, on_bar, on_quote, on_order_*, on_position_*, on_save, on_load …
```

Règles du contrat :
- `enter()` rend l'**aperçu** (`EntryDecision`). En `BACKTEST`/`SIMULATION`/`PAPER` c'est la décision. En `DEMO`/`LIVE` la décision qui fait
  foi arrive par les événements d'ordre (`OrderRejected` avec le code, ou `OrderUpdated` si la taille est réduite). Une stratégie correcte
  n'agit que sur ces événements, jamais sur l'aperçu seul pour compter ses positions.
- `stop_loss` est obligatoire ; `take_profit` ou `exit_plan` (cible, break-even, sortie de séance, temps maximal) décrit la sortie.
- Aucune méthode ne prend un volume. Un appel direct à `submit_order` / `submit_order_list` est **signalé par l'inspecteur** et, en live,
  redécidé par le cœur comme une intention sans aperçu.
- `risk_fraction ∈ ]0, 1]` : réduit le risque accepté, ne l'augmente jamais ; appliquée après tous les plafonds (`binding` vaut alors
  `strategy_risk_fraction`). Hors de l'intervalle : `ValueError` (erreur de programmation, le run échoue).
- Un stop ou une cible du mauvais côté du prix d'entrée est **refusé sans ordre** (`invalid:stop_loss_side`, `invalid:take_profit_side`).
- `exit()` et `move_stop()` rendent un `ManagementResult` (`done`, ou `refusal` stable) : `unknown_position`, `not_own_position`,
  `position_closed`, `exit_pending` (une fermeture est déjà en vol), `no_stop_order`, `stop_further_from_price`, `stop_beyond_market`
  (le stop serait au-delà du prix courant), `no_quote`. Une stratégie ne touche que ses propres positions.
- Une exception dans un rappel est enregistrée (`faults`) et remontée : en backtest, le run échoue (`StrategyFaultError`, existant) ; en
  live, l'hôte envoie `fault` et le superviseur suspend les entrées du déploiement.
- **État** : `on_save()` rend un dictionnaire JSON (≤ 1 Mio) ; l'hôte l'envoie au cœur (`state.saved`), rangé avec le déploiement ;
  `on_load()` le reçoit au redémarrage. La version du schéma d'état est celle de la version de stratégie. La classe de base traduit
  vers le `dict[str, bytes]` du moteur (clés `tradingos.state`, `tradingos.state_schema`) ; trop gros : `state_too_large` ; schéma
  différent : `state_schema_mismatch` (jamais un chargement partiel).
- Le manifeste et les paramètres se lisent **sans le moteur** (`import trading_os.platform.sdk.manifest` ne charge pas Nautilus, test
  d'architecture) ; `load_entrypoint` importe le code d'un artefact depuis son dossier et refuse un module de même nom venu d'ailleurs.

### 2.2 Manifeste de stratégie (`strategy.toml`, à la racine de l'artefact)

```toml
schemaVersion = 1
[strategy]
name = "s01-sweep-aligned"            # identifiant stable, [a-z0-9-]
display = "S01 — sweep aligné"
entrypoint = "s01.strategy:S01Strategy"
params = "s01.params:S01Params"       # modèle pydantic figé
framework = "nautilus"                # nautilus | jesse | backtrader | freqtrade (adaptateurs)
license = "LicenseRef-Proprietary-Exhorte"

[requirements]
instruments = ["XAUUSD"]              # symboles de plateforme, sans suffixe du courtier
data = ["quotes"]                     # quotes | trades | bars:M1 | bars:M5 …
timeframes = ["M5", "M15", "H1"]
warmup = "P10D"                       # durée ISO 8601 de données avant la première décision
order_types = ["bracket"]             # market | limit | bracket | oco
venue_features = ["hedging"]

[dependencies]                        # importées seulement : wheels autorisées, empreintes
python = []                           # ex. "numpy==2.5.5 --hash=sha256:…"

[state]
schemaVersion = 1
```

L'importeur **génère** ce manifeste pour une stratégie d'un autre cadre (adaptateur) et le fait relire. La version immuable contient
l'empreinte du manifeste, du code et des dépendances verrouillées (`code_sha256`, `deps_sha256`, `params_schema_sha256`).

### 2.3 Paramètres

- Déclarés par un modèle pydantic figé (`model_config = ConfigDict(frozen=True, extra="forbid")`), types et bornes compris
  (`Annotated[float, Field(ge=0.5, le=3.0)]`).
- Le **schéma JSON** du modèle est rangé avec la version (`params_schema_sha256`) ; il sert au formulaire du cockpit et à l'espace de
  recherche d'Optuna (bornes, pas, choix).
- Une configuration = des valeurs validées contre ce schéma ; `config_sha256 = sha256(canonical_json(valeurs))` (fonction existante).
- La `StrategyConfig` de Nautilus n'est pas héritable en v2 : la stratégie reçoit `params` par son constructeur, pas par la configuration
  Nautilus.

---

## 3. Travaux asynchrones (`research.job`)

### 3.1 Enveloppe

| Champ | Type | Règle |
|---|---|---|
| `jobId` | `job_…` | — |
| `kind` | texte | parmi la table 3.2 |
| `payload` | JSON | validé par le schéma du `kind` |
| `status` | `queued`, `leased`, `succeeded`, `failed`, `cancelled`, `dead` | transitions au §3.3 |
| `priority` | entier | plus petit = plus urgent ; humain 50, agent 150, défaut 100 |
| `idempotencyKey` | texte | unique par `kind` |
| `principal` | `human:…` / `agent:…` / `service:…` | l'auteur |
| `parentJobId` | `job_…` ou null | une étude est parente de ses essais |
| `attempts`, `maxAttempts` | entiers | défaut 3 |
| `leaseOwner`, `leaseUntil` | texte, horodatage | posés par `claim`, prolongés par `heartbeat` |
| `notBefore` | horodatage | fenêtre de calme (13 §5) |
| `progress` | JSON | `{done, total, note}` |
| `result` / `error` | JSON | validés |
| `correlationId` | texte | — |

### 3.2 Types de travaux

| `kind` | Payload | Résultat | Qui l'exécute | Capacité pour le créer |
|---|---|---|---|---|
| `strategy.import` | `ImportSource`, `strategyId?` | `ImportReport` + `versionId?` | worker | `strategy:import` |
| `strategy.inspect` | `versionId` | `InspectionReport` | worker | `strategy:inspect` |
| `strategy.build_image` | `versionId` | `{imageDigest}` | worker (Docker) | automatique après import |
| `data.import` | `FetchRequest`, `datasetDraft` | `{datasetId, qualityReport}` | worker (+ worker MT5 du cœur pour la source `mt5`, §3.4) | `data:import` |
| `data.quality` | `datasetId` | `QualityReport` | worker | `data:import` |
| `backtest.run` | `{runId}` (la spécification est dans `backtest_run`) | `RunResult` résumé | worker → exécuteur | `research:run` |
| `study.run` | `{studyId}` | `{trials, best, paretoFront}` | worker (essais = `backtest.run` enfants) | `research:run` |
| `robustness.run` | `{experimentId, analysis, params}` | rapport | worker | `research:run` |
| `report.render` | `{subject, format}` | `ArtifactRef` | worker | `read:platform` |

### 3.3 Transitions
`queued → leased` (claim) · `leased → leased` (heartbeat) · `leased → succeeded | failed` · `failed → queued` (si `attempts < maxAttempts`
et `retryable`) · `failed → dead` · `queued | leased → cancelled` (humain ou auteur ; un exécuteur en cours est tué) · bail expiré :
`leased → queued` (tentative + 1). Un `NOTIFY tradingos_jobs, '<kind>'` suit chaque mise en file.

### 3.4 Données MT5
Le seul processus qui parle à MT5 est le worker de lecture du cœur. Un travail `data.import` de source `mt5` est donc pris par le **cœur**
(file `kinds=['data.import:mt5']`), qui lit par blocs avec sa liste blanche étendue à `copy_ticks_range` et `copy_rates_range`, écrit des
fichiers Arrow temporaires, puis met en file `data.quality` + écriture au catalogue pour un worker. Le cœur ne fait que lire.

---

## 4. Protocole des hôtes v1 (cœur ↔ hôte de stratégie)

### 4.1 Transport
JSON par lignes (UTF-8, `\n`), une ligne ≤ 1 Mio, sur **stdin** (cœur → hôte) et **stdout** (hôte → cœur) ; stderr = journal brut de
l'hôte, recopié dans `var/logs/hosts/<deploymentId>.log`. Fermeture d'un tuyau = hôte mort.

### 4.2 Enveloppe

```json
{"v":1,"seq":42,"type":"intent.submit","ts":"2026-11-26T15:00:00.123Z","corr":"int_01J…","body":{…}}
```

`seq` est strictement croissant **par sens** ; un trou ou un recul est une faute de protocole (l'hôte est arrêté). `corr` relie au fil.
Champ inconnu, `type` inconnu, `v` différent : faute de protocole.

### 4.3 Messages

| Sens | `type` | Corps (champs principaux) | Réponse attendue |
|---|---|---|---|
| cœur → hôte | `host.hello` | `deploymentId`, `environment`, `versionId`, `configId`, `params`, `instruments[]` (spécifications complètes), `subscriptions`, `state?`, `limits` (débit d'intentions, taille de message) | `host.ready` en < 60 s |
| hôte → cœur | `host.ready` | `engineVersion`, `sdkVersion`, `strategyClass`, `manifestSha256` | — (le cœur vérifie l'empreinte contre la version) |
| cœur → hôte | `market.quote` | `instrument`, `tsNs`, `bid`, `ask`, `bidSize?`, `askSize?` | — |
| cœur → hôte | `market.bar` | `instrument`, `timeframe`, `tsNs` (ouverture), `o`, `h`, `l`, `c`, `volume`, `closed: true` | — |
| cœur → hôte | `account.view` | `AccountSnapshot` (balance, équité, ancres jour et semaine, positions ouvertes du déploiement, trades du jour, pertes consécutives) | — |
| hôte → cœur | `intent.submit` | `intentId` (idempotent), `instrument`, `side`, `entryRef` (bid/ask vus), `stopLoss`, `takeProfit?`, `exitPlan?`, `riskFraction`, `previewVolume`, `tag?`, `clientOrderIds` (ceux de l'ordre bracket Nautilus) | `intent.decided` |
| cœur → hôte | `intent.decided` | `intentId`, `decisionId?`, `approved`, `volume` (≤ aperçu), `refusal?` (code), `binding` | — |
| cœur → hôte | `order.accepted` · `order.updated` · `order.filled` · `order.rejected` · `order.cancelled` · `order.unknown` | `clientOrderId`, `commandId`, `brokerOrderId?`, `brokerPositionId?`, `qty`, `price?`, `commission?`, `reason?` | — |
| hôte → cœur | `order.modify` · `order.cancel` · `position.close` | `clientOrderId` ou `positionId`, nouveaux niveaux, `reason` | réponse par `order.*` |
| cœur → hôte | `positions.snapshot` | positions et ordres ouverts **du déploiement** tels que le noyau les connaît | — (au démarrage et après réconciliation) |
| cœur → hôte | `control.pause` · `control.resume` · `control.drain` · `control.stop` | `reason` | `host.state` |
| hôte → cœur | `host.state` | `running` · `paused` · `draining` · `stopped` | — |
| hôte → cœur | `host.heartbeat` | `lastDataTsNs`, `pendingIntents`, `memoryMb` | toutes les 5 s ; 3 manqués = silencieux |
| cœur → hôte | `control.ping` | — | `host.heartbeat` |
| hôte → cœur | `strategy.fault` | `callback`, `error`, `traceback` (tronqué, sans chemin absolu) | le cœur suspend les entrées |
| hôte → cœur | `state.saved` | `state` (JSON ≤ 1 Mio), `stateSchemaVersion` | — |
| hôte → cœur | `strategy.log` | `level`, `message` (≤ 4 Kio), `fields` | — (débit borné) |
| hôte → cœur | `paper.fill` | `PAPER` seulement : ordre, prix, quantité, frais simulés | rangé dans `research.paper_fill` |

### 4.4 Règles de reprise
- Au redémarrage d'un hôte : `host.hello` avec le dernier `state`, puis `positions.snapshot` ; l'hôte reconstruit sa vue ; les ordres en
  vol côté noyau restent la propriété du noyau (`UNKNOWN` jamais rejoué).
- Intention dupliquée (même `intentId`) : le cœur renvoie le même `intent.decided` (idempotent).
- Un `intent.submit` sans `intent.decided` en 10 s : l'hôte le considère refusé (`timeout`) ; le cœur garantit qu'une décision expirée
  n'ouvre rien.
- Débit : au-delà de `limits.maxIntentsPerMinute` (défaut 6), refus `rate_limited` et défaut journalisé.

### 4.5 Tests de contrat
Un faux cœur et un faux hôte (`tests/support/host_protocol.py`) rejouent : poignée de main, quote → intention → décision réduite →
`order.updated` → `order.filled`, refus, `UNKNOWN` puis réconciliation, silence, faute de stratégie, ligne trop longue, `seq` qui recule,
reprise avec état. Le même jeu tourne contre l'hôte en processus et contre l'hôte en conteneur.

---

## 5. Contrat de l'exécuteur de backtest (worker ↔ exécuteur)

```json
// RunSpec — stdin, une seule ligne
{"v":1,"runId":"run_…","engine":{"name":"nautilus_trader","version":"2.0.0rc9"},
 "strategy":{"versionId":"ver_…","artifact":"/strategy","entrypoint":"s01.strategy:S01Strategy","params":{…},"configSha256":"…"},
 "data":{"datasetId":"ds_…","partition":"VALIDATION","path":"/data","mode":"quotes","window":{"start":"…","end":"…"},"datasetSha256":"…"},
 "venue":{"name":"SIM","startingBalance":"10000","currency":"USD","leverage":100,"oms":"HEDGING"},
 "costs":{"commissionPerLotRoundTrip":"0","swap":{…},"probSlippage":0.0,"latencyMs":0,"ambiguousBar":"pessimistic"},
 "risk":{"profile":{…},"allocation":{…}},
 "seed":42,"output":"/out","limits":{"maxSeconds":3600,"maxOutputMb":512}}
```

```json
// RunResult — stdout, une seule ligne, en fin de run
{"v":1,"runId":"run_…","status":"completed","manifest":{…},"manifestSha256":"…",
 "summary":{"trades":124,"netPnl":"…","maxDrawdown":"…","finalBalance":"…"},
 "artifacts":{"orders":"orders.parquet","fills":"fills.parquet","positions":"positions.parquet","equity":"equity.parquet","decisions":"decisions.parquet"},
 "refusals":{"locked:daily_loss":21},"faults":[],"warnings":["bars_mode"]}
```

Le worker valide `RunResult` par schéma, vérifie que les fichiers existent sous `/out`, en calcule les empreintes, les range au magasin
d'artefacts, puis écrit `backtest_run` (`completed` exige le manifeste, déclencheur de `0007`). Un exécuteur qui dépasse `maxSeconds` est
tué : run `failed`, `error.code = timeout`.

---

## 6. API HTTP

### 6.1 Règles générales
- **Base** : `http://127.0.0.1:8000/api`. Les routes existantes restent sous leurs chemins (`/api/accounts`, `/api/risk`, …). Les nouvelles
  routes suivent les capacités métier, pas les classes Python.
- **Versionnage** : une seule version, décrite par `info.version` de l'OpenAPI (version de la plateforme). Changement **additif** permis à
  tout moment ; un retrait ou un renommage se fait dans le même commit que la mise à jour du cockpit (types générés, test
  `gen-types --check`) et du test de surface `tests/unit/api/test_openapi_contract.py`. Les outils MCP des agents sont versionnés par leur
  nom (`…@v1`) et ne changent jamais en place.
- **Authentification** : jeton + `Origin` (cockpit) ; jeton à capacités (agents) ; chaque opération déclare `x-capability` dans
  l'OpenAPI ; un test vérifie qu'aucune opération n'en manque.
- **Pagination** des nouvelles listes : `?limit=50&cursor=<opaque>` → `{ "items": [...], "nextCursor": "…" | null }` ; tri stable par
  identifiant ULID décroissant sauf mention.
- **Filtres** : paramètres de requête nommés (`status`, `strategyId`, `environment`, `since`, `until`) ; aucun langage de requête libre.
- **Création** : `POST` avec `Idempotency-Key` ; `201` à la création, `200` à la relecture d'une même clé.
- **Travaux** : une opération longue répond `202` avec `{jobId, links}` ; le statut se lit par `GET /api/jobs/{jobId}` ou par les
  événements `job.*`.
- **Geste renforcé** (phrase secrète seule, décision du 2026-11-28) : en deux temps — `POST /api/governance/gestures {op, target,
  payloadSha256, passphrase}` → preuve `{gestureId, expiresAt}` (120 s) ; l'opération est ensuite appelée avec l'en-tête
  `X-TradingOS-Gesture: <gestureId>`, qui la consomme. **Construit au lot C6** : `op` = `"MÉTHODE /chemin/modèle"` (par exemple
  `POST /api/accounts/{account_id}/rules`), `target` = le chemin réel, `payloadSha256` = SHA-256 **des octets exacts du corps** envoyé
  (pas d'une forme canonique : le client hache ce qu'il envoie, le cœur ce qu'il reçoit).

### 6.2 Stratégies, versions, configurations — `/api/strategies`

| Méthode | Chemin | Capacité | Requête → réponse |
|---|---|---|---|
| GET | `/strategies` | `read:platform` | filtres `origin`, `framework`, `status` → page de `StrategySummary` (dernière version, statut courant) |
| POST | `/strategies/imports` | `strategy:import` | `ImportSource` → `202 {jobId}` |
| GET | `/strategies/imports/{jobId}` | `read:platform` | → `ImportReport` |
| GET | `/strategies/{strategyId}` | `read:platform` | → `Strategy` + versions |
| GET | `/strategies/{strategyId}/versions` | `read:platform` | → page de `StrategyVersionView` |
| POST | `/strategies/{strategyId}/versions` | `strategy:version:create` | `{artifactFrom: versionId|import, parentVersionId?, changes}` → `StrategyVersionView` (DRAFT) |
| GET | `/strategy-versions/{versionId}` | `read:platform` | → version : manifeste, empreintes, licence, statuts (historique), runs, déploiements |
| GET | `/strategy-versions/{versionId}/source` | `read:platform` | `?path=` → fichier de l'artefact (texte, ≤ 1 Mio) ; liste si dossier |
| GET | `/strategy-versions/{versionId}/diff/{otherVersionId}` | `read:platform` | → différences de code, de paramètres, de manifeste |
| POST | `/strategy-versions/{versionId}/inspections` | `strategy:inspect` | → `202 {jobId}` |
| GET | `/strategy-versions/{versionId}/inspections` | `read:platform` | → `InspectionReport[]` |
| GET | `/strategy-versions/{versionId}/params-schema` | `read:platform` | → schéma JSON |
| POST | `/strategy-versions/{versionId}/configs` | `strategy:version:create` | `{params}` → `StrategyConfig` (validée, empreinte) |
| GET | `/strategy-versions/{versionId}/configs` | `read:platform` | → configurations |
| POST | `/strategy-versions/{versionId}/status` | selon le statut : `INSPECTED`/`BACKTESTED`/`VALIDATED` = service ; `APPROVED` = `strategy:approve` + geste ; `RETIRED` = `strategy:retire` | `{status, reason}` → historique ; `VALIDATED` exige les preuves du §1.3 de 17 |
| POST | `/strategy-versions/{versionId}/license-declaration` | `strategy:license:declare` | `{statement}` → enregistrée, datée |

**État au lot D1 (2026-12-04)** — servies : les trois lectures de `/strategies`, la création d'une version, la version, `params-schema`, les configurations et `status`. Écarts assumés jusqu'à D2 et D3 :

- `POST /strategies/{strategyId}/versions` prend `{artifactSha256, parentVersionId?, changes}` : un artefact **déjà dans le magasin** (`var/artifacts/strategies/<sha256>/`) ; la forme `artifactFrom: import` vient avec l'import (D2). La même empreinte de code est la même version (`created: false`).
- `status` a pour capacité de route `strategy:version:create` ; le registre vérifie ensuite le statut demandé : `APPROVED` = `strategy:approve` + geste renforcé (consommé seulement si la transition est permise), `RETIRED` = `strategy:retire`, `VALIDATED` refusé `evidence_missing` tant que la vérification des preuves de 17 §1.3 n'existe pas (lots E), `DRAFT`, `INSPECTED`, `BACKTESTED`, `DEPLOYED` refusés `status_not_by_request` (le service qui produit la preuve les enregistre). Échelle : `DRAFT → INSPECTED → BACKTESTED → VALIDATED → APPROVED → DEPLOYED`, `RETIRED` depuis tout statut, définitif.
- Une configuration est vérifiée contre le schéma JSON stocké (`jsonschema`, aucun code de stratégie exécuté), complétée par ses défauts, et nommée par `config_sha256` (même empreinte que `platform/sdk/params.config_sha256`). Les règles qui lient plusieurs paramètres (validateur du modèle) sont vérifiées quand un run charge le modèle.
- Pas encore : `imports`, `source`, `diff`, `inspections`, `license-declaration` (D2, D3).

### 6.3 Données — `/api/data`

| Méthode | Chemin | Capacité | Requête → réponse |
|---|---|---|---|
| GET | `/data/sources` | `read:platform` | → sources (terminaux MT5 connus, dossiers d'import, synthétique) |
| GET | `/data/instruments` | `read:platform` | → instruments et spécifications connues (provenance, date) |
| GET | `/data/sessions` | `read:platform` | → calendriers de séance, jours fériés |
| POST | `/data/datasets/imports` | `data:import` | `{source, instrument, kind, window, synthetic}` → `202 {jobId}` |
| GET | `/data/datasets` | `read:platform` | filtres `instrument`, `kind`, `source`, `synthetic`, `status` → page |
| GET | `/data/datasets/{datasetId}` | `read:platform` | → manifeste, qualité, partitions, runs qui l'utilisent |
| GET | `/data/datasets/{datasetId}/quality` | `read:platform` | → `QualityReport` |
| GET | `/data/datasets/{datasetId}/preview` | `read:platform` | `?from&to&limit` → lignes (≤ 10 000, **jamais dans `FINAL_TEST`**) |
| POST | `/data/datasets/{datasetId}/partitions` | `data:partition:declare` | `{train, validation, finalTest}` → partitions (immuables) |
| POST | `/data/datasets/{datasetId}/archive` | humain | → `ARCHIVED` (refusé si un run actif l'utilise) |

**État au lot E1 (2026-12-04)** — servies : `sources`, `sessions`, l'import et son suivi (`GET /data/datasets/imports/{jobId}`), la liste, le jeu, `quality`, `preview`, `partitions`, `archive`. Écarts assumés :

- La requête d'import est `{name, symbol, kind, timeframe?, start?, end?, source}` ; `source` est `synthetic` (graine, prix, volatilité, intervalle, écart), `csv` (format de temps `iso`/`epoch_s|ms|ns`/`mt5`, séparateur) ou `parquet`, un chemin relatif au dossier `var/imports/` (lien et jonction refusés, fichier absent refusé avant la file). Le même appel du même appelant est le même travail.
- L'import est un travail `data.import` exécuté par un worker de recherche sous le rôle `tradingos_research`. Un verdict `fail` est un travail réussi **sans jeu** (`datasetId: null`, rapport joint) ; le même contenu (symbole, nature, empreinte) redonne le jeu existant.
- Qualité : `fail` = vide, temps à rebours, prix absent ou non positif, cotation croisée, barre incohérente ; `warn` = doublon de temps, trou hors fermeture, donnée marché fermé, pic d'écart (k × médiane du bloc). Les jours fériés ne sont pas modélisés (`notChecked`).
- Partitions : `data:partition:declare` (jamais un agent), une seule fois, dans l'ordre du temps ; l'aperçu ne montre jamais `FINAL_TEST` (`final_test_locked`). Archiver : la route porte `data:import`, le service exige une personne (`human_only`) et refuse un jeu en cours d'usage.
- Pas encore : la source `mt5` et `/data/instruments` (E1-MT5, MetaTrader ouvert).

### 6.4 Recherche — `/api/research`

| Méthode | Chemin | Capacité | Requête → réponse |
|---|---|---|---|
| POST | `/research/experiments` | `research:experiment:register` | `{hypothesis, protocol, plannedTrials, kind, versionIds, datasetId}` → `Experiment` (immuable) |
| GET | `/research/experiments` · `/{experimentId}` | `read:platform` | → page · détail (runs, études, accès final, conclusion) |
| POST | `/research/experiments/{experimentId}/conclusion` | humain ou agent (proposition) | `{verdict, text}` → conclusion |
| POST | `/research/runs` | `research:run` | `BacktestRequest {versionId, configId, datasetId, partition, mode, costs, seed, experimentId?}` → `202 {runId, jobId}` ; `FINAL_TEST` refusé ici |
| GET | `/research/runs` · `/{runId}` | `read:platform` | filtres `versionId`, `experimentId`, `status`, `partition` → page · détail (manifeste, résumé, avertissements) |
| POST | `/research/runs/{runId}/cancel` | auteur ou humain | → run `failed` avec `error = 'cancelled'`, travail `cancelled` |
| POST | `/research/final-test-runs` | `research:final_test` | `{versionId, configId, datasetId, reason}` → accès enregistré + run ; le rapport de la version montre le compteur |
| POST | `/research/studies` | `research:run` | `StudyRequest {experimentId, versionId, datasetId, partition: TRAIN|VALIDATION, searchSpace, sampler, objectives, nTrials, parallelism, seed}` → `202` |
| GET | `/research/studies` | `read:platform` | filtres `experimentId`, `versionId`, `status` → page d'études (avancement, essais faits / prévus) |
| GET | `/research/studies/{studyId}` | `read:platform` | → essais, meilleurs, front de Pareto, importance des paramètres |
| POST | `/research/robustness` | `research:run` | `{experimentId, analysis: walk_forward|monte_carlo|bootstrap|stress|sensitivity, params}` → `202` |
| GET | `/research/robustness/{jobId}` | `read:platform` | → rapport |

### 6.5 Analytique — `/api/analytics`

| Méthode | Chemin | Capacité | Réponse |
|---|---|---|---|
| GET | `/analytics/runs/{runId}/metrics` | `read:platform` | métriques du §1.7 avec `n` et `lowSample` |
| GET | `/analytics/runs/{runId}/equity` | `read:platform` | courbe (échantillonnée, `?resolution=`) + drawdown |
| GET | `/analytics/runs/{runId}/trades` | `read:platform` | page de trades (entrée, sortie, R, MAE, MFE, durée, tag, séance) ; filtres |
| GET | `/analytics/runs/{runId}/trades/{tradeId}/replay` | `read:platform` | cotations ou barres autour du trade + ordres et niveaux |
| GET | `/analytics/runs/{runId}/breakdowns` | `read:platform` | `?by=session|weekday|instrument|side|tag` |
| GET | `/analytics/compare` | `read:platform` | `?runIds=…` (≤ 8) → métriques côte à côte, courbes normalisées |
| GET | `/analytics/deployments/{deploymentId}/metrics` | `read:finance` | même jeu sur le live du déploiement (journal du compte) ou `PAPER` |
| POST | `/analytics/reports` | `read:platform` | `{subject: {kind: run|experiment|version|deployment, id}, format: html|md|json}` → `202 {jobId}` (travail `report.render`) |
| GET | `/analytics/reports/{jobId}` | `read:platform` | → artefact du rapport (fichier) quand le travail a réussi |

### 6.6 Déploiements et autorisations — `/api/deployments`

| Méthode | Chemin | Capacité | Requête → réponse |
|---|---|---|---|
| GET | `/deployments` | `read:platform` | filtres `environment`, `status`, `accountId`, `strategyId` → page (environnement **et** autorisation, séparément) |
| POST | `/deployments` | `deploy:simulated` (BACKTEST/SIMULATION/PAPER) · `deploy:broker:operate` (DEMO/LIVE) | `{versionId, configId, environment, accountId?, allocation, instruments, priority}` → `created` |
| GET | `/deployments/{deploymentId}` | `read:platform` | → détail, hôte, autorisations, événements, positions (si DEMO/LIVE) |
| POST | `/deployments/{deploymentId}/start` | idem création ; `LIVE` + geste | → `starting` |
| POST | `/deployments/{deploymentId}/pause` · `/resume` | idem ; `resume` LIVE + geste | `{reason}` |
| POST | `/deployments/{deploymentId}/stop` | idem ou `deploy:stop` | `{mode: drain|now}` |
| POST | `/deployments/{deploymentId}/replace` | idem création | `{versionId, configId}` → nouveau déploiement |
| PATCH | `/deployments/{deploymentId}/allocation` | `deploy:simulated` (simulés) · `deploy:broker:operate` (DEMO/LIVE ; **geste renforcé si un plafond monte en `LIVE`**) | `{allocation}` → allocation nouvelle (colonne modifiable de `0007`) + `deployment_event` ; une baisse s'applique à la prochaine intention, une hausse ne dépasse jamais les limites du compte |
| POST | `/deployments/emergency-stop` | `deploy:stop` | → tous les déploiements `emergency_stopped` (positions gérées) |
| GET | `/deployments/{deploymentId}/events` | `read:platform` | → page de `deployment_event` |
| POST | `/deployments/{deploymentId}/authorizations` | `authorize:demo` / `authorize:live` + geste | `{level, expiresAt}` (LIVE : échéance ≤ 30 jours) → `Authorization` |
| POST | `/authorizations/{authorizationId}/revoke` | même capacité, **sans** geste | `{reason}` |

### 6.7 Portefeuille — `/api/portfolio`

| Méthode | Chemin | Capacité | Réponse |
|---|---|---|---|
| GET | `/portfolio` | `read:finance` | par compte : risque ouvert agrégé, budget restant, exposition par instrument et direction, déploiements et leur part |
| GET | `/portfolio/conflicts` | `read:finance` | intentions refusées pour conflit, récentes |
| GET | `/portfolio/allocations` | `read:finance` | allocations des déploiements actifs contre les limites du compte |

### 6.8 Runtime — `/api/runtime`

| Méthode | Chemin | Capacité | Réponse |
|---|---|---|---|
| GET | `/runtime/hosts` | `read:platform` | hôtes : déploiement, type (processus/conteneur), état, battement, retard des données, mémoire, défauts |
| GET | `/runtime/hosts/{deploymentId}/logs` | `read:platform` | `?tail=200` → journal de l'hôte (sans secret par construction) |

### 6.9 Travaux — `/api/jobs`

| Méthode | Chemin | Capacité | Réponse |
|---|---|---|---|
| GET | `/jobs` | `read:platform` | filtres `kind`, `status`, `principal` → page |
| GET | `/jobs/{jobId}` | `read:platform` | → travail, progression, résultat ou erreur, enfants |
| POST | `/jobs/{jobId}/cancel` | auteur ou humain | → `cancelled` |
| GET | `/jobs/workers` | `read:platform` | → workers vivants, travail en cours, bail |

### 6.10 Comptes, risque, exécution, journal, système (existant, gardé)
Les 75 routes existantes (`/api/accounts`, `/api/active-account`, `/api/risk`, `/api/execution`, `/api/market`, `/api/journal`,
`/api/strategy`, `/api/guardian`, `/api/why-no-trade`, `/api/system`) restent. Changements :
- `/api/autonomy/*` : `arm`, `renew`, `disarm` et l'échelle des modes disparaissent avec l'ADR 0044 ; `halt` et la reprise restent, sous
  `/api/accounts/{id}/halt` et `/api/accounts/{id}/resume` (geste renforcé pour la reprise). Les anciennes routes restent un temps comme
  alias qui répondent `410 gone` avec le chemin nouveau (lot H, 20 §5).
- `/api/strategy/*` (propositions S01/S02) devient une vue des déploiements `DEMO` de S01/S02 après leur portage (lot D4/G3).
- `POST /api/accounts/{id}/rules` exige `finance:rules:write` + geste renforcé.
- `GET /api/system/status` gagne les composants du 13 §12.

### 6.11 Gouvernance — `/api/governance`

| Méthode | Chemin | Capacité | Réponse |
|---|---|---|---|
| GET | `/governance/principals` | humain | → principaux, capacités, jetons (sans valeur) |
| GET | `/governance/tokens` | `governance:tokens` | → les droits émis (id, principal, capacités, échéance, révocation), **jamais une valeur**. Un jeton s'émet **au terminal** (`python -m trading_os governance issue-token`, après la phrase secrète), jamais par l'API : un secret entre, il ne sort pas (invariant `tests/architecture/test_invariants.py`, lot C6) |
| POST | `/governance/tokens/{grantId}/revoke` | humain, sans geste | → révoqué |
| POST | `/governance/gestures` | humain | `{op, target, payloadSha256, passphrase}` → preuve `{gestureId, expiresAt}` ; refus `gesture_invalid`, `gesture_locked`, `passphrase_not_set` |
| GET | `/governance/gestures` | `read:audit` | → historique des gestes (jamais la phrase) |
| GET | `/governance/passphrase` | humain | → `{set: bool, updatedAt}` |
| POST | `/governance/passphrase` | humain + **l'ancienne phrase** | `{current, new}` → changée ; la première se pose en local (19 §4.3) |

### 6.12 Agents — `/api/agents`

| Méthode | Chemin | Capacité | Réponse |
|---|---|---|---|
| GET | `/agents` · `/{agentId}` | `read:platform` | → agents, profil, outils, budget, jeton (état), tâches |
| POST | `/agents` | `agents:manage` | `{name, profile, tools, budget}` → agent |
| POST | `/agents/{agentId}/disable` | humain | → désactivé, jeton suspendu |
| GET | `/agents/tools` | `read:platform` | → registre des outils et leur capacité |
| POST | `/agents/tasks` | humain ou agent (sous-tâche) | `{agentId, goal, inputs, budget}` → tâche `proposed` |
| GET | `/agents/tasks` · `/{taskId}` | `read:platform` | filtres `status` (dont `awaiting_human`), `agentId`, `since` → tâches, état, actions, résultats, propositions en attente d'humain |
| POST | `/agents/tasks/{taskId}/accept` · `/reject` · `/cancel` | humain | transitions |
| GET | `/agents/tasks/{taskId}/actions` | `read:audit` | → actions journalisées |

### 6.13 Audit — `/api/audit`

| Méthode | Chemin | Capacité | Réponse |
|---|---|---|---|
| GET | `/audit/trace/{correlationId}` | `read:audit` | → fil complet : intention, décision, commande, transitions, rapports, réconciliation, déploiement, autorisation, geste |
| GET | `/audit/objects/{objectId}` | `read:audit` | → qui a créé, changé l'état, lu (accès final) cet objet |

---

## 7. Événements (WebSocket `/ws` et table `events`)

### 7.1 Ce qui ne change pas
Trame `{type, id, occurredAt, accountId, correlationId, payload}`, première trame `system.snapshot`, messages `subscribe` / `resync`,
file bornée (500), télémétrie jetée d'abord, cycle de vie jamais, registre `EVENT_REGISTRY` avec test d'unicité et « aucun secret »
(`context/realtime/event_contracts.md`).

### 7.2 Familles ajoutées

| Famille | Événements | Persisté |
|---|---|---|
| `strategy` | `version_created`, `version_status_changed`, `inspection_completed`, `config_created` | oui |
| `dataset` | `import_started`, `available`, `rejected`, `partitions_declared` | oui |
| `job` | `queued`, `started`, `progress`, `succeeded`, `failed`, `dead`, `cancelled` | `progress` non ; les autres oui |
| `run` | `completed`, `failed` | oui |
| `study` | `trial_completed`, `completed` | `trial_completed` non |
| `research` | `final_test_accessed`, `experiment_registered`, `experiment_concluded` | oui |
| `deployment` | `created`, `starting`, `running`, `suspended`, `resumed`, `stopping`, `stopped`, `failed`, `emergency_stopped`, `replaced` (événements ; le statut persisté reste celui de `0007`) | oui |
| `authorization` | `granted`, `revoked`, `expiring` (24 h, 1 h), `expired` | oui |
| `host` | `ready`, `heartbeat` (télémétrie), `silent`, `faulted`, `exited` | `heartbeat` non |
| `portfolio` | `exposure_updated` (télémétrie), `conflict_refused` | `exposure_updated` non |
| `agent` (tâches) | `task_created`, `task_status_changed`, `action_recorded` (télémétrie), `awaiting_human` | `action_recorded` non (la table fait foi) |
| `governance` | `token_issued`, `token_revoked`, `gesture_verified`, `gesture_refused` | oui |

Les événements `agent.*` existants (agent MQL5 : `connected`, `heartbeat`…) gardent leur nom ; les tâches d'agents IA utilisent les types
`agent.task_*` pour ne pas les confondre.

### 7.3 Garanties
- **Ordre** : total dans le processus du cœur (un seul dispatcher) ; un consommateur ne doit compter que sur l'ordre **par
  `correlationId`**.
- **Idempotence et déduplication** : `id` unique, `ON CONFLICT DO NOTHING` en base, déduplication par `id` dans le cockpit (existant).
- **Horodatage** : `occurredAt` = instant du fait dans le cœur ; un fait venu d'un worker porte en `payload.sourceTs` l'heure du worker.
- **Version de schéma** : un changement de forme d'un événement crée un nouveau `type` (`…_v2`) ; l'ancien reste émis le temps de la
  migration du cockpit.
- **Événements venus des workers** : un worker écrit en base (statut du travail, run) et `NOTIFY` ; le cœur, abonné (`LISTEN`), relit la
  ligne et publie l'événement. Le worker ne publie jamais lui-même vers le cockpit.
- **Reprise après interruption** : le client reprend par `system.snapshot` puis, s'il veut l'historique, `GET /api/system/events?after=<id>`
  (curseur ULID). Les événements de télémétrie perdus ne se rattrapent pas (par construction).

---

## 8. Codes d'erreur et de refus (stables)

| Code | Sens |
|---|---|
| `capability_missing` | le principal n'a pas la capacité de l'opération |
| `gesture_required` · `gesture_invalid` · `gesture_expired` | geste renforcé absent, faux, rejoué ou périmé |
| `idempotency_conflict` | même clé, contenu différent |
| `not_found` · `conflict` · `validation_failed` | génériques |
| `version_not_approved` | déploiement DEMO/LIVE d'une version non `APPROVED` |
| `authorization_missing` · `authorization_expired` · `authorization_revoked` | démarrage ou intention sans autorisation valide |
| `final_test_locked` | lecture de `FINAL_TEST` sans accès enregistré, par une optimisation ou par un agent |
| `synthetic_data_not_evidence` | tentative de passer `VALIDATED` sur des données synthétiques |
| `bars_mode_not_sufficient` | `VALIDATED` demandé sur des runs en barres seulement |
| `license_unknown` · `license_live_blocked` | import bloqué ; déploiement LIVE bloqué par la licence |
| `import_limit_exceeded` · `import_unsafe` | archive trop grosse, lien symbolique, chemin qui sort, hook |
| `engine_incompatible` | l'inspecteur a trouvé une fonction absente du moteur |
| `host_protocol_violation` · `host_silent` · `strategy_fault` | défauts d'hôte |
| `rate_limited` | débit d'intentions ou d'appels dépassé |
| `migration_pending` | `serve` refuse de démarrer |
| `terminal_not_running` · `terminal_orphaned` | 13 A10 : aucun MetaTrader ouvert (un worker n'en démarre jamais) ; un rattachement en a démarré un, fermé aussitôt — codes du worker, du client MT5 et du superviseur |
| `params_invalid` · `manifest_invalid` | configuration hors du schéma de paramètres ; `strategy.toml` absent ou invalide |
| `state_too_large` · `state_schema_mismatch` | état de stratégie au-delà de 1 Mio ; état sauvé sous un autre schéma |
| Refus du SDK | entrée : `no_quote`, `invalid:stop_loss_side`, `invalid:take_profit_side` ; gestion (§2.1) : `unknown_position`, `not_own_position`, `position_closed`, `exit_pending`, `no_stop_order`, `stop_further_from_price`, `stop_beyond_market` |
| Refus du risque | préfixes existants et étendus : `locked:<raison>`, `allowance:<raison>`, `sizing:<raison>` (termes de l'ordre : côté du stop ou de la cible, coût, spécification, calcul), `check:<raison>` (toute autre vérification du cœur, C7), `portfolio:<raison>` (`opposing_intent`, `budget_exhausted`, `instrument_not_allowed`), `deployment:<raison>` (`not_running`, `unknown`, `authorization_expired`), `decision:<raison>` (`expired`, `consumed`, `deployment_mismatch`) |

---

## 9. Tests de contrat (où ils vivent, ce qu'ils figent)

| Contrat | Test | Lot |
|---|---|---|
| Surface de l'API (opérations, capacités) | `tests/unit/api/test_openapi_contract.py` (existant, étendu) + `test_capabilities_declared.py` | chaque lot qui ajoute des routes |
| Types du cockpit à jour | `tests/unit/devtools/test_typescript.py` (existant) | idem |
| Événements uniques, sans secret | test d'architecture existant, étendu aux familles du §7.2 | idem |
| Protocole des hôtes | `tests/integration/hosting/test_host_protocol.py` (faux cœur, faux hôte) | G1, G2 |
| RunSpec / RunResult | `tests/integration/research/test_runner_contract.py` | E2 |
| Moteur épinglé | `tests/integration/platform/test_engine_contract.py` (existant) | chaque montée de version |
| SDK (paramètres, manifeste, sorties, stop, fraction de risque, état) | `tests/integration/platform/test_sdk_contract.py` + `tests/unit/platform/test_sdk_params_and_manifest.py` | C3-b, chaque montée de version |
| Imports des stratégies | `tests/architecture/test_strategy_imports.py` | C3-b (écrit plus tôt que prévu en D4) |
| Parité P1 de la porte | `tests/unit/platform/test_risk_gate_parity.py` (200 situations, mêmes approbation, volume et raisons que `decide` sur le contexte du cœur) + `test_engine_context.py` | C7, chaque changement du risque |
| Runs de référence | `tests/golden/platform/*.json` (manifestes et résumés attendus) | E2, puis chaque montée |
| `JobQueue` | `tests/db/test_job_queue.py` (bail, reprise, idempotence, concurrence) | C5 |
| Rôles et verrous | `tests/db/test_research_schema.py` (existant) + `test_governance_schema.py`, `test_agents_schema.py` | C6, F3 |
| Parité S01/S02 | `tests/integration/strategies/test_s01_parity.py` (mêmes barres, mêmes setups qu'`evaluate_setup`) | D4 |
| Partition finale | `tests/db/…` (existant) + `tests/unit/research/test_partition_guard.py` | F1 |
