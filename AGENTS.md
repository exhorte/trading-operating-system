<!-- BEGIN:nextjs-agent-rules -->
# This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` before writing any code. Heed deprecation notices.
<!-- END:nextjs-agent-rules -->

# Ce projet

Trading OS est une **plateforme de stratégies algorithmiques** : importer, comprendre, configurer, backtester, éprouver, optimiser,
versionner, déployer et superviser des stratégies, sur un seul Risk Engine (ADR 0046).

Avant de coder, lire `.claude/CLAUDE.md`, puis `docs/strategy-platform/09_TARGET_ARCHITECTURE_V2.md` et `10_MIGRATION_PLAN_V2.md`.

Trois règles qui coupent court à la plupart des mauvaises pistes :

- **Un moteur principal : NautilusTrader v2**, version épinglée, derrière la seule frontière `python/trading_os/platform/engine/` (ADR 0050).
  Les autres cadres n'entrent que par des adaptateurs d'import.
- **Toute entrée passe par le Risk Engine de Trading OS** (ADR 0007, 0046), et en live seul le cœur parle au courtier. Une stratégie dit où
  entrer et où se protéger ; Trading OS dit combien.
- **Les agents sont libres sur le code et la recherche, jamais sur l'argent** : aucun ordre réel, aucune autorisation `LIVE`, aucune limite de
  risque d'exploitation, aucun secret (ADR 0048). La recherche suit la partition finale verrouillée (ADR 0047).
