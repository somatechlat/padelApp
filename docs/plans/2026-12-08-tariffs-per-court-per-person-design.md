# Tariffs per court, per day, per hour band — per person — editable in Admin → Tarifas

Date: 2026-12-08. Status: approved, implementing.

## Problem

Andes Padel prices by **time band** (see the club's "Horarios y Costos" poster:
Lun–Vie 06:00–08:30 $6 · 09:00–16:30 $5 · 17:00–22:30 $8; Fin de semana
17:00–22:30 $6) and the price is **per person** ("costo del paquete por
persona"). Today the system prices per **court** per hour, rules can only
target a court *type* (not a specific court), and the price-rule editor lives
inside Ajustes where the operator cannot work with per-court bands.

## Decisions (operator-confirmed)

1. Price = **per person/hour × players × hours**, charged in full to the one
   person who makes the reservation. Other players settle with the booker or
   transfer to the club directly — the app never tracks that.
2. The booking wizard's player count **starts at 1**; the booker adds players
   (range 1–8, matching the existing `chk_booking_players_range`).
3. Tariff hierarchy: **court base tariff → band override**. A band is
   *(court + day selection + time window) → $/person/hour*. Uncovered times
   fall back to the court's base. A booking is priced by the band its **start
   time** falls in.
4. The price-rule editor **moves from Ajustes to a dedicated "Tarifas" screen**
   (owner-only, like Ajustes), organized per court.
5. **Published app compatibility.** The live app (build 13) sends no `players`.
   A missing `players` is priced as **4 shares** (whole-court equivalent), so
   entering per-person rates as *(old court rate ÷ 4)* keeps the published app
   quoting identical totals. The new wizard always sends the count explicitly.

## Data model

- `apps/pricing/models.py`: `PriceRule.court` FK (nullable; NULL = all
  courts, still filterable by `court_type`). `price` verbose name becomes
  "precio por persona/hora". One migration; existing rows stay valid.
- `apps/bookings/models.py`: unchanged — `players` (1–8) already exists.

## Pricing engine (`apps/pricing/services.py`)

`TariffService.compute(court, day, duration_minutes, start_time, players=1)`:

- matches active rules for the venue where `court` is the rule's court or
  NULL, day matches (explicit day beats weekday/weekend scope), and the
  booking start time lies in `[start_time, end_time)` (no window = any hour);
- precedence: `priority` desc, then court-specific over court-wide;
- returns `per_person_rate × players × hours`, quantized to 0.01;
- multiplier rules keep meaning "× the court's base" (now per-person base).

## Booking API (`apps/bookings/`)

- `preview` accepts optional `players` (absent → 4) and returns
  `{"price": <total>, "per_person": <total/players>}`.
- `create` accepts optional `players` (absent → 4) and stores it.
- `BookingService.preview/hold` thread `players` into `TariffService.compute`.

## Admin → Tarifas (`apps/adminpanel/`)

- New `views/tariffs.py` + `templates/adminpanel/tariffs.html`, routed at
  `/adminpanel/tariffs/`, nav tab after Canchas. The price-rule CRUD moves
  here from `views/settings.py` (Ajustes keeps bank details, policies and
  feriados), extended with a **court selector** and an **active toggle**.
- Bands are any hour range or single hour, any day selection. Server-side
  validation: HH:MM, start < end, exactly one of price/multiplier, and no
  overlapping window within the same court + same day selection.
- `FinanceRequiredMixin` (dueno/superadmin) — pricing is owner-only.
- Counter bookings (Ajustes del Calendario `_action_create_booking`) gain a
  players field, default 1.

## Mobile (`mobile/`)

- `features/booking/widgets/when_step.dart`: "Jugadores" ChoiceChip row
  (1–8, default 1) beside the duration row; changing it resets the quote.
- `features/booking/booking_wizard_screen.dart`: `players` in both preview
  payloads and the create payload; summary shows a Jugadores row and a
  "por persona" breakdown under the total.
- `features/bookings/bookings_screen.dart`: "N jugadores" in the subtitle.
- i18n: new keys in **both** `app_es.arb` and `app_en.arb`, then
  `flutter gen-l10n`. The existing `players` key is finally used.
- `test/helpers/fake_api.dart`: explicit booking preview/create fakes with
  call-log lists; hermetic wizard tests for the picker and payloads.

## Tests

- `apps/pricing/tests.py`: poster acceptance fixture (bands + fallback +
  `4 × $8 × 1.5h = $48`), court-specific beats generic, single-hour band.
- `apps/bookings/tests*.py`: preview/create with players; legacy absence = 4.
- `apps/adminpanel/tests.py`: Tarifs CRUD, RBAC, overlap rejection, audit.
- e2e: the price-rule assertions move from `test_settings.py` to a new
  `test_tariffs.py`.

## Rollout

1. Backend + admin deploy first: the published app honors new bands with no
   update (it always quotes from `/bookings/preview/`).
2. Operator enters per-person rates (old rate ÷ 4 for unchanged totals).
3. Mobile update ships later as a normal store release; old versions keep
   working through the missing-`players` → 4 fallback.

`mirror_content` verified: PK-preserving and copies `courts.Court` before
`pricing.PriceRule`, so the new FK mirrors without special handling.
