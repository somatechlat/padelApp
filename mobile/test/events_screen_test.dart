import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:padel_app/core/api_client.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:padel_app/core/models/club_config.dart';
import 'package:padel_app/features/events/events_screen.dart';
import 'package:provider/provider.dart';

import 'helpers/fake_api.dart';

Widget buildEvents(FakeApi api) {
  return MultiProvider(
    providers: [
      Provider<ApiClient>.value(value: api),
      ChangeNotifierProvider<ClubConfigStore>(
        create: (_) => ClubConfigStore(api)..load(),
      ),
    ],
    child: const MaterialApp(
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      locale: Locale('es'),
      home: EventsScreen(),
    ),
  );
}

void main() {
  testWidgets('tournament signup shows category dropdown and sends category_id',
      (tester) async {
    final api = FakeApi()
      ..tournaments = const [
        FakeTournament(
          id: 1,
          categories: [
            FakeCategory(id: 1, name: 'Primera A'),
            FakeCategory(id: 2, name: 'Mixto'),
          ],
        ),
      ];

    await tester.pumpWidget(buildEvents(api));
    await tester.pump();
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    await tester.tap(find.text('Torneos'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Inscribirme'));
    await tester.pumpAndSettle();

    // Category dropdown shown when the admin list is non-empty.
    expect(find.text('Categoría'), findsOneWidget);

    // Confirming with no selection shows the friendly inline error, sends nothing.
    await tester.tap(find.text('Confirmar'));
    await tester.pump();
    expect(find.text('Selecciona una categoría'), findsOneWidget);
    expect(api.tournamentRegisterBodies, isEmpty);

    // The hint text sits under DropdownButton's IgnorePointer — tap the field.
    await tester.tap(find.byType(DropdownButtonFormField<int>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Mixto'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField), 'Lucia');
    await tester.tap(find.text('Confirmar'));
    await tester.pumpAndSettle();

    expect(api.tournamentRegisterBodies, hasLength(1));
    expect(api.tournamentRegisterBodies.single['category_id'], 2);
    expect(api.tournamentRegisterBodies.single['partner_name'], 'Lucia');
  });

  testWidgets('category selector hidden and nothing sent when the event has none',
      (tester) async {
    // Spec B2: the selector is hidden ONLY when the event has no categories
    // (`categories: []`) — this is the documented behavior, not a fallback.
    final api = FakeApi()..tournaments = const [FakeTournament(id: 1)];

    await tester.pumpWidget(buildEvents(api));
    await tester.pump();
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    await tester.tap(find.text('Torneos'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Inscribirme'));
    await tester.pumpAndSettle();

    expect(find.byType(DropdownButtonFormField<int>), findsNothing);

    await tester.enterText(find.byType(TextField), 'Lucia');
    await tester.tap(find.text('Confirmar'));
    await tester.pumpAndSettle();

    expect(api.tournamentRegisterBodies, hasLength(1));
    expect(
      api.tournamentRegisterBodies.single.containsKey('category_id'),
      isFalse,
    );
    expect(api.tournamentRegisterBodies.single['partner_name'], 'Lucia');
  });

  testWidgets('tournament payload without categories fails visibly (no form)',
      (tester) async {
    // Contract violation: the `categories` key is missing entirely. The app
    // must NOT guess, hide the selector or fall back — it fails visibly and
    // the signup form never opens.
    final api = FakeApi()
      ..tournaments = const [FakeTournament(id: 1, omitCategories: true)];

    await tester.pumpWidget(buildEvents(api));
    await tester.pump();
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    await tester.tap(find.text('Torneos'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Inscribirme'));
    await tester.pumpAndSettle();

    expect(
      find.text(
        'El servidor no devolvió los datos esperados — '
        'contacta al administrador.',
      ),
      findsOneWidget,
    );
    // The dialog never opened: no category selector, no confirm button.
    expect(find.byType(DropdownButtonFormField<int>), findsNothing);
    expect(find.text('Confirmar'), findsNothing);
    expect(api.tournamentRegisterBodies, isEmpty);
  });

  testWidgets('signup never calls the removed /tournament-categories/ mount',
      (tester) async {
    final api = FakeApi()
      ..tournaments = const [FakeTournament(id: 1)]
      ..categories = const [FakeCategory(id: 1, name: 'Primera A')];

    await tester.pumpWidget(buildEvents(api));
    await tester.pump();
    await tester.pumpAndSettle();

    await tester.tap(find.text('Torneos'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Inscribirme'));
    await tester.pumpAndSettle();

    expect(api.requestedPaths, isNot(contains('/tournament-categories/')));
  });
}
