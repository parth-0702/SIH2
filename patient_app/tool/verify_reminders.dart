// Test entry point for a disposable emulator. Uses only derived reminder IDs.
import 'package:flutter/widgets.dart';
import 'package:patient_app/config_reminders.dart';
import 'package:patient_app/reminder_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final date = DateTime.now().add(const Duration(days: 10));
  final config = {
    'features': {'reminders': true},
    'doctor_plan': {'follow_up_date': date.toIso8601String().split('T').first},
    'follow_up': {'reminder_lead_days': [7, 1]},
  };
  final plugin = ReminderService.instance.plugin;
  Future<List<int>> pending() async =>
      (await plugin.pendingNotificationRequests())
          .map((item) => item.id)
          .where((id) => id >= 100 && id <= 110)
          .toList()..sort();
  await rescheduleConfigReminders(config);
  final scheduled = await pending();
  if (scheduled.join(',') != '100,101') {
    throw StateError('Missing Android reminders: $scheduled');
  }
  await rescheduleConfigReminders({'features': {'reminders': false}});
  if ((await pending()).isNotEmpty) throw StateError('Stale reminders');
  debugPrint('NETRA_REMINDERS_PASS Android queued $scheduled and cleared both');
}
