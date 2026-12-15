import 'package:flutter/foundation.dart';

import '../api_client.dart';

/// Thrown when `GET /api/club/` is missing, unreachable, or its `config`
/// block does not honor the contract. The app NEVER substitutes hardcoded
/// business values — a broken contract is a blocking error (rule: fail loud).
class ClubConfigError implements Exception {
  const ClubConfigError([this.reason = '']);

  final String reason;

  @override
  String toString() => 'ClubConfigError($reason)';
}

/// Runtime business configuration, loaded from `GET /api/club/`
/// (the `config` block the admin owns).
///
/// The malla rule is "nothing hardcoded in the app": every business value
/// (durations, slot size, player range, image limits, password policy, age
/// policy, currency, consent version, languages, time-group boundaries) comes
/// from the admin by API.
///
/// [ClubConfig.fromJson] is a THROWING validator: a missing or malformed
/// required key raises [ClubConfigError] and the app shows a blocking error
/// state instead of silently degrading to defaults. There are no fallback
/// constants on purpose.
class ClubConfig {
  const ClubConfig({
    required this.bookingDurations,
    required this.slotMinutes,
    required this.playersMin,
    required this.playersMax,
    required this.imageMaxBytes,
    required this.imageMaxPx,
    required this.imageQuality,
    required this.passwordMinLength,
    required this.minAge,
    required this.currencySymbol,
    required this.consentVersion,
    required this.languages,
    required this.morningUntilHour,
    required this.afternoonUntilHour,
  });

  final List<int> bookingDurations;
  final int slotMinutes;
  final int playersMin;
  final int playersMax;
  final int imageMaxBytes;
  final int imageMaxPx;
  final int imageQuality;
  final int passwordMinLength;
  final int minAge;
  final String currencySymbol;
  final String consentVersion;
  final List<String> languages;
  final int morningUntilHour;
  final int afternoonUntilHour;

  /// Player counts the booking wizard offers (min..max inclusive).
  List<int> get playerChoices => <int>[
        for (var p = playersMin; p <= playersMax; p++) p,
      ];

  /// Formats an amount with the club's currency symbol.
  String money(Object? amount) => '$currencySymbol$amount';

  /// Parses the whole `GET /api/club/` payload (the `config` block lives in
  /// it). Throws [ClubConfigError] on any missing or malformed required key —
  /// the caller shows the blocking config error, never a substitute value.
  factory ClubConfig.fromJson(Map<String, dynamic> json) {
    final raw = json['config'];
    if (raw is! Map) {
      throw const ClubConfigError('missing config block');
    }
    final config = Map<String, dynamic>.from(raw);

    final durations = _intList(config['booking_durations'], 'booking_durations');
    final players = _map(config['players'], 'players');
    final images = _map(config['images'], 'images');
    final auth = _map(config['auth'], 'auth');
    final pricing = _map(config['pricing'], 'pricing');
    final groups = _map(config['time_groups'], 'time_groups');

    final slotMinutes = _int(config['slot_minutes'], 'slot_minutes');
    if (slotMinutes <= 0) {
      throw const ClubConfigError('slot_minutes must be > 0');
    }

    final playersMin = _int(players['min'], 'players.min');
    final playersMax = _int(players['max'], 'players.max');
    if (playersMin < 1 || playersMax < playersMin) {
      throw const ClubConfigError('players.min/max out of range');
    }

    final imageMaxBytes = _int(images['max_bytes'], 'images.max_bytes');
    final imageMaxPx = _int(images['max_px'], 'images.max_px');
    final imageQuality = _int(images['quality'], 'images.quality');
    if (imageMaxBytes <= 0 || imageMaxPx <= 0 || imageQuality <= 0) {
      throw const ClubConfigError('images limits must be > 0');
    }

    final passwordMinLength =
        _int(auth['password_min_length'], 'auth.password_min_length');
    final minAge = _int(auth['min_age'], 'auth.min_age');
    if (passwordMinLength < 1 || minAge < 1) {
      throw const ClubConfigError('auth policy values must be >= 1');
    }

    final currencySymbol =
        _string(pricing['currency_symbol'], 'pricing.currency_symbol');
    final consentVersion = _string(config['consent_version'], 'consent_version');

    final languages = _stringList(config['languages'], 'languages');

    final morning = _int(groups['morning_until'], 'time_groups.morning_until');
    final afternoon =
        _int(groups['afternoon_until'], 'time_groups.afternoon_until');
    if (morning < 0 || morning > 23 || afternoon < 0 || afternoon > 23) {
      throw const ClubConfigError('time_groups hours out of range');
    }
    if (afternoon <= morning) {
      throw const ClubConfigError('time_groups afternoon must follow morning');
    }

    return ClubConfig(
      bookingDurations: durations,
      slotMinutes: slotMinutes,
      playersMin: playersMin,
      playersMax: playersMax,
      imageMaxBytes: imageMaxBytes,
      imageMaxPx: imageMaxPx,
      imageQuality: imageQuality,
      passwordMinLength: passwordMinLength,
      minAge: minAge,
      currencySymbol: currencySymbol,
      consentVersion: consentVersion,
      languages: languages,
      morningUntilHour: morning,
      afternoonUntilHour: afternoon,
    );
  }

  static Map<String, dynamic> _map(dynamic raw, String key) {
    if (raw is! Map) throw ClubConfigError('missing config.$key');
    return Map<String, dynamic>.from(raw);
  }

  static int _int(dynamic raw, String key) {
    final v = raw is num ? raw.toInt() : (raw is String ? int.tryParse(raw) : null);
    if (v == null) throw ClubConfigError('missing or malformed config.$key');
    return v;
  }

  static String _string(dynamic raw, String key) {
    if (raw is! String || raw.trim().isEmpty) {
      throw ClubConfigError('missing or malformed config.$key');
    }
    return raw.trim();
  }

  static List<int> _intList(dynamic raw, String key) {
    if (raw is! List || raw.isEmpty) {
      throw ClubConfigError('missing or malformed config.$key');
    }
    final values = <int>[
      for (final v in raw) _int(v, key),
    ];
    if (values.any((v) => v <= 0)) {
      throw ClubConfigError('malformed config.$key');
    }
    return values;
  }

  static List<String> _stringList(dynamic raw, String key) {
    if (raw is! List || raw.isEmpty) {
      throw ClubConfigError('missing or malformed config.$key');
    }
    return <String>[
      for (final v in raw) _string(v, key),
    ];
  }
}

/// Lifecycle of the startup config load.
enum ClubConfigStatus { loading, ready, failed }

/// Holds the [ClubConfig] in force and loads it from `GET /api/club/`.
///
/// Provided app-wide (see `app.dart`); every screen reads values from here
/// instead of embedding business constants. A failed or malformed load is a
/// BLOCKING error state ([ClubConfigStatus.failed], [error] carries the
/// [ClubConfigError]) — the app never proceeds with substitute defaults.
class ClubConfigStore extends ChangeNotifier {
  ClubConfigStore(this._api);

  final ApiClient _api;

  ClubConfig? _config;
  ClubConfigStatus _status = ClubConfigStatus.loading;
  Object? _error;

  /// The config in force, or null when it has not been loaded successfully.
  /// Screens must render the blocking config error when this is null.
  ClubConfig? get config => _config;
  ClubConfigStatus get status => _status;
  Object? get error => _error;
  bool get loaded => _status == ClubConfigStatus.ready;

  /// Retries the load (the blocking error screen's only action).
  Future<void> load() async {
    _status = ClubConfigStatus.loading;
    _error = null;
    notifyListeners();
    try {
      final data = await _api.get('/club/');
      if (data is! Map) {
        throw const ClubConfigError('GET /club/ did not answer a JSON object');
      }
      _config = ClubConfig.fromJson(Map<String, dynamic>.from(data));
      _status = ClubConfigStatus.ready;
    } catch (e) {
      // Transport failure or broken contract — both are blocking and both
      // surface as the same explicit message. No defaults, ever.
      _config = null;
      _error = e is ClubConfigError ? e : const ClubConfigError();
      _status = ClubConfigStatus.failed;
    }
    notifyListeners();
  }
}
