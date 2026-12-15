# A2A ledger — append-only

Log every commit that touches a claimed path. Never delete or edit entries.

## format

| Date | Agent | Claim | Commit | Summary |
|---|---|---|---|---|

## entries

| Date | Agent | Claim | Commit | Summary |
|---|---|---|---|---|
| 2026-12-08 | tariffs-admin | tariffs-per-court-per-person | 5ebdd7f | Per-person tariffs per court/day/hour-band (PriceRule.court FK, players x rate x hours), Admin > Tarifas screen (CRUD moved out of Ajustes), booking API players + per_person, mobile wizard players picker + per-person display, legacy no-players = 4 shares |
| 2026-12-08 | tariffs-admin | tariffs-per-court-per-person | e90ed3c | Center the landing hero (logo/title/subtitle were left-aligned) |
| 2026-12-08 | tariffs-admin | tariffs-per-court-per-person | eb43276 | Data migration converts stored rates whole-court -> per-person (/4) at boot so legacy totals (players=4) are unchanged; deployed to prod with the feature |
| 2026-12-08 | tariffs-admin | tariffs-per-court-per-person | 72abe4d | Point the Android download button at the canonical app. APK URL (was a relative link that served a stale build on www) |
| 2026-12-08 | tariffs-admin | tariffs-per-court-per-person | (deploy) | Prod deployed: rates /4 preserved all totals (24/20/32/24, base 8/10), migrations applied, admin Tarifas gated by FinanceRequiredMixin; www.andespadelclub.com resynced to serve the same code as app. (Ambato, not Quito); Android build 14 published at app./padelapp.apk |
| 2026-12-15 | coordinator-malla-v8 | malla-v8 | (branch feat/malla-v8) | Claims takeover per operator order: malla-v8 fixes implemented on feat/malla-v8 by 4 parallel agents (agent-reservas, agent-eventos, agent-notif, agent-mobile); prior claims fulfilled/idle (see CLAIMS.md note). Then prod deploy + iOS build 15 publish. |
