# ADR 0047 — Laboratoire de recherche : backtest, optimisation et partition finale verrouillée

Date : 2026-11-26. Statut : **accepté** (directive du 2026-11-26, §9 et §11). **Remplace** l'ADR 0002 (fin de la recherche d'edge) et
l'ADR 0026 (banc d'une configuration figée). Leur leçon devient la méthode du laboratoire.

## Contexte
L'ADR 0002 a fermé la recherche après un candidat choisi a posteriori, des données consommées et un holdout lisible une fois. La directive
rouvre la recherche : backtests, comparaisons, optimisation, walk-forward, Monte Carlo, variantes. La liberté nouvelle rend la leçon plus
nécessaire, pas moins.

## Décision
1. **La recherche est permise dans ce dépôt** : backtest de toute version, comparaison, optimisation (grille, aléatoire, bayésienne,
   multi-objectif), walk-forward avec ré-optimisation, variantes.
2. **La partition finale est verrouillée.**
   - Chaque jeu de recherche déclare `TRAIN`, `VALIDATION` et `FINAL_TEST`.
   - Aucune optimisation, aucun agent et aucun walk-forward ne lit `FINAL_TEST`.
   - Une lecture de `FINAL_TEST` passe par une seule fonction, qui écrit une ligne append-only (`final_test_access` : version,
     configuration, date, auteur, motif).
   - Le rapport d'une version dit combien de fois la partition a été lue, et par quoi.
3. **Hypothèse avant expérience.** Une expérience enregistre son hypothèse, son protocole (fenêtres, métrique, espace de recherche) et le
   nombre d'essais prévu **avant** de tourner. Le nombre réel d'essais figure dans chaque rapport ; les métriques sont corrigées pour
   essais multiples (Sharpe dégonflé).
4. **Reproductibilité.** Chaque exécution enregistre :
   - l'empreinte du code, de la configuration et des données ;
   - la version du moteur ;
   - les modèles de remplissage, de frais, de swap et de latence ;
   - la graine.

   Une exécution qu'on ne peut pas rejouer à l'identique n'est pas un résultat.
5. **Ce que l'ADR 0026 lègue, et qui reste la règle par défaut :**
   - bougie ambiguë pessimiste (le stop avant la cible) ;
   - plan de sortie réel (`plan_position`) dans la simulation ;
   - Monte Carlo par blocs de jours ;
   - alerte sur un nombre de trades trop faible ;
   - « une mesure n'est pas une preuve » : aucun critère d'autonomie ne dépend d'un chiffre de rentabilité seul.
6. **L'ancien holdout** (2024-06 → 2025-06) et l'ancien moteur ICT ne servent toujours de validation à rien.
7. **Le banc `domain/validation/`** est gardé jusqu'au test de parité avec le nouveau moteur (lot E3), puis retiré.

## Conséquences
- Schéma `research` (migration `0007`) : jeux, partitions, registre d'accès, expériences, exécutions, études Optuna.
- Optuna est l'optimiseur ; le walk-forward, le Monte Carlo, la sensibilité et le stress sont des fonctions pures internes, testées.
