import 'dart:async';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';
import 'api.dart';
import 'config_repository.dart';

class PatientWalkthroughPage extends StatefulWidget {
  const PatientWalkthroughPage({
    super.key,
    required this.api,
    required this.caseId,
    this.initialEye,
  });

  final PatientApi api;
  final String caseId;
  final String? initialEye;

  @override
  State<PatientWalkthroughPage> createState() => _PatientWalkthroughPageState();
}

class _PatientWalkthroughPageState extends State<PatientWalkthroughPage> {
  static const _teal = Color(0xff26746f);
  static const _navy = Color(0xff173f38);
  static const _border = Color(0xffdce9e2);
  static const _muted = Color(0xff5f7470);

  static const _driftToleranceMs = 600;
  static const _seekCooldownMs = 1200;

  List<Map<String, dynamic>> _allWalkthroughs = [];
  int _selectedIdx = 0;
  bool _singleVideoMode = false;
  Map<String, dynamic>? _walkthrough;
  Uint8List? _retinaBytes;
  Uint8List? _doctorPhotoBytes;
  VideoPlayerController? _audio;
  VideoPlayerController? _video;
  Directory? _tempDir;
  DateTime? _lastAutoSeekAt;
  bool _failed = false;
  bool _cornerLeft = false;
  bool _pipExpanded = false;
  bool _syncing = false;
  double _speed = 1;
  double? _dragMs;
  Timer? _poll;
  List<Map<String, dynamic>> _events = [];
  List<Map<String, dynamic>> _marks = [];
  List<Map<String, dynamic>> _pins = [];
  List<Map<String, dynamic>> _circles = [];

  bool get _playing => _audio?.value.isPlaying ?? false;
  double get _currentMs =>
      _dragMs ?? (_audio?.value.position.inMilliseconds ?? 0).toDouble();
  double get _durationMs {
    final duration = _audio?.value.duration.inMilliseconds ?? 0;
    return duration > 0
        ? duration.toDouble()
        : ((_walkthrough?['duration_ms'] as num?)?.toDouble() ?? 0);
  }

  @override
  void initState() {
    super.initState();
    _load(targetEye: widget.initialEye);
  }

  void _release() {
    _poll?.cancel();
    _poll = null;
    _lastAutoSeekAt = null;
    _syncing = false;
    _singleVideoMode = false;
    final audio = _audio;
    final video = _video;
    _audio = null;
    _video = null;
    audio?.removeListener(_tick);
    if (audio != null) unawaited(_stopController(audio));
    if (video != null && video != audio) {
      unawaited(_stopController(video));
    }
    final dir = _tempDir;
    _tempDir = null;
    if (dir != null) {
      unawaited(
        dir.delete(recursive: true).then<void>((_) {}, onError: (_) {}),
      );
    }
  }

  Future<void> _stopController(VideoPlayerController controller) async {
    if (controller.value.isPlaying) {
      try {
        await controller.pause();
      } catch (_) {
        // Disposal still releases the decoder after a playback error.
      }
    }
    await controller.dispose();
  }

  @override
  void dispose() {
    _release();
    super.dispose();
  }

  Future<Directory?> _ensureTempDir() async {
    if (_tempDir != null) return _tempDir;
    try {
      _tempDir = await widget.api.createWalkthroughDirectory();
      return _tempDir;
    } catch (_) {
      return null;
    }
  }

  Future<VideoPlayerController> _createController(
    String kind,
    String version,
    String token,
  ) async {
    final options = VideoPlayerOptions(mixWithOthers: true);
    final dir = await _ensureTempDir();
    if (dir != null) {
      final file = await widget.api.downloadWalkthroughMedia(
        widget.caseId,
        kind,
        version,
        dir,
      );
      if (file != null) {
        return VideoPlayerController.file(file, videoPlayerOptions: options);
      }
    }
    return VideoPlayerController.networkUrl(
      Uri.parse(
        '${widget.api.baseUrl}/api/v1/patient/cases/${widget.caseId}/walkthrough/media',
      ).replace(queryParameters: {'kind': kind, 'version': version}),
      httpHeaders: {'Authorization': 'Bearer $token'},
      videoPlayerOptions: options,
    );
  }

  Future<void> _load({String? targetEye}) async {
    _release();
    setState(() {
      _failed = false;
      _walkthrough = null;
      _doctorPhotoBytes = null;
      _retinaBytes = null;
      _dragMs = null;
      _speed = 1;
    });
    try {
      final list = await widget.api.walkthroughs(widget.caseId);
      if (!mounted) return;
      if (list.isEmpty) {
        setState(() => _failed = true);
        return;
      }
      _allWalkthroughs = list;
      var idx = 0;
      if (targetEye != null) {
        final found = list.indexWhere((item) => item['eye'] == targetEye);
        if (found >= 0) idx = found;
      } else if (_selectedIdx < list.length) {
        idx = _selectedIdx;
      }
      _selectedIdx = idx;
      await _openWalkthrough(list[idx]);
    } catch (_) {
      if (mounted) setState(() => _failed = true);
    }
  }

  Future<void> _selectWalkthrough(int idx) async {
    if (idx < 0 || idx >= _allWalkthroughs.length || idx == _selectedIdx) {
      return;
    }
    _release();
    setState(() {
      _selectedIdx = idx;
      _failed = false;
      _walkthrough = null;
      _doctorPhotoBytes = null;
      _retinaBytes = null;
      _dragMs = null;
      _speed = 1;
    });
    await _openWalkthrough(_allWalkthroughs[idx]);
  }

  Future<void> _openWalkthrough(Map<String, dynamic> wt) async {
    try {
      final isCamera =
          wt['lipsync_provider'] == 'camera' && wt['has_video'] == true;
      if (wt['has_audio'] != true && !isCamera) {
        setState(() => _failed = true);
        return;
      }
      final version = wt['id'] as String;
      _events = (wt['events'] as List).cast<Map<String, dynamic>>();
      _marks = _events
          .where((e) => e['kind'] == 'pin' || e['kind'] == 'circle')
          .toList();
      _pins = _events.where((e) => e['kind'] == 'pin').toList();
      _circles = _events.where((e) => e['kind'] == 'circle').toList();
      final eye = wt['eye'];
      final side = eye == 'left' || eye == 'right' ? eye as String : null;
      final token = await widget.api.token;
      if (!mounted) return;
      if (token == null) throw StateError('Session expired');

      // Load retinal photo alongside media without blocking playback.
      Future<void>? imageFuture;

      // For Audio + Camera walkthroughs, play the camera video directly as a
      // SINGLE player with its own audio track (volume: 1.0). This eliminates
      // dual-decoder lag and makes audio/video drift impossible.
      if (isCamera) {
        VideoPlayerController? cam;
        try {
          cam = await _createController('video', version, token);
          if (!mounted) {
            await cam.dispose();
            return;
          }
          await cam.initialize().timeout(const Duration(seconds: 30));
          if (!mounted) {
            await cam.dispose();
            return;
          }
          await cam.setVolume(1);
          await cam.setLooping(false);
          _audio = cam;
          _video = cam;
          _singleVideoMode = true;
          imageFuture = widget.api
              .eyeImage(widget.caseId, side)
              .then<void>((bytes) {
                if (mounted && _audio == cam) {
                  setState(() => _retinaBytes = bytes);
                }
              })
              .catchError((_) {});
          cam.addListener(_tick);
          setState(() => _walkthrough = wt);
          unawaited(imageFuture);
          if (wt['has_doctor_photo'] == true)
            unawaited(_loadPhoto(cam, version));
          return;
        } catch (_) {
          await cam?.dispose();
          if (wt['has_audio'] != true) rethrow;
        }
      }

      final audio = await _createController('audio', version, token);
      if (!mounted) {
        await audio.dispose();
        return;
      }
      _audio = audio;

      imageFuture = widget.api
          .eyeImage(widget.caseId, side)
          .then<void>((bytes) {
            if (mounted && _audio == audio) {
              setState(() => _retinaBytes = bytes);
            }
          })
          .catchError((_) {});

      await audio.initialize().timeout(const Duration(seconds: 35));
      if (!mounted || audio != _audio) {
        await audio.dispose();
        return;
      }
      audio.addListener(_tick);
      setState(() => _walkthrough = wt);
      unawaited(imageFuture);
      if (wt['has_doctor_photo'] == true) unawaited(_loadPhoto(audio, version));
      if (!isCamera) {
        unawaited(
          _loadVideo(
            audio,
            wt,
            () => _createController('video', version, token),
            100,
          ),
        );
      }
    } catch (_) {
      if (mounted) setState(() => _failed = true);
    }
  }

  Future<void> _loadPhoto(VideoPlayerController audio, String version) async {
    try {
      final photo = await widget.api.doctorPhoto(
        widget.caseId,
        version: version,
      );
      if (mounted && _audio == audio) setState(() => _doctorPhotoBytes = photo);
    } catch (_) {
      // The voice and markers also work without a portrait.
    }
  }

  Future<void> _loadVideo(
    VideoPlayerController audio,
    Map<String, dynamic> wt,
    Future<VideoPlayerController> Function() create,
    int attempts, {
    int mediaAttempts = 2,
  }) async {
    if (wt['video_status'] == 'processing' && attempts > 0) {
      _poll = Timer(const Duration(seconds: 6), () async {
        try {
          final recordings = await widget.api.walkthroughs(widget.caseId);
          if (!mounted || _audio != audio) return;
          final matches = recordings.where((item) => item['id'] == wt['id']);
          if (matches.isEmpty) return;
          final updated = matches.first;
          setState(() {
            _allWalkthroughs = _allWalkthroughs
                .map((item) => item['id'] == updated['id'] ? updated : item)
                .toList();
          });
          await _loadVideo(audio, updated, create, attempts - 1);
        } on ApiException {
          if (mounted && _audio == audio) {
            await _loadVideo(audio, wt, create, attempts - 1);
          }
        }
      });
      return;
    }
    if (!mounted || _audio != audio) return;
    if (_walkthrough != wt) setState(() => _walkthrough = wt);
    if (wt['has_video'] != true) return;
    VideoPlayerController? video;
    try {
      video = await create();
      if (!mounted || _audio != audio) {
        await video.dispose();
        return;
      }
      _video = video;
      await video.initialize().timeout(const Duration(seconds: 30));
      if (!mounted || _video != video) {
        await video.dispose();
        return;
      }
      await video.setVolume(0);
      await video.setLooping(false);
      if (!mounted || _video != video) return;
      setState(() => _walkthrough = wt);
      await _syncVideo(forceSeek: true);
    } catch (_) {
      if (video != null) _dropVideo(video);
      if (mounted && _audio == audio && mediaAttempts > 1) {
        _poll = Timer(const Duration(seconds: 4), () {
          unawaited(
            _loadVideo(
              audio,
              wt,
              create,
              attempts,
              mediaAttempts: mediaAttempts - 1,
            ),
          );
        });
      }
    }
  }

  void _dropVideo(VideoPlayerController video) {
    if (_video == video) {
      _video = null;
      if (mounted) setState(() {});
    }
    video.dispose();
  }

  void _tick() {
    final audio = _audio;
    if (!mounted || audio == null) return;
    final hasError = audio.value.hasError;
    if (hasError != _failed || !hasError) {
      setState(() => _failed = hasError);
    }
    unawaited(_syncVideo());
  }

  // Only the original recording drives the timeline. A slightly lagging avatar
  // catches up without triggering repeated mid-playback keyframe seeks.
  Future<void> _syncVideo({bool forceSeek = false}) async {
    final video = _video;
    final audio = _audio;
    if (_singleVideoMode ||
        _syncing ||
        video == null ||
        audio == null ||
        !video.value.isInitialized) {
      return;
    }
    if (video.value.hasError) {
      _dropVideo(video);
      return;
    }
    _syncing = true;
    try {
      final aVal = audio.value;
      final vVal = video.value;
      final vDuration = vVal.duration;
      final hasDuration = vDuration > Duration.zero;
      final clampedTarget = hasDuration && aVal.position > vDuration
          ? vDuration
          : aVal.position;
      final pastVideoEnd =
          hasDuration &&
          aVal.position >= vDuration - const Duration(milliseconds: 100);

      if (vVal.playbackSpeed != _speed) {
        await video.setPlaybackSpeed(_speed);
      }

      final driftMs = (vVal.position - clampedTarget).inMilliseconds.abs();
      final now = DateTime.now();
      final cooledDown =
          _lastAutoSeekAt == null ||
          now.difference(_lastAutoSeekAt!).inMilliseconds >= _seekCooldownMs;
      if (forceSeek || (driftMs > _driftToleranceMs && cooledDown)) {
        _lastAutoSeekAt = now;
        await video.seekTo(clampedTarget);
      }

      final shouldPlay = aVal.isPlaying && !aVal.isCompleted && !pastVideoEnd;
      if (shouldPlay != video.value.isPlaying) {
        if (shouldPlay) {
          await video.play();
        } else {
          await video.pause();
        }
      }
    } catch (_) {
      // Transient seek/play errors shouldn't permanently kill a working clip.
      if (video.value.hasError) _dropVideo(video);
    } finally {
      _syncing = false;
    }
  }

  Future<void> _seek(double ms) async {
    final audio = _audio;
    if (audio == null) return;
    final target = Duration(milliseconds: ms.round().clamp(0, 600000));
    await audio.seekTo(target);
    if (mounted) setState(() => _dragMs = null);
    await _syncVideo(forceSeek: true);
  }

  ({double x, double y, bool active}) _pointerAt(double tMs) {
    final events = _events
        .where((e) => e['kind'] == 'move' || e['kind'] == 'pin')
        .toList();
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

  Future<void> _toggleGuidePlayback() async {
    final audio = _audio;
    if (audio == null) return;
    if (_playing) {
      await audio.pause();
      await _syncVideo();
    } else {
      if (audio.value.isCompleted) {
        await audio.seekTo(Duration.zero);
        await _syncVideo(forceSeek: true);
      }
      await audio.play();
      await _syncVideo();
    }
  }

  String _formatMs(double ms) {
    final total = (ms / 1000).floor().clamp(0, 3600);
    final m = total ~/ 60;
    final s = (total % 60).toString().padLeft(2, '0');
    return '$m:$s';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(uiWord(context, 'walkthrough_title'))),
      body: SafeArea(
        child: Column(
          children: [
            if (_allWalkthroughs.length > 1)
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 12, 12, 0),
                child: Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: [
                    for (var i = 0; i < _allWalkthroughs.length; i++)
                      ChoiceChip(
                        selected: i == _selectedIdx,
                        selectedColor: _teal.withValues(alpha: 0.16),
                        label: Text(
                          uiWord(context, switch (_allWalkthroughs[i]['eye']) {
                            'right' => 'right_eye',
                            'left' => 'left_eye',
                            _ => 'retinal_scan',
                          }),
                        ),
                        onSelected: _walkthrough == null && !_failed
                            ? null
                            : (_) => unawaited(_selectWalkthrough(i)),
                      ),
                  ],
                ),
              ),
            Expanded(
              child: _failed
                  ? Center(
                      child: TextButton.icon(
                        onPressed: () => unawaited(
                          _load(
                            targetEye: _allWalkthroughs.isEmpty
                                ? widget.initialEye
                                : _allWalkthroughs[_selectedIdx]['eye']
                                      as String?,
                          ),
                        ),
                        icon: const Icon(Icons.refresh),
                        label: Text(uiWord(context, 'walkthrough_retry')),
                      ),
                    )
                  : _walkthrough == null
                  ? const Center(child: CircularProgressIndicator())
                  : SingleChildScrollView(
                      padding: const EdgeInsets.all(12),
                      child: _player(),
                    ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _player() {
    final wt = _walkthrough!;
    final pins = _pins;
    final circles = _circles;
    final marks = _marks;
    final pointer = _pointerAt(_currentMs);
    final doctorName = '${wt['doctor_name'] ?? 'Specialist'}';
    final summaryNote = '${wt['summary_note'] ?? ''}'.trim();
    final isCameraVideo = wt['lipsync_provider'] == 'camera';
    final isAnimatedPhoto = wt['lipsync_provider'] == 'local';
    final hasVideo =
        _video?.value.isInitialized == true && !_video!.value.hasError;
    final activePin = pins.lastIndexWhere(
      (pin) => ((pin['t'] as num?)?.toDouble() ?? 0) <= _currentMs,
    );
    final pipWidth = _pipExpanded ? 152.0 : 94.0;
    final trailPoints = _events
        .where(
          (e) =>
              e['kind'] == 'move' &&
              ((e['t'] as num?)?.toDouble() ?? 0) <= _currentMs &&
              _currentMs - ((e['t'] as num?)?.toDouble() ?? 0) <= 1200,
        )
        .toList();
    final visibleTrail = trailPoints.length > 26
        ? trailPoints.sublist(trailPoints.length - 26)
        : trailPoints;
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
              Expanded(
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
                      wt['eye'] == 'right'
                          ? uiWord(context, 'right_eye')
                          : wt['eye'] == 'left'
                          ? uiWord(context, 'left_eye')
                          : uiWord(context, 'retinal_scan'),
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
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 4,
                ),
                decoration: BoxDecoration(
                  color: hasVideo
                      ? const Color(0xffeaf5ef)
                      : const Color(0xfff2f7f7),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(
                    color: hasVideo ? const Color(0xffc2e0cf) : _border,
                  ),
                ),
                child: Text(
                  uiWord(context, switch (wt['video_status']) {
                    _ when hasVideo && isAnimatedPhoto =>
                      'walkthrough_animated_photo',
                    _ when hasVideo =>
                      isCameraVideo
                          ? 'walkthrough_doctor_video'
                          : 'walkthrough_lipsync_ready',
                    'processing' => 'walkthrough_video_preparing',
                    'failed' || 'ready' => 'walkthrough_video_unavailable',
                    _ => 'walkthrough_voice_only',
                  }),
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
          Text(doctorName, style: const TextStyle(fontSize: 12, color: _muted)),
          if (isCameraVideo && wt['has_video'] == true && !hasVideo)
            TextButton.icon(
              onPressed: () =>
                  unawaited(_load(targetEye: wt['eye'] as String?)),
              icon: const Icon(Icons.refresh),
              label: Text(uiWord(context, 'walkthrough_retry')),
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
                            style: TextStyle(
                              color: Colors.white70,
                              fontSize: 12,
                            ),
                          ),
                        ),
                      if (visibleTrail.length >= 2)
                        IgnorePointer(
                          child: CustomPaint(
                            painter: _TrailPainter(visibleTrail),
                          ),
                        ),
                      for (var i = 0; i < circles.length; i++) ...[
                        () {
                          final c = circles[i];
                          final cx = ((c['x'] as num?)?.toDouble() ?? 0.5) * w;
                          final cy = ((c['y'] as num?)?.toDouble() ?? 0.5) * h;
                          final rPx =
                              (((c['r'] as num?)?.toDouble() ?? 0.08).clamp(
                                0.025,
                                0.35,
                              )) *
                              w;
                          final ct = (c['t'] as num?)?.toDouble() ?? 0;
                          final active =
                              _currentMs >= ct - 300 &&
                              (_currentMs - ct).abs() <= 3500;
                          return Positioned(
                            left: cx - rPx,
                            top: cy - rPx,
                            width: rPx * 2,
                            height: rPx * 2,
                            child: GestureDetector(
                              onTap: () => _seek(ct),
                              child: DecoratedBox(
                                decoration: BoxDecoration(
                                  shape: BoxShape.circle,
                                  color: const Color(
                                    0xfff59e0b,
                                  ).withValues(alpha: active ? 0.24 : 0.12),
                                  border: Border.all(
                                    color: active
                                        ? const Color(0xfffbbf24)
                                        : const Color(0xfff59e0b),
                                    width: active ? 3 : 2,
                                  ),
                                ),
                              ),
                            ),
                          );
                        }(),
                      ],
                      for (var i = 0; i < pins.length; i++)
                        Positioned(
                          left:
                              ((pins[i]['x'] as num?)?.toDouble() ?? 0.5) * w -
                              12,
                          top:
                              ((pins[i]['y'] as num?)?.toDouble() ?? 0.5) * h -
                              12,
                          child: GestureDetector(
                            onTap: () =>
                                _seek((pins[i]['t'] as num).toDouble()),
                            child: Container(
                              width: 24,
                              height: 24,
                              alignment: Alignment.center,
                              decoration: BoxDecoration(
                                color: i == activePin
                                    ? const Color(0xffd97706)
                                    : _teal,
                                shape: BoxShape.circle,
                                border: Border.all(
                                  color: Colors.white,
                                  width: 2,
                                ),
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
                                border: Border.all(
                                  color: Colors.white,
                                  width: 2,
                                ),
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
                          onTap: () =>
                              setState(() => _pipExpanded = !_pipExpanded),
                          child: AnimatedContainer(
                            duration: const Duration(milliseconds: 180),
                            width: pipWidth,
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(12),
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
                                  child: Stack(
                                    fit: StackFit.expand,
                                    children: [
                                      if (hasVideo)
                                        Transform.flip(
                                          flipX: isCameraVideo,
                                          child: FittedBox(
                                            fit: BoxFit.cover,
                                            child: SizedBox(
                                              width:
                                                  _video!.value.size.width > 0
                                                  ? _video!.value.size.width
                                                  : 100,
                                              height:
                                                  _video!.value.size.height > 0
                                                  ? _video!.value.size.height
                                                  : 100,
                                              child: VideoPlayer(_video!),
                                            ),
                                          ),
                                        )
                                      else if (_doctorPhotoBytes != null)
                                        Image.memory(
                                          _doctorPhotoBytes!,
                                          fit: BoxFit.cover,
                                        )
                                      else
                                        Container(
                                          color: const Color(0xff142830),
                                          alignment: Alignment.center,
                                          child: const Icon(
                                            Icons.person_rounded,
                                            color: Colors.white70,
                                          ),
                                        ),
                                      Positioned(
                                        top: 3,
                                        right: 3,
                                        child: GestureDetector(
                                          onTap: () => setState(
                                            () => _cornerLeft = !_cornerLeft,
                                          ),
                                          child: Container(
                                            width: 22,
                                            height: 22,
                                            alignment: Alignment.center,
                                            decoration: BoxDecoration(
                                              color: const Color(0xaa0c171c),
                                              shape: BoxShape.circle,
                                            ),
                                            child: const Icon(
                                              Icons.swap_horiz_rounded,
                                              size: 14,
                                              color: Colors.white,
                                            ),
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                Container(
                                  width: double.infinity,
                                  color: _playing
                                      ? _teal
                                      : const Color(0xff142830),
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 4,
                                    vertical: 3,
                                  ),
                                  child: Text(
                                    doctorName,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    textAlign: TextAlign.center,
                                    style: const TextStyle(
                                      color: Colors.white,
                                      fontSize: 9.5,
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
                icon: Icon(
                  _playing ? Icons.pause_rounded : Icons.play_arrow_rounded,
                ),
                tooltip: uiWord(
                  context,
                  _playing ? 'walkthrough_pause' : 'walkthrough_play',
                ),
              ),
              Text(
                _formatMs(_currentMs),
                style: const TextStyle(fontSize: 12, color: _navy),
              ),
              Expanded(
                child: Builder(
                  builder: (_) {
                    final maxMs = _durationMs > 0 ? _durationMs : 1.0;
                    return Slider(
                      activeColor: _teal,
                      min: 0,
                      max: maxMs,
                      value: _currentMs.clamp(0, maxMs),
                      onChanged: (v) => setState(() => _dragMs = v),
                      onChangeEnd: _seek,
                    );
                  },
                ),
              ),
              Text(
                _formatMs(_durationMs),
                style: const TextStyle(fontSize: 12, color: _navy),
              ),
            ],
          ),

          if (marks.isNotEmpty) ...[
            const SizedBox(height: 6),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                for (var i = 0; i < marks.length; i++)
                  ActionChip(
                    avatar: CircleAvatar(
                      backgroundColor: marks[i]['kind'] == 'circle'
                          ? const Color(0xffd97706)
                          : _teal,
                      child: Text(
                        marks[i]['kind'] == 'circle'
                            ? '○'
                            : '${pins.indexOf(marks[i]) + 1}',
                        style: const TextStyle(
                          fontSize: 11,
                          color: Colors.white,
                        ),
                      ),
                    ),
                    label: Text(
                      '${marks[i]['label'] ?? (marks[i]['kind'] == 'circle' ? 'Area' : 'Spot ${i + 1}')} · ${_formatMs(((marks[i]['t'] as num?)?.toDouble() ?? 0))}',
                      style: const TextStyle(fontSize: 12),
                    ),
                    onPressed: () => _seek((marks[i]['t'] as num).toDouble()),
                  ),
              ],
            ),
          ],

          const SizedBox(height: 10),
          DropdownButton<double>(
            isExpanded: true,
            value: _speed,
            items: [
              for (final speed in [0.75, 1.0, 1.25, 1.5, 2.0])
                DropdownMenuItem(
                  value: speed,
                  child: Text("${uiWord(context, 'playback_speed')} $speed×"),
                ),
            ],
            onChanged: (speed) async {
              if (speed == null) return;
              await _audio!.setPlaybackSpeed(speed);
              if (mounted) setState(() => _speed = speed);
              _syncVideo();
            },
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
            uiWord(
              context,
              hasVideo && isAnimatedPhoto
                  ? 'walkthrough_animated_notice'
                  : hasVideo
                  ? (isCameraVideo
                        ? 'walkthrough_camera_notice'
                        : 'walkthrough_video_notice')
                  : 'walkthrough_audio_notice',
            ),
            style: const TextStyle(fontSize: 11, color: _muted, height: 1.4),
          ),
        ],
      ),
    );
  }
}

class _TrailPainter extends CustomPainter {
  _TrailPainter(this.points);

  final List<Map<String, dynamic>> points;

  @override
  void paint(Canvas canvas, Size size) {
    if (points.length < 2) return;
    final paint = Paint()
      ..color = Colors.white.withValues(alpha: 0.68)
      ..strokeWidth = 2.6
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..style = PaintingStyle.stroke;
    final path = Path();
    for (var i = 0; i < points.length; i++) {
      final px = ((points[i]['x'] as num?)?.toDouble() ?? 0.5) * size.width;
      final py = ((points[i]['y'] as num?)?.toDouble() ?? 0.5) * size.height;
      if (i == 0) {
        path.moveTo(px, py);
      } else {
        path.lineTo(px, py);
      }
    }
    canvas.drawPath(path, paint);
  }

  @override
  bool shouldRepaint(covariant _TrailPainter oldDelegate) =>
      oldDelegate.points.length != points.length ||
      (points.isNotEmpty &&
          oldDelegate.points.isNotEmpty &&
          oldDelegate.points.last['t'] != points.last['t']);
}
