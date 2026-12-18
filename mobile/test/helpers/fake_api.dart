import 'package:dio/dio.dart';
import 'package:padel_app/core/api_client.dart';
import 'package:padel_app/core/storage.dart';

import 'test_storage.dart';

/// Typed fake profile for `POST /auth/login/` and `GET /auth/me/`.
class FakeUser {
  const FakeUser({
    this.email = 'cliente@andespadelclub.com',
    this.fullName = 'Cliente Test',
    this.role = 'cliente',
    this.status = 'active',
    this.emailVerified = true,
  });

  final String email;
  final String fullName;
  final String role;
  final String status;
  final bool emailVerified;

  Map<String, Object?> toJson() => <String, Object?>{
        'email': email,
        'full_name': fullName,
        'role': role,
        'status': status,
        'email_verified': emailVerified,
      };
}

/// Typed fake club settings for `GET /club/` (mirrors `ClubInfo.fromJson`).
class FakeClub {
  const FakeClub({
    this.name = 'Andes Padel',
    this.address = '',
    this.mapsUrl = '',
    this.mapsQuery = '',
    this.phone = '',
    this.email = '',
    this.whatsappNumber = '',
    this.whatsappMessage = '',
    this.instagramUrl = '',
    this.homeSectionTitle = '',
    this.homeGreetingTagline = '',
    this.logoUrl = '',
    this.bankName = '',
    this.bankAccountNumber = '',
    this.bankAccountHolder = '',
    this.bankAccountCode = '',
    this.bankExtra = '',
  });

  /// Club with every contact field empty (home hides the contact rows).
  const FakeClub.empty()
      : name = '',
        address = '',
        mapsUrl = '',
        mapsQuery = '',
        phone = '',
        email = '',
        whatsappNumber = '',
        whatsappMessage = '',
        instagramUrl = '',
        homeSectionTitle = '',
        homeGreetingTagline = '',
        logoUrl = '',
        bankName = '',
        bankAccountNumber = '',
        bankAccountHolder = '',
        bankAccountCode = '',
        bankExtra = '';

  final String name;
  final String address;
  final String mapsUrl;
  final String mapsQuery;
  final String phone;
  final String email;
  final String whatsappNumber;
  final String whatsappMessage;
  final String instagramUrl;
  final String homeSectionTitle;
  final String homeGreetingTagline;
  final String logoUrl;
  final String bankName;
  final String bankAccountNumber;
  final String bankAccountHolder;
  final String bankAccountCode;
  final String bankExtra;

  Map<String, Object?> toJson() => <String, Object?>{
        'name': name,
        'address': address,
        'maps_url': mapsUrl,
        'maps_query': mapsQuery,
        'phone': phone,
        'email': email,
        'whatsapp_number': whatsappNumber,
        'whatsapp_message': whatsappMessage,
        'instagram_url': instagramUrl,
        'home_section_title': homeSectionTitle,
        'home_greeting_tagline': homeGreetingTagline,
        'logo_url': logoUrl,
        'bank_name': bankName,
        'bank_account_number': bankAccountNumber,
        'bank_account_holder': bankAccountHolder,
        'bank_account_code': bankAccountCode,
        'bank_extra': bankExtra,
      };
}

/// Typed fake promo banner for `GET /banners/`.
class FakeBanner {
  const FakeBanner({
    this.id = 1,
    this.title = '',
    this.subtitle = '',
    this.image = 'https://example.com/banner.jpg',
    this.linkUrl = '',
    this.linkType = '',
    this.sortOrder = 0,
  });

  final int id;
  final String title;
  final String subtitle;
  final String image;
  final String linkUrl;
  final String linkType;
  final int sortOrder;

  Map<String, Object?> toJson() => <String, Object?>{
        'id': id,
        'title': title,
        'subtitle': subtitle,
        'image': image,
        'link_url': linkUrl,
        'link_type': linkType,
        'sort_order': sortOrder,
      };
}

/// Typed fake event for `GET /events/`.
class FakeEvent {
  const FakeEvent({
    this.id = 1,
    this.titleEs = 'Quedada de prueba',
    this.startAt = '2026-10-01T18:00:00Z',
    this.categories = const <FakeCategory>[],
    this.omitCategories = false,
  });

  final int id;
  final String titleEs;
  final String startAt;

  /// B2 contract rows: `{id, name}`. Empty = event without categories.
  final List<FakeCategory> categories;

  /// True to leave the `categories` key OUT of the payload entirely — a
  /// contract violation the app must report, never paper over.
  final bool omitCategories;

  Map<String, Object?> toJson() => <String, Object?>{
        'id': id,
        'title_es': titleEs,
        'title': titleEs,
        'start_at': startAt,
        if (!omitCategories)
          'categories': <Object?>[for (final c in categories) c.toJson()],
      };
}

/// Typed fake tournament for `GET /tournaments/`.
class FakeTournament {
  const FakeTournament({
    this.id = 1,
    this.nameEs = 'Torneo de prueba',
    this.status = 'open',
    this.price = '0',
    this.capacity = 16,
    this.categories = const <FakeCategory>[],
    this.omitCategories = false,
  });

  final int id;
  final String nameEs;
  final String status;
  final String price;
  final int capacity;

  /// B2 contract rows: `{id, name}`. Empty = tournament without categories
  /// (the selector hides — per spec, not a fallback).
  final List<FakeCategory> categories;

  /// True to leave the `categories` key OUT — contract violation.
  final bool omitCategories;

  Map<String, Object?> toJson() => <String, Object?>{
        'id': id,
        'name': nameEs,
        'name_localized': nameEs,
        'status': status,
        'price': price,
        'capacity': capacity,
        'confirmed_count': 0,
        'start_date': '2026-11-01',
        'end_date': '2026-11-08',
        if (!omitCategories)
          'categories': <Object?>[for (final c in categories) c.toJson()],
      };
}

/// Typed fake category row (`{id, name}`) for the shared catalog
/// (`GET /categories/`) and for event `categories` payloads.
class FakeCategory {
  const FakeCategory({this.id = 1, this.name = 'Primera A'});

  final int id;
  final String name;

  Map<String, Object?> toJson() => <String, Object?>{
        'id': id,
        'name': name,
      };
}

/// Typed fake feed card for `GET /feed/` (B3 contract).
class FakeFeedItem {
  const FakeFeedItem({
    this.kind = 'event',
    this.id = 1,
    this.title = 'Quedada de prueba',
    this.summary = '',
    this.image = '',
    this.date = '2026-10-01',
    this.startTime = '18:00',
    this.endTime = '20:00',
    this.spotsLeft,
    this.capacity,
    this.soldOut = false,
    this.detailType = 'event',
    this.detailId = 1,
  });

  final String kind;
  final int id;
  final String title;
  final String summary;
  final String image;
  final String date;
  final String startTime;
  final String endTime;
  final int? spotsLeft;
  final int? capacity;
  final bool soldOut;
  final String detailType;
  final int detailId;

  Map<String, Object?> toJson() => <String, Object?>{
        'kind': kind,
        'id': id,
        'title': title,
        'summary': summary,
        'image': image,
        'date': date,
        'start_time': startTime,
        'end_time': endTime,
        'spots_left': spotsLeft,
        'capacity': capacity,
        'sold_out': soldOut,
        'detail_type': detailType,
        'detail_id': detailId,
      };
}

/// Hermetic stand-in for the Andes Padel REST API.
///
/// Extends [ApiClient] so production call sites type-check unchanged, but every
/// answer is served from memory — no sockets, no Docker, no network. Failures
/// are injected as real [DioException]s so `AuthState.lastError` carries the
/// same type it would against the live backend.
class FakeApi extends ApiClient {
  FakeApi._(this.tokenStorage) : super(storage: tokenStorage);

  factory FakeApi({TokenStorage? storage}) {
    final TokenStorage s = storage ?? InMemoryTokenStorage();
    return FakeApi._(s);
  }

  /// The storage [ApiClient] is wired to. Share it with `AuthState` to assert
  /// tokens actually land in (or are cleared from) persistence.
  final TokenStorage tokenStorage;

  // ── Fixtures ────────────────────────────────────────────────────────────
  /// Credentials accepted by `POST /auth/login/`. Anything else is a 401.
  String email = 'cliente@andespadelclub.com';
  String password = 'Andes12345!';

  /// Tokens returned by a successful login.
  String accessToken = 'fake-access';
  String refreshToken = 'fake-refresh';

  FakeUser user = const FakeUser();
  FakeClub club = const FakeClub();
  List<FakeBanner> banners = const <FakeBanner>[];
  List<FakeEvent> events = const <FakeEvent>[];
  List<FakeTournament> tournaments = const <FakeTournament>[];

  /// Rows for `GET /categories/` — the shared catalog (single source).
  List<FakeCategory> categories = const <FakeCategory>[];
  List<FakeFeedItem> feed = const <FakeFeedItem>[];

  /// Rows for `GET /notifications/` (F2 delete tests).
  List<Map<String, Object?>> notifications = <Map<String, Object?>>[];

  /// Rows for `GET /notifications/preferences/` — the API's own taxonomy
  /// ({event_type, channel, enabled}); the real contract answers a bare list.
  List<Map<String, Object?>> preferences = <Map<String, Object?>>[
    <String, Object?>{
      'event_type': 'booking_confirmed',
      'channel': 'email',
      'enabled': true,
    },
    <String, Object?>{
      'event_type': 'booking_confirmed',
      'channel': 'push',
      'enabled': false,
    },
    <String, Object?>{
      'event_type': 'news_published',
      'channel': 'inapp',
      'enabled': true,
    },
  ];

  /// True to serve a WRONG-SHAPE preferences answer (not a list) — the app
  /// must show the contract error instead of hardcoded fallback types.
  bool preferencesMalformed = false;

  /// Raw `config` block merged into the `GET /club/` answer (the malla
  /// contract: booking_durations, slot_minutes, players, images, auth,
  /// pricing, consent_version, languages, time_groups). The app FAILS LOUDLY
  /// when this block is missing or malformed — inject that with
  /// [configMissing] / [configMalformed].
  Map<String, Object?> clubConfig = <String, Object?>{
    'booking_durations': <Object?>[90, 120],
    'slot_minutes': 30,
    'players': <String, Object?>{'min': 1, 'max': 8},
    'images': <String, Object?>{
      'max_bytes': 5 * 1024 * 1024,
      'max_px': 1920,
      'quality': 85,
    },
    'auth': <String, Object?>{'password_min_length': 8, 'min_age': 18},
    'pricing': <String, Object?>{'currency_symbol': r'$'},
    'consent_version': '1.0',
    'languages': <Object?>['es', 'en'],
    'time_groups': <String, Object?>{'morning_until': 12, 'afternoon_until': 18},
  };

  /// True to omit the `config` block entirely (contract violation).
  bool configMissing = false;

  /// True to serve a MALFORMED `config` block (missing `time_groups`) — the
  /// app must show the blocking config error, never substitute defaults.
  bool configMalformed = false;

  /// True to make `GET /feed/` answer 404 — the home slider must show its
  /// explicit error state with retry, NOT fall back to another source.
  bool feedMissing = false;

  /// True to serve a WRONG-SHAPE `GET /feed/` answer — same loud failure.
  bool feedMalformed = false;

  /// True to make `GET /categories/` fail (404) — signup/registration must
  /// fail visibly (there is no `/tournament-categories/` fallback anymore).
  bool categoriesMissing = false;

  /// True to serve a preview WITHOUT its `breakdown` — contract violation;
  /// the app must show an error and never render that price.
  bool previewWithoutBreakdown = false;

  /// True to make `POST /auth/change-requests/` answer 404 — the form must
  /// surface the error and must NOT try any alternate mount.
  bool changeRequestsMissing = false;

  /// True to make signups fail with `level_mismatch` (A4 flow).
  bool levelMismatchOnSignup = false;

  /// When true every request fails with a connection-style [DioException],
  /// simulating the backend being unreachable.
  bool offline = false;

  // ── Call log (typed, for success-signal assertions) ─────────────────────
  /// Emails accepted by `POST /auth/register/`, in order.
  final List<String> registeredEmails = <String>[];

  /// Emails accepted by `POST /auth/password-reset/`, in order.
  final List<String> passwordResetEmails = <String>[];

  /// Refresh tokens received by `logout`, in order.
  final List<String> logoutRefreshes = <String>[];

  /// Bodies posted to `POST /tournaments/<id>/register/`, in order.
  final List<Map<String, Object?>> tournamentRegisterBodies = <Map<String, Object?>>[];

  /// Bodies posted to `POST /bookings/preview/`, in order.
  final List<Map<String, Object?>> previewBodies = <Map<String, Object?>>[];

  /// Bodies posted to `POST /bookings/`, in order.
  final List<Map<String, Object?>> bookingCreateBodies = <Map<String, Object?>>[];

  /// Bodies posted to `POST /auth/login/`, in order (D1 asserts remember_me).
  final List<Map<String, Object?>> loginBodies = <Map<String, Object?>>[];

  /// Bodies posted to `POST /auth/register/`, in order (A6 asserts category_id).
  final List<Map<String, Object?>> registerBodies = <Map<String, Object?>>[];

  /// Bodies posted to the change-request endpoint, in order (A3).
  final List<Map<String, Object?>> changeRequestBodies = <Map<String, Object?>>[];

  /// Every path passed to `get`/`post`, in order — proves the app never
  /// calls a removed fallback (e.g. `/tournament-categories/`,
  /// `/change-requests/`, `/events/` as a feed source).
  final List<String> requestedPaths = <String>[];

  /// Ids deleted via `DELETE /notifications/<id>/`, in order (F2).
  final List<Object?> deletedNotificationIds = <Object?>[];

  /// Bodies posted to `POST /events/<id>/join/`, in order (B2 asserts category).
  final List<Map<String, Object?>> eventJoinBodies = <Map<String, Object?>>[];

  /// True once `logout` has run.
  bool get loggedOut => logoutRefreshes.isNotEmpty;

  // ── Request surface ─────────────────────────────────────────────────────
  @override
  Future<Object?> get(String path, {Map<String, dynamic>? query}) async {
    if (offline) _throwOffline(path);
    requestedPaths.add(path);
    switch (path) {
      case '/auth/me/':
        return user.toJson();
      case '/club/':
        return <String, Object?>{
          ...club.toJson(),
          if (!configMissing)
            'config': configMalformed
                ? <String, Object?>{
                    for (final entry in clubConfig.entries)
                      if (entry.key != 'time_groups') entry.key: entry.value,
                  }
                : clubConfig,
        };
      case '/feed/':
        if (feedMissing) {
          _throwApi(path, 404, 'not_found', 'No encontrado');
        }
        if (feedMalformed) {
          // Wrong shape: the item is missing id/kind/title.
          return <String, Object?>{
            'results': <Object?>[<String, Object?>{'kind': 'event'}],
          };
        }
        return <String, Object?>{
          'results': <Object?>[for (final f in feed) f.toJson()],
        };
      case '/banners/':
        return <String, Object?>{
          'results': <Object?>[for (final b in banners) b.toJson()],
        };
      case '/events/':
        return <String, Object?>{
          'results': <Object?>[for (final e in events) e.toJson()],
        };
      case '/tournaments/':
        return <String, Object?>{
          'results': <Object?>[for (final t in tournaments) t.toJson()],
        };
      case '/notifications/preferences/':
        // The contract is a bare list of rows. A wrong shape is exactly the
        // silent-degradation trap this fake must be able to inject.
        if (preferencesMalformed) {
          return <String, Object?>{'results': <Object?>[]};
        }
        return <Object?>[for (final p in preferences) p];
      case '/notifications/':
        return <String, Object?>{
          'results': notifications,
        };
      case '/categories/':
        // The single category source. Any failure fails the forms visibly.
        if (categoriesMissing) {
          _throwApi(path, 404, 'not_found', 'No encontrado');
        }
        return <String, Object?>{
          'results': <Object?>[for (final c in categories) c.toJson()],
        };
      default:
        // Bookings, tournaments, notifications, news, courts… empty lists keep
        // the app shell from crashing while still being a typed success.
        return <String, Object?>{'results': <Object?>[]};
    }
  }

  @override
  Future<Object?> post(String path, {Object? data}) async {
    if (offline) _throwOffline(path);
    requestedPaths.add(path);
    final Map<String, Object?> body = _asJsonMap(data);
    switch (path) {
      case '/auth/login/':
        loginBodies.add(body);
        return _login(path, body);
      case '/auth/register/':
        registerBodies.add(body);
        final String registered =
            (body['email'] as String? ?? '').trim().toLowerCase();
        registeredEmails.add(registered);
        return <String, Object?>{
          'email': registered,
          'detail': 'ok',
        };
      case '/auth/verify/':
        // No tokens: verify alone must not open a session.
        return <String, Object?>{'detail': 'Email verificado'};
      case '/auth/password-reset/':
        final String requested =
            (body['email'] as String? ?? '').trim().toLowerCase();
        passwordResetEmails.add(requested);
        return <String, Object?>{
          'detail': 'Si el email existe, recibira un codigo',
        };
      case '/auth/password-reset/confirm/':
        return <String, Object?>{'detail': 'Contrasena actualizada'};
      case '/bookings/preview/':
        previewBodies.add(body);
        // Contract (apps/pricing/services.py `TariffService.quote`): `price` +
        // `per_person` + `breakdown` — a LIST of per-30-min segments
        // `{segment_start, segment_end, rate, band_name}` where `rate` is the
        // per-person hourly rate. This mirrors the real backend exactly.
        // Withholding the breakdown ([previewWithoutBreakdown]) is a
        // violation the app must surface — it may never render that price.
        return <String, Object?>{
          'price': '48.00',
          'per_person': '12.00',
          if (!previewWithoutBreakdown)
            'breakdown': <Object?>[
              <String, Object?>{
                'segment_start': '06:00',
                'segment_end': '06:30',
                'rate': '8.00',
                'band_name': 'Tarde',
              },
              <String, Object?>{
                'segment_start': '06:30',
                'segment_end': '07:00',
                'rate': '8.00',
                'band_name': 'Tarde',
              },
              <String, Object?>{
                'segment_start': '07:00',
                'segment_end': '07:30',
                'rate': '8.00',
                'band_name': 'Tarde',
              },
            ],
        };
      case '/bookings/':
        bookingCreateBodies.add(body);
        return <String, Object?>{
          'id': 1,
          'price': '48.00',
          'players': body['players'] ?? 4,
        };
      default:
        if (RegExp(r'^/tournaments/\d+/register/$').hasMatch(path)) {
          tournamentRegisterBodies.add(body);
          if (levelMismatchOnSignup) {
            _throwApi(path, 400, 'level_mismatch', 'Nivel o categoria no valida');
          }
          return <String, Object?>{'id': 1, 'detail': 'ok'};
        }
        if (RegExp(r'^/events/\d+/join/$').hasMatch(path)) {
          eventJoinBodies.add(body);
          if (levelMismatchOnSignup) {
            _throwApi(path, 400, 'level_mismatch', 'Nivel o categoria no valida');
          }
          return <String, Object?>{'id': 1, 'detail': 'ok'};
        }
        // A3: the single canonical mount. Any other path (e.g. the removed
        // `/change-requests/` fallback) must 404 loudly — the app must never
        // call it, and a 404 on the canonical path is a visible error.
        if (path == '/auth/change-requests/') {
          changeRequestBodies.add(body);
          if (changeRequestsMissing) {
            _throwApi(path, 404, 'not_found', 'No encontrado');
          }
          return <String, Object?>{'id': 1, 'detail': 'ok'};
        }
        return <String, Object?>{'detail': 'ok'};
    }
  }

  @override
  Future<Object?> put(String path, {Object? data}) async {
    if (offline) _throwOffline(path);
    return <String, Object?>{'detail': 'ok'};
  }

  @override
  Future<Object?> patch(String path, {Object? data}) async {
    if (offline) _throwOffline(path);
    return <String, Object?>{'detail': 'ok'};
  }

  @override
  Future<Object?> delete(String path) async {
    if (offline) _throwOffline(path);
    // F2: notifications can be deleted; the id is recorded for assertions.
    final match = RegExp(r'^/notifications/([^/]+)/$').firstMatch(path);
    if (match != null) {
      deletedNotificationIds.add(match.group(1));
    }
    return <String, Object?>{'detail': 'ok'};
  }

  @override
  Future<void> logout(String refresh) async {
    // Mirrors ApiClient.logout: never throw, always clear local tokens.
    logoutRefreshes.add(refresh);
    await tokenStorage.clearTokens();
  }

  // ── Internals ──────────────────────────────────────────────────────────
  Object? _login(String path, Map<String, Object?> body) {
    final String attemptedEmail =
        (body['email'] as String? ?? '').trim().toLowerCase();
    final String attemptedPassword = body['password'] as String? ?? '';
    if (attemptedEmail != email.toLowerCase() ||
        attemptedPassword != password) {
      _throwApi(path, 401, 'invalid_credentials', 'Credenciales invalidas');
    }
    return <String, Object?>{
      'access': accessToken,
      'refresh': refreshToken,
      'user': user.toJson(),
    };
  }

  static Map<String, Object?> _asJsonMap(Object? data) {
    if (data is Map) {
      return data.map(
        (key, value) => MapEntry<String, Object?>(key.toString(), value),
      );
    }
    return <String, Object?>{};
  }

  /// Same shape a live 4xx produces: [DioException] with a JSON body, so
  /// `friendlyErrorMessage` and `AuthState.lastError` behave identically.
  static Never _throwApi(
    String path,
    int status,
    String code,
    String detail,
  ) {
    final RequestOptions options = RequestOptions(path: path);
    throw DioException(
      requestOptions: options,
      type: DioExceptionType.badResponse,
      response: Response<dynamic>(
        requestOptions: options,
        statusCode: status,
        data: <String, Object?>{'code': code, 'detail': detail},
      ),
    );
  }

  static Never _throwOffline(String path) {
    throw DioException(
      requestOptions: RequestOptions(path: path),
      type: DioExceptionType.connectionError,
      error: 'Connection refused',
    );
  }
}
