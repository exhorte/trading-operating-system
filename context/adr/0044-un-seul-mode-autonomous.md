# ADR 0044 — Un seul mode : `AUTONOMOUS` (et l'arrêt d'urgence `HALTED`)

> **Complété le 2026-11-26 par l'ADR 0049** : `AUTONOMOUS`/`HALTED` reste l'état du compte ; l'environnement et l'autorisation de chaque déploiement sont une dimension à part.

Date : 2026-11-22. Statut : **accepté — construit (lots K1-a et K1-b, 2026-12-05) ; alias retirés au lot J1** — décidé par Exhorte : « le but de la plateforme étant d'être autonome, le plafond est et doit toujours être AUTONOMOUS ; le système doit tourner tout seul en fonction de la stratégie », puis « supprimer toutes les autres règles … ne garder que la règle AUTONOMOUS comme règle générale et unique », précisé par son choix : **« Supprimer les autres modes »** (retirer `OFF`, `OBSERVE`, `CONFIRM` et `ARMED` du code ; le système est soit `AUTONOMOUS`, soit arrêté d'urgence ; **les limites de risque restent**). Amende les ADR 0014, 0034, 0041 et 0043 ; s'appuie sur l'ADR 0042.

## Constat

- L'échelle `OFF → OBSERVE → CONFIRM → ARMED → AUTONOMOUS` (+ `HALTED`) servait la montée prudente d'un système piloté à la main. Depuis l'ADR 0043, un pilote la gravit seul à chaque lancement : ses échelons intermédiaires ne sont plus des états voulus, seulement des étapes.
- Elle a coûté cher le 2026-11-22 : la base restaurée (dump du 05/11) a ramené le plafond du compte à `OBSERVE`, un détachement a mis le pilote en pause, et le cockpit n'avait aucun moyen de relever le plafond. Trois blocages pour un système censé tourner seul.

## Décision

1. **Deux états seulement** : `AUTONOMOUS` (le système trade seul, selon la stratégie configurée, dans les limites du Risk Engine) et `HALTED` (arrêt d'urgence : plus aucune entrée, l'agent est coupé, en sortir est un geste humain). `OFF`, `OBSERVE`, `CONFIRM` et `ARMED` disparaissent du domaine, de l'API, du cockpit et des réglages.
2. **Plus de plafond** : `TRADING_MODE` et `executionProfile.maxMode` disparaissent (une valeur ancienne est lue sans effet et le dit) ; il n'y a plus rien à relever.
3. **Ce qui reste, inchangé** : le Risk Engine et toutes ses limites (pertes jour/semaine/totale, nombre de trades, positions, risque par trade, grille dynamique), l'Account Guardian, la préparation (les 16 contrôles) **comme condition des entrées** — un contrôle rouge bloque les nouvelles entrées (comme le mode `SAFE` du superviseur aujourd'hui), il ne fait plus « redescendre » un mode —, la réconciliation, les sorties sous arrêt (ADR 0033), « FERMER TOUTES LES POSITIONS ».
4. **Jamais sur un compte en argent réel sans geste** : sur un compte `LIVE`, le système reste à l'arrêt tant qu'Exhorte ne l'a pas lancé lui-même (la règle du pilote de l'ADR 0043, gardée telle quelle).
5. **Hors périmètre** : le mode compilé de l'agent MQL5 (`OBSERVE`/`CONFIRM`, ADR 0029 et 0043) — c'est la barrière de l'agent, pas l'échelle du cœur ; sa suppression serait une décision séparée.

## Plan de construction (tests d'abord, une étape verte à la fois)

1. Domaine : `AutonomyMode` réduit à `AUTONOMOUS` et `HALTED` ; machine d'états, critères de passage, correspondance du plan (`DEMO_AUTO`…) ; tests réécrits.
2. Services : démarrage (vérifier, rattacher, réconcilier — plus de montée), pilote (rattacher et tenir, plus d'échelons), superviseur (`DISARM` → blocage des entrées), exécution (le refus `MODE_NOT_PERMITTING` ne vaut plus que pour `HALTED`).
3. API et types générés : retrait de `arm`, `disarm`, `renew`, `authorize-automatic` ; `halt` et la sortie d'arrêt restent.
4. Cockpit : retrait des sélecteurs et boutons de mode ; l'état affiché devient `AUTONOMOUS` ou `HALTED`, avec la raison des entrées bloquées.
5. Réglages et migration douce : `TRADING_MODE`, `AUTOPILOT_TARGET` et `maxMode` lus sans effet ; documentation et runbook.

## Avancement

- 2026-11-22 : décision écrite ; rien n'est encore construit. En attendant, le plafond de la démo est `AUTONOMOUS` (version de règles `rules-e642a18a821e`) et le système tourne en `AUTONOMOUS`.
- 2026-12-05 : précisions d'Exhorte avant la construction (lot K1) :
  - **Au démarrage du cœur**, un compte démo est `AUTONOMOUS` (il reprend seul, comme le pilote de l'ADR 0043) ; un compte en argent réel
    est `HALTED` tant qu'une personne ne l'a pas repris, dans ce processus, avec la phrase secrète (§4). Un `HALTED` enregistré reste
    `HALTED`. Dans tous les cas, les entrées restent bloquées tant que la séquence de démarrage et les contrôles de préparation ne sont pas
    verts.
  - **Un seul état pour le processus** (celui du compte actif) ; `/api/accounts/{id}/halt` et `/resume` refusent un autre compte que
    l'actif. L'état par compte vient avec les déploiements (G3).
  - **Deux lots** : K1-a (domaine, services, API avec alias `410`, réglages sans effet, suite verte ; le cockpit affiche
    `AUTONOMOUS`/`HALTED`) puis K1-b (retrait de l'échelle dans le cockpit).
- 2026-12-05 — **K1-a construit** (commit local sur `feat/strategy-platform`, non poussé) :
  - Domaine `domain/account_state/` (remplace `domain/autonomy/`) : `AccountState` = `AUTONOMOUS` | `HALTED`, transitions pures, lecture
    de l'ancien état enregistré (seul un `HALTED` compte). `plan_modes.py` et `promotion.py` supprimés ; `ExecutionRoute` gardé pour
    l'audit ; une commande porte l'état sous forme de texte (`mode`), les anciennes gardent leur échelon.
  - Service `AccountStateService` (remplace `services/autonomy.py` et `promotion.py`) : un démo démarre `AUTONOMOUS`, un `HALTED`
    enregistré le reste, un compte réel est `HALTED` dans le processus tant qu'une personne ne l'a pas repris avec la phrase secrète ;
    les entrées exigent les 16 contrôles verts *maintenant* (aucun rapport = aucune entrée).
  - Superviseur : plus de `DISARM` ; un défaut bloque les entrées (`SAFE`), une réconciliation qui échoue durablement arrête.
    Démarrage : plus de cible ni d'autorisation automatique ; pilote réduit à « rattacher et tenir ».
  - API : `GET /api/accounts/{id}/state`, `POST …/halt`, `POST …/resume` (geste renforcé), refus d'un autre compte que l'actif ;
    `/api/autonomy/arm|renew|disarm|promotion` et `/api/system/startup/authorize-automatic` répondent `410 gone` avec le chemin
    nouveau ; `/api/autonomy/halt` et `/state` restent comme alias jusqu'à J1. Événement `account.state_changed` (les `autonomy.*`
    de l'échelle disparaissent, `autonomy.readiness_changed` reste).
  - Réglages : `TRADING_MODE`, `AUTOPILOT_TARGET` et `maxMode` lus sans effet ; le journal du cœur, `/api/system/health`
    (`ignoredSettings`) et `doctor` (`CORE_SETTING_IGNORED`) le disent.
  - Un ordre envoyé par une personne en `AUTONOMOUS` est enregistré `confirm` (un geste humain l'a envoyé), un ordre du système
    `automatic`.
  - Cockpit : l'état affiché est `AUTONOMOUS`/`HALTED` ; l'écran Démarrage n'a plus ni sélecteur d'échelon ni carte d'autorisation
    (démarrer, arrêter, reprendre par geste). **Reste à K1-b** : une passe complète sur le cockpit (libellés, journal, aide), le runbook,
    et à J1 le retrait des alias et des réglages lus sans effet.
- 2026-12-05 — **K1-b construit** : passe complète du cockpit (règles du compte : le plafond n'est plus décrit ni présenté, le
  contrôle « limites configurées » bloque les entrées ; centre système « État du compte » ; journal « Route / état » ; « Pourquoi pas de
  trade ? » lit `account_state_why_no_trade`) ; runbook (`context/infrastructure/runbook.md`, « Démarrer, arrêter et reprendre ») ;
  `context/execution/autonomy-modes.md` porte un bandeau de remplacement. Restent hors ADR : le mode compilé de l'agent MQL5 (§5), et à
  J1 le retrait des alias `/api/autonomy/halt|state`, des réponses `410` et des réglages lus sans effet.
