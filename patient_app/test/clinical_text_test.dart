import 'package:flutter_test/flutter_test.dart';
import 'package:patient_app/clinical_text.dart';

void main() {
  test('glucose units identify the same low and high safety prompts', () {
    expect(glucoseSafety(54, 'mg/dL'), contains('urgent'));
    expect(glucoseSafety(3.0, 'mmol/L'), contains('urgent'));
    expect(glucoseSafety(310, 'mg/dL'), contains('very high'));
    expect(glucoseSafety(17.3, 'mmol/L'), contains('very high'));
    expect(glucoseSafety(120, 'mg/dL'), isNull);
  });
}
