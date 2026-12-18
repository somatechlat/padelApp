import 'package:flutter/material.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/format.dart';
import '../../core/friendly_error.dart';
import '../../core/models/club_config.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import '../profile/change_request_screen.dart';
import 'widgets/signup_dialog.dart';

/// Detail of ONE event (quedada / liga / torneo), opened from the home slider
/// (B8) or the events tab. Renders whatever the API sends — image, title, the
/// full date AND time (B9), description, cupos and, for tournaments, the
/// `price_per_person` entry fee (B12) — and offers the signup action.
class EventDetailScreen extends StatefulWidget {
  const EventDetailScreen({
    super.key,
    required this.detailId,
    this.kind = 'event',
  });

  final int detailId;

  /// `event` (quedadas, academias), `league` or `tournament`.
  final String kind;

  @override
  State<EventDetailScreen> createState() => _EventDetailScreenState();
}

class _EventDetailScreenState extends State<EventDetailScreen> {
  Map<String, dynamic>? _data;
  bool _loading = true;
  String? _error;

  bool get _isTournament => widget.kind == 'tournament';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final path = _isTournament
          ? '/tournaments/${widget.detailId}/'
          : '/events/${widget.detailId}/';
      final data = await context.read<ApiClient>().get(path);
      if (!mounted) return;
      setState(() {
        _data = data is Map ? Map<String, dynamic>.from(data) : null;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      final l10n = AppLocalizations.of(context);
      setState(() {
        _loading = false;
        _error = friendlyErrorMessage(e, l10n);
      });
    }
  }

  String _pick(List<String> keys) {
    final data = _data;
    if (data == null) return '';
    for (final key in keys) {
      final v = data[key];
      if (v is String && v.trim().isNotEmpty) return v.trim();
    }
    return '';
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final cfg = context.watch<ClubConfigStore>().config;
    return Scaffold(
      appBar: AppBar(title: Text(_pick(['title_localized', 'name_localized', 'title', 'name']))),
      body: _buildBody(l10n, cfg),
    );
  }

  Widget _buildBody(AppLocalizations l10n, ClubConfig? cfg) {
    // Prices render with the club's currency symbol — a missing config is a
    // blocking error, never a substitute symbol.
    if (cfg == null) {
      return ErrorState(
        message: l10n.clubConfigError,
        onRetry: () => context.read<ClubConfigStore>().load(),
      );
    }
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null || _data == null) {
      return ErrorState(onRetry: _load);
    }
    final data = _data!;
    final image = _pick(['image_url', 'image']);
    final description =
        _pick(['description_localized', 'description_es', 'description']);
    final when = _when(l10n);
    final spots = _spots();
    final pricePerPerson = data['price_per_person'];

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(AppSpacing.md),
        children: [
          if (image.isNotEmpty)
            ClipRRect(
              borderRadius: BorderRadius.circular(AppSpacing.radiusCard),
              child: Image.network(
                image,
                height: 200,
                width: double.infinity,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => const SizedBox.shrink(),
              ),
            ),
          const SizedBox(height: AppSpacing.md),
          Text(
            _pick(['title_localized', 'name_localized', 'title', 'name']),
            style: Theme.of(context)
                .textTheme
                .titleLarge
                ?.copyWith(fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: AppSpacing.sm),
          if (when.isNotEmpty)
            _InfoRow(icon: Icons.schedule_outlined, text: when),
          if (spots != null)
            _InfoRow(
              icon: Icons.people_outline,
              text: spots <= 0
                  ? l10n.soldOut
                  : l10n.spotsLeft(spots < 0 ? 0 : spots),
            ),
          if (pricePerPerson != null)
            _InfoRow(
              icon: Icons.payments_outlined,
              text: '${l10n.pricePerPerson}: '
                  '${cfg.money(pricePerPerson)}',
            ),
          if (description.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.md),
            Text(
              description,
              style: Theme.of(context).textTheme.bodyLarge?.copyWith(
                    height: 1.4,
                  ),
            ),
          ],
          const SizedBox(height: AppSpacing.lg),
          Align(
            alignment: Alignment.centerLeft,
            child: _signupRow(l10n),
          ),
          const SizedBox(height: AppSpacing.xl),
        ],
      ),
    );
  }

  /// Full date + time (B9): tournaments carry `start_date`/`end_date`, events
  /// carry `start_at`/`end_at` with the hour included.
  String _when(AppLocalizations l10n) {
    final data = _data!;
    final startAt = data['start_at'];
    final endAt = data['end_at'];
    if (startAt is String && startAt.isNotEmpty) {
      return feedWhenLabel(
        l10n,
        date: startAt,
        startTime: startAt,
        endTime: endAt is String ? endAt : '',
      );
    }
    final start = data['start_date'];
    final end = data['end_date'];
    final startLabel = dateShort(l10n, start is String ? start : null);
    final endLabel = dateShort(l10n, end is String ? end : null);
    if (startLabel.isEmpty) return '';
    return endLabel.isEmpty || endLabel == startLabel
        ? startLabel
        : '$startLabel → $endLabel';
  }

  int? _spots() {
    final data = _data!;
    final capacity =
        data['capacity'] is num ? (data['capacity'] as num).toInt() : null;
    final used = (data['attendee_count'] ?? data['confirmed_count']);
    final usedCount = used is num ? used.toInt() : null;
    if (capacity == null) return null;
    if (usedCount == null) return capacity;
    return capacity - usedCount;
  }

  /// B2: ligas require choosing a category (same catalog as tournaments);
  /// quedadas and academias sign up straight away. A payload without its
  /// `categories` key is a contract violation — fail visibly, never guess.
  bool get _requireCategory => widget.kind == 'league';

  Future<void> _signup() async {
    final l10n = AppLocalizations.of(context);
    final api = context.read<ApiClient>();
    final data = _data!;
    try {
      if (_isTournament) {
        final result = await showSignupDialog(
          context,
          l10n: l10n,
          categories: eventCategories(data),
        );
        if (result == null) return;
        await api.post('/tournaments/${widget.detailId}/register/', data: {
          'partner_name': result.partnerName,
          if (result.categoryId != null) 'category_id': result.categoryId,
        });
        final isFree = parseMoneyOrThrow(data['price']) == 0;
        if (isFree) {
          await api.post('/tournaments/${widget.detailId}/confirm/');
        }
      } else {
        int? categoryId;
        if (_requireCategory) {
          final result = await showSignupDialog(
            context,
            l10n: l10n,
            categories: eventCategories(data),
            askPartner: false,
          );
          if (result == null) return;
          categoryId = result.categoryId;
        }
        await api.post('/events/${widget.detailId}/join/', data: {
          if (categoryId != null) 'category_id': categoryId,
        });
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(l10n.eventJoined)),
      );
      await _load();
    } catch (e) {
      if (isLevelMismatch(e)) {
        // A4: never auto-upgrade — guide the user to the change request.
        if (!mounted) return;
        await showLevelMismatchDialog(context);
        return;
      }
      if (!mounted) return;
      // Contract violations and API rejections surface through the same
      // friendly mapper — never a raw exception, never swallowed.
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(friendlyErrorMessage(e, l10n))));
    }
  }

  Future<void> _leave() async {
    final l10n = AppLocalizations.of(context);
    final api = context.read<ApiClient>();
    try {
      await api.post('/events/${widget.detailId}/leave/');
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(l10n.eventLeft)),
      );
      await _load();
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(l10n.error)));
    }
  }

  Widget _signupRow(AppLocalizations l10n) {
    final data = _data!;
    final joined = data['joined'] == true || data['registered'] == true;
    final allowReg = data['allow_registration'] != false;
    final isFull = data['is_full'] == true || data['sold_out'] == true;
    if (joined) {
      // B14: "YA NO ME APUNTO" — cancels the signup.
      return OutlinedButton.icon(
        onPressed: _leave,
        icon: const Icon(Icons.logout),
        label: Text(l10n.leaveEvent),
      );
    }
    return FilledButton.icon(
      onPressed: (allowReg && !isFull) ? _signup : null,
      icon: const Icon(Icons.how_to_reg_outlined),
      label: Text(
        isFull
            ? l10n.soldOut
            : (_isTournament ? l10n.registerNow : l10n.joinEvent),
      ),
    );
  }
}

class _InfoRow extends StatelessWidget {
  const _InfoRow({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        children: [
          Icon(icon, size: 16, color: scheme.primary),
          const SizedBox(width: 6),
          Expanded(
            child: Text(
              text,
              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
            ),
          ),
        ],
      ),
    );
  }
}
