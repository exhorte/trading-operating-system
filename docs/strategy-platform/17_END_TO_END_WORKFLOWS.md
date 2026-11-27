# 17 — Parcours de bout en bout

Date : 2026-11-26. Statut : **référence des parcours** (phase 5). Chaque parcours cite les contrats (15) et les tables (16) ; il ne les
redéfinit pas. Un parcours n'est « fait » que lorsque son test d'acceptation (colonne de droite des tableaux, repris en 21) passe.

---

## 1. Règles communes

### 1.1 Traçabilité
Le premier acteur crée le `correlationId` (intention, travail, tâche d'agent, geste) ; il est recopié dans chaque ligne, événement,
message de protocole et journal. `GET /api/audit/trace/{correlationId}` reconstitue le fil.

### 1.2 Échec et reprise
- Un travail est repris s'il perd son bail ; son effet est unique par sa clé d'idempotence.
- Un processus non cœur qui meurt ne laisse rien à moitié écrit : il n'écrit qu'à la fin (exécuteur → worker → base, dans une transaction).
- Le cœur qui redémarre : `recover()` (existant) pour les commandes, puis relance des hôtes des déploiements `running`, chacun avec son
  dernier état et `positions.snapshot`.
- Une donnée inconnue à n'importe quelle étape = refus avec code (15 §8), jamais une valeur supposée.

### 1.3 Règles de passage des statuts d'une version
Ce sont des **règles de méthode**, pas des seuils de rentabilité (ADR 0047 §5 : « une mesure n'est pas une preuve »).

| Vers | Preuves exigées (vérifiées par `platform/research/evidence.py`) | Posé par |
|---|---|---|
| `DRAFT` | version créée, artefact rangé, empreintes calculées | service, humain ou agent |
| `INSPECTED` | inspection `completed` ; compatibilité `compatible` ; licence ≠ `unknown` (ou déclaration humaine enregistrée) ; aucun constat bloquant (réseau, sous-processus, écriture de fichiers hors `/tmp`, `submit_order` direct sans justification relue) | worker (système) |
| `BACKTESTED` | ≥ 1 run `completed` sur `TRAIN` ou `VALIDATION` d'un jeu **non synthétique**, porte de risque complète (lot C7), manifeste complet | worker (système) |
| `VALIDATED` | expérience enregistrée **avant** ses runs (hypothèse, protocole, essais prévus) ; runs sur `VALIDATION` en mode `quotes` (`bars_mode_not_sufficient` sinon) ; nombre réel d'essais rapporté et Sharpe dégonflé calculé ; walk-forward **ou** test hors échantillon selon le protocole ; Monte Carlo par blocs et stress de coûts (spread ×2, ×3) faits et rapportés ; un run rejoué à l'identique (même `manifest_sha256`, mêmes sorties) ; aucun coût `not_modelled` qui existe sur le compte visé (commission, swap) ; avertissement `low_sample` affiché s'il s'applique (il ne bloque pas, il se lit) | cœur (propriétaire), après contrôle |
| `APPROVED` | `VALIDATED` ; rapport de la version lu (le cockpit montre le compteur d'accès à `FINAL_TEST`, le nombre d'essais, les limites) ; **geste humain renforcé** | Exhorte seulement |
| `DEPLOYED` | un déploiement `DEMO` ou `LIVE` de la version passe `running` | cœur (système) |
| `RETIRED` | décision humaine ; les déploiements de la version doivent être arrêtés | Exhorte seulement |

La lecture de `FINAL_TEST` **n'est pas** exigée pour `VALIDATED` : c'est une décision humaine, comptée, que le rapport d'approbation
montre. Un code de stratégie modifié = une nouvelle version, qui repart de `DRAFT` (son parent garde son histoire).

---

## 2. Flux 1 — Importer une stratégie

```mermaid
sequenceDiagram
  autonumber
  actor U as Exhorte ou agent
  participant API as API (cœur)
  participant Q as research.job
  participant W as Worker
  participant D as Docker (construction)
  participant REG as Strategy Registry
  U->>API: POST /strategies/imports {kind, location, ref}
  API->>Q: job strategy.import (clé = empreinte de la source)
  API-->>U: 202 {jobId}
  W->>Q: claim
  W->>W: extraction sûre (zip-slip, liens, taille, nombre) ; git : clone sans hooks ni sous-modules, figé sur un commit
  W->>W: détection du cadre et des classes ; licence (SPDX) ; dépendances déclarées → liste autorisée → verrouillage par empreintes
  W->>W: analyse statique (imports réseau, système, sous-processus, fichiers ; submit_order direct)
  alt licence inconnue ou constat bloquant
    W->>Q: succeed(ImportReport refusé, code) — aucune version
  else acceptable
    W->>REG: artefact rangé (sha256) ; stratégie (si nouvelle) ; version DRAFT ; manifeste (généré par l'adaptateur si autre cadre)
    W->>Q: job strategy.build_image (si code importé) puis strategy.inspect
    W->>D: construction de l'image (wheels seulement, --require-hashes, aucun montage)
  end
  W-->>API: NOTIFY → événements job.succeeded, strategy.version_created
```

| Étape | Validations | Erreurs (codes) | Droits | Reprise | Test d'acceptation |
|---|---|---|---|---|---|
| Demande | source lisible, taille annoncée ≤ limite | `validation_failed` | `strategy:import` | même clé = même travail | import d'un ZIP de test → `jobId` |
| Extraction | chemins normalisés, aucun lien, plafonds | `import_unsafe`, `import_limit_exceeded` | worker | travail rejoué depuis la source | archives piégées refusées (zip-slip, lien, bombe) |
| Licence | SPDX reconnue ; sinon déclaration humaine | `license_unknown` | humain pour la déclaration | — | dépôt sans licence bloqué jusqu'à déclaration |
| Dépendances | liste autorisée, wheels, empreintes | `import_unsafe` (dépendance inconnue) | worker | — | dépendance absente de la liste refusée |
| Version | empreintes du code, des dépendances, du schéma des paramètres | `conflict` (même empreinte = même version, pas de doublon) | worker | idempotent par empreinte | réimport identique → même version |
| Image | construction hors ligne après téléchargement | échec de construction → version reste `DRAFT`, constat | worker | travail rejouable | image construite sans réseau à l'exécution |

---

## 3. Flux 2 — Recherche et backtest

```mermaid
flowchart LR
  V[Version + configuration] --> REQ[POST /research/runs]
  DS[Jeu versionné + partition TRAIN/VALIDATION] --> REQ
  REQ --> RUN[(backtest_run queued)]
  REQ --> JOB[(job backtest.run)]
  JOB --> WK[Worker]
  WK -->|RunSpec stdin| EX[Exécuteur processus ou conteneur]
  EX -->|PartitionGuard: lecture de la fenêtre| CAT[(Catalogue)]
  EX -->|Nautilus BacktestEngine + TradingOsStrategy| RG[decide du noyau, contexte simulé]
  EX -->|RunResult stdout + fichiers /out| WK
  WK -->|validation, empreintes, artefacts| ART[(runs/run_id)]
  WK -->|completed + manifeste| RUN
  RUN --> AN[Analytics : métriques, trades, courbe]
```

| Étape | Validations | Erreurs | Droits | Reprise | Garantie | Test |
|---|---|---|---|---|---|---|
| Demande | version ≥ `DRAFT` non `RETIRED` ; configuration valide contre le schéma ; partition ≠ `FINAL_TEST` ; jeu `ACTIVE` | `final_test_locked`, `validation_failed` | `research:run` | même clé = même run | aucun run sans manifeste ne devient `completed` (déclencheur) | demande sur `FINAL_TEST` refusée |
| Exécution | moteur épinglé (`assert_pinned_engine`) ; coûts déclarés ; graine | `engine_incompatible`, `timeout` | exécuteur sans base ni réseau | run `failed`, rejouable par une nouvelle demande | défaut de stratégie = run `failed` (`StrategyFaultError`) | défaut levé dans `on_bar` → `failed` |
| Ingestion | `RunResult` valide, fichiers présents, tailles bornées | `failed` + erreur | worker | idempotent (le run n'a qu'une fin) | empreintes des sorties dans le manifeste | sortie malformée → `failed` |
| Lecture | — | — | `read:platform` | — | toute métrique porte `n`, `lowSample`, avertissements | métriques recalculées = valeurs attendues |

---

## 4. Flux 3 — Optimisation, puis validation

```mermaid
flowchart TB
  H[Hypothèse] --> P[Protocole: fenêtres, métrique, espace, essais prévus]
  P --> E[(experiment, immuable)]
  E --> S[Étude Optuna sur TRAIN]
  S -->|n essais = backtest.run enfants| T[Essais]
  T --> B[Meilleurs candidats + front de Pareto + importance des paramètres]
  B --> WF[Walk-forward : ré-optimisation par fenêtre, test sur la fenêtre suivante]
  WF --> OOS[Runs sur VALIDATION des candidats retenus]
  OOS --> R[Robustesse : Monte Carlo blocs, bootstrap, stress coûts, sensibilité]
  R --> REP[Rapport : essais réels, Sharpe dégonflé, stabilité par fenêtre, limites]
  REP --> PROP[Proposition de version ou de configuration]
  PROP -.->|preuves du §1.3| VAL[VALIDATED]
```

| Étape | Règle | Garantie | Test |
|---|---|---|---|
| Protocole | enregistré **avant** tout essai ; immuable | essais réels comparés aux prévus dans le rapport | essai avant enregistrement refusé |
| Étude | partition `TRAIN` ou `VALIDATION` seulement (contrainte de `0007`) ; `PartitionGuard` refuse `FINAL_TEST` pour `optimization_trial` | l'optimisation ne voit jamais la partition finale | essai sur `FINAL_TEST` refusé en base et par le garde |
| Parallélisme | `parallelism` ≤ `RESEARCH_MAX_PARALLEL` ; priorité basse ; fenêtre de calme | le trading réel n'est pas ralenti | essai de charge : la boucle du cœur reste sous 1 s |
| Walk-forward | fenêtres calculées par fonction pure ; ré-optimisation permise (ADR 0047) | jamais de chevauchement test/entraînement | fenêtres attendues sur un calendrier fabriqué |
| Rapport | nombre d'essais, Sharpe dégonflé, sensibilité, stabilité, `low_sample` | aucun « meilleur historique » présenté seul | rapport sans nombre d'essais = refus de rendu |
| Proposition | nouvelle configuration (ou version) créée, auteur tracé | aucun statut ne change par la seule proposition | proposition d'agent reste `DRAFT` |

---

## 5. Flux 4 — Approbation

```mermaid
sequenceDiagram
  autonumber
  actor X as Exhorte
  participant C as Cockpit (Inspector)
  participant API as API
  participant G as Governance
  participant REG as Strategy Registry
  X->>C: ouvre la version VALIDATED : rapport, essais, accès FINAL_TEST, limites, licence
  opt lecture de la partition finale
    X->>API: POST /research/final-test-runs {reason}
    API->>REG: final_test_access puis run (compteur +1)
  end
  X->>C: « Approuver »
  C->>API: POST /governance/gestures/challenge {op: strategy.approve, target: versionId, payloadSha256}
  API-->>C: défi WebAuthn / phrase
  X->>C: Windows Hello ou phrase
  C->>API: POST /strategy-versions/{id}/status {APPROVED} + X-TradingOS-Gesture
  API->>G: vérifie le geste (lié à l'acte, < 120 s, usage unique)
  API->>REG: statut APPROVED (propriétaire), événement strategy.version_status_changed
```

| Validation | Erreur | Test |
|---|---|---|
| version `VALIDATED` | `conflict` | approbation d'une version `BACKTESTED` refusée |
| geste valide pour **cet** acte | `gesture_required`, `gesture_invalid`, `gesture_expired` | geste d'une autre version refusé ; geste rejoué refusé |
| principal humain | `capability_missing` | jeton d'agent refusé, même avec un geste |
| licence compatible avec `LIVE` si un `LIVE` est prévu | `license_live_blocked` au déploiement, pas à l'approbation | — |

---

## 6. Flux 5 — Déploiement `DEMO`

```mermaid
sequenceDiagram
  autonumber
  actor X as Exhorte
  participant API as API
  participant DM as Deployment Manager
  participant SUP as Superviseur des hôtes
  participant H as Hôte (TradingNode + clients)
  participant B as Pont (cœur)
  participant RK as Risk + Portfolio
  participant EX as Execution → agent MQL5 → MT5 démo
  X->>API: POST /deployments {versionId (APPROVED), configId, DEMO, accountId, allocation, instruments, priority}
  API->>DM: created (déclencheur : version APPROVED, compte DEMO)
  X->>API: POST /deployments/{id}/authorizations {DEMO, expiresAt} + geste
  X->>API: POST /deployments/{id}/start
  DM->>DM: autorisation valide ? compte AUTONOMOUS ? agent MQL5 relié ? instruments activés (XAUUSD) ?
  DM->>SUP: spawn (processus si maison, conteneur si importée)
  SUP->>H: host.hello (params, spécifications, état, positions)
  H-->>SUP: host.ready (empreinte du manifeste vérifiée)
  DM->>DM: statut running (déclencheur : autorisation du même niveau)
  B-->>H: market.quote / market.bar / account.view
  H->>B: intent.submit
  B->>RK: TradeIntent (deploymentId) → DeploymentGate → decide + PortfolioGate
  RK-->>B: RiskDecision
  B->>EX: OPEN (decisionId consommée)
  EX-->>B: ACK / rapport / réconciliation
  B-->>H: intent.decided, order.*
```

| Contrôle au démarrage | Échec | Test |
|---|---|---|
| version `APPROVED`/`DEPLOYED`, autorisation `DEMO` valide | `version_not_approved`, `authorization_missing` | démarrage sans autorisation refusé en base et par le service |
| compte d'environnement `DEMO`, `AUTONOMOUS` (pas `HALTED`) | `deployment:account_halted` | compte `HALTED` → refus |
| agent MQL5 relié et terminal possédé par le gestionnaire (A10) | `deployment:terminal_not_ready` | terminal absent → refus, aucun lancement implicite de MT5 |
| instrument activé (configuration ; XAUUSD seul aujourd'hui, ADR 0046) | `portfolio:instrument_not_allowed` | EURUSD refusé |
| hôte prêt en < 60 s, empreinte du manifeste = celle de la version | `host_protocol_violation` | empreinte différente → hôte arrêté |

Pendant la vie : chaque intention revérifie le déploiement (`DeploymentGate`) ; l'expiration de l'autorisation suspend le déploiement
(`suspended`, `authorization_expired`) sans toucher aux positions (gérées par le Position Manager et le Guardian).

---

## 7. Flux 6 — Déploiement `LIVE`

Même chemin que le flux 5, avec en plus :

| Étape | Exigence | Qui |
|---|---|---|
| Conformité | licence compatible avec un usage réel (`license_live_blocked` sinon) ; version `APPROVED` ; au moins un déploiement `DEMO` de **la même version** arrêté proprement ou en cours, sans défaut (recommandation de méthode, affichée ; le blocage dur est une décision d'Exhorte, 13 §14) | cœur, affiché |
| Vérification du compte | compte d'environnement `LIVE`, identifié par signaux indépendants (ADR 0036), règles du compte et du fournisseur à jour, politique effective lue | cœur |
| Vérification du risque | allocation ≤ limites du compte ; aperçu de la politique effective montré à Exhorte avant le geste | cœur, affiché |
| Autorisation | `authorize:live` + **geste renforcé** ; échéance obligatoire (≤ 30 jours) ; révocable sans geste | Exhorte seulement |
| Démarrage | `deploy:broker:operate` + geste renforcé ; un compte en argent réel ne démarre jamais sans geste humain (ADR 0044 §4) | Exhorte seulement |
| Surveillance continue | rappels d'échéance (24 h, 1 h) ; incidents ; écart entre l'aperçu et la décision du cœur mesuré par déploiement | cœur |

**Claude Code et les agents ne font aucune de ces étapes** (ADR 0048, `.claude/CLAUDE.md`).

---

## 8. Flux 7 — Supervision

```mermaid
flowchart LR
  HB[host.heartbeat toutes les 5 s] --> SUP[Superviseur des hôtes]
  SUP -->|3 manqués ou strategy.fault| INC[Incident host_silent / strategy_fault]
  INC --> BLK[Entrées du déploiement bloquées : DeploymentGate répond suspended]
  BLK --> PROT[Positions gérées : Position Manager + Guardian, indépendants de l'hôte]
  INC --> LOG[events + deployment_event]
  INC --> NOT[Notification : cockpit ; port Notifier pour un canal hors cockpit]
  SUP -->|relance une fois| H2[Nouvel hôte avec état + positions.snapshot]
  H2 -->|récidive| FAIL[déploiement failed]
```

| Signal | Source | Effet automatique | Ce qui ne s'arrête jamais |
|---|---|---|---|
| hôte silencieux, défaut de stratégie | superviseur des hôtes | entrées bloquées ; relance une fois ; `failed` si récidive | gestion des positions, Guardian, réconciliation |
| autorisation expirée | Deployment Manager (tâche périodique) | `suspended` | idem |
| compte `HALTED` (humain, Guardian, superviseur) | noyau | toutes les entrées du compte refusées | sorties (ADR 0033) |
| perte du lien MT5, `UNKNOWN` | noyau (existant) | `RECONNECT`, `RECONCILE` ; aucune nouvelle entrée sur ce compte | réconciliation |
| terminal relancé par un worker (R16) | gestionnaire de terminaux | worker retiré, terminal orphelin fermé, incident | — |
| file de travaux bloquée, travail `dead` | santé | incident | le trading (les travaux n'y touchent pas) |
| disque presque plein (catalogue, artefacts) | santé | nouveaux imports refusés | le trading |

Canal de notification : le cockpit (bandeau, centre d'incidents) ; un canal hors cockpit (notification Windows, courriel) est un port
`Notifier` prévu, branché au lot J1 sur le choix d'Exhorte.

---

## 9. Flux 8 — Agent IA

```mermaid
sequenceDiagram
  autonumber
  actor X as Exhorte
  participant API as API
  participant AR as Agent Registry / Tasks
  participant RT as Runtime d'agents
  participant MCP as Outils (registre)
  participant J as agent_action (écrit par le cœur)
  X->>API: POST /agents/tasks {agentId, goal, inputs, budget}
  API->>AR: tâche proposed → accepted (humain) → running
  RT->>AR: prend la tâche
  loop chaque appel d'outil
    RT->>MCP: outil@v1 (jeton de l'agent)
    MCP->>API: route avec capacité exigée
    API->>API: capacité ? SET LOCAL ROLE tradingos_agent ; budget ?
    API->>J: action enregistrée (entrée résumée, sortie, objets touchés)
  end
  alt acte réservé (approuver, autoriser, régler une limite)
    RT->>AR: awaiting_human + proposition
    X->>API: geste humain dans le cockpit (l'humain est l'auteur)
  else
    RT->>AR: done + résultats (rapports, versions DRAFT, runs)
  end
```

| Garantie | Comment | Test |
|---|---|---|
| capacités limitées | jeton émis par un humain, liste de refus | jeton d'agent avec `authorize:live` impossible à émettre |
| aucune action invisible | le cœur journalise chaque appel, l'agent ne peut pas écrire `agent_action` | requête d'agent sans ligne d'action = impossible (middleware) |
| aucune autorité financière | aucun outil pour la liste de refus ; rôle `tradingos_agent` en base | appel direct de la route d'approbation avec un jeton d'agent → `capability_missing` |
| budget | appels, durée, tokens, travaux | dépassement → `failed` |
| résultat relu par un humain quand il le faut | `awaiting_human` | — |

---

## 10. Arrêt, reprise, incidents

| Situation | Ce qui se passe |
|---|---|
| Arrêt d'un déploiement (`drain`) | plus d'entrée ; l'hôte termine ses ordres en vol ; les positions restent au noyau ; hôte arrêté ; `stopped` |
| Arrêt immédiat (`now`) | idem sans attendre ; les ordres en vol restent au noyau (jamais annulés « pour de faux ») |
| Arrêt d'urgence global | tous les déploiements `stopped` (événement `emergency_stopped`), comptes passés `HALTED` sur demande, positions gérées |
| Redémarrage du cœur | `recover()` ; hôtes des déploiements `running` relancés avec leur état ; workers reprennent les travaux dont le bail a expiré |
| Veille ou redémarrage du poste (déjà vécu) | tout s'arrête ; au réveil : reprise comme ci-dessus ; un trou de données est signalé à l'hôte (`lastDataTsNs`) et à l'analytique |
| Base indisponible | le noyau échoue fermé (`database_unavailable`, existant) ; les hôtes reçoivent des refus ; les workers attendent |
| Docker Desktop arrêté | hôtes conteneurisés silencieux → entrées bloquées ; stratégies maison (processus) non touchées |
| MT5 fermé | aucune entrée sur le compte ; **aucun lancement implicite** de MT5 par un worker (A10) |
| Worker tué au milieu d'un run | l'exécuteur meurt avec lui ; le bail expire ; le travail est repris ; le run n'a qu'une fin |

---

## 11. Interactions entre domaines (qui produit, qui consomme)

| Producteur | Consommateur | Message / commande | Canal | Garantie |
|---|---|---|---|---|
| Strategy Platform | Research Lab, Deployment Manager | version, configuration (identifiants, empreintes) | base | immuables |
| Data Center | Research Lab | jeu, partitions (`DataHandle` via `PartitionGuard`) | catalogue + base | lecture de `FINAL_TEST` comptée |
| Research Lab | Engine (exécuteur) | `RunSpec` | stdin | spécification validée |
| Engine (exécuteur) | Research Lab | `RunResult` + fichiers | stdout + `/out` | validé avant écriture |
| Research Lab | Analytics | sorties de runs | artefacts | empreintes |
| Research Lab | Strategy Platform | preuves de statut | service (`evidence.py`) | règles du §1.3 |
| Deployment Manager | Strategy Runtime | `spawn`, `stop` | appel en processus | un hôte par déploiement |
| Strategy Runtime | Noyau (Risk, Portfolio, Execution) | `TradeIntent`, commandes de sortie | pont (seul appelant autorisé) | décision qui fait foi |
| Noyau | Deployment Manager | `DeploymentGate.standing()` (port) | appel en processus | inconnu = refus |
| Noyau | Strategy Runtime | décisions, `order.*`, positions | pont → tuyau | ordre par tuyau |
| Market Data (live) | Strategy Runtime | `market.quote`, `market.bar` | pont → tuyau | horodatages ns |
| Governance | tous les services exposés | `require`, gestes | appel en processus | refus avant toute lecture métier |
| Agents | API | outils | HTTP | journal écrit par le cœur |
| Tous | Journal & Audit | événements | dispatcher → `events` | ajout seul |
