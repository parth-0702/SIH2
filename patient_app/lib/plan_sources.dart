import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

class PlanOrigin extends StatelessWidget {
  const PlanOrigin({super.key, required this.plan});
  final Map<String, dynamic> plan;

  @override
  Widget build(BuildContext context) {
    final source = plan['draft_sources'];
    final mode = source is Map ? source['mode'] : null;
    final description = switch (mode) {
      'gemini_patient_specific' =>
        'Gemini AI helped draft the plan using your recorded details and guideline references.',
      'guideline_only' =>
        'The initial draft used a Netra-Screen guideline template.',
      _ => 'This record has no details about how the draft was prepared.',
    };
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Text('Your doctor approved this plan. $description'),
    );
  }
}

class PlanSources extends StatelessWidget {
  const PlanSources({super.key, required this.plan, required this.field});
  final Map<String, dynamic> plan;
  final String field;

  @override
  Widget build(BuildContext context) {
    final source = plan['draft_sources'];
    final fields = source is Map ? source['fields'] : null;
    final entry = fields is Map ? fields[field] : null;
    if (entry is! Map) return const SizedBox.shrink();
    final references = entry['references'];
    final basis = switch (field) {
      'clinical_findings' => 'Your retinal scan result and doctor review.',
      'activity_restrictions' =>
        'Netra-Screen safety rules and the information recorded about activity.',
      'glucose_instructions' =>
        'The blood sugar and medicine information available at review.',
      'nutrition_guidance' =>
        'Food guidance and any eating preferences recorded for you.',
      _ => 'The checks recorded for your visit and any missing information.',
    };
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: const Text(
        'Where did this come from?',
        style: TextStyle(fontSize: 14),
      ),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (entry['edited'] == true)
          const Text(
            'Your doctor changed this section. Sources below relate to the original draft.',
          ),
        Text(basis),
        if (references is List)
          for (final ref in references.whereType<Map>())
            _reference(context, ref),
      ],
    );
  }

  Widget _reference(BuildContext context, Map ref) {
    final title = '${ref['title'] ?? 'Guideline'}';
    final uri = Uri.tryParse('${ref['url'] ?? ''}');
    if (uri == null || uri.scheme != 'https' || uri.host.isEmpty) {
      return Text(title);
    }
    return TextButton.icon(
      icon: const Icon(Icons.open_in_new, size: 16),
      label: Text(title),
      onPressed: () async {
        try {
          if (await launchUrl(uri, mode: LaunchMode.externalApplication)) {
            return;
          }
        } catch (_) {
          // The approved instructions remain available without a browser.
        }
        if (context.mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Could not open this source.')),
          );
        }
      },
    );
  }
}
