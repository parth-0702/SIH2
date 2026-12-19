import 'package:flutter/material.dart';
import 'api.dart';
import 'config_repository.dart';

const _ink = Color(0xff173f38);
const _line = Color(0xffdce9e2);

class RetryPanel extends StatelessWidget {
  const RetryPanel({
    super.key,
    required this.title,
    required this.error,
    required this.onRetry,
  });
  final String title;
  final Object? error;
  final VoidCallback onRetry;
  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: const TextStyle(fontWeight: FontWeight.bold, color: _ink),
          ),
          const SizedBox(height: 8),
          Text('$error'),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: onRetry,
            icon: const Icon(Icons.refresh),
            label: const Text('Try again'),
          ),
        ],
      ),
    ),
  );
}

/// Keeps one future per mounted page instead of fetching on every rebuild.
class PatientLoad<T> extends StatefulWidget {
  const PatientLoad({super.key, required this.load, required this.builder});
  final Future<T> Function() load;
  final Widget Function(BuildContext, AsyncSnapshot<T>, VoidCallback) builder;
  @override
  State<PatientLoad<T>> createState() => _PatientLoadState<T>();
}

class _PatientLoadState<T> extends State<PatientLoad<T>> {
  late Future<T> future;
  @override
  void initState() {
    super.initState();
    future = widget.load();
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
    future: future,
    builder: (context, snapshot) => widget.builder(context, snapshot, () {
      final next = widget.load();
      // Fast failures can arrive before FutureBuilder subscribes next frame.
      next.ignore();
      setState(() {
        future = next;
      });
    }),
  );
}

class NavigationMenuTable extends StatelessWidget {
  const NavigationMenuTable({
    super.key,
    required this.repo,
    required this.onNavigate,
  });
  final ConfigRepository repo;
  final void Function(String) onNavigate;
  @override
  Widget build(BuildContext context) => Semantics(
    label: 'Application menu table',
    child: Container(
      decoration: BoxDecoration(
        color: Colors.white,
        border: Border.all(color: _line),
        borderRadius: BorderRadius.circular(18),
      ),
      clipBehavior: Clip.antiAlias,
      child: Table(
        columnWidths: const {0: FlexColumnWidth(1), 1: FlexColumnWidth(1.25)},
        border: const TableBorder(
          horizontalInside: BorderSide(color: _line),
          verticalInside: BorderSide(color: _line),
        ),
        defaultVerticalAlignment: TableCellVerticalAlignment.middle,
        children: [
          const TableRow(
            decoration: BoxDecoration(color: Color(0xffe9f7ef)),
            children: [
              Padding(
                padding: EdgeInsets.all(14),
                child: Text(
                  'MENU',
                  style: TextStyle(fontWeight: FontWeight.bold),
                ),
              ),
              Padding(
                padding: EdgeInsets.all(14),
                child: Text(
                  'WHAT YOU CAN DO',
                  style: TextStyle(fontWeight: FontWeight.bold),
                ),
              ),
            ],
          ),
          for (final key in repo.tabs.where((key) => key != 'home'))
            TableRow(
              children: [
                InkWell(
                  key: Key('home-card-$key'),
                  onTap: () => onNavigate(key),
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Row(
                      children: [
                        Icon(
                          {
                            'eyes': Icons.remove_red_eye_outlined,
                            'records': Icons.monitor_heart_outlined,
                            'activity': Icons.directions_walk,
                            'profile': Icons.person_outline,
                          }[key],
                          color: _ink,
                          size: 22,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            repo.tr(key),
                            style: const TextStyle(
                              color: _ink,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                InkWell(
                  onTap: () => onNavigate(key),
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Text(repo.tr('${key}_subtitle')),
                  ),
                ),
              ],
            ),
        ],
      ),
    ),
  );
}

class LocalConnectionPanel extends StatefulWidget {
  const LocalConnectionPanel({
    super.key,
    required this.api,
    required this.onChanged,
  });
  final PatientApi api;
  final VoidCallback onChanged;
  @override
  State<LocalConnectionPanel> createState() => _LocalConnectionPanelState();
}

class _LocalConnectionPanelState extends State<LocalConnectionPanel> {
  late final TextEditingController controller;
  bool busy = false;
  String? message;
  @override
  void initState() {
    super.initState();
    controller = TextEditingController(text: widget.api.baseUrl);
  }

  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Demo server connection',
            style: TextStyle(
              fontSize: 18,
              fontWeight: FontWeight.bold,
              color: _ink,
            ),
          ),
          const SizedBox(height: 8),
          const Text(
            'For Render, use your HTTPS backend address. For a laptop demo, start the backend and use the same Wi-Fi. “localhost” on a phone means the phone. Use only demo data over local HTTP.',
          ),
          const SizedBox(height: 14),
          TextField(
            controller: controller,
            keyboardType: TextInputType.url,
            autocorrect: false,
            decoration: const InputDecoration(
              labelText: 'Backend API address',
              hintText: 'https://your-service.onrender.com',
            ),
          ),
          const SizedBox(height: 12),
          OutlinedButton(
            onPressed: busy
                ? null
                : () async {
                    setState(() {
                      busy = true;
                      message = null;
                    });
                    try {
                      if (controller.text.trim() != widget.api.baseUrl) {
                        await widget.api.saveLocalConnection(controller.text);
                        widget.onChanged();
                      }
                      await widget.api.checkConnection();
                      if (mounted) {
                        setState(
                          () => message =
                              'Connected to the backend. You can sign in.',
                        );
                      }
                    } catch (error) {
                      if (mounted) setState(() => message = '$error');
                    } finally {
                      if (mounted) setState(() => busy = false);
                    }
                  },
            child: Text(busy ? 'Checking…' : 'Save & test connection'),
          ),
          if (message != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(message!, semanticsLabel: message),
            ),
        ],
      ),
    ),
  );
}

class DoctorPlanTable extends StatelessWidget {
  const DoctorPlanTable({super.key, required this.guidance});
  final String guidance;
  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      for (final line in guidance.split('\n'))
        if (line.trim().isNotEmpty) _foodLine(line),
    ],
  );

  Widget _foodLine(String line) {
    final label = RegExp(
      r'^(Choose|Limit|Check first|Until then):',
    ).firstMatch(line);
    if (label == null) return Text(line, style: const TextStyle(height: 1.45));
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Text.rich(
        TextSpan(
          style: const TextStyle(height: 1.45),
          children: [
            TextSpan(
              text: label.group(0),
              style: TextStyle(
                fontWeight: FontWeight.bold,
                color: label.group(1) == 'Choose'
                    ? const Color(0xff136355)
                    : const Color(0xff844711),
              ),
            ),
            TextSpan(text: line.substring(label.end)),
          ],
        ),
      ),
    );
  }
}
