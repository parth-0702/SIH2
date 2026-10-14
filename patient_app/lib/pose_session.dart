import 'dart:math' as math;
import 'package:camera/camera.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:google_mlkit_pose_detection/google_mlkit_pose_detection.dart';
import 'api.dart';

/// Counts chair rises locally; no medical safety assessment is made.
class PoseSession extends StatefulWidget {
  const PoseSession({super.key, required this.api});
  final PatientApi api;
  @override State<PoseSession> createState() => _PoseSessionState();
}

class _PoseSessionState extends State<PoseSession> with WidgetsBindingObserver {
  CameraController? camera;
  CameraDescription? cameraInfo;
  PoseDetector? detector;
  bool started = false, processing = false, paused = false, saving = false, seenSeated = false;
  int count = 0;
  String status = 'Place the phone where your full body and chair are visible.';
  DateTime? startTime;
  static const orientations = {DeviceOrientation.portraitUp: 0, DeviceOrientation.landscapeLeft: 90,
    DeviceOrientation.portraitDown: 180, DeviceOrientation.landscapeRight: 270};

  @override void initState() { super.initState(); WidgetsBinding.instance.addObserver(this); }
  @override void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed && started && !paused) { paused = true; camera?.stopImageStream(); }
  }
  Future<void> begin() async {
    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) { setState(() => status = 'No camera is available. Log an actual activity manually.'); return; }
      cameraInfo = cameras.firstWhere((x) => x.lensDirection == CameraLensDirection.front, orElse: () => cameras.first);
      camera = CameraController(cameraInfo!, ResolutionPreset.medium, enableAudio: false, imageFormatGroup: ImageFormatGroup.nv21);
      await camera!.initialize();
      detector = PoseDetector(options: PoseDetectorOptions(model: PoseDetectionModel.base, mode: PoseDetectionMode.stream));
      startTime = DateTime.now(); started = true;
      await camera!.startImageStream(process);
      if (mounted) setState(() => status = 'Sit fully, then rise. Counting movement only.');
    } catch (_) { await camera?.dispose(); camera = null;
      if (mounted) setState(() => status = 'Camera permission denied or camera unavailable. Log an actual activity manually.'); }
  }
  InputImage? convert(CameraImage frame) {
    final c = camera, info = cameraInfo;
    if (c == null || info == null || frame.planes.length != 1) return null;
    final orientation = orientations[c.value.deviceOrientation];
    if (orientation == null) return null;
    final degrees = info.lensDirection == CameraLensDirection.front
      ? (info.sensorOrientation + orientation) % 360 : (info.sensorOrientation - orientation + 360) % 360;
    final rotation = InputImageRotationValue.fromRawValue(degrees);
    final format = InputImageFormatValue.fromRawValue(frame.format.raw);
    if (rotation == null || format != InputImageFormat.nv21) return null;
    return InputImage.fromBytes(bytes: frame.planes.first.bytes,
      metadata: InputImageMetadata(size: Size(frame.width.toDouble(), frame.height.toDouble()),
        rotation: rotation, format: InputImageFormat.nv21, bytesPerRow: frame.planes.first.bytesPerRow));
  }
  double? angle(Pose pose, PoseLandmarkType hip, PoseLandmarkType knee, PoseLandmarkType ankle) {
    final a = pose.landmarks[hip], b = pose.landmarks[knee], c = pose.landmarks[ankle];
    if (a == null || b == null || c == null || [a, b, c].any((x) => x.likelihood < 0.55)) return null;
    final ax = a.x - b.x, ay = a.y - b.y, cx = c.x - b.x, cy = c.y - b.y;
    final length = math.sqrt(ax * ax + ay * ay) * math.sqrt(cx * cx + cy * cy);
    if (length == 0) return null;
    return math.acos(((ax * cx + ay * cy) / length).clamp(-1.0, 1.0)) * 180 / math.pi;
  }
  Future<void> process(CameraImage frame) async {
    if (processing || paused || !mounted) return;
    final input = convert(frame);
    if (input == null) { setState(() => status = 'Camera format unavailable for pose tracking. Log manually.'); return; }
    processing = true;
    try {
      final poses = await detector!.processImage(input);
      if (!mounted || paused) return;
      if (poses.isEmpty) { setState(() => status = 'Full body not visible. Move the phone farther back.'); return; }
      final pose = poses.first;
      final left = angle(pose, PoseLandmarkType.leftHip, PoseLandmarkType.leftKnee, PoseLandmarkType.leftAnkle);
      final right = angle(pose, PoseLandmarkType.rightHip, PoseLandmarkType.rightKnee, PoseLandmarkType.rightAnkle);
      if (left == null && right == null) { setState(() => status = 'Show hips, knees and ankles in the camera view.'); return; }
      final kneeAngle = left == null ? right! : right == null ? left : (left + right) / 2;
      if (kneeAngle < 105) { seenSeated = true; setState(() => status = 'Seated position seen. Rise when ready.'); }
      else if (kneeAngle > 160 && seenSeated) { seenSeated = false;
        setState(() { count++; status = '$count chair rises counted. Sit before the next rise.'; }); }
    } catch (_) { if (mounted) setState(() => status = 'Pose tracking paused. Try repositioning the phone.'); }
    finally { processing = false; }
  }
  Future<void> togglePause() async {
    if (camera == null) return;
    if (paused) { await camera!.startImageStream(process); setState(() { paused = false; status = 'Tracking resumed.'; }); }
    else { await camera!.stopImageStream(); setState(() { paused = true; status = 'Paused. No frames are processed.'; }); }
  }
  Future<void> stop() async {
    if (saving) return;
    setState(() => saving = true);
    try {
      if (camera?.value.isStreamingImages == true) await camera!.stopImageStream();
      await camera?.dispose(); camera = null;
      await detector?.close(); detector = null;
      final seconds = DateTime.now().difference(startTime ?? DateTime.now()).inSeconds;
      bool synced = true;
      if (count > 0) {
        synced = await widget.api.addEntry('exercise', {'client_id': 'pose-${DateTime.now().microsecondsSinceEpoch}',
          'recorded_at': DateTime.now().toUtc().toIso8601String(), 'movement': 'chair stand',
          'repetitions': count, 'duration_seconds': seconds, 'source': 'on_device_pose'});
      }
      if (!synced && mounted) {
        await showDialog<void>(context: context, builder: (dialogContext) => AlertDialog(
          title: const Text('Saved on this phone'), content: const Text('This session is not synced yet. Open Records to retry.'),
          actions: [TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('OK'))]));
      }
      if (mounted) Navigator.pop(context, count);
    } catch (e) { if (mounted) setState(() => status = 'Session could not be saved: $e. Retry Stop.'); }
    finally { if (mounted) setState(() => saving = false); }
  }
  @override void dispose() { WidgetsBinding.instance.removeObserver(this); camera?.dispose(); detector?.close(); super.dispose(); }
  @override Widget build(BuildContext context) => Scaffold(appBar: AppBar(title: const Text('Chair rise session')),
    body: SafeArea(child: ListView(padding: const EdgeInsets.all(20), children: [
      const Text('On-device camera guidance', style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
      const SizedBox(height: 12), const Text('Video stays on this device and is not uploaded. Only the completed count and duration are saved. Pose feedback counts movement; it cannot tell whether exercise is medically safe.'),
      const SizedBox(height: 16),
      if (camera?.value.isInitialized == true) AspectRatio(aspectRatio: camera!.value.aspectRatio, child: CameraPreview(camera!))
      else Container(height: 260, alignment: Alignment.center, color: const Color(0xffe8f1ff), child: const Icon(Icons.camera_alt_outlined, size: 72)),
      const SizedBox(height: 18), Text(status, style: const TextStyle(fontSize: 18)),
      const SizedBox(height: 8), Text('Repetitions: $count', style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
      const SizedBox(height: 20),
      if (!started) ElevatedButton(onPressed: begin, child: const Text('Allow camera and start'))
      else ...[ElevatedButton(onPressed: saving ? null : togglePause, child: Text(paused ? 'Resume' : 'Pause')),
        const SizedBox(height: 10), OutlinedButton(onPressed: saving ? null : stop, child: Text(saving ? 'Saving…' : 'Stop and save'))],
    ])));
}
