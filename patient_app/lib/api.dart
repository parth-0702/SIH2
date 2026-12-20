import 'dart:convert';
import 'dart:async';
import 'dart:io';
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
  final Map<String, int> _keyRevision = {};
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

  int _session = 0;
  int _revision = 0;
  Future<void> _queueTail = Future.value();

  void _checkSession(int session) {
    if (session != _session) throw ApiException('Session changed.', 401);
  }

  Future<void> signOut() async {
    _session++;
    invalidateReads();
    await storage.delete(key: 'patient_token');
    await storage.delete(key: 'patient_id');
  }

  void invalidateReads() {
    _revision++;
    _readCache.clear();
    _inFlight.clear();
    _keyRevision.clear();
  }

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
    final session = _session;
    final identity = authenticated ? await token : 'public';
    _checkSession(session);
    final revision = _revision;
    final key = '$identity:$path';
    if (forceRefresh) {
      _readCache.remove(key);
      _keyRevision[key] = (_keyRevision[key] ?? 0) + 1;
    }
    final keyRevision = _keyRevision[key] ?? 0;
    final cached = _readCache[key];
    if (!forceRefresh &&
        cached != null &&
        DateTime.now().difference(cached.at).inSeconds < 15) {
      return cached.data;
    }
    if (!forceRefresh) {
      final pending = _inFlight[key];
      if (pending != null) return pending;
    }
    final future = _request(method, path, authenticated: authenticated);
    _inFlight[key] = future;
    try {
      final result = await future;
      if (revision == _revision && keyRevision == (_keyRevision[key] ?? 0)) {
        _readCache[key] = (at: DateTime.now(), data: result);
      }
      return result;
    } finally {
      if (identical(_inFlight[key], future)) _inFlight.remove(key);
    }
  }

  Future<Map<String, dynamic>> _request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    bool authenticated = true,
  }) async {
    final session = _session;
    final headers = <String, String>{
      'Accept': 'application/json',
      if (body != null) 'Content-Type': 'application/json',
    };
    if (authenticated) {
      final saved = await token;
      if (saved == null) throw ApiException('Please sign in again.', 401);
      headers['Authorization'] = 'Bearer $saved';
    }
    http.Response? response;
    final attempts = method == 'GET' ? 2 : 1;
    for (var attempt = 0; attempt < attempts; attempt++) {
      _checkSession(session);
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
    _checkSession(session);
    final received = response!;
    if (received.statusCode == 401 && authenticated) {
      await signOut();
      onSessionExpired?.call();
      throw ApiException('Your session has ended. Please sign in again.', 401);
    }
    if (received.statusCode == 503) {
      try {
        final error = jsonDecode(received.body);
        if (error is Map && error['code'] == 'patient_data_unavailable') {
          throw ApiException(
            'The clinic cannot access patient records right now. Please contact your clinic if this continues.',
            503,
          );
        }
      } on FormatException {
        // A restarting host can return HTML instead of an API response.
      }
    }
    if ({502, 503, 504}.contains(received.statusCode)) {
      throw ApiException(
        path == '/patient/login'
            ? 'The sign-in service is temporarily unavailable. Please try again in a moment.'
            : 'The care service is restarting or temporarily busy. Check your records before trying again.',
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
    final nextToken = result['token'];
    final nextId = result['patient_id'];
    if (nextToken is! String ||
        nextToken.isEmpty ||
        nextId is! String ||
        nextId.isEmpty) {
      throw ApiException('Incomplete sign-in response.', 502);
    }
    await signOut();
    await storage.write(key: 'patient_id', value: nextId);
    await storage.write(key: 'patient_token', value: nextToken);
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
  static const _casesPath = '/patient/cases';

  Future<List<Map<String, dynamic>>> refreshCases() =>
      cases(forceRefresh: true);

  Future<List<Map<String, dynamic>>> cases({bool forceRefresh = false}) async {
    final result = await request('GET', _casesPath, forceRefresh: forceRefresh);
    final rows = (result['cases'] as List).cast<Map<String, dynamic>>();
    final refresh = onCasesRefreshed?.call();
    if (refresh != null) unawaited(refresh.catchError((_) {}));
    return rows;
  }

  Future<List<Map<String, dynamic>>> entries(String kind) async =>
      ((await request('GET', '/patient/entries/$kind'))['entries'] as List)
          .cast<Map<String, dynamic>>();
  Future<bool> addEntry(String kind, Map<String, dynamic> entry) async {
    return _editQueue(_session, (key, pending) async {
      var synced = true;
      try {
        await request('POST', '/patient/entries/$kind', body: entry);
      } on ApiException catch (e) {
        if (!{0, 502, 503, 504}.contains(e.status)) rethrow;
        synced = false;
      }
      final before = pending.length;
      pending.removeWhere(
        (item) =>
            item['kind'] == kind &&
            (item['body'] as Map?)?['client_id'] == entry['client_id'],
      );
      if (!synced) pending.add({'kind': kind, 'body': entry});
      if (!synced || pending.length != before) {
        await storage.write(key: key, value: jsonEncode(pending));
      }
      return synced;
    });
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
    final session = _session;
    final saved = await storage.read(key: await _queueKey());
    _checkSession(session);
    if (saved == null) return [];
    return (jsonDecode(saved) as List).cast<Map<String, dynamic>>();
  }

  // Capture the owner before I/O and serialize each read-modify-write.
  Future<T> _editQueue<T>(
    int session,
    Future<T> Function(String, List<Map<String, dynamic>>) edit,
  ) {
    final result = _queueTail.then((_) async {
      _checkSession(session);
      final key = await _queueKey();
      final saved = await storage.read(key: key);
      _checkSession(session);
      final items = (jsonDecode(saved ?? '[]') as List)
          .cast<Map<String, dynamic>>();
      return edit(key, items);
    });
    _queueTail = result.then<void>((_) {}, onError: (Object _) {});
    return result;
  }

  Future<int> syncPending() {
    final session = _session;
    return _editQueue(session, (key, pending) async {
      for (final item in pending.toList()) {
        _checkSession(session);
        try {
          await request(
            'POST',
            '/patient/entries/${item['kind']}',
            body: (item['body'] as Map).cast<String, dynamic>(),
          );
        } on ApiException catch (e) {
          _checkSession(session);
          // Keep rejected records visible and try the other records in this batch.
          if ({400, 403, 404, 422}.contains(e.status)) continue;
          break;
        }
        pending.remove(item);
        await storage.write(key: key, value: jsonEncode(pending));
      }
      return pending.length;
    });
  }

  Future<void> discardPending(Map<String, dynamic> selected) =>
      _editQueue<void>(_session, (key, pending) async {
        // Sync may have moved or removed the item while confirmation was open.
        final expected = jsonEncode(selected);
        final index = pending.indexWhere(
          (item) => jsonEncode(item) == expected,
        );
        if (index < 0) return;
        pending.removeAt(index);
        await storage.write(key: key, value: jsonEncode(pending));
      });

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
  Future<Uint8List> retinaImage(String caseId) => eyeImage(caseId, null);

  Future<Uint8List> eyeImage(String caseId, String? side) async {
    final session = _session;
    final saved = await token;
    _checkSession(session);
    if (saved == null) throw ApiException('Please sign in again.', 401);
    final response = await client
        .get(
          Uri.parse(
            '$baseUrl/api/v1/patient/cases/$caseId/image',
          ).replace(queryParameters: side == null ? null : {'eye': side}),
          headers: {
            'Authorization': 'Bearer $saved',
            'Cache-Control': 'no-store',
          },
        )
        .timeout(const Duration(seconds: 20));
    _checkSession(session);
    if (response.statusCode == 401) {
      await signOut();
      onSessionExpired?.call();
    }
    if (response.statusCode != 200) {
      throw ApiException('Image could not be loaded.', response.statusCode);
    }
    return response.bodyBytes;
  }

  Future<Map<String, dynamic>?> walkthrough(String caseId) async {
    final list = await walkthroughs(caseId);
    return list.isEmpty ? null : list.first;
  }

  Future<List<Map<String, dynamic>>> walkthroughs(String caseId) async {
    final data = await request(
      'GET',
      '/patient/cases/$caseId/walkthrough',
      forceRefresh: true,
    );
    final rawList = data['walkthroughs'];
    if (rawList is List) {
      return rawList.whereType<Map<String, dynamic>>().toList();
    }
    final raw = data['walkthrough'];
    return raw is Map<String, dynamic> ? [raw] : const [];
  }

  Future<Uint8List> doctorPhoto(String caseId, {String? version}) async {
    final session = _session;
    final saved = await token;
    _checkSession(session);
    if (saved == null) throw ApiException('Please sign in again.', 401);
    final response = await client
        .get(
          Uri.parse('$baseUrl/api/v1/patient/cases/$caseId/doctor-photo')
              .replace(queryParameters: version == null ? null : {'version': version}),
          headers: {
            'Authorization': 'Bearer $saved',
            'Cache-Control': 'no-store',
          },
        )
        .timeout(const Duration(seconds: 20));
    _checkSession(session);
    if (response.statusCode == 401) {
      await signOut();
      onSessionExpired?.call();
    }
    if (response.statusCode != 200) {
      throw ApiException('Doctor photo unavailable.', response.statusCode);
    }
    return response.bodyBytes;
  }

  Future<Directory?> createWalkthroughDirectory() =>
      Directory.systemTemp.createTemp('netra_wt_');

  /// Download walkthrough audio or video once into a local temp file so
  /// Android/iOS playback runs smoothly offline without mid-playback HTTP
  /// range-request stalls or Atlas re-fetches.
  Future<File?> downloadWalkthroughMedia(
    String caseId,
    String kind,
    String version,
    Directory tempDir,
  ) async {
    final session = _session;
    final saved = await token;
    _checkSession(session);
    if (saved == null) throw ApiException('Please sign in again.', 401);
    final uri = Uri.parse(
      '$baseUrl/api/v1/patient/cases/$caseId/walkthrough/media',
    ).replace(queryParameters: {'kind': kind, 'version': version});
    final attempts = 2;
    for (var attempt = 0; attempt < attempts; attempt++) {
      _checkSession(session);
      IOSink? sink;
      File? target;
      try {
        final req = http.Request('GET', uri)
          ..headers['Authorization'] = 'Bearer $saved'
          ..headers['Cache-Control'] = 'no-store';
        final streamed = await client
            .send(req)
            .timeout(const Duration(seconds: 60));
        _checkSession(session);
        if (streamed.statusCode == 401) {
          await signOut();
          onSessionExpired?.call();
          throw ApiException('Your session has ended. Please sign in again.', 401);
        }
        if ({502, 503, 504}.contains(streamed.statusCode) &&
            attempt + 1 < attempts) {
          await streamed.stream.drain<void>();
          await Future<void>.delayed(retryDelay);
          continue;
        }
        if (streamed.statusCode != 200) {
          throw ApiException(
            'Walkthrough $kind could not be loaded.',
            streamed.statusCode,
          );
        }
        final ctype = (streamed.headers['content-type'] ?? '').toLowerCase();
        final ext = kind == 'video'
            ? (ctype.contains('webm') ? 'webm' : 'mp4')
            : (ctype.contains('wav')
                  ? 'wav'
                  : (ctype.contains('mp4') || ctype.contains('m4a')
                        ? 'm4a'
                        : (ctype.contains('mpeg') || ctype.contains('mp3')
                              ? 'mp3'
                              : (ctype.contains('ogg') ? 'ogg' : 'webm'))));
        target = File('${tempDir.path}/${kind}_$version.$ext');
        sink = target.openWrite();
        final maxBytes = kind == 'video' ? 25 * 1024 * 1024 : 10 * 1024 * 1024;
        var total = 0;
        await for (final chunk in streamed.stream.timeout(
          const Duration(seconds: 60),
        )) {
          _checkSession(session);
          total += chunk.length;
          if (total > maxBytes) {
            throw ApiException('Walkthrough $kind exceeded size limit.', 413);
          }
          sink.add(chunk);
        }
        await sink.flush();
        await sink.close();
        sink = null;
        if (total == 0) {
          throw ApiException('Walkthrough $kind is empty.', 502);
        }
        final expectedLength = streamed.contentLength;
        if (expectedLength != null && expectedLength > 0 && total != expectedLength) {
          throw ApiException('Walkthrough $kind download was incomplete.', 502);
        }
        return target;
      } on ApiException {
        await sink?.close().catchError((_) {});
        if (target != null && target.existsSync()) {
          try {
            target.deleteSync();
          } catch (_) {}
        }
        rethrow;
      } catch (_) {
        await sink?.close().catchError((_) {});
        if (target != null && target.existsSync()) {
          try {
            target.deleteSync();
          } catch (_) {}
        }
        if (attempt + 1 < attempts) {
          await Future<void>.delayed(retryDelay);
          continue;
        }
        rethrow;
      }
    }
    return null;
  }
}
