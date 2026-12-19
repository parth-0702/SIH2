import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_timezone/flutter_timezone.dart';
import 'package:timezone/data/latest_all.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;

class ReminderService {
  ReminderService._();
  static final ReminderService instance = ReminderService._();
  final FlutterLocalNotificationsPlugin plugin = FlutterLocalNotificationsPlugin();
  bool ready = false;

  Future<void> initialize() async {
    if (ready) return;
    tzdata.initializeTimeZones();
    final zone = await FlutterTimezone.getLocalTimezone();
    tz.setLocalLocation(tz.getLocation(zone.identifier));
    await plugin.initialize(settings: const InitializationSettings(
      android: AndroidInitializationSettings('@mipmap/ic_launcher')));
    ready = true;
  }

  Future<void> schedule(int id, DateTime localTime, {bool daily = false, String language = 'en'}) async {
    await initialize();
    final android = plugin.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
    if (await android?.requestNotificationsPermission() == false) {
      throw StateError('Notification permission denied. Reminders stay visible in the app.');
    }
    final scheduled = tz.TZDateTime.from(localTime, tz.local);
    if (!scheduled.isAfter(tz.TZDateTime.now(tz.local))) {
      throw StateError('Choose a future reminder time.');
    }
    final title = {'hi': 'Netra-Screen अनुस्मारक', 'gu': 'Netra-Screen રિમાઇન્ડર',
      'te': 'Netra-Screen గుర్తు చేయింపు'}[language] ?? 'Netra-Screen reminder';
    final body = {'hi': 'अपना देखभाल अनुस्मारक देखने के लिए Netra-Screen खोलें।',
      'gu': 'સંભાળનું રિમાઇન્ડર જોવા Netra-Screen ખોલો.',
      'te': 'మీ సంరక్షణ సూచనను చూడటానికి Netra-Screen తెరవండి.'}[language] ??
      'Open Netra-Screen to review your care reminder.';
    await plugin.zonedSchedule(id: id, title: title,
      body: body,
      scheduledDate: scheduled,
      notificationDetails: const NotificationDetails(android: AndroidNotificationDetails(
        'patient_care', 'Patient care reminders',
        channelDescription: 'Patient-selected reminders for a doctor-approved care plan',
        visibility: NotificationVisibility.secret)),
      androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
      matchDateTimeComponents: daily ? DateTimeComponents.time : null);
  }

  Future<void> cancel(int id) async { await initialize(); await plugin.cancel(id: id); }
  Future<void> cancelAll() async { await initialize(); await plugin.cancelAll(); }
}
