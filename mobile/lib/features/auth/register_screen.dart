import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:padel_app/core/friendly_error.dart';
import 'package:padel_app/core/form_validation.dart';
import 'package:padel_app/core/widgets/password_field.dart';
import '../../core/api_client.dart';
import '../../core/category_catalog.dart';
import '../../core/models/club_config.dart';
import 'auth_state.dart';
import 'reset_screen.dart';
import 'verify_screen.dart';
import 'widgets/auth_scaffold.dart';

class RegisterScreen extends StatefulWidget {
  const RegisterScreen({super.key});

  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends State<RegisterScreen> {
  final _firstName = TextEditingController();
  final _lastName = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();
  DateTime? _birthDate;
  int? _skillLevelId;
  List<Map<String, dynamic>> _skillLevels = [];
  int? _categoryId;
  List<Map<String, dynamic>> _categories = [];
  Object? _categoriesError;
  Object? _skillLevelsError;
  bool _accepted = false;
  String? _firstNameError;
  String? _lastNameError;
  String? _emailError;
  String? _passwordError;

  @override
  void initState() {
    super.initState();
    _loadSkillLevels();
    _loadCategories();
  }

  /// A6: the shared CATEGORÍA catalog (same one tournaments and leagues use).
  /// Single source `GET /categories/` — a failed fetch is a VISIBLE error with
  /// retry and blocks the form. The selector is never silently hidden.
  Future<void> _loadCategories() async {
    final api = context.read<ApiClient>();
    try {
      final categories = await fetchCategories(api);
      if (!mounted) return;
      setState(() {
        _categories = categories;
        _categoriesError = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _categories = [];
        _categoriesError = e;
      });
    }
  }

  /// Combo-box options come from the API so admins can edit them. A failed
  /// fetch fails visibly (error + retry) — the form never proceeds without
  /// the level selector.
  Future<void> _loadSkillLevels() async {
    try {
      final data = await context.read<ApiClient>().get('/auth/skill-levels/');
      final list = data is Map ? data['results'] : data;
      if (!mounted) return;
      setState(() {
        _skillLevels = [
          for (final item in (list as List<dynamic>? ?? []))
            Map<String, dynamic>.from(item as Map),
        ];
        _skillLevelsError = null;
        // A6: NO auto-select of the level — the user must choose explicitly.
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _skillLevels = [];
        _skillLevelsError = e;
      });
    }
  }

  @override
  void dispose() {
    _firstName.dispose();
    _lastName.dispose();
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _pickBirthDate() async {
    final config = context.read<ClubConfigStore>().config!;
    final now = DateTime.now();
    // I7: the age policy is the admin's `auth.min_age` — the picker only
    // offers birth dates that satisfy it. Nothing is invented here; the
    // earlier bound is a UI calendar bound (human lifespan), not a policy.
    final youngest = DateTime(now.year - config.minAge, now.month, now.day);
    final picked = await showDatePicker(
      context: context,
      initialDate: youngest,
      firstDate: DateTime(now.year - 120),
      lastDate: youngest,
    );
    if (picked != null) {
      setState(() => _birthDate = picked);
    }
  }

  void _toast(String message) {
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _submit() async {
    final l10n = AppLocalizations.of(context);
    // I5/I7/I11: the password policy, minimum age and consent version are
    // club config — a missing config blocks the form with an explicit error.
    final config = context.read<ClubConfigStore>().config;
    if (config == null) {
      _toast(friendlyErrorMessage(const ClubConfigError(), l10n));
      return;
    }
    // A6: the level and category selectors come from the API. When either
    // catalog failed to load the form fails visibly — it never registers an
    // account without the fields the malla requires.
    if (_skillLevelsError != null || _categoriesError != null) {
      _toast(friendlyErrorMessage(
        _skillLevelsError ?? _categoriesError!,
        l10n,
      ));
      return;
    }
    final firstErr =
        FormValidation.name(l10n, _firstName.text, label: l10n.firstName);
    final lastErr =
        FormValidation.name(l10n, _lastName.text, label: l10n.lastName);
    final emailErr = FormValidation.email(l10n, _email.text);
    // I5: the password policy comes from the club config, not a literal.
    final passErr = FormValidation.password(
      l10n,
      _password.text,
      minLength: config.passwordMinLength,
    );
    setState(() {
      _firstNameError = firstErr;
      _lastNameError = lastErr;
      _emailError = emailErr;
      _passwordError = passErr;
    });
    final firstBad = FormValidation.first([
      () => firstErr,
      () => lastErr,
      () => emailErr,
      () => passErr,
    ]);
    if (firstBad != null) {
      _toast(firstBad);
      return;
    }
    if (_birthDate == null) {
      _toast(l10n.birthDateRequired);
      return;
    }
    // I7: minimum age is the club's `auth.min_age` policy.
    final d = _birthDate!;
    final today = DateTime.now();
    var age = today.year - d.year;
    if (today.month < d.month ||
        (today.month == d.month && today.day < d.day)) {
      age--;
    }
    if (age < config.minAge) {
      _toast(l10n.ageNotAllowed(config.minAge));
      return;
    }
    // A6: with a published catalog, choosing NIVEL y CATEGORÍA is mandatory —
    // the signup flow asks for both, never silently skips either.
    if (_skillLevels.isNotEmpty && _skillLevelId == null) {
      _toast(l10n.skillLevelRequired);
      return;
    }
    if (_categories.isNotEmpty && _categoryId == null) {
      _toast(l10n.tournamentCategoryRequired);
      return;
    }
    if (!_accepted) {
      _toast(l10n.acceptTermsRequired);
      return;
    }
    final birth =
        '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
    final auth = context.read<AuthState>();
    final consentVersion = config.consentVersion;
    await auth.register(
      email: _email.text,
      password: _password.text,
      firstName: _firstName.text,
      lastName: _lastName.text,
      birthDate: birth,
      skillLevelId: _skillLevelId,
      categoryId: _categoryId,
      consentVersion: consentVersion,
    );
    if (!mounted) return;
    if (auth.hasError) {
      final msg = friendlyErrorMessage(auth.lastError!, l10n);
      final isDup = msg.contains('ya está registrado') ||
          msg.contains('already registered') ||
          msg.contains('ja està registrat') ||
          msg.contains('já está registrado') ||
          msg.contains('emailAlreadyExists');
      if (isDup) {
        // Existing account: send them to password recovery instead of a dead end.
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(l10n.emailAlreadyExists)),
        );
        Navigator.of(context).push(
          MaterialPageRoute<void>(
            builder: (_) => ResetScreen(
              initialEmail: _email.text.trim().toLowerCase(),
            ),
          ),
        );
        return;
      }
      _toast(msg);
      return;
    }
    _toast(l10n.codeSent);
    Navigator.of(context).pushReplacement(
      MaterialPageRoute<void>(
        builder: (_) => VerifyScreen(email: _email.text.trim().toLowerCase()),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return AuthScaffold(
      title: l10n.register,
      subtitle: l10n.registerSubtitle,
      appBarTitle: l10n.register,
      showBackButton: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TextField(
            controller: _firstName,
            textInputAction: TextInputAction.next,
            textCapitalization: TextCapitalization.words,
            onChanged: (_) => setState(() => _firstNameError = null),
            decoration: InputDecoration(
              labelText: l10n.firstName,
              errorText: _firstNameError,
              prefixIcon: const Icon(Icons.person_outline),
              border: const OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _lastName,
            textInputAction: TextInputAction.next,
            textCapitalization: TextCapitalization.words,
            onChanged: (_) => setState(() => _lastNameError = null),
            decoration: InputDecoration(
              labelText: l10n.lastName,
              errorText: _lastNameError,
              prefixIcon: const Icon(Icons.person_outline),
              border: const OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _email,
            keyboardType: TextInputType.emailAddress,
            textInputAction: TextInputAction.next,
            autofillHints: const [AutofillHints.email],
            onChanged: (_) => setState(() => _emailError = null),
            decoration: InputDecoration(
              labelText: l10n.email,
              errorText: _emailError,
              prefixIcon: const Icon(Icons.mail_outline),
              border: const OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 16),
          PasswordField(
            controller: _password,
            label: l10n.password,
            errorText: _passwordError,
            onChanged: (_) => setState(() => _passwordError = null),
            textInputAction: TextInputAction.next,
            onSubmitted: (_) => _pickBirthDate(),
          ),
          const SizedBox(height: 16),
          // Fecha de nacimiento
          InkWell(
            onTap: _pickBirthDate,
            borderRadius: BorderRadius.circular(8),
            child: InputDecorator(
              decoration: InputDecoration(
                labelText: l10n.birthDate,
                prefixIcon: const Icon(Icons.cake_outlined),
                border: const OutlineInputBorder(),
              ),
              child: Text(
                _birthDate == null
                    ? l10n.selectDate
                    : '${_birthDate!.day.toString().padLeft(2, '0')}/${_birthDate!.month.toString().padLeft(2, '0')}/${_birthDate!.year}',
                style: const TextStyle(fontSize: 16),
              ),
            ),
          ),
          const SizedBox(height: 16),
          // Nivel de juego — combo box, options editable in admin. A failed
          // catalog load fails visibly with retry (never an empty selector).
          if (_skillLevelsError != null)
            _FieldErrorBox(
              message: friendlyErrorMessage(_skillLevelsError!, l10n),
              onRetry: _loadSkillLevels,
            )
          else
            DropdownButtonFormField<int>(
              initialValue: _skillLevelId,
              isExpanded: true,
              decoration: InputDecoration(
                labelText: l10n.skillLevel,
                prefixIcon: const Icon(Icons.sports_tennis_outlined),
                border: const OutlineInputBorder(),
              ),
              items: [
                for (final level in _skillLevels)
                  DropdownMenuItem<int>(
                    value: level['id'] as int,
                    child: Text(
                      '${level['name']}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
              onChanged: (v) => setState(() => _skillLevelId = v),
            ),
          // A6: CATEGORÍA — shared catalog (torneos y ligas). Shown whenever
          // the admin published categories; a failed `GET /categories/` is a
          // visible blocking error with retry, never a hidden selector.
          if (_categoriesError != null) ...[
            const SizedBox(height: 16),
            _FieldErrorBox(
              message: friendlyErrorMessage(_categoriesError!, l10n),
              onRetry: _loadCategories,
            ),
          ] else if (_categories.isNotEmpty) ...[
            const SizedBox(height: 16),
            DropdownButtonFormField<int>(
              initialValue: _categoryId,
              isExpanded: true,
              decoration: InputDecoration(
                labelText: l10n.categoryLabel,
                prefixIcon: const Icon(Icons.emoji_events_outlined),
                border: const OutlineInputBorder(),
              ),
              items: [
                for (final category in _categories)
                  DropdownMenuItem<int>(
                    value: (category['id'] as num?)?.toInt(),
                    child: Text(
                      '${category['name']}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
              onChanged: (v) => setState(() => _categoryId = v),
            ),
          ],
          const SizedBox(height: 16),
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            value: _accepted,
            onChanged: (v) => setState(() => _accepted = v ?? false),
            title: Text(l10n.acceptTerms),
          ),
          Consumer<AuthState>(
            builder: (context, auth, _) {
              if (auth.hasError) {
                return Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Text(
                    friendlyErrorMessage(auth.lastError!, l10n),
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.error,
                    ),
                    textAlign: TextAlign.center,
                  ),
                );
              }
              return const SizedBox.shrink();
            },
          ),
          Consumer<AuthState>(
            builder: (context, auth, _) => FilledButton(
              onPressed: auth.loading ? null : _submit,
              style: FilledButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 16),
              ),
              child: auth.loading
                  ? const SizedBox(
                      height: 20,
                      width: 20,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : Text(l10n.registerButton),
            ),
          ),
        ],
      ),
    );
  }
}

/// Inline error + retry for a catalog that failed to load: the form must
/// fail visibly (rule: no silent degradation), with the only useful action.
class _FieldErrorBox extends StatelessWidget {
  const _FieldErrorBox({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        border: Border.all(color: scheme.error),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(message, style: TextStyle(color: scheme.error, fontSize: 14)),
          const SizedBox(height: 8),
          OutlinedButton(
            onPressed: onRetry,
            child: Text(AppLocalizations.of(context).retry),
          ),
        ],
      ),
    );
  }
}
