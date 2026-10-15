import 'reminder_service.dart';

List<DateTime> configReminderTimes(Map<String, dynamic> config, DateTime now) {
  final features = config['features'];
  if (features is! Map || features['reminders'] != true) return [];
  final plan = config['doctor_plan'];
  final followUp = config['follow_up'];
  if (plan is! Map || followUp is! Map || plan['follow_up_date'] is! String) return [];
  final date = DateTime.tryParse(plan['follow_up_date'] as String);
  if (date == null) return [];
  final leads = (followUp['reminder_lead_days'] as List? ?? []).whereType<int>().take(11);
  return [for (final days in leads)
    DateTime(date.year, date.month, date.day, 9).subtract(Duration(days: days))]
      .where((when) => when.isAfter(now)).toList();
}

Future<void> rescheduleConfigReminders(Map<String, dynamic> config) async {
  // IDs 100-110 are reserved for derived follow-up reminders. User-selected
  // medication reminders use their existing IDs and are never cancelled here.
  for (var id = 100; id <= 110; id++) {
    try { await ReminderService.instance.cancel(id); } catch (_) { /* platform unavailable */ }
  }
  final times = configReminderTimes(config, DateTime.now());
  final profile = config['profile'];
  final language = profile is Map && profile['preferred_language'] is String
      ? profile['preferred_language'] as String : 'en';
  for (var i = 0; i < times.length; i++) {
    try { await ReminderService.instance.schedule(100 + i, times[i], language: language); } catch (_) { /* permission denied */ }
  }
}
