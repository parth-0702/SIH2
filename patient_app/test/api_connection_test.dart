import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/testing.dart';
import 'package:patient_app/api.dart';

void main() {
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
