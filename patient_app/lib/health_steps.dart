import 'package:health/health.dart';
import 'package:flutter/services.dart';
import 'package:permission_handler/permission_handler.dart';
import 'api.dart';

String healthConnectClientId(DateTime localDay) =>
    'health-connect:${localDay.year.toString().padLeft(4, '0')}-${localDay.month.toString().padLeft(2, '0')}-${localDay.day.toString().padLeft(2, '0')}';

class HealthConnectSetup {
  static const _deviceChannel = MethodChannel(
    'org.netrascreen.patient_app/device',
  );

  static Future<bool> isReady() async {
    final health = Health();
    await health.configure();
    return health.isHealthConnectAvailable();
  }

  static Future<({bool available, bool granted})> connection() async {
    final health = Health();
    await health.configure();
    final available = await health.isHealthConnectAvailable();
    final granted =
        available &&
        (await health.hasPermissions(
              [HealthDataType.STEPS],
              permissions: [HealthDataAccess.READ],
            ) ==
            true);
    return (available: available, granted: granted);
  }

  /// Opens the system Health Connect home on Android 14+ and the install flow
  /// on older Android versions. Returning to the app re-checks availability.
  static Future<void> open() =>
      _deviceChannel.invokeMethod('openHealthConnect');
}

abstract class StepSource {
  Future<void> configure();
  Future<bool> available();
  Future<bool> authorizeRead();
  Future<int?> total(DateTime start, DateTime end);
  Future<bool> activityPermission();
}

class HealthConnectStepSource implements StepSource {
  final Health health = Health();
  @override
  Future<void> configure() => health.configure();
  @override
  Future<bool> available() => health.isHealthConnectAvailable();
  @override
  Future<bool> authorizeRead() => health.requestAuthorization(
    [HealthDataType.STEPS],
    permissions: [HealthDataAccess.READ],
  );
  @override
  Future<bool> activityPermission() async =>
      (await Permission.activityRecognition.request()).isGranted;
  @override
  Future<int?> total(DateTime start, DateTime end) =>
      health.getTotalStepsInInterval(start, end);
}

/// Imports one daily Health Connect aggregate. It never adds that count to manual entries.
class HealthSteps {
  HealthSteps(this.api, {StepSource? source, DateTime Function()? clock})
    : source = source ?? HealthConnectStepSource(),
      clock = clock ?? DateTime.now;
  final PatientApi api;
  final StepSource source;
  final DateTime Function() clock;

  Future<({int count, bool synced})> importToday() async {
    await source.configure();
    if (!await source.available()) {
      throw ApiException(
        'Finish Health Connect setup, then return and import again.',
        0,
      );
    }
    if (!await source.activityPermission()) {
      throw ApiException(
        'Activity permission denied. Enter your steps manually.',
        0,
      );
    }
    final allowed = await source.authorizeRead();
    if (!allowed) {
      throw ApiException(
        'Health Connect permission denied. Enter your steps manually.',
        0,
      );
    }
    final localNow = clock();
    final midnight = DateTime(localNow.year, localNow.month, localNow.day);
    final count = await source.total(midnight, localNow);
    if (count == null) {
      throw ApiException(
        'No steps are available from Health Connect today. In your phone health app, enable sharing steps with Health Connect, then return and import again. Manual entries are still available.',
        0,
      );
    }
    final synced = await api.addEntry('steps', {
      'client_id': healthConnectClientId(localNow),
      'recorded_at': midnight.toUtc().toIso8601String(),
      'count': count,
      'source': 'health_connect',
      'sync_at': DateTime.now().toUtc().toIso8601String(),
    });
    if (synced) {
      await api.storage.write(
        key: 'health_connect_last_sync_${await api.patientId}',
        value: DateTime.now().toLocal().toIso8601String(),
      );
    }
    return (count: count, synced: synced);
  }
}
