import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';

import 'package:padel_app/main.dart' as app;

/// Visual proof of the signup contract (operator, 2026-12-17):
///   1. the register flow ASKS FOR both Nivel de juego and Categoría (required)
///   2. Profile Settings shows exactly what the user chose at registration
///
/// Two acts, because login requires email verification (the code is emailed):
///
///   # act 1 — register through the real UI (lands on the verify screen)
///   REG_STEP=register REG_EMAIL=... REG_PASSWORD=... flutter drive ...
///
///   # (orchestrator verifies the account, then:)
///
///   # act 2 — log in with those same credentials, open profile, assert the
///   # level/category chosen at signup are displayed
///   REG_STEP=profile REG_EMAIL=... REG_PASSWORD=... flutter drive ...
void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  const step = String.fromEnvironment('REG_STEP', defaultValue: 'register');
  const email =
      String.fromEnvironment('REG_EMAIL', defaultValue: 'registro_ui@andespadelclub.com');
  const password =
      String.fromEnvironment('REG_PASSWORD', defaultValue: 'Andes12345!');

  Future<void> snap(WidgetTester tester, String name) async {
    await tester.pump(const Duration(seconds: 2));
    await binding.takeScreenshot(name);
    // ignore: avoid_print
    print('SNAPSHOT $name');
  }

  Future<void> ensureLoggedOut(WidgetTester tester) async {
    final onShell = find.byType(NavigationBar).evaluate().isNotEmpty;
    if (!onShell) return;
    // Profile tab -> "Cerrar sesión".
    final tabs = find.descendant(
      of: find.byType(NavigationBar),
      matching: find.byType(NavigationDestination),
    );
    await tester.tap(tabs.at(4));
    await tester.pumpAndSettle(const Duration(seconds: 2));
    final logout = find.textContaining('Cerrar sesión');
    if (logout.evaluate().isNotEmpty) {
      await tester.ensureVisible(logout.first);
      await tester.tap(logout.first, warnIfMissed: false);
      await tester.pumpAndSettle(const Duration(seconds: 3));
    }
  }

  testWidgets('signup level/category contract', (tester) async {
    app.main();
    await tester.pump(const Duration(seconds: 4));
    await tester.pumpAndSettle(const Duration(seconds: 3));
    await ensureLoggedOut(tester);

    if (step == 'register') {
      // ── act 1: the register form asks for Nivel AND Categoría ──────────
      final toSignup = find.textContaining('Regístrate');
      await tester.ensureVisible(toSignup.first);
      await tester.tap(toSignup.first, warnIfMissed: false);
      await tester.pumpAndSettle(const Duration(seconds: 2));
      await snap(tester, 'r01-register-form');

      await tester.enterText(find.byType(TextField).at(0), 'Prueba');
      await tester.enterText(find.byType(TextField).at(1), 'Registro');
      await tester.enterText(find.byType(TextField).at(2), email);
      await tester.enterText(find.byType(TextField).at(3), password);

      // Birth date: the picker opens on a valid date, confirm it. The
      // confirm button is a TextButton in the dialog — locale labels vary
      // ("ACEPTAR", "Guardar"), so tap the dialog's last TextButton.
      final birth = find.textContaining('Fecha de nacimiento');
      await tester.ensureVisible(birth.first);
      await tester.tap(birth.first, warnIfMissed: false);
      await tester.pumpAndSettle(const Duration(seconds: 2));
      final dialogBtns = find.descendant(
        of: find.byType(DatePickerDialog),
        matching: find.byType(TextButton),
      );
      if (dialogBtns.evaluate().isNotEmpty) {
        await tester.tap(dialogBtns.last, warnIfMissed: false);
      } else {
        for (final label in ['ACEPTAR', 'Aceptar', 'OK', 'GUARDAR', 'Guardar']) {
          final btn = find.text(label);
          if (btn.evaluate().isNotEmpty) {
            await tester.tap(btn.first, warnIfMissed: false);
            break;
          }
        }
      }
      await tester.pumpAndSettle(const Duration(seconds: 2));

      // Nivel de juego (required) -> "Intermedio".
      final dropdowns = find.byType(DropdownButtonFormField<int>);
      await tester.ensureVisible(dropdowns.first);
      await tester.tap(dropdowns.first);
      await tester.pumpAndSettle(const Duration(seconds: 1));
      if (find.text('Intermedio').evaluate().isEmpty) {
        // The form-field tap can miss; try the inner DropdownButton.
        final inner = find.byType(DropdownButton<int>);
        if (inner.evaluate().isNotEmpty) {
          await tester.tap(inner.first);
          await tester.pumpAndSettle(const Duration(seconds: 1));
        }
      }
      await tester.tap(find.text('Intermedio').last, warnIfMissed: false);
      await tester.pumpAndSettle(const Duration(seconds: 1));

      // Categoría (required) -> "Segunda".
      await tester.tap(find.byType(DropdownButtonFormField<int>).at(1));
      await tester.pumpAndSettle(const Duration(seconds: 1));
      if (find.text('Segunda').evaluate().isEmpty) {
        final inner = find.byType(DropdownButton<int>);
        if (inner.evaluate().isNotEmpty) {
          await tester.tap(inner.first);
          await tester.pumpAndSettle(const Duration(seconds: 1));
        }
      }
      await tester.tap(find.text('Segunda').last, warnIfMissed: false);
      await tester.pumpAndSettle(const Duration(seconds: 1));
      await snap(tester, 'r02-register-filled');

      final terms = find.textContaining('Acepto los términos');
      await tester.ensureVisible(terms.first);
      await tester.tap(terms.first, warnIfMissed: false);
      await tester.pump(const Duration(seconds: 1));

      // The AppBar title also says "Crear cuenta" — target the BUTTON only.
      final submit = find.widgetWithText(FilledButton, 'Crear cuenta');
      final submitTarget = submit.evaluate().isNotEmpty
          ? submit
          : find.widgetWithText(ElevatedButton, 'Crear cuenta');
      await tester.ensureVisible(submitTarget.first);
      await tester.pump(const Duration(seconds: 1));
      await tester.tap(submitTarget.first, warnIfMissed: false);
      await tester.pump(const Duration(seconds: 5));
      await tester.pumpAndSettle(const Duration(seconds: 3));
      // Registration posts skill_level + category_id and lands on the
      // verification screen ("Código enviado").
      await snap(tester, 'r03-after-signup-verify');
      return;
    }

    // ── act 2: log in, open profile, the signup values are there ─────────
    final fields = find.byType(TextField);
    if (fields.evaluate().isNotEmpty) {
      await tester.enterText(fields.at(0), email);
      await tester.enterText(fields.at(1), password);
      final filled = find.widgetWithText(FilledButton, 'Entrar');
      final target = filled.evaluate().isNotEmpty
          ? filled
          : find.widgetWithText(ElevatedButton, 'Entrar');
      await tester.ensureVisible(target);
      await tester.tap(target, warnIfMissed: false);
      await tester.pump(const Duration(seconds: 8));
      await tester.pumpAndSettle(const Duration(seconds: 4));
    }

    final tabs = find.descendant(
      of: find.byType(NavigationBar),
      matching: find.byType(NavigationDestination),
    );
    await tester.tap(tabs.at(4));
    await tester.pumpAndSettle(const Duration(seconds: 3));
    await snap(tester, 'r10-profile-settings');

    // The level and category chosen at signup MUST be visible.
    expect(find.text('Intermedio'), findsWidgets,
        reason: 'profile settings must show the skill level from signup');
    expect(find.text('Segunda'), findsWidgets,
        reason: 'profile settings must show the category from signup');
    await snap(tester, 'r11-profile-level-category');
  });
}
