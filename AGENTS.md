# AGENTS.md

Operating brief for AI agents and humans working in this repo. Read this before
touching anything. It encodes decisions that are not obvious from the code and
that have already been gotten wrong once.

---

## 1. What this is

**Andes Padel** — booking platform for a padel club in Ambato, Tungurahua, Ecuador.

Three surfaces, one repo:

| Surface | Stack | Where |
|---|---|---|
| API + admin panel | Django 5.2 + DRF + SimpleJWT + Celery | `apps/`, `padel/` |
| Mobile app | Flutter 3.47 / Dart 3.13 | `mobile/` |
| Marketing site | Static HTML | `landing/` |

Postgres + Redis behind nginx. Compose-driven. Currency USD, timezone
`America/Guayaquil`, default language Spanish.

---

## 1b. Project structure at a glance

Read this once and you know where everything is.

```
padelApp/
├── AGENTS.md                  ← you are here. Operating brief. Read first.
├── README.md                  ← project overview
├── TESTING_GUIDE.md           ← how to run every test suite
├── Makefile                   ← all entry points (see §5)
│
├── padel/                     ← Django project (settings, urls, celery, wsgi)
│   └── settings/              ← base / dev / prod / prod_local /
│                                _posture / _secrets / _checks
│
├── apps/                      ← 14 Django apps
│   ├── HTTP apps (views/urls/serializers):
│   │   users · courts · bookings · payments · notifications
│   │   events · gdpr · reports · adminpanel
│   └── Library apps (models + services only):
│       policies · pricing · scheduling · security · verification · common
│
├── mobile/                    ← Flutter app (iOS + Android)
│   ├── lib/
│   │   ├── core/              api_client · storage · friendly_error
│   │   │                      form_validation · locale_controller
│   │   │                      push_notification_service · theme
│   │   │                      l10n/ · models/ · widgets/
│   │   ├── features/          auth · booking (wizard) · bookings (list)
│   │   │                      events · home · notifications · profile
│   │   └── shell/             app_shell.dart — 5-tab NavigationBar
│   ├── integration_test/      capture_public_test.dart  (login + register)
│   │                          capture_store_test.dart   (all 5 tabs + wizard)
│   ├── test/                  hermetic unit tests (fake_api.dart, no network)
│   ├── tool/                  release_ipa.sh — one-command iOS ship
│   └── android/               upload-keystore.jks + key.properties (gitignored)
│
├── store/                     ← everything to publish on both stores
│   ├── apple-app-store/
│   │   ├── images/            app-icon-1024.png
│   │   │   └── screenshots/   iPhone_6.9/ · iPhone_6.5/ · iPad_13/
│   │   ├── metadata/          en-US/ · es-ES/  (name, subtitle, description,
│   │   │                      keywords, URLs, release_notes)
│   │   │   app_privacy.txt    ← Apple questionnaire answers
│   │   └── review-notes.txt   ← what the reviewer sees
│   └── google-play/
│       ├── images/            app-icon-512 · feature-graphic-1024x500
│       │   └── screenshots/phone/   9:16, 1320x2347
│       ├── listing/           en-US/ · es-419/
│       ├── release-notes/     en-US.txt · es-419.txt
│       ├── data-safety.txt    ← Play questionnaire answers
│       └── content-rating-draft.txt
│
├── landing/                   ← static marketing site (privacy.html lives here)
├── docker/                    nginx · backend · secrets templates
├── tests/
│   ├── e2e/                   Playwright (own pytest.ini)
│   └── journey_check.py       smoke every customer journey against a live API
└── docs/
    ├── DEPLOYMENTS.md         ← current. Port/URL truth.
    ├── BUILD_AND_DEPLOY.md    ← current
    ├── SECURITY.md            ← current
    ├── plans/                 ← design + change records (dated)
    └── srs/                   ← HISTORICAL requirements baseline (see §8)
```

**The two folders that get confused:** `mobile/lib/features/booking/` is the
booking **wizard**; `mobile/lib/features/bookings/` is the booking **list**
screen. Do not merge them.

**Where business logic goes:** `apps/<app>/services.py`, never in views or
serializers. Serializers validate and reshape; they must not write to the DB
or call Celery.

---

## 2. Non-negotiables

These are the rules that bite. Breaking them is a bug, not a style choice.

1. **Never commit secrets or build artifacts.** `.gitignore` covers Firebase
   config, keystores, `*.ipa`/`*.apk`, service accounts, `runsecrets/`. If you
   find one tracked, untrack it (`git rm --cached`) — do not delete the local
   copy, and say so in the commit message.
2. **Never show raw exceptions in the UI.** `e.toString()` / `DioException`
   dumps must not reach a screen. Route through
   `mobile/lib/core/friendly_error.dart` → `friendlyErrorMessage(err, l10n)`.
3. **Every user-facing string goes through i18n.** Flutter: `l10n.key`, and the
   key must exist in **all four** ARBs. Django: `gettext` / `gettext_lazy`.
   A key present in `en`/`es` but missing from `ca`/`pt` silently falls back to
   Spanish in the generated files — that is a bug users see.
4. **Never use `_` as a throwaway variable name in any module that calls
   gettext.** `_` is gettext. `_, created = ...` shadows it and every earlier
   `_("...")` in that function raises `UnboundLocalError`. Use `_player`,
   `_obj`, or similar.
5. **No Claude/AI attribution in commits or PRs.** No `Co-Authored-By`, no
   "Generated with", no session links. Commit as the configured git identity.
6. **Do not commit directly to `main` without being asked.** Branch first.
7. **Python side: `ruff check .` and `flake8 apps padel` must pass.**
   Flutter side: `flutter analyze` must report **No issues found!**
8. **Configuration lives in `padel/settings/*.py` — not in env vars, not in
   literals in app code.** Env is for system-wide things only
   (`DJANGO_SETTINGS_MODULE`, the DB/Redis URLs, the `BACKEND_IMAGE` tag).
   Every absolute URL the backend emits is derived from `SITE_BASE_URL` (per
   environment; prod derives it from `PROD_DOMAIN`) and the `CLUB_*` block in
   `base.py`; commands that walk the API read `API_ORIGIN`. `apps/users/emails.py`
   hardcoded the club's WhatsApp, Instagram, maps and site URLs until 2026-10-15
   — which meant a dev box mailed production links. Do not put a host back in
   there.

---

## 3. Architecture

### Django (`apps/` + `padel/`)

```
padel/settings/
  base.py       # INSTALLED_APPS, DRF/JWT/Celery/i18n. TIME_ZONE=America/Guayaquil
  dev.py        # DEBUG, CELERY_TASK_ALWAYS_EAGER
  prod.py       # HSTS/SSL + validate_production_secrets()
  prod_local.py # production-shaped laptop run (no real destinations)
  _posture.py   # security settings both production-shaped modes share
  _secrets.py   # reads /run/secrets/*, fail-closed
  _checks.py    # fail-fast secret validation
```

Apps fall into two kinds — keep the boundary clean:

- **HTTP apps** (have views/urls/serializers): `users`, `courts`, `bookings`,
  `payments`, `notifications`, `events`, `gdpr`, `reports`, `adminpanel`.
- **Library apps** (models + services only, no HTTP): `policies`, `pricing`,
  `scheduling`, `security`, `verification`, `common`.

Layering rule: **business logic belongs in `services.py`, not in views or
serializers.** Serializers validate and reshape; they should not write to the
DB or call Celery. Models should not fan out notifications.

Known violations (do not add more; fix when you touch the file):
- `apps/events/models.py` — `OpenMatch.notify_category` and `NewsPost.publish`
  fire Celery tasks from model methods.
- `apps/users/` has no `services.py`; auth flows live in serializers/views.
- `apps/adminpanel/` was a 1046-line monolith; it is now the `views/` package
  plus `mixins.py` for role scoping. Keep per-view modules focused.

### Secrets

One file per secret, mounted at `/run/secrets/<name>` by compose, read by
`padel/settings/_secrets.py`. No environment variables (visible to
`docker inspect`), no `secrets.py` module (importable by anything in the
process, one `cat` from a commit).

- local: `docker/runsecrets/`, generated by `make secrets-init`
- server: `/opt/padelapp/docker/runsecrets/`, provisioned once — directory
  `0700`, files `0644`. Compose mounts file secrets with the **host's** file
  mode intact and the app reads them as uid `1000`, so a `0600` root-owned
  file is unreadable in the container (macOS hides this: Docker Desktop
  remaps ownership, which is how dev survives it). The directory is what
  keeps the host side private.
- names: `secret-key`, `db-password`,
  `firebase-service-account.json`, plus prod-only `email-host`,
  `email-host-user`, `email-host-password`, `email-from`, `prod-domain`

`prod.py` refuses to boot on a missing secret, on the `dev-only-` prefix, or on
a value copied from a template (`padel_prod_change_me`, `replace_me`).
Topology — DB name/user/host, the redis URL — is configuration and lives in the
settings modules, not in the secret set.

### API surface

Mounted at `/api/` (**no version segment** — the SRS says `/api/v1/`, the code
does not). See `padel/urls.py`:

- `/api/auth/` — users + gdpr (login, register, verify, reset, devices, skill-levels)
- `/api/` — courts, bookings, payments, notifications, reports, events,
  tournaments, open-matches, news, club, banners, change-requests
- `/adminpanel/` — server-rendered staff dashboard
- `/api/schema|docs|redoc/` — drf-spectacular

### Flutter (`mobile/lib/`)

```
core/      api_client, storage, friendly_error, form_validation, locale_controller,
           push_notification_service, theme, l10n, models/, widgets/
features/  auth/  booking/  bookings/  events/  home/  notifications/  profile/
shell/     app_shell.dart
```

`features/booking/` (the wizard + payment flow) and `features/bookings/` (the
list screen) are different folders. Confusing on purpose of history — do not
merge casually.

---

## 3b. Admin panel RBAC

Role hierarchy, low to high:

```
cliente < recepcionista < gerente < dueno < superadmin
```

Constants live in `apps/adminpanel/admin_base.py`:

| Constant | Roles |
|---|---|
| `STAFF_ROLES` | recepcionista, gerente, dueno, superadmin |
| `MANAGER_ROLES` | gerente, dueno, superadmin |
| `FINANCIAL_ROLES` | dueno, superadmin |

Gate whole views with `StaffRequiredMixin` / `ManagerRequiredMixin` /
`FinanceRequiredMixin`. When one view mixes routine and privileged `post()`
actions, call `require_roles(request, ROLES)` at the top of the handler — it
raises `PermissionDenied`. Do not swallow an authorization failure as
`messages.error` + redirect: that is a soft failure an attacker can script
around, and it does not show up as a 4xx in logs.

Action-level matrix (what each role may actually do):

| Action | recepcionista | gerente | dueno / superadmin |
|---|---|---|---|
| Calendar, courts, banners, events | yes | yes | yes |
| Create/cancel booking, block slot | yes | yes | yes |
| Confirm / reject bank transfer | **yes** | yes | yes |
| Record cash | yes | yes | yes |
| Refund | no | no | **yes** |
| Change a user's status (suspend/activate) | no | **yes** | yes |
| Change a user's role | no | no | **yes** |
| Club settings (bank details, policies) | no | no | **yes** |
| Audit log | no | no | **yes** |
| Reports — booking counts | no | **yes** | yes |
| Reports — revenue, per-court income, top customers | no | **restricted** | **yes** |
| Reports — CSV export (customer emails) | no | no | **yes** |

Design notes, so the next change does not undo them:

- **Transfer confirm/reject is front-desk work.** Receptionists verify the
  receipt at the counter and need to act; routing it through a manager just
  queues up people standing at the desk. It is reversible and non-financial.
- **Refund is not.** Refund moves money and is `FINANCIAL_ROLES` only.
- **Role changes refuse privilege escalation with 403**, not a flash message:
  a `dueno` cannot mint a `superadmin`, and nobody can assign a role above
  their own (`role_level`).
- **The last `superadmin` cannot be demoted.** Doing so would lock every
  privileged surface with no way back in.
- **Revenue is owner-only.** `ReportsAdminView` does not even compute the
  aggregates unless the role is in `FINANCIAL_ROLES`, so a template slip
  cannot leak them. Managers see booking counts and "Restringido".
- Django admin (`/admin/`) has its own gate: `RoleGatedAdmin` in
  `apps/adminpanel/admin_base.py`. It is coarser than the panel and should be
  tightened independently.

Payment service safety bounds (`apps/payments/services.py`) back the RBAC up,
because a handler can be reached from more than one view:

- `confirm_transfer` is **idempotent** and atomic — a double-click does not
  send two notifications or re-run the booking transition.
- `reject_transfer` refuses a payment that is no longer pending.
- `refund` refuses a non-positive amount, an amount above what was captured,
  and a second refund of the same payment. Amounts are coerced through
  `Decimal(str(...))` because `payment.amount` can arrive as a bare string.
- `_record_cash_payment` is wrapped in `transaction.atomic()`, so a failed
  `booking.transition_to("confirmed")` leaves no orphan `Payment` row.

---

## 4. Environments and ports

Three Docker Compose projects. **There is no port 8000.** Old docs that say
`localhost:8000` are stale.

| Env | Project | Ports | Compose | Make targets |
|---|---|---|---|---|
| dev | `andespadel` | 28000–28003 | `docker-compose.yml` + `docker-compose.dev.yml` | `up-dev`, `test-dev`, `fltest-dev`, `seeddemo-dev` |
| test | `andespadel-test` | 29000–29003 | + `docker-compose.test.yml` | `up-test`, `test-test`, `seeddemo-test` |
| prod | `andespadel-prod` | 34000–34003 | + `docker-compose.prod.yml` | `up-prod`, `down-prod` |
| localprod | `andespadel-localprod` | 35000–35003 | + `docker-compose.localprod.yml` | `up-localprod`, `down-localprod`, `test-localprod`, `journey-localprod` |

Port map within each env: `N000` db, `N001` redis, `N002` backend/API,
`N003` nginx.

- **API_DEV is `http://127.0.0.1:28002/api`** — this is also the default in
  `mobile/lib/core/api_client.dart`. Release builds must override with
  `--dart-define=API_BASE_URL=https://app.andespadelclub.com/api`.
- `docker-compose.yml` must never be run alone; always pair with an env overlay
  and a `-p` project name.
- `compose.prod.yml` / `compose.server.yml` (legacy, unused) were **deleted**
  2026-09-29. The live prod overlay is `docker-compose.prod.yml`.
- **`localprod`** is the production-shaped stack for a laptop:
  `padel.settings.prod_local` + `docker-compose.localprod.yml`. It existed on
  paper only until 2026-10-15 — the compose file, the Make targets and the TLS
  terminator were missing, and `prod_local` could not import at all because it
  did `from prod import *`, which demands a real `PROD_DOMAIN` and non-empty
  SMTP while localprod deliberately has neither. It now imports
  `padel/settings/_posture.py` (the security settings both production-shaped
  modes share) instead, so the two cannot drift. Same security
  posture as prod (`DEBUG=False`, gunicorn, secure cookies, TLS), only the
  destinations differ (file-based email, push off, demo data). There is no
  payment gateway anywhere — bookings are paid by bank transfer or cash at the
  venue. HSTS is deliberately
  **off** there — a one-year HSTS header on a laptop hostname is a footgun and
  preload is effectively irreversible. That is the single intentional
  divergence from prod; do not "fix" it by turning preload on locally.

---

## 5. Commands

```bash
make up-dev          # start dev stack
make test-dev        # pytest apps -q  (needs stack up)
make lint            # ruff check . && flake8 && bandit -r apps   (inside container)
make fltest-dev      # flutter test against the dev API
make flcheck         # flutter analyze
make flrun           # flutter run
make seeddemo-dev    # demo data, password Andes12345!  — dev/test only, NEVER prod
make secrets-init    # generate docker/runsecrets/* (real random, never overwritten)
make journey-dev     # every customer journey over HTTP, in the dev container

# ── production data on your laptop ──────────────────────────────────────────
make mirror-prod PROD_SSH="sshpass -p '…' ssh root@140.82.15.48"
                     # dump the club's content from prod, load it into dev
make mirror-verify   # same counts printed from both sides, so you can diff

# ── localprod: production-shaped stack on the laptop ────────────────────────
make up-localprod    # secrets + self-signed cert + build + start (35000–35003)
make test-localprod  # pytest against Postgres, prod_local settings
make journey-localprod

# ── release ────────────────────────────────────────────────────────────
make ship-ios        # bump build → IPA → upload to TestFlight
                     #   needs ASC_USER + an APP-SPECIFIC PASSWORD (not the
                     #   Apple ID password). API_BASE_URL defaults to prod.
make ship-android    # Play-ready SIGNED AAB (Play requires AAB, not APK)
                     #   refuses to build without mobile/android/key.properties

# ── store screenshots ──────────────────────────────────────────────────
# Capture every store screen on a simulator. Reads the local seeded stack.
cd mobile && SCREENSHOT_DIR=/tmp/shots flutter drive \
  --driver=test_driver/integration_test.dart \
  --target=integration_test/capture_store_test.dart \
  --dart-define=API_BASE_URL=http://localhost:28002/api \
  --dart-define=SKIP_PUSH_PROMPT=true --dart-define=SKIP_PUSH=true \
  --dart-define=SHOT_EMAIL=cliente@andespadelclub.com \
  --dart-define=SHOT_PASSWORD=Andes12345! \
  -d "iPhone 17 Pro Max"        # or "iPad Pro 13-inch (M5)"

# Smoke every customer journey against a live API
python3 tests/journey_check.py https://app.andespadelclub.com/api
```

`SKIP_PUSH` is capture-only: in the iOS simulator there is no APNS token, so
`FirebaseMessaging.getToken()` blocks for a minute and starves the parallel
Dio calls — every tab then paints "Error de conexión" while the API answers in
~0.3s. Production builds never set it. `SKIP_PUSH_PROMPT` skips only the
permission sheet.

Python lint on the host (faster than the container):

```bash
python3 -m ruff check .
python3 -m flake8 apps padel
```

Flutter, always with the full path and these flags:

```bash
cd mobile
/usr/local/bin/flutter analyze --no-version-check --suppress-analytics
/usr/local/bin/flutter test  --no-version-check --suppress-analytics \
  --dart-define=API_BASE_URL=http://127.0.0.1:28002/api
```

**Never use `~/development/flutter`** — the project's Flutter is
`/usr/local/bin/flutter` (3.47.1).

---

## 6. i18n rules

**Two locales: es, en.** Catalan and Portuguese were removed everywhere on
2026-10-16 at the operator's request (ARBs, `settings.LANGUAGES`, the profile
picker, `locale/`, admin i18n fields). Treat that as a product decision, not a
cleanup: removing a language later is a migration, because stored
`language_code` values and i18n dicts keep referencing it. Spanish is the
default and the fallback; device locale is deliberately ignored.

### Flutter

- ARBs live in `mobile/lib/core/l10n/app_{es,en}.arb`.
- `mobile/l10n.yaml` sets `template-arb-file: app_es.arb`.
- **Adding a key means adding it to both ARBs in the same change.** Because the
  template is `app_es.arb`, a key missing from `app_en.arb` compiles fine and
  shows **Spanish** to English users. This has already shipped once — the entire
  payment flow was Spanish for non-Spanish users.
- After editing ARBs run `flutter gen-l10n` and commit the regenerated
  `app_localizations*.dart`. **`gen-l10n` does not delete stale
  `app_localizations_<locale>.dart`** — with the ARB gone the class still
  compiles and just sits there. Remove it by hand.
- `LocaleController.supportedCodes` must stay in sync with
  `AppLocalizations.supportedLocales`. The generated lookup **throws** for an
  unsupported locale, so a `pt` left in secure storage from before the cull
  would crash on launch; the controller ignores any stored code outside that
  set, and `setLanguage` refuses one.
- Language endonyms in the profile picker (`Español`, `English`) are
  intentional and are **not** a translation miss.

### Django

- Catalogs in `locale/{es,en}/LC_MESSAGES/django.{po,mo}`.
- `settings.LANGUAGES` is `es`/`en` only. `resolve_request_lang()` reads it, so
  `?lang=ca` and `Accept-Language: pt` now fall back to Spanish — that is the
  contract, and `apps/courts/tests_api.py` pins it with a fixture that still
  carries Catalan on purpose, so a leak would fail the test.
- Wrap user-visible strings: `gettext as _` in views,
  `gettext_lazy as _` in models.
- Source strings are Spanish. After adding one:
  `python3 -m django makemessages -l es -l en`, translate the empty
  `msgstr`, then `msgfmt -o <po> <mo>`. Commit both `.po` and `.mo`.
- **`msgfmt` silently drops `fuzzy` and empty-`msgstr` entries from the `.mo`.**
  The catalogue then looks translated in git while `gettext()` hands back the
  source string at runtime. `locale/es` shipped exactly that way — 17 fuzzy +
  2 empty — so Spanish users received English notifications, and the stale
  fuzzy `msgstr` were *wrong* (`Payment failed` → "Pago recibido", `Transfer
  rejected` → "Transferencia confirmada"). Un-flagging them would have shipped
  opposite-meaning messages; they needed real translations. After any
  `msgmerge`/`makemessages`, run
  `msgfmt --statistics -o /dev/null <po>` and require **0 fuzzy, 0 untranslated**
  before deploying. `apps/notifications/tests.py` asserts every
  `MESSAGE_TEMPLATES` msgid is present in the compiled catalogue for both locales.
- Emails are multipart: `apps/notifications/services.py` passes
  `html_message=notification_email_html(...)`, built on the same branded
  `apps/users/emails.py` shell the auth mails use. A notification mail without
  an HTML part is a regression.
- **msgid must match the source byte-for-byte**, accents included. A catalog
  entry of `Credenciales invalidas` does not match code that calls
  `_("Credenciales inválidas")`.
- **`gettext()` on a variable is not extractable.** `makemessages` only sees
  string *literals* passed to a recognized name (`gettext`, `gettext_lazy`,
  `gettext_noop`, `pgettext`, `_`). A table of literals localized later via
  `gettext(template[0])` is invisible to it: the msgids go obsolete (`#~`) and
  the strings ship untranslated in every language. Wrap the literals at
  definition time with `gettext_noop(...)` and call `gettext(...)` at render
  time. Spell out `gettext_noop` rather than aliasing it to `_` — `_` is
  gettext, and rebinding it is the shadowing trap above. See
  `apps/notifications/services.py` `MESSAGE_TEMPLATES`, which had exactly this
  bug: notification titles and bodies were English for every locale.
- Dict **keys** in such tables are event identifiers, not user-facing. Do not
  wrap them — a `gettext_noop("booking_confirmed")` key pollutes the catalog.
- Adminpanel templates are currently Spanish-only. Do not claim 4-language
  admin coverage in docs.

---

## 7. Testing

- Django tests: colocated per app (`apps/<app>/tests.py`, `tests_api.py`,
  `tests_auth.py`, `tests_security.py`). 215 tests. Need Postgres —
  `make up-dev && make test-dev`.
- Flutter tests: `mobile/test/`. **Hermetic** — `test/helpers/fake_api.dart`
  stubs `ApiClient`, so `flutter test` needs no Docker and no network. Failure
  injection is available (`FakeApi.offline = true`, bad password → real 401).
- Playwright E2E: `tests/e2e/` with its own `pytest.ini` — 111 admin + 28 auth
  tests. Separate from the Django suite.
- `AuthState.error(l10n)` takes `l10n` and maps through `friendlyErrorMessage`,
  so it is non-null exactly when `hasError` is. Do **not** use it as a success
  signal — assert `authenticated`, written tokens, or a call-log entry instead.
- Never assert `error, isNull` as proof that something worked.

---

## 8. Gotchas already hit

| Trap | Reality |
|---|---|
| `localhost:8000` | Does not exist. Use 28002 (dev) / 29002 (test) / prod URL. |
| `make seed-test` | Not a target. It is `seeddemo-test`. |
| `_ , created = Model.objects.get_or_create(...)` | Shadows gettext. Always. |
| `gettext(some_variable)` | Not extractable. Wrap the literal in `gettext_noop` where it is defined or `makemessages` marks it obsolete and it ships untranslated. |
| Adding an ARB key to `en`+`es` only | Ships Spanish UI to ca/pt users. |
| `firebase_options.dart` | Gitignored. Push is **optional**: without it the app still builds and runs, with push disabled. Run `flutterfire configure` to enable FCM. |
| `Manual_Usuario_AndesPadel.docx`, `images/Archive.zip` | Were tracked despite `*.docx`/`*.zip` in `.gitignore`. Ignore rules do not untrack. |
| `disenio ` (trailing space) | Accidental design-asset dump, also has `loos/` (typo for "logos"). Not code. |
| `apps/common/timefmt.py` | Was untracked while imported in 5 places. Commit files before pushing work that depends on them. |
| SRS (`docs/srs/`) | Requirements baseline, partially superseded. It says `/api/v1/`, 10-char passwords, partner-matching is v2 — none of which match the code. Treat as historical contract, not ground truth. |
| Password policy | SRS says 10+ with complexity; code is `min_length: 8`, no complexity validator. |
| `tester.pump(Duration(...))` | Advances the **fake** clock and returns at once. Use `Future.delayed` + `pump()`. |
| `find.text(...)` in a tabbed `IndexedStack` | All five tabs stay mounted, so every AppBar title is in the tree. Use `.hitTestable()` on a marker unique to the screen. |
| `find.byIcon(Icons.x)` on `NavigationBar` | Both outline and filled icons stay in the tree. Not a readiness signal. |
| `tester.pageBack()` | Looks for the tooltip "Back". The app is Spanish, so the tooltip is "Atrás" and the tap never happens. Tap `find.byType(BackButton)` instead. |
| iOS `takeScreenshot` / `simctl io screenshot` | A PNG under the wrong name means the readiness signal lied, not the capture. |
| iOS keychain survives app uninstall | `simctl uninstall` leaves secure storage. Use `simctl erase` to clear a stale token. |
| `NSExceptionDomains` with an IP address | ATS ignores IP-address exception domains. `NSAllowsLocalNetworking` is what actually permits `http://127.0.0.1` / `http://localhost`. |
| Release `API_BASE_URL` | A release binary that falls back to `http://127.0.0.1:28002/api` installs fine and cannot reach anything on a device. `baseUrlFor()` now throws in release for an unset or loopback host. Pass `--dart-define`. |
| `VAR=x cmd -u "$VAR"` | The shell expands `$VAR` before the assignment applies. `export` first. |
| JWT ES256 for App Store Connect | Requires the **raw** 64-byte `r||s` signature. `openssl dgst -sign` emits DER; convert it. Also `aud` must be `appstoreconnect-v1`. |
| App Store Connect `uploadOperations` | Pre-signed S3. Send only the given headers — `Authorization` breaks the signature. |
| `whatsNew` in `PREPARE_FOR_SUBMISSION` | Locked until the first release. Not a submission blocker. |
| App Privacy questionnaire | Not in the App Store Connect API. No `es-EC` locale — use `es-MX` for Ecuador. |
| Google Play AAB vs APK | Play rejects APKs for new apps. `make ship-android` builds the AAB. |
| Google Play personal accounts | A **personal** (not organization) dev account needs a 14-day closed test with ~12 testers before production. |
| `images/generate_manual.py` | Regenerates `Manual_Usuario_AndesPadel.docx`. RBAC wording in it must match `apps/adminpanel/admin_base.py`. |
| `journey_check --base` | The **management command** builds `base + path` where every path starts with `/api/`, so its base is a bare origin; `tests/journey_check.py` is the opposite and takes a `.../api` base. The command now strips a pasted trailing `/api`, but know which of the two you are running. Its default is `settings.API_ORIGIN` — gunicorn's loopback in dev, the public origin in prod (no loopback in that allowlist). |
| `make test-dev` dying at ~91% with `Error 137` | Not an assertion failure — the backend container was capped at 1GiB and pytest's Postgres run exceeds it (cgroup `oom_kill` increments). `make test-dev` runs through `docker-compose.testsuite.yml`, which gives the throwaway test container 3g. **There is no SQLite path**: the suite runs against Postgres or it does not count. |
| `docker exec -T` | `-T` is a **compose** flag. Plain `docker exec` has `-i`/`-t`; passing `-T` fails with "unknown shorthand flag: 'T'". |
| Secrets mounted at the wrong path | Compose mounts a secret at `/run/secrets/<key name>`, not at the filename. Key the secret `db-password` (dashed) or it lands as `/run/secrets/db_password` and settings raise at boot. |
| `Secret 'secret-key' is missing or empty` with the file present | The mount keeps the host's mode: `0600 root:root` is unreadable by the container's uid 1000, and `read()` used to swallow the EACCES like a missing file. `chmod 644` the files, keep the dir `0700`. macOS never shows this — Docker Desktop remaps ownership. |
| A key missing from a Django setting | `CLUB_SITE`/`CLUB_PRIVACY` are **not** settings — they are derived in `apps/users/emails.py` from `settings.SITE_BASE_URL`, because prod re-assigns `SITE_BASE_URL` after `from base import *` and any copy in `base.py` would go stale. Asking `settings.CLUB_SITE` raises `AttributeError`. |

---

## 9. Docs map

Trust levels as of 2026-10-04:

- **Current:** `README.md`, `docs/DEPLOY.md` (production vs laptop: topology,
  deploy runbook, verification), `docs/DEPLOYMENTS.md`,
  `docs/BUILD_AND_DEPLOY.md`, `docs/SECURITY.md`, `TESTING_GUIDE.md`,
  `mobile/README.md`, `store/README.md`, this file.
- **Historical:** `docs/DEPLOYMENT_PLAN.md`, `docs/plans/`, `docs/srs/`.

**Production domain: `andespadelclub.com`** (operator-supplied 2026-09-29).
Public site `https://www.andespadelclub.com`, API `/api/`, admin
`/adminpanel/`, privacy `/privacy`, from-address `no-reply@andespadelclub.com`.
Store it as the **bare apex** — `validate_production_host()` normalizes a
pasted `https://www.andespadelclub.com` and `prod.py` derives `www.` from
there, so `www.www.` cannot happen.

**Production is live.** Verified 2026-10-03:

| Fact | Evidence |
|---|---|
| API host | `https://app.andespadelclub.com/api` → `140.82.15.48` |
| TLS | Let's Encrypt, `CN=app.andespadelclub.com`, valid 2026-10-01 → 2026-12-30 |
| Deploy root | `/opt/padelapp`, compose project `andespadel-prod` |
| nginx vhost | `/etc/nginx/sites-enabled/padelapp` |
| `GET /api/courts/` | 200 |
| `GET /privacy` | 200 |

**`www.andespadelclub.com` is a different machine** (`190.92.174.243`) and does
**not** serve `/api` or `/privacy` (404). It is not provisioned to this
operator. Every URL in the store kit, the landing page and the release
scripts therefore uses the `app.` subdomain — do not "tidy" it to `www.`.

That box also hosts unrelated work (`loyallia-*`, `soma-agent-zero`).
Confine changes to `/opt/padelapp`, the `padelapp` vhost and the
`andespadel-prod-*` containers. Do not touch the other vhosts or containers.

`make up-prod` still works but **confirm with the operator before deploying** —
the code is wired to this host, and a deploy overwrites a live service.

**`docs/DEPLOY.md` is the source of truth for production vs laptop**:
topology, the two nginx layers and what each assumes, every setting that
differs, the deploy runbook, verification and rollback. Its facts were taken
from the live box, not remembered. Read it before running anything against
the server.

When you change a port, a make target, a URL, or add an API route, update
`docs/DEPLOYMENTS.md` and this file in the same commit.

`andespadelclub.com` is the real domain and belongs in docs, store metadata
and the landing page. It must **not** become a hard-coded fallback in
`padel.settings.prod`: that module still reads `PROD_DOMAIN` from
`runsecrets` and refuses to import without it, so a box with no secrets
fails closed instead of binding to a name someone else controls.

---

## 10. Known debt (do not pretend it is not there)

Ordered by cost of ignoring it. Paid down on 2026-09-29; what remains:

1. **Dart lint rules parked at `ignore`.** `always_use_package_imports` (116
   hits), `require_trailing_commas` (79) and `unawaited_futures` (6) are
   enabled but severity-overridden in `mobile/analysis_options.yaml`. Sweep
   `lib/` and `mobile/test/widget_test.dart`, then flip them to `info`.
2. **`ruff format` is not enforced** — a large set of files would reformat.
   Either adopt it in one commit or stop checking it.
3. **`apps/.bandit` is load-bearing.** bandit does not read `pyproject.toml`;
   it only discovers a `.bandit` INI inside the scanned trees. Keep exactly one
   under `apps/`+`padel/` or bandit errors with "Multiple .bandit files found".
   B105/B106/B107 (password-shaped-string heuristics) are globally skipped
   because they fire on every test fixture; a real secret scanner is the right
   tool for credential leaks.
4. **Django admin RBAC is coarser than the panel.** `RoleGatedAdmin` is
   all-or-nothing per role in a way the custom panel is not. Split it the same
   way if staff are ever pointed at `/admin/`.
5. **Firebase API keys are still in git history** (`AIza...` for Android and
   iOS, from commit `d26820e`). Untracking did not erase them. **Decision
   (2026-09-29): do not rotate** — accepted as-is. Note this is a deliberate
   acceptance, not an expiry: Google API keys do not self-expire the way a
   time-boxed GitHub PAT does, so the exposure is open-ended until revoked.
   Do not re-raise as a new finding; it is a known, owned risk.
6. **Production is live — treat it as live.** `app.andespadelclub.com` serves
   the API, admin panel and privacy page. `www.` is a different host that
   serves none of those. Never point anything at `www.` for API or privacy
   URLs. Ask before `make up-prod`; it writes to a running service.
7. **SRS (`docs/srs/`) still drifts** from the code (`/api/v1/`, password
   policy, partner-matching). Historical contract — do not treat as ground truth.
8. **`timezone.datetime` / `timezone.timedelta`** are gone from `apps/`, but
   they worked only because Django re-exports those stdlib names. Use
   `from datetime import datetime, timedelta`.

## 10b. Store release status (as of 2026-12-17)

### iOS — App Store

| | |
|---|---|
| App Store Connect app | **AndesPadel**, id `6806321664` |
| Bundle id | `com.andes.padel.padelApp` |
| Version / build | **1.1.0 / 15** (`mobile/pubspec.yaml` `1.1.0+15`) |
| Status | **1.1.0 / build 15 is `READY_FOR_SALE`** (submitted 2026-12-15, Apple approved it). 1.0 is `READY_FOR_SALE` too. Build numbers 1–12 and 14 were rejected/expired along the way (build 13 shipped as the first public release). |
| Android | `1.1.0+15` (`versionCode 15`) live on the landing page: `https://app.andespadelclub.com/padelapp.apk`. Prior build kept as `padelapp.apk.prev`. **No Play Store account yet** — the APK is only on the landing page. |
| Age rating | 4+ (only `userGeneratedContent` flagged) |
| Primary category | Sports (secondary: Health & Fitness) |
| Price | Free — no Paid Apps agreement, no banking/tax needed |
| Primary language | `en-US`; `es-MX` carries the Spanish listing |
| Release mode | Automatically after approval |

**The account is free.** Do not apply the Paid Apps agreement, banking or
W-8BEN — those exist so Apple can pay you for paid apps and IAP. Court
bookings are paid by bank transfer (receipt upload) or cash at the venue —
real-world services (a physical court at a physical venue), nothing charged
online and no in-app purchases. Say so plainly if a reviewer raises
Guideline 3.1.1.

**`es-EC` is not a valid App Store locale.** Apple has no per-country
Spanish. The three are `es-ES` (Spain), `es-MX` (Latin America — including
Ecuador), `es-US`. Use `es-MX`.

**`whatsNew` ("What's New in This Version") cannot be set via API before the
first release.** Apple locks it in `PREPARE_FOR_SUBMISSION`. Add it after
1.0 goes live. Not a submission blocker.

### Android — Google Play

| | |
|---|---|
| App id | `com.andes.padel.padel_app` (underscore — different from iOS) |
| Artifact | `mobile/build/app/outputs/bundle/release/app-release.aab` |
| Signing | release keystore, alias `upload` |
| Status | **Built and signed, not yet uploaded** |

Play Console needs three things before the rollout button enables:
1. **Data safety** form — answers in `store/google-play/data-safety.txt`
2. **Content rating** — Everyone (`store/google-play/content-rating-draft.txt`)
3. **AAB** in *Release → Production*

If the Play account is **personal** (not organization), Google requires a
closed test with ~12 testers for 14 days before production. Organization
accounts go straight to production.

### Screenshots

All captured by `mobile/integration_test/capture_store_test.dart` and
committed under `store/*/images/screenshots/`:

| Set | Size | Source |
|---|---|---|
| Apple iPhone 6.9" | 1320×2868 | iPhone 17 Pro Max sim |
| Apple iPhone 6.5" | 1242×2688 | downscaled from 6.9" |
| Apple iPad 13" | 2064×2752 | iPad Pro 13-inch (M5) sim |
| Play phone | 1320×2347 (9:16) | cropped from 6.9" |

Apple requires an iPad set because the app is universal
(`TARGETED_DEVICE_FAMILY = "1,2"`). If you ever drop iPad support, that
requirement disappears — but it needs a new build.

### Signing credentials — BACK THESE UP

| File | Where | Note |
|---|---|---|
| Android upload keystore | `mobile/android/upload-keystore.jks` | **gitignored** |
| Keystore passwords | `~/.android-upload-ks.pass`, `~/.android-upload-key.pass` | mode 600, outside repo |
| Gradle signing props | `mobile/android/key.properties` | **gitignored** |
| Apple Distribution cert | login keychain, team `29NGPXM563` | |
| Apple provisioning | fresh store profile, valid to 2027-10-04 | |
| ASC API key | `~/Downloads/AuthKey_*.p8` | Key ID + Issuer ID needed to sign a JWT |

A backup copy lives at `~/Desktop/AndesPadel-KEYSTORE-BACKUP-2026-10-03/`
— **move it off the machine.** Losing the keystore or its passwords ends the
Play listing permanently.

### Upload tooling

- **iOS binary:** `make ship-ios` → `mobile/tool/release_ipa.sh` → `xcrun altool`.
  Needs `ASC_USER` + an **app-specific password** (not the Apple ID password).
- **iOS metadata/screenshots/age-rating:** App Store Connect REST API, signed
  with an ES256 JWT from the `.p8`. Note JWT ES256 wants the **raw** `r||s`
  signature; `openssl dgst -sign` emits DER and must be converted.
- **Asset upload:** the returned `uploadOperations` URLs are **pre-signed S3**.
  Sending `Authorization` breaks the signature — use only the given headers.
- **Submit for Review:** the API refuses `CREATE` on
  `appStoreVersionSubmissions` (403 "Allowed operation is: DELETE") — **even
  for an Admin key**. Use the newer `reviewSubmissions` resource instead:
  `POST /v1/reviewSubmissions` (platform + app) → `POST /v1/reviewSubmissionItems`
  (relationship to the `appStoreVersion`) → `PATCH /v1/reviewSubmissions/{id}`
  with `{"attributes":{"submitted":true}}`. Used for builds 12 and 13 on
  2026-10-16.
- **Changing the build of a version that is `WAITING_FOR_REVIEW`** returns 409
  `ENTITY_ERROR.RELATIONSHIP.INVALID.INVALID_STATE`. You must withdraw the
  submission first, attach the new build, then resubmit. Withdrawing is
  **not** possible through the resource that created it — `reviewSubmissions`
  allows only `CREATE, GET_COLLECTION, GET_INSTANCE, UPDATE`, and `PATCH
  {"submitted":false}` is rejected ("submitted must be set to true if
  present"); deleting an item gives "Item was already submitted". The one call
  that does work is the **legacy** one:
  `DELETE /v1/appStoreVersionSubmissions/{versionId}` (204) — it flips the
  `reviewSubmission` to `CANCELING` and the version to `DEVELOPER_REJECTED`
  after ~30–60s, at which point the build can be swapped. Done twice on
  2026-10-16 (build 12 → 13).
- **Builds cannot be deleted.** `DELETE /v1/builds/{id}` → 403 ("Allowed
  operations are: GET_COLLECTION, GET_INSTANCE, UPDATE"). They simply expire
  (~90 days) and fall out of TestFlight on their own.
- **Android:** no upload tooling in this repo. Drag the AAB into Play Console,
  or use the Play Developer API with a service-account JSON.

---

## 11. Commit style

Conventional prefixes, lowercase, imperative: `feat:`, `fix:`, `chore:`,
`docs:`, `test:`. Body explains *why*, not a count of files touched.

Do:
```
fix: shadowing gettext in open-match join

`_, created = get_or_create(...)` rebound `_`, so the error responses
above it raised UnboundLocalError instead of returning 409.
```

Do not:
```
fix: 15 critical production bugs found by AI audit (comprehensive)
feat: fix iOS build
```

Message counts ("N bugs fixed", "N tests added") and the word "comprehensive"
in a subject line are noise. Say what changed and why it matters.
