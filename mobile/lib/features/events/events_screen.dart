import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/friendly_error.dart';
import '../../core/format.dart';
import '../../core/models/club_config.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/status_chip.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';
import '../profile/change_request_screen.dart';
import 'news_detail_screen.dart';
import 'widgets/signup_dialog.dart';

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
      _safeList(() async {
        // Tournaments carry a server price (or 0 for free). A row without a
        // parseable price is a contract violation — never rendered as
        // "Gratis" (rule: no invented values).
        final rows = _asList(await api.get('/tournaments/'));
        for (final row in rows) {
          parseMoneyOrThrow((row as Map)['price']);
        }
        return rows;
      }),
      _safeList(() => api.get('/events/', query: {'category': 'liga'})),
      _safeList(() => api.get('/events/', query: {'category': 'academia'})),
      _safeList(() => api.get('/news/')),
    ]);
    if (!mounted) return;
    setState(() {
      _quedadas = results[0];
      _torneos = results[1];
      _ligas = results[2];
      _academia = results[3];
      _news = results[4];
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
    // B2: the event's own `categories` (contract key) drive the required
    // selector. A payload without them fails visibly — no guessing.
    final List<Map<String, dynamic>> categories;
    try {
      categories = eventCategories(tournament);
    } catch (e) {
      _showMessage(friendlyErrorMessage(e, l10n));
      return;
    }
    final result = await showSignupDialog(
      context,
      l10n: l10n,
      categories: categories,
    );
    if (result == null) return;
    try {
      await api.post('/tournaments/$id/register/', data: {
        'partner_name': result.partnerName,
        if (result.categoryId != null) 'category_id': result.categoryId,
      });
      final isFree = parseMoneyOrThrow(tournament['price']) == 0;
      if (isFree) {
        await api.post('/tournaments/$id/confirm/');
        _showMessage(l10n.registerSuccess);
      } else {
        _showMessage(l10n.registerPending);
      }
      _load();
    } catch (e) {
      if (isLevelMismatch(e)) {
        // A4: never auto-upgrade — guide the user to the change request.
        if (!mounted) return;
        await showLevelMismatchDialog(context);
        return;
      }
      // Contract violations and API rejections surface through the same
      // friendly mapper — never a raw exception, never swallowed.
      _showMessage(friendlyErrorMessage(e, l10n));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    // Prices render with the club's currency symbol from the config — a
    // missing config is a blocking error, never a substitute symbol.
    final cfg = context.watch<ClubConfigStore>().config;
    if (cfg == null) {
      return Scaffold(
        appBar: AppBar(title: Text(l10n.events)),
        body: ErrorState(
          message: l10n.clubConfigError,
          onRetry: () => context.read<ClubConfigStore>().load(),
        ),
      );
    }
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
        body: _buildBody(l10n, cfg),
      ),
    );
  }

  Widget _buildBody(AppLocalizations l10n, ClubConfig cfg) {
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
          _buildTournaments(l10n, cfg),
          _buildEventList(
            l10n,
            _ligas!,
            Icons.leaderboard_outlined,
            l10n.noLigas,
            // B2: ligas use the same category-required signup as tournaments.
            requireCategory: true,
          ),
          _buildEventList(
              l10n, _academia!, Icons.school_outlined, l10n.noAcademia),
          _buildNews(l10n),
        ],
      ),
    );
  }

  /// Club updates / news from `GET /api/news/` (B11 card: image, title,
  /// summary and date+time — tap opens the news detail).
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
        final id = (n['id'] as num?)?.toInt() ?? 0;
        final title = (n['title_localized'] as String?) ??
            (n['title_es'] as String?) ??
            (n['title'] as String?) ??
            '';
        final summary = (n['summary'] as String?) ??
            (n['summary_localized'] as String?) ??
            '';
        final body = (n['body_localized'] as String?) ??
            (n['body'] as String?) ??
            (n['content'] as String?) ??
            '';
        final image = ((n['image_url'] as String?) ?? (n['image'] as String?)) ?? '';
        final published = dateTimeShort(
            l10n, (n['published_at'] as String?) ?? (n['created_at'] as String?));
        return Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.sm),
          child: Card(
            clipBehavior: Clip.antiAlias,
            child: InkWell(
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute(
                  builder: (_) => NewsDetailScreen(detailId: id),
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (image.isNotEmpty)
                    Image.network(
                      image,
                      height: 150,
                      width: double.infinity,
                      fit: BoxFit.cover,
                      errorBuilder: (_, __, ___) => const SizedBox.shrink(),
                    ),
                  Padding(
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
                          Row(
                            children: [
                              Icon(
                                Icons.schedule_outlined,
                                size: 13,
                                color: Theme.of(context).colorScheme.primary,
                              ),
                              const SizedBox(width: 4),
                              Text(published,
                                  style:
                                      Theme.of(context).textTheme.bodySmall),
                            ],
                          ),
                        ],
                        if (summary.isNotEmpty) ...[
                          const SizedBox(height: 8),
                          Text(summary,
                              style: Theme.of(context).textTheme.bodyMedium),
                        ] else if (body.isNotEmpty) ...[
                          const SizedBox(height: 8),
                          Text(body,
                              style: Theme.of(context).textTheme.bodyMedium,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis),
                        ],
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _buildEventList(AppLocalizations l10n, List<dynamic> events,
      IconData icon, String emptyText,
      {bool requireCategory = false}) {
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
        // B9: the card shows the event TIME, not just the date.
        final when = feedWhenLabel(
          l10n,
          date: '${e['start_at'] ?? ''}',
          startTime: '${e['start_at'] ?? ''}',
          endTime: '${e['end_at'] ?? ''}',
        );
        // B4: never show garbage locations like "Cancha 2".
        final location = cleanLocation(e['location'] as String?) ?? '';
        final description = (e['description_localized'] as String?) ?? '';
        final joined = e['joined'] == true;
        final allowReg = e['allow_registration'] != false;
        final isFull = e['is_full'] == true;
        final attendees = (e['attendee_count'] as num?)?.toInt() ?? 0;
        final capacity = (e['capacity'] as num?)?.toInt() ?? 0;
        // B13: the level + category the event REQUIRES, shown under "jugadores".
        final levelName =
            ((e['required_skill_level_name'] as String?) ?? '').trim();
        final catNames = eventCategories(e)
            .map((c) => '${c['name'] ?? ''}'.trim())
            .where((n) => n.isNotEmpty)
            .join(', ');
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
                  // B13: NIVEL y CATEGORÍA del torneo/liga, justo debajo de
                  // "jugadores" — el jugador ve el requisito antes de apuntarse.
                  if (levelName.isNotEmpty || catNames.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 4),
                      child: Wrap(
                        spacing: AppSpacing.md,
                        runSpacing: 4,
                        children: [
                          if (levelName.isNotEmpty)
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(Icons.military_tech_outlined,
                                    size: 14,
                                    color:
                                        Theme.of(context).colorScheme.primary),
                                const SizedBox(width: 4),
                                Text('${l10n.levelLabel}: $levelName',
                                    style: Theme.of(context)
                                        .textTheme
                                        .bodySmall
                                        ?.copyWith(
                                            fontWeight: FontWeight.w700)),
                              ],
                            ),
                          if (catNames.isNotEmpty)
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(Icons.emoji_events_outlined,
                                    size: 14,
                                    color:
                                        Theme.of(context).colorScheme.primary),
                                const SizedBox(width: 4),
                                Text('${l10n.categoryLabel}: $catNames',
                                    style: Theme.of(context)
                                        .textTheme
                                        .bodySmall
                                        ?.copyWith(
                                            fontWeight: FontWeight.w700)),
                              ],
                            ),
                        ],
                      ),
                    ),
                  if (allowReg) ...[
                    const SizedBox(height: AppSpacing.sm),
                    Row(
                      children: [
                        Expanded(
                          child: joined
                              // B14: "YA NO ME APUNTO" — cancels the signup.
                              ? OutlinedButton.icon(
                                  onPressed: () => _leaveEvent(e),
                                  icon: const Icon(Icons.logout),
                                  label: Text(l10n.leaveEvent),
                                )
                              : FilledButton.icon(
                                  onPressed:
                                      isFull
                                          ? null
                                          : () => _joinEvent(e,
                                              requireCategory: requireCategory),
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

  Future<void> _joinEvent(
      Map<String, dynamic> event, {required bool requireCategory}) async {
    final l10n = AppLocalizations.of(context);
    final api = context.read<ApiClient>();
    int? categoryId;
    if (requireCategory) {
      // B2: ligas also require choosing a category (same catalog as
      // tournaments). Quedadas skip the dialog entirely. A payload without
      // its `categories` key fails visibly — no guessing.
      final List<Map<String, dynamic>> categories;
      try {
        categories = eventCategories(event);
      } catch (e) {
        _showMessage(friendlyErrorMessage(e, l10n));
        return;
      }
      final result = await showSignupDialog(
        context,
        l10n: l10n,
        categories: categories,
        askPartner: false,
      );
      if (result == null) return;
      categoryId = result.categoryId;
    }
    try {
      await api.post('/events/${event['id']}/join/', data: {
        if (categoryId != null) 'category_id': categoryId,
      });
      _showMessage(l10n.eventJoined);
      await _load();
    } catch (e) {
      if (isLevelMismatch(e)) {
        if (!mounted) return;
        await showLevelMismatchDialog(context);
        return;
      }
      _showMessage(friendlyErrorMessage(e, l10n));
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

  Widget _buildTournaments(AppLocalizations l10n, ClubConfig cfg) {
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
        final price = t['price'];
        final isFree = parseMoneyOrThrow(price) == 0;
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
                    '${isFree ? l10n.free : formatMoney(price, cfg.currencySymbol)}',
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                          color: isFree
                              ? Theme.of(context).colorScheme.onSurface
                              : AppColors.brandReadable,
                          fontWeight:
                              isFree ? FontWeight.normal : FontWeight.w600,
                        ),
                  ),
                  // B12: tournament entry fee per person.
                  if (t['price_per_person'] != null)
                    Text(
                      '${l10n.pricePerPerson}: '
                      '${cfg.money(t['price_per_person'])}',
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                            fontWeight: FontWeight.w600,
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

