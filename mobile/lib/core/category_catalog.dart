import 'api_client.dart';

/// Thrown when `GET /categories/` cannot be read. The shared catalog is the
/// SINGLE source of categories — there is no `/tournament-categories/`
/// fallback anymore (rule: fail loudly, never degrade silently).
class CategoryCatalogError implements Exception {
  const CategoryCatalogError([this.reason = '']);

  final String reason;

  @override
  String toString() => 'CategoryCatalogError($reason)';
}

/// The shared Category catalog (A1) — ONE list for torneos, ligas and the
/// registration form.
///
/// Single source: `GET /categories/`. Any transport failure, 404 or wrong
/// shape throws [CategoryCatalogError] and the calling form shows a visible
/// error state — it never hides the selector or invents options.
Future<List<Map<String, dynamic>>> fetchCategories(ApiClient api) async {
  try {
    final data = await api.get('/categories/');
    final raw = data is Map ? data['results'] : data;
    if (raw is! List) {
      throw const CategoryCatalogError('GET /categories/ wrong shape');
    }
    return <Map<String, dynamic>>[
      for (final c in raw)
        if (c is Map) Map<String, dynamic>.from(c),
    ];
  } on CategoryCatalogError {
    rethrow;
  } catch (e) {
    throw CategoryCatalogError('$e');
  }
}
