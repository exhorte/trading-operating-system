# ADR 0052 — Principaux, capacités et geste humain renforcé

Date : 2026-11-26. Statut : **accepté pour le modèle** (mandat technique de la directive « Conception intégrale ») ; **mécanisme du
geste renforcé tranché par Exhorte le 2026-11-28 : la phrase secrète seule** (pas de WebAuthn pour l'instant). Précise l'ADR 0048
(comment la frontière de l'argent est tenue) et l'ADR 0013 (accès au cœur). Détail : `docs/strategy-platform/19_SECURITY_AND_GOVERNANCE_ARCHITECTURE.md`.

## Contexte
L'ADR 0048 veut une frontière financière tenue par le code, pas par une consigne. La migration `0007` la tient en base par deux rôles sans
connexion, mais rien ne relie encore ces rôles à l'API : le cœur se connecte en propriétaire et le jeton du cockpit ouvre tout. Un agent,
ou Claude Code, qui lirait ce jeton pourrait approuver une version ou accorder une autorisation.

## Décision
1. **Chaque appel a un principal typé** : `human`, `agent:<id>`, `service:<nom>`. Les hôtes de stratégie n'ont pas de principal réseau :
   leur identité est leur tuyau (ADR 0051).
2. **Chaque opération de l'API exige une capacité** déclarée (`x-capability`) ; un test vérifie qu'aucune n'en manque. Le catalogue est
   celui de 19 §3.
3. **Liste de refus codée en dur pour les agents**, tenue deux fois (code de `governance/` et déclencheur en base) : `strategy:approve`,
   `strategy:retire`, `strategy:license:declare`, `data:partition:declare`, `research:final_test`, `deploy:broker:operate`, `authorize:*`,
   `finance:*` (sauf `read:finance`), `agents:manage`, `governance:*`. L'ouvrir est un changement de code et d'ADR.
4. **Défense en profondeur** : une requête d'agent s'exécute sous `SET LOCAL ROLE tradingos_agent` ; un worker se connecte sous un rôle
   membre de `tradingos_research`. Les verrous de `0007` s'appliquent ainsi au système réel.
5. **Geste humain renforcé** pour approuver une version, accorder une autorisation `DEMO` ou `LIVE`, démarrer ou reprendre un
   déploiement `LIVE`, changer une règle de risque ou de compte, reprendre après `HALTED`, émettre un jeton. La preuve est
   liée à l'acte (empreinte), expire en 120 s, ne sert qu'une fois, et est journalisée. **Jamais pour un arrêt** : `HALTED`, suspendre,
   arrêter, révoquer, fermer tout passent sans geste.
6. **Par défaut, aucun agent n'accorde d'autorisation, même `DEMO`** (plus strict que 09 §6). Exhorte peut rouvrir ce droit.
7. Les jetons d'agents sont hachés en base, avec échéance et révocation ; chaque appel d'un agent est journalisé par le cœur
   (`agent_action`), jamais par l'agent.

## Conséquences
- Lot C6 (gouvernance, migration `0009`), avant K1 et G3.
- Le cockpit gagne un dialogue de geste (18 §6.3).
- **Décision d'Exhorte (2026-11-28) : phrase secrète seule.** Elle est hachée avec `scrypt` (bibliothèque standard de Python, sel
  aléatoire, paramètres dans le hachage), jamais écrite dans `.env`, jamais saisie par un agent ; cinq refus en quinze minutes bloquent le
  geste. La recommandation précédente (WebAuthn avec Windows Hello) est écartée pour l'instant : l'ajouter plus tard est un nouvel ADR, le
  modèle (`human_gesture`, liaison à l'acte) ne change pas. L'essai H6 n'a plus d'objet.
- Limite assumée : une phrase secrète se vole (enregistreur de frappe, écran observé) ; elle protège contre un agent ou un script qui
  aurait le jeton du cockpit, pas contre un logiciel malveillant installé sous le compte Windows d'Exhorte (19 §1).
