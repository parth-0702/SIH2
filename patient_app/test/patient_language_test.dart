import 'package:flutter_test/flutter_test.dart';
import 'package:patient_app/patient_language.dart';

void main() {
  test('patient headings use everyday words', () {
    expect(patientPlanLabel('clinical_findings'), 'WHAT YOUR DOCTOR FOUND');
    expect(patientPlanLabel('nutrition_guidance'), 'FOOD AND DRINK');
  });
  test('no permission stays no permission, limited stays limited', () {
    expect(
      patientPlanText('activity_clearance', 'none'),
      contains('not given permission'),
    );
    expect(
      patientPlanText('activity_clearance', 'limited'),
      contains('within the limits'),
    );
  });
  test('plain display keeps warnings and never changes medicines or doses', () {
    expect(
      patientPlanText(
        'activity_restrictions',
        'No Valsalva. Retinal hemorrhage needs clinician review.',
      ),
      'No holding your breath while pushing or straining. bleeding at the back of the eye needs doctor or care professional review.',
    );
    const prescription =
        'Glucose 15 g; review renal function. Do not change dose.';
    expect(patientPlanText('prescription', prescription), prescription);
    expect(
      patientPlanText('medication_schedule', '08:00 — 1 tablet'),
      '08:00 — 1 tablet',
    );
  });
}
