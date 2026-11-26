# Recherche dans l'écosystème open source — Trading OS

Date : 2026-11-26. Phase B de la directive « Radical Platform Transformation » (§4, §20).

## Méthode et sources
- **Métadonnées** (licence SPDX, étoiles, dernière activité, archivage) lues le 2026-11-26 par l'API publique GitHub pour 41 dépôts.
  Versions, versions de Python et présence de wheels Windows lues sur PyPI le même jour. Les commits des versions retenues sont dans
  [DEPENDENCY_REGISTER.md](DEPENDENCY_REGISTER.md).
- **Documentation officielle** lue par un agent de recherche, chaque fait avec sa source. Ce qui n'a pas pu être vérifié est listé à la fin.
- **Essais sur ce poste** (Windows 11, Python 3.14), décrits au §1.3. Le code des essais est dans `python/spikes/nautilus_xauusd/`.
- **Règle appliquée :** un moteur principal, puis des adaptateurs seulement quand ils apportent une vraie valeur. Chaque intégration
  ajoutée doit remplacer du code que nous aurions écrit, pas en ajouter.

## 1. Moteur principal (backtest, simulation, runtime des stratégies)

### 1.1 Candidats

| Projet | Licence | Activité | Langage | Pour | Contre | Verdict |
|---|---|---|---|---|---|---|
| **NautilusTrader** | LGPL-3.0 | dépôt actif le 2026-11-26 ; v1.231.0 (2026-08-02) = **dernière 1.x** ; **v2.0.0rc9** (2026-11-10) | Rust + Python (PyO3) | Même code en backtest et en live ; cotations bid/ask, barres internes, ordres conditionnels (bracket, OCO, OTO) ; modèles de remplissage, latence, frais ; **module de swap CFD** ; catalogue Parquet ; 34 statistiques et rapport HTML ; client d'exécution Python écrivable en v2 ; Windows x64 | API instable tant que la 2.0 n'est pas finale (chaque RC casse quelque chose) ; pas de point d'extension pour un contrôle pré-trade maison ; aucun adaptateur MT5 fiable | **Retenu comme moteur principal (v2)** |
| QuantConnect LEAN | Apache-2.0 | actif | C# / .NET 10 | Moteur très complet ; licence permissive | Python via un pythonnet forké, **figé en 3.11** ; image Docker ≈ 14 Go ; données en zips CSV propres à LEAN ; **pas de courtier MT5** ; tout l'outillage est en .NET | Rejeté : nous ferait changer de pile pour un bénéfice que Nautilus donne en Python |
| Freqtrade | GPL-3.0 | très actif | Python | Grande communauté ; optimisation intégrée | Crypto seulement (ccxt) ; stratégies vectorisées sur DataFrame ; pas de CFD ni MT5 | Rejeté comme moteur ; **adaptateur d'import** plus tard (priorité 4) |
| Jesse | MIT | actif (3.7.0, 2026-11-23) | Python | API de stratégie simple et lisible ; licence permissive | Crypto seulement ; moteur propre peu adaptable aux CFD | Rejeté comme moteur ; **adaptateur d'import** (priorité 2) |
| Backtrader | GPL-3.0 | **inactif depuis 2024-08** | Python | API connue, beaucoup de stratégies existantes | Plus maintenu ; lent ; GPL | Rejeté comme moteur ; **adaptateur d'import** (priorité 3) |
| vectorbt (libre) | Apache-2.0 + Commons Clause (non OSI) | actif | Python/Numba | Criblage vectorisé très rapide | Pas d'exécution réaliste ni de parité live ; licence non libre ; la PRO est payante | Rejeté : doublon de Nautilus + Optuna |
| backtesting.py | **AGPL-3.0** | actif | Python | Prototypage simple | Barres seules ; AGPL | Rejeté |
| zipline-reloaded | Apache-2.0 | actif | Python | Solide pour les actions | Actions, journalier | Rejeté |
| Lumibot | GPL-3.0 | actif | Python | Backtest et live avec le même code | Pas de MT5, coûts CFD sommaires | Rejeté |
| hftbacktest | MIT | dernière version 2025-12 | Rust/Python | Files d'attente et latence fines | Fait pour le HFT et le market making | Rejeté (hors sujet) |
| barter-rs | MIT | pas de version publiée | Rust | Architecture propre | Rust seul ; « educational and research » | Rejeté |
| bt, QSTrader | MIT | bt actif, QSTrader peu actif | Python | Allocation de portefeuille | Pas d'exécution réaliste | Rejetés |

### 1.2 Pourquoi Nautilus plutôt que garder le moteur actuel
Le banc actuel (`domain/validation/`, ADR 0026) simule une seule stratégie, en R. Il n'a ni cotations bid/ask, ni ordres multiples, ni
portefeuille, ni live. En faire un moteur générique reviendrait à réécrire ce que Nautilus fournit déjà : moteur à événements, carnet L1,
ordres conditionnels, modèles de coûts, swap, multi-stratégies et parité backtest/live. **Le moteur actuel n'est donc pas gardé comme
moteur.** Ce que le dépôt fait mieux que Nautilus, c'est l'**autorité financière** face à un courtier MT5 réel : risque du compte, règles du
fournisseur, Guardian, idempotence et état `UNKNOWN`, réconciliation, agent MQL5. Cette partie est gardée (voir 09, §2).

### 1.3 Essais sur ce poste (2026-11-26)
Une semaine de cotations **synthétiques** (432 000 cotations à la seconde, marche aléatoire à graine fixe, spread de 0,18 à 0,40 $ et ×3
au rollover). Un CFD or au format Exness XAUUSDm (contrat de 100 oz, pas de 0,01 lot). Une sonde volontairement naïve (croisement de
moyennes sur barres de 5 minutes agrégées par le moteur) dont **chaque entrée passe par le Risk Engine de Trading OS** (`evaluate_risk_state`,
`risk_allowance`) **et par son dimensionnement** (`size_position`) avant qu'un ordre n'existe. Ordres bracket (stop et cible).

| Mesure | v1.231.0 | v2.0.0rc9 |
|---|---|---|
| Installation Windows / Python 3.14 | oui | oui |
| Durée du backtest (432 000 cotations) | 6,3 s (≈ 68 600 cot./s) | **0,8 s (≈ 575 000 cot./s)** |
| Démarrage complet à froid / à chaud | 347 s / 10 s (le premier lancement compile les modules et passe l'antivirus) | ≈ 3 s à chaud |
| Entrées autorisées, positions, ordres | 13, 13, 40 | 13, 13, 40 |
| Tailles choisies par Trading OS | 15 à 25 oz (0,15 à 0,25 lot), jamais par la stratégie | idem |
| Perte journalière resserrée à 0,5 % | 7 entrées, **21 refusées** « Daily loss guard » | identique |
| Deux lancements identiques | — | solde final identique au centime |
| Portage du code de la v1 vers la v2 | — | imports à plat, `StrategyConfig` n'est plus héritable, quotes construites autrement, modèle de frais obligatoire, méthodes renommées (`is_net_flat`, `cache.quote`) |

Ce que l'essai **ne** prouve **pas** : rien sur une stratégie, rien sur des données réelles, rien sur le live. La v2 journalise une
exception levée dans `on_bar` puis **continue** la simulation, sans arrêter la stratégie : le runtime de Trading OS devra la remonter comme
un défaut (lot G).

### 1.4 Décision
**NautilusTrader v2, version épinglée exactement** (`2.0.0rc9` aujourd'hui, la 2.0.0 finale dès sa sortie), derrière **une seule frontière**
dans Trading OS (`trading_os/platform/engine/`). Cette frontière convertit nos spécifications d'instrument, dimensionne et contrôle par
notre risque, et construit les moteurs. Le reste du code n'importe Nautilus que dans les stratégies elles-mêmes. Un test de contrat
(l'essai ci-dessus, en test) doit passer à chaque montée de version. La v1 n'est pas retenue : elle ne reçoit plus que des correctifs de
sécurité critiques.

## 2. Données de marché

| Besoin | Candidats | Recommandation |
|---|---|---|
| Stockage des ticks, cotations et barres de recherche | **ParquetDataCatalog de Nautilus** (Parquet et Arrow, requêtes SQL via DataFusion, local ou S3) ; ArcticDB (**BUSL-1.1** : l'usage en production exige une licence) ; QuestDB (Apache-2.0, doublonne TimescaleDB) ; TimescaleDB (déjà là) | **Catalogue Nautilus** pour les données volumineuses de recherche. **TimescaleDB** reste pour le transactionnel et le live. Il n'y a pas de versionnage natif : nous ajoutons un manifeste (source, période, empreinte SHA-256 des fichiers) |
| Préparation et contrôle qualité | **Polars** (MIT), **PyArrow** (Apache-2.0), pandas (déjà présent via Nautilus) | Polars pour les contrôles (trous, doublons, spreads aberrants, fuseau), PyArrow pour les échanges |
| Requêtes ad hoc | DuckDB (MIT) | Pas maintenant : le catalogue a déjà son moteur SQL |
| Sources | MT5 (`copy_ticks_range`, `copy_rates_range`, paquet MetaTrader5, MIT), import CSV/Parquet ; yfinance (Apache-2.0, mais pas de CFD XAUUSD et des conditions d'usage Yahoo) | MT5 et fichiers ; yfinance non retenu |
| Versionnage des jeux | DVC (Apache-2.0) | Pas maintenant : manifeste et empreinte suffisent pour un poste unique |

## 3. Optimisation, robustesse, suivi d'expériences

| Besoin | Candidats | Recommandation |
|---|---|---|
| Optimisation (grille, aléatoire, bayésienne, multi-objectif) | **Optuna 5.1.0** (MIT) : TPE, GP, NSGA-II/III, front de Pareto, stockage PostgreSQL ; Nautilus n'optimise pas lui-même | **Optuna**, stockage dans PostgreSQL (schéma `research`) |
| Walk-forward, Monte Carlo, sensibilité, stabilité | Aucune bibliothèque mûre et neutre ; le dépôt a déjà un Monte Carlo par blocs (ADR 0026) | **Développement interne**, fonctions pures testées, réutilisant le Monte Carlo existant |
| Suivi d'expériences | MLflow 3.18 (Apache-2.0, lourd : Flask, scikit-learn, scipy, serveur pour l'interface) ; tables maison | **Tables maison** (schéma `research`) liées aux versions de stratégie, aux jeux et à la partition verrouillée. MLflow est écarté pour l'instant : seconde interface et poids, sans notion de partition verrouillée |
| Statistiques de performance | **Analyseur Nautilus** (34 statistiques, statistiques maison enregistrables) ; quantstats (Apache-2.0, 0.0.x) ; empyrical-reloaded, pyfolio-reloaded (Apache-2.0) | **Nautilus**, plus nos statistiques de robustesse (Sharpe dégonflé, nombre d'essais) |
| Apprentissage automatique | LightGBM, Lightning, FinRL | Pas des dépendances de la plateforme : une stratégie peut les embarquer dans son propre environnement isolé |

## 4. Cockpit et visualisation

| Besoin | Candidats | Recommandation |
|---|---|---|
| Bougies, explorateur de trades | **TradingView lightweight-charts 5.3** (Apache-2.0, **mention obligatoire** dans l'interface et NOTICE) ; Plotly.js 4.3 (MIT, lourd) | **lightweight-charts** |
| Courbes, distributions, cartes de chaleur, comparaisons | **Apache ECharts 6.1** (Apache-2.0, modules importables un par un) ; uPlot (MIT, peu de versions récentes) ; Plotly.js | **ECharts** |
| Rapport hors ligne | Rapport HTML de Nautilus (Plotly) | Gardé comme export, pas comme écran du cockpit |
| Cadre web | Next.js 16 et React 19 (déjà là) | Gardés : aucune raison de changer de cadre |

## 5. Isolation des stratégies importées

| Option | État sur ce poste | Recommandation |
|---|---|---|
| **Conteneurs Docker** (Docker Desktop + WSL2) : `--network none`, système en lecture seule, `--cap-drop ALL`, limites mémoire, CPU et PID, utilisateur non root | Docker est installé | **Retenu** |
| gVisor | Linux seulement ; non documenté sous Docker Desktop | Non |
| Docker Sandboxes (micro-VM) | Récent, problème connu sur Windows avec plusieurs instances | À réévaluer |
| Windows Sandbox | Une seule instance à la fois | Non (incompatible avec des lots de backtests) |
| Isolation renforcée de Docker (ECI) | Exige Docker Business | Non |

## 6. Intégration MT5

| Projet | Licence | Recommandation |
|---|---|---|
| Paquet MetaTrader5 (MetaQuotes) | MIT ; Windows x64, CPython 3.6 à 3.14 | **Gardé** (lectures) |
| Agent MQL5 du dépôt (lien TCP, idempotence, `UNKNOWN`) | interne | **Gardé** : c'est le seul chemin d'ordre éprouvé |
| mt5connect (adaptateur Nautilus) | MIT, version unique **retirée de PyPI**, cible la v1 | Non |
| nautilus_mt5 (Codeberg) | licence non indiquée | À lire comme exemple, sans rien copier (pas de licence) |
| aiomql, mt5linux | MIT | Non (aiomql peut servir de modèle de lecture asynchrone) |
| **Client d'exécution Nautilus maison** vers le cœur de Trading OS | interne | **À construire** (lot G) : c'est l'adaptateur qui relie le runtime Nautilus à notre Execution Engine |

## 7. Agents IA de la plateforme

| Projet | Licence | Recommandation |
|---|---|---|
| Claude Agent SDK (Python) | MIT | Candidat pour le centre des agents (phase F). Avant d'écrire ce code, relire la documentation du SDK (modèles, outils, permissions) |
| Cadres d'agents généralistes | variés | Pas maintenant : les capacités et la frontière financière sont à nous (ADR 0048) |

## 8. Bibliothèques d'indicateurs
`ta` (MIT, dernière version 2023-11) et `pandas-ta` (bêta ; son dépôt GitHub répond 404 le 2026-11-26) ne sont **pas** des dépendances de la
plateforme. Les indicateurs de Nautilus et le contexte existant (`domain/market/analysis/`) suffisent. Une stratégie importée peut apporter
ses propres bibliothèques dans son environnement isolé.

## Non vérifié ou incertain
- Date de la 2.0.0 finale de Nautilus ; ampleur des changements d'ici là.
- Écriture d'un client d'exécution Python complet en v2 : les classes existent (`nautilus_trader.live.clients.ExecutionClient`,
  `ExecutionClientFactory`), mais aucun client n'a encore été écrit ni essayé.
- Paramètres Python exacts du module de swap CFD en v2.
- Taille réelle de l'installation LEAN, une fois décompressée.
- Lecture de la LGPL pour un usage privé non distribué : déduite du texte de la licence, la FAQ GNU était injoignable.
