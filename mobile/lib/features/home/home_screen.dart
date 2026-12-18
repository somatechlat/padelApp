import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import 'package:padel_app/core/l10n/app_localizations.dart';
import '../../core/api_client.dart';
import '../../core/locale_controller.dart';
import '../../core/models/banner_item.dart';
import '../../core/models/club_info.dart';
import '../../core/models/feed_item.dart';
import '../../core/theme/app_theme.dart';
import '../auth/auth_state.dart';
import '../events/event_detail_screen.dart';
import '../events/news_detail_screen.dart';
import 'widgets/banner_carousel.dart';
import 'widgets/club_section.dart';
import 'widgets/feed_slider.dart';
import 'widgets/hero_banner.dart';
import 'widgets/home_header.dart';
import 'widgets/reserve_button.dart';

/// Home layout order (do not regress):
///   1. LOGO (hero size) + notifications bell
///   2. Hero greeting banner (tappable CTA with the RESERVA AHORA pill)
///   3. Unified slider (quedadas, torneos, ligas, eventos, noticias)
///   4. Club info — elegant card (NO court cards on home) with the blue
///      "Reservar cancha" CTA right after the WhatsApp button
///   5. One big RESERVA AHORA button (NEVER remove: the hero is an extra
///      entry point, not a replacement)
///   6. "Fotos del Club" gallery slider (photos only, no title) — tapping a
///      photo opens the full-screen viewer (§ J)
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, this.onOpenNotifications});

  final VoidCallback? onOpenNotifications;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  List<BannerItem> _banners = const [];
  List<FeedItem> _feed = const [];
  ClubInfo? _club;
  bool _clubLoadFailed = false;
  bool _loadingClub = true;
  bool _feedLoadFailed = false;

  @override
  void initState() {
    super.initState();
    _loadAll();
  }

  Future<void> _loadAll() async {
    await Future.wait([_loadBanners(), _loadClub(), _loadFeed()]);
  }

  /// B3: ONE slider with everything, from `GET /api/feed/`.
  ///
  /// Single source — there is NO `/events/?category=quedada` fallback. A
  /// missing endpoint or a wrong shape is a contract violation and the slider
  /// shows its explicit error state with retry (never the old source).
  Future<void> _loadFeed() async {
    final api = context.read<ApiClient>();
    try {
      final data = await api.get('/feed/');
      if (!mounted) return;
      setState(() {
        _feed = FeedItem.listFrom(data);
        _feedLoadFailed = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _feed = const [];
        _feedLoadFailed = true;
      });
    }
  }

  /// B8: tapping a slider card opens THAT item's detail screen.
  void _openFeedItem(FeedItem item) {
    final Widget screen = switch (item.detailKind) {
      'news' => NewsDetailScreen(detailId: item.detailId),
      'tournament' =>
        EventDetailScreen(detailId: item.detailId, kind: 'tournament'),
      _ => EventDetailScreen(
          detailId: item.detailId,
          kind: item.kind == 'league' ? 'league' : 'event',
        ),
    };
    Navigator.of(context).push(MaterialPageRoute(builder: (_) => screen));
  }

  Future<void> _loadBanners() async {
    try {
      final lang = context.read<LocaleController>().code;
      final data = await context.read<ApiClient>().get(
        '/banners/',
        query: {'lang': lang},
      );
      if (!mounted) return;
      setState(() => _banners = BannerItem.listFrom(data));
    } catch (_) {
      if (!mounted) return;
      setState(() => _banners = const []);
    }
  }

  Future<void> _loadClub() async {
    setState(() {
      _loadingClub = true;
      _clubLoadFailed = false;
    });
    try {
      final data = await context.read<ApiClient>().get('/club/');
      if (!mounted) return;
      if (data is Map<String, dynamic>) {
        setState(() {
          _club = ClubInfo.fromJson(data);
          _loadingClub = false;
        });
      } else if (data is Map) {
        setState(() {
          _club = ClubInfo.fromJson(Map<String, dynamic>.from(data));
          _loadingClub = false;
        });
      } else {
        setState(() {
          _club = null;
          _loadingClub = false;
        });
      }
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _club = null;
        _clubLoadFailed = true;
        _loadingClub = false;
      });
    }
  }

  void _openBooking() {
    Navigator.of(context).pushNamed('/bookings/new');
  }

  Future<void> _openExternal(String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null) return;
    try {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    } catch (_) {
      // Silently ignore unreachable links — never crash the home screen.
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final user = context.watch<AuthState>().user;
    final userName = (user?['full_name'] as String?) ?? '';

    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _loadAll,
          child: CustomScrollView(
            slivers: [
              // ── 1. Hero logo + bell ──
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(
                      AppSpacing.md, AppSpacing.md, AppSpacing.md, 0),
                  child: HomeHeader(
                    l10n: l10n,
                    onOpenNotifications: widget.onOpenNotifications,
                  ),
                ),
              ),
              // ── 2. G1: hero greeting + RESERVA AHORA are ONE tappable CTA ──
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(
                      AppSpacing.md, AppSpacing.lg, AppSpacing.md, 0),
                  child: HomeHeroBanner(
                    l10n: l10n,
                    userName: userName,
                    onReserve: _openBooking,
                  ),
                ),
              ),
              // ── 3. Unified slider: quedadas, torneos, ligas, eventos, noticias ──
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(
                      AppSpacing.md, AppSpacing.lg, AppSpacing.md, 0),
                  child: HomeFeedSection(
                    l10n: l10n,
                    items: _feed,
                    loadFailed: _feedLoadFailed,
                    onRetry: _loadFeed,
                    onOpen: _openFeedItem,
                  ),
                ),
              ),
              // ── 5. Elegant club info (no court cards) ──
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(
                      AppSpacing.md, AppSpacing.lg, AppSpacing.md, 0),
                  child: HomeClubSection(
                    l10n: l10n,
                    club: _club,
                    loading: _loadingClub,
                    loadFailed: _clubLoadFailed,
                    onRetry: _loadClub,
                    onOpen: _openExternal,
                  ),
                ),
              ),
              // ── 6. One big RESERVA AHORA button (restored — was removed
              //      without request; keep it, the hero CTA is a second entry) ──
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(
                      AppSpacing.md, AppSpacing.xl, AppSpacing.md, 0),
                  child: HomeReserveButton(l10n: l10n, onPressed: _openBooking),
                ),
              ),
              // ── 7. J1/J4: "Fotos del Club" gallery slider (photos only,
              //      no title) DEBAJO del botón RESERVA AHORA ──
              if (_banners.isNotEmpty)
                SliverToBoxAdapter(
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(
                        AppSpacing.md, AppSpacing.xl, AppSpacing.md, 0),
                    child: BannerCarousel(
                      banners: _banners,
                      onOpen: _openExternal,
                    ),
                  ),
                ),
              const SliverToBoxAdapter(child: SizedBox(height: AppSpacing.xl)),
            ],
          ),
        ),
      ),
    );
  }
}
