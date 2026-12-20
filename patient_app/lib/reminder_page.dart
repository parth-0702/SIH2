import 'package:flutter/material.dart';
import 'api.dart';
import 'reminder_service.dart';
import 'config_repository.dart';
import 'netra_brand.dart';

class ReminderPage extends StatefulWidget {
  const ReminderPage({super.key, required this.api, required this.configRepo});
  final PatientApi api; final ConfigRepository configRepo;
  @override State<ReminderPage> createState() => _ReminderPageState();
}

class _ReminderPageState extends State<ReminderPage> {
  late Future<List<Map<String, dynamic>>> cases;
  final scheduled = <int, String>{};
  String? message;
  @override void initState() {
    super.initState(); cases = widget.api.cases();
    for (var id = 1; id <= 5; id++) {
      widget.api.storage.read(key: 'reminder_$id').then((value) {
        if (value != null && mounted) setState(() => scheduled[id] = value);
      });
    }
  }

  Future<void> schedule(int id, String label, {DateTime? fixedDate, bool daily = false}) async {
    DateTime? selected;
    if (fixedDate != null) {
      selected = DateTime(fixedDate.year, fixedDate.month, fixedDate.day, 9).subtract(const Duration(days: 1));
      if (selected.isBefore(DateTime.now())) selected = DateTime(fixedDate.year, fixedDate.month, fixedDate.day, 9);
    } else if (daily) {
      final time = await showTimePicker(context: context, initialTime: const TimeOfDay(hour: 9, minute: 0));
      if (time == null) return;
      final now = DateTime.now();
      selected = DateTime(now.year, now.month, now.day, time.hour, time.minute);
      if (!selected.isAfter(now)) selected = selected.add(const Duration(days: 1));
    } else {
      final date = await showDatePicker(context: context, firstDate: DateTime.now(),
        lastDate: DateTime.now().add(const Duration(days: 365)), initialDate: DateTime.now());
      if (date == null || !mounted) return;
      final time = await showTimePicker(context: context, initialTime: const TimeOfDay(hour: 9, minute: 0));
      if (time == null) return;
      selected = DateTime(date.year, date.month, date.day, time.hour, time.minute);
    }
    try {
      await ReminderService.instance.schedule(id, selected, daily: daily, language: widget.configRepo.language);
      final text = '${selected.toLocal()}';
      await widget.api.storage.write(key: 'reminder_$id', value: text);
      if (mounted) setState(() { scheduled[id] = text; message = '$label reminder scheduled on this device.'; });
    } catch (e) { if (mounted) setState(() => message = '$e'); }
  }

  Future<void> cancel(int id) async {
    await ReminderService.instance.cancel(id);
    await widget.api.storage.delete(key: 'reminder_$id');
    if (mounted) setState(() { scheduled.remove(id); message = 'Reminder cancelled.'; });
  }

  Widget row(int id, String title, String subtitle, {DateTime? fixedDate, bool daily = false}) =>
    Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
      crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(title, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
        const SizedBox(height: 4), Text(subtitle),
        if (scheduled[id] != null) Text('Scheduled: ${scheduled[id]}', style: const TextStyle(color: Color(0xff102a55))),
        const SizedBox(height: 8), Wrap(spacing: 8, children: [
          FilledButton(onPressed: () => schedule(id, title, fixedDate: fixedDate, daily: daily),
            child: Text(scheduled[id] == null ? 'Set reminder' : 'Change reminder')),
          if (scheduled[id] != null) TextButton(onPressed: () => cancel(id), child: const Text('Cancel')),
        ]),
      ])));

  @override Widget build(BuildContext context) => Scaffold(appBar: AppBar(title: const Text('Reminders')),
    body: FutureBuilder(future: cases, builder: (context, snapshot) {
      if (snapshot.hasError) return Center(child: Text('Could not load plan: ${snapshot.error}'));
      if (!snapshot.hasData) return const Center(child: NetraLoader(label: 'Loading reminders…'));
      final rows = snapshot.data!;
      final plan = rows.isNotEmpty && rows.first['care_plan'] != null
        ? rows.first['care_plan']['plan'] as Map<String, dynamic> : <String, dynamic>{};
      DateTime? followUp;
      final appointment = rows.isEmpty ? null : rows.first['next_appointment'];
      final followUpDate = (appointment is Map ? appointment['date'] : null) ?? plan['follow_up_date'];
      if (followUpDate case final String date) followUp = DateTime.tryParse(date);
      return ListView(padding: const EdgeInsets.all(16), children: [
        const Text('Choose reminders on this phone. Android may deliver them near the selected time. Notification text hides health details on the lock screen.'),
        if (message != null) Padding(padding: const EdgeInsets.all(8), child: Text(message!, style: const TextStyle(color: Color(0xff102a55)))),
        if (followUp != null) row(1, 'Eye follow-up', 'Doctor entered: $followUpDate. Reminder one day before or on that date.', fixedDate: followUp)
        else const Card(child: Padding(padding: EdgeInsets.all(16), child: Text('No dated eye follow-up is recorded by your doctor.'))),
        row(2, 'Glucose check', widget.configRepo.glucoseCount > 0
          ? 'Doctor-confirmed logging suggestion: ${widget.configRepo.glucoseCount} per day. Choose your own check time and follow your doctor’s instructions.'
          : 'Choose your own daily check time. Follow your doctor’s monitoring instructions.', daily: true),
        row(3, 'Lab test', 'Choose a laboratory test reminder date. This is not an HbA1c result.'),
        if (plan['activity_clearance'] == 'approved' && (plan['approved_activities'] as List? ?? []).isNotEmpty)
          row(4, 'Approved activity', 'Only activities listed in your current doctor plan.', daily: true),
        if ('${plan['prescription'] ?? ''}'.isNotEmpty && '${plan['medication_schedule'] ?? ''}'.isNotEmpty)
          row(5, 'Prescription reminder', 'Use only the schedule entered by your doctor. This reminder never sets a dose.', daily: true),
        const SizedBox(height: 16), const Text('If notification permission is denied, your plan stays available in the app.'),
      ]);
    }));
}
