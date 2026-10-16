import 'package:http/http.dart' as http;

Uri? reviewedYoutubeUri(String url) {
  final uri = Uri.tryParse(url);
  if (uri == null ||
      uri.scheme != 'https' ||
      uri.host != 'www.youtube.com' ||
      uri.path != '/watch' ||
      uri.queryParameters.length != 1 ||
      !RegExp(
        r'^[A-Za-z0-9_-]{11}$',
      ).hasMatch(uri.queryParameters['v'] ?? '')) {
    return null;
  }
  return uri;
}

/// Public metadata request only. No patient token or details are sent.
Future<bool> reviewedVideoAvailable(http.Client client, String url) async {
  if (reviewedYoutubeUri(url) == null) return false;
  try {
    final response = await client
        .get(
          Uri.https('www.youtube.com', '/oembed', {
            'url': url,
            'format': 'json',
          }),
        )
        .timeout(const Duration(seconds: 8));
    return response.statusCode == 200;
  } catch (_) {
    return false;
  }
}
