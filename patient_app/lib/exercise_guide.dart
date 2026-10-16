import 'package:flutter/material.dart';

/// Practical descriptions only for activities the doctor already selected.
/// No default dose, target or exercise clearance is created here.
({String title, List<String> steps, bool camera}) exerciseGuide(
  String activity,
) {
  final name = activity.trim().toLowerCase();
  if (RegExp(r'chair (stand|rise)|sit.to.stand').hasMatch(name)) {
    return (
      title: activity,
      camera: true,
      steps: [
        'Use a stable chair that cannot slide. Keep the area clear and use the support your doctor advised.',
        'Sit with both feet on the floor. When ready, stand slowly, then sit down with control.',
        'Breathe normally. Follow only the number and pace your doctor gave you. The camera counts movement; it does not check medical safety.',
      ],
    );
  }
  if (name.contains('walk')) {
    return (
      title: activity,
      camera: false,
      steps: [
        'Choose a clear, level route and wear comfortable shoes. Use your usual walking aid if advised.',
        'Walk at the pace your doctor allowed. Keep your breathing comfortable and take breaks as instructed.',
        'Follow your personal time or step limit. There is no automatic target from your eye-check grade.',
      ],
    );
  }
  if (name.contains('seated') || name.contains('chair exercise')) {
    return (
      title: activity,
      camera: false,
      steps: [
        'Sit upright on a stable chair with your feet supported.',
        'Do only the seated movements your doctor demonstrated. Move gently without forcing a stretch.',
        'Follow your doctor’s limits. Ask for a demonstration if the exact movement is unclear.',
      ],
    );
  }
  if (name.contains('balance')) {
    return (
      title: activity,
      camera: false,
      steps: [
        'Use a clear area beside a stable support, with supervision if your doctor advised it.',
        'Practise only the balance movement your doctor showed you. Do not try unsupported movements on your own.',
        'Stop if you feel unsteady. Ask your doctor to demonstrate the movement before you begin.',
      ],
    );
  }
  if (name.contains('cycl')) {
    return (
      title: activity,
      camera: false,
      steps: [
        'Use a stable stationary cycle. Adjust the seat and get help getting on or off if needed.',
        'Use only the resistance and pace your doctor allowed. Breathe normally; do not strain.',
        'Follow your personal duration limit. The app does not choose one for you.',
      ],
    );
  }
  return (
    title: activity,
    camera: false,
    steps: [
      'This activity was listed by your doctor. Ask your care team to demonstrate the exact movement and explain your limits before starting.',
      'Camera counting is available only for approved chair-rise movements, not for every activity.',
    ],
  );
}

class ExerciseGuideCard extends StatelessWidget {
  const ExerciseGuideCard({
    super.key,
    required this.activity,
    this.video,
    this.restrictions,
    this.onWatch,
    this.onCamera,
  });
  final String activity;
  final Map<String, dynamic>? video;
  final String? restrictions;
  final Future<void> Function(String url)? onWatch;
  final VoidCallback? onCamera;
  @override
  Widget build(BuildContext context) {
    final guide = exerciseGuide(activity);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(
                  Icons.check_circle_outline,
                  color: Color(0xff287453),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    guide.title,
                    style: const TextStyle(
                      fontSize: 19,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            for (var i = 0; i < guide.steps.length; i++)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Text('${i + 1}. ${guide.steps[i]}'),
              ),
            if (restrictions != null && restrictions!.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(
                  'Your doctor’s restrictions: $restrictions',
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
            if (video != null && onWatch != null) ...[
              const SizedBox(height: 6),
              Text(
                'Demonstration: ${video!['title']} • ${video!['source']} (${video!['language']})',
              ),
              Text('${video!['demonstrated_movement']}'),
              Text('${video!['cautions']}'),
              const Text(
                'Form demonstration only. Your doctor’s limits and restrictions take priority.',
              ),
              const SizedBox(height: 8),
              Semantics(
                label: 'Watch how to do $activity. Opens YouTube externally.',
                button: true,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(
                    minimumSize: const Size(double.infinity, 52),
                  ),
                  onPressed: () => onWatch!(video!['url'] as String),
                  icon: const Icon(Icons.play_circle_outline),
                  label: const Text('Watch how to do this • Opens YouTube'),
                ),
              ),
            ] else
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 8),
                child: Text(
                  'Video demonstration unavailable. Ask your care team for a demonstration.',
                ),
              ),
            if (guide.camera && onCamera != null)
              OutlinedButton.icon(
                style: OutlinedButton.styleFrom(
                  minimumSize: const Size(double.infinity, 48),
                ),
                onPressed: onCamera,
                icon: const Icon(Icons.videocam_outlined),
                label: const Text('Camera-assisted chair rises'),
              ),
          ],
        ),
      ),
    );
  }
}
