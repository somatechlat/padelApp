import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/format.dart';
import '../../core/friendly_error.dart';
import '../../core/models/club_config.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import 'payment_method_screen.dart';
import 'widgets/booking_constants.dart';
import 'widgets/court_step.dart';
import 'widgets/when_step.dart';

/// Reservation wizard.
///
/// Flow (order matters — do not regress):
///   1. WHEN  — ONE screen: full calendar + duration + the free start times
///              the API reports for that day (the club's own schedule, never
///              a grid hardcoded here)
///   2. COURTS free for that date + time + duration
///   3. summary + confirm → payment (transfer / pay-at-venue)
///   4. done
class BookingWizardScreen extends StatefulWidget {
  const BookingWizardScreen({super.key});

  @override
  State<BookingWizardScreen> createState() => _BookingWizardScreenState();
}

class _BookingWizardScreenState extends State<BookingWizardScreen> {
  // 0 when · 1 courts · 2 summary · 3 done
  int _step = 0;
  List<dynamic>? _allCourts;
  List<Map<String, dynamic>> _courtsFree = [];
  Map<String, dynamic>? _court;
  DateTime _date = DateTime.now();
  DateTime _visibleMonth = DateTime.now();
  Duration? _start;

  /// Booking length in minutes — always a member of the admin's
  /// `booking_durations`; fixed up in `initState` before the first request.
  int _duration = 0;

  /// Players the booking is priced for (per-person rate × players × hours).
  int _players = 1;
  String? _price;

  /// Per-person share of [_price], straight from the preview response.
  String? _perPerson;
  String? _error;
  bool _submitting = false;

  /// F8: the booking is not sendable until the cancellation policy is
  /// accepted; the acceptance is recorded in the create payload.
  bool _policyAccepted = false;
  String? _policyError;

  /// I10: `preview.breakdown` — the server's per-segment price detail: a
  /// list of `{segment_start, segment_end, rate, band_name}` rows.
  List<Map<String, dynamic>>? _breakdown;

  // The booking is committed before payment UI, so a user who backs out of
  // PaymentMethodScreen and taps Confirm again must resume THIS booking —
  // not POST /bookings/ a second time and double-book the slot.
  int? _bookingId;
  bool _loadingCourts = false;
  bool _loadingStarts = false;
  List<Map<String, dynamic>> _starts = [];

  /// Courts a customer may book. `/courts/` also carries archived and
  /// maintenance rows — those must never reach the picker, and no status
  /// or "available" badge is ever shown on the ones that do.
  List<Map<String, dynamic>> get _bookableCourtsList => [
        for (final raw in _allCourts ?? <dynamic>[])
          if (raw is Map && raw['status'] == 'active')
            Map<String, dynamic>.from(raw),
      ];

  /// The same list as a count: the denominator of the slot availability meter.
  int get _bookableCourts => _bookableCourtsList.length;

  /// The initial duration comes from the admin's booking_durations — a
  /// hardcoded default could name a duration the club does not sell. The
  /// config may still be loading in `initState`, so the first request is
  /// deferred to `didChangeDependencies` and never carries a made-up value.
  bool _startsLoaded = false;

  @override
  void initState() {
    super.initState();
    _date = DateTime.now();
    _visibleMonth = DateTime(DateTime.now().year, DateTime.now().month);
    _loadAllCourts();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_startsLoaded) return;
    final cfg = context.read<ClubConfigStore>().config;
    if (cfg == null || cfg.bookingDurations.isEmpty) return;
    _startsLoaded = true;
    _duration = cfg.bookingDurations.first;
    _loadAvailableStarts();
  }

  String _fmtDate(DateTime d) => DateFormat('yyyy-MM-dd').format(d);

  /// Real free starts from occupancy (TimeSlot), not a hardcoded grid.
  Future<void> _loadAvailableStarts() async {
    setState(() {
      _loadingStarts = true;
      _starts = [];
      _start = null;
    });
    try {
      final data = await context.read<ApiClient>().get(
        '/bookings/available-starts/',
        query: {
          'date': _fmtDate(_date),
          'duration_minutes': '$_duration',
        },
      );
      if (!mounted) return;
      final raw = (data as Map)['starts'] as List<dynamic>? ?? [];
      setState(() {
        _starts = raw.map((e) => Map<String, dynamic>.from(e as Map)).toList();
        _loadingStarts = false;
      });
    } catch (e) {
      // A failed availability load is never swallowed: the wizard shows the
      // friendly error instead of pretending there are no free slots.
      if (!mounted) return;
      final l10n = AppLocalizations.of(context);
      setState(() {
        _loadingStarts = false;
        _starts = [];
        _error = friendlyErrorMessage(e, l10n);
      });
    }
  }

  Future<void> _loadAllCourts() async {
    try {
      final data = await context.read<ApiClient>().get('/courts/');
      final list = data is Map ? data['results'] : data;
      if (!mounted) return;
      setState(() => _allCourts = list as List<dynamic>? ?? []);
    } catch (e) {
      // Never swallow: the court list is the source of truth for this step,
      // so a failed load surfaces as a friendly error.
      if (!mounted) return;
      final l10n = AppLocalizations.of(context);
      setState(() => _error = friendlyErrorMessage(e, l10n));
    }
  }

  /// The server's per-segment breakdown: a non-empty list of rows carrying
  /// `segment_start`, `segment_end`, `rate` and `band_name`. Anything else is
  /// a contract violation — the app never invents a price detail.
  static List<Map<String, dynamic>> _parseBreakdown(Object? raw) {
    if (raw is! List || raw.isEmpty) {
      throw const ContractViolation('breakdown is not a non-empty segment list');
    }
    final rows = <Map<String, dynamic>>[];
    for (final entry in raw) {
      if (entry is! Map ||
          entry['segment_start'] is! String ||
          entry['segment_end'] is! String ||
          entry['rate'] == null ||
          entry['band_name'] is! String) {
        throw const ContractViolation('breakdown segment malformed');
      }
      rows.add(Map<String, dynamic>.from(entry));
    }
    return rows;
  }

  /// The server's quote for one court. The contract requires BOTH `price`
  /// and its `breakdown` — a price without a breakdown is a violation and is
  /// never rendered (rule: no client-side or unbroken-down prices).
  static String _quoteFrom(Object? preview) {
    final price = preview is Map ? preview['price'] : null;
    if (price == null) {
      throw const ContractViolation('preview without price');
    }
    _parseBreakdown(preview is Map ? preview['breakdown'] : null);
    return '$price';
  }

  /// ONLY courts free for the full duration at the chosen start.
  Future<void> _loadCourtsForSlot() async {
    final start = _start;
    if (start == null) return;
    setState(() {
      _loadingCourts = true;
      _error = null;
      _court = null;
      _price = null;
      _perPerson = null;
      _courtsFree = [];
    });
    try {
      // Resolve the client once, before the first `await`: reading `context`
      // after an async gap is the race `use_build_context_synchronously`
      // guards against (the widget can be disposed while slots load).
      final api = context.read<ApiClient>();
      final l10n = AppLocalizations.of(context);
      // I1: the grid granularity is the club's `slot_minutes`, not a literal.
      // A missing config is a blocking error, never a hardcoded grid size.
      final config = context.read<ClubConfigStore>().config;
      if (config == null) throw const ClubConfigError();
      final slotMinutes = config.slotMinutes;
      if (_allCourts == null) await _loadAllCourts();
      // Only bookable courts are candidates; a court that is archived, in
      // maintenance or otherwise not free for the whole duration simply does
      // not appear in the next step.
      final courts = _bookableCourtsList;
      final needed = (_duration / slotMinutes).ceil();
      // A court that cannot be verified or quoted is not offered — and the
      // reason is surfaced instead of silently vanishing from the list.
      Object? courtError;
      final results = await Future.wait(courts.map((raw) async {
        final c = Map<String, dynamic>.from(raw as Map);
        try {
          final data = await api.get(
            '/courts/${c['id']}/availability/',
            query: {'date': _fmtDate(_date)},
          );
          final slots = (data as List<dynamic>? ?? []);
          final freeStarts = <String>{
            for (final s in slots)
              if ((s as Map)['status'] == 'available') '${s['start']}',
          };
          // Need `needed` consecutive slot-sized pieces from the chosen start.
          var ok = true;
          for (var i = 0; i < needed; i++) {
            final t = DateTime(2000, 1, 1)
                .add(start + Duration(minutes: slotMinutes * i));
            final hh = t.hour.toString().padLeft(2, '0');
            final mm = t.minute.toString().padLeft(2, '0');
            if (!freeStarts.contains('$hh:$mm:00') &&
                !freeStarts.contains('$hh:$mm')) {
              ok = false;
              break;
            }
          }
          // A court with no slot rows at all is closed / not bookable that day.
          if (slots.isEmpty) ok = false;
          if (!ok) return null;
          // Quote the price for THIS court at THIS start time. The club prices
          // by franja horaria, so a court's static `price_base` is not the
          // amount the customer would actually pay — only the server knows.
          final preview = await api.post(
            '/bookings/preview/',
            data: {
              'court': c['id'],
              'date': _fmtDate(_date),
              'start_time': fmtBookTime(start),
              'duration_minutes': _duration,
              'players': _players,
            },
          );
          return <String, dynamic>{'court': c, 'price': _quoteFrom(preview)};
        } catch (e) {
          courtError ??= e;
          return null;
        }
      }));
      if (!mounted) return;
      setState(() {
        _courtsFree = results.whereType<Map<String, dynamic>>().toList();
        _loadingCourts = false;
        if (courtError != null) {
          _error = friendlyErrorMessage(courtError!, l10n);
        }
      });
    } catch (e) {
      if (!mounted) return;
      final l10n = AppLocalizations.of(context);
      setState(() {
        _loadingCourts = false;
        _error = friendlyErrorMessage(e, l10n);
      });
    }
  }

  Future<void> _previewPrice() async {
    final court = _court;
    final start = _start;
    if (court == null || start == null) return;
    try {
      final data =
          await context.read<ApiClient>().post('/bookings/preview/', data: {
        'court': court['id'],
        'date': _fmtDate(_date),
        'start_time': fmtBookTime(start),
        'duration_minutes': _duration,
        'players': _players,
      });
      if (!mounted) return;
      // Contract: the preview must carry BOTH `price` and `breakdown`. A
      // response without the breakdown is a violation — no price is rendered
      // (rule: never a price computed client-side or without the breakdown).
      final price = _quoteFrom(data);
      final breakdown = _parseBreakdown(data['breakdown']);
      final perPerson = data['per_person'];
      setState(() {
        _price = price;
        // The per-person share is server data too — never divided here.
        _perPerson = perPerson == null ? null : '$perPerson';
        // I10: the price detail comes from the API's `breakdown` (bands,
        // rate, players, hours, total).
        _breakdown = breakdown;
        _error = null;
      });
    } catch (e) {
      if (!mounted) return;
      final l10n = AppLocalizations.of(context);
      setState(() {
        _price = null;
        _perPerson = null;
        _breakdown = null;
        _error = e is ContractViolation
            ? l10n.priceContractError
            : friendlyErrorMessage(e, l10n);
      });
    }
  }

  Future<void> _submitBooking() async {
    final l10n = AppLocalizations.of(context);
    final court = _court;
    final start = _start;
    if (court == null || start == null) {
      setState(() => _error = l10n.selectSlot);
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(l10n.selectSlot)));
      return;
    }
    // F8: never POST without recorded policy acceptance.
    if (!_policyAccepted) {
      setState(() => _policyError = l10n.acceptPoliciesRequired);
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
      _policyError = null;
    });
    final api = context.read<ApiClient>();
    try {
      // Resume a booking the user already created and confirmed, if any.
      int bookingId = _bookingId ?? 0;
      dynamic priceRaw;
      if (bookingId == 0) {
        final booking = await api.post('/bookings/', data: {
          'court': court['id'],
          'date': _fmtDate(_date),
          'start_time': fmtBookTime(start),
          'duration_minutes': _duration,
          'players': _players,
          // C7: bookings created here come from the app channel.
          'channel': 'app',
          // F8: cancellation-policy acceptance is recorded server-side.
          'policy_accepted': true,
        });
        bookingId = booking['id'] as int;
        priceRaw = booking['price'];
        await api.post('/bookings/$bookingId/confirm/');
      } else {
        priceRaw = _price;
      }
      // Never fall back to 0: a zero-amount payment is a free booking. The
      // server price is authoritative; a create response without a valid
      // price is a contract violation, surfaced — never guessed.
      final amount = double.tryParse('${priceRaw ?? ''}');
      if (amount == null || amount <= 0) {
        if (mounted) {
          setState(() {
            _submitting = false;
            _error = l10n.priceContractError;
          });
        }
        return;
      }
      if (mounted) {
        setState(() {
          _submitting = false;
          _bookingId = bookingId;
        });
        final paymentResult = await Navigator.of(context).push(
          MaterialPageRoute(
            builder: (_) => PaymentMethodScreen(
              bookingId: bookingId,
              amount: amount,
            ),
          ),
        );
        if (mounted) {
          setState(() => _step = paymentResult == true ? 3 : 2);
        }
      }
    } on DioException catch (e) {
      if (mounted) {
        final data = e.response?.data;
        final detail = data is Map ? data['detail'] : null;
        final isNetwork = e.type == DioExceptionType.connectionTimeout ||
            e.type == DioExceptionType.sendTimeout ||
            e.type == DioExceptionType.receiveTimeout ||
            e.type == DioExceptionType.connectionError;
        setState(() {
          _submitting = false;
          if (isNetwork) {
            _error = friendlyErrorMessage(e, l10n);
          } else if (detail is String &&
              detail.isNotEmpty &&
              detail.length < 180 &&
              !detail.contains('Exception')) {
            _error = detail;
          } else {
            // Rejections surface through the friendly mapper — never a
            // swallowed error or a misleading canned message.
            _error = friendlyErrorMessage(e, l10n);
          }
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _submitting = false;
          _error = friendlyErrorMessage(e, l10n);
        });
      }
    }
  }

  void _onMonthChanged(DateTime month) {
    setState(() => _visibleMonth = month);
  }

  /// Any selection change invalidates the quote AND the created booking.
  /// Resuming `_bookingId` after changing date/time/court/players would book
  /// one slot while charging another — every change forces a fresh
  /// `POST /bookings/` (and a fresh quote) for the new selection.
  void _invalidateQuote() {
    _bookingId = null;
    _price = null;
    _perPerson = null;
    _breakdown = null;
  }

  void _onDateSelected(DateTime d) {
    setState(() {
      _date = d;
      _start = null;
      _court = null;
      _invalidateQuote();
    });
    _loadAvailableStarts();
  }

  void _onDurationSelected(int d) {
    setState(() {
      _duration = d;
      _start = null;
      _court = null;
      _invalidateQuote();
    });
    _loadAvailableStarts();
  }

  void _onPlayersSelected(int p) {
    // Mirror _onDurationSelected: a quote is only valid for the player count
    // it was taken with, so the stale total must never survive the change.
    setState(() {
      _players = p;
      _invalidateQuote();
    });
    // Re-quote straight away when a court is already on the table; otherwise
    // the next step's quote calls pick the new count up on their own.
    _previewPrice();
  }

  void _onStartSelected(Duration? d) {
    setState(() {
      _start = d;
      _court = null;
      _invalidateQuote();
      _error = null;
    });
  }

  void _onCourtSelected(Map<String, dynamic> c) {
    setState(() {
      _court = c;
      _invalidateQuote();
      _error = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    const steps = 4;
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.bookCourt),
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(4),
          child: LinearProgressIndicator(value: (_step + 1) / steps),
        ),
      ),
      body: _buildBody(l10n),
    );
  }

  Widget _buildBody(AppLocalizations l10n) {
    // I1–I3, I9: the wizard's business values come from the club config.
    // Without a successfully loaded config the wizard must NOT proceed —
    // it shows the blocking error instead of hardcoded values.
    final cfg = context.watch<ClubConfigStore>().config;
    if (cfg == null) {
      return ErrorState(
        message: l10n.clubConfigError,
        onRetry: () => context.read<ClubConfigStore>().load(),
      );
    }
    switch (_step) {
      case 0:
        return BookingWhenStep(
          l10n: l10n,
          selectedDate: _date,
          visibleMonth: _visibleMonth,
          duration: _duration,
          players: _players,
          start: _start,
          starts: _starts,
          loadingStarts: _loadingStarts,
          totalCourts: _bookableCourts,
          durations: cfg.bookingDurations,
          playerChoices: cfg.playerChoices,
          morningUntilHour: cfg.morningUntilHour,
          afternoonUntilHour: cfg.afternoonUntilHour,
          onMonthChanged: _onMonthChanged,
          onDateSelected: _onDateSelected,
          onDurationSelected: _onDurationSelected,
          onPlayersSelected: _onPlayersSelected,
          onStartSelected: _onStartSelected,
          onContinue: () {
            setState(() => _step = 1);
            _loadCourtsForSlot();
          },
        );
      case 1:
        return BookingCourtStep(
          l10n: l10n,
          date: _date,
          start: _start,
          duration: _duration,
          courtsFree: _courtsFree,
          selectedCourt: _court,
          loadingCourts: _loadingCourts,
          error: _error,
          onCourtSelected: _onCourtSelected,
          onBack: () {
            setState(() {
              _step = 0;
              _error = null;
            });
          },
          onContinue: () {
            setState(() => _step = 2);
            _previewPrice();
          },
        );
      case 2:
        return _buildSummaryStep(l10n, cfg);
      default:
        return _buildDoneStep(l10n);
    }
  }

  Widget _errorBox() {
    if (_error == null) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.sm),
      child: Text(
        _error!,
        style: TextStyle(color: Theme.of(context).colorScheme.error),
      ),
    );
  }

  // ── Step 2: SUMMARY + CONFIRM ──────────────────────────────────────────
  Widget _buildSummaryStep(AppLocalizations l10n, ClubConfig cfg) {
    final court = _court!;
    final theme = Theme.of(context);
    // The per-person share is server data (`per_person`); when the server did
    // not send it, the line is simply absent — it is never divided here.
    final perPerson = _perPerson;
    return ListView(
      padding: const EdgeInsets.all(AppSpacing.md),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.md),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${court['name']}',
                    style: theme.textTheme.titleLarge
                        ?.copyWith(fontSize: BookDim.sectionTitleSize + 4),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis),
                const SizedBox(height: AppSpacing.sm),
                _row(l10n.labelDate,
                    DateFormat('EEEE, d MMM', l10n.localeName).format(_date)),
                if (_start != null) _row(l10n.labelHour, fmtBookTime(_start!)),
                _row(l10n.duration, '$_duration ${l10n.durationMin}'),
                _row(l10n.players, '$_players'),
                const Divider(height: AppSpacing.lg),
                Row(
                  children: [
                    Text(l10n.total,
                        style: theme.textTheme.titleMedium
                            ?.copyWith(fontSize: BookDim.sectionTitleSize)),
                    const Spacer(),
                    Text(
                      _price == null
                          ? l10n.loading
                          : formatMoney(_price, cfg.currencySymbol),
                      style: theme.textTheme.titleLarge?.copyWith(
                        fontSize: 24,
                        color: theme.colorScheme.primary,
                      ),
                    ),
                  ],
                ),
                // The total above is what the booker pays — it stays the big
                // number. The per-person share is context, nothing more.
                if (perPerson != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Align(
                      alignment: Alignment.centerRight,
                      child: Text(
                        '${formatMoney(perPerson, cfg.currencySymbol)} ${l10n.perPerson}',
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurface
                              .withValues(alpha: 0.7),
                        ),
                      ),
                    ),
                  ),
                // I10: the API's own price detail (bands / rate / players /
                // hours) — shown verbatim. The preview contract guarantees
                // it exists (see _quoteFrom), so it is always rendered.
                if (_breakdown case final breakdown?)
                  Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.sm),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          l10n.priceBreakdown,
                          style: theme.textTheme.bodySmall?.copyWith(
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                        const SizedBox(height: 4),
                        // C13: one compact row per band — consecutive 30-min
                        // segments of the same band are grouped (06:00–08:30)
                        // so the detail stays short. Small type, and the text
                        // WRAPS instead of being cut (no ellipsis): the
                        // breakdown must stay readable inside the field.
                        for (final seg in _mergeBreakdown(breakdown))
                          _segmentRow(
                            seg.start.isEmpty ? seg.band : '${seg.start}–${seg.end}',
                            seg.start.isEmpty
                                ? formatMoney(seg.rate, cfg.currencySymbol)
                                : '${seg.band} · '
                                    '${formatMoney(seg.rate, cfg.currencySymbol)}',
                          ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ),
        // F8: the cancellation policy must be accepted before confirming.
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          value: _policyAccepted,
          onChanged: (v) => setState(() => _policyAccepted = v ?? false),
          title: Text(l10n.acceptPolicies),
          subtitle: Text(
            l10n.cancellationPolicies,
            style: theme.textTheme.bodySmall,
          ),
        ),
        if (_policyError != null)
          Padding(
            padding: const EdgeInsets.only(left: AppSpacing.md),
            child: Text(
              _policyError!,
              style: TextStyle(
                  color: theme.colorScheme.error,
                  fontSize: BookDim.bodySize),
            ),
          ),
        const SizedBox(height: AppSpacing.xs),
        _errorBox(),
        Row(
          children: [
            TextButton(
              onPressed: _submitting
                  ? null
                  : () => setState(() {
                        _step = 1;
                        _error = null;
                      }),
              child: Text(l10n.back,
                  style: const TextStyle(fontSize: BookDim.buttonLabelSize)),
            ),
            const Spacer(),
            FilledButton(
              onPressed: (_submitting || _price == null) ? null : _submitBooking,
              child: _submitting
                  ? const SizedBox(
                      height: BookDim.progressSize,
                      width: BookDim.progressSize,
                      child: CircularProgressIndicator(
                          strokeWidth: BookDim.progressStroke),
                    )
                  : Text(
                      _price == null
                          ? l10n.loading
                          : '${l10n.confirm} · ${formatMoney(_price, cfg.currencySymbol)}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: BookDim.buttonLabelSize),
                    ),
            ),
          ],
        ),
      ],
    );
  }

  /// C13: group consecutive server segments sharing band + rate into one
  /// display row ("06:00–08:30"), so the breakdown is short and readable.
  /// Pure presentation — the prices themselves still come verbatim from the
  /// API rows; nothing is recomputed here.
  List<({String start, String end, String band, dynamic rate})> _mergeBreakdown(
      List<Map<String, dynamic>> rows) {
    final out = <({String start, String end, String band, dynamic rate})>[];
    for (final seg in rows) {
      final start = '${seg['segment_start']}';
      final end = '${seg['segment_end']}';
      final band = '${seg['band_name']}';
      final rate = seg['rate'];
      if (out.isNotEmpty) {
        final last = out.last;
        if (last.end == start && last.band == band && last.rate == rate) {
          out[out.length - 1] =
              (start: last.start, end: end, band: band, rate: rate);
          continue;
        }
      }
      out.add((start: start, end: end, band: band, rate: rate));
    }
    return out;
  }

  /// C13: compact breakdown row — smaller type (12) and the text WRAPS onto a
  /// second line when it needs to; the detail is NEVER cut with an ellipsis.
  Widget _segmentRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Flexible(
            child: Text(
              label,
              style: const TextStyle(fontSize: 12, height: 1.3),
              softWrap: true,
            ),
          ),
          const SizedBox(width: AppSpacing.xs),
          Flexible(
            child: Text(
              value,
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                height: 1.3,
              ),
              textAlign: TextAlign.end,
              softWrap: true,
            ),
          ),
        ],
      ),
    );
  }

  Widget _row(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          Flexible(
            child: Text(
              label,
              style: const TextStyle(fontSize: BookDim.bodySize),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ),
          const SizedBox(width: AppSpacing.xs),
          Flexible(
            child: Text(
              value,
              style: const TextStyle(
                  fontSize: BookDim.bodySize, fontWeight: FontWeight.w600),
              textAlign: TextAlign.end,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
    );
  }

  // ── Step 3: DONE ───────────────────────────────────────────────────────
  Widget _buildDoneStep(AppLocalizations l10n) {
    final theme = Theme.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.check_circle_outlined,
              color: theme.colorScheme.primary,
              size: 80,
            ),
            const SizedBox(height: AppSpacing.md),
            Text(
              l10n.paymentSuccess,
              style: theme.textTheme.titleLarge?.copyWith(fontSize: 24),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: AppSpacing.sm),
            Text(l10n.paymentPending,
                style: const TextStyle(fontSize: BookDim.bodySize),
                textAlign: TextAlign.center),
            const SizedBox(height: AppSpacing.lg),
            FilledButton(
              onPressed: () {
                Navigator.of(context).popUntil((route) => route.isFirst);
              },
              child: Text(l10n.bookings,
                  style: const TextStyle(fontSize: BookDim.buttonLabelSize)),
            ),
          ],
        ),
      ),
    );
  }
}
