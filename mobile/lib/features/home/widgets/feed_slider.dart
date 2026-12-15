import 'dart:async';

import 'package:flutter/material.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';

import '../../../core/format.dart';
import '../../../core/models/feed_item.dart';
import '../../../core/theme/app_theme.dart';

/// Unified home slider (B3): ONE slider with everything — quedadas, torneos,
/// ligas, eventos y noticias. Each card is independent and opens that item's
/// own detail (B8).
///
/// Cards show the spots left (B5), the event TIME and not just the date (B9),
/// a SOLD OUT badge (B6) and never the garbage `location` (B4).
class HomeFeedSection extends StatefulWidget {
  const HomeFeedSection({
    super.key,
    required this.l10n,
    required this.items,
    this.loadFailed = false,
    this.onRetry,
    required this.onOpen,
  });

  final AppLocalizations l10n;
  final List<FeedItem> items;

  /// True when the list is empty because the request failed, not because the
  /// club has nothing scheduled. Showing "coming soon" for a load failure is
  /// a lie the user cannot act on.
  final bool loadFailed;
  final VoidCallback? onRetry;

  /// Opens the tapped item's detail screen.
  final ValueChanged<FeedItem> onOpen;

  @override
  State<HomeFeedSection> createState() => _HomeFeedSectionState();
}

class _HomeFeedSectionState extends State<HomeFeedSection> {
  final PageController _pageController = PageController();
  Timer? _autoSlide;
  int _currentPage = 0;

  @override
  void initState() {
    super.initState();
    _startAutoSlide();
  }

  @override
  void dispose() {
    _autoSlide?.cancel();
    _pageController.dispose();
    super.dispose();
  }

  void _startAutoSlide() {
    _autoSlide?.cancel();
    if (widget.items.length < 2) return;
    _autoSlide = Timer.periodic(const Duration(seconds: 4), (_) {
      if (!mounted || !_pageController.hasClients) return;
      final next = (_currentPage + 1) % widget.items.length;
      _pageController.animateToPage(
        next,
        duration: const Duration(milliseconds: 500),
        curve: Curves.easeInOut,
      );
    });
  }

  String _kindLabel(String kind) {
    switch (kind) {
      case 'quedada':
        return widget.l10n.category_quedada;
      case 'tournament':
      case 'torneo':
        return widget.l10n.category_torneo;
      case 'league':
      case 'liga':
        return widget.l10n.category_liga;
      case 'academia':
        return widget.l10n.category_academia;
      case 'news':
      case 'noticia':
        return widget.l10n.category_noticia;
      default:
        return widget.l10n.category_evento;
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          widget.l10n.homeFeedTitle,
          style: theme.textTheme.titleMedium?.copyWith(
            fontSize: 18,
            fontWeight: FontWeight.w800,
          ),
        ),
        const SizedBox(height: AppSpacing.sm),
        if (widget.items.isEmpty)
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(AppSpacing.md),
            decoration: BoxDecoration(
              color: scheme.surface,
              borderRadius: BorderRadius.circular(AppSpacing.radiusCard),
              border: Border.all(color: scheme.outline),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  widget.loadFailed
                      ? widget.l10n.feedLoadError
                      : widget.l10n.eventsEmpty,
                  style: TextStyle(
                    color: scheme.onSurface.withValues(alpha: 0.55),
                    fontSize: 14,
                  ),
                ),
                if (widget.loadFailed && widget.onRetry != null) ...[
                  const SizedBox(height: AppSpacing.sm),
                  OutlinedButton(
                    onPressed: widget.onRetry,
                    child: Text(widget.l10n.retry),
                  ),
                ],
              ],
            ),
          )
        else ...[
          SizedBox(
            height: 230,
            child: PageView.builder(
              controller: _pageController,
              onPageChanged: (i) {
                setState(() => _currentPage = i);
                _startAutoSlide(); // reset timer on manual swipe
              },
              itemCount: widget.items.length,
              itemBuilder: (context, i) {
                final item = widget.items[i];
                return Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 2),
                  child: _FeedSlideCard(
                    l10n: widget.l10n,
                    item: item,
                    kindLabel: _kindLabel(item.kind),
                    onTap: () => widget.onOpen(item),
                  ),
                );
              },
            ),
          ),
          if (widget.items.length > 1) ...[
            const SizedBox(height: AppSpacing.sm),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (int i = 0; i < widget.items.length; i++)
                  AnimatedContainer(
                    duration: const Duration(milliseconds: 300),
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    width: _currentPage == i ? 20 : 8,
                    height: 8,
                    decoration: BoxDecoration(
                      color: _currentPage == i
                          ? AppColors.brandLight
                          : scheme.onSurface.withValues(alpha: 0.2),
                      borderRadius: BorderRadius.circular(4),
                    ),
                  ),
              ],
            ),
          ],
        ],
      ],
    );
  }
}

class _FeedSlideCard extends StatelessWidget {
  const _FeedSlideCard({
    required this.l10n,
    required this.item,
    required this.kindLabel,
    required this.onTap,
  });

  final AppLocalizations l10n;
  final FeedItem item;
  final String kindLabel;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final when = feedWhenLabel(
      l10n,
      date: item.date,
      startTime: item.startTime,
      endTime: item.endTime,
    );
    final spots = item.spotsLeft;
    return Semantics(
      button: true,
      label: [item.title, kindLabel, when].where((s) => s.isNotEmpty).join(', '),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(AppSpacing.radiusCard),
        child: Stack(
          fit: StackFit.expand,
          children: [
            // Full-bleed background image
            if (item.image.isNotEmpty)
              Image.network(
                item.image,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => _placeholderImage(),
              )
            else
              _placeholderImage(),
            // Dark gradient overlay for text readability
            Container(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [
                    Colors.transparent,
                    Colors.black.withValues(alpha: 0.15),
                    Colors.black.withValues(alpha: 0.7),
                  ],
                  stops: const [0.0, 0.45, 1.0],
                ),
              ),
            ),
            // Sold-out badge (B6) — top-right, impossible to miss.
            if (item.soldOut)
              Positioned(
                top: 12,
                right: 12,
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 5,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.danger,
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    l10n.soldOut.toUpperCase(),
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 11,
                      fontWeight: FontWeight.w800,
                      letterSpacing: 0.4,
                    ),
                  ),
                ),
              ),
            // Content overlay
            Positioned(
              left: 16,
              right: 16,
              bottom: 16,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Kind badge
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 4,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.brandLight,
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Text(
                      kindLabel,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        letterSpacing: 0.3,
                      ),
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    item.title,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 18,
                      fontWeight: FontWeight.w800,
                      height: 1.2,
                      shadows: [
                        Shadow(
                          color: Colors.black54,
                          blurRadius: 4,
                          offset: Offset(0, 1),
                        ),
                      ],
                    ),
                  ),
                  if (item.summary.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text(
                      item.summary,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        color: Colors.white.withValues(alpha: 0.85),
                        fontSize: 13,
                      ),
                    ),
                  ],
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      Icon(
                        Icons.calendar_today,
                        size: 13,
                        color: Colors.white.withValues(alpha: 0.8),
                      ),
                      const SizedBox(width: 5),
                      Text(
                        when,
                        style: TextStyle(
                          fontSize: 13,
                          color: Colors.white.withValues(alpha: 0.8),
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      // B5: cupos restantes. News has no capacity.
                      if (spots != null) ...[
                        const SizedBox(width: 12),
                        Icon(
                          Icons.people_outline,
                          size: 13,
                          color: spots <= 0
                              ? AppColors.warning
                              : Colors.white.withValues(alpha: 0.8),
                        ),
                        const SizedBox(width: 3),
                        Expanded(
                          child: Text(
                            l10n.spotsLeft(spots < 0 ? 0 : spots),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              fontSize: 13,
                              color: spots <= 0
                                  ? AppColors.warning
                                  : Colors.white.withValues(alpha: 0.8),
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                ],
              ),
            ),
            // Whole card is one tap target (B8).
            Positioned.fill(
              child: Material(
                color: Colors.transparent,
                child: InkWell(onTap: onTap),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _placeholderImage() {
    return Container(
      color: AppColors.brandLight.withValues(alpha: 0.2),
      child: Center(
        child: Icon(
          Icons.sports_tennis,
          size: 56,
          color: AppColors.brandLight.withValues(alpha: 0.35),
        ),
      ),
    );
  }
}
