import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:patient_app/main.dart';
import 'package:patient_app/api.dart';
import 'package:patient_app/config_repository.dart';
import 'package:patient_app/health_steps.dart';

void main() {
  testWidgets('selecting Telugu changes the app locale and the sign-in screen', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(360, 780));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    FlutterSecureStorage.setMockInitialValues({});
    await tester.pumpWidget(NetraPatientApp(api: PatientApi()));
    await tester.pumpAndSettle();
    await tester.tap(find.text('English'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('తెలుగు').last);
    await tester.pumpAndSettle();
    final email = find.text('ఇమెయిల్ చిరునామా');
    expect(email, findsOneWidget);
    expect(Localizations.localeOf(tester.element(email)).languageCode, 'te');
    expect(
      await const FlutterSecureStorage().read(key: 'patient_ui_language'),
      'te',
    );
  });

  testWidgets('Care card keeps doctor-review boundary visible', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: Scaffold(body: CardBlock(
      child: Text('Results appear only after a doctor completes the review.')))));
    expect(find.textContaining('doctor completes the review'), findsOneWidget);
  });
  testWidgets('appointment highlights the doctor date and notes', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: Scaffold(body:
      NextAppointmentCard(appointment: {
        'date': '2027-06-12',
        'notes': 'Bring your eye report.',
      }),
    )));
    expect(find.text('Next appointment'), findsOneWidget);
    expect(find.text('Saturday, June 12, 2027'), findsOneWidget);
    expect(find.text('Bring your eye report.'), findsOneWidget);
  });
  testWidgets('home cards open their matching page', (tester) async {
    String? chosen;
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: HomePage(
      api: PatientApi(), configRepo: ConfigRepository(PatientApi()),
      onNavigate: (key) => chosen = key))));
    await tester.pump();
    expect(find.byKey(const Key('home-card-eyes')), findsOneWidget);
    await tester.tap(find.byKey(const Key('home-card-eyes')));
    expect(chosen, 'eyes');
  });
  test('Health Connect uses one stable ID per local day', () {
    expect(healthConnectClientId(DateTime(2026, 10, 15, 8)), 'health-connect:2026-10-15');
    expect(healthConnectClientId(DateTime(2026, 10, 15, 23)), 'health-connect:2026-10-15');
  });
  test('Health Connect handles unavailable, denied and repeated imports', () async {
    final api = FakeStepApi();
    final source = FakeStepSource();
    final importer = HealthSteps(api, source: source, clock: () => DateTime(2026, 10, 15, 10));
    source.isAvailable = false;
    await expectLater(importer.importToday(), throwsA(isA<ApiException>()));
    source.isAvailable = true;
    source.isAllowed = false;
    await expectLater(importer.importToday(), throwsA(isA<ApiException>()));
    source.isAllowed = true;
    await importer.importToday();
    await importer.importToday();
    expect(api.savedSteps.length, 2);
    expect(api.savedSteps[0]['client_id'], api.savedSteps[1]['client_id']);
  });
}

class FakeStepSource implements StepSource {
  bool isAvailable = true, isAllowed = true;
  @override Future<void> configure() async {}
  @override Future<bool> available() async => isAvailable;
  @override Future<bool> authorizeRead() async => isAllowed;
  @override Future<bool> activityPermission() async => isAllowed;
  @override Future<int?> total(DateTime start, DateTime end) async => 1234;
}

class FakeStepApi extends PatientApi {
  final savedSteps = <Map<String, dynamic>>[];
  @override Future<bool> addEntry(String kind, Map<String, dynamic> entry) async {
    savedSteps.add(entry);
    return false;
  }
}
