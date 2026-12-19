import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:patient_app/plan_sources.dart';
import 'package:patient_app/patient_widgets.dart';
import 'package:patient_app/patient_language.dart';

void main() {
  testWidgets('food lines and free text stay visible on narrow screens', (
    tester,
  ) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: SizedBox(
            width: 280,
            child: DoctorPlanTable(
              guidance:
                  'Choose: Example meal\nLimit: Example drink\nDoctor note stays intact.',
            ),
          ),
        ),
      ),
    );
    expect(find.text('Choose: Example meal'), findsOneWidget);
    expect(find.text('Limit: Example drink'), findsOneWidget);
    expect(find.text('Doctor note stays intact.'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  test('exercise decisions stay together and all plan fields survive', () {
    final ordered = orderedPlanItems({
      'prescription': 'unchanged',
      'activity_restrictions': 'limits',
      'nutrition_guidance': 'meal',
      'activity_clearance': 'none',
      'precautions': 'warning',
    });
    expect(ordered.map((entry) => entry.value), [
      'warning',
      'meal',
      'none',
      'limits',
      'unchanged',
    ]);
  });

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
        home: Scaffold(body: PlanSources(plan: plan)),
      ),
    );
    expect(find.textContaining('Gemini AI'), findsNothing);
    await tester.tap(find.text('About this plan and its sources'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Gemini AI'), findsOneWidget);
    expect(find.textContaining('Your doctor changed'), findsOneWidget);
    expect(find.text('ADA Diabetes Plate'), findsOneWidget);
  });
}
