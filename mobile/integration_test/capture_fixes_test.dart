import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';

import 'package:padel_app/main.dart' as app;

/// Visual verification of the operator's fix list (2026-12-17), against the
/// LIVE API:
///   C13 — the booking price breakdown must wrap, never be cut
///   B13 — level + category under "jugadores" on event cards
///   B14 — "YA NO ME APUNTO" once signed up
///   A4  — the level-mismatch notice + change-request button
///   B10 — the emoji picker on the change-request screen
///
///   SCREENSHOT_DIR=/tmp/shots flutter drive \
///     --driver=test_driver/integration_test.dart \
///     --target=integration_test/capture_fixes_test.dart \
///     --dart-define=API_BASE_URL=https://app.andespadelclub.com/api \
///     --dart-define=SKIP_PUSH_PROMPT=true \
///     -d "SIMULATOR_UDID"
void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  // Host env vars never reach the simulator: credentials are compiled in
  // via --dart-define and fall back to the public test account.
  const email =
      String.fromEnvironment('E2E_EMAIL', defaultValue: 'cliente@andespadelclub.com');
  const password =
      String.fromEnvironment('E2E_PASSWORD', defaultValue: 'Andes12345!');

  Future<void> snap(WidgetTester tester, String name) async {
    await tester.pump(const Duration(seconds: 2));
    await binding.takeScreenshot(name);
    // ignore: avoid_print
    print('SNAPSHOT $name');
  }

  /// Frames, not pumpAndSettle: push init on the simulator leaves a live
  /// animation and pumpAndSettle times out.
  Future<void> settle(WidgetTester tester) async {
    for (var i = 0; i < 12; i++) {
      await tester.pump(const Duration(milliseconds: 300));
    }
  }

  testWidgets('fixes: breakdown, level/category, join, emojis', (tester) async {
    app.main();
    await tester.pump(const Duration(seconds: 4));
    await settle(tester);

    final hasForm = find.byType(TextField).evaluate().isNotEmpty;
    if (hasForm) {
      await tester.enterText(find.byType(TextField).at(0), email);
      await tester.enterText(find.byType(TextField).at(1), password);
      final filled = find.widgetWithText(FilledButton, 'Entrar');
      final target =
          filled.evaluate().isNotEmpty ? filled : find.widgetWithText(ElevatedButton, 'Entrar');
      await tester.ensureVisible(target);
      await settle(tester);
      await tester.tap(target, warnIfMissed: false);
      await tester.pump(const Duration(seconds: 12));
      await settle(tester);
    }

    // ── J4/J3: home scrolled to the big RESERVA AHORA + Fotos del Club ──
    final scrollables = find.byType(Scrollable);
    if (scrollables.evaluate().isNotEmpty) {
      await tester.drag(scrollables.first, const Offset(0, -900));
      await settle(tester);
      await tester.drag(scrollables.first, const Offset(0, -900));
      await settle(tester);
      await snap(tester, 'f05-home-gallery');
      // Tap the first gallery photo to open the full-screen viewer (J3).
      final img = find.byType(Image);
      if (img.evaluate().length > 1) {
        await tester.tap(img.last, warnIfMissed: false);
        await settle(tester);
        await snap(tester, 'f06-photo-viewer');
        final close = find.byIcon(Icons.close);
        if (close.evaluate().isNotEmpty) {
          await tester.tap(close.first, warnIfMissed: false);
          await settle(tester);
        }
      }
      // Back to the top for the wizard steps.
      await tester.drag(scrollables.first, const Offset(0, 1800));
      await settle(tester);
    }

    // ── C13: booking wizard — the breakdown must be readable ────────────
    final reserve = find.textContaining('RESERVA AHORA');
    if (reserve.evaluate().isNotEmpty) {
      await tester.ensureVisible(reserve.first);
      await tester.pump(const Duration(seconds: 1));
      await tester.tap(reserve.first, warnIfMissed: false);
      await tester.pump(const Duration(seconds: 3));
      await settle(tester);
      await snap(tester, 'f10-wizard-step1');

      // Walk the wizard: pick the first court + first free start time so a
      // quoted breakdown (C13) is on screen.
      for (final label in ['Cancha 1', 'Cancha 2', 'Cancha']) {
        final court = find.textContaining(label);
        if (court.evaluate().isNotEmpty) {
          await tester.tap(court.first, warnIfMissed: false);
          await settle(tester);
          break;
        }
      }
      await snap(tester, 'f11-wizard-court');

      // Next / continue buttons differ per step — try the visible CTAs.
      for (final label in ['Siguiente', 'Continuar', 'Confirmar']) {
        final btn = find.textContaining(label);
        if (btn.evaluate().isNotEmpty) {
          await tester.ensureVisible(btn.first);
          await tester.pump(const Duration(seconds: 1));
          await tester.tap(btn.first, warnIfMissed: false);
          await tester.pump(const Duration(seconds: 3));
          await settle(tester);
          await snap(tester, 'f12-wizard-${label.toLowerCase()}');
        }
      }
      // Back to home.
      for (var i = 0; i < 3; i++) {
        final back = find.byTooltip('Back').evaluate().isNotEmpty
            ? find.byTooltip('Back')
            : find.byType(BackButton);
        if (back.evaluate().isNotEmpty) {
          await tester.tap(back.first, warnIfMissed: false);
          await settle(tester);
        }
      }
    }

    // ── B13/B14/A4: events tab ─────────────────────────────────────────
    final eventsTab = find.descendant(
      of: find.byType(NavigationBar),
      matching: find.byType(NavigationDestination),
    );
    await tester.tap(eventsTab.at(2));
    await settle(tester);
    await snap(tester, 'f20-events-cards');

    // First "Me apunto"/"Apuntarme" on screen: exercises A4 + B14.
    for (final label in ['Me apunto', 'Apuntarme', 'Apuntar']) {
      final join = find.textContaining(label);
      if (join.evaluate().isNotEmpty) {
        await tester.ensureVisible(join.first);
        await tester.pump(const Duration(seconds: 1));
        await tester.tap(join.first, warnIfMissed: false);
        await tester.pump(const Duration(seconds: 2));
        await settle(tester);
        await snap(tester, 'f21-join-flow');
        // If a category dialog appeared, cancel it — the capture is about
        // what the screens look like, not about mutating prod state.
        final cancel = find.textContaining('Cancelar');
        if (cancel.evaluate().isNotEmpty) {
          await tester.tap(cancel.first, warnIfMissed: false);
          await settle(tester);
        }
        break;
      }
    }

    // ── B10: change-request screen with the emoji picker ───────────────
    final profileTab = find.descendant(
      of: find.byType(NavigationBar),
      matching: find.byType(NavigationDestination),
    );
    await tester.tap(profileTab.at(4));
    await settle(tester);
    final request = find.textContaining('Solicitar cambio');
    if (request.evaluate().isNotEmpty) {
      await tester.ensureVisible(request.first);
      await tester.pump(const Duration(seconds: 1));
      await tester.tap(request.first, warnIfMissed: false);
      await settle(tester);
      await snap(tester, 'f30-change-request');

      // The emoji button lives at the end of the reason field.
      final emojiBtn = find.byIcon(Icons.emoji_emotions_outlined);
      if (emojiBtn.evaluate().isNotEmpty) {
        await tester.tap(emojiBtn.first, warnIfMissed: false);
        await settle(tester);
        await snap(tester, 'f31-emoji-palette');
      } else {
        // ignore: avoid_print
        print('EMOJI_BUTTON_MISSING');
      }
    }
  });
}
