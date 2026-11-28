# ADR 0053 — Chaîne d'ordre multi-stratégies : aperçu, décision qui fait foi, portefeuille

Date : 2026-11-26. Statut : **accepté** au titre du mandat technique de la directive « Conception intégrale » ; ne change aucune règle de
risque ni aucune valeur de limite. Complète les ADR 0007, 0023, 0033, 0036, 0046 et 0049. Détail : `13` §7–§8, `15` §1.10–§1.12 et §4.

## Contexte
Avec plusieurs stratégies dans des hôtes séparés, il faut dire qui décide de la taille, comment une décision du cœur revient dans le moteur
de la stratégie, comment deux stratégies se partagent un compte, et ce que garde le noyau quand un hôte disparaît.

## Décision
1. **Deux temps.** La stratégie obtient un **aperçu** (la même fonction `decide` du noyau, sur la vue du compte que le cœur lui pousse) ;
   le cœur prend la **décision qui fait foi**. La taille qui fait foi est inférieure ou égale à l'aperçu ; si elle est inférieure, l'hôte
   reçoit `order.updated` avant tout remplissage. Un refus revient comme `OrderRejected` avec son code.
2. **Une décision, une commande.** Une commande `OPEN` cite une `RiskDecision` approuvée, non expirée, du même déploiement, **non encore
   consommée** ; la décision est marquée consommée dans la même transaction que la commande `PENDING`.
3. **Cinq niveaux, un minimum.** Risque accepté = minimum (allocation de la stratégie, compte, fournisseur, portefeuille) × fraction
   demandée par la stratégie (≤ 1). Rien ne peut agrandir une taille ; une donnée manquante est un refus.
4. **Le portefeuille est du noyau** (`domain/portfolio/`) : budget de risque ouvert agrégé, exposition par instrument et par direction,
   conflit (une intention opposée à un autre déploiement sur le même instrument et le même compte est refusée par défaut,
   `portfolio:opposing_intent`), priorité à budget insuffisant.
5. **Le noyau interroge les déploiements par un port** (`DeploymentGate`) qu'il définit ; une réponse absente vaut refus.
6. **Propriété des positions** par la commande qui les a ouvertes (`deployment_id`) ; un déploiement ne modifie ou ne ferme que ses
   positions, sauf geste humain ou Guardian. Les positions restent gérées par le Position Manager et le Guardian quand un hôte s'arrête.
7. **Aucun remplissage simulé dans le journal d'un compte** : une commande liée à un déploiement exige un déploiement `DEMO` ou `LIVE` du
   même compte (déclencheur en base) ; les remplissages `PAPER` vont dans `research.paper_fill`.
8. **Jamais deux pilotes sur un compte** pendant la bascule de S01 (`20` §3.2).

## Conséquences
- Lots C7 (décision complète dans l'aperçu), G2 (pont, migration `0011`), G3 (portefeuille, déploiements).
- Le Risk Engine reste le point de contrôle unique (ADR 0007) ; l'invariant « aucun `OPEN` sans `RiskDecision` » est étendu, pas remplacé.
