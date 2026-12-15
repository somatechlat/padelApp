import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:padel_app/core/api_client.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:padel_app/core/models/club_config.dart';
import 'package:padel_app/core/models/feed_item.dart';
import 'package:padel_app/core/push_notification_service.dart';
import 'package:padel_app/core/storage.dart';
import 'package:padel_app/features/auth/auth_state.dart';
import 'package:padel_app/features/auth/login_screen.dart';
import 'package:padel_app/features/auth/register_screen.dart';
import 'package:padel_app/features/home/widgets/feed_slider.dart';
import 'package:padel_app/features/notifications/notifications_screen.dart';
import 'package:padel_app/features/notifications/notification_preferences_screen.dart';
import 'package:padel_app/features/notifications/unread_store.dart';
import 'package:padel_app/features/profile/change_request_screen.dart';
import 'package:provider/provider.dart';

import 'helpers/fake_api.dart';
import 'helpers/test_storage.dart';

class _FakePushService extends PushNotificationService {
  _FakePushService({required super.api});

  @override
  Future<void> initialize() async {}

  @override
  Future<void> registerToken() async {}
}

/// Loads the club config EAGERLY. Provider's `create` is lazy, so a store
/// created on first `read` would still be loading when a form submits and
/// the (correct) missing-config guard would fire. Tests must await the load.
Future<ClubConfigStore> loadedConfig(FakeApi api) async {
  final store = ClubConfigStore(api);
  await store.load();
  return store;
}

void main() {
  // ── B3: the unified slider renders every kind of card ──────────────────
  testWidgets('feed slider renders quedada, torneo, liga and noticia cards',
      (tester) async {
    final items = [
      const FakeFeedItem(id: 1, kind: 'quedada', title: 'Quedada libre'),
      const FakeFeedItem(
        id: 2,
        kind: 'tournament',
        title: 'Torneo de prueba',
        detailType: 'tournament',
      ),
      const FakeFeedItem(id: 3, kind: 'league', title: 'Liga interna'),
      const FakeFeedItem(
        id: 4,
        kind: 'news',
        title: 'Noticia del club',
        detailType: 'news',
      ),
    ];

    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        locale: const Locale('es'),
        home: Scaffold(
          body: Builder(
            builder: (context) => HomeFeedSection(
              l10n: AppLocalizations.of(context),
              items: [
                for (final f in items)
                  FeedItem.fromJson(f.toJson()..['detail_id'] = f.detailId),
              ],
              onOpen: (_) {},
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // Each slide shows its kind badge; swipe through the carousel to see
    // every one of them (PageView builds lazily).
    expect(find.text('Quedada'), findsOneWidget);
    expect(find.text('Quedada libre'), findsOneWidget);

    await tester.drag(find.byType(PageView), const Offset(-420, 0));
    await tester.pumpAndSettle();
    expect(find.text('Torneo'), findsOneWidget);
    expect(find.text('Torneo de prueba'), findsOneWidget);

    await tester.drag(find.byType(PageView), const Offset(-420, 0));
    await tester.pumpAndSettle();
    expect(find.text('Liga'), findsOneWidget);
    expect(find.text('Liga interna'), findsOneWidget);

    await tester.drag(find.byType(PageView), const Offset(-420, 0));
    await tester.pumpAndSettle();
    expect(find.text('Noticia'), findsOneWidget);
    expect(find.text('Noticia del club'), findsOneWidget);
  });

  // ── B5 + B6: spots left and SOLD OUT badge on the slider cards ─────────
  testWidgets('feed slider shows spots left and sold-out badge', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        locale: const Locale('es'),
        home: Scaffold(
          body: Builder(
            builder: (context) => HomeFeedSection(
              l10n: AppLocalizations.of(context),
              items: [
                FeedItem.fromJson(
                  const FakeFeedItem(
                    id: 1,
                    title: 'Quedada con cupos',
                    spotsLeft: 5,
                    capacity: 16,
                  ).toJson(),
                ),
                FeedItem.fromJson(
                  const FakeFeedItem(
                    id: 2,
                    title: 'Torneo agotado',
                    kind: 'tournament',
                    soldOut: true,
                    spotsLeft: 0,
                    capacity: 16,
                  ).toJson(),
                ),
              ],
              onOpen: (_) {},
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // B5: "5 cupos restantes" on the first slide.
    expect(find.text('5 cupos restantes'), findsOneWidget);

    // B6: the AGOTADO badge belongs to the second slide.
    await tester.drag(find.byType(PageView), const Offset(-420, 0));
    await tester.pumpAndSettle();
    expect(find.text('AGOTADO'), findsOneWidget);
    expect(find.text('0 cupos restantes'), findsOneWidget);
    expect(find.text('Torneo agotado'), findsOneWidget);
  });

  // ── D1: RECORDARME reaches the login payload ───────────────────────────
  testWidgets('remember-me checkbox puts remember_me in the login payload',
      (tester) async {
    final storage = newTokenStorage();
    final api = FakeApi(storage: storage);
    final config = await loadedConfig(api);

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>.value(value: api),
          ChangeNotifierProvider<AuthState>(
            create: (_) => AuthState(api: api, storage: storage),
          ),
          ChangeNotifierProvider<ClubConfigStore>.value(value: config),
          Provider<PushNotificationService>(
            create: (_) => _FakePushService(api: api),
          ),
        ],
        child: MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: const Locale('es'),
          // Login lands on the app shell route; a stub keeps the harness
          // hermetic without pulling the whole tab scaffold in.
          routes: {'/shell': (_) => const Scaffold(body: SizedBox.shrink())},
          home: const LoginScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Recordarme'), findsOneWidget);

    await tester.enterText(
      find.widgetWithText(TextField, 'Email'),
      'cliente@andespadelclub.com',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Contraseña'),
      'Andes12345!',
    );
    // Tick RECORDARME and submit.
    await tester.tap(find.byType(CheckboxListTile));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Entrar'));
    await tester.pumpAndSettle();

    expect(api.loginBodies, hasLength(1));
    expect(api.loginBodies.single['remember_me'], isTrue);
    // The choice is persisted until an explicit logout.
    expect(
      await storage.read(SecureTokenStorage.rememberMeKey),
      '1',
    );
  });

  testWidgets('without remember-me the payload sends remember_me false',
      (tester) async {
    final storage = newTokenStorage();
    final api = FakeApi(storage: storage);
    final config = await loadedConfig(api);

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>.value(value: api),
          ChangeNotifierProvider<AuthState>(
            create: (_) => AuthState(api: api, storage: storage),
          ),
          ChangeNotifierProvider<ClubConfigStore>.value(value: config),
          Provider<PushNotificationService>(
            create: (_) => _FakePushService(api: api),
          ),
        ],
        child: MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: const Locale('es'),
          routes: {'/shell': (_) => const Scaffold(body: SizedBox.shrink())},
          home: const LoginScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(
      find.widgetWithText(TextField, 'Email'),
      'cliente@andespadelclub.com',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Contraseña'),
      'Andes12345!',
    );
    await tester.tap(find.text('Entrar'));
    await tester.pumpAndSettle();

    expect(api.loginBodies, hasLength(1));
    expect(api.loginBodies.single['remember_me'], isFalse);
    expect(
      await storage.read(SecureTokenStorage.rememberMeKey),
      '0',
    );
  });

  // ── F2: deleting a notification hits the API and removes the row ───────
  testWidgets('delete icon removes the notification via the API',
      (tester) async {
    final api = FakeApi()
      ..notifications = [
        {
          'id': 11,
          'title': 'Reserva confirmada',
          'body': 'Tu reserva está confirmada',
          'event_type': 'booking_confirmed',
          'created_at': '2026-12-15T10:00:00Z',
          'read_at': null,
        },
        {
          'id': 12,
          'title': 'Noticia nueva',
          'body': 'Hay noticias del club',
          'event_type': 'news_published',
          'created_at': '2026-12-14T10:00:00Z',
          'read_at': '2026-12-14T11:00:00Z',
        },
      ];

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>.value(value: api),
          ChangeNotifierProvider<UnreadStore>(create: (_) => UnreadStore()),
        ],
        child: const MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: Locale('es'),
          home: NotificationsScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    expect(find.text('Reserva confirmada'), findsOneWidget);
    expect(find.text('Noticia nueva'), findsOneWidget);

    // Delete the first notification with its delete icon.
    await tester.tap(find.byIcon(Icons.delete_outline).first);
    await tester.pumpAndSettle();

    // Real success signals: the API got the DELETE and the row is gone.
    expect(api.deletedNotificationIds, ['11']);
    expect(find.text('Reserva confirmada'), findsNothing);
    expect(find.text('Noticia nueva'), findsOneWidget);
  });

  testWidgets('swipe-to-dismiss deletes the notification', (tester) async {
    final api = FakeApi()
      ..notifications = [
        {
          'id': 21,
          'title': 'Reserva confirmada',
          'body': 'Tu reserva está confirmada',
          'event_type': 'booking_confirmed',
          'created_at': '2026-12-15T10:00:00Z',
          'read_at': null,
        },
      ];

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>.value(value: api),
          ChangeNotifierProvider<UnreadStore>(create: (_) => UnreadStore()),
        ],
        child: const MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: Locale('es'),
          home: NotificationsScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    await tester.drag(find.text('Reserva confirmada'), const Offset(-500, 0));
    await tester.pumpAndSettle();

    expect(api.deletedNotificationIds, ['21']);
    expect(find.text('Reserva confirmada'), findsNothing);
    expect(find.text('Notificación eliminada'), findsOneWidget);
  });

  // ── NO FALLBACKS: broken contracts fail visibly ────────────────────────
  testWidgets('registration fails visibly when GET /categories/ fails',
      (tester) async {
    final storage = newTokenStorage();
    final api = FakeApi(storage: storage)..categoriesMissing = true;
    final config = await loadedConfig(api);

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>.value(value: api),
          ChangeNotifierProvider<AuthState>(
            create: (_) => AuthState(api: api, storage: storage),
          ),
          ChangeNotifierProvider<ClubConfigStore>.value(value: config),
        ],
        child: const MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: Locale('es'),
          home: RegisterScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // The category selector is NOT silently hidden: explicit error + retry.
    expect(
      find.text(
        'No se pudieron cargar las categorías del club — '
        'contacta al administrador.',
      ),
      findsWidgets,
    );
    expect(find.text('Reintentar'), findsWidgets);

    // Submitting refuses to register without the catalog. Scroll the submit
    // button into view first — a tap that misses proves nothing.
    final submit = find.widgetWithText(FilledButton, 'Crear cuenta');
    await tester.ensureVisible(submit);
    await tester.pumpAndSettle();
    await tester.tap(submit);
    await tester.pumpAndSettle();
    expect(api.registerBodies, isEmpty);
  });

  testWidgets('change request posts ONLY to /auth/change-requests/',
      (tester) async {
    final api = FakeApi();

    await tester.pumpWidget(
      MultiProvider(
        providers: [Provider<ApiClient>.value(value: api)],
        child: const MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: Locale('es'),
          home: ChangeRequestScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(
      find.byType(TextField),
      'Creo que mi categoría debe ser superior',
    );
    await tester.tap(find.text('Enviar solicitud'));
    await tester.pumpAndSettle();

    expect(api.changeRequestBodies, hasLength(1));
    expect(
      api.requestedPaths.where((p) => p.contains('change-requests')).toList(),
      ['/auth/change-requests/'],
    );
  });

  testWidgets('a 404 on the canonical change-request path is a visible error',
      (tester) async {
    final api = FakeApi()..changeRequestsMissing = true;

    await tester.pumpWidget(
      MultiProvider(
        providers: [Provider<ApiClient>.value(value: api)],
        child: const MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: Locale('es'),
          home: ChangeRequestScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField), 'Motivo de prueba');
    await tester.tap(find.text('Enviar solicitud'));
    await tester.pumpAndSettle();

    // The failure is surfaced (the server's own rejection, through the
    // friendly mapper) — and the removed `/change-requests/` fallback is
    // NEVER attempted.
    expect(find.text('No encontrado'), findsOneWidget);
    expect(
      api.requestedPaths.where((p) => p.contains('change-requests')).toList(),
      ['/auth/change-requests/'],
    );
    expect(find.text('Solicitud enviada. El administrador la revisará.'),
        findsNothing);
  });

  // ── NO FALLBACKS: notification preferences taxonomy ────────────────────
  testWidgets('notification preferences render exactly the server taxonomy',
      (tester) async {
    final api = FakeApi();

    await tester.pumpWidget(
      MultiProvider(
        providers: [Provider<ApiClient>.value(value: api)],
        child: const MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: Locale('es'),
          home: NotificationPreferencesScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // Exactly the (event_type, channel) rows the API returned.
    expect(find.text('Confirmada · Mis reservas'), findsWidgets);
    expect(find.text('Noticia publicada · Noticias'), findsWidgets);
    expect(find.text('Email'), findsWidgets);
    expect(find.text('Notificaciones push'), findsWidgets);
    expect(find.text('Notificaciones en la app'), findsWidgets);
    // The removed hardcoded list had 14 types including marketing — the app
    // must never invent rows the server did not send.
    expect(find.text('Promociones y novedades'), findsNothing);
  });

  testWidgets('a wrong-shape preferences answer fails loudly', (tester) async {
    final api = FakeApi()..preferencesMalformed = true;

    await tester.pumpWidget(
      MultiProvider(
        providers: [Provider<ApiClient>.value(value: api)],
        child: const MaterialApp(
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          locale: Locale('es'),
          home: NotificationPreferencesScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);

    // Explicit contract error + retry — never the hardcoded fallback types.
    expect(
      find.text(
        'El servidor no devolvió los datos esperados — '
        'contacta al administrador.',
      ),
      findsOneWidget,
    );
    expect(find.text('Reintentar'), findsOneWidget);
    expect(find.text('Confirmada · Mis reservas'), findsNothing);
    expect(find.text('Promociones y novedades'), findsNothing);
  });
}
