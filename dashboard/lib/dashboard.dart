import 'dart:async';
import 'dart:math';
import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'config.dart';
import 'graph.dart';
import 'study.dart';
import 'style.dart';
import 'timers.dart';

class Dashboard extends StatefulWidget {
  const Dashboard({super.key});

  @override
  State<Dashboard> createState() => _DashboardState();
}

class _DashboardState extends State<Dashboard> {
  Snapshot? _data;
  Map<String, dynamic>? _study;
  String? _chosen;
  bool _reachable = true, _busy = false;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _refresh();
    _timer = Timer.periodic(refreshEvery, (_) => _refresh());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _refresh() async {
    if (_busy) return;
    _busy = true;
    final wanted = _chosen;
    try {
      final data = await fetchSnapshot(wanted);
      final study = _study ?? await fetchStudy();
      if (!mounted) return;
      setState(() {
        _reachable = true;
        _study = study;
        if (_chosen == wanted) {
          _data = data;
          _chosen = data.chosen;
        }
      });
    } catch (error) {
      debugPrint('Refresh failed: $error');
      if (mounted) setState(() => _reachable = false);
    } finally {
      _busy = false;
    }
    if (mounted && _chosen != wanted && wanted != null) _refresh();
  }

  void _choose(String? id) {
    setState(() => _chosen = id);
    _refresh();
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final gutter = data?.gutters.where((g) => g.id == data.chosen).firstOrNull;
    return Scaffold(
      body: SelectionArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 24, 16, 56),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 1120),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                _header(data),
                const SizedBox(height: 16),
                if (!_reachable) ...[_Banner(critical, Icons.cloud_off, _unreachable), const SizedBox(height: 14)],
                if (gutter == null)
                  if (_reachable) const Panel(title: 'Waiting for the first reading', child: Text(
                      'Start the board or the simulator. The gutter appears here by itself.'))
                  else const SizedBox()
                else
                  ..._content(data!, gutter),
                if (_study != null) ...[const SizedBox(height: 14), StudyPanel(_study!)],
              ]),
            ),
          ),
        ),
      ),
    );
  }

  String get _unreachable => server.contains('YOUR_IP')
      ? 'Open lib/config.dart and change YOUR_IP to the External IP of your VM.'
      : 'Cannot reach $server. Check that the VM and app.py are running, and that the IP in lib/config.dart is right.';

  Widget _header(Snapshot? data) {
    return Wrap(
      alignment: WrapAlignment.spaceBetween,
      crossAxisAlignment: WrapCrossAlignment.center,
      spacing: 20,
      runSpacing: 8,
      children: [
        const Text('Aedes Gutter Monitor', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700, color: ink)),
        if (data != null && data.gutters.isNotEmpty)
          Row(mainAxisSize: MainAxisSize.min, children: [
            if (data.fast) Text('Sped up: ${data.daySeconds} s = 1 day', style: note),
            const SizedBox(width: 16),
            DropdownButton<String>(
              value: data.gutters.any((g) => g.id == _chosen) ? _chosen : data.chosen,
              onChanged: _choose,
              items: [for (final g in data.gutters) DropdownMenuItem(value: g.id, child: Text(g.name))],
            ),
          ]),
      ],
    );
  }

  List<Widget> _content(Snapshot data, Gutter gutter) {
    final times = [for (final r in data.readings) clock(DateTime.parse(r['ts']))];
    final growth = [for (final r in data.readings) r['growth'] == null ? null : (r['growth'] as num) * 100.0];
    final temps = [for (final r in data.readings) (r['temp'] as num?)?.toDouble()];
    final known = temps.nonNulls;
    const gap = SizedBox(height: 14);
    return [
      if (gutter.clogged && !gutter.offline) ...[
        _Banner(warning, Icons.warning_amber_rounded,
            '${gutter.id} is clogged. Water has been standing for ${duration(gutter.standingSeconds)}. Please clear the gutter.'),
        gap,
      ],
      _Columns([_StatusPanel(gutter), _NowPanel(gutter), _PhotoPanel(gutter)]),
      gap,
      _Columns(firstFlex: 2, [
        Panel(
          title: 'Mosquito growth over time',
          subtitle: 'starts when larvae are found, 100% = adults possible',
          child: Graph(labels: times, series: [Series('Growth', blue, growth)], min: 0, max: 100, unit: '%'),
        ),
        TimersPanel(gutter, data: data, onSpeedChanged: _refresh),
      ]),
      gap,
      _Columns([
        Panel(
          title: 'Water temperature',
          subtitle: '°C, warmer water means faster growth',
          child: Graph(
            labels: times,
            series: [Series('Temperature', blue, temps)],
            min: known.fold(20.0, min).floorToDouble(),
            max: known.fold(36.0, max).ceilToDouble(),
            unit: ' °C',
          ),
        ),
        _EventsPanel(data.events),
      ]),
      gap,
      _FleetPanel(data.gutters),
    ];
  }
}

class _Columns extends StatelessWidget {
  final List<Widget> children;
  final int firstFlex;
  const _Columns(this.children, {this.firstFlex = 1});

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.sizeOf(context).width < 820) {
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 14, children: children);
    }
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 14,
        children: [
          for (final (i, child) in children.indexed) Expanded(flex: i == 0 ? firstFlex : 1, child: child),
        ],
      ),
    );
  }
}

class _Banner extends StatelessWidget {
  final Color color;
  final IconData icon;
  final String text;
  const _Banner(this.color, this.icon, this.text);

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        border: Border.all(color: color),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(children: [
        Icon(icon, color: ink),
        const SizedBox(width: 12),
        Expanded(child: Text(text, style: const TextStyle(fontWeight: FontWeight.w600, color: ink))),
      ]),
    );
  }
}

class _StatusPanel extends StatelessWidget {
  final Gutter gutter;
  const _StatusPanel(this.gutter);

  @override
  Widget build(BuildContext context) {
    final (color, icon) = gutter.offline
        ? (softInk, Icons.cloud_off)
        : switch (gutter.status) {
            Status.clear => (good, Icons.check_circle),
            Status.clogged => (warning, Icons.warning_rounded),
            Status.larvae => (critical, Icons.error),
            Status.treated => (blue, Icons.water_drop),
          };
    return Panel(
      title: 'Status',
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Icon(icon, color: color, size: 34),
          const SizedBox(width: 10),
          Expanded(
            child: Text(gutter.offline ? 'Offline' : gutter.status.label,
                style: const TextStyle(fontSize: 30, height: 1.1, fontWeight: FontWeight.w700, color: ink)),
          ),
        ]),
        const SizedBox(height: 14),
        if (!gutter.offline) ...[
          Text(_countdown, style: const TextStyle(fontWeight: FontWeight.w600)),
          const SizedBox(height: 10),
          LinearProgressIndicator(
            value: gutter.growth,
            minHeight: 10,
            color: color,
            backgroundColor: gridLine,
            borderRadius: BorderRadius.circular(4),
          ),
          const SizedBox(height: 6),
          Text('Mosquito growth: ${(gutter.growth * 100).round()}% of the way from larva to adult', style: note),
          const SizedBox(height: 14),
          Text(_next),
        ],
      ]),
    );
  }

  String get _countdown {
    final left = gutter.daysLeft;
    if (gutter.standingSeconds == 0) return 'No standing water, so mosquitoes cannot grow.';
    if (left == null && gutter.status == Status.larvae) return 'The water is too cold for mosquitoes to grow.';
    if (left == null) return 'The countdown starts when larvae are found.';
    if (left == 0) return 'Adult mosquitoes are possible now.';
    return 'Adult mosquitoes possible in ${days(left)}';
  }

  String get _next {
    final release = gutter.releaseIn;
    return switch (gutter.status) {
      Status.clear => gutter.standingSeconds == 0 ? 'Nothing to do.' : 'Waiting to see if the water drains.',
      Status.clogged => 'Please clear the gutter. No larvae confirmed, so no larvicide.',
      Status.larvae when release == null => 'Please clear the gutter.',
      Status.larvae when release == 0 => 'Not cleared in time: larvicide is due now.',
      Status.larvae => 'Clear the gutter within ${days(release!)}, or larvicide is released.',
      Status.treated => 'Larvicide was released. Please still clear the clog.',
    };
  }
}

class _NowPanel extends StatelessWidget {
  final Gutter gutter;
  const _NowPanel(this.gutter);

  @override
  Widget build(BuildContext context) {
    final temperature = gutter.temperature;
    final larvaeAt = gutter.larvaeAt;
    final facts = {
      'Water at sensor': gutter.water ? 'Yes' : 'No',
      'Standing for': gutter.water ? duration(gutter.standingSeconds) : '–',
      'Water temperature': temperature == null ? 'Sensor error' : '${temperature.toStringAsFixed(1)} °C',
      'Rain': gutter.raining ? 'Raining' : 'Dry',
      'Larvae in last scan': larvaeAt == null ? '–' : '${gutter.larvae} (${clock(larvaeAt)})',
      'Larvicide left': '${gutter.dosesLeft} portions',
      'Last reading': clock(gutter.updated),
    };
    return Panel(
      title: 'Right now',
      child: Column(children: [
        for (final MapEntry(:key, :value) in facts.entries)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 4),
            child: Row(children: [
              Expanded(child: Text(key, style: const TextStyle(color: softInk))),
              Text(value, style: const TextStyle(fontWeight: FontWeight.w600)),
            ]),
          ),
      ]),
    );
  }
}

class _PhotoPanel extends StatelessWidget {
  final Gutter gutter;
  const _PhotoPanel(this.gutter);

  @override
  Widget build(BuildContext context) {
    return Panel(
      title: 'Latest scan',
      child: gutter.simulated
          ? const Text('Simulated gutters have no pictures.', style: note)
          : gutter.larvaeAt == null
              ? const Text('No scan yet. Open /camera on your phone.', style: note)
              : ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: SizedBox(
                    height: 210,
                    width: double.infinity,
                    child: Image.network(
                      gutter.photoUrl,
                      fit: BoxFit.contain,
                      gaplessPlayback: true,
                      semanticLabel: 'Latest gutter picture with detected larvae marked',
                      errorBuilder: (_, _, _) => const Text('The picture could not be loaded.', style: note),
                    ),
                  ),
                ),
    );
  }
}

class _EventsPanel extends StatelessWidget {
  final List<dynamic> events;
  const _EventsPanel(this.events);

  @override
  Widget build(BuildContext context) {
    return Panel(
      title: 'What happened',
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (events.isEmpty) const Text('Nothing yet', style: note),
        for (final event in events.take(7))
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 5),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              SizedBox(width: 74, child: Text(clock(DateTime.parse(event['ts'])), style: note)),
              Expanded(child: Text(event['text'])),
            ]),
          ),
      ]),
    );
  }
}

class _FleetPanel extends StatelessWidget {
  final List<Gutter> gutters;
  const _FleetPanel(this.gutters);

  @override
  Widget build(BuildContext context) {
    int urgency(Gutter g) => switch (g.status) {
          Status.larvae => 3,
          Status.clogged => 2,
          Status.treated => 1,
          Status.clear => 0,
        };
    final sorted = [...gutters]..sort((a, b) {
        final byStatus = urgency(b).compareTo(urgency(a));
        return byStatus != 0 ? byStatus : b.growth.compareTo(a.growth);
      });
    return Panel(
      title: 'All gutters',
      subtitle: 'most urgent first',
      child: DataGrid(
        const ['Gutter', 'Status', 'Growth', 'Days to adults', 'Temp °C', 'Larvae', 'Doses left'],
        [
          for (final g in sorted)
            [
              g.name,
              g.offline ? 'Offline' : g.status.label,
              '${(g.growth * 100).round()}%',
              g.daysLeft?.toStringAsFixed(1) ?? '–',
              g.temperature?.toStringAsFixed(1) ?? '–',
              '${g.larvae}',
              '${g.dosesLeft}',
            ],
        ],
      ),
    );
  }
}
