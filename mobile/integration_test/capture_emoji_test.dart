import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';

import 'package:padel_app/main.dart' as app;

/// B10 emoji palette — visual verification of color-emoji rendering.
///
/// The iOS 26.3 simulator runtime ships a broken AppleColorEmoji
/// (flutter/flutter#183828); the app bundles a COLR fallback font so emojis
/// render everywhere. This capture proves the palette draws in color.
///
///   SCREENSHOT_DIR=/tmp/shots flutter drive \
///     --driver=test_driver/integration_test.dart \
///     --target=integration_test/capture_emoji_test.dart \
///     --dart-define=API_BASE_URL=https://app.andespadelclub.com/api \
///     --dart-define=SKIP_PUSH_PROMPT=true \
///     -d "SIMULATOR_UDID"
void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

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

  testWidgets('emoji palette renders in color', (tester) async {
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

    // Profile tab → change-request screen.
    await tester.tap(find.byTooltip('Perfil'), warnIfMissed: false);
    await settle(tester);
    await tester.tap(find.textContaining('Solicitar cambio'), warnIfMissed: false);
    await settle(tester);
    await snap(tester, 'e01-change-request');

    // Open the emoji palette (B10).
    await tester.tap(find.byIcon(Icons.emoji_emotions_outlined), warnIfMissed: false);
    await settle(tester);
    await snap(tester, 'e02-emoji-palette');
  });
}
