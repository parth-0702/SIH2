import 'dart:math' as math;
import 'package:flutter/material.dart';

const _mint = Color(0xff62b7a4);
const _deepMint = Color(0xff358d82);
const _ink = Color(0xff243f46);

/// The same SVG-derived symbol and wordmark used by the Netra-Screen web UI.
class NetraBrand extends StatelessWidget {
  const NetraBrand({super.key, this.symbolSize = 48, this.fontSize = 27,
    this.alignment = MainAxisAlignment.center});
  final double symbolSize;
  final double fontSize;
  final MainAxisAlignment alignment;

  @override
  Widget build(BuildContext context) => Semantics(
    label: 'Netra-Screen', image: true,
    child: ExcludeSemantics(child: Row(mainAxisSize: MainAxisSize.min,
      mainAxisAlignment: alignment, children: [
        Image.asset('assets/brand/netra-symbol.png', width: symbolSize,
          height: symbolSize, filterQuality: FilterQuality.high),
        const SizedBox(width: 8),
        Text.rich(TextSpan(children: [
          TextSpan(text: 'netra', style: TextStyle(color: _ink, fontWeight: FontWeight.w700)),
          TextSpan(text: 'screen', style: TextStyle(color: _deepMint, fontWeight: FontWeight.w400)),
        ]), style: TextStyle(fontSize: fontSize, letterSpacing: -1)),
      ])),
  );
}

/// Matches the web loader's traced lids, focusing iris and moving progress bar.
class NetraLoader extends StatefulWidget {
  const NetraLoader({super.key, this.label = 'Loading…', this.compact = false});
  final String label;
  final bool compact;

  @override
  State<NetraLoader> createState() => _NetraLoaderState();
}

class _NetraLoaderState extends State<NetraLoader> with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this,
      duration: const Duration(milliseconds: 2800))..repeat();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.maybeOf(context)?.disableAnimations ?? false;
    return Semantics(label: widget.label, liveRegion: true,
      child: ExcludeSemantics(child: AnimatedBuilder(animation: _controller,
        builder: (context, _) {
          final progress = reduceMotion ? .65 : _controller.value;
          final size = widget.compact ? 52.0 : 108.0;
          return Column(mainAxisSize: MainAxisSize.min, children: [
            CustomPaint(size: Size.square(size),
              painter: _NetraLoadingPainter(progress)),
            SizedBox(height: widget.compact ? 5 : 12),
            if (!widget.compact) Text.rich(TextSpan(children: const [
              TextSpan(text: 'netra', style: TextStyle(color: _ink, fontWeight: FontWeight.w700)),
              TextSpan(text: 'screen', style: TextStyle(color: _deepMint, fontWeight: FontWeight.w400)),
            ]), style: const TextStyle(fontSize: 25, letterSpacing: -1)),
            SizedBox(height: widget.compact ? 5 : 10),
            Text(widget.label, textAlign: TextAlign.center,
              style: TextStyle(fontSize: widget.compact ? 12 : 14, color: const Color(0xff68817e))),
            const SizedBox(height: 12),
            SizedBox(width: 84, height: 2, child: ClipRRect(borderRadius: BorderRadius.circular(2),
              child: ColoredBox(color: const Color(0x3362b7a4), child: Align(
                alignment: Alignment(-1 + 2 * ((progress * 2800 % 1500) / 1500), 0),
                child: const SizedBox(width: 32, height: 2,
                  child: ColoredBox(color: _mint))))),
            ),
          ]);
        })),
    );
  }
}

class _NetraLoadingPainter extends CustomPainter {
  const _NetraLoadingPainter(this.progress);
  final double progress;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.save();
    canvas.scale(size.width / 80, size.height / 80);
    final halo = Paint()..color = const Color(0x3362b7a4)
      ..style = PaintingStyle.stroke..strokeWidth = .7;
    canvas.drawCircle(const Offset(40, 40), 36, halo);
    canvas.translate(8, 8);

    final top = Path()..moveTo(6, 32)
      ..cubicTo(13, 21, 22, 15, 32, 15)
      ..relativeCubicTo(8, 0, 15, 3, 21, 10);
    final bottom = Path()..moveTo(58, 32)
      ..cubicTo(51, 43, 42, 49, 32, 49)
      ..relativeCubicTo(-8, 0, -15, -3, -21, -10);
    final reveal = progress < .4
      ? Curves.easeInOut.transform(progress / .4)
      : progress < .75 ? 1.0 : 1 - Curves.easeInOut.transform((progress - .75) / .25);
    void drawLid(Path path, Color color, double delayed) {
      final shown = math.max(.01, math.min(1.0, reveal - delayed));
      final metric = path.computeMetrics().first;
      final paint = Paint()..color = color.withValues(alpha: .3 + .7 * shown)
        ..style = PaintingStyle.stroke..strokeWidth = 4.5
        ..strokeCap = StrokeCap.round;
      canvas.drawPath(metric.extractPath(0, metric.length * shown), paint);
    }
    drawLid(top, _mint, 0);
    drawLid(bottom, _deepMint, .06);

    final focus = progress < .45 ? progress / .45 : progress < .75 ? 1.0 :
      math.max(0.0, 1 - (progress - .75) / .25);
    final irisScale = .88 + .12 * focus;
    canvas.save();
    canvas.translate(32, 32);
    canvas.scale(irisScale);
    canvas.translate(-32, -32);
    canvas.drawCircle(const Offset(32, 32), 10.5, Paint()
      ..color = _mint.withValues(alpha: .55 + .45 * focus)
      ..style = PaintingStyle.stroke..strokeWidth = 4);
    canvas.drawCircle(const Offset(32, 32), 6, Paint()..color = _deepMint);
    canvas.drawCircle(const Offset(35, 29), 2.5,
      Paint()..color = const Color(0xffeaf9f2));
    canvas.restore();
    final pointOpacity = progress < .55 ? .25 : progress < .75 ? 1.0 : .25;
    canvas.drawCircle(const Offset(57, 20), 3,
      Paint()..color = _mint.withValues(alpha: pointOpacity));
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _NetraLoadingPainter oldDelegate) => progress != oldDelegate.progress;
}
