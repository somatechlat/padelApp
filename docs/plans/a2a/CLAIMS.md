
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
