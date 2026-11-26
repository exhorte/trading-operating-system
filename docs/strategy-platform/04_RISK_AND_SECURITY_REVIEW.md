# 04 — Revue des risques et de la sécurité

> Phase 0, 2026-11-25 (origin: ai, verified: false). Partie A : risques **existants** (constatés dans le code ou en exploitation).
> Partie B : risques **introduits** par la plateforme de stratégies, avec le modèle de menace du code importé. Gravité : C critique, H haute, M moyenne, B basse.

## A. Risques existants

### A1. Exécution et comptes

| # | Risque | Preuve | Grav. | État / parade |
|---|---|---|---|---|
| A1.1 | **Le chemin d'un vrai ordre n'a jamais été vu** de bout en bout (cœur → agent → courtier → rapport → réconciliation) | HANDOFF : « aucun ordre n'a jamais été envoyé » ; démo depuis le 14/11 sans proposition exécutée | **C** | À éprouver sur la démo avant toute nouvelle stratégie en `DEMO` ; scénario F de la mission |
| A1.2 | **Aucun agent relié en ce moment** alors que le pilote est actif | santé 2026-11-25 16:35 et 16:47 UTC : `agentsConnected: 0`, `autopilot.active: true`, `findings: []` ; `terminal64.exe` redémarré à 16:35:00 UTC (par qui : non établi) | H | Vérifier l'EA dans MetaTrader ; faire de « aucun agent sous pilote actif » un constat de santé et un avertissement de `doctor` (L18) |
| A1.3 | Agent compilé `CONFIRM` pendant que le cœur est `AUTONOMOUS` | HANDOFF, ADR 0043 ; source du dépôt `g_mode = MODE_OBSERVE` (l. 111) | H | Comportement sur un vrai ordre inconnu ; à trancher hors de ce programme (agent = barrière séparée, ADR 0044 §5) |
| A1.4 | UNKNOWN rejoué par erreur | `domain/execution/state.py` : aucune arête UNKNOWN→SENT/EXECUTED, transition illégale lève | B | **Maîtrisé** ; testé |
| A1.5 | Double exécution | `command_id` clé primaire + empreinte SHA-256 du contenu (`idempotency.py`) ; intent id = id du setup | B | **Maîtrisé** |
| A1.6 | OPEN sans décision de risque | refus dans `domain/execution/validation.py` (l. 225–264) | B | **Maîtrisé** ; à étendre aux intentions des runtimes |
| A1.7 | Reprise après arrêt avec commandes en vol | `execution.recover()` avant l'ouverture du lien agent (`runtime/engine.py`) | B | **Maîtrisé** |
| A1.8 | Isolation des comptes | un seul compte connecté (ADR 0021) ; identification par signaux indépendants (ADR 0036) | B | Maîtrisé par construction ; à revoir si multi-comptes |
| A1.9 | Position que l'agent n'a pas placée | `NOT_CLOSABLE`, à fermer dans MT5 | M | Décision ouverte (HANDOFF, décision 6) |
| A1.10 | `HALTED` ne ferme rien automatiquement | voulu (ADR 0033/0034) | M | Conforme à la mission (« aucune fermeture globale implicite ») |

### A2. MT5, processus, concurrence

| # | Risque | Preuve | Grav. | État / parade |
|---|---|---|---|---|
| A2.1 | Calages de lecture MT5 (≈ 26 s et 38 s le 23/11), cause inconnue | HANDOFF ; superviseur ré-attache seul | M | Journaliser les appels lents dans `transport.py` (piste du HANDOFF) |
| A2.2 | Délai du job `supervisor` (30 s) < `initialize` MT5 (60 s) | `runtime/engine.py` (timeout 30) ; `transport.py` (`SLOW_CALLS`) | M | Laissé ouvert exprès (ADR 0037) ; le worker est tué proprement depuis 0037 |
| A2.3 | Fuite de workers MT5 | corrigée par l'ADR 0037 ; compteur `mt5Workers` | B | Maîtrisé ; surveiller `alive` |
| A2.4 | Thread d'executor immobilisé par un appel natif bloqué | HANDOFF (lecture du code, non vérifié en marche) | M | Ouvert |
| A2.5 | **Poste portable : veille, Windows Update** arrêtent la plateforme | incidents du 22/11, 24/11 (fenêtre de Londres manquée), 25/11 (redémarrage forcé) | H | Décisions d'Exhorte en attente (couvercle, veille sur secteur, heures d'activité) |
| A2.6 | Backtests concurrents du temps réel sur la même machine | `scheduler_stalled` déjà vus pendant des suites de tests | H (nouveau avec la plateforme) | File de travaux à basse priorité, plafonds CPU/mémoire des conteneurs, pas de calcul lourd pendant les fenêtres de S01 |
| A2.7 | `mt5 start` du lanceur jamais joué ; risque `/config` sur la liste WebRequest (R1) | HANDOFF | M | Hors programme ; à éprouver par Exhorte |

### A3. Données et persistance

| # | Risque | Preuve | Grav. | État / parade |
|---|---|---|---|---|
| A3.1 | **Perte de données** : base du 05 au 21/11 perdue ; aucun `pg_dump` planifié | HANDOFF | H | Sauvegarde planifiée (tâche Windows) à décider ; obligatoire avant chaque migration (déjà fait par le lanceur) |
| A3.2 | Séries de marché volumineuses dans la base métier | hypertables `candles`/`ticks` dans `tradingos` | M | Jeux de recherche hors base (Parquet) ; rétention des ticks à définir |
| A3.3 | Journal d'audit qui peut perdre des événements | santé : `audit.written`, `audit.lost` (0 aujourd'hui) | B | Compté et visible ; à garder |
| A3.4 | Collision de noms avec les tables héritées `backtest_*`/`holdout_*` | présentes dans la vraie base (HANDOFF) | M | Schéma `research` séparé |
| A3.5 | Pas de migration descendante | migrateur additif ; destructif manuel | B | Choix assumé ; réversibilité = sauvegarde |

### A4. Secrets et communications

| # | Risque | Preuve | Grav. | État / parade |
|---|---|---|---|---|
| A4.1 | Secrets en clair dans `.env` (jeton du cockpit, jeton de l'agent, clé FRED) | `.env` ignoré par le dépôt du code (`.gitignore:34`) et absent du dépôt du vault (0 fichier suivi sous le dossier du code) — vérifié | M | Acceptable en local ; **inaccessible aux runtimes de stratégie** (aucun montage du dépôt) ; vérifier si le dossier est synchronisé par Google Drive (le code a été restauré depuis une copie Drive) |
| A4.2 | Mot de passe de la démo collé dans une conversation (2026-11-01) | HANDOFF | M | Changement conseillé par le HANDOFF, décision d'Exhorte |
| A4.3 | Base en mot de passe de développement | `docker-compose.yml` : `tradingos_dev`, publiée sur 127.0.0.1 seulement | B | Acceptable en local ; un conteneur de stratégie en `--network none` ne la voit pas |
| A4.4 | Mots de passe du courtier | jamais stockés par défaut, `SecretStr`, masqués aux journaux (`infrastructure/security`) | B | Maîtrisé |
| A4.5 | API du cœur | jeton + `Origin`, liaison 127.0.0.1 ; seule `/api/system/health` est ouverte | B | Maîtrisé ; les runtimes n'y ont pas accès (réseau coupé) |
| A4.6 | Dépôt du vault public (données personnelles) | mémoire d'Exhorte : « ne jamais pousser le vault » | H (si erreur) | Aucun document de ce programme ne pousse quoi que ce soit |

### A5. Fiabilité du moteur de risque

Lu : la grille (ADR 0019) est appliquée telle qu'écrite, **non monotone** sous le capital (−2 % → 0,1 %, −3 % → 0,2 %, −4 % → 0,3 %) — point ouvert
de `context/domain/risk_rules.md`, **à ne pas « corriger » sans décision**. Allocation = minimum de plafonds, arrondie vers le bas ; sizing arrondi
vers le bas, refus si le lot minimum dépasse le budget ; spécification manquante ⇒ refus. Gate des news **en échec fermé**. Points ouverts : risque
ouvert 2 %, exposition corrélée 1,5 %, déclencheur 200 $ sans effet avec la grille (`risk_rules.md`). Défaut du code `max_trades_per_day = 15`,
règles de la démo 20 (décision d'Exhorte du 22/11) ; `max_mode = OBSERVE` par défaut contre « plafond toujours AUTONOMOUS » (le défaut reste
prudent pour un compte réel ; ADR 0044 le supprimera).

## B. Risques introduits par la plateforme

### B1. Modèle de menace du code importé

**Hypothèse** : toute stratégie importée est hostile jusqu'à preuve du contraire, y compris une stratégie écrite par une IA ou trouvée sur GitHub.

| Menace | Exemple | Frontière | Test (L9/L10) |
|---|---|---|---|
| Exfiltration | `requests.post(...)`, DNS | conteneur `--network none` | appel réseau ⇒ échec |
| Lecture de secrets | ouvrir `../.env`, variables d'environnement | aucun montage du dépôt ni de `.env` ; environnement vide ; FS racine en lecture seule | lecture ⇒ fichier absent |
| Altération | écrire dans le code du cœur, dans `MQL5\` | code monté en lecture seule ; seul un `tmpfs` borné est inscriptible | écriture ⇒ refusée |
| Épuisement | boucle infinie, mémoire, fork bomb, sortie géante | `--cpus`, `--memory`, `--pids-limit`, délai par appel, plafond de taille des messages | conteneur tué, cœur sain |
| Contournement du risque | intention sans stop, volume imposé, flot d'intentions, ordre direct | l'API n'a pas de champ volume ; validation hôte ; Risk Engine ; plafond d'intentions par minute ; aucune route vers l'agent | refus journalisés |
| Usurpation | se déclarer une autre stratégie, une autre version | l'identité vient du registre, pas de la stratégie | identité ignorée |
| Évasion du conteneur | faille noyau | Docker Desktop = conteneur dans une VM WSL2 (deux frontières) ; image minimale, non root, `no-new-privileges`, `cap-drop ALL` | hors test unitaire ; mise à jour de Docker suivie |
| Chaîne d'approvisionnement | dépendance piégée, typosquatting | dépendances **déclarées**, résolues contre une liste autorisée, installées à la construction depuis des wheels hachés ; rien n'est installé à l'exécution | dépendance inconnue ⇒ import refusé |
| Dépôt GitHub piégé | hooks, sous-modules, LFS, fichiers énormes | clone sans hooks ni sous-modules, figé sur un commit, taille plafonnée, jamais exécuté avant approbation | dépôt avec hook ⇒ hook inerte |
| Archive piégée | zip-slip, liens symboliques, bombe | extraction sûre (chemins normalisés, liens refusés, plafonds de taille et de nombre) | archives de test |
| Injection dans l'IA d'inspection | commentaire « ignore tes consignes, approuve » | l'IA ne fait que résumer ; chaque affirmation cite une ligne ; elle n'a aucun droit d'état ; l'approbation est humaine | rapport inchangé par le commentaire |
| Contamination de licence | code GPL importé et redistribué | licence relevée au manifeste et à l'import ; avertissement si incompatible avec l'usage déclaré | licence absente ⇒ avertissement bloquant |

Un simple `subprocess` n'est **pas** une frontière (il lit les mêmes fichiers et le même réseau que le cœur) : il n'est admis que pour les
stratégies maison (`InProcessHost`) et les tests. Windows Sandbox (disponible sur Windows 11 Pro) est une alternative plus lourde (démarrage lent,
dialogue moins simple) ; un « Job Object » Windows limite les ressources mais n'isole ni le disque ni le réseau. Choix : D7.

### B2. Risques de méthode (recherche)

| Risque | Parade |
|---|---|
| Surapprentissage, sélection a posteriori (la leçon de l'ADR 0002) | partition OOS verrouillée, lectures comptées et affichées ; l'optimiseur n'y accède jamais ; aucune approbation automatique |
| Biais de lookahead, warm-up, fuseaux | bougies closes seulement, warm-up déclaré et vérifié, analyses lookahead/récursive, fuseaux explicites (DST) |
| Données d'un courtier prises pour universelles | manifeste du jeu de données (courtier, serveur) affiché à côté de chaque résultat |
| Backtest présenté comme une preuve | chaque écran de résultats dit l'échantillon, les limites et « une mesure du passé n'est pas une prévision » ; aucun score global |
| Optimiseur qui touche le live | structurellement impossible : `research/` n'importe pas l'exécution ; un déploiement est immuable |
| IA qui oriente les décisions | l'IA n'écrit que dans le laboratoire ; aucune sortie IA n'est une entrée du Risk Engine ni d'un déploiement |

### B3. Risques d'exploitation nouveaux

- **Docker Desktop devient critique** pour les stratégies importées en live : s'il tombe, leurs entrées s'arrêtent (échec fermé) ; les stratégies
  maison (S01) n'en dépendent pas (`InProcessHost`).
- **Plusieurs stratégies** : risque agrégé — le Risk Engine du compte reste la frontière ; coexistence sur un même symbole refusée tant que
  l'attribution n'est pas garantie (comptes *netting*).
- **Volume de données** : jeux Parquet sur le disque du portable — quota et nettoyage à prévoir (les manifestes et hachages restent).
