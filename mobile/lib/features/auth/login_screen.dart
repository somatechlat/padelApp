import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:padel_app/core/friendly_error.dart';
import 'package:padel_app/core/form_validation.dart';
import 'package:padel_app/core/models/club_config.dart';
import 'package:padel_app/core/widgets/password_field.dart';
import '../../core/push_notification_service.dart';
import 'auth_state.dart';
import 'reset_screen.dart';
import 'register_screen.dart';
import 'widgets/auth_scaffold.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  String? _emailError;
  String? _passwordError;

  /// D1: RECORDARME — explicit opt-in to a session that never expires until
  /// the user logs out. Unchecked keeps today's 7-day behaviour.
  bool _rememberMe = false;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }


  Future<void> _registerPushSafely(PushNotificationService pushService) async {
    try {
      await pushService
          .registerToken()
          .timeout(const Duration(seconds: 20));
    } catch (_) {
      // Push is best-effort: a missing or slow token must not surface to the
      // user or block anything. The app works with notifications disabled.
    }
  }

  void _toast(String message) {
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _submit() async {
    final l10n = AppLocalizations.of(context);
    // I5: the password policy is club config, not a literal. A missing config
    // blocks the form with an explicit error — never a hardcoded minimum.
    final config = context.read<ClubConfigStore>().config;
    if (config == null) {
      _toast(friendlyErrorMessage(const ClubConfigError(), l10n));
      return;
    }
    final emailErr = FormValidation.email(l10n, _email.text);
    final passErr = FormValidation.password(
      l10n,
      _password.text,
      minLength: config.passwordMinLength,
    );
    setState(() {
      _emailError = emailErr;
      _passwordError = passErr;
    });
    if (emailErr != null || passErr != null) {
      _toast(emailErr ?? passErr!);
      return;
    }
    final auth = context.read<AuthState>();
    final pushService = context.read<PushNotificationService>();
    final nav = Navigator.of(context);
    await auth.login(
      _email.text.trim(),
      _password.text,
      rememberMe: _rememberMe,
    );
    if (!mounted) return;
    if (auth.authenticated) {
      // Navigate first. Registering the FCM token is a network call to
      // Firebase that can hang (it waits on APNs), and awaiting it here left
      // the user on a blank screen after tapping Entrar. Push is an optional
      // channel — it must never gate entry to the app.
      nav.pushNamedAndRemoveUntil('/shell', (route) => false);
      unawaited(_registerPushSafely(pushService));
      return;
    }
    // Wrong password / locked / unverified — always a specific message.
    if (auth.lastError != null) {
      final msg = friendlyErrorMessage(auth.lastError!, l10n);
      // Highlight the field that is wrong when we know.
      final lower = msg.toLowerCase();
      setState(() {
        if (lower.contains('credencial') ||
            lower.contains('contrase') ||
            lower.contains('password')) {
          _passwordError = msg;
          _emailError = null;
        } else if (lower.contains('email') && !lower.contains('verifica')) {
          _emailError = msg;
          _passwordError = null;
        } else {
          _passwordError = msg;
        }
      });
      _toast(msg);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return AuthScaffold(
      title: l10n.login,
      subtitle: l10n.loginSubtitle,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TextField(
            controller: _email,
            keyboardType: TextInputType.emailAddress,
            autofillHints: const [AutofillHints.email],
            textInputAction: TextInputAction.next,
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
            onSubmitted: (_) => _submit(),
          ),
          // D1: RECORDARME — session stays alive until an explicit logout.
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            value: _rememberMe,
            onChanged: (v) => setState(() => _rememberMe = v ?? false),
            title: Text(l10n.rememberMe),
          ),
          const SizedBox(height: 4),
          Align(
            alignment: Alignment.centerRight,
            child: TextButton(
              onPressed: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => const ResetScreen(),
                  ),
                );
              },
              child: Text(l10n.forgotPassword),
            ),
          ),
          const SizedBox(height: 8),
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
                  : Text(l10n.loginButton),
            ),
          ),
          const SizedBox(height: 16),
          Wrap(
            alignment: WrapAlignment.center,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(l10n.noAccount),
              TextButton(
                onPressed: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => const RegisterScreen(),
                    ),
                  );
                },
                child: Text(l10n.registerLink),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
