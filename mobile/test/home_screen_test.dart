import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:padel_app/core/api_client.dart';
import 'package:padel_app/core/locale_controller.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:padel_app/core/models/club_config.dart';
import 'package:padel_app/features/auth/auth_state.dart';
import 'package:padel_app/features/home/home_screen.dart';
import 'package:provider/provider.dart';

import 'helpers/fake_api.dart';
import 'helpers/test_storage.dart';

Widget buildHome(FakeApi api) {
  final storage = newTokenStorage();
  return MultiProvider(
    providers: [
      Provider<ApiClient>.value(value: api),
      ChangeNotifierProvider<AuthState>(
        create: (_) => AuthState(api: api, storage: storage),
      ),
      ChangeNotifierProvider<LocaleController>(
        create: (_) => LocaleController(storage: storage),
      ),
      ChangeNotifierProvider<ClubConfigStore>(
        create: (_) => ClubConfigStore(api)..load(),
      ),
    ],
    child: const MaterialApp(
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      locale: Locale('es'),
      home: HomeScreen(),
    ),
  );
}

void main() {
  testWidgets('home renders hero, feed slider and reserve CTA', (tester) async {
    final api = FakeApi()
      ..club = const FakeClub.empty()
      ..banners = const <FakeBanner>[]
      ..feed = const <FakeFeedItem>[];

    await tester.pumpWidget(buildHome(api));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    // Hero + reserve CTA always present (G1: one tappable CTA).
    expect(find.textContaining('RESERVA'), findsWidgets);
    // Unified feed section title always present, with the empty-state copy.
    expect(find.text('Eventos y noticias'), findsWidgets);
    expect(
      find.text('Próximamente nuevas quedadas y eventos.'),
      findsOneWidget,
    );
    // Empty banners + empty feed → carousel hidden (no PageView).
    expect(find.byType(PageView), findsNothing);
  });

  testWidgets('home shows feed card with spots left and sold-out badge',
      (tester) async {
    final api = FakeApi()
      ..club = const FakeClub.empty()
      ..feed = const [
        FakeFeedItem(
          id: 7,
          title: 'Quedada de los jueves',
          spotsLeft: 3,
          capacity: 16,
        ),
        FakeFeedItem(
          id: 8,
          title: 'Torneo lleno',
          kind: 'tournament',
          soldOut: true,
          spotsLeft: 0,
          capacity: 16,
        ),
      ];

    await tester.pumpWidget(buildHome(api));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.text('Quedada de los jueves'), findsOneWidget);
    // B5: spots left rendered.
    expect(find.text('3 cupos restantes'), findsOneWidget);
    // B6: SOLD OUT badge on the full item — slide the carousel to it.
    await tester.drag(find.byType(PageView), const Offset(-420, 0));
    await tester.pumpAndSettle();
    expect(find.text('AGOTADO'), findsOneWidget);
  });

  testWidgets('home shows feed error state when /feed/ fails (no fallback)',
      (tester) async {
    final api = FakeApi()
      ..club = const FakeClub.empty()
      ..feedMissing = true
      ..events = const <FakeEvent>[
        FakeEvent(id: 7, titleEs: 'Quedada de los jueves'),
      ];

    await tester.pumpWidget(buildHome(api));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    // Explicit error state with retry — NOT the old `/events/` source: a
    // missing feed endpoint fails loudly instead of degrading silently.
    expect(
      find.text('No se pudieron cargar los eventos y noticias.'),
      findsOneWidget,
    );
    expect(find.text('Reintentar'), findsOneWidget);
    expect(find.text('Quedada de los jueves'), findsNothing);
    expect(api.requestedPaths, isNot(contains('/events/')));
  });

  testWidgets('home shows the same feed error state for a wrong-shape /feed/',
      (tester) async {
    final api = FakeApi()
      ..club = const FakeClub.empty()
      ..feedMalformed = true;

    await tester.pumpWidget(buildHome(api));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(
      find.text('No se pudieron cargar los eventos y noticias.'),
      findsOneWidget,
    );
  });

  testWidgets('home shows club contact card from fake /club/', (tester) async {
    final api = FakeApi()
      ..club = const FakeClub(
        name: 'Andes Padel',
        address: 'Rodriguez Labandera y Ernesto Alban, Ambato',
        phone: '0992676842',
        email: 'andespadelclub@gmail.com',
        whatsappNumber: '593992676842',
        instagramUrl: 'https://instagram.com/andespadelec',
      );

    await tester.pumpWidget(buildHome(api));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);

    // Club card sits below the fold on a phone-sized surface.
    await tester.scrollUntilVisible(
      find.text('Andes Padel'),
      240,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();

    // Real success signals: the fake club payload reached the UI.
    expect(find.text('Andes Padel'), findsWidgets);
    expect(find.text('0992676842'), findsOneWidget);
    expect(find.text('andespadelclub@gmail.com'), findsOneWidget);
    expect(find.text('WhatsApp'), findsOneWidget);
    expect(find.text('Llamar'), findsOneWidget);
  });

  testWidgets('home hides contact rows when club fields are empty',
      (tester) async {
    final api = FakeApi()
      ..club = const FakeClub(
        name: 'Andes Padel',
        email: 'club@test.com',
      );

    await tester.pumpWidget(buildHome(api));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);

    await tester.scrollUntilVisible(
      find.text('Información del club'),
      240,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();

    expect(find.text('club@test.com'), findsOneWidget);
    expect(find.text('WhatsApp'), findsNothing);
    expect(find.text('0992676842'), findsNothing);
    // Address row label is only rendered when an address exists.
    expect(find.text('Contacto del club'), findsNothing);
  });

  testWidgets('home shows network-error state when /club/ is unreachable',
      (tester) async {
    final api = FakeApi()..offline = true;

    await tester.pumpWidget(buildHome(api));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);

    await tester.scrollUntilVisible(
      find.text('Error de conexión. Verifica tu internet.').first,
      240,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();

    // Real failure signal: the error state, not a silent empty card.
    expect(
      find.text('Error de conexión. Verifica tu internet.'),
      findsWidgets,
    );
    expect(find.text('Reintentar'), findsWidgets);
  });
}
