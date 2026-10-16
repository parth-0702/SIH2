import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:patient_app/exercise_guide.dart';
import 'package:patient_app/exercise_video_link.dart';

void main() {
  testWidgets(
    'approved video action uses only the supplied link and does not autoplay',
    (tester) async {
      String? opened;
      const url = 'https://www.youtube.com/watch?v=29WFLqHgYZ0';
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: ExerciseGuideCard(
              activity: 'chair stand',
              restrictions: 'Use a stable support',
              video: const {
                'url': url,
                'title': 'Sit to stand',
                'source': 'NHS inform',
                'language': 'en',
                'demonstrated_movement': 'Rising from a chair and sitting',
                'cautions': 'Follow doctor limits',
              },
              onWatch: (link) async {
                opened = link;
              },
            ),
          ),
        ),
      );
      expect(opened, isNull);
      expect(find.textContaining('Use a stable support'), findsOneWidget);
      expect(find.textContaining('Opens YouTube'), findsOneWidget);
      await tester.ensureVisible(find.textContaining('Watch how to do this'));
      await tester.tap(find.textContaining('Watch how to do this'));
      expect(opened, url);
    },
  );

  testWidgets('missing video keeps text guide and care team fallback', (
    tester,
  ) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: ExerciseGuideCard(activity: 'walking')),
      ),
    );
    expect(
      find.textContaining('Ask your care team for a demonstration'),
      findsOneWidget,
    );
    expect(find.textContaining('Watch how to do this'), findsNothing);
  });

  test(
    'unavailable video fails closed and sends no patient information',
    () async {
      const url = 'https://www.youtube.com/watch?v=29WFLqHgYZ0';
      var checked = false;
      final client = MockClient((request) async {
        checked = true;
        expect(request.url.host, 'www.youtube.com');
        expect(request.url.path, '/oembed');
        expect(request.url.queryParameters['url'], url);
        expect(request.headers.containsKey('Authorization'), isFalse);
        return http.Response('', 404);
      });
      expect(await reviewedVideoAvailable(client, url), isFalse);
      expect(checked, isTrue);
      checked = false;
      expect(
        await reviewedVideoAvailable(client, '$url&patient_id=private'),
        isFalse,
      );
      expect(checked, isFalse);
      client.close();
    },
  );
}
