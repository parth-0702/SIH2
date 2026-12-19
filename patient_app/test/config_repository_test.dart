import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:patient_app/api.dart';
import 'package:patient_app/config_repository.dart';
import 'package:patient_app/config_reminders.dart';

void main() {
  test('corrupt and incomplete configuration falls back to restrictive default', () {
    expect(ConfigRepository.parse('{broken'), isNull);
    expect(ConfigRepository.parse('{}'), isNull);
    final repo = ConfigRepository(PatientApi());
    expect(repo.enabled('exercise'), isFalse);
    expect(repo.section('exercise')['allowed_activities'], isEmpty);
  });

  test('tab visibility and text scale are read from configuration', () {
    final source = jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
    (source['ui'] as Map)['hidden_tabs'] = ['eyes'];
    (source['ui'] as Map)['tab_order'] = ['records', 'home', 'profile'];
    (source['profile'] as Map)['text_scale'] = 1.4;
    final repo = ConfigRepository(PatientApi())..config = ConfigRepository.parse(jsonEncode(source))!;
    expect(repo.tabs.first, 'records');
    expect(repo.tabs.contains('eyes'), isFalse);
    expect(repo.textScale, 1.4);
  });

  test('derived reminders need doctor date and enabled flag', () {
    final config = jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
    final now = DateTime(2026, 1, 1);
    expect(configReminderTimes(config, now), isEmpty);
    (config['doctor_plan'] as Map)['follow_up_date'] = '2026-01-20';
    (config['follow_up'] as Map)['reminder_lead_days'] = [1, 3];
    expect(configReminderTimes(config, now), isEmpty);
    (config['features'] as Map)['reminders'] = true;
    expect(configReminderTimes(config, now), [DateTime(2026, 1, 19, 9), DateTime(2026, 1, 17, 9)]);
  });

  test('each supported language translates navigation and falls back to English', () {
    for (final language in ['en', 'hi', 'gu', 'te']) {
      final repo = ConfigRepository(PatientApi());
      (repo.config['profile'] as Map)['preferred_language'] = language;
      expect(repo.tr('records'), isNotEmpty);
      expect(repo.tr('home_title'), isNotEmpty);
      expect(repo.tr('unknown_key'), 'unknown_key');
      if (language == 'te') {
        expect(repo.tr('eyes'), 'కంటి ఆరోగ్యం');
        expect(repo.tr('watch_explanation'), 'మీ వైద్యుడి వివరణను చూడండి');
      }
    }
    final repo = ConfigRepository(PatientApi());
    (repo.config['profile'] as Map)['preferred_language'] = 'xx';
    expect(repo.language, 'en');
    expect(repo.tr('records'), 'Records');
  });
}
