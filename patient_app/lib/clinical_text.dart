/// Conservative safety prompts based on public CDC patient guidance.
/// Clinical governance must approve wording before release.
String? glucoseSafety(double value, String unit) {
  final mgdl = unit == 'mmol/L' ? value * 18.0182 : value;
  if (mgdl < 60) {
    return 'This reading is very low. Seek urgent medical help now, especially if you feel unwell or confused. Follow your clinician\'s emergency plan.';
  }
  if (mgdl < 70) {
    return 'This reading is low. Follow your clinician\'s low blood sugar plan and contact your care team. Seek urgent help if you cannot safely manage it or feel unwell.';
  }
  if (mgdl >= 300) {
    return 'This reading is very high. Contact your care team promptly. If it stays this high, or you have vomiting, trouble breathing, fruity breath, or high ketones, seek emergency care.';
  }
  return null;
}
