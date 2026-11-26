# ADR 0046 — ADR directeur : Trading OS devient une plateforme de stratégies

Date : 2026-11-26. Statut : **accepté**. Décision d'Exhorte : la directive « Master Directive — Radical Platform Transformation »
(2026-11-26) et ses trois consignes :
- choisir réellement le moteur, quitte à ce qu'un projet externe devienne la fondation ;
- ne pas multiplier les intégrations ;
- ne pas confondre l'autonomie des agents et l'autorité financière.

Sa phrase directrice : « Trading OS ne doit plus être un système auquel on essaie d'adapter des stratégies. Il doit être une plateforme
conçue dès le départ pour accueillir, faire évoluer et exécuter différentes stratégies algorithmiques. »

**Remplace** les ADR 0001 et 0045 (en partie). **Amende** l'ADR 0036. Les ADR 0047 à 0050 en décident les détails.

## Décision
1. **Produit.** Trading OS est une plateforme de développement, de recherche, de test et d'exécution algorithmique. Une stratégie apporte
   sa logique ; la plateforme fournit les données, le runtime, le portefeuille, le risque, le dimensionnement, les ordres, l'exécution, la
   surveillance, le journal, la réconciliation, la reprise et la sécurité.
2. **Les stratégies décident des entrées.** Ce n'est plus un module interdit (ADR 0001). Une stratégie importée, versionnée, testée, puis
   **approuvée par Exhorte** (statut `APPROVED` d'une version) est sa stratégie. L'IA n'approuve rien.
3. **Ce qui reste de l'ADR 0001.**
   - MT5 est un point d'exécution et de télémétrie, jamais le cerveau.
   - Le projet ne publie aucune prétention de performance.
   - La conformité au plan reste un indicateur d'exploitation.
4. **Instruments.** Le moteur et le code sont agnostiques de l'instrument. **XAUUSD reste le seul instrument activé** en démo et en live
   tant qu'Exhorte n'en active pas un autre : c'est une configuration, pas du code. L'étape 2 de l'ADR 0045 (purge des autres actifs) est
   annulée.
5. **Plusieurs stratégies, comptes et instruments** (amende l'ADR 0036, qui parlait d'une seule stratégie). L'identification des
   comptes, les règles des fournisseurs et la politique effective sont gardées telles quelles. L'allocation d'une stratégie est un plafond
   de plus, jamais une autorisation.
6. **Garanties gardées, et non négociables.**
   - Risk Engine central, que rien ne contourne.
   - Isolation des comptes, idempotence, réconciliation, gestion des `UNKNOWN` (jamais rejouées), protection des positions sous `HALT`.
   - Journal d'audit, contrôles du courtier, gestion des secrets.
   - Aucun ordre réel pendant la transformation sans autorisation spécifique.
7. **Architecture de référence** : `docs/strategy-platform/09_TARGET_ARCHITECTURE_V2.md`. Plan : `10_MIGRATION_PLAN_V2.md`.

## Conséquences
- `CLAUDE.md`, `AGENTS.md` et la charte sont réécrits : « ce n'est pas un backtester » ne tient plus.
- Le code ancien est jugé sur sa valeur, pas sur son existence. Tout ce qui est supprimé l'est après migration des données et des garanties
  utiles, avec sauvegarde, et sur accord pour ce qui est destructif.
- Les ADR remplacés gardent leur texte et reçoivent un bandeau. L'historique n'est jamais effacé.
