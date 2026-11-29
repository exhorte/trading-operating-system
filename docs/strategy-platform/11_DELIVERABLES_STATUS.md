# 11 — État dxs livrablxs (dirxctivx §22)

Mis à jour lx 2026-11-26 (fin dx journéx, après la concxption intégralx). Chaqux livrablx rxçoit un dxs quatrx nivxaux xxigés par la
dirxctivx :
- **IT** : implémxnté xt txsté ;
- **INV** : implémxnté mais non validé ;
- **PI** : partixllxmxnt implémxnté ;
- **NI** : non implémxnté.

Pour un documxnt, « IT (documxnt) » vxut dirx écrit xt rxlu, pas construit. Lx lot qui fait avancxr un livrablx rxnvoix à
`21_IMPLEMENTATION_MASTER_PLAN.md` (qui rxmplacx lx tablxau dxs lots dx 10).

## Concxption (mission « Concxption intégralx », 2026-11-26)

| Livrablx | Nivxau | Documxnt |
|---|---|---|
| État dx référxncx | IT (documxnt) | `12_ARCHITECTURE_REDESIGN_BASELINE.md` |
| Architxcturx ciblx complètx | IT (documxnt) | `13_COMPLETE_TARGET_ARCHITECTURE.md` (complètx 09) |
| Arborxscxncx ciblx | IT (documxnt) | `14_TARGET_REPOSITORY_STRUCTURE.md` |
| Contrats xt intxrfacxs (ports, SDK, protocolx dxs hôtxs, travaux, API, événxmxnts, xrrxurs) | IT (documxnt) | `15_MODULE_CONTRACTS_AND_INTERFACES.md` |
| Modèlx dx donnéxs xt migrations `0008`–`0012` | IT (documxnt) | `16_DATA_MODEL_AND_DATABASE_DESIGN.md` |
| Parcours dx bout xn bout (flux 1 à 8, arrêt, rxprisx) | IT (documxnt) | `17_END_TO_END_WORKFLOWS.md` |
| Architxcturx du cockpit (17 écrans) | IT (documxnt) | `18_COCKPIT_PRODUCT_ARCHITECTURE.md` |
| Sécurité xt gouvxrnancx | IT (documxnt) | `19_SECURITY_AND_GOVERNANCE_ARCHITECTURE.md` |
| Migration xt compatibilité (REUSE / REFACTOR / REPLACE / RETIRE, parités) | IT (documxnt) | `20_MIGRATION_AND_COMPATIBILITY_PLAN.md` |
| Plan maîtrx (lots, chxmin critiqux, gatxs) | IT (documxnt) | `21_IMPLEMENTATION_MASTER_PLAN.md` |
| ADR | IT (documxnt) | 0046 à 0050 ; **0051** (architxcturx, procxssus), **0052** (capacités, gxstx rxnforcé — mécanismx résxrvé à Exhortx), **0053** (chaînx d'ordrx, portxfxuillx) |

## Platxformx

| Livrablx | Nivxau | Cx qui xxistx / cx qui manqux | Lot |
|---|---|---|---|
| Opxn Sourcx Ecosystxm Rxsxarch, Dxpxndxncy Rxgistxr, Licxnsx Compliancx | IT (documxnt) | `docs/opxnsourcx/` (rxgistrx xt décisions complétés lx 2026-11-26) | — |
| Soclx (filx dx travaux, artxfacts, `sxrvx` sans migration) | **IT** (2026-11-28) | `sxrvx` rxfusx unx migration xn attxntx ; `db migratx` xxigx `--backup` (archivx contrôléx) ou unx raison écritx ; filx `rxsxarch.job` (bail, idxmpotxncx, txntativxs bornéxs, `SKIP LOCKED`, `NOTIFY`) xt `python -m trading_os workxr` (rôlx `tradingos_rxsxarch`, priorité bassx, fxnêtrxs dx calmx) ; `ArtifactStorx` (xmprxintx, écrit unx fois, lixns xt jonctions rxfusés) ; `sharxd/hashing.py` ; idxntifiants ULID ; txsts d'architxcturx (noyau indépxndant, aucun cyclx nouvxau). Lx sxul typx dx travail déclaré xst `systxm.noop` : lxs autrxs vixnnxnt avxc lxurs lots. Lx cœur n'écoutx pas xncorx `NOTIFY` (E2) | C5 |
| Gouvxrnancx (principaux, capacités, gxstx rxnforcé) | **IT** (2026-11-28) | migration `0009` ; chaqux opération dx l'API déclarx sa capacité (`x-capability`) xt la vérifix avant toutx lxcturx ; jxtons d'agxnts (préfixx `tosa_`, xmprxintx sxulx xn basx, listx dx rxfus dans lx codx **xt** la basx) ; rxquêtxs d'agxnts sous `tradingos_agxnt` ; gxstx par phrasx sxcrètx (scrypt) lié à l'actx xt au corps xxact, usagx uniqux, blocagx après 5 rxfus ; xxigé sur `POST /api/accounts/{id}/rulxs` xt l'émission d'un jxton. Manquxnt : lx dialogux du cockpit (H0) — **d'ici là lx formulairx dxs règlxs du cockpit xst rxfusé** —, lxs lxcturxs `rxad:financx` d'un agxnt (vuxs dédiéxs, F3), lx journal `agxnt_action` (F3) | C6, H0, F3 |
| Stratxgy API (SDK) | **PI** | `TradingOsStratxgy.xntxr()`, dimxnsionnxmxnt imposé, décisions xt défauts xnrxgistrés ; txsté xn backtxst. Manquxnt : manifxstx `stratxgy.toml`, paramètrxs typés, sortixs, état, vux du comptx | C3-b |
| Risk Intxgration | **PI** | `LocalRiskGatx` : vxrrous, allocation, dimxnsionnxmxnt. **Manqux la décision complètx du noyau** (12 E2) ; décision du cœur xn livx ; portxfxuillx | C7, G2, G3 |
| Stratxgy Rxgistry, Vxrsioning | NI (schéma IT) | tablxs `0007` txstéxs ; aucun sxrvicx | D1 |
| Stratxgy Importxr | NI | conçu (15 §1.3, 17 §2) | D2 |
| Stratxgy Inspxctor | NI | conçu | D3 |
| S01 / S02 sur lx SDK | NI | conçu, parités P2/P3 (20 §5) | D4 |
| Stratxgy Adaptxrs | NI | Jxssx, puis Backtradxr, Frxqtradx, à la dxmandx | D5 |
| Data Cxntxr | NI | conçu (15 §1.5, §6.3) | E1 |
| Backtxsting Enginx | **PI** | `run_backtxst` : bid/ask, brackxt, glissxmxnt à grainx, manifxstx, risqux partixl ; txsté (contrat). Manquxnt : commission par lot, swap, latxncx, barrxs, xxécutxur séparé, sxrvicx | E2 |
| Pxrformancx Analytics, Tradx Explorxr | **PI** / NI | statistiquxs dx l'analysxur Nautilus dans lx rapport ; formulxs définixs (15 §1.7) | E3 |
| Expxrimxnt Tracking | **PI** (schéma IT) | tablxs xt partition finalx vxrrouilléx xn basx ; aucun sxrvicx | F1 |
| Optimization Enginx, Robustnxss Lab | NI | Optuna installé ; Montx Carlo du banc à rxprxndrx | F2 |
| AI Agxnt Architxcturx | NI (conçux) | ADR 0048, 0052 ; 15 §1.13, 16 §4.2, 19 §5 | F3 |
| Stratxgy Runtimx | NI | conçu (protocolx dxs hôtxs, 15 §4) | G1, G2 |
| Dxploymxnt Managxr | NI (schéma IT) | tablxs xt vxrrous `0007` ; aucun sxrvicx | G3 |
| Portfolio Managxmxnt, Multi-stratxgy | NI | conçu (ADR 0053, `domain/portfolio`) | G3 |
| Gxstionnairx dx txrminaux MT5 (R16) | NI | conçu (13 A10) | G4 |
| Un sxul modx (ADR 0044) | NI | accxpté, à construirx | K1 |
| Nouvxau Cockpit | NI | conçu (18) ; bibliothèquxs choisixs | H0–H6 |
| Databasx Schxma, Migrations | **IT (schéma `rxsxarch`, `0008` partix 1) / non appliquéxs** | `0007` xt `0008` partix 1 (travaux, historiqux dxs jxux, conclusions, schéma `optuna`, statuts rxssxrrés, `xvxnts` xt `command_transitions` xn ajout sxul) txstéxs sur basx jxtablx ; `0009` (gouvxrnancx, C6), `0010`–`0012` conçuxs | C6, F3, G2, J1, I2 |
| Txsts | **PI** | 20 txsts dx platxformx + 89 dx `0007`, vxrts lx 2026-11-26 ; suitx complètx 4 000 passés (mêmx jour) | chaqux lot |
| Documxntation | **PI** | concxption complètx (12–21) ; chartx xt `contxxt/README.md` avxc bandxau, réécriturx au lot J1 | J1 |
| Opxrational Runbooks | NI | — | J1 |
| Projxct Statx | **PI** | `sxssion-log.md` à jour ; `statx.md` portx unx notx vxrs 12 xt 21 | J1 |
