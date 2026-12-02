# 22 — Essai du client live (lot G2-a), 2026-12-02

**Question** (13 §13, H1 et H2) : peut-on écrire en Python un `DataClient` et un `ExecutionClient` NautilusTrader **v2 `2.0.0rc9`**, les
faire tourner dans un nœud live sous Windows et leur faire porter les ordres du SDK vers un autre processus par un tuyau ? Le simulateur
de Nautilus accepte-t-il des données live pour le `PAPER` ?

**Réponse** : **oui aux deux.** Aucun repli n'est retenu. G2 construit le client live sur `LiveNode`, comme le prévoit 13.

## Ce qui a été éprouvé

Test de contrat `python/tests/integration/platform/test_live_client_contract.py` (3 tests, ≈ 4 s, Windows), avec les clients d'essai de
`python/tests/support/live_pipe.py` et un faux cœur, **processus séparé**, qui parle en lignes JSON sur stdin/stdout
(`tests/support/fake_core_pipe.py`). La stratégie est un vrai `TradingOsStrategy`, et sa porte est celle du lot C7.

| Scénario | Résultat |
|---|---|
| H1 : entrée avec cible | la liste d'ordres (entrée au marché, stop, cible) passe par le tuyau ; le faux cœur accepte et remplit l'entrée ; la position s'ouvre ; à la sortie, un ordre de clôture passe et les deux enfants sont annulés. Ordres : 2 `FILLED`, 2 `CANCELED`. |
| H1 : entrée sans cible (plan de sortie) | essayée pendant l'essai (pas dans le test) : entrée au marché, stop posé au remplissage, sortie et annulation du stop. |
| H1 : refus du cœur | la porte locale approuve (aperçu), le faux cœur refuse : la stratégie reçoit `OrderRejected` avec la raison du cœur (`risk:open_risk_too_high`) ; aucune position. |
| H2 : `PAPER` | même stratégie, exécution par le client `Sandbox` de Nautilus, sur les cotations du tuyau. Remplissage, position, sortie. **Aucun ordre n'est envoyé au cœur.** |
| Cohabitation | les nœuds live et les backtests tournent dans un même processus de test (25 tests de la plateforme ensemble). |
| Porte C7 en live | dans l'essai, une 2ᵉ entrée a été refusée avant tout envoi (`check:correlated_exposure_too_high`) parce que la vue du compte voyait la 1ʳᵉ position et son stop. |

## Ce que l'essai a appris de rc9 (pour G2)

- Le rappel de cotation d'une stratégie est **`on_quote`** (et non `on_quote_tick`).
- `LiveNode.builder(nom, TraderId, Environment.LIVE)`, puis `add_data_client(nom, fabrique, DataClientConfig())` et
  `add_exec_client(...)`. Les fabriques peuvent être des **instances**, ce qui permet un tuyau par nœud.
- Le client paper s'ajoute par `add_simulated_exec_client("SANDBOX", SandboxExecutionClientFactory(), config)`. Le nom doit être celui de
  la fabrique, et la configuration exige un **modèle de frais explicite** (même nul).
- `SubmitOrderList.order_list.client_order_ids()` est une **méthode**. Les ordres se lisent dans le cache du client.
- Le compte vient de `generate_account_state(...)` à la connexion. `EngineAccountView` lit ensuite le portefeuille du nœud sans
  changement.
- `_generate_mass_status` renvoie `None` dans l'essai, d'où l'avertissement « No mass status available ». **La réconciliation au
  démarrage est à écrire en G2** : rapports d'ordres et de positions venus du cœur.
- `with_delay_post_stop_secs(0)` évite 10 s d'attente à l'arrêt.
- La bannière du moteur affiche « panic: abort » : une **panique Rust tue le processus entier**. Cela confirme qu'il faut un hôte par
  processus (ADR 0051), surveillé et relancé par le cœur.

## Ce qui n'est pas éprouvé (reste à G1 et G2)

- Le vrai protocole d'hôte (15 §3), les messages définitifs, le battement de cœur et la reprise après la mort de l'hôte.
- La décision consommée, la taille réduite (`order.updated`), `UNKNOWN` sans renvoi, la réconciliation.
- Le remplissage d'un stop ou d'une cible par le cœur (le faux cœur les laisse au repos).
- Les longues durées, la charge, le comportement après veille du poste.
- Tout vrai terminal ou courtier : rien de cet essai ne parle à MetaTrader.
