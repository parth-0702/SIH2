import 'dart:math';
import 'package:flutter/material.dart';

/// Draws only measurements the patient actually recorded. The text list remains
/// available to screen readers and when a chart cannot be interpreted.
class TrendCard extends StatelessWidget {
  const TrendCard({super.key, required this.kind, required this.rows});
  final String kind;
  final List<Map<String, dynamic>> rows;

  @override
  Widget build(BuildContext context) {
    final points = <({String date, double value})>[];
    for (final row in rows.reversed) {
      final raw = kind == 'steps' ? row['count'] : row['value'];
      if (raw is! num) continue;
      final factor = kind == 'glucose' && row['unit'] == 'mmol/L' ? 18.0182 : 1.0;
      points.add((date: '${row['recorded_at']}'.split('T').first, value: raw.toDouble() * factor));
    }
    if (points.length < 2) {
      return const Card(child: Padding(padding: EdgeInsets.all(16),
        child: Text('Add another real measurement to see a trend.')));
    }
    final label = kind == 'glucose' ? 'Glucose trend in mg/dL' :
      kind == 'hba1c' ? 'Laboratory HbA1c trend in percent' : 'Daily step entries';
    final latest = points.length > 14 ? points.sublist(points.length - 14) : points;
    return Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
      crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(label, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
        const SizedBox(height: 12),
        Semantics(label: '$label. ${latest.map((p) => '${p.date}: ${p.value.toStringAsFixed(1)}').join(', ')}',
          child: ExcludeSemantics(child: SizedBox(height: 150, width: double.infinity,
            child: CustomPaint(painter: _TrendPainter(latest.map((p) => p.value).toList()))))),
        const SizedBox(height: 8),
        Text('${latest.first.date} to ${latest.last.date}. ${latest.length} recorded values.',
          style: Theme.of(context).textTheme.bodyMedium),
        const Text('This chart shows observations, not a diagnosis or retinal healing.'),
      ])));
  }
}

class _TrendPainter extends CustomPainter {
  _TrendPainter(this.values);
  final List<double> values;
  @override
  void paint(Canvas canvas, Size size) {
    final low = values.reduce(min);
    final high = values.reduce(max);
    final range = max(high - low, 1.0);
    final plot = Rect.fromLTWH(8, 12, size.width - 16, size.height - 24);
    final grid = Paint()..color = const Color(0xffd5e4f7)..strokeWidth = 1;
    for (var i = 0; i <= 2; i++) {
      final y = plot.top + plot.height * i / 2;
      canvas.drawLine(Offset(plot.left, y), Offset(plot.right, y), grid);
    }
    final path = Path();
    final paint = Paint()..color = const Color(0xff246be8)..strokeWidth = 3
      ..style = PaintingStyle.stroke..strokeCap = StrokeCap.round;
    final dots = Paint()..color = const Color(0xff102a55);
    for (var i = 0; i < values.length; i++) {
      final x = plot.left + plot.width * i / (values.length - 1);
      final y = plot.bottom - ((values[i] - low) / range) * plot.height;
      if (i == 0) { path.moveTo(x, y); } else { path.lineTo(x, y); }
      canvas.drawCircle(Offset(x, y), 4, dots);
    }
    canvas.drawPath(path, paint);
  }
  @override
  bool shouldRepaint(covariant _TrendPainter oldDelegate) => oldDelegate.values != values;
}
