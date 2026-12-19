import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:patient_app/api.dart';

void main() {
  test('sign-in distinguishes patient storage errors from a restarting host', () async {
    for (final sample in {
      '{"code":"patient_data_unavailable"}': 'cannot access patient records',
      '<html>Restarting</html>': 'sign-in service is temporarily unavailable',
    }.entries) {
      final api = PatientApi(client: MockClient((_) async => http.Response(sample.key, 503)));
      await expectLater(
        api.login('nobody@example.invalid', 'invalid'),
        throwsA(isA<ApiException>().having((e) => e.message, 'message', contains(sample.value))),
      );
    }
  });

  test('login timeout explains service delay instead of blaming device internet', () async {
    final api = PatientApi(client: MockClient((_) async => throw TimeoutException('backend waking')));
    await expectLater(
      api.request('POST', '/patient/login', authenticated: false,
          body: {'email': 'nobody@example.invalid', 'password': 'invalid'}),
      throwsA(isA<ApiException>().having((e) => e.message, 'message',
          contains('care service is taking longer'))),
    );
  });
}
