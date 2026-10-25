import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:padel_app/core/api_client.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:padel_app/features/events/events_screen.dart';
import 'package:provider/provider.dart';

import 'helpers/fake_api.dart';

Widget buildEvents(FakeApi api) {
  return Provider<ApiClient>.value(
    value: api,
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
      ..tournaments = const [FakeTournament(id: 1)]
      ..tournamentCategories = const [
        FakeTournamentCategory(id: 1, name: 'Primera A'),
        FakeTournamentCategory(id: 2, name: 'Mixto'),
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

  testWidgets('category dropdown hidden and nothing sent when no categories',
      (tester) async {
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
}
