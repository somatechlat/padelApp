import 'package:intl/intl.dart';

import 'package:padel_app/core/friendly_error.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';

/// "18:00:00" -> "18:00"
String timeShort(String? iso) {
  if (iso == null || iso.isEmpty) return '';
  final parts = iso.split(':');
  if (parts.length < 2) return iso;
  return '${parts[0]}:${parts[1]}';
}

/// "2026-08-14" -> localized short date
String dateShort(AppLocalizations l10n, String? iso) {
  final parsed = DateTime.tryParse(iso ?? '');
  if (parsed == null) return iso ?? '';
  return DateFormat('d MMM', l10n.localeName).format(parsed);
}

/// "2026-08-14 18:00" (or `T`-separated ISO) -> localized date and time.
String dateTimeShort(AppLocalizations l10n, String? iso) {
  final parsed = DateTime.tryParse(iso ?? '');
  if (parsed == null) return iso ?? '';
  return DateFormat('d MMM · HH:mm', l10n.localeName).format(parsed);
}

/// Renders an amount with the club's currency symbol.
///
/// The symbol comes from `ClubConfig` (admin → API); it is passed in so this
/// helper stays pure. Use `ClubConfig.money` when the config is at hand.
/// Money always renders with two decimals ("$32.00", never "$32" or "$32.0").
String formatMoney(Object? amount, String symbol) {
  final text = '$amount';
  final value = num.tryParse(text);
  if (value == null) return '$symbol$text';
  return '$symbol${value.toStringAsFixed(2)}';
}

/// Strict money parse for API values. A missing or unparseable amount is a
/// contract violation — never substituted with 0 (that would invent prices).
double parseMoneyOrThrow(Object? raw) {
  final value = double.tryParse('${raw ?? ''}'.trim());
  if (value == null || value < 0) {
    throw const ContractViolation('money value missing or malformed');
  }
  return value;
}

/// A byte limit as a friendly MB label: 5242880 -> "5", 512000 -> "0.5".
/// Used for the admin-driven upload limit text — never a hardcoded size.
String mbLabel(int bytes) {
  final mb = bytes / (1024 * 1024);
  return mb == mb.roundToDouble()
      ? mb.round().toString()
      : mb.toStringAsFixed(1);
}

/// B4: `location` is frequently admin garbage ("Cancha 2"). Returns the value
/// only when it carries real information, and `null` to hide the field.
String? cleanLocation(String? raw) {
  final v = (raw ?? '').trim();
  if (v.isEmpty) return null;
  final lower = v.toLowerCase();
  // Court-number placeholders ("Cancha 2", "cancha n.º 3", "Court 1").
  if (RegExp(r'^(cancha|court|pista|corte)\s*(n\.?º?\s*)?\d*$').hasMatch(lower)) {
    return null;
  }
  return v;
}

/// Date + time range for a feed card ("12 dic · 18:00 – 20:00").
///
/// Tolerant to both shapes the app receives: the feed contract
/// (`date` + `start_time` + `end_time`) and legacy ISO datetimes.
String feedWhenLabel(
  AppLocalizations l10n, {
  required String date,
  required String startTime,
  required String endTime,
}) {
  final startDt = DateTime.tryParse(startTime);
  final startIsDateTime = startDt != null && startTime.contains('-');
  final dateDt = DateTime.tryParse(date);
  final dateLabel =
      dateDt != null ? dateShort(l10n, date) : (date.length > 10 ? '' : date);

  String timeLabel(String raw) {
    if (raw.isEmpty) return '';
    final dt = DateTime.tryParse(raw);
    if (dt != null && raw.contains('-')) {
      return '${dt.hour.toString().padLeft(2, '0')}:'
          '${dt.minute.toString().padLeft(2, '0')}';
    }
    return timeShort(raw);
  }

  final startLabel = startIsDateTime ? timeLabel(startTime) : timeLabel(startTime);
  final endLabel = timeLabel(endTime);

  final parts = <String>[
    if (dateLabel.isNotEmpty) dateLabel,
    if (startLabel.isNotEmpty && endLabel.isNotEmpty && endLabel != startLabel)
      '$startLabel – $endLabel'
    else if (startLabel.isNotEmpty)
      startLabel,
  ];
  return parts.join(' · ');
}

/// Human-friendly relative time for notifications.
String relativeTime(AppLocalizations l10n, String? iso) {
  final parsed = DateTime.tryParse(iso ?? '');
  if (parsed == null) return '';
  final diff = DateTime.now().difference(parsed);
  if (diff.inMinutes < 1) return l10n.timeNow;
  if (diff.inHours < 1) return l10n.timeAgoMinutes(diff.inMinutes);
  if (diff.inDays < 1) return l10n.timeAgoHours(diff.inHours);
  if (diff.inDays == 1) return l10n.timeYesterday;
  if (diff.inDays < 7) return l10n.timeAgoDays(diff.inDays);
  return DateFormat('d MMM yyyy', l10n.localeName).format(parsed);
}
