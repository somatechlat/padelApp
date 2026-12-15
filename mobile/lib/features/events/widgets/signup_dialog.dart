import 'package:flutter/material.dart';
import 'package:padel_app/core/friendly_error.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';

import '../../../core/theme/app_theme.dart';

/// Result of the shared signup dialog.
typedef SignupResult = ({String partnerName, int? categoryId});

/// Shared "me apunto / inscribirme" dialog for torneos AND ligas (B2).
///
/// When the event HAS categories the selector is REQUIRED — the confirm
/// button refuses to close the dialog without one. Per the malla the selector
/// is hidden only when the event has no categories at all, in which case
/// nothing is sent. Partner name is optional per flow (tournaments ask for it).
Future<SignupResult?> showSignupDialog(
  BuildContext context, {
  required AppLocalizations l10n,
  required List<Map<String, dynamic>> categories,
  bool askPartner = true,
}) {
  return showDialog<SignupResult>(
    context: context,
    builder: (dialogContext) => _SignupDialog(
      l10n: l10n,
      categories: categories,
      askPartner: askPartner,
    ),
  );
}

/// The categories an event offers (B1b: the admin's multi-select from the
/// shared catalog).
///
/// Contract: tournament/league payloads carry `categories` — a list of
/// `{id, name}` rows, possibly empty. A missing or malformed key is a
/// contract violation ([ContractViolation]): the signup form fails visibly
/// instead of guessing or silently hiding the selector.
List<Map<String, dynamic>> eventCategories(Map<String, dynamic> event) {
  final raw = event['categories'];
  if (raw is! List) {
    throw const ContractViolation('event payload missing categories');
  }
  final rows = <Map<String, dynamic>>[];
  for (final c in raw) {
    if (c is! Map) {
      throw const ContractViolation('event categories entry malformed');
    }
    rows.add(Map<String, dynamic>.from(c));
  }
  return rows;
}

class _SignupDialog extends StatefulWidget {
  const _SignupDialog({
    required this.l10n,
    required this.categories,
    required this.askPartner,
  });

  final AppLocalizations l10n;
  final List<Map<String, dynamic>> categories;
  final bool askPartner;

  @override
  State<_SignupDialog> createState() => _SignupDialogState();
}

class _SignupDialogState extends State<_SignupDialog> {
  final TextEditingController _controller = TextEditingController();
  int? _selectedCategoryId;
  String? _categoryError;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.l10n;
    final hasCategories = widget.categories.isNotEmpty;
    return AlertDialog(
      title: Text(l10n.registerNow),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (widget.askPartner)
            TextField(
              controller: _controller,
              textCapitalization: TextCapitalization.words,
              decoration: InputDecoration(labelText: l10n.partnerName),
            ),
          if (hasCategories) ...[
            const SizedBox(height: AppSpacing.sm),
            DropdownButtonFormField<int>(
              hint: Text(l10n.tournamentCategory),
              items: [
                for (final c in widget.categories)
                  DropdownMenuItem<int>(
                    value: (c['id'] as num?)?.toInt(),
                    child: Text((c['name'] as String?) ?? ''),
                  ),
              ],
              onChanged: (value) {
                setState(() {
                  _selectedCategoryId = value;
                  _categoryError = null;
                });
              },
            ),
            if (_categoryError != null)
              Padding(
                padding: const EdgeInsets.only(top: AppSpacing.xxs),
                child: Text(
                  _categoryError!,
                  style: TextStyle(
                    color: Theme.of(context).colorScheme.error,
                    fontSize: 12,
                  ),
                ),
              ),
          ],
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: Text(l10n.cancel),
        ),
        FilledButton(
          onPressed: () {
            // B2: category is REQUIRED whenever the event has categories.
            if (hasCategories && _selectedCategoryId == null) {
              setState(() {
                _categoryError = l10n.tournamentCategoryRequired;
              });
              return;
            }
            Navigator.of(context).pop((
              partnerName: _controller.text.trim(),
              categoryId: _selectedCategoryId,
            ));
          },
          child: Text(l10n.confirm),
        ),
      ],
    );
  }
}
