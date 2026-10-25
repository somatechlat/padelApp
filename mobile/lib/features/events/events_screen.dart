import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/friendly_error.dart';
import '../../core/format.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/status_chip.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';

class EventsScreen extends StatefulWidget {
  const EventsScreen({super.key});

  @override
  State<EventsScreen> createState() => _EventsScreenState();
}

class _EventsScreenState extends State<EventsScreen> {
  List<dynamic>? _quedadas;
  List<dynamic>? _torneos;
  List<dynamic>? _ligas;
  List<dynamic>? _academia;
  List<dynamic>? _news;
  // Admin-edited tournament categories. Empty (or failed fetch) hides the
  // dropdown and nothing is sent — the backend accepts that when no active
  // category exists.
  List<dynamic> _categories = const [];
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  List<dynamic> _asList(dynamic data) {
    final l = data is Map ? data['results'] : data;
    return (l as List<dynamic>?) ?? const [];
  }

  // Each endpoint loads independently — one failure must not blank the other
  // tabs — but the failure still has to be visible. Returning [] on error made
  // a total outage indistinguishable from "no events yet" and left ErrorState
  // below unreachable, because _error was only ever assigned null.
  int _failedLoads = 0;

  Future<List<dynamic>> _safeList(Future<dynamic> Function() load) async {
    try {
      return _asList(await load());
    } catch (_) {
      _failedLoads += 1;
      return const [];
    }
  }

  Future<void> _load() async {
    final api = context.read<ApiClient>();
    _failedLoads = 0;
    final results = await Future.wait([
      _safeList(() => api.get('/events/', query: {'category': 'quedada'})),
      _safeList(() => api.get('/tournaments/')),
      _safeList(() => api.get('/events/', query: {'category': 'liga'})),
      _safeList(() => api.get('/events/', query: {'category': 'academia'})),
      _safeList(() => api.get('/news/')),
      _safeList(() => api.get('/tournament-categories/')),
    ]);
    if (!mounted) return;
    setState(() {
      _quedadas = results[0];
      _torneos = results[1];
      _ligas = results[2];
      _academia = results[3];
      _news = results[4];
      _categories = results[5];
      // Only a total failure is an error state. Partial failures keep the tabs
      // that did load usable; blanking the screen for one dead endpoint would
      // be worse than showing what we have.
      _error = _failedLoads == results.length ? 'load_failed' : null;
    });
  }

  void _showMessage(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _register(Map<String, dynamic> tournament) async {
    final l10n = AppLocalizations.of(context);
    final api = context.read<ApiClient>();
    final id = tournament['id'];
    // Active categories from the admin list. With none, the dropdown is hidden
    // and no category is sent — the backend accepts that.
    final categories = <Map<String, dynamic>>[
      for (final c in _categories)
        if (c is Map<String, dynamic>) c,
    ];
    final result = await showDialog<(String, int?)>(
      context: context,
      builder: (dialogContext) =>
          _TournamentSignupDialog(l10n: l10n, categories: categories),
    );
    if (result == null) return;
    final (partnerName, selectedCategoryId) = result;
    try {
      await api.post('/tournaments/$id/register/', data: {
        'partner_name': partnerName,
        if (selectedCategoryId != null) 'category_id': selectedCategoryId,
      });
      final isFree = double.tryParse('${tournament['price']}') == 0;
      if (isFree) {
        await api.post('/tournaments/$id/confirm/');
        _showMessage(l10n.registerSuccess);
      } else {
        _showMessage(l10n.registerPending);
      }
      _load();
    } on DioException catch (e) {
      _showMessage(friendlyErrorMessage(e, l10n));
    } catch (_) {
      _showMessage(l10n.error);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return DefaultTabController(
      length: 5,
      child: Scaffold(
        appBar: AppBar(
          title: Text(l10n.events),
          bottom: TabBar(
            isScrollable: true,
            tabs: [
              Tab(text: l10n.tabQuedadas),
              Tab(text: l10n.tabTorneos),
              Tab(text: l10n.tabLigas),
              Tab(text: l10n.tabAcademia),
              Tab(text: l10n.news),
            ],
          ),
        ),
        body: _buildBody(l10n),
      ),
    );
  }

  Widget _buildBody(AppLocalizations l10n) {
    if (_error != null) {
      return ErrorState(onRetry: _load);
    }
    if (_quedadas == null ||
        _torneos == null ||
        _ligas == null ||
        _academia == null ||
        _news == null) {
      return const Center(child: CircularProgressIndicator());
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: TabBarView(
        children: [
          _buildEventList(
              l10n, _quedadas!, Icons.people_outline, l10n.noQuedadas),
          _buildTournaments(l10n),
          _buildEventList(
              l10n, _ligas!, Icons.leaderboard_outlined, l10n.noLigas),
          _buildEventList(
              l10n, _academia!, Icons.school_outlined, l10n.noAcademia),
          _buildNews(l10n),
        ],
      ),
    );
  }

  /// Club updates / news from `GET /api/news/`.
  Widget _buildNews(AppLocalizations l10n) {
    final items = _news ?? [];
    if (items.isEmpty) {
      return SingleChildScrollView(
        physics: const AlwaysScrollableScrollPhysics(),
        child: EmptyState(icon: Icons.campaign_outlined, title: l10n.news),
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.all(AppSpacing.md),
      itemCount: items.length,
      itemBuilder: (context, i) {
        final n = items[i] as Map<String, dynamic>;
        final title = (n['title_localized'] as String?) ?? '';
        final body = (n['body_localized'] as String?) ?? '';
        final published = dateShort(l10n, n['published_at'] as String?);
        return Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.sm),
          child: Card(
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.md),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  if (published.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text(published,
                        style: Theme.of(context).textTheme.bodySmall),
                  ],
                  if (body.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(body, style: Theme.of(context).textTheme.bodyMedium),
                  ],
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _buildEventList(AppLocalizations l10n, List<dynamic> events,
      IconData icon, String emptyText) {
    if (events.isEmpty) {
      return SingleChildScrollView(
        physics: const AlwaysScrollableScrollPhysics(),
        child: EmptyState(icon: icon, title: emptyText),
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.all(AppSpacing.md),
      itemCount: events.length,
      itemBuilder: (context, i) {
        final e = events[i] as Map<String, dynamic>;
        final when = dateShort(l10n, e['start_at'] as String?);
        final location = (e['location'] as String?) ?? '';
        final description = (e['description_localized'] as String?) ?? '';
        final joined = e['joined'] == true;
        final allowReg = e['allow_registration'] != false;
        final isFull = e['is_full'] == true;
        final attendees = (e['attendee_count'] as num?)?.toInt() ?? 0;
        final capacity = (e['capacity'] as num?)?.toInt() ?? 0;
        return Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.sm),
          child: Card(
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.md),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    (e['title_localized'] as String?) ?? '',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  if (location.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Row(
                      children: [
                        Icon(Icons.location_on_outlined,
                            size: 14,
                            color: Theme.of(context).colorScheme.primary),
                        const SizedBox(width: 4),
                        Text(location,
                            style: Theme.of(context).textTheme.bodySmall),
                      ],
                    ),
                  ],
                  if (when.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Row(
                      children: [
                        Icon(Icons.schedule_outlined,
                            size: 14,
                            color: Theme.of(context).colorScheme.primary),
                        const SizedBox(width: 4),
                        Text(when,
                            style: Theme.of(context).textTheme.bodySmall),
                      ],
                    ),
                  ],
                  if (description.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(description,
                        style: Theme.of(context).textTheme.bodyMedium,
                        maxLines: 3,
                        overflow: TextOverflow.ellipsis),
                  ],
                  const SizedBox(height: 8),
                  Text(
                    capacity > 0
                        ? '${l10n.matchPlayers}: $attendees/$capacity'
                        : '${l10n.matchPlayers}: $attendees',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  if (allowReg) ...[
                    const SizedBox(height: AppSpacing.sm),
                    Row(
                      children: [
                        Expanded(
                          child: joined
                              ? OutlinedButton.icon(
                                  onPressed: () => _leaveEvent(e),
                                  icon: const Icon(Icons.check_circle_outline),
                                  label: Text(l10n.eventGoing),
                                )
                              : FilledButton.icon(
                                  onPressed:
                                      isFull ? null : () => _joinEvent(e),
                                  icon: const Icon(Icons.how_to_reg_outlined),
                                  label: Text(
                                      isFull ? l10n.eventFull : l10n.joinEvent),
                                ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  Future<void> _joinEvent(Map<String, dynamic> event) async {
    final l10n = AppLocalizations.of(context);
    final api = context.read<ApiClient>();
    try {
      await api.post('/events/${event['id']}/join/');
      _showMessage(l10n.eventJoined);
      await _load();
    } on DioException catch (e) {
      final detail =
          e.response?.data is Map ? e.response?.data['detail'] : null;
      _showMessage(detail is String && detail.isNotEmpty ? detail : l10n.error);
    } catch (_) {
      _showMessage(l10n.error);
    }
  }

  Future<void> _leaveEvent(Map<String, dynamic> event) async {
    final l10n = AppLocalizations.of(context);
    final api = context.read<ApiClient>();
    try {
      await api.post('/events/${event['id']}/leave/');
      _showMessage(l10n.eventLeft);
      await _load();
    } catch (_) {
      _showMessage(l10n.error);
    }
  }

  Widget _buildTournaments(AppLocalizations l10n) {
    if (_torneos!.isEmpty) {
      return SingleChildScrollView(
        physics: const AlwaysScrollableScrollPhysics(),
        child: EmptyState(
          icon: Icons.emoji_events_outlined,
          title: l10n.noEvents,
        ),
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.all(AppSpacing.md),
      itemCount: _torneos!.length,
      itemBuilder: (context, i) {
        final t = _torneos![i] as Map<String, dynamic>;
        final status = (t['status'] as String?) ?? '';
        final open = status == 'open';
        final confirmed = (t['confirmed_count'] as num?)?.toInt() ?? 0;
        final capacity = (t['capacity'] as num?)?.toInt() ?? 0;
        final price = (t['price'] as String?) ?? '0';
        final isFree = double.tryParse(price) == 0;
        return Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.sm),
          child: Card(
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.md),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(
                        child: Text(
                          (t['name_localized'] as String?) ?? '',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                      ),
                      const SizedBox(width: AppSpacing.xs),
                      StatusChip(
                        label: _statusText(l10n, status),
                        color: _statusColor(status),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    '${dateShort(l10n, t['start_date'] as String?)} → '
                    '${dateShort(l10n, t['end_date'] as String?)}',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: AppSpacing.xxs),
                  Text(
                    '${l10n.capacity}: $confirmed/$capacity · '
                    '${isFree ? l10n.free : '\$$price'}',
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                          color: isFree
                              ? Theme.of(context).colorScheme.onSurface
                              : AppColors.brandReadable,
                          fontWeight:
                              isFree ? FontWeight.normal : FontWeight.w600,
                        ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  Row(
                    children: [
                      Expanded(
                        child: FilledButton.icon(
                          onPressed: open ? () => _register(t) : null,
                          icon: const Icon(Icons.how_to_reg_outlined),
                          label: Text(
                            open ? l10n.registerNow : l10n.registered,
                          ),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  Color _statusColor(String status) {
    switch (status) {
      case 'open':
        return AppColors.brandReadable;
      case 'in_progress':
        return AppColors.brandReadable;
      default:
        return AppColors.textMuted;
    }
  }

  String _statusText(AppLocalizations l10n, String status) {
    switch (status) {
      case 'open':
        return l10n.tournamentStatus_open;
      case 'in_progress':
        return l10n.tournamentStatus_in_progress;
      case 'closed':
        return l10n.tournamentStatus_closed;
      case 'finished':
        return l10n.tournamentStatus_finished;
      case 'draft':
        return l10n.tournamentStatus_draft;
      default:
        return status;
    }
  }
}

/// Tournament signup dialog: partner name + optional category dropdown.
///
/// Owns its [TextEditingController] and pops with `(partnerName, categoryId)`,
/// so the field never outlives the route's exit animation — disposing a
/// controller from the caller while the dialog is still unwinding crashes the
/// TextField rebuild.
class _TournamentSignupDialog extends StatefulWidget {
  const _TournamentSignupDialog({required this.l10n, required this.categories});

  final AppLocalizations l10n;
  final List<Map<String, dynamic>> categories;

  @override
  State<_TournamentSignupDialog> createState() => _TournamentSignupDialogState();
}

class _TournamentSignupDialogState extends State<_TournamentSignupDialog> {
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
            if (hasCategories && _selectedCategoryId == null) {
              setState(() {
                _categoryError = l10n.tournamentCategoryRequired;
              });
              return;
            }
            Navigator.of(context)
                .pop((_controller.text.trim(), _selectedCategoryId));
          },
          child: Text(l10n.confirm),
        ),
      ],
    );
  }
}
