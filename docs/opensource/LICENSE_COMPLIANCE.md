# Conformité des licences

Mis à jour le 2026-11-26. **Ce document n'est pas un avis juridique.** Il fixe des règles de travail prudentes pour un projet personnel, privé et
**non distribué**. Toute distribution (publier le dépôt, livrer un binaire, vendre un service) demande de relire ce document avant d'agir.

## Règles par famille de licence

| Famille | Exemples | Règle dans Trading OS |
|---|---|---|
| Permissive (MIT, BSD, Apache-2.0) | Optuna, Polars, PyArrow, ECharts, lightweight-charts, Jesse | On peut utiliser, adapter et copier. Il faut garder les notices et copyrights ; avec Apache-2.0, garder aussi la NOTICE et signaler les fichiers modifiés. **lightweight-charts exige une mention visible de TradingView avec un lien dans l'interface.** |
| Copyleft faible (LGPL-3.0) | NautilusTrader | Utilisé **comme bibliothèque non modifiée, installée par pip**. Nos stratégies et notre code peuvent l'utiliser et hériter de ses classes sans devenir LGPL. Si un jour on distribue : livrer le texte de la licence, permettre de remplacer la bibliothèque, publier nos modifications **de la bibliothèque**. Interdit : copier des fichiers de Nautilus dans notre code (le fichier copié resterait LGPL et mêlerait les licences). |
| Copyleft fort (GPL-3.0) | Backtrader, Freqtrade, Lumibot | Jamais importé par le cœur ni copié dans le dépôt. Pour faire tourner une stratégie Backtrader ou Freqtrade de l'utilisateur, la bibliothèque est installée **dans le conteneur isolé de cette stratégie**, et notre adaptateur ne lui parle que par un protocole (processus séparé, JSON). Sans distribution, la GPL n'impose rien de plus. |
| Copyleft réseau (AGPL-3.0) | backtesting.py | **Écarté** : un service exposé déclencherait des obligations, et l'outil n'apporte rien que Nautilus n'ait pas. |
| Source disponible (BUSL, Commons Clause) | ArcticDB, vectorbt | **Écartés** : usage en production soumis à licence, ou restrictions commerciales, sans gain qui le justifie. |
| Propriétaire | VectorBT PRO, plateformes commerciales | On peut étudier leur documentation publique. Pas de code repris ; pas d'achat sans décision d'Exhorte. |
| Sans licence | nautilus_mt5 (Codeberg), dépôts GitHub sans fichier LICENSE | **Tous droits réservés par défaut** : lecture pour comprendre, aucune copie. La visibilité publique ne vaut pas autorisation. |

## Stratégies importées par l'utilisateur
L'importeur (lot D) lit la licence de chaque projet importé et la range dans la fiche de la stratégie :

| Constat de l'importeur | Effet |
|---|---|
| Licence permissive ou copyleft reconnue | Import autorisé ; notice gardée avec la version |
| Pas de licence, ou licence inconnue | Import **bloqué** tant que l'utilisateur n'a pas déclaré qu'il en est l'auteur ou qu'il a l'autorisation. Sa déclaration est enregistrée avec la version, datée |
| Licence incompatible avec l'usage prévu (par exemple « non commercial » sur un compte réel) | Import autorisé pour la recherche ; **déploiement `LIVE` bloqué** jusqu'à décision explicite |

## Vérifications à refaire
- À chaque montée de version d'une dépendance adoptée : relire sa licence, car un projet peut en changer (cela arrive aux projets portés par une société).
- Avant toute distribution : générer la liste complète des licences de l'environnement (y compris les dépendances transitives) et livrer les textes exigés.
