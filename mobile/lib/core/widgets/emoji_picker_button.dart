import 'package:flutter/material.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';

import '../theme/app_theme.dart';

/// Curated emoji palette — sports, celebration and everyday reactions.
const List<String> kEmojiPalette = [
  '😀', '😄', '😅', '😂', '🙂', '😉', '😍', '😎',
  '🥳', '🤩', '🤝', '👍', '👏', '🙌', '💪', '🙏',
  '❤️', '🔥', '⭐', '🎉', '🏆', '🥇', '🎾', '😃',
  '⚡', '✨', '☀️', '🌙', '💪', '🚀', '💯', '❗',
  '✅', '❌', '⏰', '📅', '📍', '💰', '🎁', '🎯',
];

/// Twemoji asset file name for an emoji string: lowercase hex code points
/// joined with '-', with VS-16 (U+FE0F) dropped (Twemoji omits it).
String _assetName(String emoji) => emoji
    .runes
    .map((c) => c.toRadixString(16))
    .where((hex) => hex != 'fe0f')
    .join('-');

/// B10: emoji button shown at the end of free-text fields. Opens a small
/// palette and inserts the picked emoji at the cursor position — the app has
/// no event-creation forms of its own, so this is wired where users type
/// descriptive text (the level/category change-request reason).
///
/// The palette shows bundled Twemoji artwork (CC-BY 4.0, see
/// THIRD_PARTY_NOTICES.md) so it displays in color even where the platform
/// cannot draw color emoji (the iOS 26.3 simulator runtime ships a broken
/// AppleColorEmoji — flutter/flutter#183828). The inserted character is the
/// real emoji, rendered with the device's native color-emoji font.
class EmojiPickerButton extends StatelessWidget {
  const EmojiPickerButton({
    super.key,
    required this.controller,
    this.label,
  });

  final TextEditingController controller;

  /// Tooltip / semantics label. Defaults to the localized "Insertar emoji".
  final String? label;

  Future<void> _openPalette(BuildContext context) async {
    final emoji = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(
          label ?? AppLocalizations.of(context).emojiInsert,
          style: const TextStyle(fontSize: 16),
        ),
        contentPadding: const EdgeInsets.fromLTRB(
            AppSpacing.md, AppSpacing.sm, AppSpacing.md, AppSpacing.md),
        content: SizedBox(
          width: 320,
          child: GridView.count(
            crossAxisCount: 8,
            shrinkWrap: true,
            mainAxisSpacing: 4,
            crossAxisSpacing: 4,
            children: [
              for (final e in kEmojiPalette.toSet())
                InkWell(
                  borderRadius: BorderRadius.circular(8),
                  onTap: () => Navigator.of(dialogContext).pop(e),
                  child: Center(
                    child: Image.asset(
                      'assets/images/emoji/${_assetName(e)}.png',
                      width: 28,
                      height: 28,
                      errorBuilder: (_, __, ___) => Text(
                        e,
                        style: const TextStyle(fontSize: 22),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
    if (emoji == null) return;
    final text = controller.text;
    final selection = controller.selection;
    final base = selection.isValid
        ? selection.baseOffset.clamp(0, text.length)
        : text.length;
    final end = selection.isValid
        ? selection.extentOffset.clamp(0, text.length)
        : text.length;
    final next = text.replaceRange(base < end ? base : end, base > end ? base : end, emoji);
    controller.value = TextEditingValue(
      text: next,
      selection: TextSelection.collapsed(offset: base + emoji.length),
    );
  }

  @override
  Widget build(BuildContext context) {
    return IconButton(
      tooltip: label ?? AppLocalizations.of(context).emojiInsert,
      icon: const Icon(Icons.emoji_emotions_outlined),
      onPressed: () => _openPalette(context),
    );
  }
}
