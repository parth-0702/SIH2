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
  const PlanSources({super.key, required this.plan});
  final Map<String, dynamic> plan;

  @override
  Widget build(BuildContext context) {
    final source = plan['draft_sources'];
    final fields = source is Map ? source['fields'] : null;
    final refs = <String, Map>{};
    var edited = false;
    if (fields is Map) {
      for (final item in fields.values.whereType<Map>()) {
        if (item['edited'] == true) edited = true;
        final links = item['references'];
        if (links is List) {
          for (final ref in links.whereType<Map>()) {
            refs['${ref['title']}|${ref['url']}'] = ref;
          }
        }
      }
    }
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: const Text(
        'About this plan and its sources',
        style: TextStyle(fontSize: 14),
      ),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      children: [
        PlanOrigin(plan: plan),
        if (edited)
          const Text(
            'Your doctor changed the draft. These sources describe the original suggestions.',
          ),
        for (final ref in refs.values) _reference(context, ref),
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
