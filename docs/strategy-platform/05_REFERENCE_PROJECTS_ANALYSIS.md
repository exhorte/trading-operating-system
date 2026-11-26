# 05 — Analyse des projets de référence

> Phase 0, 2026-11-25 (origin: ai, verified: false).
> **Vérifié le 2026-11-25** par l'API publique de GitHub : licence, langage principal, date du dernier push, archivage (tableau §1).
> **Non vérifié dans cette session** : le détail des architectures (§2) est tiré de la connaissance de ces projets, **pas** d'une relecture
> de leur code ou de leur documentation aujourd'hui. À revérifier sur le dépôt avant toute réutilisation précise (nom de classe, comportement).

## 1. Faits vérifiés

| Projet | Licence (SPDX) | Langage | Dernier push | Archivé |
|---|---|---|---|---|
| jesse-ai/jesse | MIT | Python | 2026-11-23 | non |
| nautechsystems/nautilus_trader | LGPL-3.0 | Rust (+ Python) | 2026-11-25 | non |
| QuantConnect/Lean | Apache-2.0 | C# (+ Python) | 2026-11-25 | non |
| freqtrade/freqtrade | GPL-3.0 | Python | 2026-11-25 | non |
| mementum/backtrader | GPL-3.0 | Python | **2024-08-19** (inactif) | non |
| polakowo/vectorbt | « Other » (NOASSERTION) — connu comme Apache-2.0 + *Commons Clause* | Python | 2026-11-11 | non |

## 2. Projet par projet

### Jesse — le laboratoire de recherche
- **Architecture** : une classe de stratégie par fichier (`should_long`, `should_short`, `go_long`, `go_short`, `update_position`, `should_cancel_entry`),
  `hyperparameters()` déclarés par la stratégie, « routes » (symbole × timeframe × stratégie) en configuration ; backtest sur bougies 1 minute avec
  agrégation des timeframes supérieurs à partir du 1 minute ; métriques et graphiques intégrés ; optimisation (Optuna dans les versions récentes) ;
  interface web locale. Le live est un module à part.
- **À prendre (concepts)** : paramètres déclarés par la stratégie et typés ; agrégation des HTF depuis la plus petite unité (un seul flux, pas de
  lookahead par construction) ; expérience reproductible attachée à une configuration ; ergonomie du tableau de bord de résultats.
- **Limites** : centré crypto (échanges, contrats), aucun MT5, modèle d'ordres simple.
- **Licence** : MIT — réutilisation de code possible avec mention.
- **Décision proposée** : **concepts, réimplémentation**. Aucune dépendance.

### NautilusTrader — la parité backtest/live
- **Architecture** : noyau Rust, API Python ; bus de messages, `Cache`, `DataEngine`, `RiskEngine`, `ExecutionEngine`, clients de données et
  d'exécution par venue ; **même code de stratégie en backtest et en live** ; moteur de backtest avec simulation de venue (matching engine, modèles
  de remplissage, latence) ; réconciliation au démarrage ; persistance d'état.
- **À prendre (concepts)** : ports `DataClient`/`ExecutionClient` interchangeables (→ nos `MarketDataPort`/`ExecutionPort`) ; modèle de
  remplissage déclaré ; réconciliation au démarrage (nous l'avons déjà) ; messages typés entre composants.
- **Limites** : cadre complet avec son propre modèle de domaine (ordres, positions, instruments) qui **remplacerait** le nôtre, éprouvé et sourcé ;
  pas d'adaptateur MT5 officiel connu ; dépendance lourde (binaire Rust/Cython) ; compatibilité Python 3.14 à vérifier.
- **Licence** : LGPL-3.0 — utilisable comme bibliothèque ; modifier la bibliothèque oblige à publier ces modifications.
- **Décision proposée** : **concepts seulement**. L'intégrer reviendrait à reconstruire le cœur autour d'elle, contraire à « ne reconstruis pas ce
  qui fonctionne » et à la propriété des mécanismes critiques.

### QuantConnect LEAN — le cadre d'algorithmes extensible
- **Architecture** : moteur C# (algorithmes en C# ou Python via Python.NET) ; *Algorithm Framework* en étapes — sélection d'univers → *Alpha*
  (insights) → construction de portefeuille → gestion du risque → exécution ; modèles de courtage séparés (frais, remplissage, glissement, marge) ;
  flux de données, *result handler* ; CLI et exécution en conteneurs Docker.
- **À prendre (concepts)** : **modèles de courtage pluggables** (frais / remplissage / glissement / marge comme objets distincts) — exactement le
  besoin du `SimulatedBroker` ; séparation « intention → cible → risque → exécution » (déjà la nôtre : Intent → Risk → Execution) ; résultats
  d'exécution sérialisés et rejouables ; isolation par conteneur.
- **Limites** : pile .NET (le projet l'a quittée, ADR 0016), poids, centré sur ses propres données.
- **Licence** : Apache-2.0 — réutilisation possible avec mention et avis de modification.
- **Décision proposée** : **concepts**, en particulier le découpage des modèles de coûts et d'exécution.

### Freqtrade — l'expérience d'import et la chasse aux biais
- **Architecture** : interface `IStrategy` (indicateurs, entrées et sorties calculés sur un DataFrame pandas, vectorisé) ; configuration JSON ;
  chargement des stratégies par des *resolvers* qui importent le fichier Python **dans le processus** ; `dry-run` ; backtesting ; *hyperopt* ;
  FreqAI ; commandes **`lookahead-analysis`** et **`recursive-analysis`** ; serveur web et FreqUI.
- **À prendre (concepts)** : les deux analyses de biais — rejouer la stratégie sur des données tronquées et comparer les signaux (lookahead),
  et mesurer la dépendance des indicateurs à la longueur d'historique (warm-up) : à **réimplémenter** pour notre moteur événementiel ;
  le `dry-run` comme environnement distinct (→ `SANDBOX`) ; la liste de contrôles avant import.
- **Limites** : stratégies exécutées sans bac à sable (à ne pas imiter) ; centré crypto ; modèle vectorisé différent du nôtre.
- **Licence** : GPL-3.0 — copier du code rendrait notre code dérivé (GPL dès qu'il est distribué). Dépôt privé aujourd'hui, mais à éviter.
- **Décision proposée** : **concepts uniquement, aucune ligne copiée**.

### Backtrader — les abstractions classiques
- **Architecture** : `Cerebro` (orchestrateur), `Strategy.next()`, *lines* et indicateurs, *data feeds*, broker simulé avec schémas de
  commission, *sizers*, *analyzers*, *observers*.
- **À prendre (concepts)** : séparation *sizer* / stratégie (chez nous : le Risk Engine dimensionne, la stratégie n'a pas de volume) ;
  *analyzers* branchés sur un résultat (→ nos métriques calculées après coup, à partir des trades et de l'equity enregistrés).
- **Limites** : **inactif depuis août 2024** (vérifié) ; performances ; GPL-3.0.
- **Décision proposée** : **concepts**, aucune dépendance (projet non maintenu).

### VectorBT — l'analyse vectorisée
- **Architecture** : simulation de portefeuille vectorisée (numpy, numba) à partir de signaux ; grilles de paramètres par *broadcasting* ;
  statistiques et graphiques.
- **À prendre (concepts)** : criblage rapide d'une grille de paramètres et cartes de sensibilité (zones stables) ; statistiques de distribution.
- **Limites** : un moteur vectorisé ne reproduit pas l'exécution événementielle (ordres limites, gestion de position, risque au fil de l'eau) :
  ses chiffres divergeraient de ceux du live ; dépendance à numba (Python 3.14 à vérifier) ; la version PRO est propriétaire.
- **Licence** : Apache-2.0 + *Commons Clause* (interdit de vendre un produit dont la valeur vient du logiciel) — à éviter dans un projet
  qui pourrait un jour être commercialisé (ExponentValue).
- **Décision proposée** : **concepts** ; un éventuel mode « criblage vectorisé » serait marqué non probant et jamais utilisé pour valider.

## 3. Synthèse

| Besoin de la mission | Référence la plus utile | Ce qu'on en tire |
|---|---|---|
| Strategy API, paramètres déclarés | Jesse, Freqtrade | manifeste + schéma de paramètres typé |
| Parité backtest/live | NautilusTrader | ports de données et d'exécution interchangeables |
| Modèles de coûts et d'exécution | LEAN | frais, remplissage, glissement, marge comme objets séparés |
| Prévention des biais | Freqtrade | analyses lookahead et récursive, réimplémentées |
| Analyseurs, sizer séparé | Backtrader | métriques calculées sur le résultat enregistré |
| Sensibilité des paramètres | VectorBT | cartes de zones stables (sur le moteur événementiel) |
| Isolation | LEAN (Docker) | runtimes en conteneurs |

**Règle proposée (D11)** : aucune dépendance à un cadre externe pour les mécanismes critiques ; aucune ligne copiée depuis un projet GPL/LGPL ou
*Commons Clause* ; une réutilisation de code MIT/Apache n'est faite qu'avec mention de la source et de la licence dans le fichier et dans
`context/` ; chaque emprunt de concept est cité dans l'ADR du lot qui le construit.
