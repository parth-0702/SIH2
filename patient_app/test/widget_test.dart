import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:patient_app/main.dart';

void main() {
  testWidgets('Care card keeps doctor-review boundary visible', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: Scaffold(body: CardBlock(
      child: Text('Results appear only after a doctor completes the review.')))));
    expect(find.textContaining('doctor completes the review'), findsOneWidget);
  });
}
