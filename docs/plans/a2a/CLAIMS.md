
## 2026-10-06 security-flow-audit — ACTIVE
| Path | Owner | Scope |
|---|---|---|
| apps/gdpr/** | backend-security | erase PII scrub |
| apps/users/** | backend-security + flutter-auth (urls/views vs mobile) | split by extension |
| apps/adminpanel/views/users.py | backend-security | is_active sync |
| apps/users/permissions.py | backend-security | status gate |
| apps/verification/** | backend-security | attempts locking |
| mobile/lib/features/profile/** | flutter-ui | erase + change password UI |
| mobile/lib/features/auth/** | flutter-ui | session/verify/register |
| mobile/lib/core/** | flutter-ui | api/auth helpers |
| mobile/lib/core/l10n/app_*.arb | flutter-ui | all new keys |
| apps/*/tests*.py | qa-tests | tests only |
| mobile/test/** | qa-tests | tests only |

## 2026-12-08 tariffs-per-court-per-person — ACTIVE
| Path | Owner | Scope |
|---|---|---|
| apps/pricing/** | tariffs-admin | per-person per-hour tariffs, PriceRule.court FK |
| apps/bookings/{services,serializers,views}.py | tariffs-admin | players threading + per-person price |
| apps/adminpanel/views/tariffs.py, views/settings.py, views/calendar.py, templates/**, urls.py | tariffs-admin | Tarifas screen, move pricerule CRUD out of Ajustes |
| mobile/lib/features/booking/**, features/bookings/** | tariffs-admin | players picker + per-person display |
| mobile/lib/core/l10n/app_{es,en}.arb | tariffs-admin | new players/price keys (both ARBs) |
| mobile/test/helpers/fake_api.dart | tariffs-admin | booking preview/create fakes |
| apps/pricing/tests.py, apps/bookings/tests*.py, apps/adminpanel/tests.py | tariffs-admin | tests for the above (qa-tests: see note) |
| tests/e2e/test_settings.py, tests/e2e/test_tariffs.py | tariffs-admin | pricerule assertions move to Tarifas |

## 2026-12-15 malla-v8 — ACTIVE (supersedes the two claims above; entries preserved, append-only)

> Takeover note: `tariffs-per-court-per-person` shipped and was deployed 2026-12-08 (see LEDGER),
> so its claim is fulfilled. `security-flow-audit` has had no ledger activity since 2026-10-06.
> The operator ordered the whole malla (`docs/plans/2026-12-15-malla-de-cambios.md`) implemented
> and deployed on 2026-12-15. Same paths re-claimed below for the malla-v8 agents.

| Path | Owner | Scope |
|---|---|---|
| apps/pricing/**, apps/bookings/**, apps/scheduling/**, apps/courts/** | agent-reservas | E1/E2/E3 price per band/day, C1–C8, C11 consume, H2 |
| apps/adminpanel/views/calendar.py, views/tariffs.py, views/courts.py, templates/adminpanel/{calendar,tariffs,courts}.html | agent-reservas | manual-booking modal, academia blocks, month/week/year |
| apps/events/**, apps/users/{models,serializers,views,forms,admin}.py, apps/adminpanel/views/{events,users}.py, templates/adminpanel/{events,users}.html | agent-eventos | A1–A6, B1–B12, H1 |
| apps/notifications/**, apps/users/emails.py, apps/policies/**, apps/reports/**, apps/common/** | agent-notif | F1–F9, C10, E3 labels, H3, SiteConfig model |
| apps/adminpanel/views/{settings,dashboard,reports}.py, templates/adminpanel/{settings,dashboard,reports}.html | agent-notif | F5/F6/F9 UI, C10 widgets, H3 |
| mobile/** | agent-mobile | every APP row (slider, profile, push, de-hardcoding I1–I11) |
| docs/plans/**, padel/**, Makefile, docker deploy, store/** | coordinator-malla-v8 | integration, prod deploy, iOS publish |

## 2026-12-17 malla-fixes-ronda2 — ACTIVE (operator-ordered fixes + full deploy)

> Operator ordered the whole remaining malla implemented, validated in the iOS
> simulator and published (Android APK to the landing, iOS to the Store).

| Path | Owner | Scope |
|---|---|---|
| apps/events/**, locale/** | agent-fixes | A4 strict level match + message, gettext catalogues |
| apps/notifications/**, apps/bookings/services.py | agent-fixes | F10 admin cancellation alert |
| apps/reports/services.py, apps/adminpanel/{views/dashboard.py,templates/adminpanel/{dashboard,calendar,payments,banners}.html,templates/base_admin.html} | agent-fixes | C10 users-per-channel, C12 canal badge, J5 Fotos del Club admin |
| mobile/lib/**, mobile/integration_test/** | agent-fixes | J gallery, B13/B14, A4 dialog, C13 breakdown, emoji/latency/toast bugs |

## 2026-12-18 doc-control-iso — ACTIVE (documentation baseline + code-comment audit)

> Operator ordered all work documented under ISO document control and every
> doc/comment verified against the current code.

| Path | Owner | Scope |
|---|---|---|
| docs/srs/** | agent-docs | SRS-PADEL-001 v1.3 change control, traceability + verification matrices |
| docs/*.md, docs/plans/*.md | agent-docs | deployment records, completion record |
| mobile/lib/**, mobile/integration_test/**, mobile/tool/** | agent-docs | code-comment audit (read + comment fixes only) |
