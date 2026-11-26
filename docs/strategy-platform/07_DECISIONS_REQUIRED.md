# 07 — Décisions nécessitant une validation humaine

> **Tranché le 2026-11-26 par la directive d'Exhorte** : D1 à D7 suivent les recommandations, D5 et D7 précisées par les ADR 0049 et 0050, D15 (commits locaux par lot dans le worktree) accordé par la directive (« construire des branches expérimentales », aucun push sans autorisation).

> Phase 0, 2026-11-25 (origin: ai, verified: false). Chaque décision donne le contexte, les options, **une recommandation** et ce qu'elle débloque.
> Rien n'est construit avant D1 à D7. D8 à D16 peuvent attendre le lot qui les concerne.

## Bloquantes (avant L1)

### D1 — Rouvrir la recherche (amender les ADR 0002 et 0026)
- **Contexte** : l'ADR 0002 a fermé la recherche d'edge (« si elle reprend, elle repart d'un dépôt neuf et d'un jeu de données neuf ») ; l'ADR 0026
  n'autorise qu'un banc « une configuration figée, aucune comparaison, aucune sélection ». La mission demande comparaison, robustesse, optimisation.
- **Options** : (a) **rouvrir dans ce dépôt, sous garde-fous** : expériences reproductibles, OOS verrouillé et compté, lectures affichées, aucune
  approbation automatique, l'optimiseur n'accède jamais à l'OOS ni à un déploiement ; la règle « jeu de données neuf » de 0002 devient la règle OOS ;
  (b) laboratoire dans un **dépôt séparé** (lettre de l'ADR 0002) qui ne livre au Trading OS que des versions approuvées ; (c) garder le banc tel quel
  (pas d'optimisation ni de comparaison : la mission perd les phases 9 et 10).
- **Recommandation** : (a). Débloque L7, L11, L16.

### D2 — IA de recherche (amender l'ADR 0005)
- **Contexte** : l'ADR 0005 interdit à l'IA de proposer quoi que ce soit, même validé par un humain. La mission veut des hypothèses et des variantes.
- **Options** : (a) **l'IA peut expliquer, résumer et proposer des hypothèses ou des variantes dans le laboratoire seulement** — chaque proposition
  devient une nouvelle version testée comme les autres ; jamais au moment d'une décision de trading, jamais d'écriture dans le risque, un déploiement
  ou un ordre ; (b) IA explicative seulement (0005 intact).
- **Recommandation** : (a). Débloque l'inspection assistée (L10) et les rapports (L19).

### D3 — Une stratégie importée devient « ta » stratégie (amender 0001 et 0015)
- **Contexte** : 0001/0015 : seule la stratégie formalisée et configurée par l'utilisateur décide des entrées.
- **Recommandation** : une version importée **que tu as approuvée** (geste enregistré) a le même statut que S01 ; avant approbation, elle ne tourne
  qu'en `BACKTEST`/`SANDBOX`. Débloque L14.

### D4 — L'autonomie de la démo pendant la transformation
- **Contexte** : la mission dit « aucune activation automatique d'ARMED ou d'AUTONOMOUS » pendant la transformation ; or la démo monte seule en
  `AUTONOMOUS` à chaque lancement (ADR 0043), par ta décision du 22/11 (« le plafond est et doit toujours être AUTONOMOUS »).
- **Options** : (a) **la démo continue telle quelle** ; ce programme ne monte jamais rien lui-même, développe dans un worktree séparé et ne déploie
  rien sur l'application en marche sans ton accord ; (b) mettre la démo à l'arrêt (`HALTED`) ou couper le pilote pendant toute la transformation.
- **Recommandation** : (a) — ta décision est récente et explicite, elle ne concerne que la démo, et la règle de la mission vise ce que *le programme*
  active. Dis-moi si tu lisais la mission autrement.

### D5 — Environnements de déploiement et mode unique (ADR 0041, 0044)
- **Recommandation** : le système live garde **un seul mode `AUTONOMOUS` + `HALTED`** (0044) ; l'environnement (`BACKTEST`, `SANDBOX`, `DEMO`, `LIVE`)
  est un attribut du **déploiement** ; le contrôle humain = approbation d'une version + geste de déploiement (une fois), puis le déploiement trade
  seul ; `LIVE` exige en plus ton geste de lancement (règle 0043/0044 gardée). `SANDBOX` = broker simulé sur flux live, ce n'est pas le retour
  du mode `PAPER`. Option rejetée : réintroduire des modes intermédiaires.

### D6 — La purge XAUUSD (ADR 0045, étape 2)
- **Contexte** : purge décidée de tout autre actif ; EURUSD dans ~100 fichiers de test. La mission veut une plateforme multi-instruments à terme.
- **Options** : (a) **moteur agnostique, XAUUSD seul instrument activé** : purge de la configuration, des presets, du cockpit et de la documentation
  courante ; les fixtures de test passent à XAUUSDm au fil des lots qui les touchent ; (b) purge complète d'abord (≈ 1 à 2 lots avant la plateforme) ;
  (c) abandonner la purge.
- **Recommandation** : (a). L'ADR 0045 serait amendé en ce sens.

### D7 — Technologie du bac à sable
- **Options** : (a) **conteneurs Docker** (Docker Desktop déjà requis par la base ; réseau coupé, FS en lecture seule, plafonds CPU/mémoire/PIDs,
  non root, dans la VM WSL2) ; (b) Windows Sandbox (Windows 11 Pro ; plus lourd, démarrage lent) ; (c) distribution WSL2 dédiée ; (d) sous-processus
  + Job Object (**refusé comme frontière** : même disque, même réseau).
- **Recommandation** : (a) pour tout code importé ; les stratégies maison (S01, S02) restent en processus. Débloque L9.

## À trancher au lot concerné

| # | Décision | Recommandation | Lot |
|---|---|---|---|
| D8 | Limites de risque : aucune valeur ne change (défauts du code 15 trades/jour, 5 positions, 5 %/jour, 10 %/semaine, grille telle qu'écrite ; démo à 20 trades/jour) | confirmer « aucune modification » ; la grille non monotone reste un point ouvert à toi | L7, L14 |
| D9 | Dépendance Parquet | `pyarrow` (Apache-2.0) seul, compatibilité Python 3.14 vérifiée en tête de lot ; DuckDB plus tard si besoin | L6 |
| D10 | Graphiques du cockpit | `lightweight-charts` (Apache-2.0 ; mention d'attribution de l'éditeur à vérifier) pour prix, trades et equity ; histogrammes et cartes en SVG maison (pas de seconde bibliothèque) | L8 |
| D11 | Code des projets de référence | concepts seulement ; aucune ligne de projet GPL/LGPL/*Commons Clause* ; MIT/Apache avec mention (05 §3) | tous |
| D12 | Formats d'import v1 | fichier `.py`, ZIP, dossier, dépôt GitHub figé sur un commit ; MQL5 et Pine plus tard, jamais annoncés avant un adaptateur qui marche | L10 |
| D13 | Méthodes d'optimisation | grille et aléatoire d'abord (bibliothèque standard) ; bayésienne (Optuna, MIT) ensuite | L16 |
| D14 | Exploitation du poste | couvercle « ne rien faire », pas de veille sur secteur, heures d'activité de Windows Update ; **`pg_dump` planifié** ; vérifier l'agent MQL5, déconnecté le 25/11 | maintenant (hors code) |
| D15 | Méthode de travail | worktree `..\trading-operating-system-platform`, branche `feat/strategy-platform` ; **commits locaux à la fin de chaque lot vert** (sans attribution) ; jamais de push, de fusion dans `main` ni de redémarrage de l'application sans ta demande | L2 |
| D16 | Numéros et emplacement | ADR 0046 à 0049 dans `context/adr/` ; ces 8 documents restent dans `docs/strategy-platform/` | L1 |

## Gate de la Phase 0 — ce que j'attends de toi

1. D1 à D7 : « oui » aux recommandations, ou ton choix.
2. D15 : l'autorisation des commits locaux par lot.
3. D14 : tes réglages du poste et un coup d'œil à l'agent dans MetaTrader (aucun ordre ne peut partir tant qu'il n'est pas relié).

Ensuite, j'enchaîne L1 (ADR) puis L2 à L11 sans redemander à chaque pas, dans le worktree, sans toucher à l'application en marche ; je
m'arrête et je demande à L12 (premier lot qui redémarre le cœur) et avant toute migration de la vraie base.
