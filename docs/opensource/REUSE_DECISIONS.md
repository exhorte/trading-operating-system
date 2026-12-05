# Décisions de réutilisation

Mis à jour le 2026-11-26. Pour chaque besoin important : ce qui existe ailleurs, la décision, et pourquoi (directive §4.2).
Les types de décision sont ceux de la directive : intégration directe, dépendance, adaptateur, wrapper, extension, réutilisation partielle,
réimplémentation, développement interne.

| Besoin | Décision | Ce qui est réutilisé | Pourquoi |
|---|---|---|---|
| Moteur de backtest à événements | **Dépendance** NautilusTrader v2, derrière un **wrapper** unique (`trading_os/platform/engine/`) | Moteur, carnet L1, ordres conditionnels, modèles de remplissage, frais et latence, swap CFD, analyseur | Ni réécrire un moteur, ni garder un banc qui ne simule qu'une stratégie en R. 8 fois plus rapide que la v1 sur l'essai |
| Contrat de stratégie | **Extension** : la classe `Strategy` de Nautilus, plus une classe de base Trading OS qui impose de passer par une intention | Cycle de vie, abonnements, horloge, cache et ordres de Nautilus | Pas de seconde abstraction concurrente. Notre ajout se limite à la règle : la stratégie dit où entrer et où se protéger, **Trading OS dit combien** |
| Risque, dimensionnement, règles du fournisseur, Guardian | **Développement interne gardé** (code existant, testé) | `domain/risk`, `domain/providers`, `domain/accounts`, Guardian | Nautilus n'a pas de point d'extension pour un contrôle pré-trade maison, et ses contrôles (précision, notionnel, débit) ne connaissent ni les pertes journalières, ni la grille, ni FTMO |
| Exécution vers MT5, idempotence, `UNKNOWN`, réconciliation | **Développement interne gardé**, relié au runtime Nautilus par un **adaptateur** (client d'exécution) | Exécution, résolution par trace, agent MQL5 | C'est le seul chemin d'ordre éprouvé face au courtier ; aucun adaptateur MT5 fiable n'existe |
| Données historiques volumineuses | **Intégration directe** de pyarrow/Parquet (un fichier par jour UTC) plus un manifeste interne ; le `ParquetDataCatalog` de Nautilus n'est plus écrit par le Data Center (écart du lot E1, 2026-12-04) | Format, compression, lecture par colonnes | Écrire le catalogue Nautilus obligerait le Data Center à importer Nautilus, hors de la frontière de l'ADR 0050 ; le moteur (E2) convertit les jours lus en objets Nautilus |
| Données live et transactionnelles | **Gardé** : TimescaleDB | Tables existantes, migrations | Déjà en place et migré |
| Préparation et qualité des données | **Dépendance** Polars et PyArrow | Lecture, contrôles, conversions | Rapide et sans copier de code |
| Optimisation | **Dépendance** Optuna (stockage PostgreSQL) | Samplers, multi-objectif, élagage | Mûr, licence MIT, rien à réécrire |
| Walk-forward, Monte Carlo, sensibilité, partition verrouillée | **Développement interne** (fonctions pures) | Le Monte Carlo par blocs de l'ADR 0026 | Aucune bibliothèque neutre ne gère la partition finale verrouillée et le compte des essais comme nous en avons besoin |
| Suivi d'expériences | **Développement interne** (schéma `research`) | — | MLflow ajouterait une seconde interface et un serveur, sans notion de partition verrouillée |
| Statistiques de performance | **Intégration directe** de l'analyseur Nautilus, plus des statistiques internes de robustesse | 34 statistiques | Déjà calculées par le moteur |
| Graphiques du cockpit | **Dépendances** lightweight-charts (bougies) et ECharts (analyses) | Rendu | Deux bibliothèques pour deux besoins distincts ; pas une troisième |
| Isolation du code importé | **Intégration** Docker (réglages durs) | Conteneurs | Disponible sur ce poste ; gVisor et Windows Sandbox ne conviennent pas |
| Import de stratégies Jesse, Backtrader, Freqtrade | **Adaptateurs**, l'un après l'autre et seulement quand une vraie stratégie le demande | Les bibliothèques d'origine, dans le conteneur de la stratégie | Ne pas faire entrer de force tous les cadres dans un contrat inadapté ; une incompatibilité est signalée, pas cachée |
| LEAN | **Rejeté** | — | Pile .NET, Python 3.11 figé, pas de MT5 |
| Agents IA intégrés | **Dépendance** probable : Claude Agent SDK (phase F) ; capacités et frontière financière en interne | — | La frontière financière se tient dans notre code, pas dans un cadre d'agents |

### Ajouts du 2026-11-26 (conception intégrale, documents 13 à 21)

Échelle de décision demandée par la mission : réutilisation directe · adaptation · fork · extraction d'un module · inspiration seulement ·
import dans un bac à sable · rejet.

| Besoin | Décision | Composant | Frontière d'intégration | Pourquoi |
|---|---|---|---|---|
| File de travaux (backtests, études, imports) | **Développement interne** sur PostgreSQL (`SKIP LOCKED`, `NOTIFY`) ; **rejet** de Celery, RQ, Dramatiq, Redis, RabbitMQ | — | `runtime/jobs/` | quelques dizaines de travaux par heure sur un poste : un service de plus à exploiter pour rien ; la base est déjà là et sauvegardée |
| Bus d'événements entre processus | **Rejet** d'un courtier (Kafka, NATS, Redis Streams) | — | tuyaux + `NOTIFY` (ADR 0051) | même raison ; à revoir au-delà d'une machine |
| Suivi d'expériences | **Rejet** de MLflow (gardé en réserve) | — | schéma `research` | seconde interface et serveur, sans partition verrouillée |
| Versionnement des jeux | **Rejet** de DVC (gardé en réserve) | — | manifeste + empreinte (`research.dataset`) | un poste, des jeux immuables : l'empreinte suffit |
| Plateforme de référence | **Inspiration seulement** : QuantConnect LEAN (séparation recherche / live, objets d'algorithme), Freqtrade (hyperopt, analyses lookahead/récursive), Jesse (lisibilité des stratégies) | — | aucune dépendance | les bons motifs, sans leur pile |
| Stratégies Jesse / Backtrader / Freqtrade de l'utilisateur | **Import dans un bac à sable** par adaptateur (D5…), bibliothèque d'origine dans le conteneur seulement | jesse (MIT), backtrader, freqtrade (GPL-3.0) | `platform/strategies/adapters/` + conteneur | ne pas faire entrer de force un autre cadre ; la GPL reste dans le conteneur |
| FinRL / FinRL-Meta | **Rejet** comme dépendance de la plateforme ; une stratégie peut l'embarquer dans son conteneur | — | conteneur de la stratégie | apprentissage par renforcement hors du besoin du noyau ; dépendances lourdes |
| Rapport HTML hors ligne | **Réutilisation directe** du rapport de Nautilus (Plotly) comme export | Nautilus | `report.render` | déjà produit par le moteur |
| Graphiques du cockpit | **Réutilisation directe** (inchangé) | lightweight-charts, ECharts ; **Plotly.js rejeté** dans le cockpit (poids) | `components/charts/` | deux besoins, deux bibliothèques |
| Isolation du code importé | **Réutilisation directe** de Docker, profil durci interne | Docker Desktop | `infrastructure/docker/` | 19 §6 |
| Geste humain renforcé | **Réutilisation directe de la bibliothèque standard** : `hashlib.scrypt` (KDF éprouvée, OpenSSL) pour la phrase secrète, `secrets` pour les jetons. **Rejet** de `webauthn` (Exhorte a choisi la phrase secrète seule, 2026-11-28) et d'`argon2-cffi` (une dépendance de plus pour un gain marginal sur un poste unique) | — | `governance/passphrase.py`, `governance/tokens.py` | ne pas écrire de cryptographie : on n'appelle que des primitives de la bibliothèque standard |
| Identifiants triables | **Dépendance** légère `python-ulid` ou fonction interne de 20 lignes | — | `shared/ids.py` | choix au lot C5 ; la fonction interne évite une dépendance |
| Secrets | **Réutilisation directe** de `keyring` (déjà dépendance du cœur) vers le Gestionnaire d'identifiants Windows | keyring | `infrastructure/security/` | déjà là |
| Tests de composants du cockpit | **Dépendances de développement** `jsdom` 31 et `@testing-library/react` 16 (MIT, lot H0), pour quelques composants seulement | jsdom, Testing Library | `vitest.config.ts` | 18 §9.1 |
| Validation d'une configuration contre le schéma d'une version (lot D1) | **Dépendance** `jsonschema` (MIT), déclarée directement (elle n'était là que par `mcp`) ; **rejet** de la validation par le modèle Pydantic dans le cœur (il faudrait importer le code de la stratégie) | jsonschema | `platform/strategies/registry.py` | le schéma stocké suffit pour les bornes et les types, sans exécuter de code ; les règles qui lient plusieurs paramètres sont vérifiées quand un run charge le modèle |
| Client d'exécution vers MT5 dans Nautilus | **Développement interne** (`TradingOsExecutionClient`) ; **rejet** de mt5connect, nautilus_mt5 | — | `platform/engine/live/` | seul le cœur parle au courtier (ADR 0046) |
