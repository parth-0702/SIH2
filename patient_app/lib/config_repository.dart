import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'api.dart';

const safePatientConfig = <String, dynamic>{
  'schema_version': 1,
  'features': {'exercise': false, 'meal_logging': true, 'glucose_logging': true,
    'hba1c_logging': true, 'steps': true, 'assistant': false, 'reminders': false},
  'exercise': {'allowed_activities': <String>[], 'requires_doctor_clearance': true,
    'max_session_seconds': null},
  'monitoring': {'glucose_frequency': {'per_day': 0, 'contexts': <String>[]},
    'hba1c_interval_days': null, 'steps_goal_source': 'care_plan', 'steps_goal_default': null},
  'follow_up': {'interval_days': null, 'reminder_lead_days': <int>[], 'overdue_escalation_days': null},
  'alerts': {'urgency_level': 'routine', 'banner_key': '', 'warning_sign_keys': <String>[]},
  'content': {'message_keys': <String>[]},
  'ui': {'tab_order': ['home', 'eyes', 'records', 'activity', 'profile'], 'hidden_tabs': <String>[]},
  'profile': {'preferred_language': 'en', 'text_scale': 1.0, 'simplified_mode': false,
    'literacy_support': false, 'treatment_type': 'unspecified'},
  'doctor_plan': <String, dynamic>{},
};

class ConfigRepository extends ChangeNotifier {
  ConfigRepository(this.api, {this.onVersionChanged});
  final PatientApi api;
  final Future<void> Function(Map<String, dynamic>)? onVersionChanged;
  Map<String, dynamic> config = jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
  Map<String, String> messages = {};
  String? version;
  bool updatedNotice = false;

  Map<String, dynamic> section(String key) => (config[key] is Map)
      ? Map<String, dynamic>.from(config[key] as Map) : {};
  bool enabled(String key) => section('features')[key] == true;
  bool get simplified => section('profile')['simplified_mode'] == true;
  int get glucoseCount {
    final frequency = section('monitoring')['glucose_frequency'];
    final count = frequency is Map ? frequency['per_day'] : null;
    return count is int && count >= 0 && count <= 12 ? count : 0;
  }
  double get textScale {
    final value = section('profile')['text_scale'];
    return value is num && value >= 0.8 && value <= 1.8 ? value.toDouble() : 1.0;
  }
  String label(String key, String fallback) => messages[key] ?? fallback;
  List<String> get tabs {
    const known = {'home', 'eyes', 'records', 'activity', 'profile'};
    final ui = section('ui');
    final hidden = (ui['hidden_tabs'] as List? ?? []).whereType<String>().toSet();
    final requested = (ui['tab_order'] as List? ?? known.toList()).whereType<String>();
    final visible = [...requested, ...known].where((key) => known.contains(key) && !hidden.contains(key) &&
        (key != 'activity' || enabled('exercise') || enabled('steps'))).toSet().toList();
    if (!visible.contains('profile')) visible.add('profile');
    return visible;
  }

  static Map<String, dynamic>? parse(String? raw) {
    if (raw == null) return null;
    try {
      final value = jsonDecode(raw);
      if (value is! Map || value['schema_version'] != 1 ||
          value['features'] is! Map || value['ui'] is! Map || value['profile'] is! Map) {
        return null;
      }
      final features = value['features'] as Map;
      if (features['exercise'] is! bool || features['glucose_logging'] is! bool) return null;
      final next = jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
      for (final key in next.keys) {
        if (value[key] is Map && next[key] is Map) {
          final allowed = next[key] as Map;
          for (final entry in (value[key] as Map).entries) {
            if (allowed.containsKey(entry.key)) allowed[entry.key] = entry.value;
          }
        }
      }
      if ((next['features'] as Map).values.any((item) => item is! bool)) return null;
      final exercise = next['exercise'] as Map;
      if (exercise['allowed_activities'] is! List ||
          (exercise['allowed_activities'] as List).any((item) => item is! String)) {
        return null;
      }
      final ui = next['ui'] as Map;
      for (final key in ['tab_order', 'hidden_tabs']) {
        if (ui[key] is! List || (ui[key] as List).any((item) => item is! String)) return null;
      }
      final profile = next['profile'] as Map;
      final scale = profile['text_scale'];
      if (scale is! num || scale < 0.8 || scale > 1.8 || profile['simplified_mode'] is! bool) return null;
      return next;
    } catch (_) { return null; }
  }

  Future<String> _prefix() async => 'patient_config_${await api.patientId ?? 'anonymous'}';
  Future<void> loadCached() async {
    final prefix = await _prefix();
    final cached = parse(await api.storage.read(key: '${prefix}_data'));
    if (cached != null) {
      config = cached;
      version = await api.storage.read(key: '${prefix}_version');
      notifyListeners();
    }
    await _loadCatalogCache();
  }

  Future<void> refresh() async {
    final prefix = await _prefix();
    try {
      final token = await api.token;
      if (token == null) return;
      final response = await api.client.get(Uri.parse('${api.baseUrl}/api/v1/patient/config'),
        headers: {'Authorization': 'Bearer $token', if (version != null) 'If-None-Match': '"$version"'}).timeout(const Duration(seconds: 20));
      if (response.statusCode == 304) return;
      if (response.statusCode != 200) return;
      final payload = jsonDecode(response.body);
      if (payload is! Map || payload['config_version'] is! String) return;
      final parsed = parse(jsonEncode(payload['config']));
      if (parsed == null) return;
      final nextVersion = payload['config_version'] as String;
      final changed = version != null && version != nextVersion;
      config = parsed; version = nextVersion; updatedNotice = changed;
      await api.storage.write(key: '${prefix}_data', value: jsonEncode(parsed));
      await api.storage.write(key: '${prefix}_version', value: nextVersion);
      notifyListeners();
      await _refreshCatalog();
      if (changed) await onVersionChanged?.call(parsed);
    } catch (_) { /* Retain last good config or restrictive fallback. */ }
  }

  Future<void> _loadCatalogCache() async {
    final raw = await api.storage.read(key: '${await _prefix()}_catalog');
    try { if (raw != null) messages = Map<String, String>.from(jsonDecode(raw) as Map); }
    catch (_) { messages = {}; }
    notifyListeners();
  }

  Future<void> _refreshCatalog() async {
    try {
      final language = section('profile')['preferred_language'] as String? ?? 'en';
      final payload = await api.request('GET', '/patient/catalog?language=$language');
      messages = Map<String, String>.from(payload['messages'] as Map);
      await api.storage.write(key: '${await _prefix()}_catalog', value: jsonEncode(messages));
      notifyListeners();
    } catch (_) { /* Keep reviewed cached wording. */ }
  }

  Future<void> savePreferences({String? language, double? textScale, bool? simplified}) async {
    final body = <String, dynamic>{};
    if (language != null) { body['preferred_language'] = language; }
    if (textScale != null) { body['text_scale'] = textScale; }
    if (simplified != null) { body['simplified_mode'] = simplified; }
    await api.request('PUT', '/patient/profile', body: body);
    await refresh();
  }

  void dismissNotice() { updatedNotice = false; notifyListeners(); }
  void reset() {
    config = jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
    version = null; updatedNotice = false; messages = {};
    notifyListeners();
  }
}
