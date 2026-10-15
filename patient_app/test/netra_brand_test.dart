import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:patient_app/netra_brand.dart';

void main() {
  testWidgets('patient branding uses the Netra-Screen eye asset', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: Scaffold(body: NetraBrand())));
    final image = tester.widget<Image>(find.byType(Image));
    expect((image.image as AssetImage).assetName, 'assets/brand/netra-symbol.png');
    expect(find.textContaining('netra'), findsOneWidget);
  });

  testWidgets('loading state has an accessible label and animated emblem', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: Scaffold(
      body: NetraLoader(label: 'Loading your care…'))));
    expect(find.bySemanticsLabel('Loading your care…'), findsOneWidget);
    expect(find.byType(CustomPaint), findsWidgets);
    await tester.pump(const Duration(milliseconds: 700));
    expect(find.bySemanticsLabel('Loading your care…'), findsOneWidget);
  });
}
