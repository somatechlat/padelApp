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

## 2026-12-15 — Coordinador (MiMo) — DESPLIEGUE PRODUCCIÓN + RELEASES
- **Producción desplegada** (`140.82.15.48`, `/opt/padelapp`, solo padelApp): `main` ff a `bf4ece3`, migraciones aplicadas (SiteConfig + 62 EmailTemplate sembrados), backend/worker/beat healthy, nginx reiniciado, checklist §6 verde (`/api/courts/ /api/club/ /api/feed/ /api/auth/skill-levels/ /privacy /` 200, `/adminpanel/` 302, sin secretos en env).
- **Verificado en vivo**: contrato `config` en `/api/club/` exacto (fail-fast), `/api/feed/` 11 items reales, 3 canchas en BD.
- **Commit `37603ab`** (main, pusheado): pubspec `1.1.0+15`; `mobile/tool/release_ipa.sh` blindado (pre-flight contra la API de ASC: auto-bump de train cerrado —Apple rechazó 1.0.0 con 90186/90062—, build number creciente, fail-fast sin API, `ASC_SUBMIT=1` envía a revisión); store kit corregido (sin reclamos de pago con tarjeta: transferencia/efectivo; privacidad sin Stripe; release notes de esta versión).
- iOS 1.1.0 build 15: reintentando build (primer intento falló en xcodebuild).
- Android: APK firmado → landing `app./padelapp.apk` (sin Play Store a petición del operador).
- **iOS 1.1.0 (build 15) EN REVISIÓN con Apple** (`WAITING_FOR_REVIEW`): train 1.1 creado, build 15 adjunto, What's New en-US + es-MX. Fix de compilación `AppDelegate.swift` (override de `willPresent` contra el FlutterAppDelegate nuevo — commit `9aaf7c0`). Aviso 90725 (SDK): aceptado; exigencia iOS 27 SDK desde abril 2027, sin acción hoy.
- **Android APK release firmado** (CN=Andes Padel, API prod) publicado en la landing: `/opt/padelapp/landing/padelapp.apk` (58.7 MB, respaldo `.prev`), `https://app.andespadelclub.com/padelapp.apk` → 200 con el tamaño nuevo. Sin Play Store a petición del operador.

## 2026-12-17 — padelApp-dev
- `7f0932e` fix: GET /api/club/ emits config.time_groups from admin SiteConfig (contract
  gap behind the client's "Error de configuracion del club"); app-side purge of every
  hardcoded business value (breakdown segment contract, booking invalidation, duration/
  age/upload limits from admin config, strict money/refresh parsing, no Stripe strings).
  Tests: Django 641+ green (make test-dev EXIT=0), flutter 70/70, analyze clean.
- Prod deploy 140.82.15.48 (/opt/padelapp, andespadel-prod-*): `7f0932e` live, migrate
  common applied, backend/worker/beat rebuilt, nginx restarted.
  Verified: https://app.andespadelclub.com/api/club/ -> config.time_groups
  {morning_until: 12, afternoon_until: 18}.

## 2026-12-17 — padelApp-dev
- `eb63d13` chore: purge Stripe and sync every doc with the code. Payments = bank
  transfer (receipt) + cash at venue, physical in Ecuador — no gateway anywhere. Removed
  Stripe secrets from settings (base/prod/prod_local/_checks), compose mounts, Makefile
  targets, security tests. Synced SRS (payments/C11-PCI/limits/webhooks), AGENTS.md §10b,
  README, mobile/README, DEPLOY/DEPLOYMENTS/SECURITY/TESTING_GUIDE/DEPLOYMENT_PLAN to the
  real store state (iOS 1.1.0 build 15 READY_FOR_SALE; Android 1.1.0+15 landing APK, no
  Play). push channel description now from l10n; Android keystore path relative. Verified:
  settings parse, all compose YAML valid, zero STRIPE_ refs in runtime code, 7/7 pure
  secret-validation checks, flutter analyze clean + 70/70. Full make test-dev deferred:
  Docker Desktop was manually paused (env), re-run on request.

## 2026-12-17 — malla-fixes-ronda2 (agent-fixes)
- fix(events): A4 strict level match (deny lower AND higher), spec message + change-request button (malla A4)
- feat(notifications): F10 admin email on every cancellation (`admin_booking_cancelled`)
- feat(admin): C10 dashboard bookings+users per channel (histórico), C12 canal badge in calendar + payments registry
- feat(admin): J5 "Fotos del Club" admin rename (banners reused as the club photo gallery)
- feat(mobile): J1–J4 Fotos del Club slider (no title) below RESERVA AHORA + full-screen viewer with navigation
- feat(mobile): B13 level/category under jugadores, B14 "YA NO ME APUNTO", A4 exact notice
- fix(mobile): C13 booking breakdown wraps (no cut), proactive JWT refresh (latency), 2s toast (deleted notification)
- test: backend suite green, flutter 70/70, journey + fixes captures on iOS simulator

## 2026-12-18 — publish + register contract (agent-fixes)
- feat(mobile): registro exige NIVEL y CATEGORIA (A6 ambos obligatorios, sin auto-seleccion); perfil A2 validado en simulador con cuenta registrada por la UI real
- feat(admin): galeria "Fotos del Club" con 6 fotos reales publicadas via seed (PromoBanner)
- test: harness de captura con dart-define (env del host no llega al simulador), cierre robusto de date picker y botones
- deploy: backend prod 015d86d + e9233e9; APK release 59MB publicado en landing (padelapp.apk); iOS build 16 (1.2.0) subido a TestFlight/ASC

## 2026-12-18 doc-control-iso — documentation baseline + code-comment audit

- feat: emoji palette renders bundled Twemoji artwork (39 PNG 72x72, CC-BY 4.0,
  THIRD_PARTY_NOTICES.md); inserts the real emoji char. COLR font approach
  abandoned — Impeller does not draw COLR glyphs on iOS; global
  fontFamilyFallback abandoned — it poisoned text metrics (ListTile overflow).
- docs(srs): SRS-PADEL-001 v1.3 — module M18 (F-0107..F-0124) covering the
  Dec-2026 malla; 07/08 matrices updated; new 09-delivery-verification-record
  (deployments, simulator evidence, limitations LIM-01..03). README + change
  log updated. DEPLOYMENTS.md points at doc 09 for delivery history.
- audit: code comments verified against code — events/models.py A4 comment
  corrected (exact match, not >=); emoji picker provenance documented.
- verify: flutter analyze clean, flutter test 70/70, py_compile on edited model.

## 2026-12-18 versioning-policy — SemVer codified (operator order)

- docs(srs): SRS-PADEL-001 v1.4 — new normative doc 10-versioning-release-policy:
  PATCH = fixes only, MINOR = features, MAJOR = breaking + operator approval;
  build numbers monotonic; single pubspec version source; worked example
  (why 1.2.0 and not 1.1.1) + release history table. 09 record now logs bump
  type per delivery; DEPLOYMENTS.md + pubspec.yaml point at the policy.
- enforce: release_ipa.sh guards — G1 fatal on MAJOR unless ALLOW_MAJOR_BUMP=1
  + MAJOR_BUMP_REASON; G2 warns on PATCH bumps containing feat: commits;
  INVALID (non-increasing) fatal. bash -n clean, classifier tested.

## 2026-12-18 store-review-1.2.0 — release live + metadata non-conformity found

- iOS 1.2.0 (build 16) APPROVED and LIVE on the App Store (submission
  c7235ad1 COMPLETE; READY_FOR_DISTRIBUTION 2026-12-18T20:27Z). Store URL:
  https://apps.apple.com/app/id6806321664
- review finding (LIM-04): live listing descriptions (es-MX + en-US) falsely
  claim card payments (scope = transfer + cash only) and pt/ca languages
  (dropped in ae485da). Live metadata is locked (API 409 STATE_ERROR); fix
  rides the reserved 1.2.1 PATCH (metadata + Twemoji palette).
- docs(srs): 09 record updated — LIM-03 closed, LIM-04 opened.

## 2026-12-18 lim04-deferred — operator decision

- Operator decided to DEFER the store-metadata fix (LIM-04) to the next
  feature release (1.3.0): corrected descriptions (transfer + cash only,
  es/en only) ride that version's metadata. LIM-04 stays open until then.
