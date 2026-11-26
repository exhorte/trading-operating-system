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
| Données historiques volumineuses | **Intégration directe** du ParquetDataCatalog de Nautilus, plus un manifeste interne | Format, écriture, requêtes | C'est le format que le moteur lit déjà ; il ne lui manque que la provenance et l'empreinte |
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
