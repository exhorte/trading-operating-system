# Instructions Claude

Depuis l'ADR 0046 (2026-11-26), ce dépôt est une **plateforme de développement, de recherche, de test et d'exécution de stratégies
algorithmiques**. Une stratégie apporte sa logique ; Trading OS fournit les données, le runtime, le portefeuille, le risque, le
dimensionnement, les ordres, l'exécution vers MT5, la surveillance, le journal, la réconciliation et la sécurité.

## Avant toute implémentation

1. Lire `AGENTS.md` et garder l'avertissement Next.js actif.
2. Lire `docs/strategy-platform/09_TARGET_ARCHITECTURE_V2.md` (la cible) et `10_MIGRATION_PLAN_V2.md` (les lots et leur état).
3. Lire les ADR 0046 à 0050, puis les ADR que le lot touche (`context/adr/`, index dans `README.md` ; un ADR remplacé porte un bandeau en tête).
4. Lire `context/project/session-log.md` (dernières sessions, ADR 0008) et `context/project/state.md` (instantané).
5. Pour les choix de bibliothèques et de licences : `docs/opensource/`.
6. Lire le code d'ancrage avant d'écrire : `python/trading_os/domain/` (risque, exécution, positions, comptes, fournisseurs, analyse),
   `services/`, `infrastructure/` sont écrits et testés. **Le piège le plus fréquent reste de réécrire ce qui existe.**

## Direction

- **Un moteur principal, NautilusTrader v2** (`nautilus_trader==2.0.0rc9`, épinglé exactement), derrière la **seule frontière**
  `python/trading_os/platform/engine/` (ADR 0050). Hors de cette frontière, seuls les stratégies et leurs tests importent Nautilus. Les autres
  cadres (Jesse, Backtrader, Freqtrade) n'entrent que par des adaptateurs d'import, quand une vraie stratégie le demande. Ne pas ajouter de
  moteur, de base ou de bibliothèque de graphiques sans passer par `docs/opensource/REUSE_DECISIONS.md`.
- **Le Risk Engine de Trading OS est le point de contrôle unique** (ADR 0007). Une stratégie hérite de `TradingOsStrategy` et appelle
  `enter(side, stop, target)` : elle dit où entrer et où se protéger, **Trading OS dit combien**. En live, le cœur refait la décision de
  risque et elle fait foi ; une taille peut être réduite ou refusée, jamais agrandie. Seul le cœur parle au courtier.
- **Garanties non négociables** : isolation des comptes, règles du fournisseur (ADR 0036), idempotence, `UNKNOWN` jamais rejoué,
  réconciliation, gestion des positions sous `HALT` (ADR 0033), journal d'audit, secrets jamais exposés.
- **Recherche permise, sous méthode** (ADR 0047) : backtests, comparaisons, optimisation, walk-forward, variantes. La partition
  `FINAL_TEST` est verrouillée et chaque accès est enregistré ; le nombre d'essais figure dans chaque rapport ; tout résultat est
  reproductible (empreintes du code, de la configuration et des données, version du moteur, graine). Ne jamais présenter un résultat de
  backtest comme une preuve de rentabilité.
- **Environnement et autorisation sont deux dimensions** (ADR 0049) : `BACKTEST`, `SIMULATION`, `PAPER`, `DEMO`, `LIVE`. Un déploiement
  `LIVE` exige une autorisation humaine. Sur un compte de courtier, une commande est envoyée ou refusée, jamais « simulée » (ADR 0041).
- **XAUUSD reste le seul instrument activé** en démo et en live ; le code est agnostique de l'instrument (ADR 0046).
- **MT5 n'est pas le cerveau** : un point d'exécution et de télémétrie. L'agent MQL5 du dépôt garde son unique `OrderSend` dans
  `ExecuteOrder`. Ne jamais compiler l'agent dans le dossier du dépôt.
- Pas de martingale, pas de grille, pas de moyenne à la baisse.

## Ce que Claude ne fait jamais (ADR 0048, et limites propres à Claude)

- Aucun ordre, armement ou mode automatique sur un compte **en argent réel** ; aucune autorisation `LIVE` créée.
- Aucune limite de risque d'exploitation changée sans décision explicite et documentée d'Exhorte.
- Aucun mot de passe de courtier vu, saisi, lu ni testé ; le `.env` n'est jamais lu ni affiché.
- Aucun `push`, aucune publication du vault, aucune suppression destructive de la vraie base sans demande explicite de ce geste.
- Pas de ligne `Co-Authored-By` ni d'attribution dans un commit ou une PR : Exhorte en est le seul auteur.

Tout le reste (coder, refactoriser, supprimer du code obsolète après migration, installer, tester, lancer des backtests et des
optimisations, déployer en simulation ou en paper, commits locaux sur une branche de travail) se fait sans demander à chaque pas, et se dit.

## Mode de travail

1. Lire le contexte. 2. Chercher ce qui existe (dans le dépôt, puis dans l'écosystème). 3. Concevoir. 4. Implémenter par lots qui gardent
les tests verts. 5. Vérifier (`context/governance/quality_gates.md`). 6. Mettre à jour le plan de migration (état du lot), `session-log.md`
(une entrée courte), `state.md` si l'instantané change, et les ADR.

Chaque fonctionnalité est qualifiée : implémentée et testée · implémentée mais non validée · partiellement implémentée · non implémentée.
Rien n'est dit « validé sur le live » sans réponse réelle du terminal ou du courtier.

## Histoire

Les accords nommés des ADR 0013 à 0045 (connexion, armement, autonomie, Guardian, banc de validation, feu vert de l'ADR 0042, mode unique de
l'ADR 0044, spécialisation XAUUSD) restent dans `session-log.md` et dans les ADR, comme histoire. Les ADR 0001, 0002, 0005 et 0026 sont
remplacés ; leur texte est gardé.

## Sécurité

Un logiciel de trading peut causer des pertes financières. Ne jamais présenter une logique non testée comme rentable. Tout objectif de
performance est une hypothèse.
