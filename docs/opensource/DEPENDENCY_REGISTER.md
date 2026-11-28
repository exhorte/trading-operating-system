# Registre des dépendances externes

Mis à jour le 2026-11-26. Une ligne par composant **externe** que la plateforme adopte (directive §4.4).
Les dépendances historiques du cœur (FastAPI, pydantic, psycopg, MetaTrader5…) sont déclarées dans `python/pyproject.toml`.
Ce registre ne reprend que ce que la transformation **ajoute**, ou ce qui touche une décision de licence.

Ce que chaque colonne veut dire :
- **Fichiers repris** : du code copié dans le dépôt. Aujourd'hui il n'y en a **aucun** : tout passe par le gestionnaire de paquets.
- **Modifications** : un correctif appliqué au composant. Aucun aujourd'hui.

## Adoptés

| Nom | Dépôt | Version | Commit | Licence | Auteur | Dépendances notables | Fichiers repris | Modifications | Obligations si redistribution | Compatibilité | Risques |
|---|---|---|---|---|---|---|---|---|---|---|---|
| nautilus_trader | github.com/nautechsystems/nautilus_trader | **2.0.0rc9** (épinglée exactement) | `da6b57aefdd62b44f675e434ffcfefca7f4025dd` | LGPL-3.0-or-later | Nautech Systems | numpy, pandas (fournis), extension native Rust | aucun | aucune | Fournir le texte LGPL ; permettre de remplacer la bibliothèque ; publier nos éventuelles modifications **de la bibliothèque** (pas de notre code) | Python ≥ 3.13 ; wheel Windows x64 vérifié | API instable jusqu'à la 2.0 finale → frontière unique + test de contrat ; projet piloté par une société (risque de changement de licence : faible, à surveiller) |
| optuna | github.com/optuna/optuna | 5.1.0 | `aee308aaee8ef65e32143158d1acdddaa85ff950` | MIT | Preferred Networks et contributeurs | sqlalchemy, alembic, colorlog, tqdm, PyYAML | aucun | aucune | Garder la notice MIT | Python ≥ 3.10 ; stockage PostgreSQL | Faible |
| polars | github.com/pola-rs/polars | 2.2.0 | `08b2814ce6386c0efe0fea512912353f42a8b7b6` (tag `py-2.2.0`) | MIT | Ritchie Vink et contributeurs | polars-runtime-32 | aucun | aucune | Notice MIT | Python ≥ 3.11 | Faible |
| pyarrow | github.com/apache/arrow | 26.0.1 | `dff77c5d4dced6be5209a6299b7cebe6131125e3` | Apache-2.0 | Apache Software Foundation | numpy | aucun | aucune | Garder LICENSE et NOTICE | wheel Windows cp314 vérifié | Faible |
| lightweight-charts (cockpit, lot H) | github.com/tradingview/lightweight-charts | 5.3.0 (à installer au lot H) | `0bad38a070220e6315aa779bb80483fe97cf6d1b` | Apache-2.0 | TradingView, Inc. | aucune | aucun | aucune | NOTICE, **et mention visible « TradingView » avec lien dans l'interface** (exigée par sa NOTICE) | React 19 / Next 16 : à vérifier au lot H | Faible ; l'attribution est à ne pas oublier |
| echarts (cockpit, lot H) | github.com/apache/echarts | 6.1.0 (à installer au lot H) | `c5a48f5f97d23e5379720870b8444cd05b50ffb4` | Apache-2.0 | Apache Software Foundation | zrender | aucun | aucune | LICENSE et NOTICE | importation modulaire | Faible |

## Envisagés plus tard (non installés)

| Nom | Licence | Pourquoi plus tard |
|---|---|---|
| claude-agent-sdk (Python) | MIT | Centre des agents, phase F |
| jesse | MIT | Adaptateur d'import des stratégies Jesse (priorité 2) |
| backtrader | GPL-3.0 | Adaptateur d'import (priorité 3) : installé **seulement dans le conteneur isolé** d'une stratégie Backtrader, jamais dans le cœur |
| freqtrade | GPL-3.0 | Adaptateur d'import (priorité 4), même règle que Backtrader |
| mlflow | Apache-2.0 | Seulement si les tables `research` ne suffisent plus |
| duckdb | MIT | Seulement si les requêtes du catalogue ne suffisent plus |
| ~~webauthn (py_webauthn)~~ | — | **Écarté le 2026-11-28** : geste renforcé par phrase secrète seule (ADR 0052) |
| ~~argon2-cffi~~ | — | **Écarté** : `hashlib.scrypt` de la bibliothèque standard (lot C6) |
| ~~python-ulid~~ | — | **Écarté** : fonction interne `shared/ids.new_ulid` (lot C5) |
| jsdom (cockpit, développement) | MIT (à vérifier) | Tests de quelques composants, lot H0 |

Écart à corriger au lot C5 : `pandas` est importé par `platform/engine/backtest.py` mais n'est pas déclaré dans l'extra `platform` (il
vient aujourd'hui de Nautilus) ; le déclarer à la version installée (`3.1.1`).

## Écartés pour raison de licence
ArcticDB (BUSL-1.1), backtesting.py (AGPL-3.0), vectorbt (Commons Clause), VectorBT PRO (propriétaire), nautilus_mt5 (pas de licence).
Le détail est dans [LICENSE_COMPLIANCE.md](LICENSE_COMPLIANCE.md).
