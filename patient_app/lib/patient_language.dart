/// Display-only explanations. Stored doctor instructions and medicines stay intact.
String patientPlanLabel(String key) {
  const labels = {
    'activity_clearance': 'EXERCISE PERMISSION',
    'activity_restrictions': 'EXERCISE SAFETY',
    'approved_activities': 'ACTIVITIES YOUR DOCTOR APPROVED',
    'clinical_findings': 'WHAT YOUR DOCTOR FOUND',
    'glucose_instructions': 'CHECKING YOUR BLOOD SUGAR',
    'glucose_targets': 'YOUR BLOOD SUGAR TARGETS',
    'nutrition_guidance': 'FOOD AND DRINK',
    'precautions': 'THINGS TO WATCH FOR',
    'follow_up': 'YOUR NEXT CHECK-UP',
    'follow_up_date': 'NEXT CHECK-UP DATE',
    'follow_up_interval': 'WHEN TO COME BACK',
    'referral_instructions': 'SEEING ANOTHER DOCTOR',
    'prescription': 'YOUR PRESCRIPTION',
    'medication_schedule': 'WHEN TO TAKE YOUR MEDICINE',
    'step_goal': 'YOUR DAILY STEP GOAL',
  };
  return labels[key] ?? key.replaceAll('_', ' ').toUpperCase();
}

String patientPlanText(String key, dynamic value) {
  if (key == 'activity_clearance') {
    return switch (value) {
      'none' => 'Your doctor has not given permission to exercise yet.',
      'limited' =>
        'Only do the activities your doctor has allowed, within the limits in your plan.',
      'approved' =>
        'Follow the activities and limits your doctor approved below.',
      _ => '$value',
    };
  }
  if (value is List) return value.map((item) => '$item').join(' • ');
  if (value is Map) {
    return value.entries
        .where((entry) => entry.key != 'schema_version')
        .map((entry) => '${patientPlanLabel('${entry.key}')}: ${entry.value}')
        .join('\n');
  }
  // Do not translate prescriptions, doses, measurements or free-text doctor notes.
  if (!{
    'clinical_findings',
    'activity_restrictions',
    'precautions',
    'glucose_instructions',
    'nutrition_guidance',
  }.contains(key)) {
    return '$value';
  }
  var text = '$value';
  const explanations = {
    'Valsalva': 'holding your breath while pushing or straining',
    'retinal hemorrhage': 'bleeding at the back of the eye',
    'retinal detachment':
        'the light-sensitive layer at the back of the eye coming loose',
    'contraindications': 'health reasons an activity may be unsafe',
    'clinician': 'doctor or care professional',
    'glycemic': 'blood sugar',
    'glucose': 'blood sugar',
    'renal': 'kidney',
    'cardiovascular': 'heart and blood vessel',
  };
  for (final entry in explanations.entries) {
    text = text.replaceAll(
      RegExp('\\b${RegExp.escape(entry.key)}\\b', caseSensitive: false),
      entry.value,
    );
  }
  return text;
}

// Show decisions together, keeping every other approved field in its original order.
Iterable<MapEntry<String, dynamic>> orderedPlanItems(
  Map<String, dynamic> plan,
) sync* {
  const priority = [
    'precautions',
    'nutrition_guidance',
    'activity_clearance',
    'approved_activities',
    'activity_restrictions',
  ];
  for (final key in priority) {
    if (plan.containsKey(key)) yield MapEntry(key, plan[key]);
  }
  yield* plan.entries.where((entry) => !priority.contains(entry.key));
}
