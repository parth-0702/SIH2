import 'dart:math' as math;
import 'package:camera/camera.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:google_mlkit_pose_detection/google_mlkit_pose_detection.dart';
import 'api.dart';
import 'camera_counting.dart';

/// Counts chair rises locally; no medical safety assessment is made.
class PoseSession extends StatefulWidget {
  const PoseSession({super.key, required this.api});
  final PatientApi api;
  @override
  State<PoseSession> createState() => _PoseSessionState();
}

class _PoseSessionState extends State<PoseSession> with WidgetsBindingObserver {
  CameraController? camera;
  CameraDescription? cameraInfo;
  PoseDetector? detector;
  bool started = false,
      processing = false,
      paused = false,
      saving = false,
      seenSeated = false;
  bool starting = false;
  final counter = ChairRiseCounter();
  final activeTime = Stopwatch();
  Future<List<Pose>>? poseWork;
  DateTime? lastFrame;
  late final String clientId = 'pose-${DateTime.now().microsecondsSinceEpoch}';
  int? maxSeconds;
  int count = 0;
  String status = 'Place the phone where your full body and chair are visible.';
  DateTime? startTime;
  static const orientations = {
    DeviceOrientation.portraitUp: 0,
    DeviceOrientation.landscapeLeft: 90,
    DeviceOrientation.portraitDown: 180,
    DeviceOrientation.landscapeRight: 270,
  };

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed && started && !paused) {
      activeTime.stop();
      counter.resetTracking();
      setState(() {
        paused = true;
        status =
            'Paused while the app is in the background. Tap Resume when ready.';
      });
      if (camera?.value.isStreamingImages == true) {
        camera?.stopImageStream().catchError((_) {});
      }
    }
  }

  Future<void> begin() async {
    if (starting || started) return;
    setState(() => starting = true);
    try {
      final payload = await widget.api.request(
        'GET',
        '/patient/config',
        forceRefresh: true,
      );
      final config = payload['config'] as Map?;
      final exercise = config?['exercise'] as Map?;
      maxSeconds = exercise?['max_session_seconds'] is int
          ? exercise!['max_session_seconds'] as int
          : null;
      final permitted = (exercise?['allowed_activities'] as List? ?? []).any(
        (value) => '$value'.toLowerCase().contains('chair stand'),
      );
      if ((config?['features'] as Map?)?['exercise'] != true || !permitted) {
        throw ApiException(
          'Chair rises are not enabled in your current doctor-approved plan. Ask your care team before starting.',
          403,
        );
      }
      final cameras = await availableCameras();
      if (cameras.isEmpty) {
        setState(
          () => status =
              'No camera is available. Log an actual activity manually.',
        );
        return;
      }
      cameraInfo = cameras.firstWhere(
        (x) => x.lensDirection == CameraLensDirection.front,
        orElse: () => cameras.first,
      );
      camera = CameraController(
        cameraInfo!,
        ResolutionPreset.medium,
        enableAudio: false,
        imageFormatGroup: ImageFormatGroup.nv21,
      );
      await camera!.initialize();
      if (!mounted) {
        await camera?.dispose();
        return;
      }
      detector = PoseDetector(
        options: PoseDetectorOptions(
          model: PoseDetectionModel.base,
          mode: PoseDetectionMode.stream,
        ),
      );
      startTime = DateTime.now();
      started = true;
      activeTime.start();
      await camera!.startImageStream(process);
      if (mounted) {
        setState(
          () => status = 'Sit fully, then rise. Counting movement only.',
        );
      }
    } catch (error) {
      await camera?.dispose();
      await detector?.close();
      detector = null;
      camera = null;
      started = false;
      activeTime.stop();
      if (mounted) {
        setState(
          () => status = error is ApiException
              ? '$error'
              : 'Camera access is unavailable. Allow Camera in Android app settings, then try again.',
        );
      }
    } finally {
      if (mounted) setState(() => starting = false);
    }
  }

  InputImage? convert(CameraImage frame) {
    final c = camera, info = cameraInfo;
    if (c == null || info == null) return null;
    final orientation = orientations[c.value.deviceOrientation];
    if (orientation == null) return null;
    final degrees = info.lensDirection == CameraLensDirection.front
        ? (info.sensorOrientation + orientation) % 360
        : (info.sensorOrientation - orientation + 360) % 360;
    final rotation = InputImageRotationValue.fromRawValue(degrees);
    final format = InputImageFormatValue.fromRawValue(frame.format.raw);
    if (rotation == null) return null;
    final bytes = frame.planes.length == 1 && format == InputImageFormat.nv21
        ? frame.planes.first.bytes
        : frame.planes.length == 3
        ? yuv420ToNv21(
            frame.width,
            frame.height,
            frame.planes
                .map(
                  (p) => (
                    bytes: p.bytes,
                    rowStride: p.bytesPerRow,
                    pixelStride: p.bytesPerPixel ?? 1,
                  ),
                )
                .toList(),
          )
        : null;
    if (bytes == null) return null;
    return InputImage.fromBytes(
      bytes: bytes,
      metadata: InputImageMetadata(
        size: Size(frame.width.toDouble(), frame.height.toDouble()),
        rotation: rotation,
        format: InputImageFormat.nv21,
        bytesPerRow: frame.width,
      ),
    );
  }

  double? angle(
    Pose pose,
    PoseLandmarkType hip,
    PoseLandmarkType knee,
    PoseLandmarkType ankle,
  ) {
    final a = pose.landmarks[hip],
        b = pose.landmarks[knee],
        c = pose.landmarks[ankle];
    if (a == null ||
        b == null ||
        c == null ||
        [a, b, c].any((x) => x.likelihood < 0.55)) {
      return null;
    }
    final ax = a.x - b.x, ay = a.y - b.y, cx = c.x - b.x, cy = c.y - b.y;
    final length = math.sqrt(ax * ax + ay * ay) * math.sqrt(cx * cx + cy * cy);
    if (length == 0) return null;
    return math.acos(((ax * cx + ay * cy) / length).clamp(-1.0, 1.0)) *
        180 /
        math.pi;
  }

  Future<void> process(CameraImage frame) async {
    if (processing || paused || saving || !mounted) return;
    if (maxSeconds != null && activeTime.elapsed.inSeconds >= maxSeconds!) {
      activeTime.stop();
      counter.resetTracking();
      setState(() {
        paused = true;
        status =
            'You reached the session limit in your plan. Stop and save; do not continue this session.';
      });
      camera?.stopImageStream().catchError((_) {});
      return;
    }
    if (lastFrame != null &&
        DateTime.now().difference(lastFrame!).inMilliseconds < 120) {
      return;
    }
    lastFrame = DateTime.now();
    InputImage? input;
    try {
      input = convert(frame);
    } catch (_) {
      input = null;
    }
    if (input == null) {
      setState(
        () => status =
            'Camera format unavailable for pose tracking. Log manually.',
      );
      return;
    }
    processing = true;
    try {
      poseWork = detector!.processImage(input);
      final poses = await poseWork!;
      if (!mounted || paused) return;
      if (poses.length != 1) {
        counter.resetTracking();
        setState(
          () => status =
              'Show one person’s full body and chair. Move the phone farther back if needed.',
        );
        return;
      }
      final pose = poses.first;
      final left = angle(
        pose,
        PoseLandmarkType.leftHip,
        PoseLandmarkType.leftKnee,
        PoseLandmarkType.leftAnkle,
      );
      final right = angle(
        pose,
        PoseLandmarkType.rightHip,
        PoseLandmarkType.rightKnee,
        PoseLandmarkType.rightAnkle,
      );
      if (left == null && right == null) {
        counter.resetTracking();
        setState(
          () => status = 'Show hips, knees and ankles in the camera view.',
        );
        return;
      }
      final kneeAngle = left == null
          ? right!
          : right == null
          ? left
          : (left + right) / 2;
      final counted = counter.observe(kneeAngle);
      setState(() {
        count = counter.count;
        status = counted
            ? '$count chair rises counted. Sit before the next rise.'
            : counter.seated
            ? 'Seated position seen. Rise when ready.'
            : 'Show a complete seated position before the next rise.';
      });
    } catch (_) {
      if (mounted) {
        setState(() {
          counter.resetTracking();
          status = 'Pose tracking paused. Try repositioning the phone.';
        });
      }
    } finally {
      processing = false;
    }
  }

  Future<void> togglePause() async {
    if (camera == null) return;
    try {
      if (paused) {
        await camera!.startImageStream(process);
        activeTime.start();
        setState(() {
          paused = false;
          status = 'Tracking resumed.';
        });
      } else {
        activeTime.stop();
        counter.resetTracking();
        await camera!.stopImageStream();
        setState(() {
          paused = true;
          status = 'Paused. No frames are processed.';
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          paused = true;
          activeTime.stop();
          status =
              'The camera paused. Close this session and start again if Resume does not work.';
        });
      }
    }
  }

  Future<void> stop() async {
    if (saving) return;
    setState(() => saving = true);
    activeTime.stop();
    try {
      if (camera?.value.isStreamingImages == true) {
        await camera!.stopImageStream();
      }
      try {
        await poseWork;
      } catch (_) {
        /* The session may still be saved if a last frame failed. */
      }
      await camera?.dispose();
      camera = null;
      await detector?.close();
      detector = null;
      final seconds = activeTime.elapsed.inSeconds;
      bool synced = true;
      if (count > 0) {
        synced = await widget.api.addEntry('exercise', {
          'client_id': clientId,
          'recorded_at': DateTime.now().toUtc().toIso8601String(),
          'movement': 'chair stand',
          'repetitions': count,
          'duration_seconds': seconds,
          'source': 'on_device_pose',
        });
      }
      if (!synced && mounted) {
        await showDialog<void>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: const Text('Saved on this phone'),
            content: const Text(
              'This session is not synced yet. Open Records to retry.',
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialogContext),
                child: const Text('OK'),
              ),
            ],
          ),
        );
      }
      if (mounted) Navigator.pop(context, count);
    } catch (e) {
      if (mounted) {
        setState(() => status = 'Session could not be saved: $e. Retry Stop.');
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    activeTime.stop();
    camera?.dispose();
    final work = poseWork;
    final oldDetector = detector;
    if (work != null) {
      work.catchError((_) => <Pose>[]).whenComplete(() => oldDetector?.close());
    } else {
      oldDetector?.close();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Chair rise session')),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          const Text(
            'On-device camera guidance',
            style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 12),
          const Text(
            'Video stays on this device and is not uploaded. Only the completed count and duration are saved. Pose feedback counts movement; it cannot tell whether exercise is medically safe.',
          ),
          const SizedBox(height: 12),
          if (!started)
            const Text(
              '1. Use a stable chair with no wheels.\n2. Place the phone securely to your side with your full body, feet and chair in view. Use good lighting.\n3. Sit fully, then stand slowly. Breathe normally and follow your doctor’s limits.\nStop if you feel pain, dizzy or unwell. Counts are estimates, not a form or safety assessment.',
            ),
          if (started)
            const Text(
              'Breathe normally and stay within your doctor’s limits. Stop if you feel pain, dizzy or unwell.',
            ),
          const SizedBox(height: 16),
          if (camera?.value.isInitialized == true)
            SizedBox(
              height: math.min(340.0, MediaQuery.sizeOf(context).height * .38),
              child: Center(
                child: AspectRatio(
                  aspectRatio:
                      MediaQuery.orientationOf(context) == Orientation.portrait
                      ? 1 / camera!.value.aspectRatio
                      : camera!.value.aspectRatio,
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      CameraPreview(camera!),
                      IgnorePointer(
                        child: Padding(
                          padding: const EdgeInsets.all(24),
                          child: DecoratedBox(
                            decoration: BoxDecoration(
                              border: Border.all(
                                color: Colors.white70,
                                width: 2,
                              ),
                              borderRadius: BorderRadius.circular(16),
                            ),
                          ),
                        ),
                      ),
                      const Positioned(
                        bottom: 12,
                        left: 12,
                        right: 12,
                        child: ColoredBox(
                          color: Colors.black54,
                          child: Padding(
                            padding: EdgeInsets.all(8),
                            child: Text(
                              'Keep your head, knees and feet in view',
                              textAlign: TextAlign.center,
                              style: TextStyle(color: Colors.white),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            )
          else
            Container(
              height: 260,
              alignment: Alignment.center,
              color: const Color(0xffe8f1ff),
              child: const Icon(Icons.camera_alt_outlined, size: 72),
            ),
          const SizedBox(height: 18),
          Text(status, style: const TextStyle(fontSize: 18)),
          const SizedBox(height: 8),
          Text(
            'Repetitions: $count',
            style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 20),
          if (!started)
            ElevatedButton(
              onPressed: starting ? null : begin,
              child: Text(
                starting ? 'Checking plan & camera…' : 'Allow camera and start',
              ),
            )
          else ...[
            ElevatedButton(
              onPressed:
                  saving ||
                      (maxSeconds != null &&
                          activeTime.elapsed.inSeconds >= maxSeconds!)
                  ? null
                  : togglePause,
              child: Text(paused ? 'Resume' : 'Pause'),
            ),
            const SizedBox(height: 10),
            OutlinedButton(
              onPressed: saving ? null : stop,
              child: Text(saving ? 'Saving…' : 'Stop and save'),
            ),
          ],
        ],
      ),
    ),
  );
}
