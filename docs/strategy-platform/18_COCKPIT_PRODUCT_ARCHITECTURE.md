# 18 — Architecture produit du cockpit

Date : 2026-11-26. Statut : **référence du cockpit cible** (phase 6). Ce document décide la navigation, les 17 écrans, les composants, le
rafraîchissement des données, les permissions vues de l'interface et l'ordre de construction. Il s'appuie sur 13 (contextes), 14
(arborescence), **15 §6 (routes, exactes) et §7 (événements)**, 19 (capacités, geste renforcé). Il remplace, pour la cible, l'amendement du
2026-11-14 de `context/frontend/information_architecture.md` (six écrans d'un poste S01) ; ce document-là garde l'histoire.

Toutes les routes citées ici sont relatives à `http://127.0.0.1:8000/api` (15 §6.1). Un écran n'utilise **que** des routes de 15 ; une route
qui manque se demande dans 15 d'abord, jamais par un appel ad hoc.

---

## 1. Principes

1. **Le cockpit ne connaît que l'API.** Il ne lit ni la base, ni un fichier, ni l'organisation des paquets Python. Ses types viennent de
   `lib/api/generated.ts` (`gen-types`), un test échoue s'ils sont périmés.
2. **Il n'évalue aucune règle.** Il affiche ce que le cœur calcule (risque, preuves d'un statut, compatibilité, conflits) et envoie des
   gestes humains. Un refus est **une réponse du cœur** (charte, principe 9), affichée avec son code ; un bouton masqué ou désactivé n'est
   jamais la seule protection.
3. **Pas d'écran avant son API.** Un écran entre dans la navigation le jour où ses routes existent et sont testées (§9). Pas de page
   « bientôt disponible ».
4. **Un écran, une question** (règle de 2026-09-20, gardée). Chaque entrée de navigation porte sa question en sous-titre (`nav.ts`).
5. **Dense mais lisible.** Tableaux compacts, chiffres alignés à droite, unités toujours écrites, un seul accent par panneau (ADR 0017).
6. **Aucun score global.** Toute métrique est affichée avec son `n` ; `lowSample: true` (15 §1.7) se voit (pastille « petit échantillon »).
7. **Les limites d'une mesure sont écrites à côté d'elle**, pas dans une aide :
   - run en barres : bandeau `bars_mode` (« barres OHLC : le chemin intrabarre est supposé ») ;
   - jeu synthétique : bandeau « données synthétiques, aucune valeur de preuve » ;
   - tout écran de résultats : « une mesure du passé n'est pas une prévision » ;
   - `not_modelled` du manifeste (swap, latence, calendrier, connexion) listé sous le résumé.
8. **Environnement et autorisation se montrent séparément** (ADR 0049) : deux badges, jamais un seul.
9. **Données non fiables visibles.** Le mécanisme existant (`useIsDataUntrusted`, socket en retard ou mort) grise les chiffres temps réel et
   l'écrit ; une liste paginée garde l'heure de sa dernière lecture.
10. **Le cockpit est humain.** Il porte le principal `human:exhorte`. Les agents n'ont pas d'interface : on voit leurs tâches, leurs actions
    et leurs propositions (Agent Center), jamais « en leur nom ».

---

## 2. Navigation

### 2.1 Quatre espaces de travail et un centre

| Espace | Question de l'espace | Écrans |
|---|---|---|
| **Command Center** (`/`) | Où en est tout, maintenant ? | Command Center |
| **Opérer** (`/operate`) | Qu'est-ce qui tourne sur un compte, et dans quelles limites ? | Trading Center, Portfolio, Risk Center, Deployment Manager |
| **Rechercher** (`/research`) | Qu'a-t-on mesuré, et que vaut la mesure ? | Research Studio, Backtesting Center, Optimization Center, Analytics, Trade Explorer |
| **Construire** (`/build`) | Avec quoi travaille-t-on ? | Strategy Library, Strategy Inspector, Data Center, AI Agent Center |
| **Administrer** (`/admin`) | Qu'est-ce qui est branché, et qui peut faire quoi ? | Account Management, System Monitoring, Settings |

La barre latérale garde ses trois blocs visuels actuels (`SECTION_LABELS`), étendus à quatre : Opérer, Rechercher, Construire, Administrer.
Settings reste épinglé en bas (`SETTINGS_ITEM`). Le Command Center est en tête, hors section.

### 2.2 Routes Next.js cibles (`app/(cockpit)/`)

```text
app/(cockpit)/
├── page.tsx                                              Command Center                      /
├── operate/
│   ├── trading/page.tsx                                  Trading Center                      /operate/trading
│   ├── trading/journal/page.tsx                          journal des comptes (ex /journal)
│   ├── trading/journal/[brokerPositionId]/page.tsx       dossier d'un trade live (ex /journal/[brokerPositionId])
│   ├── portfolio/page.tsx                                Portfolio
│   ├── risk/page.tsx                                     Risk Center (ex /risk)
│   ├── deployments/page.tsx                              Deployment Manager (liste)
│   ├── deployments/new/page.tsx                          création d'un déploiement
│   └── deployments/[deploymentId]/page.tsx               détail d'un déploiement
├── research/
│   ├── page.tsx                                          Research Studio (expériences)
│   ├── experiments/[experimentId]/page.tsx               une expérience
│   ├── backtests/page.tsx                                Backtesting Center
│   ├── backtests/[runId]/page.tsx                        un run (résumé, manifeste, lien Analytics)
│   ├── optimization/page.tsx                             Optimization Center
│   ├── optimization/[studyId]/page.tsx                   une étude
│   ├── analytics/page.tsx                                Analytics (un run, un déploiement, une comparaison)
│   └── trades/page.tsx                                   Trade Explorer (?source=run:<id> | deployment:<id>)
├── build/
│   ├── strategies/page.tsx                               Strategy Library
│   ├── strategies/import/page.tsx                        import
│   ├── strategies/[strategyId]/page.tsx                  une stratégie et ses versions
│   ├── strategies/[strategyId]/versions/[versionId]/page.tsx   Strategy Inspector
│   ├── data/page.tsx                                     Data Center
│   ├── data/[datasetId]/page.tsx                         un jeu
│   ├── agents/page.tsx                                   AI Agent Center
│   └── agents/tasks/[taskId]/page.tsx                    une tâche
└── admin/
    ├── accounts/page.tsx                                 Account Management (ex /account)
    ├── system/page.tsx                                   System Monitoring (ex /system)
    ├── settings/page.tsx                                 Settings (ex /settings)
    └── audit/[correlationId]/page.tsx                    fil d'audit (lien depuis tout objet)
```

Les fichiers partagés (`layout.tsx`, `loading.tsx`, `error.tsx` du groupe `(cockpit)`) restent. Un `loading.tsx` et un `error.tsx` par
espace de travail affichent l'état propre à l'espace.

### 2.3 Redirections des routes actuelles

Dans `next.config.ts`, à côté de `/comptes → /account` existant. **307 (temporaire)** pendant la migration, **308** après le lot H6.

| Ancienne route | Nouvelle route | Quand |
|---|---|---|
| `/risk` | `/operate/risk` | H5 |
| `/account` | `/admin/accounts` | H6 (et `/comptes` pointe directement sur `/admin/accounts`) |
| `/settings` | `/admin/settings` | H6 |
| `/system` | `/admin/system` | H6 |
| `/journal` | `/operate/trading/journal` | H5 |
| `/journal/[brokerPositionId]` | `/operate/trading/journal/[brokerPositionId]` | H5 |
| `/setups` | gardée telle quelle jusqu'au portage de S01 (D4) et à son déploiement `DEMO` (G3), puis `/operate/deployments?strategyId=s01-sweep-aligned` | après G3 |

Aucune ancienne route ne disparaît sans redirection : un signet d'Exhorte doit toujours mener quelque part.

---

## 3. Les écrans

Notation des actions : **capacité** (19 §3) ; **[G]** = geste renforcé exigé (19 §4) ; **[202]** = travail long (réponse `202 {jobId}`,
suivi par `job.*`). États : *chargement* = squelettes de la forme finale (jamais un écran blanc) ; *vide* = phrase qui dit quoi faire ;
*erreur* = code du cœur + message + bouton « réessayer » ; `unreachable` = bandeau du cœur injoignable (existant).

### 3.1 Command Center — `/`
**Question :** où en est tout, maintenant ? **Pour :** Exhorte, au premier regard de la journée et en séance.

| | |
|---|---|
| Affiche | état de chaque compte (`AUTONOMOUS` / `HALTED`) ; déploiements `running` par environnement avec badges env + autorisation ; positions ouvertes de tous les comptes (tableau existant) ; P&L du jour par compte ; incidents ouverts ; autorisations qui expirent (< 24 h) ; tâches d'agents `awaiting_human` ; file de travaux (en cours, en attente, morts) ; « pourquoi pas de trade » (existant) |
| Actions | `finance:halt` arrêt d'urgence d'un compte (sans geste) ; `deploy:stop` « arrêter tous les déploiements » (`POST /deployments/emergency-stop`, sans geste, confirmation simple) ; `finance:close_all` « fermer toutes les positions » (existant) ; liens vers chaque objet |
| API | `GET /system/status`, `GET /why-no-trade`, `GET /accounts`, `GET /accounts/{id}/positions`, `GET /accounts/{id}/snapshot`, `GET /deployments?status=running`, `GET /system/incidents`, `GET /jobs?status=leased`, `GET /agents/tasks?status=awaiting_human`, `POST /accounts/{id}/halt`, `POST /deployments/emergency-stop`, `GET /execution/close-all/preview`, `POST /execution/close-all` |
| Événements | `system.snapshot`, `account.*`, `position.*`, `deployment.*`, `authorization.expiring`, `authorization.expired`, `host.silent`, `host.faulted`, `system.incident_opened`, `system.incident_resolved`, `job.dead`, `agent.task_status_changed`, `agent.awaiting_human` |
| Vide | « Aucun déploiement en marche » + lien Deployment Manager ; « aucune position » |
| Alertes | hôte silencieux ou en défaut ; autorisation expirée ; compte `HALTED` ; `audit.lost > 0` ; sauvegarde périmée (`backup_stale`) ; migration en attente |
| Relations | chaque ligne mène à son écran : déploiement → Deployment Manager, position → dossier du trade, incident → System Monitoring, tâche → Agent Center |

### 3.2 Research Studio — `/research`
**Question :** quelles hypothèses sont ouvertes, et où en est chacune ? **Pour :** Exhorte en recherche ; lecture des propositions d'agents.

| | |
|---|---|
| Affiche | expériences : titre, hypothèse, type, essais prévus / réels, versions et jeu, statut, conclusion, auteur (humain ou `agent:<id>`) ; compteur d'accès à `FINAL_TEST` par version |
| Actions | `research:experiment:register` enregistrer une expérience (hypothèse, protocole, essais prévus) **avant** tout run ; lancer runs, études, analyses de robustesse rattachés [202] ; conclure (humain) ; `research:final_test` lancer un run sur `FINAL_TEST` avec motif obligatoire (dialogue qui rappelle le compteur actuel) |
| API | `GET /research/experiments`, `GET /research/experiments/{experimentId}`, `POST /research/experiments`, `POST /research/experiments/{experimentId}/conclusion`, `POST /research/runs`, `POST /research/studies`, `POST /research/robustness`, `GET /research/robustness/{jobId}`, `POST /research/final-test-runs` |
| Événements | `research.experiment_registered`, `research.experiment_concluded`, `research.final_test_accessed`, `run.completed`, `run.failed`, `study.completed`, `job.*` |
| Vide | « Une expérience commence par une hypothèse écrite » + formulaire |
| Alertes | essais réels > essais prévus ; accès répétés à `FINAL_TEST` pour une même version ; données synthétiques dans une expérience |
| Relations | → Backtesting (runs), Optimization (études), Analytics (comparaison), Strategy Inspector (versions) |

Le formulaire d'expérience refuse côté serveur ce qui manque (`validation_failed`) ; l'interface n'ajoute pas de règle (par exemple, elle
n'impose pas elle-même un nombre d'essais minimal).

### 3.3 Strategy Library — `/build/strategies`
**Question :** de quelles stratégies dispose-t-on, et dans quel état ? **Pour :** Exhorte ; agents (lecture via API, pas l'écran).

| | |
|---|---|
| Affiche | stratégies : nom, origine (`builtin`, `zip`, `file`, `git`, `agent`), cadre, licence et son statut, dernière version et son statut courant, nombre de versions, déploiements actifs |
| Actions | `strategy:import` importer (page `/build/strategies/import` : ZIP, dossier, dépôt Git + commit) [202] ; ouvrir une stratégie ; `strategy:version:create` créer une version ou une variante ; `strategy:license:declare` déclarer l'autorisation d'un code sans licence |
| API | `GET /strategies`, `POST /strategies/imports`, `GET /strategies/imports/{jobId}`, `GET /strategies/{strategyId}`, `GET /strategies/{strategyId}/versions`, `POST /strategies/{strategyId}/versions`, `POST /strategy-versions/{versionId}/license-declaration` |
| Événements | `strategy.version_created`, `strategy.version_status_changed`, `job.succeeded` / `job.failed` (kind `strategy.import`) |
| Vide | « Aucune stratégie : importer ou enregistrer une stratégie maison » |
| Erreurs propres | `license_unknown` (import bloqué, bouton « déclarer »), `import_limit_exceeded`, `import_unsafe` (le rapport d'import dit quoi) |
| Relations | → Strategy Inspector (version) ; → Deployment Manager (déploiements de la stratégie) |

### 3.4 Strategy Inspector — `/build/strategies/[strategyId]/versions/[versionId]`
**Question :** que fait cette version, peut-on lui faire confiance, et qu'a-t-elle prouvé ? **Pour :** Exhorte avant d'approuver.

| | |
|---|---|
| Affiche | onglets : **Résumé** (manifeste, empreintes code / dépendances / schéma, parent, auteur, licence) · **Règles** (rapport d'inspection : entrées, sorties, filtres, indicateurs, stops, cibles, chaque constat avec `file:line`) · **Sécurité** (appels interdits : `submit_order` direct, réseau, sous-processus, fichiers) · **Compatibilité** (moteur, données, ordres ; `engine_incompatible` avec raisons) · **Code** (arborescence et fichiers, lecture seule) · **Paramètres** (schéma, configurations et leurs empreintes) · **Preuves** (runs par partition, études, accès `FINAL_TEST`, nombre d'essais) · **Statuts** (historique complet) · **Différences** (avec une autre version) |
| Actions | `strategy:inspect` relancer une inspection [202] ; `strategy:version:create` nouvelle configuration (formulaire généré depuis le schéma JSON, §4.4) ; lancer un backtest de cette version (→ Backtesting) ; `strategy:approve` **approuver [G]** ; `strategy:retire` retirer |
| API | `GET /strategy-versions/{versionId}`, `GET /strategy-versions/{versionId}/inspections`, `POST /strategy-versions/{versionId}/inspections`, `GET /strategy-versions/{versionId}/source`, `GET /strategy-versions/{versionId}/diff/{otherVersionId}`, `GET /strategy-versions/{versionId}/params-schema`, `GET /strategy-versions/{versionId}/configs`, `POST /strategy-versions/{versionId}/configs`, `POST /strategy-versions/{versionId}/status`, `GET /research/runs?versionId=…`, `POST /governance/gestures/challenge` |
| Événements | `strategy.inspection_completed`, `strategy.version_status_changed`, `strategy.config_created`, `run.completed`, `research.final_test_accessed` |
| Approbation | le bouton ouvre un panneau qui **reprend ce que le cœur rend** (preuves, avertissements `bars_mode`, synthétique, `lowSample`, compteur `FINAL_TEST`) puis le dialogue de geste (§6.3). Un refus (`gesture_invalid`, `validation_failed`) s'affiche tel quel |
| Alertes | constats de sécurité ; incompatibilité ; licence `incompatible` (déploiement `LIVE` bloqué : `license_live_blocked`) ; version écrite par un agent (badge permanent `agent:<id>`) |
| Relations | ← Library ; → Backtesting, Research Studio, Deployment Manager (« déployer cette version », si `APPROVED`) |

Les constats écrits par un agent (explications, faiblesses) sont affichés comme **propositions**, avec leur auteur, jamais mêlés au rapport
de l'inspecteur.

### 3.5 Backtesting Center — `/research/backtests`
**Question :** quels runs ont tourné, sur quoi, et sont-ils rejouables ? **Pour :** Exhorte ; suivi des runs mis en file par les agents.

| | |
|---|---|
| Affiche | runs : version, configuration, jeu et partition, mode (`quotes` / `trades` / `bars`), coûts, graine, statut, durée, auteur, résumé (trades, P&L net, drawdown max), avertissements ; détail `/research/backtests/[runId]` : manifeste complet et son empreinte, `not_modelled`, refus du risque par code, défauts de stratégie |
| Actions | `research:run` nouveau run (version, configuration, jeu, partition `TRAIN`/`VALIDATION`, mode, coûts, graine) [202] ; annuler (auteur ou humain) ; rejouer à l'identique (même spécification, nouvelle graine interdite par défaut) ; ouvrir dans Analytics, Trade Explorer |
| API | `GET /research/runs`, `GET /research/runs/{runId}`, `POST /research/runs`, `POST /research/runs/{runId}/cancel`, `GET /jobs/{jobId}`, `GET /data/datasets`, `GET /strategy-versions/{versionId}/configs` |
| Événements | `job.queued`, `job.started`, `job.progress` (télémétrie), `run.completed`, `run.failed`, `job.cancelled` |
| Vide | « Aucun run : choisir une version et un jeu » |
| Erreurs propres | `final_test_locked` (le formulaire ne propose pas `FINAL_TEST`, le cœur refuse de toute façon) |
| Relations | → Analytics, Trade Explorer, Research Studio (expérience), Strategy Inspector |

### 3.6 Optimization Center — `/research/optimization`
**Question :** quelles études tournent, et leurs meilleurs essais tiennent-ils hors de l'échantillon ? **Pour :** Exhorte.

| | |
|---|---|
| Affiche | études : expérience, version, jeu, partition (`TRAIN` / `VALIDATION` seulement), sampler, objectifs, essais faits / prévus, statut ; détail : essais (tableau), meilleurs essais, front de Pareto (ECharts), importance des paramètres, sensibilité, Sharpe dégonflé avec le **nombre réel d'essais** |
| Actions | `research:run` nouvelle étude (espace de recherche dérivé du schéma des paramètres, éditable dans ses bornes) [202] ; annuler (travail) ; créer une configuration depuis un essai (`POST /strategy-versions/{versionId}/configs`) ; lancer la validation de cette configuration (→ Backtesting sur `VALIDATION`) |
| API | `GET /research/studies`, `POST /research/studies`, `GET /research/studies/{studyId}`, `GET /research/experiments/{experimentId}`, `GET /jobs?kind=study.run`, `POST /jobs/{jobId}/cancel`, `POST /strategy-versions/{versionId}/configs` |
| Événements | `study.trial_completed` (télémétrie), `study.completed`, `job.*` |
| Vide | « Une étude se rattache à une expérience » + lien Research Studio |
| Alertes | essais > prévus ; meilleur essai isolé (sensibilité forte) ; partition `FINAL_TEST` jamais proposée |
| Relations | ← Research Studio ; → Backtesting, Strategy Inspector |

### 3.7 Analytics — `/research/analytics`
**Question :** que vaut la mesure d'un run, d'un déploiement, ou d'une comparaison ? **Pour :** Exhorte.

| | |
|---|---|
| Affiche | pour une source (`?runId=` ou `?deploymentId=`) : métriques de 15 §1.7 avec `n` et `lowSample` ; courbe de capital et drawdown (ECharts) ; répartitions par séance, jour, instrument, sens, `tag` ; distribution des résultats ; périodes de sous-performance ; comparaison jusqu'à 8 runs (`?runIds=`) côte à côte, courbes normalisées |
| Actions | choisir la source et la répartition ; ouvrir un trade (→ Trade Explorer) ; exporter le rapport (`POST /analytics/reports` → travail `report.render`, puis `GET /analytics/reports/{jobId}`) |
| API | `GET /analytics/runs/{runId}/metrics`, `GET /analytics/runs/{runId}/equity`, `GET /analytics/runs/{runId}/breakdowns`, `GET /analytics/compare`, `GET /analytics/deployments/{deploymentId}/metrics` |
| Événements | `run.completed` (relecture si la source vient de finir) ; `position.closed` pour une source déploiement |
| Vide | « Choisir un run ou un déploiement » |
| Avertissements | bandeaux du §1.7 ; comparaison de runs aux coûts ou aux modes différents signalée colonne par colonne |
| Relations | ← Backtesting, Deployment Manager ; → Trade Explorer |

### 3.8 Trade Explorer — `/research/trades`
**Question :** que s'est-il passé, trade par trade ? **Pour :** Exhorte.

| | |
|---|---|
| Affiche | tableau paginé des trades d'une source (`?source=run:<runId>` ou `deployment:<deploymentId>`) : entrée, sortie, sens, volume, R, MAE, MFE, durée, séance, `tag`, coûts ; panneau de rejeu : bougies ou cotations autour du trade (lightweight-charts), ordres, stop et cible initiaux, sortie, avec la mention TradingView |
| Actions | filtrer (R, sens, séance, tag, issue) ; ouvrir le rejeu ; ouvrir le fil d'audit d'un trade live (`/admin/audit/[correlationId]`) |
| API | `GET /analytics/runs/{runId}/trades`, `GET /analytics/runs/{runId}/trades/{tradeId}/replay`, pour un déploiement live : `GET /journal/trades`, `GET /journal/trades/{position}`, `GET /audit/trace/{correlationId}` |
| Événements | `position.closed` (source déploiement) |
| Vide | « Aucun trade dans cette source » |
| Limites | rejeu d'un run en barres : pastille `bars_mode` sur le graphique ; MAE / MFE absents si le run n'a pas les cotations |
| Relations | ← Analytics, Backtesting, Trading Center (journal) |

Le dossier d'un trade live (`/operate/trading/journal/[brokerPositionId]`, existant, « numbers only », ADR 0018) reste ; le Trade Explorer
y renvoie pour la chaîne intention → décision → commande → résultat.

### 3.9 Portfolio — `/operate/portfolio`
**Question :** que représentent ensemble les stratégies qui tournent, par compte ? **Pour :** Exhorte en séance.

| | |
|---|---|
| Affiche | par compte : risque ouvert agrégé contre le budget, budget restant, exposition par instrument et par direction, part de chaque déploiement, allocations actives contre les limites du compte ; conflits récents (intention refusée `portfolio:opposing_intent`, `portfolio:budget_exhausted`) avec la stratégie gagnante et la perdante |
| Actions | aucune écriture : les allocations se règlent dans le Deployment Manager ; liens vers chaque déploiement |
| API | `GET /portfolio`, `GET /portfolio/conflicts`, `GET /portfolio/allocations` |
| Événements | `portfolio.exposure_updated` (télémétrie), `portfolio.conflict_refused`, `position.*`, `deployment.*` |
| Vide | « Aucun déploiement sur un compte de courtier » |
| Alertes | budget de risque ouvert > 80 % ; conflit répété entre deux déploiements |
| Relations | → Deployment Manager, Risk Center, Trading Center |

### 3.10 Trading Center — `/operate/trading`
**Question :** que se passe-t-il sur les comptes, ordre par ordre ? **Pour :** Exhorte en séance.

| | |
|---|---|
| Affiche | onglets : **Positions** (tous comptes, propriétaire = déploiement, stop, cible, R latent) · **Ordres** (ordres en attente) · **Commandes** (registre du noyau : états, `UNKNOWN`, réconciliation) · **Journal** (ex `/journal`, existant) · **Live** (déploiements `DEMO`/`LIVE` : dernière intention, dernière décision et sa limite liante `binding`, état de l'hôte) |
| Actions | gestes existants : fermer une position, annuler un ordre, « fermer toutes les positions », lancer une réconciliation ; suspendre un déploiement (`deploy:broker:operate` ou `deploy:stop`) ; aucune ouverture manuelle |
| API | `GET /accounts/{id}/positions`, `GET /accounts/{id}/orders`, `GET /execution/state`, `GET /execution/commands`, `GET /execution/commands/{id}`, `POST /execution/commands` (fermeture, annulation), `POST /execution/reconciliation/run`, `GET /execution/reconciliation`, `GET /journal/trades`, `GET /journal/compliance`, `GET /deployments?environment=DEMO`, `GET /deployments?environment=LIVE`, `POST /deployments/{deploymentId}/pause`, `GET /risk/decisions` |
| Événements | `position.*`, `positions.snapshot`, `execution.*`, `reconciliation.*`, `deployment.*`, `host.*`, `risk.approved`, `risk.rejected` |
| Vide | « Aucune position ouverte » ; « aucun déploiement sur compte » |
| Alertes | commande `UNKNOWN` ou `RECONCILING` au-delà du seuil ; position sans stop ; position sans propriétaire connu (gérée par le Guardian seul) ; agent MQL5 déconnecté |
| Relations | → dossier du trade, Deployment Manager, Risk Center, fil d'audit |

### 3.11 Risk Center — `/operate/risk`
**Question :** combien reste-t-il avant chaque limite, et qui l'a fixée ? **Pour :** Exhorte.

| | |
|---|---|
| Affiche | par compte : portes et leur état (existant), limites consommées (jour, semaine, total, trades, positions), grille dynamique, verrous et leur historique, politique effective avec la source de chaque limite (compte, fournisseur, allocation), planchers FTMO, dernières décisions refusées par code, verdict du Guardian ; état du compte `AUTONOMOUS` / `HALTED` |
| Actions | `finance:halt` arrêt d'urgence (sans geste) ; `finance:resume` reprendre **[G]** ; acquitter un verrou (`POST /risk/lockouts/{id}/acknowledge`, **[G]** par `finance:resume`) ; kill switch manuel (`POST /risk/lockouts`) ; changer les règles du compte : lien vers Settings (`finance:rules:write` **[G]**) |
| API | `GET /risk/state`, `GET /risk/can-i-trade`, `GET /risk/decisions`, `GET /risk/decisions/{id}`, `GET /risk/lockouts`, `POST /risk/lockouts`, `POST /risk/lockouts/{id}/acknowledge`, `GET /accounts/{id}/effective-policy`, `GET /accounts/{id}/provider-loss`, `GET /guardian`, `POST /accounts/{id}/halt`, `POST /accounts/{id}/resume`, `GET /portfolio/allocations` |
| Événements | `risk.*`, `account.rules_changed`, `account.snapshot` (télémétrie) |
| Alertes | verrou actif ; budget du jour > 80 % ; règles non écrites (refus par défaut) |
| Relations | → Settings (règles), Portfolio, Trading Center |

### 3.12 Data Center — `/build/data`
**Question :** de quelles données dispose-t-on, d'où viennent-elles, et sont-elles saines ? **Pour :** Exhorte ; suivi des imports d'agents.

| | |
|---|---|
| Affiche | sources (terminaux MT5, dossiers, synthétique) ; instruments et spécifications (provenance, date) ; calendriers de séance ; jeux : instrument, type (`quotes`/`trades`/`bars`), source, période, lignes, empreinte, `synthetic`, partitions, verdict qualité ; détail `/build/data/[datasetId]` : rapport de qualité (trous, doublons, cotations croisées, spreads aberrants), aperçu, runs qui l'utilisent |
| Actions | `data:import` importer (source, instrument, type, période, `synthetic`) [202] ; `data:partition:declare` déclarer les partitions (humain : dates `TRAIN < VALIDATION < FINAL_TEST`, immuables une fois écrites, dialogue de confirmation qui le dit) ; archiver |
| API | `GET /data/sources`, `GET /data/instruments`, `GET /data/sessions`, `POST /data/datasets/imports`, `GET /data/datasets`, `GET /data/datasets/{datasetId}`, `GET /data/datasets/{datasetId}/quality`, `GET /data/datasets/{datasetId}/preview`, `POST /data/datasets/{datasetId}/partitions`, `POST /data/datasets/{datasetId}/archive` |
| Événements | `dataset.import_started`, `dataset.available`, `dataset.rejected`, `dataset.partitions_declared`, `job.*` |
| Vide | « Aucun jeu : importer depuis MT5 (MetaTrader ouvert) ou un fichier » |
| Alertes | jeu synthétique (bandeau permanent) ; qualité `warn` ; source MT5 indisponible (MetaTrader fermé) |
| Règle visible | l'aperçu ne montre jamais `FINAL_TEST` (le cœur refuse ; l'interface n'offre pas la plage) |
| Relations | → Backtesting (nouveau run sur ce jeu), Research Studio |

### 3.13 Deployment Manager — `/operate/deployments`
**Question :** quelle version tourne où, sous quelle autorisation, et jusqu'à quand ? **Pour :** Exhorte.

| | |
|---|---|
| Affiche | déploiements : stratégie et version, configuration, **badge environnement** et **badge autorisation** (séparés), compte, statut (`created`, `running`, `suspended`, `stopped`, `failed`), état de l'hôte (processus / conteneur, battement, retard des données), allocation, priorité ; détail : événements (`deployment_event`), autorisations (accordée par, quand, échéance, révocation), positions et décisions récentes, journal de l'hôte |
| Actions | créer (`/operate/deployments/new` : version `APPROVED` pour `DEMO`/`LIVE`, configuration, environnement, compte, allocation, instruments, priorité) — `deploy:simulated` ou `deploy:broker:operate` ; démarrer (`LIVE` **[G]**) ; suspendre ; reprendre (`LIVE` **[G]**) ; arrêter (`drain` / `now`) ; modifier l'allocation (`PATCH /deployments/{id}/allocation`, **[G]** si un plafond monte en `LIVE`) ; remplacer la version ; arrêt d'urgence de tous ; `authorize:demo` / `authorize:live` accorder une autorisation **[G]** (échéance obligatoire, `LIVE` ≤ 30 jours) ; révoquer (sans geste) |
| API | `GET /deployments`, `POST /deployments`, `GET /deployments/{deploymentId}`, `POST /deployments/{deploymentId}/start`, `POST /deployments/{deploymentId}/pause`, `POST /deployments/{deploymentId}/resume`, `POST /deployments/{deploymentId}/stop`, `POST /deployments/{deploymentId}/replace`, `POST /deployments/emergency-stop`, `GET /deployments/{deploymentId}/events`, `POST /deployments/{deploymentId}/authorizations`, `POST /authorizations/{authorizationId}/revoke`, `GET /runtime/hosts`, `GET /runtime/hosts/{deploymentId}/logs`, `GET /strategies`, `GET /accounts` |
| Événements | `deployment.*`, `authorization.*`, `host.*` |
| Vide | « Aucun déploiement » + « déployer une version approuvée » |
| Erreurs propres | `version_not_approved`, `authorization_missing`, `authorization_expired`, `authorization_revoked`, `license_live_blocked` |
| Alertes | autorisation qui expire (24 h, 1 h) ; hôte silencieux ou en défaut ; déploiement `failed` |
| Relations | ← Strategy Inspector ; → Trading Center, Portfolio, Analytics (métriques du déploiement), Trade Explorer |

Création d'un `LIVE` : le formulaire affiche en tête, en ton `destructive`, compte réel, version, allocation et échéance, puis le dialogue de
geste. Aucun préremplissage d'une autorisation `LIVE`.

### 3.14 AI Agent Center — `/build/agents`
**Question :** que font les agents, avec quels droits, et qu'attendent-ils de moi ? **Pour :** Exhorte.

| | |
|---|---|
| Affiche | agents : profil, outils et leurs capacités, budget et consommation, état du jeton (échéance, révoqué), tâches en cours ; tâches : but, entrées, statut (`proposed`, `accepted`, `running`, `done`, `failed`, `rejected`, `awaiting_human`), actions journalisées (outil, capacité, entrée résumée, sortie, durée, objets touchés), propositions en attente ; registre des outils |
| Actions | `agents:manage` enregistrer un agent ; désactiver (sans geste) ; créer une tâche ; accepter / rejeter / annuler une tâche ; **agir sur une proposition** = ouvrir l'écran de l'acte (par exemple Strategy Inspector pour approuver) : l'humain fait le geste lui-même, l'agent n'est jamais l'auteur de l'acte ; émettre un jeton : lien vers Settings (`governance:tokens` **[G]**) |
| API | `GET /agents`, `GET /agents/{agentId}`, `POST /agents`, `POST /agents/{agentId}/disable`, `GET /agents/tools`, `POST /agents/tasks`, `GET /agents/tasks`, `GET /agents/tasks/{taskId}`, `POST /agents/tasks/{taskId}/accept`, `POST /agents/tasks/{taskId}/reject`, `POST /agents/tasks/{taskId}/cancel`, `GET /agents/tasks/{taskId}/actions` |
| Événements | `agent.task_created`, `agent.task_status_changed`, `agent.action_recorded` (télémétrie), `agent.awaiting_human`, `governance.token_revoked` |
| Vide | « Aucun agent enregistré » |
| Alertes | budget dépassé ; refus `capability_missing` répétés (un agent qui cherche une porte) ; tâche `awaiting_human` |
| Relations | → objets touchés (versions, runs, jeux) ; → fil d'audit ; → Settings (jetons) |

Le texte écrit par un agent est rendu comme **texte brut** (aucun HTML, aucun lien actif vers l'extérieur) : une sortie d'agent est une
donnée, pas une interface.

### 3.15 Account Management — `/admin/accounts`
**Question :** quels comptes sont branchés, identifiés comment, sous quelles règles du fournisseur ? **Pour :** Exhorte.

| | |
|---|---|
| Affiche | (existant, ex `/account`) comptes, identification (signaux indépendants), produit du fournisseur et ses règles sourcées, politique effective, objectifs, commission mesurée, environnement **du compte** (`DEMO` / `LIVE`, distinct de l'environnement d'un déploiement) ; + déploiements liés au compte, état `AUTONOMOUS` / `HALTED` |
| Actions | gestes existants (enregistrer, connecter, déconnecter, renommer, archiver, identifiants dans le coffre) ; `finance:halt` / `finance:resume` **[G]** |
| API | `GET /accounts`, `POST /accounts`, `POST /accounts/discover`, `POST /accounts/rules-preview`, `GET /accounts/{id}`, `GET /accounts/{id}/profile`, `GET /accounts/{id}/effective-policy`, `POST /accounts/{id}/connect`, `POST /accounts/{id}/disconnect`, `PUT /accounts/{id}/trading`, `GET /active-account`, `PUT /active-account`, `POST /accounts/{id}/halt`, `POST /accounts/{id}/resume`, `GET /deployments?accountId=…` |
| Événements | `account.*`, `agent.connected`, `agent.disconnected` (agent MQL5) |
| Relations | → Settings (règles), Risk Center, Deployment Manager |

### 3.16 System Monitoring — `/admin/system`
**Question :** chaque pièce du système est-elle vivante, et sinon laquelle ? **Pour :** Exhorte.

| | |
|---|---|
| Affiche | (existant, ex `/system`) démarrage et conditions, terminaux MT5 et agents, commandes envoyées ; + composants du 13 §12 : file de travaux (profondeur, plus vieux travail, morts), workers (vivants, bail), hôtes (par déploiement), catalogue (disque), Docker (joignable), gestionnaire de terminaux (terminal possédé, agent attaché), migrations en attente, dernière sauvegarde vérifiée, incidents ouverts et résolus, journal d'événements |
| Actions | gestes existants de démarrage ; annuler un travail ; **révocation d'urgence** (19 §10) : trois boutons séparés, dans le sens de la sécurité, sans geste — révoquer tous les jetons d'agents (`POST /governance/tokens/{grantId}/revoke` en boucle, affichée), arrêter tous les déploiements (`POST /deployments/emergency-stop`), passer les comptes en `HALTED` |
| API | `GET /system/health`, `GET /system/status`, `GET /system/readiness`, `GET /system/incidents`, `GET /system/events`, `GET /system/live-metrics`, `GET /system/startup`, `POST /system/startup`, `GET /system/mt5/terminals`, `GET /system/center`, `GET /jobs`, `GET /jobs/workers`, `POST /jobs/{jobId}/cancel`, `GET /runtime/hosts`, `GET /governance/whoami`, `POST /governance/tokens/{grantId}/revoke`, `POST /deployments/emergency-stop`, `POST /accounts/{id}/halt` |
| Événements | `system.*`, `agent.*` (MQL5), `job.*`, `host.*` |
| Alertes | `migration_pending`, `backup_stale`, `terminal_orphaned` (R16), `job.dead`, `audit.lost > 0` |
| Relations | → Command Center, Trading Center, Agent Center |

### 3.17 Settings — `/admin/settings`
**Question :** comment chaque compte est configuré, et qui a quels droits ? **Pour :** Exhorte.

| | |
|---|---|
| Affiche | (existant, ex `/settings`) limites par compte, registre en ajout seul, garde anti-tilt, enregistrement d'un compte ; + **Gouvernance** : principaux, capacités, jetons (sans valeur), phrase secrète posée ou non (jamais sa valeur), historique des gestes renforcés |
| Actions | `finance:rules:write` nouvelles règles du compte (aperçu existant puis **[G]**) ; annuler une version de règles en attente ; voir les droits des agents (jamais une valeur : un jeton s'émet au terminal, `governance issue-token`) ; révoquer un droit (sans geste) ; changer la phrase secrète (l'ancienne exigée ; la première se pose en local, 19 §4.3) |
| API | `GET /accounts/{id}/rules`, `POST /accounts/{id}/rules`, `POST /accounts/{id}/rules/{version_id}/cancel`, `GET /governance/whoami`, `GET /governance/tokens`, `POST /governance/tokens/{grantId}/revoke`, `GET /governance/gestures`, `POST /governance/gestures`, `POST /governance/passphrase` |
| Événements | `account.rules_changed`, `governance.token_issued`, `governance.token_revoked`, `governance.gesture_verified`, `governance.gesture_refused` |
| Règle visible | les capacités de la liste de refus (19 §3) n'apparaissent pas dans le formulaire d'un jeton d'agent ; si une requête les contenait, le cœur refuserait |
| Relations | ← Risk Center, Account Management, Agent Center |

### 3.18 Fil d'audit — `/admin/audit/[correlationId]`
Pas un écran de navigation : une page ouverte depuis tout objet. Affiche `GET /audit/trace/{correlationId}` (intention → décision →
commande → transitions → rapports → réconciliation → déploiement → autorisation → geste → version → runs → jeux) et, pour un objet,
`GET /audit/objects/{objectId}`. Capacité `read:audit`.

---

## 4. Composants et bibliothèques

### 4.1 Socle gardé
- `lib/api/client.ts` (`call(operationId, …)`, jeton, nouvel essai sur `token_refused`), `lib/api/use-api.ts` (`refreshOn`, `pollMs`,
  fusion des rafales de 250 ms), `lib/api/generated.ts`.
- `lib/realtime/store.ts` (réducteur pur des trames), `controller.ts`, `provider.tsx` (`useSyncExternalStore`) ; `lib/websocket/cockpit-socket.ts`.
- **Aucune bibliothèque d'état externe** (pas de zustand, redux, react-query, SWR). Les listes paginées utilisent un petit hook maison
  (§4.3) au-dessus de `call`.
- `components/ui/` (primitives shadcn et composants maison : `metric-panel`, `split-layout`, `status-pill`, `filter-bar`, `data-list`,
  `callout`, `empty-state`), `components/shell/`.

### 4.2 Arborescence cible

```text
components/
├── ui/                       primitives (existant) + data-table (pagination par curseur), tabs, dialog, code-view (lecture seule, sans exécution)
├── shell/                    existant ; nav en 4 espaces ; bandeaux globaux (migration en attente, sauvegarde périmée, compte HALTED)
├── charts/                   NOUVEAU
│   ├── candles-chart.tsx     lightweight-charts : bougies, cotations, marqueurs d'ordres, niveaux ; porte la mention TradingView
│   ├── tradingview-attribution.tsx   mention visible « Charts by TradingView » + lien (obligation de la NOTICE, docs/opensource)
│   ├── equity-chart.tsx      ECharts : courbe et drawdown
│   ├── distribution-chart.tsx · breakdown-chart.tsx · pareto-chart.tsx · heatmap-chart.tsx   ECharts
│   └── echarts-core.ts       importation modulaire d'ECharts (seulement les séries et composants utilisés)
├── badges/                   NOUVEAU : environment-badge.tsx, authorization-badge.tsx (deux composants, jamais fusionnés),
│                             version-status-badge.tsx, author-badge.tsx (human / agent:<id>), sample-badge.tsx (lowSample), synthetic-badge.tsx, bars-mode-badge.tsx
├── governance/               NOUVEAU : gesture-dialog.tsx (phrase secrète, §6.3), token-reveal.tsx (affichage unique)
├── params/                   NOUVEAU : params-form.tsx (rendu depuis le schéma JSON), search-space-editor.tsx (bornes d'étude)
├── strategies/ · research/ · data/ · deployments/ · portfolio/ · agents/ · audit/     NOUVEAU : un dossier par contexte, composants d'écran
├── cockpit/ · accounts/ · journal/   existants, rattachés à leurs nouveaux écrans

lib/
├── api/ · realtime/ · websocket/ · security/          existants
├── pagination/use-cursor-list.ts      NOUVEAU : {items, nextCursor}, « charger plus », relecture sur événement
├── jobs/use-job.ts                    NOUVEAU : suit un jobId (événements job.*, sinon GET /jobs/{jobId} toutes les 2 s)
├── gestures/                          NOUVEAU : challenge → preuve (navigator.credentials natif, ou phrase) → en-tête X-TradingOS-Gesture
├── params/schema-to-fields.ts         NOUVEAU : sous-ensemble du schéma JSON accepté (nombre, entier, booléen, énumération, texte ; bornes, pas)
├── format/                            NOUVEAU : argent (texte décimal → affichage), R, durées, horodatages UTC + fuseau de séance
└── <contexte>/                        NOUVEAU : modèles de vue purs et testés (ex. lib/deployments/view.ts), comme lib/accounts aujourd'hui
```

### 4.3 Règles de composants
- **Badges** : `EnvironmentBadge` (`BACKTEST`, `SIMULATION`, `PAPER` en `info` ; `DEMO` en `warning` ; `LIVE` en `destructive`) et
  `AuthorizationBadge` (aucune, `DEMO` jusqu'à…, `LIVE` jusqu'à…, expirée, révoquée) sont **deux composants**, placés côte à côte partout où
  un déploiement apparaît. Un test vérifie qu'aucun écran n'affiche l'un sans l'autre.
- **Tableaux** : `DataTable` + `useCursorList` ; tri et filtres envoyés au cœur (paramètres nommés de 15 §6.1), jamais un tri local d'une
  page partielle présenté comme global.
- **Formulaires de paramètres** : générés depuis `GET /strategy-versions/{versionId}/params-schema` ; un schéma hors du sous-ensemble
  accepté affiche « paramètre non éditable ici » (pas de rendu deviné) ; la validation qui fait foi est celle du cœur (`validation_failed`
  rendu champ par champ).
- **Graphiques** : `lightweight-charts` pour tout ce qui est prix dans le temps ; `ECharts` pour le reste ; pas de troisième bibliothèque
  (REUSE_DECISIONS). Versions du registre : lightweight-charts 5.3.0, echarts 6.1.0, installées au lot H0. Couleurs uniquement par jetons
  (`chart-1…5`, `profit`, `loss`).
- **Code** : `code-view` affiche le source en texte, coloration optionnelle, sans évaluation ; liens `file:line` des constats vers la ligne.
- **Texte d'agent** : rendu en texte brut, jamais en Markdown actif ni en HTML.

### 4.4 Écart à corriger (`components.json`)
`components.json` déclare les alias `utils → @/lib/utils` et `hooks → @/hooks`, qui n'existent pas ; les composants importent `cn` du
paquet npm `cn`. Lot H0 : créer `lib/utils.ts` qui réexporte `cn` (une seule source), pointer `hooks` sur `@/lib/hooks` (créé vide avec le
premier hook partagé), puis vérifier qu'un `npx shadcn add` dépose ses fichiers aux bons endroits. Aucun composant existant ne change de
comportement.

---

## 5. Données et temps réel

### 5.1 Rafraîchissement par écran

| Écran | Lecture initiale | `refreshOn` (événements) | `pollMs` |
|---|---|---|---|
| Command Center | instantané WS + REST | `deployment.*`, `authorization.*`, `host.silent`, `host.faulted`, `system.incident_*`, `job.dead`, `agent.awaiting_human` | — |
| Trading Center | REST | `position.*`, `execution.*`, `reconciliation.*`, `deployment.*` | — (positions : trames existantes) |
| Portfolio | REST | `portfolio.conflict_refused`, `position.*` ; `portfolio.exposure_updated` appliqué au magasin | — |
| Risk Center | REST + instantané | `risk.*`, `account.rules_changed` | — |
| Deployment Manager | REST | `deployment.*`, `authorization.*`, `host.*` | 10 s pour le retard des données d'un hôte affiché |
| Research Studio | REST | `research.*`, `run.*`, `study.completed` | — |
| Backtesting | REST | `job.*` (kind `backtest.run`), `run.*` | — |
| Optimization | REST | `study.*`, `job.*` | — |
| Analytics, Trade Explorer | REST | `run.completed` (source en cours), `position.closed` (source déploiement) | — |
| Strategy Library, Inspector | REST | `strategy.*`, `job.*` (kinds `strategy.*`) | — |
| Data Center | REST | `dataset.*`, `job.*` (kind `data.*`) | — |
| Agent Center | REST | `agent.task_*`, `agent.awaiting_human` ; `agent.action_recorded` ajouté à la liste visible | — |
| System Monitoring | REST + instantané | `system.*`, `job.*`, `host.*` | 15 s (`/jobs/workers`, `/runtime/hosts`) |
| Settings | REST | `account.rules_changed`, `governance.*` | — |

Un événement de télémétrie (`job.progress`, `study.trial_completed`, `host.heartbeat`, `portfolio.exposure_updated`) met à jour l'affichage
sans relecture REST ; un événement de cycle de vie déclenche une relecture de l'objet concerné (fusion de 250 ms existante).

### 5.2 Pagination
Les nouvelles listes sont paginées par curseur (`limit=50`) ; « charger plus » ajoute à la fin. Un événement qui crée un objet en tête
(nouveau run) l'insère en haut sans perdre la position de lecture. Les listes existantes non paginées gardent leur forme jusqu'à leur
reprise.

### 5.3 Travaux longs
Une action `[202]` affiche aussitôt une ligne « en file » avec son `jobId` ; `useJob(jobId)` suit `job.queued → job.started →
job.progress → job.succeeded | job.failed | job.dead | job.cancelled`, et, si le socket est coupé, `GET /jobs/{jobId}` toutes les 2 s. Le
résultat ouvre l'objet produit (version importée, run, jeu). Un travail `failed` affiche son `error.code` et le rapport (par exemple
`ImportReport`).

### 5.4 Reprise après coupure
Inchangé : à la reconnexion, `system.snapshot` d'abord ; rien n'est cru avant. Les écrans relisent leurs objets visibles. Pour l'historique
manqué, System Monitoring lit `GET /system/events?after=<id>` ; les autres écrans relisent simplement leur page courante.

---

## 6. Permissions et gestes

### 6.1 Ce que le cockpit montre
Le cockpit est le principal `human:exhorte` : il a toutes les capacités humaines (19 §3). Il **affiche** les actions possibles et les fait
**décider par le cœur**. Un bouton peut être désactivé pour une raison lisible dans l'interface (« version non approuvée », venue de la
réponse du cœur), avec cette raison en infobulle ; le cœur refuse de toute façon (`version_not_approved`, `capability_missing`, …).

### 6.2 Refus
Un refus s'affiche avec son code stable (15 §8), son message et, quand il existe, ce qui l'a décidé (`binding`, règle du fournisseur,
porte). Jamais de reformulation qui le rendrait moins clair ; jamais de nouvel essai automatique d'un geste refusé.

### 6.3 Dialogue de geste renforcé (`components/governance/gesture-dialog.tsx`)
1. L'interface montre l'acte en clair : opération, cible, contenu (par exemple « Autoriser `LIVE` le déploiement `dep_…` de
   `s01-sweep-aligned` v7 sur le compte 1234 jusqu'au 2026-12-26 »).
2. Elle calcule `payloadSha256` du corps exact qu'elle enverra.
3. Exhorte tape sa **phrase secrète** (décision du 2026-11-28 : la phrase seule) : champ masqué, jamais gardé en mémoire après l'envoi,
   jamais prérempli par le navigateur (`autocomplete="off"`, champ non nommé `password`). Le dialogue envoie
   `POST /governance/gestures {op, target, payloadSha256, passphrase}` et reçoit une preuve `ges_…` valable 120 s pour cet acte.
4. L'opération part avec `X-TradingOS-Gesture: ges_…` dans les 120 s ; la phrase ne voyage jamais avec la requête métier.
5. Refus possibles affichés tels quels : `gesture_required`, `gesture_invalid`, `gesture_expired`, `gesture_locked` (cinq refus en quinze
   minutes), `passphrase_not_set`.

Le dialogue n'existe pas pour les arrêts (halt, suspendre, arrêter, révoquer, fermer tout) : un frein ne demande pas de geste renforcé.

### 6.4 Les agents dans l'interface
Un agent n'a pas d'écran. Ce qu'il a fait est visible partout par le badge `agent:<id>` (versions, configurations, runs, jeux, tâches) et
dans l'Agent Center. Une proposition d'agent est un lien vers l'écran de l'acte ; c'est l'humain qui fait le geste.

---

## 7. Système de design

- **ADR 0017, « ExponentValue Monochrome »** : cockpit blanc, noir bleuté sur les aplats, une seule pastille menthe par panneau, couleurs
  franches réservées au sens ; jetons dans `app/globals.css` (clair `:root`, sombre `.dark`) ; aucune couleur codée en dur dans une page
  (le `grep` de contrôle de `context/frontend/design_system.md` reste la règle) ; contrastes ≥ 4,5:1.
- **shadcn (style new-york) + Tailwind 4** ; nouveaux composants ajoutés par `npx shadcn add` après la correction du §4.4.
- **Couleurs de sens nouvelles** : aucune ; `LIVE` utilise `destructive`, `DEMO` `warning`, simulé `info` ; profit et perte gardent
  `profit` / `loss`.
- **Graphiques** : séries par jetons `chart-1…5` ; deux thèmes ; la mention TradingView reste lisible dans les deux.
- **Densité** : un écran tient sa question au-dessus de la ligne de flottaison sur 1440 × 900 ; les détails vont dans les onglets, pas dans
  des panneaux empilés.

---

## 8. Parcours clés

| Parcours | Écrans, dans l'ordre |
|---|---|
| Importer une stratégie et la mettre en démo | Strategy Library (import) → Strategy Inspector (rapport, sécurité, compatibilité, licence) → Data Center (jeu réel, partitions) → Research Studio (expérience : hypothèse, protocole) → Backtesting (runs `TRAIN`) → Optimization (étude, si prévue) → Backtesting (`VALIDATION`) → Analytics / Trade Explorer → Research Studio (`FINAL_TEST`, motif, une fois) → Strategy Inspector (preuves, **approuver [G]**) → Deployment Manager (`PAPER`, puis `DEMO` + **autorisation [G]**) → Trading Center / Portfolio (surveiller) |
| Séance du matin | Command Center → Risk Center (budgets) → Deployment Manager (autorisations qui expirent) → Trading Center |
| Incident d'hôte | alerte Command Center → Deployment Manager (événements, journal de l'hôte) → Trading Center (positions gérées) → reprendre ou arrêter |
| Proposition d'un agent | Command Center (tâche `awaiting_human`) → Agent Center (tâche, actions) → écran de l'acte (Inspector) → geste humain ou rejet |
| Arrêt d'urgence | Command Center ou System Monitoring → `HALTED` / arrêt de tous les déploiements / révocation des jetons (sans geste) |

---

## 9. Ordre de construction

Chaque lot du cockpit suit le lot d'API dont il dépend (21). Un écran n'entre dans `nav.ts` qu'à la fin de son lot.

| Lot | Contenu | Dépend de (API, lots de 21) | Critères d'acceptation |
|---|---|---|---|
| **H0** socle | `npm ci` dans le worktree ; nav en 4 espaces (écrans existants seulement, à leurs routes actuelles) ; `components/charts/` (lightweight-charts 5.3.0 avec mention TradingView, ECharts 6.1.0 modulaire) ; badges ; `DataTable` + `useCursorList` ; `useJob` ; `gesture-dialog` (contre un faux cœur dans les tests) ; correction de `components.json` | C5 (travaux), C6 (gestes) pour le dialogue réel | `tsc`, `eslint`, `vitest`, `next build` verts ; mention TradingView visible ; aucun écran vide dans la nav |
| **H1** Library + Inspector | 3.3, 3.4 (hors onglet Preuves complet) | D1, D2, D3 | importer un ZIP de test et voir son rapport ; inspecter ; créer une configuration par le formulaire généré ; approuver avec geste sur base jetable |
| **H2** Data Center | 3.12 | E1, F1 (partitions) | importer un jeu synthétique (badge) ; voir la qualité ; déclarer des partitions ; l'aperçu n'offre pas `FINAL_TEST` |
| **H3** Backtesting + Analytics + Trade Explorer | 3.5, 3.7, 3.8 | E2, E3 | lancer un run, le suivre (`job.*`), lire manifeste, métriques avec `n`, rejeu d'un trade ; bandeaux `bars_mode` / synthétique |
| **H4** Research Studio + Optimization | 3.2, 3.6 ; onglet Preuves de l'Inspector | F1, F2 | enregistrer une expérience, lancer une étude, voir le Sharpe dégonflé avec le nombre d'essais ; run `FINAL_TEST` avec motif, compteur visible |
| **H5** Opérer | 3.9, 3.10, 3.11, 3.13 ; redirections `/risk`, `/journal` | G1, G2, G3, K1 (`/accounts/{id}/halt`, `/resume`) | déploiement `PAPER` créé, démarré, suspendu, arrêté ; autorisation `DEMO` accordée avec geste et révoquée ; badges env + autorisation partout ; conflit de portefeuille visible (scénario simulé) |
| **H6** Administrer + agents | 3.14, 3.15, 3.16, 3.17, 3.18 ; redirections `/account`, `/settings`, `/system` ; 308 partout | F3, C6, J1 (santé étendue) | tâche d'agent `awaiting_human` traitée depuis l'interface ; jeton émis (affiché une fois) et révoqué ; révocation d'urgence ; fil d'audit d'un trade simulé complet |

**État au lot H0 (2026-12-05)** — socle fait. Écarts assumés : le cœur n'a pas encore d'événements `job.*` ni de `GET /jobs/{jobId}` générique, donc `useJob` lit la route propre au type de travail (un import : `data_get_import`) toutes les 2 s ; aucune liste du cœur n'est encore paginée par curseur, `useCursorList` prend une fonction de lecture de page ; parmi les graphiques, seuls `candles-chart`, `equity-chart`, `tradingview-attribution` et `echarts-core` existent (les autres viennent avec leurs écrans, H3 et H4) ; `token-reveal`, `params-form` et `schema-to-fields` viennent avec H1 et H6. Le dialogue de geste est branché sur le formulaire des règles du compte, refusé par le cœur depuis C6 faute de geste.

### 9.1 Tests
- **vitest sur `lib/`** (environnement `node`, comme aujourd'hui) pour tout ce qui est pur : modèles de vue, formatage, `schema-to-fields`,
  `use-cursor-list` (logique), `use-job` (machine d'états), calcul de `payloadSha256`, réducteur du magasin étendu aux nouveaux
  événements.
- **vitest + jsdom pour quelques composants critiques seulement** (nouvelle configuration `vitest.config.ts` par motif de fichier) :
  `gesture-dialog` (n'envoie jamais sans preuve, affiche l'acte exact), `environment-badge` / `authorization-badge` (toujours ensemble),
  `params-form` (refuse un schéma hors sous-ensemble), `data-table` (pagination par curseur). Pas de tests de rendu généralisés.
- **Fraîcheur des types** : `gen-types --check` (existant) dans chaque lot qui touche l'API.
- Pas de tests de bout en bout dans le navigateur à ce stade ; le scénario d'acceptation (I1) est côté Python.
