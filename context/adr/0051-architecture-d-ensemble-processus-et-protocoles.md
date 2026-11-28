# ADR 0051 — Architecture d'ensemble : contextes, processus, protocole des hôtes, file de travaux

Date : 2026-11-26. Statut : **accepté** au titre du mandat technique de la directive « Conception intégrale de la nouvelle plateforme »
(Exhorte, 2026-11-26 : « lorsqu'une décision est réversible, prends l'option la plus simple, documente-la et avance »). Exhorte peut le
rouvrir. Complète les ADR 0016 (cœur Python), 0037 (workers MT5), 0046 à 0050. Détail : `docs/strategy-platform/13` à `16`.

## Contexte
Les ADR 0046 à 0050 fixent le moteur, la frontière de l'argent et les environnements, mais pas la forme du système : où tournent les
backtests et les stratégies, comment ils parlent au cœur, comment le code s'organise pour que plusieurs agents construisent des modules en
parallèle sans se contredire. Constaté le même jour : le cœur applique toute migration en attente au démarrage (`runtime/engine.py`), et
la porte de risque de la plateforme n'est pas la décision du noyau.

## Décision
1. **Monolithe modulaire, plusieurs processus.** Un seul cœur Python porte l'API et l'autorité financière ; les calculs lourds (workers de
   recherche, exécuteurs de backtest) et le code des stratégies (hôtes) tournent dans des processus séparés.
2. **Deux familles de contextes.** Le noyau financier (`domain/`, `services/`, `infrastructure/`, à leur place actuelle) et la plateforme
   (`trading_os/platform/<contexte>/`, tranches verticales). Le noyau n'importe jamais la plateforme ; il définit des ports
   (`DeploymentGate`) qu'elle implémente. `governance/` est un paquet de premier niveau.
3. **Protocole des hôtes v1** : JSON par lignes sur stdin/stdout, pour un hôte en processus comme en conteneur (`docker run -i`,
   `--network none`). L'identité de l'hôte vient du tuyau ouvert par le superviseur ; aucun jeton, aucun port.
4. **File de travaux dans PostgreSQL** (`research.job`, `SKIP LOCKED`, bail, idempotence, `NOTIFY`). Pas de courtier de messages tant
   qu'un besoin mesuré ne l'exige pas (plusieurs machines, débit).
5. **Exécuteurs de backtest éphémères** : une spécification sur stdin, un résultat sur stdout, des fichiers dans un dossier de sortie ; ni
   base, ni réseau, ni secret. Le worker valide et enregistre.
6. **Trois magasins** : TimescaleDB (transactionnel), catalogue Parquet (jeux immuables), magasin d'artefacts adressé par empreinte.
7. **Les migrations ne s'appliquent plus au démarrage du cœur** : `serve` refuse de démarrer si une migration attend ; `db migrate` est un
   geste explicite précédé d'une sauvegarde vérifiée.
8. **Le gestionnaire de terminaux possède `terminal64.exe`** ; un worker de lecture ne devient jamais son parent (défaut R16).
9. **La porte de risque de la plateforme appelle la décision du noyau** (`domain/risk/decision.decide`) sur un contexte simulé ; elle n'a
   pas de logique propre.

## Conséquences
- Arborescence et règles d'import : `docs/strategy-platform/14_TARGET_REPOSITORY_STRUCTURE.md`, vérifiées par des tests d'architecture.
- Contrats normatifs (protocole, travaux, API, événements) : `15_MODULE_CONTRACTS_AND_INTERFACES.md`.
- Lots C5 (socle), C7 (décision complète), G1–G2 (hôtes, client live), G4 (terminaux) : `21_IMPLEMENTATION_MASTER_PLAN.md`.
- Risque assumé : le client d'exécution Python de Nautilus v2 n'est pas éprouvé ; un essai (G2-a) le vérifie tôt, avec un repli écrit.

## Avancement
- **2026-11-28, lot C5** : points 4 et 7 construits et testés — `serve` refuse de démarrer sur une migration en attente ; `db migrate`
  exige une sauvegarde contrôlée (le lanceur la passe) ; file `research.job` (migration `0008` partie 1) et `python -m trading_os worker`,
  qui travaille sous le rôle `tradingos_research` ; magasin d'artefacts (point 6, partie « artefacts »). `0008` n'est pas appliquée à la
  vraie base. Restent : protocole des hôtes (G1), exécuteurs (E2), gestionnaire de terminaux (G4), porte de risque = décision du noyau
  (C7).
