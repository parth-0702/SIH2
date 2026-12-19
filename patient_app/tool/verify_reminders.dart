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
  // Use the same notification channel and inexact alarm as follow-up reminders.
  await ReminderService.instance.schedule(
    110, DateTime.now().add(const Duration(seconds: 15)),
  );
  try {
    for (var attempt = 0; attempt < 90; attempt++) {
      await Future<void>.delayed(const Duration(seconds: 2));
      if ((await plugin.getActiveNotifications()).any((item) => item.id == 110)) {
        debugPrint('NETRA_DELIVERY_PASS Android posted reminder 110');
        return;
      }
    }
    throw StateError('Android did not post the inexact alarm within 180 seconds');
  } finally {
    await ReminderService.instance.cancel(110);
  }
}
