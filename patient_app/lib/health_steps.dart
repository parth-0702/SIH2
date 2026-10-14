import 'package:health/health.dart';
import 'package:permission_handler/permission_handler.dart';
import 'api.dart';

/// Imports one daily Health Connect aggregate. It never adds that count to manual entries.
class HealthSteps {
  HealthSteps(this.api);
  final PatientApi api;
  final Health health = Health();

  Future<({int count, bool synced})> importToday() async {
    await health.configure();
    if (!await health.isHealthConnectAvailable()) {
      throw ApiException('Health Connect is unavailable. Enter your steps manually.', 0);
    }
    if (!await Permission.activityRecognition.request().isGranted) {
      throw ApiException('Activity permission denied. Enter your steps manually.', 0);
    }
    final allowed = await health.requestAuthorization([HealthDataType.STEPS],
        permissions: [HealthDataAccess.READ]);
    if (!allowed) throw ApiException('Health Connect permission denied. Enter your steps manually.', 0);
    final localNow = DateTime.now();
    final midnight = DateTime(localNow.year, localNow.month, localNow.day);
    final count = await health.getTotalStepsInInterval(midnight, localNow);
    if (count == null) throw ApiException('No step total is available today.', 0);
    final day = '${localNow.year.toString().padLeft(4, '0')}-${localNow.month.toString().padLeft(2, '0')}-${localNow.day.toString().padLeft(2, '0')}';
    final synced = await api.addEntry('steps', {'client_id': 'health-connect:$day',
      'recorded_at': midnight.toUtc().toIso8601String(), 'count': count,
      'source': 'health_connect', 'sync_at': DateTime.now().toUtc().toIso8601String()});
    return (count: count, synced: synced);
  }
}
