# ADR 0050 — Moteur principal : NautilusTrader v2, derrière une seule frontière

Date : 2026-11-26. Statut : **accepté** (directive du 2026-11-26, §4 et §9 ; consigne d'Exhorte : « ne pas conserver le moteur actuel par
défaut […] choisir un moteur principal, puis intégrer les autres à travers des adaptateurs »). Preuves :
`docs/opensource/OPEN_SOURCE_ECOSYSTEM_RESEARCH.md` (§1) et `python/spikes/nautilus_xauusd/`.

## Contexte
Le banc maison (ADR 0026) simule une seule stratégie, en R, sans cotations bid/ask ni portefeuille ni live. Les candidats comparés sont
NautilusTrader, LEAN, Freqtrade, Jesse, Backtrader, vectorbt, backtesting.py, zipline, Lumibot, hftbacktest, barter-rs, bt et QSTrader.
Ils sont comparés dans le rapport.

- **LEAN** est solide, mais impose .NET, un Python figé en 3.11 et une image de 14 Go, et n'a pas de MT5.
- **Freqtrade et Jesse** ne traitent que la crypto. **Backtrader** est inactif depuis 2024.

Essai du 2026-11-26 sur ce poste, sur des cotations synthétiques de l'or :
- la v1.231 (dernière 1.x, en fin de vie) et la v2.0.0rc9 s'installent toutes les deux sous Windows et Python 3.14 ;
- la v2 est **8 fois plus rapide** (0,8 s contre 6,3 s pour 432 000 cotations) ;
- les résultats sont identiques d'un lancement à l'autre ;
- le Risk Engine et le dimensionnement de Trading OS décident à l'intérieur de Nautilus (21 entrées refusées par le verrou de perte
  journalière).

## Décision
1. **NautilusTrader v2 est le moteur principal** : backtest, simulation, paper, et runtime des stratégies en démo et en live. Les
   stratégies sont des stratégies Nautilus qui héritent de `TradingOsStrategy`.
2. **Version épinglée exactement** : `nautilus_trader==2.0.0rc9`, puis la 2.0.0 finale dès sa sortie. Toute montée de version est un lot à
   part, qui doit faire passer le test de contrat (l'essai, devenu test).
3. **Une seule frontière** : `trading_os/platform/engine/`. Elle convertit nos spécifications d'instrument (lots ↔ unités), appelle notre
   porte de risque et de dimensionnement, construit les moteurs et écrit le manifeste de reproductibilité. En dehors d'elle, seuls les
   stratégies et leurs tests importent `nautilus_trader`. Un test d'architecture le vérifie.
4. **Trading OS garde l'autorité financière** :
   - Nautilus n'a pas de point d'extension pour un contrôle pré-trade maison, et ses contrôles (précision, débit, notionnel) ne
     connaissent ni les pertes journalières, ni la grille, ni les règles FTMO ;
   - en live, le client d'exécution `TradingOsExecutionClient` transmet au cœur, dont la décision de risque fait foi ;
   - l'exécution vers MT5 (idempotence, `UNKNOWN`, réconciliation, agent MQL5) est gardée.
5. **Les autres cadres** n'entrent que par des adaptateurs d'import : Jesse (MIT), puis Backtrader et Freqtrade (GPL-3.0, seulement dans le
   conteneur de la stratégie). Un adaptateur est construit seulement quand une vraie stratégie le demande. LEAN, vectorbt, backtesting.py et
   ArcticDB sont écartés (raisons dans le rapport).
6. **Données** : le `ParquetDataCatalog` de Nautilus pour la recherche, avec un manifeste interne (provenance, empreinte) ; TimescaleDB
   pour le transactionnel.
7. **Défaut R16, constaté le 2026-11-25.** Le worker de lecture a relancé `terminal64.exe` sans l'agent. Le gestionnaire MT5 de la
   plateforme doit posséder le cycle de vie du terminal ; un worker de lecture ne doit jamais en lancer un (lot G4). Cela complète l'ADR
   0037.

## Conséquences
- `python/pyproject.toml` gagne un extra `platform` (`nautilus_trader`, `optuna`, `polars`, `pyarrow`). La plateforme exige Python ≥ 3.13
  (la v2 ne prend plus 3.12).
- Ce qui diffère de la v1 (imports à plat, `StrategyConfig` non héritable, modèle de frais obligatoire, exceptions de rappel journalisées
  sans arrêt) est noté dans le rapport. Le superviseur doit remonter une exception de stratégie comme un défaut.
- Risque assumé : l'API changera d'ici la 2.0 finale. La frontière unique et l'épinglage le contiennent.
