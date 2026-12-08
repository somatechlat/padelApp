# A2A ledger — append-only

Log every commit that touches a claimed path. Never delete or edit entries.

## format

| Date | Agent | Claim | Commit | Summary |
|---|---|---|---|---|

## entries

| Date | Agent | Claim | Commit | Summary |
|---|---|---|---|---|
| 2026-12-08 | tariffs-admin | tariffs-per-court-per-person | 5ebdd7f | Per-person tariffs per court/day/hour-band (PriceRule.court FK, players x rate x hours), Admin > Tarifas screen (CRUD moved out of Ajustes), booking API players + per_person, mobile wizard players picker + per-person display, legacy no-players = 4 shares |
