import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:patient_app/api.dart';
import 'package:patient_app/main.dart';

void main() {
  testWidgets('Profile text size changes the displayed text and persists', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(360, 800));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    FlutterSecureStorage.setMockInitialValues({
      'patient_token': 'test-token',
      'patient_id': 'test-patient',
    });
    Future<void> launch() async {
      final api = PatientApi(
        client: MockClient((request) async {
          switch (request.url.path) {
            case '/api/v1/patient/login':
              return http.Response(
                '{"patient_id":"test-patient","token":"test-token"}',
                200,
              );
            case '/api/v1/patient/cases':
              return http.Response('{"cases":[]}', 200);
            case '/api/v1/patient/me':
              return http.Response(
                '{"name":"Sam","email":"sam@example.test"}',
                200,
              );
            default:
              return http.Response('', 503);
          }
        }),
      );
      await tester.pumpWidget(NetraPatientApp(key: UniqueKey(), api: api));
      await tester.pumpAndSettle();
    }

    Future<void> openTab(IconData icon) async {
      await tester.tap(
        find.descendant(
          of: find.byType(NavigationBar),
          matching: find.byIcon(icon),
        ),
      );
      await tester.pumpAndSettle();
    }

    Future<void> selectSize(String current, String next) async {
      await tester.scrollUntilVisible(
        find.text(current),
        250,
        scrollable: find.byType(Scrollable).first,
        maxScrolls: 8,
      );
      await Scrollable.ensureVisible(
        tester.element(find.text(current)),
        alignment: 0.75,
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text(current));
      await tester.pumpAndSettle();
      await tester.tap(find.text(next).last);
      await tester.pumpAndSettle();
      await tester.drag(find.byType(ListView).first, const Offset(0, 900));
      await tester.pumpAndSettle();
    }

    await launch();
    final home = find.text('Your care, clearly');
    final homeHeight = tester.getSize(home).height;
    await openTab(Icons.person_outline);
    final name = find.text('Sam');
    final normal = tester.getSize(name).height;
    await selectSize('Standard', 'Large');
    expect(tester.getSize(name).height, greaterThan(normal));
    final large = tester.getSize(name).height;
    await selectSize('Large', 'Extra large');
    expect(tester.getSize(name).height, greaterThan(large));
    await openTab(Icons.home_outlined);
    expect(tester.getSize(home).height, greaterThan(homeHeight));
    await launch();
    expect(tester.getSize(home).height, greaterThan(homeHeight));
    await const FlutterSecureStorage().delete(key: 'patient_token');
    await const FlutterSecureStorage().delete(key: 'patient_id');
    await launch();
    await tester.enterText(find.byType(TextField).first, 'sam@example.test');
    await tester.enterText(find.byType(TextField).last, 'test-password');
    final signIn = find.widgetWithText(ElevatedButton, 'Sign in');
    await tester.ensureVisible(signIn);
    await tester.tap(signIn);
    await tester.pumpAndSettle();
    expect(tester.getSize(home).height, greaterThan(homeHeight));
    await openTab(Icons.person_outline);
    await selectSize('Extra large', 'Standard');
    expect(tester.getSize(name).height, normal);
  });
}
