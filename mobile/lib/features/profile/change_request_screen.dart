import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/friendly_error.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/emoji_picker_button.dart';

/// A3: form where the user writes a REASON to change their level/category and
/// it reaches the admin. Posted to `POST /auth/change-requests/` — the single
/// canonical path. A wrong path or a rejection surfaces as a visible error
/// (rule: no alternate mounts, no swallowed failures).
class ChangeRequestScreen extends StatefulWidget {
  const ChangeRequestScreen({super.key});

  @override
  State<ChangeRequestScreen> createState() => _ChangeRequestScreenState();
}

class _ChangeRequestScreenState extends State<ChangeRequestScreen> {
  final TextEditingController _reason = TextEditingController();
  String? _error;
  bool _submitting = false;
  bool _sent = false;

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final l10n = AppLocalizations.of(context);
    final reason = _reason.text.trim();
    if (reason.isEmpty) {
      setState(() => _error = l10n.changeRequestRequired);
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    final api = context.read<ApiClient>();
    try {
      await api.post('/auth/change-requests/', data: {'reason': reason});
      if (!mounted) return;
      setState(() {
        _submitting = false;
        _sent = true;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(l10n.changeRequestSent)),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _submitting = false;
        _error = friendlyErrorMessage(e, l10n);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.changeRequestTitle)),
      body: ListView(
        padding: const EdgeInsets.all(AppSpacing.md),
        children: [
          Text(
            l10n.changeRequestReasonHint,
            style: Theme.of(context).textTheme.bodyMedium,
          ),
          const SizedBox(height: AppSpacing.md),
          TextField(
            controller: _reason,
            maxLines: 5,
            maxLength: 500,
            textCapitalization: TextCapitalization.sentences,
            onChanged: (_) => setState(() => _error = null),
            decoration: InputDecoration(
              labelText: l10n.changeRequestReason,
              hintText: l10n.changeRequestReasonHint,
              border: const OutlineInputBorder(),
              // B10: emoji picker at the end of the field.
              suffixIcon: EmojiPickerButton(controller: _reason),
            ),
          ),
          if (_error != null) ...[
            const SizedBox(height: AppSpacing.sm),
            Text(
              _error!,
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          ],
          const SizedBox(height: AppSpacing.lg),
          FilledButton(
            onPressed: (_submitting || _sent) ? null : _submit,
            child: _submitting
                ? const SizedBox(
                    height: 20,
                    width: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : Text(l10n.changeRequestSubmit),
          ),
        ],
      ),
    );
  }
}

/// A4: backend refused the signup with `level_mismatch`. Show the operator's
/// exact guidance and offer the A3 change-request flow — never auto-upgrade.
Future<void> showLevelMismatchDialog(BuildContext context) async {
  final l10n = AppLocalizations.of(context);
  await showDialog<void>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: Text(l10n.changeRequestTitle),
      content: Text(l10n.levelMismatchMessage),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(dialogContext).pop(),
          child: Text(l10n.cancel),
        ),
        FilledButton(
          onPressed: () {
            Navigator.of(dialogContext).pop();
            Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => const ChangeRequestScreen(),
              ),
            );
          },
          child: Text(l10n.requestChange),
        ),
      ],
    ),
  );
}

/// True when the API rejected a signup with `level_mismatch` (A4).
bool isLevelMismatch(Object error) {
  if (error is! DioException) return false;
  final data = error.response?.data;
  if (data is Map) {
    final code = '${data['code'] ?? data['error_code'] ?? ''}';
    if (code.contains('level_mismatch')) return true;
    for (final key in const ['detail', 'message', 'error']) {
      final v = data[key];
      if (v is String && v.contains('level_mismatch')) return true;
    }
  }
  return false;
}
