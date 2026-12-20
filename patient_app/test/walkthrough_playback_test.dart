import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:video_player_platform_interface/video_player_platform_interface.dart';
import 'package:patient_app/api.dart';
import 'package:patient_app/walkthrough_player.dart';

class Api extends PatientApi {
  @override
  Future<String?> get token async => 'fake';
  @override
  Future<Directory?> createWalkthroughDirectory() async => null;
  @override
  Future<List<Map<String, dynamic>>> walkthroughs(String id) async => [
    await walkthrough(id),
  ];
  @override
  Future<File?> downloadWalkthroughMedia(
    String caseId,
    String kind,
    String version,
    Directory tempDir,
  ) async => null;
  @override
  Future<Map<String, dynamic>> walkthrough(String id) async => {
    'id': 'v1',
    'eye': 'right',
    'duration_ms': 5000,
    'has_audio': true,
    'has_video': true,
    'summary_note': 'Test summary',
    'events': [
      {'kind': 'pin', 'x': 0.3, 'y': 0.5, 't': 2000, 'label': 'Centre'},
    ],
  };
  @override
  Future<Uint8List> eyeImage(String id, String? side) async {
    expect(side, 'right');
    return base64Decode(
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR42mNgAAIAAAUAAen63NgAAAAASUVORK5CYII=',
    );
  }
}

class Media extends VideoPlayerPlatform {
  Media({String expectedVersion = 'v1', Set<String>? allowedVersions})
    : allowedVersions = allowedVersions ?? {expectedVersion};
  final Set<String> allowedVersions;
  final requested = <String>[];
  int count = 0;
  final positions = <int, Duration>{};
  final playing = <int>{};
  @override
  Future<void> init() async {}
  @override
  Future<void> dispose(int id) async => playing.remove(id);
  @override
  Future<void> setMixWithOthers(bool mix) async {}
  @override
  Future<int> createWithOptions(VideoCreationOptions options) async {
    expect(options.dataSource.httpHeaders['Authorization'], 'Bearer fake');
    final query = Uri.parse(options.dataSource.uri!).queryParameters;
    expect(allowedVersions, contains(query['version']));
    requested.add('${query['kind']}:${query['version']}');
    return ++count;
  }

  @override
  Stream<VideoEvent> videoEventsFor(int id) => Stream.value(
    VideoEvent(
      eventType: VideoEventType.initialized,
      duration: const Duration(seconds: 5),
      size: const Size(100, 100),
    ),
  );
  @override
  Future<void> setVolume(int id, double volume) async {}
  @override
  Future<void> setLooping(int id, bool loop) async {}
  @override
  Future<void> setPlaybackSpeed(int id, double speed) async {}
  @override
  Future<void> pause(int id) async {
    playing.remove(id);
  }

  @override
  Future<void> play(int id) async {
    playing.add(id);
  }

  @override
  Future<void> seekTo(int id, Duration position) async {
    positions[id] = position;
  }

  @override
  Future<Duration> getPosition(int id) async => positions[id] ?? Duration.zero;
  @override
  Widget buildViewWithOptions(VideoViewOptions options) => const Text('Avatar');
}

class BothEyesApi extends Api {
  @override
  Future<List<Map<String, dynamic>>> walkthroughs(String id) async => [
    {
      'id': 'v-right',
      'eye': 'right',
      'duration_ms': 5000,
      'has_audio': true,
      'has_video': true,
      'lipsync_provider': 'camera',
      'summary_note': 'Right eye summary',
      'events': [
        {'kind': 'pin', 'x': 0.3, 'y': 0.5, 't': 1000, 'label': 'R1'},
      ],
    },
    {
      'id': 'v-left',
      'eye': 'left',
      'duration_ms': 4000,
      'has_audio': true,
      'has_video': true,
      'lipsync_provider': 'camera',
      'summary_note': 'Left eye summary',
      'events': [
        {'kind': 'pin', 'x': 0.4, 'y': 0.6, 't': 1000, 'label': 'L1'},
      ],
    },
  ];
  @override
  Future<Uint8List> eyeImage(String id, String? side) async => base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR42mNgAAIAAAUAAen63NgAAAAASUVORK5CYII=',
  );
}

class CameraApi extends Api {
  @override
  Future<Map<String, dynamic>> walkthrough(String id) async => {
    'id': 'v2',
    'eye': 'left',
    'duration_ms': 6000,
    'has_audio': true,
    'has_video': true,
    'lipsync_provider': 'camera',
    'summary_note': 'Camera explanation',
    'events': [
      {'kind': 'move', 'x': 0.2, 'y': 0.3, 't': 200},
      {'kind': 'move', 'x': 0.5, 'y': 0.4, 't': 600},
      {
        'kind': 'circle',
        'x': 0.5,
        'y': 0.4,
        'r': 0.14,
        't': 1500,
        'label': 'Macula area',
      },
    ],
  };
  @override
  Future<Uint8List> eyeImage(String id, String? side) async {
    expect(side, 'left');
    return base64Decode(
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR42mNgAAIAAAUAAen63NgAAAAASUVORK5CYII=',
    );
  }
}

class DelayedVideoApi extends Api {
  var requests = 0;

  @override
  Future<List<Map<String, dynamic>>> walkthroughs(String id) async {
    requests++;
    if (requests == 2) throw ApiException('Temporary network error', 503);
    final ready = requests >= 33;
    return [
      await super.walkthrough(id),
      {
        ...await super.walkthrough(id),
        'id': 'v-left',
        'eye': 'left',
        'has_video': ready,
        'video_status': ready ? 'ready' : 'processing',
        'lipsync_provider': 'd-id',
      },
    ];
  }

  @override
  Future<Uint8List> eyeImage(String id, String? side) => super.eyeImage(id, 'right');
}

class FileApi extends Api {
  Directory? lastTempDir;
  @override
  Future<Directory?> createWalkthroughDirectory() async =>
      Directory.systemTemp.createTempSync('netra_wt_test_');
  @override
  Future<File?> downloadWalkthroughMedia(
    String caseId,
    String kind,
    String version,
    Directory tempDir,
  ) async {
    lastTempDir = tempDir;
    final ext = kind == 'video' ? 'mp4' : 'wav';
    final file = File('${tempDir.path}/${kind}_$version.$ext');
    file.writeAsBytesSync([1, 2, 3, 4]);
    return file;
  }
}

class FileMedia extends VideoPlayerPlatform {
  int count = 0;
  final sourceTypes = <DataSourceType>[];
  final seekCounts = <int, int>{};
  final positions = <int, Duration>{};
  final playing = <int>{};
  @override
  Future<void> init() async {}
  @override
  Future<void> dispose(int id) async {}
  @override
  Future<void> setMixWithOthers(bool mix) async {}
  @override
  Future<int> createWithOptions(VideoCreationOptions options) async {
    sourceTypes.add(options.dataSource.sourceType);
    return ++count;
  }

  @override
  Stream<VideoEvent> videoEventsFor(int id) => Stream.value(
    VideoEvent(
      eventType: VideoEventType.initialized,
      duration: const Duration(seconds: 5),
      size: const Size(480, 360),
    ),
  );
  @override
  Future<void> setVolume(int id, double volume) async {}
  @override
  Future<void> setLooping(int id, bool loop) async {}
  @override
  Future<void> setPlaybackSpeed(int id, double speed) async {}
  @override
  Future<void> pause(int id) async => playing.remove(id);
  @override
  Future<void> play(int id) async => playing.add(id);
  @override
  Future<void> seekTo(int id, Duration position) async {
    seekCounts[id] = (seekCounts[id] ?? 0) + 1;
    positions[id] = position;
  }

  @override
  Future<Duration> getPosition(int id) async => positions[id] ?? Duration.zero;
  @override
  Widget buildViewWithOptions(VideoViewOptions options) =>
      const Text('FileAvatar');
}

void main() {
  testWidgets(
    'downloads walkthrough media to local temp files and plays smoothly',
    (tester) async {
      final media = FileMedia();
      VideoPlayerPlatform.instance = media;
      final api = FileApi();
      await tester.binding.setSurfaceSize(const Size(360, 850));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      await tester.pumpWidget(
        MaterialApp(
          home: PatientWalkthroughPage(api: api, caseId: 'demo'),
        ),
      );
      await tester.pumpAndSettle();
      expect(media.sourceTypes, [DataSourceType.file, DataSourceType.file]);
      expect(find.text('FileAvatar'), findsOneWidget);
      await tester.tap(find.byTooltip('Play explanation'));
      await tester.pump(const Duration(milliseconds: 200));
      expect(media.playing, containsAll([1, 2]));
      final seeksBefore = media.seekCounts[2] ?? 0;
      // Small drift (< 600ms) must not trigger a jittery keyframe seek.
      media.positions[1] = const Duration(milliseconds: 250);
      await tester.pump(const Duration(milliseconds: 500));
      expect(media.seekCounts[2] ?? 0, seeksBefore);
      final dir = api.lastTempDir;
      expect(dir, isNotNull);
      await tester.pumpWidget(const SizedBox());
      await tester.pumpAndSettle();
    },
  );

  testWidgets('a late video for the second eye loads while its explanation is open', (
    tester,
  ) async {
    final media = Media(expectedVersion: 'v-left');
    VideoPlayerPlatform.instance = media;
    final api = DelayedVideoApi();
    await tester.binding.setSurfaceSize(const Size(360, 850));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(
      MaterialApp(
        home: PatientWalkthroughPage(api: api, caseId: 'demo', initialEye: 'left'),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Preparing video'), findsOneWidget);
    for (var i = 0; i < 32; i++) {
      await tester.pump(const Duration(seconds: 6));
    }
    await tester.pumpAndSettle();
    expect(find.text('Lip-sync ready'), findsOneWidget);
    await tester.tap(find.byTooltip('Play explanation'));
    await tester.pump(const Duration(milliseconds: 200));
    expect(media.playing, containsAll([1, 2]));
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('authenticated playback and pin seeking', (tester) async {
    final media = Media();
    VideoPlayerPlatform.instance = media;
    await tester.binding.setSurfaceSize(const Size(360, 850));
    await tester.pumpWidget(
      MaterialApp(
        home: PatientWalkthroughPage(api: Api(), caseId: 'demo'),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Avatar'), findsOneWidget);
    expect(find.text('Test summary'), findsOneWidget);
    await tester.tap(find.byTooltip('Play explanation'));
    await tester.pump(const Duration(milliseconds: 200));
    expect(media.playing, containsAll([1, 2]));
    await tester.tap(find.byType(ActionChip));
    await tester.pump(const Duration(milliseconds: 200));
    expect(media.positions[1], const Duration(seconds: 2));
    expect(media.positions[2], const Duration(seconds: 2));
    await tester.tap(find.byTooltip('Pause explanation'));
    await tester.pump(const Duration(milliseconds: 200));
    expect(media.playing, isEmpty);
    await tester.pumpWidget(const SizedBox());
    await tester.pumpAndSettle();
  });

  testWidgets('patient can switch between right and left eye walkthroughs', (
    tester,
  ) async {
    final media = Media(allowedVersions: {'v-right', 'v-left'});
    VideoPlayerPlatform.instance = media;
    await tester.binding.setSurfaceSize(const Size(360, 850));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(
      MaterialApp(
        home: PatientWalkthroughPage(api: BothEyesApi(), caseId: 'demo'),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byType(ChoiceChip), findsNWidgets(2));
    expect(find.text('Right eye summary'), findsOneWidget);
    await tester.tap(find.byTooltip('Play explanation'));
    await tester.pump(const Duration(milliseconds: 200));
    expect(media.playing, {1});
    await tester.tap(find.widgetWithText(ChoiceChip, 'Left eye'));
    await tester.pumpAndSettle();
    expect(find.text('Left eye summary'), findsOneWidget);
    expect(media.playing, isEmpty);
    await tester.tap(find.byTooltip('Play explanation'));
    await tester.pump(const Duration(milliseconds: 200));
    expect(media.playing, {2});
    expect(media.requested, ['video:v-right', 'video:v-left']);
    await tester.pumpWidget(const SizedBox());
    await tester.pumpAndSettle();
  });

  testWidgets('camera video label and circle highlight chip render cleanly', (
    tester,
  ) async {
    final media = Media(expectedVersion: 'v2');
    VideoPlayerPlatform.instance = media;
    await tester.binding.setSurfaceSize(const Size(360, 850));
    await tester.pumpWidget(
      MaterialApp(
        home: PatientWalkthroughPage(api: CameraApi(), caseId: 'demo'),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Doctor video'), findsOneWidget);
    expect(find.text('Macula area · 0:01'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
    await tester.pumpAndSettle();
  });
}
