# 08 — Revue des ADR qui contredisent la nouvelle vision

Date : 2026-11-26. Phase A de la directive « Radical Platform Transformation » (§17). Chaque ADR a été relu en entier dans le dépôt
(`context/adr/`). Pour chacun : motivation d'origine, contraintes, ce qui reste juste, ce qui est remplacé, et le nouvel ADR qui en décide.
Rien n'est effacé : un ADR remplacé reçoit un bandeau `SUPERSEDED` ou `AMENDÉ` en tête et garde son texte.

## Synthèse

| ADR | Sujet | Verdict | Remplacé / amendé par |
|---|---|---|---|
| 0001 | Le process est le produit | **SUPERSEDED** (sa partie « MT5 n'est pas le cerveau » est gardée) | 0046 |
| 0002 | Fin de la recherche d'edge | **SUPERSEDED** (sa leçon devient la méthode du laboratoire) | 0047 |
| 0005 | L'IA reste en lecture | **SUPERSEDED** (la frontière financière est gardée et durcie) | 0048 |
| 0026 | Banc de validation figé | **SUPERSEDED** (ses garde-fous méthodologiques passent dans le laboratoire) | 0047 |
| 0036 | Multi-environnements, politique effective | **reste ACCEPTÉ**, amendé sur « une seule stratégie » | 0046 |
| 0037 | Cycle de vie des workers MT5 | **reste ACCEPTÉ**, complété par un défaut nouveau (R16) | 0050 §7 |
| 0041 | Retrait de PAPER et SIMULATED | **AMENDÉ** : le paper trading revient comme *environnement*, jamais comme issue d'un ordre live | 0049 |
| 0044 | Un seul mode AUTONOMOUS + HALTED | **reste ACCEPTÉ**, complété par la dimension « environnement de déploiement » | 0049 |
| 0045 | Spécialisation XAUUSD | **SUPERSEDED en partie** : moteur multi-instruments, XAUUSD seul instrument *activé* en démo/live | 0046 |

## Détail

### ADR 0001 — Le process est le produit
- **Motivation.** Après l'échec de la recherche d'edge (ADR 0002), redonner une raison d'être à la plateforme : faire respecter le process de
  l'utilisateur sans jamais produire d'opinion de marché.
- **Contraintes.** Aucun module ne dit quoi trader ; l'humain décide ; KPI = conformité au plan ; un générateur de signaux est hors périmètre.
- **Encore juste.** La plateforme dimensionne, vérifie, refuse, enregistre et restitue : c'est exactement le rôle de l'infrastructure qui
  entoure une stratégie. MT5 reste un point d'exécution et de télémétrie, jamais le cerveau. Aucune prétention de performance publiée.
- **Remplacé.** Les **stratégies** décident des entrées : c'est leur rôle dans la nouvelle plateforme. Une stratégie importée, versionnée,
  testée et déployée par l'utilisateur est « sa » stratégie. La conformité reste un KPI d'exploitation, à côté des métriques de recherche.

### ADR 0002 — Fin de la recherche d'edge
- **Motivation.** Un candidat choisi après coup sur des données déjà regardées, « validé » en rejouant le même sous-ensemble ; données de
  développement consommées ; holdout lisible une fois.
- **Contraintes.** Pas de backtester, pas d'optimiseur, code supprimé ; une recherche future repart d'un dépôt neuf et d'un jeu neuf.
- **Encore juste — et central.** La leçon est la meilleure protection contre le sur-ajustement. Elle devient la **méthode** du laboratoire
  (ADR 0047) : partition de test final verrouillée, accès compté et journalisé, hypothèse et protocole enregistrés avant l'expérience,
  nombre d'essais déclaré dans chaque rapport, correction pour essais multiples. L'ancien holdout et l'ancien moteur ICT ne servent toujours
  de validation à rien.
- **Remplacé.** L'interdiction elle-même et la clause « dépôt neuf » : la recherche reprend ici, sous ces règles.

### ADR 0005 — L'IA reste en lecture
- **Motivation.** Le sentiment n'est pas une direction ; un modèle de série temporelle est aveugle aux chocs macro programmés ;
  « l'IA propose, l'humain valide » est une décision déguisée.
- **Contraintes.** L'IA ne produit pas de signal, ne pondère pas une décision, ne change aucun paramètre de risque, ne déclenche aucun ordre.
- **Encore juste.** Une IA n'envoie jamais d'ordre, ne change jamais une limite de risque *en exploitation*, ne reçoit jamais de secret, ne
  déploie jamais en réel. Le scepticisme sur le sentiment et la prévision reste une mise en garde de recherche : une stratégie écrite par un
  agent est une stratégie comme une autre et passe la même validation.
- **Remplacé.** Les agents **peuvent** analyser, formuler des hypothèses, écrire des variantes dans des branches de recherche, lancer des
  backtests et des campagnes, comparer et rapporter (directive §3). La frontière n'est plus « lecture / écriture » mais
  **« code et recherche / autorité financière »** (ADR 0048), tenue par le code et pas par une consigne.

### ADR 0026 — Banc de validation
- **Motivation.** Mesurer honnêtement S01/S02 telles qu'écrites, sans rouvrir la recherche.
- **Contraintes.** Une configuration figée par exécution ; aucune comparaison ni sélection ; regards comptés ; coûts réels ; bougie ambiguë
  pessimiste ; plan de sortie réel ; Monte Carlo par blocs de jours ; aucune table en base.
- **Encore juste.** Le registre des regards (généralisé : tout accès à la partition finale est journalisé), le pessimisme intrabarre par
  défaut, le plan de sortie réel dans la simulation, le Monte Carlo par blocs, « une mesure n'est pas une preuve », l'alerte sur le nombre
  de trades.
- **Remplacé.** La limite « une configuration, aucune comparaison », l'absence de stockage. Le code `domain/validation/` devient l'héritage :
  gardé tant que le nouveau moteur n'a pas montré qu'il retrouve ses résultats sur les mêmes entrées (test de parité), puis retiré.

### ADR 0036 — Plusieurs environnements, une plateforme
- **Motivation.** Identifier un compte par des signaux indépendants, des règles de fournisseur sourcées et datées, la plus stricte l'emporte,
  les planchers FTMO écrits une fois.
- **Encore juste — entièrement.** C'est de l'autorité financière : isolation des comptes, règles du fournisseur, politique effective,
  spécification d'instrument sans valeur supposée. Tout est gardé.
- **Amendé.** « Une seule stratégie » devient « plusieurs stratégies » : l'allocation par stratégie est un plafond de plus dans le minimum
  (`extra_caps`), jamais une autorisation.

### ADR 0037 — Cycle de vie des workers MT5
- **Encore juste.** Une annulation tue l'arbre du worker ; le compteur `mt5Workers`.
- **Complété.** Constaté le 2026-11-25 : `terminal64.exe` était l'enfant du worker de lecture — `mt5.initialize` relance le terminal s'il
  est tombé, **sans l'agent**. Le gestionnaire MT5 de la nouvelle plateforme doit posséder le cycle de vie du terminal ; un worker de
  lecture ne doit jamais en lancer un (ADR 0050 §7, lot G).

### ADR 0041 — Retirer PAPER et SIMULATED
- **Motivation.** « Un ordre part pour de vrai, ou il est refusé » : plus de chiffre simulé qui ressemble à une preuve.
- **Conflit.** La directive exige un environnement de paper trading (§2.3).
- **Résolution.** Le principe tient **sur un compte de courtier** : une commande envoyée à un compte est envoyée ou refusée, jamais
  « simulée », et le journal d'exécution live ne contient aucun remplissage simulé. Le paper trading revient comme **environnement de
  déploiement** séparé : données live, courtier simulé (le moteur de simulation de NautilusTrader), remplissages rangés à part et marqués
  `PAPER`, jamais mêlés au journal du compte.

### ADR 0044 — Un seul mode AUTONOMOUS (+ HALTED)
- **Encore juste.** Au niveau du compte : le système tourne seul ou il est arrêté d'urgence ; les limites de risque restent ; sur un compte
  en argent réel rien ne démarre sans geste humain (§4).
- **Complété.** La directive sépare **environnement** et **niveau d'autorisation** : chaque déploiement porte un environnement
  (`BACKTEST`, `SIMULATION`, `PAPER`, `DEMO`, `LIVE`) et un compte ; un déploiement `LIVE` exige une autorisation humaine enregistrée,
  qu'aucun agent ne peut créer (ADR 0049).

### ADR 0045 — Spécialisation XAUUSD
- **Motivation.** Se concentrer sur un seul actif.
- **Conflit.** La directive veut plusieurs stratégies, instruments et comptes.
- **Résolution.** Le moteur et le code sont **agnostiques de l'instrument** (spécifications lues, jamais codées en dur). XAUUSD reste le
  **seul instrument activé** en démo et en live tant qu'Exhorte n'en active pas un autre (une configuration, pas du code). L'étape 2 de
  l'ADR 0045 (réécrire tous les tests sur XAUUSD) est **annulée** : les tests utilisent des fabriques d'instruments.
