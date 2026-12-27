import 'dart:convert';
import 'package:http/http.dart' as http;
import 'config.dart';

enum Status {
  clear('Clear'),
  clogged('Clogged'),
  larvae('Larvae found'),
  treated('Treated');

  final String label;
  const Status(this.label);
}

class Gutter {
  final Map<String, dynamic> json;
  const Gutter(this.json);

  Map<String, dynamic> get _telemetry => json['telemetry'];

  String get id => json['id'];
  bool get simulated => json['simulated'];
  String get name => simulated ? '$id (simulated)' : id;
  Status get status => Status.values.byName(json['status']);

  double get growth => (json['growth'] as num).toDouble();

  double? get daysLeft => (json['days_left'] as num?)?.toDouble();
  double? get releaseIn => (json['release_in'] as num?)?.toDouble();
  int get larvae => json['larvae'];
  DateTime? get larvaeAt => json['larvae_at'] == null ? null : DateTime.parse(json['larvae_at']);
  DateTime get updated => DateTime.parse(json['updated']);
  bool get offline => DateTime.now().difference(updated) > offlineAfter;

  bool get water => _telemetry['water'];
  bool get clogged => _telemetry['clogged'];
  bool get raining => _telemetry['raining'];
  int get standingSeconds => (_telemetry['standing_s'] as num).toInt();
  double? get temperature => (_telemetry['temp'] as num?)?.toDouble();
  int get dosesLeft => _telemetry['doses_left'];

  String get photoUrl =>
      '$server/api/gutters/${Uri.encodeComponent(id)}/photo?t=${Uri.encodeComponent('${json['larvae_at']}')}';
}

class Snapshot {
  final bool demo;
  final bool fast;
  final num daySeconds;
  final List<Gutter> gutters;
  final String? chosen;
  final List<dynamic> readings;
  final List<dynamic> events;
  const Snapshot(this.demo, this.fast, this.daySeconds, this.gutters, this.chosen, this.readings, this.events);
}

Future<dynamic> _get(String path) async {
  final response = await http.get(Uri.parse('$server$path')).timeout(const Duration(seconds: 10));
  if (response.statusCode != 200) throw Exception('The server answered ${response.statusCode}');
  return json.decode(utf8.decode(response.bodyBytes));
}

Future<Snapshot> fetchSnapshot(String? wanted) async {
  final data = await _get('/api/gutters');
  final gutters = [for (final g in data['gutters']) Gutter(g)];
  final bool demo = data['demo'];
  final bool fast = data['fast'] == true;
  final num daySeconds = data['day_s'];
  if (gutters.isEmpty) return Snapshot(demo, fast, daySeconds, gutters, null, [], []);

  final chosen = gutters.any((g) => g.id == wanted) ? wanted! : gutters.first.id;
  final id = Uri.encodeComponent(chosen);
  final [readings, events] = await Future.wait(
      [_get('/api/gutters/$id/readings'), _get('/api/events?gutter=$id')]);
  return Snapshot(demo, fast, daySeconds, gutters, chosen, readings, events);
}

Future<bool> setFast(bool fast, String key) async {
  final response = await http.post(Uri.parse('$server/api/speed?fast=$fast'),
      headers: {'X-App-Key': Uri.encodeComponent(key)}).timeout(const Duration(seconds: 10));
  if (response.statusCode == 401) return false;
  if (response.statusCode != 200) throw Exception('The server answered ${response.statusCode}');
  return true;
}

Future<Map<String, dynamic>?> fetchStudy() async {
  final data = await _get('/api/analysis');
  return data['ready'] == true ? data : null;
}
