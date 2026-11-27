# ADR 0049 — Environnements de déploiement et niveaux d'autorisation : deux dimensions distinctes

Date : 2026-11-26. Statut : **accepté** (directive du 2026-11-26, §2.3 et §14). **Amende** l'ADR 0041 (le paper trading revient comme
environnement) et l'ADR 0044 (qui reste vrai au niveau du compte).

## Décision
1. **Un déploiement**, c'est une version de stratégie, une configuration, un **environnement**, un compte (pour `DEMO` et `LIVE`), une
   allocation et un statut. On le démarre, le suspend, l'arrête et le redémarre indépendamment des autres.
2. **Les environnements** :

   | Environnement | Données | Exécution |
   |---|---|---|
   | `BACKTEST` | historiques | simulée |
   | `SIMULATION` | rejeu historique au rythme réel | simulée |
   | `PAPER` | live | **simulée**, aucun ordre au courtier |
   | `DEMO` | live | compte démo |
   | `LIVE` | live | compte en argent réel |
3. **L'autorisation est une autre dimension.**
   - `BACKTEST`, `SIMULATION` et `PAPER` n'en demandent aucune.
   - `DEMO` demande une autorisation `DEMO`.
   - `LIVE` demande une autorisation `LIVE` **humaine** : enregistrée, avec échéance, révocable, qu'aucun agent ne peut créer (ADR 0048).
   - Le fonctionnement autonome d'une stratégie en simulation ou en démo ne vaut jamais autorisation réelle.
4. **Ce que garde l'ADR 0041.** Sur un **compte de courtier**, une commande est envoyée ou refusée, jamais « simulée ». Le journal
   d'exécution d'un compte ne contient aucun remplissage simulé. Les remplissages `PAPER` sont rangés dans les tables du déploiement, marqués
   `PAPER`, et ne sont jamais mêlés au journal d'un compte.
5. **Ce que garde l'ADR 0044.**
   - Le compte est `AUTONOMOUS` ou `HALTED`.
   - `HALTED` arrête toute nouvelle entrée de tous les déploiements du compte, et laisse la gestion des positions ouvertes (ADR 0033).
   - Un compte en argent réel ne démarre jamais sans geste humain.

## Conséquences
- Tables `deployment`, `deployment_authorization` et `deployment_event` (schéma `research`, migration `0007`). Les autorisations ne sont
  écrites que par le rôle humain.
- Le cockpit montre pour chaque déploiement son environnement **et** son autorisation, séparément.

## Avancement
- **2026-11-26, lot C4** : les tables `deployment`, `deployment_authorization` et `deployment_event` sont dans la migration `0007` (non appliquée à la vraie base). La base elle-même refuse :
  - un déploiement `DEMO` ou `LIVE` pour une version qui n'est pas `APPROVED` ;
  - un démarrage sans autorisation valide du même niveau ;
  - un changement d'environnement, de version, de configuration ou de compte ;
  - l'édition d'une autorisation (elle se révoque, une fois).
- Reste aux services (lot G3) : l'arrêt d'un déploiement dont l'autorisation expire en cours de route.
