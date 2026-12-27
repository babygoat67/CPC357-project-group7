import 'dart:convert';
import 'package:aedes_dashboard/dashboard.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';

Map<String, dynamic> gutter({bool clogged = false, String? status, double? releaseIn, DateTime? updated, double? temp = 29.5}) => {
      'id': 'gutter-01',
      'simulated': false,
      'updated': (updated ?? DateTime.now()).toUtc().toIso8601String(),
      'telemetry': {
        'water': clogged, 'standing_s': clogged ? 45 : 0, 'temp': temp,
        'raining': false, 'clogged': clogged, 'doses_left': 6,
      },
      'status': status ?? (clogged ? 'clogged' : 'clear'),
      'growth': releaseIn == null ? 0.0 : 0.4,
      'days_left': releaseIn == null ? null : releaseIn + 3, 'release_in': releaseIn,
      'larvae': 0, 'larvae_at': null,
    };

Future<void> show(WidgetTester tester, Map<String, dynamic>? data,
    {Map<String, dynamic> study = const {'ready': false}, bool fast = false}) async {
  final client = MockClient((request) async {
    if (data == null) return http.Response('error', 500);
    final path = request.url.path;
    if (path == '/api/speed') {
      if (request.headers['X-App-Key'] != 'secret') return http.Response('{}', 401);
      fast = request.url.queryParameters['fast'] == 'true';
      return http.Response('{}', 200);
    }
    if (path == '/api/gutters') {
      return http.Response(json.encode({'demo': true, 'fast': fast, 'day_s': fast ? 5 : 86400, 'gutters': [data]}), 200);
    }
    if (path == '/api/analysis') return http.Response(json.encode(study), 200);
    return http.Response('[]', 200);
  });
  await http.runWithClient(() async {
    await tester.pumpWidget(const MaterialApp(home: Dashboard()));
    await tester.pumpAndSettle();
  }, () => client);
}

void main() {
  testWidgets('a clogged gutter shows the reminder', (tester) async {
    await show(tester, gutter(clogged: true));
    expect(find.textContaining('gutter-01 is clogged. Water has been standing for 45 s'), findsOneWidget);
    expect(find.text('The countdown starts when larvae are found.'), findsOneWidget);
    expect(find.text('Starts when larvae are found.'), findsNWidgets(2));
    expect(find.textContaining('no larvicide'), findsOneWidget);
  });

  testWidgets('a clear gutter shows no reminder', (tester) async {
    await show(tester, gutter());
    expect(find.textContaining('is clogged'), findsNothing);
    expect(find.text('Nothing to do.'), findsOneWidget);
  });

  testWidgets('larvae show the time left to clear the gutter', (tester) async {
    await show(tester, gutter(clogged: true, status: 'larvae', releaseIn: 2.2));
    expect(find.text('Clear the gutter within about 2 days, or larvicide is released.'), findsOneWidget);
    expect(find.text('Adult mosquitoes possible in about 5 days'), findsOneWidget);
  });

  testWidgets('the timers count down between readings', (tester) async {
    await show(tester, gutter(clogged: true, status: 'larvae', releaseIn: 2.2), fast: true);
    expect(find.text('5 d 04:48:00'), findsOneWidget);
    expect(find.text('2 d 04:48:00'), findsOneWidget);
    expect(find.text('26 s at this speed'), findsOneWidget);
    expect(find.text('11 s at this speed. Clear the gutter to stop it'), findsOneWidget);
    await tester.pump(const Duration(seconds: 1));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('24 s at this speed'), findsOneWidget);
    expect(find.text('9 s at this speed. Clear the gutter to stop it'), findsOneWidget);
  });

  testWidgets('the countdown runs in real time until it is sped up', (tester) async {
    await show(tester, gutter(clogged: true, status: 'larvae', releaseIn: 2.2));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('5 d 04:47:59'), findsOneWidget);
    expect(find.text('Off: the countdown runs in real time'), findsOneWidget);
  });

  testWidgets('the timers stop when there is no water', (tester) async {
    await show(tester, gutter());
    expect(find.text('Starts when larvae are found.'), findsNWidgets(2));
  });

  testWidgets('a board that stopped sending is offline', (tester) async {
    await show(tester, gutter(clogged: true, updated: DateTime.now().subtract(const Duration(minutes: 10))));
    expect(find.text('Offline'), findsWidgets);
    expect(find.textContaining('is clogged'), findsNothing);
  });

  testWidgets('a broken temperature sensor is reported', (tester) async {
    await show(tester, gutter(temp: null));
    expect(find.text('Sensor error'), findsOneWidget);
  });

  testWidgets('a server problem is reported', (tester) async {
    await show(tester, null);
    expect(find.byIcon(Icons.cloud_off), findsOneWidget);
  });

  testWidgets('the area with the most larvae is named first', (tester) async {
    await show(tester, gutter(), study: {
      'ready': true, 'days': 30,
      'areas': [
        {'area': 'Area D', 'gutters': 8, 'clogs': 12, 'found': 7, 'doses': 5, 'with_larvae': 7, 'risk': 'High'},
        {'area': 'Area C', 'gutters': 8, 'clogs': 2, 'found': 1, 'doses': 0, 'with_larvae': 1, 'risk': 'Low'},
      ],
    });
    expect(find.text('Check Area D first: larvae were found in 7 of its 8 gutters.'), findsOneWidget);
    expect(find.text('High'), findsOneWidget);
    expect(find.text('Low'), findsOneWidget);
    expect(find.textContaining('Without'), findsNothing);
  });
}
