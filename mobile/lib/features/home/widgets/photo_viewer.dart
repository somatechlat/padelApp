import 'package:flutter/material.dart';
import 'package:padel_app/core/l10n/app_localizations.dart';

import '../../../core/models/banner_item.dart';

/// J3: full-screen photo viewer for the club gallery ("Fotos del Club").
///
/// Tapping a photo in the gallery slider opens this route: the photo fills the
/// screen, pinch/double-tap zooms it, and the user NAVIGATES between photos by
/// swiping (or with the on-screen arrows). The admin's photo description
/// (`subtitle_i18n`, the banner subtitle) is shown as the caption, and a photo
/// that carries a link offers "Abrir enlace".
void showPhotoViewer(
  BuildContext context,
  List<BannerItem> photos,
  int initialIndex, {
  ValueChanged<String>? onOpenLink,
}) {
  Navigator.of(context).push(
    PageRouteBuilder(
      opaque: true,
      barrierDismissible: true,
      barrierColor: Colors.black,
      transitionDuration: const Duration(milliseconds: 180),
      pageBuilder: (_, __, ___) =>
          _PhotoViewer(photos: photos, initialIndex: initialIndex, onOpenLink: onOpenLink),
      transitionsBuilder: (_, animation, __, child) =>
          FadeTransition(opacity: animation, child: child),
    ),
  );
}

class _PhotoViewer extends StatefulWidget {
  const _PhotoViewer({
    required this.photos,
    required this.initialIndex,
    this.onOpenLink,
  });

  final List<BannerItem> photos;
  final int initialIndex;
  final ValueChanged<String>? onOpenLink;

  @override
  State<_PhotoViewer> createState() => _PhotoViewerState();
}

class _PhotoViewerState extends State<_PhotoViewer> {
  late final PageController _controller =
      PageController(initialPage: widget.initialIndex);
  late int _current = widget.initialIndex;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _go(int delta) {
    final target = (_current + delta).clamp(0, widget.photos.length - 1);
    _controller.animateToPage(
      target,
      duration: const Duration(milliseconds: 220),
      curve: Curves.easeOut,
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final photo = widget.photos[_current];
    return Scaffold(
      backgroundColor: Colors.black,
      body: SafeArea(
        child: Stack(
          children: [
            // The photos themselves: swipe to navigate, pinch to zoom.
            PageView.builder(
              controller: _controller,
              itemCount: widget.photos.length,
              onPageChanged: (i) => setState(() => _current = i),
              itemBuilder: (context, i) {
                final item = widget.photos[i];
                return InteractiveViewer(
                  maxScale: 5,
                  minScale: 1,
                  child: Center(
                    child: Image.network(
                      item.image,
                      fit: BoxFit.contain,
                      errorBuilder: (_, __, ___) => const Icon(
                        Icons.image_not_supported_outlined,
                        color: Colors.white38,
                        size: 48,
                      ),
                    ),
                  ),
                );
              },
            ),
            // Top bar: counter + close.
            Positioned(
              top: 0,
              left: 0,
              right: 0,
              child: Row(
                children: [
                  Padding(
                    padding: const EdgeInsets.all(12),
                    child: Text(
                      '${_current + 1}/${widget.photos.length}',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  const Spacer(),
                  IconButton(
                    onPressed: () => Navigator.of(context).pop(),
                    tooltip: l10n.cancel,
                    icon: const Icon(Icons.close, color: Colors.white, size: 28),
                  ),
                ],
              ),
            ),
            // Prev / next arrows (navigation without swiping).
            if (widget.photos.length > 1) ...[
              Positioned(
                left: 4,
                top: 0,
                bottom: 0,
                child: Center(
                  child: _Arrow(
                    icon: Icons.chevron_left,
                    onTap: _current > 0 ? () => _go(-1) : null,
                  ),
                ),
              ),
              Positioned(
                right: 4,
                top: 0,
                bottom: 0,
                child: Center(
                  child: _Arrow(
                    icon: Icons.chevron_right,
                    onTap: _current < widget.photos.length - 1
                        ? () => _go(1)
                        : null,
                  ),
                ),
              ),
            ],
            // Caption: the admin's photo description (+ optional link).
            Positioned(
              left: 0,
              right: 0,
              bottom: 0,
              child: Container(
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [
                      Colors.transparent,
                      Colors.black.withValues(alpha: 0.75),
                    ],
                  ),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (photo.subtitle.isNotEmpty)
                      Text(
                        photo.subtitle,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 13,
                          height: 1.35,
                        ),
                      ),
                    if (photo.hasLink) ...[
                      const SizedBox(height: 8),
                      TextButton.icon(
                        onPressed: () =>
                            widget.onOpenLink?.call(photo.linkUrl),
                        style: TextButton.styleFrom(
                          foregroundColor: Colors.white,
                          padding: EdgeInsets.zero,
                        ),
                        icon: const Icon(Icons.open_in_new, size: 16),
                        label: Text(l10n.openLink),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Arrow extends StatelessWidget {
  const _Arrow({required this.icon, this.onTap});

  final IconData icon;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return IconButton(
      onPressed: onTap,
      iconSize: 36,
      color: onTap == null ? Colors.white24 : Colors.white,
      icon: Icon(icon),
    );
  }
}
