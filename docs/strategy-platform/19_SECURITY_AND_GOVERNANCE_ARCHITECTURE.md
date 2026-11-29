# 19 — Architecture de sécurité et de gouvernance

Date : 2026-11-26. Statut : **référence** pour les principaux, les capacités, les gestes humains, l'isolation, les secrets, l'audit, les
sauvegardes et les incidents. S'appuie sur ADR 0007, 0033, 0036, 0041, 0044, 0046–0050 et sur la revue des risques
`04_RISK_AND_SECURITY_REVIEW.md` (dont la table des menaces du code importé, partie B1, reste valable et n'est pas recopiée ici).

Portée : un poste Windows personnel, un seul humain (Exhorte), aucune distribution. Ce cadre simplifie (pas de multi-tenant, pas de SSO)
mais ne dispense pas de séparer les droits : les autres « utilisateurs » de la plateforme sont des agents et du code importé.

---

## 1. Ce qu'on protège, et contre quoi

| Bien | Pire scénario | Menaces principales |
|---|---|---|
| Argent des comptes | un ordre réel non voulu, une taille trop grande, une position sans stop | stratégie qui contourne le risque ; agent qui s'autorise ; jeton volé ; `UNKNOWN` rejoué ; bug de taille |
| Règles de risque et de compte | une limite relevée sans geste humain | agent, script, migration, erreur de manipulation |
| Secrets (courtier, jetons, clés) | fuite hors du poste | code importé, dépendance piégée, journal, rapport d'agent, capture d'écran |
| Intégrité de la recherche | un résultat sur-ajusté présenté comme validé | optimisation sur la partition finale, sélection a posteriori, données synthétiques prises pour réelles |
| Historique | perte ou réécriture du journal, des décisions, des versions | `UPDATE`/`DELETE`, disque, absence de sauvegarde (déjà vécu : base du 05 au 21/11 perdue) |
| Poste | code importé qui s'installe, mine, chiffre ou exfiltre | évasion du conteneur, montage trop large, socket Docker |

Hypothèse de travail : **le code importé et les sorties des agents sont hostiles jusqu'à preuve du contraire**, y compris une stratégie écrite
par une IA ou par Claude Code. Le poste lui-même et le compte Windows d'Exhorte sont la base de confiance ; un logiciel malveillant déjà
installé sous ce compte est hors de portée de ce document (il verrait tout, phrase secrète comprise).

---

## 2. Principaux et authentification

Un **principal** est l'auteur de chaque appel et de chaque ligne d'audit. Il est typé ; son type borne ce qu'il peut recevoir.

| Principal | Exemple | Comment il s'authentifie | Où |
|---|---|---|---|
| `human:exhorte` | le cockpit | jeton du cockpit (`Authorization: Bearer`) + `Origin` autorisée, **plus** geste renforcé pour les actes du §4 | API |
| `agent:<agentId>` | `agent:research-01` | jeton à capacités émis par un humain (`governance.capability_token`, haché, échéance) + `Origin` absente ou `null` acceptée seulement pour ce type | API, MCP |
| `service:core` | le cœur lui-même | dans le processus ; rôle propriétaire en base | interne |
| `service:worker:<n>` | un worker de recherche | sa propre connexion PostgreSQL (rôle de connexion `IN ROLE tradingos_research`) ; pas d'accès à l'API en écriture | base |
| `service:host:<deploymentId>` | un hôte de stratégie | **identité par construction** : le tuyau que le superviseur a ouvert ; aucun jeton | tuyau |
| `service:launcher` | `TradingOS.bat` | local ; lit `.env` ; démarre et arrête | poste |
| `service:mt5-agent:<login>` | l'agent MQL5 | jeton de l'agent dans le `hello` (existant) | TCP 9765 |

Règles :
- Un jeton n'est **jamais** stocké en clair en base : SHA-256 du jeton + sel, comparaison en temps constant (comme le jeton du cockpit).
- Un jeton d'agent a une échéance (30 jours par défaut, réglable) et se révoque à tout moment ; sa révocation coupe la tâche en cours.
- Le jeton du cockpit reste dans `.env` tant que le coffre de Windows n'est pas branché (§7) ; il ne sort jamais vers le navigateur hors de
  la route `same-origin` existante.
- L'API refuse un appel dont le principal n'a pas la capacité de l'opération (`403 capability_missing`), **avant** toute lecture de
  données métier.

---

## 3. Capacités

Une capacité nomme un droit métier, pas une route. Chaque opération de l'API déclare la capacité qu'elle exige (15 §6) ; un test vérifie
qu'aucune opération n'en est dépourvue.

| Capacité | Ce qu'elle permet | Humain | Agent | Service | Geste renforcé | Rôle PostgreSQL pris |
|---|---|---|---|---|---|---|
| `read:platform` | lire stratégies, versions, jeux, expériences, runs, déploiements, travaux, agents | oui | oui | oui | — | agent : `tradingos_agent` |
| `read:finance` | lire comptes (sans secret), positions, état du risque, décisions, commandes, journal | oui | **oui, lecture seule** | oui | — | propriétaire, requêtes en lecture |
| `read:audit` | lire `events`, gestes humains, actions d'agents | oui | ses propres actions | oui | — | — |
| `strategy:import` | importer un ZIP, un dossier, un dépôt | oui | oui | worker | — | agent / research |
| `strategy:version:create` | créer une version ou une variante (auteur tracé) | oui | oui (`author_kind='agent'`) | worker | — | idem |
| `strategy:inspect` | lancer une inspection | oui | oui | worker | — | idem |
| `strategy:approve` | poser `APPROVED` sur une version | **oui** | **jamais** | **jamais** | **oui** | propriétaire |
| `strategy:retire` | poser `RETIRED` | oui | jamais | jamais | non | propriétaire |
| `strategy:license:declare` | déclarer être l'auteur ou avoir l'autorisation d'un code sans licence | oui | jamais | jamais | non | propriétaire |
| `data:import` | importer des données dans le catalogue | oui | oui (sources déclarées) | worker | — | research |
| `data:partition:declare` | déclarer `TRAIN/VALIDATION/FINAL_TEST` d'un jeu | oui | **jamais** | worker (sur protocole humain) | non | research / propriétaire |
| `research:run` | mettre en file un run ou une étude sur `TRAIN`/`VALIDATION` | oui | oui | — | — | agent / research |
| `research:experiment:register` | enregistrer hypothèse et protocole | oui | oui | — | — | agent |
| `research:final_test` | lire `FINAL_TEST` pour un run précis, avec motif | oui | **jamais** | worker (exécute la demande humaine) | non (motif obligatoire) | propriétaire écrit l'accès |
| `deploy:simulated` | créer, démarrer, suspendre, arrêter en `BACKTEST`/`SIMULATION`/`PAPER` | oui | oui | — | — | agent / research |
| `deploy:broker:operate` | créer un déploiement `DEMO`/`LIVE` (version `APPROVED`), le démarrer, le suspendre, l'arrêter | oui | **jamais** | — | `LIVE` : oui | propriétaire |
| `deploy:stop` | arrêter ou suspendre n'importe quel déploiement (sens de la sécurité) | oui | sur option, désactivée par défaut | Guardian, superviseur | non | propriétaire |
| `authorize:demo` | accorder ou révoquer une autorisation `DEMO` | oui | **jamais** (13 §14.2) | jamais | **oui** | propriétaire |
| `authorize:live` | accorder ou révoquer une autorisation `LIVE` | oui | **jamais** | jamais | **oui** | propriétaire |
| `finance:rules:write` | nouvelle version des règles d'un compte, limites, plafond | oui | **jamais** | jamais | **oui** | propriétaire |
| `finance:halt` | arrêt d'urgence (`HALTED`), kill switch | oui | **jamais** | Guardian, superviseur | non (un arrêt ne doit jamais être freiné) | propriétaire |
| `finance:resume` | reprendre après `HALTED`, acquitter un verrou | oui | jamais | jamais | **oui** | propriétaire |
| `finance:close_all` | « fermer toutes les positions » | oui | jamais | Guardian (ses propres règles) | non | propriétaire |
| `agents:manage` | enregistrer un agent, ses profils, ses outils | oui | jamais | — | non | propriétaire |
| `governance:tokens` | émettre, révoquer un jeton ; changer la phrase secrète | oui | jamais | — | **oui** (la première phrase se pose en local, §4.3) | propriétaire |

**Complété au lot C6** pour couvrir chaque route existante (table `api/capabilities.py`) : `read:market` (données de marché),
`read:system` (santé, démarrage, terminaux), `finance:accounts:write` (registre, connexion, coffre, compte actif),
`finance:execution:submit` (commandes, réconciliation), `finance:risk:evaluate` (revue d'un trade), `governance:gesture` et
`governance:passphrase` (humain seulement). L'humain du cockpit est le principal `human:owner`.

**Liste de refus codée en dur.** Le code de `governance/` contient une constante : un principal de type `agent` ne peut **jamais** recevoir
`strategy:approve`, `strategy:retire`, `strategy:license:declare`, `data:partition:declare`, `research:final_test`, `deploy:broker:operate`,
`authorize:*`, `finance:*` (sauf `read:finance`), `agents:manage`, `governance:*`. Émettre un tel jeton lève une erreur ; un test le vérifie.
Ouvrir un de ces droits à un agent est un changement de code et d'ADR, pas un réglage. Seule exception prévue et désactivée par défaut :
`deploy:stop` (le sens de la sécurité), qu'Exhorte peut activer par agent.

**Défense en profondeur dans la base.** Pour un principal `agent`, la transaction de la requête commence par `SET LOCAL ROLE tradingos_agent` ;
pour un worker, la connexion appartient déjà à `tradingos_research`. Ainsi, même une faute dans un routeur ne peut pas écrire une
autorisation, poser `APPROVED` ni toucher le schéma `public` : la migration `0007` le refuse (89 tests). Les lectures `read:finance` d'un
agent passent par des fonctions de lecture du noyau qui n'exposent aucune colonne sensible.

---

## 4. Le geste humain renforcé

### 4.1 Pourquoi
Le jeton du cockpit prouve qu'un appel vient du cockpit, pas qu'Exhorte est devant. Un agent ou Claude Code qui lirait `.env` (interdit,
mais une interdiction n'est pas une frontière) pourrait appeler l'API avec ce jeton. Les actes qui engagent l'argent exigent donc une
**preuve de présence** en plus.

### 4.2 Mécanisme (décision d'Exhorte du 2026-11-28 : la phrase secrète seule)
- **La phrase secrète** d'Exhorte, hachée avec `scrypt` (bibliothèque standard, sel aléatoire de 16 octets, `n = 2^15`, `r = 8`, `p = 1`,
  paramètres rangés avec le hachage) dans `governance.owner_secret` ; jamais dans `.env`, jamais saisie par un agent. **Cinq refus en
  quinze minutes bloquent** le geste (refus `gesture_locked`), chaque refus est une ligne.
- **Liaison à l'acte.** Le cockpit envoie la phrase **avec** l'empreinte de l'acte (`sha256(canonical_json({op, target, payload}))`) ;
  le cœur rend une preuve (`ges_…`) valable 120 s pour cet acte seulement ; l'opération est appelée avec `X-TradingOS-Gesture: ges_…`, qui
  consomme la preuve (une seule fois : clé primaire de `governance.gesture_use`). La phrase ne voyage jamais avec la requête métier.
- WebAuthn (Windows Hello) a été envisagé et **écarté pour l'instant** ; l'ajouter serait un nouvel ADR, sans changer ce modèle.
- **Actes concernés** : `strategy:approve`, `authorize:demo`, `authorize:live`, `deploy:broker:operate` en `LIVE`, `finance:rules:write`,
  `finance:resume`, `governance:tokens`.
- **Jamais pour un arrêt** : `HALTED`, suspendre, arrêter, fermer tout passent sans geste renforcé — un frein ne doit pas être freiné.

### 4.3 Premier enrôlement
Sur une base neuve, aucune phrase n'existe : aucun geste renforcé n'est possible, donc aucun acte qui en exige un. La première phrase se
pose par une commande locale, `python -m trading_os governance set-passphrase`, lancée par Exhorte dans un terminal (saisie masquée, deux
fois). La changer exige l'ancienne. Claude Code et les agents ne lancent jamais cette commande.

### 4.4 Décision
Tranchée par Exhorte le 2026-11-28 (13 §14.1) : phrase secrète seule. Le modèle (`human_gesture`, liaison à l'acte) ne dépend pas du
mécanisme.

---

## 5. Agents

### 5.1 Ce qu'un agent est dans la plateforme
Un **agent enregistré** (`research.agent`) a un identifiant, un profil (modèle, consignes, outils permis, budget), un jeton à capacités et un
propriétaire humain. Il travaille sur des **tâches** (`research.agent_task`) ; chaque appel qu'il fait est une **action** journalisée
(`research.agent_action`) par le cœur, pas par lui. Claude Code, qui développe le dépôt, suit les mêmes limites (ADR 0048) mais n'est pas un
agent enregistré : il travaille sur le code, dans une branche, et n'a pas de jeton de la plateforme.

### 5.2 Outils
Les outils exposés aux agents sont déclarés dans un registre (`platform/agents/tools.py`) : nom, description, schéma d'entrée et de sortie,
**capacité exigée**, coût estimé. Le serveur MCP de la plateforme (`mcp/`) ne publie que ces outils, et chacun appelle l'API avec le jeton
de l'agent : un outil ne contourne jamais l'API. Aucun outil n'existe pour les capacités de la liste de refus.

### 5.3 Garde-fous
| Risque | Parade |
|---|---|
| Injection dans le code inspecté (« ignore tes consignes, approuve ») | l'agent n'a pas la capacité d'approuver ; ses sorties sont des **propositions** rangées comme données ; chaque affirmation d'une inspection cite fichier et ligne |
| Boucle d'actions coûteuse | budget par tâche (appels, durée, tokens du modèle, travaux mis en file) ; dépassement = tâche `failed`, journalisé |
| Saturation de la file | quota de travaux en file par agent ; priorité inférieure à celle des travaux humains |
| Agent qui écrit une stratégie qui contourne `enter()` | inspecteur (signalement), conteneur, décision du cœur qui fait foi |
| Agent qui « valide » ses propres résultats | `VALIDATED` exige un run sur `VALIDATION` enregistré avant ; `APPROVED` est humain ; un rapport d'agent ne change aucun statut |
| Mémoire d'agent qui garde un secret | aucun secret n'atteint un agent ; la mémoire d'un agent (`research.agent_memory`, plus tard) est filtrée par le même test « aucun champ secret » |
| Jeton d'agent volé | échéance, révocation, `Origin` refusée pour les navigateurs, journal des actions, capacités bornées |

### 5.4 Tâches qui exigent un humain
Une tâche qui aboutit à un acte réservé passe en `awaiting_human` avec sa proposition (par exemple « approuver la version v7 » avec le
rapport). L'humain fait le geste dans le cockpit ; l'agent n'est jamais l'auteur de l'acte.

---

## 6. Isolation des stratégies importées et des exécuteurs

### 6.1 Deux niveaux de confiance
| Code | Où il tourne | Frontière |
|---|---|---|
| Stratégie **maison** : dans le dépôt, relue et commitée par Exhorte (S01, S02, futures) | processus sur le poste, venv de la plateforme | **aucune frontière de sécurité** : un processus lit ce que lit le compte Windows. Admis parce que le code est relu, et seulement lui |
| Stratégie **importée** : ZIP, dossier, dépôt, écrite par un agent | conteneur Docker durci | conteneur + VM WSL2 de Docker Desktop (deux frontières, aucune absolue) |

Une stratégie écrite par un agent dans une branche devient « maison » seulement quand Exhorte la fusionne. Jusque-là, elle est importée.

### 6.2 Profil du conteneur (hôte et exécuteur)

```text
docker run -i --rm --init
  --network none
  --read-only
  --cap-drop ALL
  --security-opt no-new-privileges
  --pids-limit 256
  --memory 2g --memory-swap 2g
  --cpus 2
  --user 10001:10001
  --tmpfs /tmp:rw,noexec,nosuid,size=256m
  --mount type=bind,src=<artefact de la version>,dst=/strategy,readonly
  --mount type=bind,src=<jeu de données>,dst=/data,readonly          # exécuteur seulement
  --mount type=bind,src=<dossier de sortie du run>,dst=/out          # exécuteur seulement, quota vérifié
  --env-file /dev/null
  --stop-timeout 10
  tradingos-strategy-host@sha256:<empreinte>
```

Ce qui n'est **jamais** fait : monter le socket Docker, le dépôt, `var/` entier, `.env`, `MQL5\`, un dossier personnel ; `--network host` ;
`--privileged` ; passer une variable d'environnement autre que celles du protocole.

### 6.3 Construction de l'image d'une version
- Image de base de la plateforme, épinglée par empreinte, construite depuis le dépôt (`docker/strategy-host/Dockerfile`), Python et
  Nautilus aux versions épinglées.
- Les dépendances d'une stratégie importée sont **déclarées** dans son manifeste, résolues contre une liste autorisée
  (`docs/opensource/REUSE_DECISIONS.md` + liste des paquets permis aux stratégies), installées **à la construction** avec
  `pip install --only-binary=:all: --require-hashes` : aucun `setup.py` n'est exécuté, aucune dépendance n'est installée à l'exécution.
- Le conteneur de construction a le réseau (PyPI) mais **aucun montage** hors du contexte de construction, aucun secret, et ne lance jamais
  le code de la stratégie.
- L'image d'une version est étiquetée par l'empreinte de la version ; elle n'est reconstruite que si l'image de base change.

### 6.4 Les risques demandés par la mission
| Risque | Parade | Risque résiduel | Test |
|---|---|---|---|
| Sortie du conteneur (faille noyau ou runtime) | utilisateur non root, `cap-drop ALL`, `no-new-privileges`, seccomp par défaut, image minimale ; la cible d'une évasion est la VM WSL2 de Docker Desktop, pas Windows directement | réel mais faible ; dépend des mises à jour de Docker Desktop | hors test unitaire ; version de Docker Desktop relevée par `doctor` |
| Accès au système hôte | aucun montage hors des trois cités ; **partage de fichiers de Docker Desktop restreint à `var/sandbox/`** (réglage à faire, lot G1-b) | la VM WSL2 voit `/mnt/c` si le partage n'est pas restreint | `doctor` vérifie le réglage |
| Accès au socket Docker | jamais monté ; aucune variable `DOCKER_HOST` | — | test : le profil refuse un montage de socket |
| Accès aux secrets | environnement vide, aucun montage de `.env` ni du dépôt, le conteneur ne connaît que ses montages | — | test : `os.environ` et `/` inspectés depuis une stratégie de test |
| Réseau indirect (DNS, cœur, base) | `--network none` : pas d'interface hormis `lo` ; la base et le cœur sont injoignables | canaux cachés par le temps de calcul : sans objet (aucune donnée secrète dedans) | test : une stratégie qui tente `socket.connect` échoue |
| Dépendances malveillantes | liste autorisée, wheels seulement, empreintes, construction sans montage | une wheel autorisée compromise en amont | registre des dépendances ; versions épinglées |
| Consommation excessive | `--memory`, `--cpus`, `--pids-limit`, délai par run et par message, taille de ligne bornée | — | test : boucle infinie et fork bomb tuées, cœur sain |
| Processus persistants | `--rm`, `--init`, `--stop-timeout`, le superviseur tue l'arbre ; aucun conteneur détaché | — | test : après arrêt, aucun conteneur `tradingos-*` restant |
| Écriture hors du dossier permis | racine en lecture seule ; seuls `/tmp` (borné, `noexec`) et `/out` (exécuteur) sont inscriptibles ; quota de `/out` vérifié par le worker | remplir `/out` jusqu'au quota | test : écriture dans `/strategy` refusée |
| Données de sortie piégées | le worker valide `RunResult` par schéma, borne les tailles, n'exécute jamais rien de `/out`, ne suit aucun lien symbolique | — | test : sortie trop grande ou malformée = run `failed` |

### 6.5 Exécution des stratégies maison
Processus enfant du superviseur, même venv, mêmes tuyaux, avec une seule précaution : l'environnement passé est vidé des variables
sensibles (comme la fixture de tests le fait déjà). Ce n'est pas une frontière, et le document ne prétend pas que c'en est une.

---

## 7. Secrets

| Secret | Où il est aujourd'hui | Qui le lit | Cible |
|---|---|---|---|
| Mot de passe du courtier | dans MT5, ou dans le coffre d'identifiants existant (`/api/accounts/{id}/credentials`, `SecretStr`) | le cœur, au moment d'une connexion | inchangé ; jamais dans un événement, un manifeste, un journal |
| Jeton du cockpit | `.env` | lanceur, cœur, serveur Next | **Gestionnaire d'identifiants Windows** (paquet `keyring`), `.env` ne garde qu'une référence ; rotation par `governance rotate` |
| Jeton de l'agent MQL5 | `.env` + `MQL5\Files\tradingos_agent.token` | lanceur, cœur, agent MQL5 | écrit par `mt5 prepare` (travail déjà listé) ; rotation documentée |
| Mots de passe PostgreSQL | `docker-compose.yml` (développement) | lanceur, cœur | un rôle de connexion par processus (`tradingos_core`, `tradingos_worker`), mots de passe dans le coffre Windows, créés par Exhorte hors du dépôt (09 §10) |
| Clé FRED | `.env` | cœur | coffre Windows |
| Clé du fournisseur du modèle (agents) | n'existe pas encore | runtime d'agents seulement | coffre Windows ; jamais dans la base, jamais visible d'un agent dans ses outils |
| Jetons des agents | n'existent pas encore | l'agent qui le porte | émis haché en base, remis une fois en clair |

Règles inchangées et étendues : aucun secret dans un modèle d'événement (test existant), dans un manifeste de run, dans un rapport, dans
une sortie d'outil d'agent, dans un artefact ; l'environnement des hôtes, workers, exécuteurs et agents est vidé ; Claude Code ne lit
jamais `.env`.

---

## 8. Audit et traçabilité

| Journal | Ce qu'il garde | Immuabilité |
|---|---|---|
| `public.events` | tous les événements du domaine persistants (`persist=True`), avec `correlationId` | aujourd'hui **convention** (`ON CONFLICT DO NOTHING`, aucun `UPDATE` dans le code) → **déclencheur `refuse_change`** à ajouter (migration `0008`), après vérification qu'aucun code ne modifie la table |
| `public.command_transitions` | chaque changement d'état d'une commande | idem → déclencheur |
| `public.risk_decisions`, `trade_intents` | chaque décision et intention | idem, après vérification |
| `research.*` (historique) | versions, statuts, configurations, jeux, partitions, accès final, expériences, événements de déploiement | **déclencheurs** depuis `0007` |
| `research.agent_action` | chaque appel d'un agent : outil, entrée (résumée si grosse), sortie, statut, durée, objets touchés | déclencheur, écrit par le cœur |
| `governance.human_gesture` | chaque geste renforcé : acte, empreinte, méthode, résultat | déclencheur |
| `research.final_test_access` | chaque lecture de la partition finale | déclencheur (`0007`) |

L'API d'audit (`GET /api/audit/...`, 15 §6.13) permet de remonter un fil : un ordre → sa commande → sa décision → son intention → son
déploiement → son autorisation et le geste qui l'a accordée → la version → ses runs → leurs jeux. **Personne ne peut désactiver un journal
par l'API** ; le compteur `audit.lost` existant reste visible et devient un incident au-delà de zéro.

---

## 9. Sauvegardes et restauration

- **Base** : `pg_dump -Fc` quotidien par une tâche planifiée Windows lancée par le lanceur (`launcher backup`), gardé 14 jours + 8 semaines
  dans `exports/backups/`, copié sur un support **hors du poste** (choix du support : Exhorte ; le dossier du vault synchronisé ne convient
  pas, il contient le dépôt public). Un dump est **vérifié** (restauration dans un conteneur jetable de la même version de TimescaleDB,
  comptage des tables) une fois par mois et avant chaque migration.
- **Avant toute migration** : sauvegarde obligatoire ; `serve` n'applique plus de migration (13 A9). **Construit au lot C5** : le
  lanceur prend le `pg_dump -Fc` et le passe à `db migrate --backup`, qui contrôle l'archive (présente, non vide, signature `PGDMP`, moins
  de 6 h) ; sans elle, seule une raison écrite (`--no-backup "<raison>"`, base jetable) permet de migrer. Ce contrôle porte sur le
  fichier ; la restauration d'essai reste la vérification mensuelle du lot J1.
- **Catalogue et artefacts** : le manifeste de chaque jeu et de chaque artefact est en base (donc sauvegardé) ; les fichiers sont
  reconstructibles depuis leur source (MT5, dépôt d'origine) ou copiés sur le même support, par empreinte (sans doublon).
- **Restauration** : procédure du runbook (`context/infrastructure/runbook.md`, à compléter) — image de la même version que le dump,
  `timescaledb_pre_restore()` / `post_restore()`, puis mise à jour de l'extension (déjà documenté dans la mémoire d'exploitation).
- **Alerte** : `backup_stale` si le dernier dump vérifié a plus de 36 h.

---

## 10. Incidents et réponses

| Incident | Détecté par | Réponse automatique | Réponse humaine |
|---|---|---|---|
| Hôte de stratégie silencieux (> 3 battements) | superviseur des stratégies | entrées du déploiement bloquées ; hôte tué et relancé une fois ; si récidive, déploiement `failed` ; positions gérées par le Position Manager et le Guardian | relire le défaut, relancer ou arrêter |
| Exception dans un rappel de stratégie | SDK (`faults`) via le protocole | idem (un défaut = un incident, ADR 0050) | idem |
| Autorisation expirée en cours de route | Deployment Manager | déploiement `paused` (`authorization_expired`), plus aucune entrée, positions gérées | accorder une nouvelle autorisation |
| Agent hors de son budget ou de ses droits | API / runtime d'agents | tâche `failed`, jeton suspendu si répétition | relire `agent_action` |
| Terminal MT5 relancé par un worker (R16) | gestionnaire de terminaux | worker retiré, terminal orphelin fermé, incident `terminal_orphaned`, entrées du compte bloquées | rouvrir MetaTrader avec l'agent |
| `UNKNOWN` non résolu au-delà du seuil | réconciliation | reste `RECONCILING`, ne devine jamais, incident | vérifier dans MT5 |
| Divergence grave (position portant la trace d'une commande « rien placé ») | réconciliation | `HALT` (existant) | enquête |
| Perte d'audit (`audit.lost > 0`) | santé | incident | vérifier la base |
| Migration en attente au démarrage | `serve` | refus de démarrer, message clair | `db migrate` après sauvegarde |

**Révocation d'urgence** (un seul écran, 18 §3.16) : révoquer tous les jetons d'agents, arrêter tous les déploiements, passer les comptes en
`HALTED`. Chaque geste est séparé, dans le sens de la sécurité, sans geste renforcé.

---

## 11. Invariants financiers et ce qui les tient

| Invariant | Tenu par | Test |
|---|---|---|
| Aucun `OPEN` sans `RiskDecision` approuvée, non expirée, non consommée, du même déploiement | `domain/execution/validation.py` (existant) étendu au `decisionId` et au `deploymentId` | unitaire + contrat du protocole |
| Une `UNKNOWN` n'est jamais rejouée | table de transitions (existant) | unitaire (existant) |
| Une seule autorité d'exécution | seul le cœur a le lien de l'agent ; aucun hôte n'a de jeton | architecture : aucun module de `platform/` n'importe `infrastructure/mt5` ni `services/senders` |
| La taille n'est jamais agrandie par une stratégie | protocole sans champ « volume imposé » ; décision du cœur ≤ aperçu | contrat |
| Minimum des limites applicables | `resolve_risk_allowance(extra_caps=…)` + porte du portefeuille | unitaire |
| Refus par défaut si donnée ou règle inconnue | portes existantes + `DeploymentGate` absent = refus | unitaire |
| Positions protégées quand une entrée est bloquée | Position Manager et Guardian ne dépendent pas des déploiements (ADR 0033) | intégration |
| Réconciliation avec l'état réel du courtier | existant | intégration (existant) |
| Aucun remplissage simulé dans le journal d'un compte | `PAPER` → `research.paper_fill` ; contrainte : une commande du noyau a toujours un compte réel ou démo | architecture + base |
| Un déploiement `DEMO`/`LIVE` ne démarre que sous autorisation valide du même niveau | déclencheur `deployment_gate` (`0007`) + vérification au démarrage et à chaque intention | base (existant) + service |
| Aucun agent ne peut créer une autorisation, approuver, changer une limite | liste de refus codée, rôles, RLS, absence d'outil | base (existant) + unitaire + architecture |

---

## 12. Tests de sécurité à écrire (répartis par lot en 21)

1. Chaque opération de l'API déclare une capacité ; aucune opération d'écriture n'est accessible à `read:*`.
2. Un jeton d'agent ne peut pas être émis avec une capacité de la liste de refus.
3. Une requête d'agent tourne sous `tradingos_agent` (vérifié par `current_user` dans la transaction).
4. Geste renforcé : preuve rejouée, preuve pour un autre acte, preuve expirée → refus.
5. Profil du conteneur : réseau, écriture, environnement, socket, ressources (§6.4).
6. Protocole des hôtes : ligne trop longue, `seq` non croissant, message inconnu, quantité imposée, intention sans stop → refus et défaut.
7. `serve` refuse de démarrer avec une migration en attente.
8. Un worker de lecture ne devient jamais parent de `terminal64.exe` (A10) — test avec un faux terminal.
9. Aucun champ secret dans les nouveaux modèles (extension du test existant).
10. Journaux immuables : `UPDATE`/`DELETE`/`TRUNCATE` refusés sur les tables du §8.
