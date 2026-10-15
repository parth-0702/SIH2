import 'dart:convert';
import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;

class ApiException implements Exception {
  ApiException(this.message, this.status);
  final String message;
  final int status;
  @override
  String toString() => message;
}

class PatientApi {
  PatientApi({
    http.Client? client,
    FlutterSecureStorage? storage,
    this.apiUrl,
    this.retryDelay = const Duration(seconds: 2),
  }) : client = client ?? http.Client(),
       storage = storage ?? const FlutterSecureStorage();
  final http.Client client;
  final FlutterSecureStorage storage;
  Future<void> Function()? onCasesRefreshed;
  VoidCallback? onSessionExpired;
  final String? apiUrl;
  String? _localUrl;
  static const localDemo = bool.fromEnvironment('LOCAL_DEMO');
  final Duration retryDelay;
  final Map<String, Future<Map<String, dynamic>>> _inFlight = {};
  final Map<String, ({DateTime at, Map<String, dynamic> data})> _readCache = {};
  static const configuredUrl = String.fromEnvironment('API_BASE_URL');
  static const productionUrl = 'https://netrascreen.onrender.com';
  String get baseUrl {
    final url =
        _localUrl ??
        apiUrl ??
        (configuredUrl.isNotEmpty
            ? configuredUrl
            : (kDebugMode ? 'http://10.0.2.2:5001' : productionUrl));
    if (url.isEmpty || (!kDebugMode && !url.startsWith('https://'))) {
      throw ApiException('A secure API URL is required for this build.', 0);
    }
    return url.replaceAll(RegExp(r'/$'), '');
  }

  Future<String?> get token => storage.read(key: 'patient_token');
  Future<String?> get patientId => storage.read(key: 'patient_id');
  Future<void> loadConnection() async {
    if (localDemo) _localUrl = await storage.read(key: 'local_demo_api_url');
  }

  Future<void> saveLocalConnection(String value) async {
    if (!localDemo) {
      throw ApiException(
        'Connection editing is available in local-demo builds only.',
        0,
      );
    }
    final uri = Uri.tryParse(value.trim());
    final parts = uri?.host.split('.').map(int.tryParse).toList() ?? [];
    final privateIp =
        parts.length == 4 &&
        parts.every((part) => part != null && part >= 0 && part <= 255) &&
        (parts[0] == 10 ||
            (parts[0] == 192 && parts[1] == 168) ||
            (parts[0] == 172 && parts[1]! >= 16 && parts[1]! <= 31));
    if (uri == null ||
        uri.host.isEmpty ||
        !{'http', 'https'}.contains(uri.scheme) ||
        (uri.scheme == 'http' && !privateIp) ||
        uri.userInfo.isNotEmpty ||
        uri.hasQuery ||
        uri.hasFragment ||
        (uri.path.isNotEmpty && uri.path != '/')) {
      throw ApiException(
        'Enter an HTTPS backend address, or your laptop’s private Wi-Fi address such as http://192.168.1.10:5001. Do not use localhost on a phone.',
        0,
      );
    }
    await signOut();
    _localUrl = value.trim().replaceAll(RegExp(r'/+$'), '');
    await storage.write(key: 'local_demo_api_url', value: _localUrl);
  }

  Future<void> checkConnection() async {
    try {
      final response = await client
          .get(Uri.parse('$baseUrl/healthz'))
          .timeout(const Duration(seconds: 10));
      if (response.statusCode != 200 ||
          (jsonDecode(response.body) as Map)['status'] != 'ok') {
        throw const FormatException();
      }
    } catch (_) {
      throw ApiException(
        'Cannot reach the laptop. Start the backend, use the same Wi-Fi and allow its port through the laptop firewall.',
        0,
      );
    }
  }

  Future<void> signOut() async {
    _readCache.clear();
    await storage.delete(key: 'patient_token');
    await storage.delete(key: 'patient_id');
  }

  void invalidateReads() => _readCache.clear();

  Future<Map<String, dynamic>> request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    bool authenticated = true,
    bool forceRefresh = false,
  }) async {
    if (method != 'GET') {
      final result = await _request(
        method,
        path,
        body: body,
        authenticated: authenticated,
      );
      invalidateReads();
      return result;
    }
    final identity = authenticated ? await token : 'public';
    final key = '$identity:$path';
    final cached = _readCache[key];
    if (!forceRefresh &&
        cached != null &&
        DateTime.now().difference(cached.at).inSeconds < 15) {
      return cached.data;
    }
    final pending = _inFlight[key];
    if (pending != null) return pending;
    final future = _request(method, path, authenticated: authenticated);
    _inFlight[key] = future;
    try {
      final result = await future;
      _readCache[key] = (at: DateTime.now(), data: result);
      return result;
    } finally {
      _inFlight.remove(key);
    }
  }

  Future<Map<String, dynamic>> _request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    bool authenticated = true,
  }) async {
    final headers = <String, String>{'Content-Type': 'application/json'};
    if (authenticated) {
      final saved = await token;
      if (saved == null) throw ApiException('Please sign in again.', 401);
      headers['Authorization'] = 'Bearer $saved';
    }
    http.Response? response;
    final attempts = method == 'GET' ? 2 : 1;
    for (var attempt = 0; attempt < attempts; attempt++) {
      try {
        final req = http.Request(method, Uri.parse('$baseUrl/api/v1$path'));
        req.headers.addAll(headers);
        if (body != null) req.body = jsonEncode(body);
        const coldStartPaths = {
          '/patient/login',
          '/patient/activate',
          '/patient/recovery',
          '/patient/reset',
        };
        response = await client
            .send(req)
            .then(http.Response.fromStream)
            .timeout(
              Duration(seconds: coldStartPaths.contains(path) ? 120 : 45),
            );
        if ({502, 503, 504}.contains(response.statusCode) &&
            attempt + 1 < attempts) {
          await Future<void>.delayed(retryDelay);
          continue;
        }
        break;
      } on TimeoutException {
        if (attempt + 1 < attempts) {
          await Future<void>.delayed(retryDelay);
          continue;
        }
        throw ApiException(
          'The care service is taking longer than expected. Please try again in a moment.',
          0,
        );
      } catch (_) {
        if (attempt + 1 < attempts) {
          await Future<void>.delayed(retryDelay);
          continue;
        }
        throw ApiException(
          'Could not reach the care service. Please try again in a moment.',
          0,
        );
      }
    }
    final received = response!;
    if (received.statusCode == 401 && authenticated) {
      await signOut();
      onSessionExpired?.call();
      throw ApiException('Your session has ended. Please sign in again.', 401);
    }
    if ({502, 503, 504}.contains(received.statusCode)) {
      throw ApiException(
        'The care service is restarting or temporarily busy. Your records have not been changed. Please retry shortly.',
        received.statusCode,
      );
    }
    Map<String, dynamic> data;
    try {
      data = jsonDecode(received.body) as Map<String, dynamic>;
    } catch (_) {
      throw ApiException(
        received.statusCode >= 500
            ? 'The care service could not finish this request. Please retry. If this continues, contact your clinic.'
            : 'The app received an unexpected server response. Please retry or contact your clinic.',
        received.statusCode,
      );
    }
    if (received.statusCode >= 400) {
      throw ApiException(
        '${data['error'] ?? 'Request failed'}',
        received.statusCode,
      );
    }
    return data;
  }

  Future<void> login(String email, String password) async {
    final result = await request(
      'POST',
      '/patient/login',
      authenticated: false,
      body: {'email': email, 'password': password},
    );
    await storage.write(key: 'patient_token', value: result['token'] as String);
    await storage.write(
      key: 'patient_id',
      value: result['patient_id'] as String,
    );
  }

  Future<void> activate(String linkToken, String password) async => request(
    'POST',
    '/patient/activate',
    authenticated: false,
    body: {'token': linkToken, 'password': password},
  );
  Future<void> recovery(String email) async => request(
    'POST',
    '/patient/recovery',
    authenticated: false,
    body: {'email': email},
  );
  Future<void> resetPassword(String linkToken, String password) async =>
      request(
        'POST',
        '/patient/reset',
        authenticated: false,
        body: {'token': linkToken, 'password': password},
      );
  Future<void> claim(String linkToken) async =>
      request('POST', '/patient/claim', body: {'token': linkToken});
  Future<List<Map<String, dynamic>>> cases() async {
    final rows = ((await request('GET', '/patient/cases'))['cases'] as List)
        .cast<Map<String, dynamic>>();
    final refresh = onCasesRefreshed?.call();
    if (refresh != null) unawaited(refresh.catchError((_) {}));
    return rows;
  }

  Future<List<Map<String, dynamic>>> entries(String kind) async =>
      ((await request('GET', '/patient/entries/$kind'))['entries'] as List)
          .cast<Map<String, dynamic>>();
  Future<bool> addEntry(String kind, Map<String, dynamic> entry) async {
    try {
      await request('POST', '/patient/entries/$kind', body: entry);
      return true;
    } on ApiException catch (e) {
      if (!{0, 502, 503, 504}.contains(e.status)) rethrow;
      final current = await pendingEntries();
      current.removeWhere(
        (item) =>
            item['kind'] == kind &&
            (item['body'] as Map?)?['client_id'] == entry['client_id'],
      );
      current.add({'kind': kind, 'body': entry});
      await _writePending(current);
      return false;
    }
  }

  Future<void> updateEntry(
    String kind,
    String id,
    Map<String, dynamic> entry,
  ) async {
    await request(
      'PUT',
      '/patient/entries/$kind/${Uri.encodeComponent(id)}',
      body: entry,
    );
  }

  Future<void> deleteEntry(String kind, String id) async {
    await request(
      'DELETE',
      '/patient/entries/$kind/${Uri.encodeComponent(id)}',
    );
  }

  Future<String> _queueKey() async {
    final id = await patientId;
    if (id == null) throw ApiException('Sign in before saving an entry.', 401);
    return 'pending_entries_$id';
  }

  Future<List<Map<String, dynamic>>> pendingEntries() async {
    final saved = await storage.read(key: await _queueKey());
    if (saved == null) return [];
    return (jsonDecode(saved) as List).cast<Map<String, dynamic>>();
  }

  Future<void> _writePending(List<Map<String, dynamic>> pending) async {
    await storage.write(key: await _queueKey(), value: jsonEncode(pending));
  }

  Future<int> syncPending() async {
    final pending = await pendingEntries();
    final remaining = <Map<String, dynamic>>[];
    for (var i = 0; i < pending.length; i++) {
      final item = pending[i];
      try {
        await request(
          'POST',
          '/patient/entries/${item['kind']}',
          body: (item['body'] as Map).cast<String, dynamic>(),
        );
      } catch (_) {
        remaining.addAll(pending.skip(i));
        break;
      }
    }
    await _writePending(remaining);
    return remaining.length;
  }

  Future<void> discardPending(int index) async {
    final pending = await pendingEntries();
    if (index < 0 || index >= pending.length) return;
    pending.removeAt(index);
    await _writePending(pending);
  }

  Future<Map<String, dynamic>> assistant(String q) =>
      request('GET', '/patient/assistant?q=${Uri.encodeQueryComponent(q)}');
  Future<Map<String, dynamic>> me() => request('GET', '/patient/me');
  Future<Map<String, dynamic>> summary() => request('GET', '/patient/summary');
  Future<Map<String, dynamic>> exportData() =>
      request('GET', '/patient/export');
  Future<Map<String, dynamic>> requestDeletion() => request(
    'POST',
    '/patient/privacy-requests',
    body: {'kind': 'account_deletion'},
  );
  Future<Uint8List> retinaImage(String caseId) async {
    final saved = await token;
    if (saved == null) throw ApiException('Please sign in again.', 401);
    final response = await client
        .get(
          Uri.parse('$baseUrl/api/v1/patient/cases/$caseId/image'),
          headers: {
            'Authorization': 'Bearer $saved',
            'Cache-Control': 'no-store',
          },
        )
        .timeout(const Duration(seconds: 20));
    if (response.statusCode != 200) {
      throw ApiException('Image could not be loaded.', response.statusCode);
    }
    return response.bodyBytes;
  }
}
