import 'package:padel_app/core/l10n/app_localizations.dart';

/// Shared field validation for every form in the app.
/// Always show a specific, localized message — never silent submit.
class FormValidation {
  static final _emailRe = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');

  static String? email(AppLocalizations l10n, String? value) {
    final v = (value ?? '').trim();
    if (v.isEmpty) return l10n.emailRequired;
    if (!_emailRe.hasMatch(v)) return l10n.emailInvalid;
    return null;
  }

  /// I5: the minimum length is a club policy (`auth.password_min_length`),
  /// not a literal — callers must pass it from `ClubConfig`. There is no
  /// default on purpose: a missing config is a blocking error, not a value
  /// to invent here.
  static String? password(AppLocalizations l10n, String? value,
      {required int minLength}) {
    final v = value ?? '';
    if (v.isEmpty) return l10n.passwordRequired;
    if (v.length < minLength) return l10n.passwordTooShortMin(minLength);
    return null;
  }

  static String? code(AppLocalizations l10n, String? value) {
    final v = (value ?? '').trim();
    if (v.isEmpty) return l10n.codeRequired;
    if (v.length != 6 || int.tryParse(v) == null) return l10n.codeInvalid;
    return null;
  }

  static String? name(AppLocalizations l10n, String? value, {String? label}) {
    final v = (value ?? '').trim();
    if (v.isEmpty) {
      return label == null
          ? l10n.fieldRequired
          : l10n.fieldRequiredNamed(label);
    }
    if (v.length < 2) return l10n.fieldTooShort;
    return null;
  }

  /// Returns the first error among [checks], or null when all pass.
  static String? first(List<String? Function()> checks) {
    for (final check in checks) {
      final err = check();
      if (err != null) return err;
    }
    return null;
  }
}
