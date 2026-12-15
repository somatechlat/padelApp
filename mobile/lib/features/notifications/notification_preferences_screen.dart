import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/friendly_error.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';

class NotificationPreferencesScreen extends StatefulWidget {
  const NotificationPreferencesScreen({super.key});

  @override
  State<NotificationPreferencesScreen> createState() =>
      _NotificationPreferencesScreenState();
}

class _NotificationPreferencesScreenState
    extends State<NotificationPreferencesScreen> {
  Map<String, Set<String>> _disabled = {};
  bool _loading = true;
  String? _error;

  /// I8: EXACTLY the (event_type, channel) taxonomy the API returned — there
  /// are no hardcoded fallback lists (rule: fail loudly, no silent defaults).
  List<String> _eventTypes = const [];
  List<String> _channels = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final data =
          await context.read<ApiClient>().get('/notifications/preferences/');
      // Contract: a list of {event_type, channel, enabled} rows. Anything
      // else is a violation — surfaced as the explicit contract error.
      if (data is! List) {
        throw const ContractViolation('preferences not a list');
      }
      final disabled = <String, Set<String>>{};
      final types = <String>[];
      final channels = <String>[];
      for (final p in data) {
        if (p is! Map) {
          throw const ContractViolation('preference row not an object');
        }
        final e = p['event_type'];
        final c = p['channel'];
        final enabled = p['enabled'];
        if (e is! String ||
            e.isEmpty ||
            c is! String ||
            c.isEmpty ||
            enabled is! bool) {
          throw const ContractViolation('preference row malformed');
        }
        if (!types.contains(e)) types.add(e);
        if (!channels.contains(c)) channels.add(c);
        if (!enabled) {
          disabled.putIfAbsent(e, () => {}).add(c);
        }
      }
      if (!mounted) return;
      setState(() {
        _disabled = disabled;
        _eventTypes = types;
        _channels = channels;
        _loading = false;
        _error = null;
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

  Future<void> _save() async {
    final items = [
      for (final e in _eventTypes)
        for (final c in _channels)
          {
            'event_type': e,
            'channel': c,
            'enabled': !(_disabled[e]?.contains(c) ?? false),
          },
    ];
    try {
      await context
          .read<ApiClient>()
          .put('/notifications/preferences/', data: items);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(AppLocalizations.of(context).success)),
        );
      }
    } catch (e) {
      if (mounted) {
        // Rejections surface through the friendly mapper — never swallowed.
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(friendlyErrorMessage(
                e, AppLocalizations.of(context)))));
      }
    }
  }

  String _eventLabel(AppLocalizations l10n, String eventType) {
    switch (eventType) {
      case 'booking_confirmed':
        return '${l10n.bookingStatus_confirmed} · ${l10n.bookings}';
      case 'booking_cancelled':
        return '${l10n.bookingStatus_cancelled} · ${l10n.bookings}';
      case 'booking_reminder':
        return '${l10n.bookingReminder} · ${l10n.bookings}';
      case 'booking_modified':
        return '${l10n.bookingModified} · ${l10n.bookings}';
      case 'no_show_penalty':
        return '${l10n.noShowPenalty} · ${l10n.bookings}';
      case 'payment_success':
        return '${l10n.paymentSuccess} · ${l10n.payments}';
      case 'payment_failed':
        return '${l10n.paymentError} · ${l10n.payments}';
      case 'transfer_confirmed':
        return '${l10n.payTransfer} · ${l10n.payments}';
      case 'transfer_rejected':
        return '${l10n.transferRejected} · ${l10n.payments}';
      case 'tournament_reminder':
        return '${l10n.tournamentReminder} · ${l10n.tournaments}';
      case 'tournament_confirmed':
        return '${l10n.tournamentConfirmed} · ${l10n.tournaments}';
      case 'tournament_registered':
        return '${l10n.tournamentRegistered} · ${l10n.tournaments}';
      case 'news_published':
        return '${l10n.newsPublished} · ${l10n.news}';
      default:
        return l10n.marketing;
    }
  }

  String _channelLabel(AppLocalizations l10n, String channel) {
    switch (channel) {
      case 'email':
        return l10n.channelEmail;
      case 'push':
        return l10n.channelPush;
      default:
        return l10n.channelInApp;
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.notificationSettings),
        actions: [
          TextButton(
            onPressed: _loading ? null : _save,
            child: Text(l10n.save),
          ),
        ],
      ),
      body: _buildBody(l10n),
    );
  }

  Widget _buildBody(AppLocalizations l10n) {
    if (_error != null) {
      // The load failure (contract violation included) is shown verbatim —
      // never an empty screen pretending nothing is configured.
      return ErrorState(message: _error, onRetry: _load);
    }
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_eventTypes.isEmpty) {
      // A genuinely empty taxonomy (the API returned `[]`) is not a failure —
      // there is simply nothing to configure.
      return EmptyState(
        icon: Icons.notifications_none,
        title: l10n.noNotifications,
      );
    }
    return ListView(
      padding: const EdgeInsets.all(AppSpacing.md),
      children: [
        for (final e in _eventTypes)
          Card(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    _eventLabel(l10n, e),
                    style: Theme.of(context).textTheme.titleSmall,
                  ),
                  for (final c in _channels)
                    SwitchListTile(
                      dense: true,
                      title: Text(_channelLabel(l10n, c)),
                      value: !(_disabled[e]?.contains(c) ?? false),
                      onChanged: (enabled) {
                        setState(() {
                          if (enabled) {
                            _disabled[e]?.remove(c);
                          } else {
                            _disabled.putIfAbsent(e, () => {}).add(c);
                          }
                        });
                      },
                    ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}
