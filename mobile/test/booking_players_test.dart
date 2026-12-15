import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:padel_app/core/api_client.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:padel_app/core/models/club_config.dart';
import 'package:padel_app/features/booking/booking_wizard_screen.dart';
import 'package:padel_app/features/booking/widgets/when_step.dart';
import 'package:provider/provider.dart';

import 'helpers/fake_api.dart';

/// Drives [BookingWhenStep] in isolation with a stateful host, so chip taps
/// rebuild the step exactly like the wizard does.
class _WhenStepHost extends StatefulWidget {
  const _WhenStepHost({required this.onPlayersSelected});

  final ValueChanged<int> onPlayersSelected;

  @override
  State<_WhenStepHost> createState() => _WhenStepHostState();
}

class _WhenStepHostState extends State<_WhenStepHost> {
  int players = 1;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: BookingWhenStep(
        l10n: AppLocalizations.of(context),
        selectedDate: DateTime(2026, 12, 8),
        visibleMonth: DateTime(2026, 12),
        duration: 90,
        players: players,
        start: null,
        starts: const <Map<String, dynamic>>[],
        loadingStarts: false,
        totalCourts: 2,
        // The club-config values the FakeApi fixture publishes — always
        // passed in; the widgets carry no defaults on purpose.
        durations: const [90, 120],
        playerChoices: const [1, 2, 3, 4, 5, 6, 7, 8],
        morningUntilHour: 12,
        afternoonUntilHour: 18,
        onMonthChanged: (month) {},
        onDateSelected: (date) {},
        onDurationSelected: (minutes) {},
        onPlayersSelected: (picked) {
          setState(() => players = picked);
          widget.onPlayersSelected(picked);
        },
        onStartSelected: (start) {},
        onContinue: () {},
      ),
    );
  }
}

Widget buildWhenStep(ValueChanged<int> onPlayersSelected) {
  return MaterialApp(
    localizationsDelegates: AppLocalizations.localizationsDelegates,
    supportedLocales: AppLocalizations.supportedLocales,
    locale: const Locale('es'),
    home: _WhenStepHost(onPlayersSelected: onPlayersSelected),
  );
}

/// FakeApi keeps its documented surface; this decorator only supplies the
/// booking-flow fixtures (free starts, courts, slot availability) the wizard
/// needs to reach the quote and create calls. Everything else — including the
/// payload capture under test — is delegated to the [FakeApi] inside.
class _BookingFlowApi extends ApiClient {
  _BookingFlowApi(this.inner) : super(storage: inner.tokenStorage);

  final FakeApi inner;

  /// When true, the summary's preview (every call after the per-court quote)
  /// is served WITHOUT its `breakdown` — the contract violation the wizard
  /// must surface instead of rendering a price.
  bool omitBreakdownOnSecondPreview = false;

  int _previewCalls = 0;

  @override
  Future<dynamic> get(String path, {Map<String, dynamic>? query}) async {
    switch (path) {
      case '/bookings/available-starts/':
        return <String, Object?>{
          'starts': <Object?>[
            <String, Object?>{'start': '18:00', 'courts_free': 1},
            <String, Object?>{'start': '19:00', 'courts_free': 1},
          ],
        };
      case '/courts/':
        return <String, Object?>{
          'results': <Object?>[
            <String, Object?>{'id': 1, 'name': 'Cancha 1', 'status': 'active'},
          ],
        };
      case '/courts/1/availability/':
        return <Object?>[
          for (var hour = 6; hour <= 22; hour++) ...[
            <String, Object?>{
              'start': '${hour.toString().padLeft(2, '0')}:00:00',
              'status': 'available',
            },
            <String, Object?>{
              'start': '${hour.toString().padLeft(2, '0')}:30:00',
              'status': 'available',
            },
          ],
        ];
      default:
        return inner.get(path, query: query);
    }
  }

  @override
  Future<dynamic> post(String path, {Object? data}) {
    if (path == '/bookings/preview/') {
      _previewCalls += 1;
      if (omitBreakdownOnSecondPreview && _previewCalls > 1) {
        inner.previewBodies.add(
          data is Map
              ? data.map((k, v) => MapEntry<String, Object?>(k.toString(), v))
              : <String, Object?>{},
        );
        return Future.value(<String, Object?>{
          'price': '48.00',
          'per_person': '12.00',
          // NO `breakdown` — contract violation.
        });
      }
    }
    return inner.post(path, data: data);
  }

  @override
  Future<dynamic> put(String path, {Object? data}) =>
      inner.put(path, data: data);

  @override
  Future<dynamic> patch(String path, {Object? data}) =>
      inner.patch(path, data: data);

  @override
  Future<dynamic> delete(String path) => inner.delete(path);

  @override
  Future<void> logout(String refresh) => inner.logout(refresh);
}

void main() {
  // The booking steps render in one big ListView whose children are built
  // lazily — on the default 800×600 surface the chips never enter the tree.
  // A tall surface keeps every section built and hit-testable.
  void useTallSurface(WidgetTester tester) {
    tester.view.physicalSize = const Size(2400, 4800); // 800×1600 logical
    tester.view.devicePixelRatio = 3.0;
    addTearDown(tester.view.reset);
  }

  testWidgets('players picker shows chips 1-8 with default 1', (tester) async {
    useTallSurface(tester);
    await tester.pumpWidget(buildWhenStep((picked) {}));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // 2 duration chips + 8 players chips.
    expect(find.byType(ChoiceChip), findsNWidgets(10));
    expect(
      tester
          .widget<ChoiceChip>(find.widgetWithText(ChoiceChip, '1'))
          .selected,
      isTrue,
    );
    expect(
      tester
          .widget<ChoiceChip>(find.widgetWithText(ChoiceChip, '8'))
          .selected,
      isFalse,
    );
  });

  testWidgets('tapping a players chip updates the selection', (tester) async {
    useTallSurface(tester);
    final picked = <int>[];
    await tester.pumpWidget(buildWhenStep(picked.add));
    await tester.pumpAndSettle();

    final chip4 = find.widgetWithText(ChoiceChip, '4');
    await tester.ensureVisible(chip4);
    await tester.tap(chip4);
    await tester.pumpAndSettle();

    expect(picked, [4]);
    expect(
      tester.widget<ChoiceChip>(find.widgetWithText(ChoiceChip, '4')).selected,
      isTrue,
    );
    expect(
      tester.widget<ChoiceChip>(find.widgetWithText(ChoiceChip, '1')).selected,
      isFalse,
    );
  });

  testWidgets('preview and create payloads carry the chosen player count',
      (tester) async {
    useTallSurface(tester);
    final fake = FakeApi();
    final api = _BookingFlowApi(fake);

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>.value(value: api),
          ChangeNotifierProvider<ClubConfigStore>(
            create: (_) => ClubConfigStore(fake)..load(),
          ),
        ],
        child: MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: const Locale('es'),
          home: const BookingWizardScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // Default is 1 until the customer picks a count.
    expect(
      tester
          .widget<ChoiceChip>(find.widgetWithText(ChoiceChip, '1'))
          .selected,
      isTrue,
    );
    final chip4 = find.widgetWithText(ChoiceChip, '4');
    await tester.ensureVisible(chip4);
    await tester.tap(chip4);
    await tester.pumpAndSettle();

    // WHEN: pick 18:00 and go find a court.
    final slot = find.text('18:00');
    await tester.ensureVisible(slot);
    await tester.tap(slot);
    await tester.pumpAndSettle();
    final goCourts = find.text('Continuar');
    await tester.ensureVisible(goCourts);
    await tester.tap(goCourts);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // The per-court quotes already carry the chosen count.
    expect(fake.previewBodies, isNotEmpty);
    for (final body in fake.previewBodies) {
      expect(body['players'], 4);
      expect(body['court'], 1);
      expect(body['start_time'], '18:00');
      expect(body['duration_minutes'], 90);
    }

    // COURTS: pick the fixture court and continue to the summary.
    final court = find.text('Cancha 1');
    await tester.ensureVisible(court);
    await tester.tap(court);
    await tester.pumpAndSettle();
    final goSummary = find.text('Continuar');
    await tester.ensureVisible(goSummary);
    await tester.tap(goSummary);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // SUMMARY: players row, prominent total, per-person breakdown.
    expect(find.text('Jugadores').hitTestable(), findsOneWidget);
    expect(find.text('4').hitTestable(), findsOneWidget);
    expect(find.text(r'$48.00').hitTestable(), findsOneWidget);
    expect(find.text(r'$12.00 por persona').hitTestable(), findsOneWidget);

    // F8: confirm is gated on the cancellation-policy checkbox.
    final confirm = find.text(r'Confirmar · $48.00');
    await tester.ensureVisible(confirm);
    await tester.tap(confirm);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.text('Debes aceptar las políticas de cancelación'), findsOneWidget);
    expect(fake.bookingCreateBodies, isEmpty);

    final policy = find.byType(CheckboxListTile);
    await tester.ensureVisible(policy);
    await tester.tap(policy);
    await tester.pumpAndSettle();

    // Confirm creates the booking with the same player count.
    await tester.ensureVisible(confirm);
    await tester.tap(confirm);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    expect(fake.bookingCreateBodies, hasLength(1));
    expect(fake.bookingCreateBodies.single['players'], 4);
    expect(fake.bookingCreateBodies.single['court'], 1);
    expect(fake.bookingCreateBodies.single['duration_minutes'], 90);
    // F8/C7: policy acceptance and channel recorded in the payload.
    expect(fake.bookingCreateBodies.single['policy_accepted'], isTrue);
    expect(fake.bookingCreateBodies.single['channel'], 'app');
  });

  testWidgets('a preview without breakdown is a contract violation, not a price',
      (tester) async {
    useTallSurface(tester);
    final fake = FakeApi();
    final api = _BookingFlowApi(fake)..omitBreakdownOnSecondPreview = true;

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>.value(value: api),
          ChangeNotifierProvider<ClubConfigStore>(
            create: (_) => ClubConfigStore(fake)..load(),
          ),
        ],
        child: MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: const Locale('es'),
          home: const BookingWizardScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // WHEN: pick 18:00, then the fixture court → the summary.
    final slot = find.text('18:00');
    await tester.ensureVisible(slot);
    await tester.tap(slot);
    await tester.pumpAndSettle();
    final goCourts = find.text('Continuar');
    await tester.ensureVisible(goCourts);
    await tester.tap(goCourts);
    await tester.pumpAndSettle();

    final court = find.text('Cancha 1');
    await tester.ensureVisible(court);
    await tester.tap(court);
    await tester.pumpAndSettle();
    final goSummary = find.text('Continuar');
    await tester.ensureVisible(goSummary);
    await tester.tap(goSummary);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // THEN: the summary shows the explicit contract error and NO price —
    // never a total computed without the server's breakdown.
    expect(
      find.text(
        'El servidor no devolvió el detalle del precio — no se puede '
        'continuar. Contacta al administrador.',
      ),
      findsOneWidget,
    );
    expect(find.text(r'$48.00'), findsNothing);
    expect(find.text('Detalle del precio'), findsNothing);
    expect(fake.bookingCreateBodies, isEmpty);
  });
}
