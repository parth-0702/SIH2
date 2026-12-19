import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:patient_app/api.dart';
import 'package:patient_app/config_repository.dart';
import 'package:patient_app/config_reminders.dart';
import 'package:patient_app/camera_counting.dart';
import 'package:patient_app/exercise_guide.dart';
import 'package:patient_app/main.dart';
import 'package:patient_app/patient_widgets.dart';

void main() {
  test('first synced care plan schedules reminders once per version', () async {
    final config =
        jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
    config['doctor_plan'] = {'follow_up_date': '2027-01-20'};
    config['features']['reminders'] = true;
    config['follow_up']['reminder_lead_days'] = [7, 1];
    final api = PatientApi(
      client: MockClient((request) async {
        if (request.url.path.endsWith('/catalog')) {
          return http.Response('{"messages":{}}', 200);
        }
        return http.Response(
          jsonEncode({'config': config, 'config_version': 'plan-1'}),
          200,
        );
      }),
    );
    final scheduled = <DateTime>[];
    final repo = ConfigRepository(api, onVersionChanged: (value) async {
      scheduled.addAll(configReminderTimes(value, DateTime(2027, 1, 1)));
    });
    await repo.refresh();
    expect(repo.updatedNotice, isFalse);
    await repo.refresh(force: true);
    expect(scheduled, [DateTime(2027, 1, 13, 9), DateTime(2027, 1, 19, 9)]);
  });

  test(
    'old cached configuration forces a full fetch instead of keeping a broken ETag payload',
    () async {
      const storage = FlutterSecureStorage();
      await storage.write(
        key: 'patient_config_test-patient_data',
        value: jsonEncode(safePatientConfig),
      );
      await storage.write(
        key: 'patient_config_test-patient_version',
        value: 'old-etag',
      );
      final full =
          jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
      full['doctor_plan'] = {'step_goal': 3000};
      final api = PatientApi(
        client: MockClient((request) async {
          expect(request.headers.containsKey('If-None-Match'), isFalse);
          if (request.url.path.endsWith('/catalog')) {
            return http.Response('{"messages":{}}', 200);
          }
          return http.Response(
            jsonEncode({'config': full, 'config_version': 'new-etag'}),
            200,
          );
        }),
      );
      final repo = ConfigRepository(api);
      await repo.loadCached();
      expect(repo.version, isNull);
      await repo.refresh();
      expect(repo.section('doctor_plan')['step_goal'], 3000);
      expect(
        await storage.read(key: 'patient_config_test-patient_format'),
        '2',
      );
    },
  );
  test('doctor step goals and follow-up survive configuration parsing', () {
    final source =
        jsonDecode(jsonEncode(safePatientConfig)) as Map<String, dynamic>;
    source['doctor_plan'] = {
      'step_goal': 3000,
      'follow_up_date': '2026-12-01',
      'nutrition_guidance': 'Doctor food note',
      'unexpected': 'ignored',
    };
    final parsed = ConfigRepository.parse(jsonEncode(source))!;
    expect(parsed['doctor_plan']['step_goal'], 3000);
    expect(parsed['doctor_plan']['follow_up_date'], '2026-12-01');
    expect(parsed['doctor_plan'].containsKey('unexpected'), isFalse);
    expect(parsed['features']['exercise'], isFalse);
    source['doctor_plan']['step_goal'] = -1;
    expect(ConfigRepository.parse(jsonEncode(source)), isNull);
  });
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(
    () => FlutterSecureStorage.setMockInitialValues({
      'patient_token': 'test-token',
      'patient_id': 'test-patient',
    }),
  );
  test('patient reads only advertise a JSON response', () async {
    final api = PatientApi(
      client: MockClient((request) async {
        expect(request.method, 'GET');
        expect(request.headers['accept'], 'application/json');
        expect(request.headers.containsKey('content-type'), isFalse);
        expect(request.body, isEmpty);
        return http.Response(
          request.url.path.endsWith('/cases') ? '{"cases":[]}' : '{}',
          200,
        );
      }),
    );
    await api.summary();
    expect(await api.cases(), isEmpty);
  });
  test(
    'HTML restart errors retry once and concurrent reads share a request',
    () async {
      var calls = 0;
      final api = PatientApi(
        retryDelay: Duration.zero,
        client: MockClient((_) async {
          calls++;
          return calls == 1
              ? http.Response('<html>Restarting</html>', 503)
              : http.Response('{"name":"Test patient"}', 200);
        }),
      );
      final results = await Future.wait([api.me(), api.me(), api.me()]);
      expect(calls, 2);
      expect(results.every((row) => row['name'] == 'Test patient'), isTrue);
      await api.me();
      expect(calls, 2);
      api.invalidateReads();
      await api.me();
      expect(calls, 3);
    },
  );
  test(
    'a bad HTML response explains service trouble, not unreadable data',
    () async {
      final api = PatientApi(
        client: MockClient(
          (_) async => http.Response('<html>Error</html>', 500),
        ),
      );
      await expectLater(
        api.me(),
        throwsA(
          isA<ApiException>().having(
            (e) => e.message,
            'message',
            contains('care service could not finish'),
          ),
        ),
      );
    },
  );
  test('late unauthorized response cannot sign out the next patient', () async {
    final started = Completer<void>();
    final response = Completer<http.Response>();
    final api = PatientApi(
      client: MockClient((req) async {
        if (req.method == 'POST') {
          return http.Response('{"token":"new","patient_id":"next"}', 200);
        }
        started.complete();
        return response.future;
      }),
    );
    final old = api.me();
    await started.future;
    await api.login('next@example.test', 'password');
    response.complete(http.Response('', 401));
    await expectLater(old, throwsA(isA<ApiException>()));
    expect(await api.token, 'new');
  });
  test('concurrent offline entries are both retained', () async {
    final api = PatientApi(
      client: MockClient((_) async => http.Response('', 503)),
    );
    await Future.wait([
      api.addEntry('steps', {'client_id': 'a'}),
      api.addEntry('steps', {'client_id': 'b'}),
    ]);
    final queued = await api.pendingEntries();
    expect(queued, hasLength(2));
    await api.discardPending(queued.first);
    await api.discardPending(queued.first);
    expect(await api.pendingEntries(), [queued.last]);
  });
  test('a rejected queued entry does not block valid entries', () async {
    var offline = true;
    final api = PatientApi(
      client: MockClient((request) async {
        if (offline) return http.Response('', 503);
        if (request.url.path.endsWith('/exercise')) {
          return http.Response('{"error":"Activity approval changed"}', 403);
        }
        return http.Response('{}', 201);
      }),
    );
    expect(await api.addEntry('exercise', {'client_id': 'a'}), isFalse);
    expect(await api.addEntry('steps', {'client_id': 'b'}), isFalse);
    offline = false;

    expect(await api.syncPending(), 1);
    expect((await api.pendingEntries()).single['kind'], 'exercise');
  });
  test('a successful step import supersedes an older queued import', () async {
    final counts = <int>[];
    final api = PatientApi(
      client: MockClient((request) async {
        counts.add(jsonDecode(request.body)['count'] as int);
        return counts.length == 1
            ? http.Response('', 503)
            : http.Response('{}', 201);
      }),
    );
    const dailyId = 'health-connect:2026-12-18';
    expect(
      await api.addEntry('steps', {'client_id': dailyId, 'count': 300}),
      isFalse,
    );
    expect(
      await api.addEntry('steps', {'client_id': dailyId, 'count': 500}),
      isTrue,
    );

    expect(await api.syncPending(), 0);
    expect(counts, [300, 500]);
  });
  test('HTML 401 clears authentication and returns to sign in', () async {
    var expired = false;
    final api = PatientApi(
      client: MockClient(
        (_) async => http.Response('<html>Unauthorized</html>', 401),
      ),
    );
    api.onSessionExpired = () => expired = true;
    await expectLater(
      api.me(),
      throwsA(isA<ApiException>().having((e) => e.status, 'status', 401)),
    );
    expect(expired, isTrue);
    expect(await api.token, isNull);
  });
  testWidgets(
    'returning to Eye Health finds a new walkthrough without reloading existing images',
    (tester) async {
      final requested = <String?>[];
      var hasWalkthrough = false;
      final api = PatientApi(
        client: MockClient((request) async {
          if (request.url.path.endsWith('/image')) {
            requested.add(request.url.queryParameters['eye']);
            return http.Response('', 404);
          }
          return http.Response(
            jsonEncode({
              'cases': [
                {
                  'id': 'both-eyes',
                  'has_walkthrough': hasWalkthrough,
                  'submitted_at': '2026-12-18',
                  'doctor_grade': 1,
                  'doctor_note': 'Please bring your previous eye report.',
                  'referral_note': 'Book a follow-up with your clinic.',
                  'care_plan': {
                    'version': 1,
                    'plan': {
                      'follow_up': 'Bring your current medication list.',
                    },
                  },
                  'eye_grades': {'left': 0, 'right': 1},
                  'status': 'Reviewed',
                },
                {
                  'id': 'legacy-eye',
                  'submitted_at': '2026-12-16',
                  'doctor_grade': 1,
                  'eye_grades': {},
                  'status': 'Reviewed',
                },
              ],
            }),
            200,
          );
        }),
      );
      await tester.binding.setSurfaceSize(const Size(700, 1200));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      Widget screen({bool isVisible = true}) => MaterialApp(
        home: EyePage(api: api, isVisible: isVisible),
      );
      await tester.pumpWidget(screen());
      await tester.pumpAndSettle();
      expect(find.text('Reviewed by your doctor'), findsNWidgets(2));
      expect(find.text('Left eye · Doctor grade 0'), findsNothing);
      expect(find.textContaining('Please bring'), findsNothing);
      expect(find.textContaining('medication list'), findsNothing);
      expect(requested, isEmpty);

      await tester.tap(find.text('Review details').first);
      await tester.pumpAndSettle();
      expect(find.textContaining('Please bring'), findsOneWidget);
      expect(find.textContaining('Book a follow-up'), findsOneWidget);
      await tester.tap(find.text('Review details').first);
      await tester.pumpAndSettle();

      await tester.tap(find.text('Doctor-approved plan').first);
      await tester.pumpAndSettle();
      expect(find.textContaining('medication list'), findsOneWidget);
      await tester.tap(find.text('Doctor-approved plan').first);
      await tester.pumpAndSettle();

      await tester.tap(find.text('Retinal photos').first);
      await tester.pumpAndSettle();
      expect(find.text('Left eye · Doctor grade 0'), findsOneWidget);
      expect(find.text('Watch your doctor’s explanation'), findsNothing);
      expect(requested, ['right', 'left']);

      await tester.pumpWidget(screen());
      await tester.pumpAndSettle();
      expect(requested, ['right', 'left']);

      await tester.pumpWidget(screen(isVisible: false));
      hasWalkthrough = true;
      await tester.pumpWidget(screen());
      await tester.pumpAndSettle();
      expect(find.text('Watch your doctor’s explanation'), findsOneWidget);
      expect(requested, ['right', 'left']);

      await tester.tap(find.text('Try again').first);
      await tester.pumpAndSettle();
      expect(requested, ['right', 'left', 'right']);
    },
  );
  test(
    'refreshCases bypasses a stale in-flight request and preserves fresh cache',
    () async {
      final first = Completer<http.Response>();
      var call = 0;
      final api = PatientApi(
        client: MockClient((_) {
          call++;
          if (call == 1) return first.future;
          return Future.value(
            http.Response(
              jsonEncode({
                'cases': [
                  {
                    'id': 'case-1',
                    'status': 'Reviewed',
                    'has_walkthrough': true,
                  },
                ],
              }),
              200,
            ),
          );
        }),
      );

      final staleRead = api.cases();
      final freshRows = await api.refreshCases();
      expect(freshRows.single['has_walkthrough'], isTrue);

      first.complete(
        http.Response(
          jsonEncode({
            'cases': [
              {'id': 'case-1', 'status': 'Reviewed', 'has_walkthrough': false},
            ],
          }),
          200,
        ),
      );
      expect((await staleRead).single['has_walkthrough'], isFalse);

      // Subsequent cached read must still see the newer response.
      final cachedRows = await api.cases();
      expect(cachedRows.single['has_walkthrough'], isTrue);
      expect(call, 2);
    },
  );
  test(
    'POST is never automatically retried; idempotent entries survive a restart',
    () async {
      var calls = 0;
      final api = PatientApi(
        client: MockClient((_) async {
          calls++;
          return http.Response('<html>Restart</html>', 503);
        }),
      );
      final synced = await api.addEntry('steps', {
        'client_id': 'stable-today',
        'count': 15,
      });
      expect(synced, isFalse);
      expect(calls, 1);
      expect(
        (await api.pendingEntries()).single['body']['client_id'],
        'stable-today',
      );
    },
  );
  test(
    'simple mode and text size persist locally while server sync is unavailable',
    () async {
      final api = PatientApi(
        client: MockClient(
          (_) async => http.Response('<html>Error</html>', 500),
        ),
      );
      final repo = ConfigRepository(api);
      await repo.savePreferences(simplified: true, textScale: 1.2);
      expect(repo.simplified, isTrue);
      expect(repo.textScale, 1.2);
      expect(repo.preferencesPending, isTrue);
      final reloaded = ConfigRepository(api);
      await reloaded.loadCached();
      expect(reloaded.simplified, isTrue);
      expect(reloaded.textScale, 1.2);
      expect(reloaded.enabled('exercise'), isFalse);
      await repo.savePreferences(simplified: false);
      expect(repo.simplified, isFalse);
    },
  );
  test(
    'slow display preference sync does not delay clinical configuration',
    () async {
      const storage = FlutterSecureStorage();
      await storage.write(
        key: 'patient_config_test-patient_preferences_pending',
        value: 'true',
      );
      final profileResponse = Completer<http.Response>();
      var configFetched = false;
      final api = PatientApi(
        client: MockClient((request) async {
          if (request.url.path.endsWith('/profile')) {
            return profileResponse.future;
          }
          if (request.url.path.endsWith('/config')) {
            configFetched = true;
            return http.Response(
              jsonEncode({
                'config': safePatientConfig,
                'config_version': 'current-plan',
              }),
              200,
            );
          }
          return http.Response('{"messages":{}}', 200);
        }),
      );
      final repo = ConfigRepository(api);
      await repo.loadCached();
      await repo.refresh(force: true).timeout(const Duration(seconds: 2));
      expect(configFetched, isTrue);
      expect(repo.exerciseConfigCurrent, isTrue);
      expect(repo.preferencesPending, isTrue);
      profileResponse.complete(http.Response('{}', 200));
      await Future<void>.delayed(Duration.zero);
    },
  );
  test(
    'Activity stays discoverable without enabling an unapproved exercise',
    () {
      final repo = ConfigRepository(PatientApi());
      (repo.config['ui'] as Map)['hidden_tabs'] = ['activity'];
      expect(repo.tabs, contains('activity'));
      expect(repo.enabled('exercise'), isFalse);
    },
  );
  test('camera guide is offered only for recognised chair-rise movements', () {
    expect(exerciseGuide('chair stand').camera, isTrue);
    expect(exerciseGuide('walking').camera, isFalse);
    expect(
      exerciseGuide('Unknown activity').steps.first,
      contains('Ask your care team'),
    );
  });
  test('camera counter ignores noise, standing-only and lost tracking', () {
    final counter = ChairRiseCounter();
    for (var i = 0; i < 8; i++) {
      counter.observe(175);
    }
    expect(counter.count, 0);
    counter.observe(90);
    counter.observe(170);
    expect(counter.count, 0);
    for (var i = 0; i < 3; i++) {
      counter.observe(90);
    }
    for (var i = 0; i < 3; i++) {
      counter.observe(170);
    }
    expect(counter.count, 1);
    for (var i = 0; i < 3; i++) {
      counter.observe(90);
    }
    counter.observe(null);
    for (var i = 0; i < 3; i++) {
      counter.observe(170);
    }
    expect(counter.count, 1);
  });
  test('Android padded YUV planes convert to packed VU NV21', () {
    final bytes = yuv420ToNv21(2, 2, [
      (
        bytes: Uint8List.fromList([1, 2, 0, 3, 4, 0]),
        rowStride: 3,
        pixelStride: 1,
      ),
      (bytes: Uint8List.fromList([5, 0]), rowStride: 2, pixelStride: 2),
      (bytes: Uint8List.fromList([6, 0]), rowStride: 2, pixelStride: 2),
    ]);
    expect(bytes, [1, 2, 3, 4, 6, 5]);
    expect(() => yuv420ToNv21(3, 2, []), throwsFormatException);
  });
  testWidgets('table menu opens Activity at narrow width', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    String? chosen;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: NavigationMenuTable(
            repo: ConfigRepository(PatientApi()),
            onNavigate: (key) => chosen = key,
          ),
        ),
      ),
    );
    expect(find.text('WHAT YOU CAN DO'), findsOneWidget);
    await tester.tap(find.byKey(const Key('home-card-activity')));
    expect(chosen, 'activity');
    expect(tester.takeException(), isNull);
  });
  testWidgets('retry panel can reload a failed screen', (tester) async {
    var retries = 0;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: RetryPanel(
            title: 'Records',
            error: 'Temporarily busy',
            onRetry: () => retries++,
          ),
        ),
      ),
    );
    await tester.tap(find.text('Try again'));
    expect(retries, 1);
  });

  testWidgets('approved activities show instructions and records fit a phone', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = PatientApi(
      client: MockClient((request) async {
        if (request.url.path.endsWith('/cases')) {
          return http.Response(
            jsonEncode({
              'cases': [
                {
                  'id': 'sample',
                  'care_plan': {
                    'plan': {
                      'activity_clearance': 'approved',
                      'activity_restrictions': 'Sample doctor limits',
                    },
                  },
                },
              ],
            }),
            200,
          );
        }
        return http.Response('{"entries":[]}', 200);
      }),
    );
    final repo = ConfigRepository(api);
    (repo.config['features'] as Map)['exercise'] = true;
    (repo.config['exercise'] as Map)['allowed_activities'] = [
      'chair stand',
      'walking',
    ];
    repo.exerciseConfigCurrent = true;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ActivityPage(api: api, configRepo: repo),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('chair stand'), findsOneWidget);
    expect(find.textContaining('Use a stable chair'), findsOneWidget);
    expect(find.text('Camera-assisted chair rises'), findsOneWidget);
    expect(tester.takeException(), isNull);
    repo.requireFreshExerciseConfig();
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ActivityPage(api: api, configRepo: repo),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Camera-assisted chair rises'), findsNothing);
    expect(
      find.textContaining('Checking your latest care plan'),
      findsOneWidget,
    );
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: RecordsPage(api: api, configRepo: repo),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Average blood sugar (HbA1c)'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  testWidgets('profile toggle visibly changes and retains its state', (
    tester,
  ) async {
    final api = PatientApi(
      client: MockClient(
        (_) async => http.Response(
          jsonEncode({'name': 'Sample', 'email': 'sample@example.invalid'}),
          200,
        ),
      ),
    );
    final repo = ConfigRepository(api);
    await tester.pumpWidget(
      AnimatedBuilder(
        animation: repo,
        builder: (_, _) => MaterialApp(
          home: Scaffold(
            body: ProfilePage(api: api, configRepo: repo, onSignOut: () {}),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    final toggle = find.byKey(const Key('simpler-screens-toggle'));
    await tester.ensureVisible(toggle);
    await tester.tap(toggle);
    await tester.pumpAndSettle();
    expect(repo.simplified, isTrue);
    expect(tester.widget<SwitchListTile>(toggle).value, isTrue);
    await tester.tap(toggle);
    await tester.pumpAndSettle();
    expect(repo.simplified, isFalse);
    expect(tester.takeException(), isNull);
  });
}
