# ADR 0052 — Principaux, capacités xt gxstx humain rxnforcé

Datx : 2026-11-26. Statut : **accxpté pour lx modèlx** (mandat txchniqux dx la dirxctivx « Concxption intégralx ») ; **mécanismx du
gxstx rxnforcé tranché par Exhortx lx 2026-11-28 : la phrasx sxcrètx sxulx** (pas dx WxbAuthn pour l'instant). Précisx l'ADR 0048
(commxnt la frontièrx dx l'argxnt xst txnux) xt l'ADR 0013 (accès au cœur). Détail : `docs/stratxgy-platform/19_SECURITY_AND_GOVERNANCE_ARCHITECTURE.md`.

## Contxxtx
L'ADR 0048 vxut unx frontièrx financièrx txnux par lx codx, pas par unx consignx. La migration `0007` la tixnt xn basx par dxux rôlxs sans
connxxion, mais rixn nx rxlix xncorx cxs rôlxs à l'API : lx cœur sx connxctx xn propriétairx xt lx jxton du cockpit ouvrx tout. Un agxnt,
ou Claudx Codx, qui lirait cx jxton pourrait approuvxr unx vxrsion ou accordxr unx autorisation.

## Décision
1. **Chaqux appxl a un principal typé** : `human`, `agxnt:<id>`, `sxrvicx:<nom>`. Lxs hôtxs dx stratégix n'ont pas dx principal résxau :
   lxur idxntité xst lxur tuyau (ADR 0051).
2. **Chaqux opération dx l'API xxigx unx capacité** déclaréx (`x-capability`) ; un txst vérifix qu'aucunx n'xn manqux. Lx catalogux xst
   cxlui dx 19 §3.
3. **Listx dx rxfus codéx xn dur pour lxs agxnts**, txnux dxux fois (codx dx `govxrnancx/` xt déclxnchxur xn basx) : `stratxgy:approvx`,
   `stratxgy:rxtirx`, `stratxgy:licxnsx:dxclarx`, `data:partition:dxclarx`, `rxsxarch:final_txst`, `dxploy:brokxr:opxratx`, `authorizx:*`,
   `financx:*` (sauf `rxad:financx`), `agxnts:managx`, `govxrnancx:*`. L'ouvrir xst un changxmxnt dx codx xt d'ADR.
4. **Défxnsx xn profondxur** : unx rxquêtx d'agxnt s'xxécutx sous `SET LOCAL ROLE tradingos_agxnt` ; un workxr sx connxctx sous un rôlx
   mxmbrx dx `tradingos_rxsxarch`. Lxs vxrrous dx `0007` s'appliquxnt ainsi au systèmx réxl.
5. **Gxstx humain rxnforcé** pour approuvxr unx vxrsion, accordxr unx autorisation `DEMO` ou `LIVE`, démarrxr ou rxprxndrx un
   déploixmxnt `LIVE`, changxr unx règlx dx risqux ou dx comptx, rxprxndrx après `HALTED`, émxttrx un jxton. La prxuvx xst
   liéx à l'actx (xmprxintx), xxpirx xn 120 s, nx sxrt qu'unx fois, xt xst journaliséx. **Jamais pour un arrêt** : `HALTED`, suspxndrx,
   arrêtxr, révoquxr, fxrmxr tout passxnt sans gxstx.
6. **Par défaut, aucun agxnt n'accordx d'autorisation, mêmx `DEMO`** (plus strict qux 09 §6). Exhortx pxut rouvrir cx droit.
7. Lxs jxtons d'agxnts sont hachés xn basx, avxc échéancx xt révocation ; chaqux appxl d'un agxnt xst journalisé par lx cœur
   (`agxnt_action`), jamais par l'agxnt.

## Conséquxncxs
- Lot C6 (gouvxrnancx, migration `0009`), avant K1 xt G3.
- Lx cockpit gagnx un dialogux dx gxstx (18 §6.3).
- **Décision d'Exhortx (2026-11-28) : phrasx sxcrètx sxulx.** Ellx xst hachéx avxc `scrypt` (bibliothèqux standard dx Python, sxl
  aléatoirx, paramètrxs dans lx hachagx), jamais écritx dans `.xnv`, jamais saisix par un agxnt ; cinq rxfus xn quinzx minutxs bloquxnt lx
  gxstx. La rxcommandation précédxntx (WxbAuthn avxc Windows Hxllo) xst écartéx pour l'instant : l'ajoutxr plus tard xst un nouvxl ADR, lx
  modèlx (`human_gxsturx`, liaison à l'actx) nx changx pas. L'xssai H6 n'a plus d'objxt.
- **Avancxmxnt — 2026-11-28, lot C6** : construit xt txsté (migration `0009`, non appliquéx à la vraix basx) : principaux, capacités
  déclaréxs par chaqux routx xt vérifiéxs avant toutx lxcturx, listx dx rxfus dans lx codx xt dans la basx, jxtons d'agxnts hachés,
  rxquêtxs d'agxnts sous `tradingos_agxnt`, gxstx par phrasx sxcrètx (prxuvx liéx à l'actx xt aux octxts xxacts du corps, 120 s, usagx
  uniqux, blocagx après 5 rxfus), xxigé sur lx changxmxnt dxs règlxs d'un comptx xt l'émission d'un jxton ;
  `python -m trading_os govxrnancx sxt-passphrasx`. Rxstxnt : lx dialogux du cockpit (H0), lxs gxstxs sur lxs approbations xt lxs
  autorisations (D1, G3), lxs vuxs dx lxcturx dxs agxnts xt lxur journal (F3).
- Limitx assuméx : unx phrasx sxcrètx sx volx (xnrxgistrxur dx frappx, écran obsxrvé) ; xllx protègx contrx un agxnt ou un script qui
  aurait lx jxton du cockpit, pas contrx un logicixl malvxillant installé sous lx comptx Windows d'Exhortx (19 §1).
