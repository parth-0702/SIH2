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
  PatientApi({http.Client? client, FlutterSecureStorage? storage})
      : client = client ?? http.Client(), storage = storage ?? const FlutterSecureStorage();
  final http.Client client;
  final FlutterSecureStorage storage;
  Future<void> Function()? onCasesRefreshed;
  static const configuredUrl = String.fromEnvironment('API_BASE_URL');
  static const productionUrl = 'https://netrascreen.onrender.com';
  String get baseUrl {
    final url = configuredUrl.isNotEmpty
        ? configuredUrl
        : (kDebugMode ? 'http://10.0.2.2:5001' : productionUrl);
    if (url.isEmpty || (!kDebugMode && !url.startsWith('https://'))) {
      throw ApiException('A secure API URL is required for this build.', 0);
    }
    return url.replaceAll(RegExp(r'/$'), '');
  }

  Future<String?> get token => storage.read(key: 'patient_token');
  Future<String?> get patientId => storage.read(key: 'patient_id');
  Future<void> signOut() async {
    await storage.delete(key: 'patient_token');
    await storage.delete(key: 'patient_id');
  }

  Future<Map<String, dynamic>> request(String method, String path,
      {Map<String, dynamic>? body, bool authenticated = true}) async {
    final headers = <String, String>{'Content-Type': 'application/json'};
    if (authenticated) {
      final saved = await token;
      if (saved == null) throw ApiException('Please sign in again.', 401);
      headers['Authorization'] = 'Bearer $saved';
    }
    http.Response response;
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
      response = await client.send(req).then(http.Response.fromStream).timeout(
        Duration(seconds: coldStartPaths.contains(path) ? 120 : 30));
    } on TimeoutException {
      throw ApiException('The care service is taking longer than expected. Please try again in a moment.', 0);
    } catch (_) {
      throw ApiException('Could not reach the care service. Please try again in a moment.', 0);
    }
    Map<String, dynamic> data;
    try { data = jsonDecode(response.body) as Map<String, dynamic>; }
    catch (_) { throw ApiException('The server returned an unreadable response.', response.statusCode); }
    if (response.statusCode >= 400) {
      if (response.statusCode == 401 && authenticated) await signOut();
      throw ApiException('${data['error'] ?? 'Request failed'}', response.statusCode);
    }
    return data;
  }

  Future<void> login(String email, String password) async {
    final result = await request('POST', '/patient/login', authenticated: false,
        body: {'email': email, 'password': password});
    await storage.write(key: 'patient_token', value: result['token'] as String);
    await storage.write(key: 'patient_id', value: result['patient_id'] as String);
  }
  Future<void> activate(String linkToken, String password) async =>
      request('POST', '/patient/activate', authenticated: false,
          body: {'token': linkToken, 'password': password});
  Future<void> recovery(String email) async =>
      request('POST', '/patient/recovery', authenticated: false, body: {'email': email});
  Future<void> resetPassword(String linkToken, String password) async =>
      request('POST', '/patient/reset', authenticated: false,
          body: {'token': linkToken, 'password': password});
  Future<void> claim(String linkToken) async =>
      request('POST', '/patient/claim', body: {'token': linkToken});
  Future<List<Map<String, dynamic>>> cases() async {
    final rows = ((await request('GET', '/patient/cases'))['cases'] as List).cast<Map<String, dynamic>>();
    await onCasesRefreshed?.call();
    return rows;
  }
  Future<List<Map<String, dynamic>>> entries(String kind) async =>
      ((await request('GET', '/patient/entries/$kind'))['entries'] as List).cast<Map<String, dynamic>>();
  Future<bool> addEntry(String kind, Map<String, dynamic> entry) async {
    try {
      await request('POST', '/patient/entries/$kind', body: entry);
      return true;
    } on ApiException catch (e) {
      if (e.status != 0) rethrow;
      final current = await pendingEntries();
      current.removeWhere((item) => item['kind'] == kind &&
        (item['body'] as Map?)?['client_id'] == entry['client_id']);
      current.add({'kind': kind, 'body': entry});
      await _writePending(current);
      return false;
    }
  }
  Future<void> updateEntry(String kind, String id, Map<String, dynamic> entry) async {
    await request('PUT', '/patient/entries/$kind/${Uri.encodeComponent(id)}', body: entry);
  }
  Future<void> deleteEntry(String kind, String id) async {
    await request('DELETE', '/patient/entries/$kind/${Uri.encodeComponent(id)}');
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
        await request('POST', '/patient/entries/${item['kind']}',
          body: (item['body'] as Map).cast<String, dynamic>());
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
  Future<Map<String, dynamic>> exportData() => request('GET', '/patient/export');
  Future<Map<String, dynamic>> requestDeletion() =>
      request('POST', '/patient/privacy-requests', body: {'kind': 'account_deletion'});
  Future<Uint8List> retinaImage(String caseId) async {
    final saved = await token;
    if (saved == null) throw ApiException('Please sign in again.', 401);
    final response = await client.get(Uri.parse('$baseUrl/api/v1/patient/cases/$caseId/image'),
      headers: {'Authorization': 'Bearer $saved', 'Cache-Control': 'no-store'}).timeout(const Duration(seconds: 20));
    if (response.statusCode != 200) throw ApiException('Image could not be loaded.', response.statusCode);
    return response.bodyBytes;
  }
}
