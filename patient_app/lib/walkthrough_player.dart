import 'dart:async';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import 'api.dart';

class PatientWalkthroughSection extends StatefulWidget {
  const PatientWalkthroughSection({
    super.key,
    required this.api,
    required this.caseId,
  });

  final PatientApi api;
  final String caseId;

  @override
  State<PatientWalkthroughSection> createState() =>
      _PatientWalkthroughSectionState();
}

class _PatientWalkthroughSectionState extends State<PatientWalkthroughSection> {
  static const _teal = Color(0xff26746f);
  static const _navy = Color(0xff173f38);
  static const _border = Color(0xffdce9e2);
  static const _muted = Color(0xff5f7470);

  Map<String, dynamic>? _walkthrough;
  Uint8List? _retinaBytes;
  Uint8List? _doctorPhotoBytes;
  bool _loading = true;
  bool _playing = false;
  bool _cornerLeft = false;
  double _currentMs = 0;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final wt = await widget.api.walkthrough(widget.caseId);
      if (!mounted) return;
      if (wt == null) {
        setState(() {
          _walkthrough = null;
          _loading = false;
        });
        return;
      }
      setState(() {
        _walkthrough = wt;
        _loading = false;
      });
      final eye = wt['eye'] as String?;
      final side = (eye == 'right' || eye == 'left') ? eye : null;
      try {
        final bytes = await widget.api.eyeImage(widget.caseId, side);
        if (mounted) setState(() => _retinaBytes = bytes);
      } catch (_) {}
      if (wt['has_doctor_photo'] == true) {
        try {
          final photo = await widget.api.doctorPhoto(widget.caseId);
          if (mounted) setState(() => _doctorPhotoBytes = photo);
        } catch (_) {}
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _walkthrough = null;
          _loading = false;
        });
      }
    }
  }

  List<Map<String, dynamic>> get _events {
    final raw = _walkthrough?['events'];
    if (raw is! List) return const [];
    return raw.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();
  }

  List<Map<String, dynamic>> get _pins =>
      _events.where((e) => e['kind'] == 'pin').toList();

  double get _durationMs {
    final raw = _walkthrough?['duration_ms'];
    final d = raw is num ? raw.toDouble() : 0.0;
    return d > 0 ? d : 1000.0;
  }

  ({double x, double y, bool active}) _pointerAt(double tMs) {
    final events = _events;
    if (events.isEmpty) return (x: 0.5, y: 0.5, active: false);
    double numOf(Object? v, double fallback) =>
        v is num ? v.toDouble() : fallback;
    final firstT = numOf(events.first['t'], 0);
    if (tMs <= firstT) {
      return (
        x: numOf(events.first['x'], 0.5),
        y: numOf(events.first['y'], 0.5),
        active: tMs >= firstT - 250,
      );
    }
    for (var i = 1; i < events.length; i++) {
      final nextT = numOf(events[i]['t'], 0);
      if (nextT >= tMs) {
        final prev = events[i - 1];
        final next = events[i];
        final prevT = numOf(prev['t'], 0);
        final gap = nextT - prevT;
        if (gap <= 0 || gap > 3500) {
          return (
            x: numOf(prev['x'], 0.5),
            y: numOf(prev['y'], 0.5),
            active: true,
          );
        }
        final ratio = (tMs - prevT) / gap;
        final px = numOf(prev['x'], 0.5);
        final py = numOf(prev['y'], 0.5);
        return (
          x: px + (numOf(next['x'], px) - px) * ratio,
          y: py + (numOf(next['y'], py) - py) * ratio,
          active: true,
        );
      }
    }
    final last = events.last;
    return (x: numOf(last['x'], 0.5), y: numOf(last['y'], 0.5), active: true);
  }

  void _toggleGuidePlayback() {
    if (_playing) {
      _timer?.cancel();
      setState(() => _playing = false);
      return;
    }
    if (_currentMs >= _durationMs) {
      _currentMs = 0;
    }
    setState(() => _playing = true);
    _timer = Timer.periodic(const Duration(milliseconds: 60), (t) {
      if (!mounted) {
        t.cancel();
        return;
      }
      final next = _currentMs + 60;
      if (next >= _durationMs) {
        t.cancel();
        setState(() {
          _currentMs = _durationMs;
          _playing = false;
        });
      } else {
        setState(() => _currentMs = next);
      }
    });
  }

  String _formatMs(double ms) {
    final total = (ms / 1000).floor().clamp(0, 3600);
    final m = total ~/ 60;
    final s = (total % 60).toString().padLeft(2, '0');
    return '$m:$s';
  }

  Future<void> _openMedia(String? relativeUrl) async {
    if (relativeUrl == null || relativeUrl.isEmpty) return;
    final uri = Uri.parse('${widget.api.baseUrl}$relativeUrl');
    final launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!launched && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not open walkthrough media link.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading || _walkthrough == null) return const SizedBox.shrink();
    final wt = _walkthrough!;
    final pins = _pins;
    final pointer = _pointerAt(_currentMs);
    final doctorName = '${wt['doctor_name'] ?? 'Specialist'}';
    final summaryNote = '${wt['summary_note'] ?? ''}'.trim();
    final hasVideo = wt['has_video'] == true && wt['video_status'] == 'ready';
    final audioUrl = wt['audio_ticket_url'] as String?;
    final videoUrl = wt['video_ticket_url'] as String?;

    return Container(
      margin: const EdgeInsets.only(top: 16),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: _border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'DOCTOR WALKTHROUGH',
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        letterSpacing: 0.7,
                        color: _teal,
                      ),
                    ),
                    SizedBox(height: 2),
                    Text(
                      'Guided retinal explanation',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                        color: _navy,
                      ),
                    ),
                  ],
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: hasVideo ? const Color(0xffeaf5ef) : const Color(0xfff2f7f7),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(
                    color: hasVideo ? const Color(0xffc2e0cf) : _border,
                  ),
                ),
                child: Text(
                  hasVideo ? 'Lip-sync ready' : 'Voice + spots',
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                    color: hasVideo ? const Color(0xff216143) : _navy,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            doctorName,
            style: const TextStyle(fontSize: 12, color: _muted),
          ),
          const SizedBox(height: 12),

          // Retinal stage with pins, animated pointer, and corner doctor bubble
          AspectRatio(
            aspectRatio: 4 / 3,
            child: ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final w = constraints.maxWidth;
                  final h = constraints.maxHeight;
                  return Stack(
                    fit: StackFit.expand,
                    children: [
                      Container(color: const Color(0xff0c171c)),
                      if (_retinaBytes != null)
                        Image.memory(
                          _retinaBytes!,
                          fit: BoxFit.contain,
                          cacheWidth: 900,
                        )
                      else
                        const Center(
                          child: Text(
                            'Loading retinal photo…',
                            style: TextStyle(color: Colors.white70, fontSize: 12),
                          ),
                        ),
                      for (var i = 0; i < pins.length; i++)
                        Positioned(
                          left: ((pins[i]['x'] as num?)?.toDouble() ?? 0.5) * w - 12,
                          top: ((pins[i]['y'] as num?)?.toDouble() ?? 0.5) * h - 12,
                          child: GestureDetector(
                            onTap: () => setState(
                              () => _currentMs =
                                  (pins[i]['t'] as num?)?.toDouble() ?? 0,
                            ),
                            child: Container(
                              width: 24,
                              height: 24,
                              alignment: Alignment.center,
                              decoration: BoxDecoration(
                                color: _currentMs >= ((pins[i]['t'] as num?)?.toDouble() ?? 0) - 300
                                    ? const Color(0xffd97706)
                                    : _teal,
                                shape: BoxShape.circle,
                                border: Border.all(color: Colors.white, width: 2),
                              ),
                              child: Text(
                                '${i + 1}',
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                          ),
                        ),
                      if (pointer.active)
                        Positioned(
                          left: pointer.x * w - 16,
                          top: pointer.y * h - 16,
                          child: IgnorePointer(
                            child: Container(
                              width: 32,
                              height: 32,
                              decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                color: _teal.withValues(alpha: 0.25),
                                border: Border.all(color: Colors.white, width: 2),
                              ),
                              child: const Icon(
                                Icons.touch_app_rounded,
                                color: Colors.white,
                                size: 18,
                              ),
                            ),
                          ),
                        ),
                      Positioned(
                        right: _cornerLeft ? null : 8,
                        left: _cornerLeft ? 8 : null,
                        bottom: 8,
                        child: GestureDetector(
                          onTap: () => setState(() => _cornerLeft = !_cornerLeft),
                          child: Container(
                            width: 74,
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(
                                color: _playing ? _teal : Colors.white,
                                width: 2,
                              ),
                            ),
                            clipBehavior: Clip.antiAlias,
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                AspectRatio(
                                  aspectRatio: 1,
                                  child: _doctorPhotoBytes != null
                                      ? Image.memory(
                                          _doctorPhotoBytes!,
                                          fit: BoxFit.cover,
                                        )
                                      : Container(
                                          color: const Color(0xff142830),
                                          alignment: Alignment.center,
                                          child: const Icon(
                                            Icons.person_rounded,
                                            color: Colors.white70,
                                          ),
                                        ),
                                ),
                                Container(
                                  width: double.infinity,
                                  color: const Color(0xff142830),
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 4,
                                    vertical: 2,
                                  ),
                                  child: Text(
                                    doctorName,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    textAlign: TextAlign.center,
                                    style: const TextStyle(
                                      color: Colors.white,
                                      fontSize: 9,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),
          ),

          const SizedBox(height: 10),
          Row(
            children: [
              IconButton.filled(
                style: IconButton.styleFrom(backgroundColor: _teal),
                onPressed: _toggleGuidePlayback,
                icon: Icon(_playing ? Icons.pause_rounded : Icons.play_arrow_rounded),
                tooltip: _playing ? 'Pause pointer guide' : 'Play pointer guide',
              ),
              Text(
                _formatMs(_currentMs),
                style: const TextStyle(fontSize: 12, color: _navy),
              ),
              Expanded(
                child: Slider(
                  activeColor: _teal,
                  min: 0,
                  max: _durationMs,
                  value: _currentMs.clamp(0, _durationMs),
                  onChanged: (v) => setState(() => _currentMs = v),
                ),
              ),
              Text(
                _formatMs(_durationMs),
                style: const TextStyle(fontSize: 12, color: _navy),
              ),
            ],
          ),

          if (pins.isNotEmpty) ...[
            const SizedBox(height: 6),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                for (var i = 0; i < pins.length; i++)
                  ActionChip(
                    avatar: CircleAvatar(
                      backgroundColor: _teal,
                      child: Text(
                        '${i + 1}',
                        style: const TextStyle(fontSize: 11, color: Colors.white),
                      ),
                    ),
                    label: Text(
                      '${pins[i]['label'] ?? 'Spot ${i + 1}'} · ${_formatMs(((pins[i]['t'] as num?)?.toDouble() ?? 0))}',
                      style: const TextStyle(fontSize: 12),
                    ),
                    onPressed: () => setState(
                      () => _currentMs = (pins[i]['t'] as num?)?.toDouble() ?? 0,
                    ),
                  ),
              ],
            ),
          ],

          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (audioUrl != null)
                OutlinedButton.icon(
                  onPressed: () => _openMedia(audioUrl),
                  icon: const Icon(Icons.volume_up_rounded, size: 18),
                  label: const Text('Play doctor audio'),
                  style: OutlinedButton.styleFrom(minimumSize: const Size(0, 42)),
                ),
              if (hasVideo && videoUrl != null)
                ElevatedButton.icon(
                  onPressed: () => _openMedia(videoUrl),
                  icon: const Icon(Icons.play_circle_outline_rounded, size: 18),
                  label: const Text('Watch lip-sync clip'),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: _teal,
                    minimumSize: const Size(0, 42),
                  ),
                ),
            ],
          ),

          if (summaryNote.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(10),
              decoration: const BoxDecoration(
                color: Color(0xfff4f8f8),
                border: Border(left: BorderSide(color: _teal, width: 3)),
              ),
              child: Text(
                summaryNote,
                style: const TextStyle(fontSize: 13, color: _navy, height: 1.4),
              ),
            ),
          ],

          const SizedBox(height: 8),
          Text(
            hasVideo
                ? 'Corner lip-sync clip is AI-generated from $doctorName\'s consented profile photo and recorded voice. Retinal markers were placed manually by the doctor.'
                : 'Recorded explanation and manual retinal markers by $doctorName. Tap the doctor photo to switch corners.',
            style: const TextStyle(fontSize: 11, color: _muted, height: 1.4),
          ),
        ],
      ),
    );
  }
}
