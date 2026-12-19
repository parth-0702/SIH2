import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:patient_app/plan_sources.dart';

void main() {
  testWidgets('approved plans distinguish doctor edits from draft sources', (
    tester,
  ) async {
    const plan = {
      'draft_sources': {
        'mode': 'gemini_patient_specific',
        'fields': {
          'nutrition_guidance': {
            'edited': true,
            'references': [
              {
                'title': 'ADA Diabetes Plate',
                'url': 'https://diabetesfoodhub.org/blog/what-diabetes-plate',
              },
            ],
          },
        },
      },
    };
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Column(
            children: [
              PlanOrigin(plan: plan),
              PlanSources(plan: plan, field: 'nutrition_guidance'),
              PlanSources(plan: plan, field: 'prescription'),
            ],
          ),
        ),
      ),
    );
    expect(find.textContaining('Gemini AI'), findsOneWidget);
    await tester.tap(find.text('Where did this come from?'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Your doctor changed'), findsOneWidget);
    expect(find.text('ADA Diabetes Plate'), findsOneWidget);
  });
}
