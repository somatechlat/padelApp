/// One card of the unified home slider, from `GET /api/feed/`.
///
/// The feed is ONE slider with everything — quedadas, torneos, ligas,
/// eventos y noticias — where each card is independent and opens its own
/// detail. Only published items with `in_slider` are served by the API; the
/// app never filters.
class FeedItem {
  const FeedItem({
    this.kind = '',
    this.id = 0,
    this.title = '',
    this.summary = '',
    this.image = '',
    this.date = '',
    this.startTime = '',
    this.endTime = '',
    this.spotsLeft,
    this.capacity,
    this.soldOut = false,
    this.detailType = '',
    this.detailId = 0,
  });

  /// `event` | `tournament` | `league` | `news` (tolerant to unknown values).
  final String kind;
  final int id;
  final String title;
  final String summary;
  final String image;
  final String date;
  final String startTime;
  final String endTime;
  final int? spotsLeft;
  final int? capacity;
  final bool soldOut;

  /// Which detail screen to open (normalized via [detailKind]).
  final String detailType;
  final int detailId;

  /// Strict contract parser: `id`, `kind` and `title` are REQUIRED. A payload
  /// without them is a contract violation ([FormatException]) and the home
  /// slider shows its explicit error state — cards are never half-built from
  /// a wrong shape.
  factory FeedItem.fromJson(Map<String, dynamic> json) {
    String s(String key) {
      final v = json[key];
      return v is String ? v.trim() : '';
    }

    int? i(String key) {
      final v = json[key];
      if (v is int) return v;
      if (v is num) return v.toInt();
      if (v is String) return int.tryParse(v);
      return null;
    }

    final id = i('id');
    final kind = s('kind');
    final title = s('title');
    if (id == null || kind.isEmpty || title.isEmpty) {
      throw const FormatException('feed item missing id/kind/title');
    }
    return FeedItem(
      kind: kind,
      id: id,
      title: title,
      summary: s('summary'),
      image: s('image'),
      date: s('date'),
      startTime: s('start_time'),
      endTime: s('end_time'),
      spotsLeft: i('spots_left'),
      capacity: i('capacity'),
      soldOut: json['sold_out'] == true,
      detailType: s('detail_type'),
      detailId: i('detail_id') ?? id,
    );
  }

  /// Normalized detail kind: `news`, `tournament` or `event` (events, ligas
  /// and quedadas share the event detail screen).
  String get detailKind {
    final t = '${detailType}_$kind'.toLowerCase();
    if (t.contains('news') || t.contains('noticia')) return 'news';
    if (t.contains('tournament') || t.contains('torneo')) return 'tournament';
    return 'event';
  }

  /// Strict list parser for the `GET /api/feed/` envelope. A wrong shape is a
  /// contract violation ([FormatException]) — never a silent empty slider.
  static List<FeedItem> listFrom(dynamic data) {
    final raw = data is Map ? data['results'] : data;
    if (raw is! List) {
      throw const FormatException('feed answer is not a list');
    }
    final items = <FeedItem>[];
    for (final entry in raw) {
      if (entry is! Map) {
        throw const FormatException('feed entry is not an object');
      }
      items.add(FeedItem.fromJson(Map<String, dynamic>.from(entry)));
    }
    return items;
  }
}
