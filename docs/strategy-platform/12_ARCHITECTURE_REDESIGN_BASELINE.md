# 12 — État de référence avant la conception intégrale

Date : 2026-11-26, fin d'après-midi. Phase 0 de la mission « Conception intégrale de la nouvelle plateforme ». **Instantané** : ce document dit
ce qui existe ce jour-là, vérifié ; il n'est pas réécrit ensuite (l'état courant vit dans `11_DELIVERABLES_STATUS.md` et
`context/project/state.md`).

**Méthode.** Commandes Git et PowerShell sur le poste ; lecture des ADR 0046–0050, des documents 08–11, de `docs/opensource/`, de
`.claude/CLAUDE.md`, d'`AGENTS.md`, de la charte et de `state.md` ; lecture complète du code de `platform/` ; trois inventaires du code
(Python hors API ; base, API et événements ; cockpit, outils et tests), chaque affirmation rapportée avec son fichier ; tests de la
plateforme et du schéma `research` **relancés aujourd'hui** sur la base jetable. Niveaux : **IT** implémenté et testé · **INV** implémenté,
non validé en exploitation · **PI** partiel · **NI** non implémenté · **DOC** seulement documenté.

---

## 1. Environnement vérifié

| Élément | Constat (2026-11-26) |
|---|---|
| Dossier projet | `20_PROJECTS\ACTIVE\trading-operating-system\` (vault, dépôt Git du vault) |
| Application historique | `trading-operating-system\` (dit `04_code`), branche `main` = `22826d1` |
| Plateforme | worktree `trading-operating-system-platform\`, branche `feat/strategy-platform`, HEAD `85b63fc` |
| Avance | **3 commits locaux** sur `origin/main` (`80a52bf` Phase 0, `169907c` phases A-B, `85b63fc` lots C2-C3), 0 en retard ; rien poussé |
| Non commité (lot C4) | modifiés : ADR 0048 et 0049, docs 09, 10, 11, `tests/support/postgres.py` (réessais de `CREATE DATABASE … TEMPLATE`) ; nouveaux : `migrations/0007_research_schema.sql`, `tests/db/test_research_schema.py`. Provenance : session du 2026-11-26 (HANDOFF) ; contenu relu, cohérent avec la description |
| Python | 3.14.10 (venv `python\.venv` du worktree) |
| Moteur et bibliothèques | `nautilus-trader 2.0.0rc9`, `optuna 5.1.0`, `polars 2.2.0`, `pyarrow 26.0.1`, `pandas 3.1.1` (**non déclaré** dans l'extra `platform`), `fastapi 0.165.0`, `pydantic 2.14.4`, `psycopg 3.3.9`, `mcp 2.3.0`, `MetaTrader5 5.0.6231` |
| Docker | Docker Desktop en marche ; conteneur jetable `tradingos-testdb` (TimescaleDB pg17, port 55432) actif ; la vraie base `tradingos-timescaledb` est **arrêtée** |
| MetaTrader 5 | fermé depuis le 25/11 22:07 |
| GitHub | aucun identifiant sur le poste (`push` impossible, et non demandé) |
| Cockpit | `node_modules` absent dans le worktree (attendu) |
| Git Bash | cassé (échecs de `fork`) : PowerShell utilisé |
| Tests relancés aujourd'hui | **109 passés** en 4 min 35 s : 20 de la plateforme (unitaires, architecture, contrat moteur) + 89 du schéma `research` contre un vrai PostgreSQL. Suite complète : 4 000 passés, 15 exclus (HANDOFF, même jour, non relancée ici) |

---

## 2. Écarts entre les documents et la réalité

| # | Document dit | Réalité | Conséquence |
|---|---|---|---|
| E1 | HANDOFF et mémoire : « vue d'ensemble : `README.md` à la racine du dossier projet, du 2026-11-26 » | **ce fichier n'existe pas** (seuls `HANDOFF.md` et les `README.md` des deux dossiers de code, qui sont la présentation produit, datée du 23/11 côté `main`) | lien mort ; ce document-ci et `11` en tiennent lieu ; HANDOFF corrigé en fin de mission |
| E2 | 09 §3 : en backtest, « les mêmes fonctions pures de risque et de dimensionnement » qu'en live | `LocalRiskGate` n'appelle pas `domain/risk/decision.decide` : il applique les verrous (`evaluate_risk_state`), l'allocation (`risk_allowance`) et `size_position`. **Absents** : portes de risque ouvert, corrélation, nombre de positions, spread, séance, coût, contrôles du fournisseur, N8, registre des verrous | un backtest d'aujourd'hui est plus permissif que le live ; à corriger avant tout run qui sert de preuve (lot C7) |
| E3 | Plan : `0007` « pas appliquée à la vraie base » avant l'accord du lot I2 | le cœur applique **toute migration en attente au démarrage** (`runtime/engine.py`, `prepare()` → `migrate()`) : le premier `serve` sur la branche l'appliquerait | `serve` ne doit plus migrer (13 A9, lot C5) ; d'ici là, ne pas lancer le cœur de la branche sur la vraie base |
| E4 | 09 §6 : une autorisation `DEMO` peut être donnée « par un agent qui a la capacité démo » | `0007` réserve l'écriture des autorisations au rôle propriétaire ; aucun chemin d'agent n'existe | 13 tranche : humain seulement par défaut (§14.2) |
| E5 | ADR 0049 : environnements `BACKTEST`…`LIVE` | le code du noyau ne connaît que `DEMO`, `SIMULATED`, `LIVE` pour un **compte** (`domain/accounts/models.py`) ; les cinq environnements n'existent que dans le SQL de `0007` | deux notions différentes (environnement d'un compte, environnement d'un déploiement) : à nommer distinctement (16 §2) |
| E6 | `context/README.md`, charte | antérieurs à l'ADR 0046 (la charte a un bandeau, `context/README.md` non) | réécriture au lot J1, bandeau dès maintenant |
| E7 | README produit : badges 3 866 tests, 45 ADR | 4 000 tests, 50 ADR | sans effet ; mis à jour au lot J1 |
| E8 | 09 §11.1 : « le serveur MCP » parmi ce qui est gardé | le serveur MCP lit **directement la base** (importe `services` et `infrastructure.database`) ; il est en lecture seule, 6 outils | incompatible avec « un agent n'agit que par l'API » (19 §5.2) : à refaire au-dessus de l'API (lot F3) |
| E9 | ADR 0045 : `.env` `STRATEGY_S01_SYMBOLS=XAUUSD` | défaut du code : `("EURUSD",)` (`domain/strategy/s01/config.py`) | sans effet en exploitation (le `.env` prime) ; à aligner au portage de S01 (lot D4) |
| E10 | `components.json` (cockpit) : alias `@/lib/utils`, `@/hooks` | aucun des deux n'existe ; `cn` vient du paquet npm `cn` | **corrigé au lot H0 (2026-12-05)** : `lib/utils.ts` réexporte `cn`, `hooks` → `@/lib/hooks` |
| E11 | Documents du noyau : « domaine pur, sans cycle » | `domain/` n'importe bien ni l'infrastructure ni les services, **mais** a des cycles internes : `accounts ↔ autonomy`, `accounts ↔ providers`, `execution ↔ positions`, `risk → positions → execution → risk` ; hors domaine : `services ↔ runtime`, `app ↔ runtime`, `app ↔ api` | pas bloquant ; l'ADR 0044 (retrait des modes) en casse un ; les autres sont traités par lots (20 §6), sans grand déménagement |
| E12 | `shared/` « sans règle métier » | `shared/ea_readiness.py` (14 conditions) et `shared/agent_compat.py` portent des règles | à déplacer dans `domain/` (lot J1, sans urgence) |

---

## 3. Ce qui existe et fonctionne (testé)

| Composant | Où | Niveau | Preuve |
|---|---|---|---|
| Risk Engine (portes, grille dynamique, budgets, verrous persistants, kill switch, N8, effective policy) | `domain/risk/`, `services/risk.py` (`RiskService.review`) | **IT** ; jamais vu sur un vrai ordre | tests unitaires et de service ; refus par défaut (`account_healthy=False` → `DENIED`) |
| Fournisseurs, identification des comptes, planchers FTMO (ADR 0036) | `domain/providers/`, `services/providers.py` | **IT** | tests ; démo Exness relue le 05/11 |
| Dimensionnement avec les spécifications réelles | `domain/risk/sizing.py` (`size_position`) | **IT** | XAUUSD, EURUSD, GBPUSD, GBPJPY, BTCUSD |
| Exécution : commandes idempotentes, 11 états, `UNKNOWN` jamais rejoué, `sweep`, `recover` | `domain/execution/`, `services/execution.py` | **IT** ; **aucun ordre réel jamais envoyé** | table de transitions ; empreinte de 14 champs ; une décision approuvée et non expirée est exigée pour un `OPEN` |
| Réconciliation (trace dans le commentaire, numéro magique) | `domain/positions/reconciliation.py`, `domain/execution/resolution.py`, `services/reconciliation.py` | **IT** | tests |
| Position Manager, Account Guardian, sorties sous `HALT` | `domain/positions/manager.py`, `domain/guardian/`, services | **IT** / **INV** | tests ; jamais vus agir sur une vraie position |
| Lien avec l'agent MQL5 (TCP 9765, protocole v1, jeton) et agent 1.15 | `infrastructure/mt5/ea_link.py`, `wire.py`, `tools/mt5-execution-agent/` | **IT** / **INV** | un seul `OrderSend` (test d'architecture) ; agent du dépôt compilé `OBSERVE`, agent déployé compilé `CONFIRM` |
| Workers de lecture MT5 (liste blanche, annulation qui tue l'arbre, ADR 0037) | `infrastructure/mt5/transport.py`, `worker.py` | **IT** ; défaut R16 ouvert | tests ; R16 constaté le 25/11 |
| Lanceur (plan, status, doctor, start, stop, adopt, déploiement MT5) | `launcher/` | **IT** ; vrai `mt5 start` jamais joué | 226 tests du lanceur |
| API (75 routes + `/ws`), jeton + `Origin`, types du cockpit générés | `api/`, `devtools/`, `lib/api/generated.ts` | **IT** | test de surface figée, test de fraîcheur des types |
| Événements (57 types, dispatcher, table `events`, WebSocket) | `shared/events/`, `domain/events.py`, `app/audit.py` | **IT** | test d'unicité et « aucun secret » |
| Migrations 0001–0006 (migrateur à empreinte, verrou consultatif) | `infrastructure/database/` | **IT** | appliquées à la vraie base |
| Cockpit (7 écrans, temps réel, sans bibliothèque de graphiques) | `app/`, `components/`, `lib/` | **IT** (20 fichiers vitest, logique seulement) | build du 22/11 |
| **Frontière moteur** : version épinglée, `InstrumentMapping`, manifeste et empreintes, `run_backtest` | `platform/engine/` | **IT** (contrat) ; non branché au cœur | 20 tests ; deux runs identiques ; 21 entrées refusées par le verrou journalier dans le moteur |
| **SDK** : `TradingOsStrategy.enter()`, décisions et défauts enregistrés | `platform/sdk/strategy.py` | **IT** (contrat) | idem |
| **Schéma `research`** (13 tables, 1 vue, 2 rôles sans connexion, verrous d'historique, de partition finale, d'approbation, d'autorisation, RLS sur 4 tables) | `migrations/0007_research_schema.sql` | **IT sur base jetable** ; non commité ; non appliqué | 89 tests relancés aujourd'hui |

---

## 4. Ce qui existe mais reste partiel

| Composant | Ce qui manque | Lot |
|---|---|---|
| `LocalRiskGate` | appeler la décision complète du noyau (E2) ; vue du compte poussée en live ; `open_positions` réduit à 0 ou 1 | C7, G2 |
| `run_backtest` | commission par lot (refusée), swap, latence, barres, plusieurs instruments, sorties en fichiers (ordres, remplissages, courbe), exécution dans un processus séparé, enregistrement en base | E2 |
| `TradingOsStrategy` | manifeste (`strategy.toml`), schéma de paramètres, `exit()`, `move_stop()`, `risk_fraction`, état sauvegardé, vue de compte injectable | C3-b, D1 |
| Schéma `research` | aucun code ne le lit ni ne l'écrit ; pas de `ALTER DEFAULT PRIVILEGES` (les tables suivantes auront besoin de droits explicites) ; statuts de déploiement limités à `created/running/suspended/stopped/failed` | D1, E2, G3 |
| Banc de validation (ADR 0026) | jamais lancé sur de vraies bougies ; n'utilise pas le Risk Engine | remplacé (E3) |
| Serveur MCP | lit la base directement (E8) | F3 |
| Autonomie | depuis K1-a (2026-12-05) : `AUTONOMOUS`/`HALTED` (`domain/account_state/`), plus d'échelle ; une commande porte l'état en texte | K1-b : passe complète sur le cockpit ; J1 : retrait des alias `410` |

---

## 5. Documenté mais non implémenté

Registre et versions (D1), import (D2), inspecteur (D3), S01/S02 sur le SDK (D4), Data Center (E1), backtests en service (E2), analytique et
explorateur (E3), partitions et protocole d'expérience (F1), Optuna et robustesse (F2), centre des agents (F3), hôtes et superviseur des
stratégies (G1), client d'exécution et de données (G2), déploiements et portefeuille (G3), gestionnaire de terminaux (G4), nouveau
cockpit (H), scénario d'acceptation (I1), runbooks (J1), refonte ADR 0044 (un seul mode), jetons à capacités, geste humain renforcé,
sauvegarde planifiée. **Aucun de ces éléments n'est opérationnel**, même partiellement, en dehors de ce que liste le §4.

---

## 6. Ce qui est obsolète

| Élément | Pourquoi | Sort |
|---|---|---|
| `docs/strategy-platform/02_TARGET_ARCHITECTURE.md`, `03_MIGRATION_PLAN.md` | remplacés par 09 et 10, eux-mêmes complétés par 13 et 21 | gardés comme histoire, bandeau |
| Le tableau des lots de `10_MIGRATION_PLAN_V2.md` | remplacé par `21_IMPLEMENTATION_MASTER_PLAN.md` | bandeau vers 21 ; ses règles transverses restent |
| Échelle des modes d'autonomie (ADR 0015, 0043) | ADR 0044 accepté, retirée du cœur au lot K1-a | alias `410` retirés au lot J1 |
| `domain/validation/` (banc) | ADR 0047 | retrait après parité (E3) |
| Tables héritées `envelopes`, `legacy_execution_commands`, `account_settings` | plus écrites | scripts manuels existants (`migrations/manual/`), sur accord |
| Tables `backtest_*` / `holdout_*` de la vraie base | recherche close de la série 1 ; absentes des migrations du dépôt | suppression sur accord, après sauvegarde (J1) |
| `scripts/start.ps1` | remplacé par le lanceur ; c'est pourtant le seul à écrire le jeton de l'agent | retrait quand `mt5 prepare` écrit le jeton |
| Lecture de compatibilité `SIMULATED` dans `wire.py` | ADR 0041 | retrait quand tous les agents sont en 1.15 |

---

## 7. Réutiliser, refactoriser, remplacer, retirer (résumé ; détail en 20)

- **Réutiliser tel quel** : risque, fournisseurs, comptes, dimensionnement, exécution, réconciliation, Position Manager, Guardian, lien
  MQL5 et agent, workers MT5, migrateur, pool, dépôts, dispatcher et journal d'événements, sécurité de l'API, génération des types, lanceur,
  frontière moteur, manifeste, schéma `research`, cockpit (socle temps réel et client API).
- **Refactoriser** : `LocalRiskGate` (décision complète), `TradingOsStrategy` (manifeste, paramètres, état, vue du compte), `runtime/engine.py`
  (plus de migration au démarrage), workers MT5 (A10), `services/strategy.py` (lit les déploiements au lieu de S01/S02 câblées),
  `execution` (`deployment_id`, décision consommée), serveur MCP (au-dessus de l'API), cockpit (navigation), `shared/` (règles vers
  `domain/`).
- **Remplacer** : banc de validation → laboratoire ; échelle des modes → état du compte + déploiements ; S01/S02 câblées → stratégies
  enregistrées.
- **Retirer plus tard** : voir §6.

---

## 8. Obstacles : ce qui bloque quoi

| Obstacle | Nature | Impact | Bloque la conception ? | Bloque l'implémentation ? | Solution temporaire | Solution définitive | Lot |
|---|---|---|---|---|---|---|---|
| MetaTrader fermé | externe | pas de données réelles, pas de démo | non | E1 (import MT5), I2 | faux terminal existant (`FakeMt5`), données synthétiques **dites synthétiques** | Exhorte ouvre MT5 pour E1 | E1, I2 |
| Pas de données XAUUSD réelles | externe | aucun run n'est une preuve | non | non (les pipelines se testent sur synthétique) | synthétique marqué, refusé comme preuve (`synthetic_data_not_evidence`) | import MT5 + CSV | E1 |
| Pas d'identifiants GitHub | externe | pas de `push` | non | non | commits locaux | Exhorte pousse | — |
| Cockpit sans `node_modules` | local | pas de build du cockpit dans le worktree | non | lot H seulement | contrats API d'abord, `npm ci` au lot H | `npm ci` | H0 |
| Nautilus en version candidate | externe | API qui change | non | non | épinglage, frontière unique, test de contrat | 2.0.0 finale, lot de montée | U1 |
| Vraie base arrêtée | volontaire | rien | non | non | base jetable (port 55432) | — | — |
| Git Bash cassé | poste | outils Bash et Monitor inutilisables | non | non | PowerShell | réparer Git Bash (hors mission) | — |
| R16 : un worker relance MT5 sans l'agent | défaut | compte vu sans agent | non | G4 seulement | ouvrir MT5 soi-même avant le cœur | gestionnaire de terminaux (13 A10) | G4 |
| `0007` appliquée par le premier `serve` (E3) | défaut | migration sans accord | non | I2 | ne pas lancer le cœur de la branche sur la vraie base | `serve` sans migration | C5 |
| Porte de risque partielle (E2) | écart | backtests plus permissifs que le live | non | tout run « preuve » | runs marqués non probants | décision complète | C7 |
| Poste portable (veille, Windows Update) | exploitation | arrêts de la pile | non | I2 (démo) | réglages d'alimentation (décision d'Exhorte en attente) | poste fixe ou réglages | hors mission |
| Docker Desktop critique pour le code importé | dépendance | entrées des stratégies importées arrêtées s'il tombe | non | G1-b | stratégies maison en processus | supervision de Docker, échec fermé | G1-b |
| Perte passée de la base (05→21/11) | historique | rien à récupérer | non | non | dump du 22/11 | sauvegarde planifiée vérifiée | C5 |

---

## 9. Risques techniques (nouveaux ou précisés ; les risques de 04 restent valables)

| # | Risque | Gravité | Parade | Lot |
|---|---|---|---|---|
| R20 | Migration appliquée sans accord au démarrage (E3) | H | `serve` refuse les migrations en attente ; `db migrate` avec sauvegarde vérifiée | C5 |
| R21 | Backtests plus permissifs que le live (E2) : sur-estimation systématique | H | décision complète du noyau dans la porte ; test de parité porte ↔ `RiskService.review` sur les mêmes entrées | C7 |
| R22 | Cycles d'import du noyau qui gênent l'extraction des ports | M | casser les cycles au fil des lots, test d'architecture qui interdit d'en ajouter | K1, J1 |
| R23 | Client d'exécution Python Nautilus v2 non éprouvé (13 H1) | H | essai tôt (G2-a), repli défini — **essai fait le 2026-12-02 : H1 et H2 vraies, pas de repli** (22) | G2-a |
| R24 | Non-déterminisme Windows / Linux (conteneur) | M | manifeste avec la plateforme ; parité exigée par plateforme | G1-b |
| R25 | Contention du poste : backtests contre temps réel | H | priorité basse, concurrence bornée, fenêtre de calme | C5, E2 |
| R26 | Un `login()` de `Mt5Client.connect` change le compte d'un terminal (isolation) | M | le gestionnaire de terminaux associe un terminal à un compte ; `login` réservé à un geste humain | G4 |
| R27 | Le sondage `WorkerPositionsProbe` du lanceur appelle aussi `initialize(path=…)` (autre chemin R16) | M | même règle A10 pour le lanceur | G4 |
| R28 | Rôles sans `ALTER DEFAULT PRIVILEGES` : une table nouvelle oubliée dans les droits | M | chaque migration déclare ses droits, test « toute table de `research` a des droits explicites » | C5 |
| R29 | Stockage disque (catalogue, artefacts, images) sur un portable | M | quotas, nettoyage des jeux non référencés, espace dans la santé | E1 |

---

## 10. Vision et réalité

| La vision demande | Aujourd'hui |
|---|---|
| Une plateforme qui importe, inspecte, versionne, backteste, optimise, valide, déploie et supervise des stratégies | une frontière moteur, un SDK minimal et un schéma de base, testés ; **rien de branché au cœur ni visible dans le cockpit** |
| Plusieurs stratégies, instruments, comptes | une stratégie câblée (S01, S02 en option), un compte connecté, XAUUSD |
| Un Risk Engine unique pour tout | unique en live ; une version réduite dans la plateforme (E2) |
| Recherche reproductible, partition finale protégée | protégé en base (`0007`), aucun service |
| Agents à capacités, traçables | rôles en base ; ni jetons, ni registre, ni journal |
| Un cockpit de plateforme | 7 écrans du poste de trading S01 |
| Déploiement démo puis live sous autorisation | tables et verrous ; aucun runtime |

---

## 11. Sources de vérité

| Question | Source qui fait foi |
|---|---|
| Ce que fait le code | le code et ses tests (jamais un document) |
| Règles de risque d'exploitation | `account_rule_versions` en base + `context/domain/risk_rules.md` ; aucune valeur ne change sans Exhorte |
| Décisions | ADR (`context/adr/`, index `README.md`) ; un ADR remplacé garde son texte |
| Cible de la plateforme | 13 (et 09 pour ce qu'il décide) |
| Contrats | 15 ; le code doit le suivre, un écart se corrige dans 15 d'abord |
| Schéma | les migrations ; 16 en est la description et le plan |
| Plan et état des lots | 21 (lots), 11 (livrables) |
| Reprise d'une session | `HANDOFF.md` du projet |
