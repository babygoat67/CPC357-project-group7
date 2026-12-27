import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'api.dart';
import 'style.dart';

class TimersPanel extends StatefulWidget {
  final Gutter gutter;
  final Snapshot data;
  final VoidCallback onSpeedChanged;
  const TimersPanel(this.gutter, {super.key, required this.data, required this.onSpeedChanged});

  @override
  State<TimersPanel> createState() => _TimersPanelState();
}

class _TimersPanelState extends State<TimersPanel> {
  late final Timer _tick;
  int _seconds = 0;
  String? _key;
  bool? _switching;

  @override
  void initState() {
    super.initState();
    _tick = Timer.periodic(const Duration(seconds: 1), (_) => setState(() => _seconds++));
  }

  @override
  void didUpdateWidget(TimersPanel old) {
    super.didUpdateWidget(old);
    if (old.gutter.id != widget.gutter.id || old.gutter.updated != widget.gutter.updated) _seconds = 0;
  }

  @override
  void dispose() {
    _tick.cancel();
    super.dispose();
  }

  double? _now(double? days) {
    if (days == null) return null;
    final left = days - _seconds / widget.data.daySeconds;
    return left < 0.000001 ? 0 : left;
  }

  Future<void> _setFast(bool fast) async {
    final key = _key ?? await showDialog<String>(context: context, builder: (_) => const _KeyDialog());
    if (key == null || key.isEmpty || !mounted) return;
    setState(() => _switching = fast);
    String? problem;
    try {
      final accepted = await setFast(fast, key);
      _key = accepted ? key : null;
      if (!accepted) problem = 'Wrong access key';
    } catch (error) {
      debugPrint('Speed change failed: $error');
      problem = 'The speed could not be changed';
    }
    if (!mounted) return;
    setState(() => _switching = null);
    if (problem != null) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(problem)));
    }
    widget.onSpeedChanged();
  }

  @override
  Widget build(BuildContext context) {
    final g = widget.gutter;
    final adults = g.offline ? null : _now(g.daysLeft);
    final release = g.offline ? null : _now(g.releaseIn);
    final found = g.status == Status.larvae;
    final stopped = g.offline
        ? 'The board is offline.'
        : found
            ? 'The water is too cold for mosquitoes to grow.'
            : 'Starts when larvae are found.';
    final treated = g.status == Status.treated && !g.offline;
    return Panel(
      title: 'Countdown',
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        _timer(
          'Until larvae become adult mosquitoes',
          adults == null ? '–' : adults == 0 ? 'Possible now' : _left(adults),
          adults == null ? stopped : _fastSeconds(adults) ?? 'At the present water temperature',
          critical,
        ),
        const Divider(height: 28, color: gridLine),
        _timer(
          'Until larvicide is released',
          treated ? 'Released' : release == null ? '–' : release > 0 ? _left(release) : 'Due now',
          treated
              ? 'Please still clear the clog.'
              : release == null
                  ? stopped
                  : [?_fastSeconds(release), 'Clear the gutter to stop it'].join('. '),
          blue,
        ),
        if (widget.data.demo) ...[
          const Divider(height: 28, color: gridLine),
          Row(children: [
            const Expanded(child: Text('Speed up', style: TextStyle(fontWeight: FontWeight.w600))),
            Switch(
              value: _switching ?? widget.data.fast,
              onChanged: _switching == null ? _setFast : null,
            ),
          ]),
          Text(widget.data.fast ? '${widget.data.daySeconds} s = 1 day' : 'Off: the countdown runs in real time', style: note),
        ],
      ]),
    );
  }

  Widget _timer(String name, String value, String detail, Color color) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(name, style: const TextStyle(fontWeight: FontWeight.w600)),
      const SizedBox(height: 4),
      Text(value, style: TextStyle(
          fontSize: 30, height: 1.2, fontWeight: FontWeight.w700, color: color,
          fontFeatures: const [FontFeature.tabularFigures()])),
      const SizedBox(height: 2),
      Text(detail, style: note),
    ]);
  }

  String _left(double days) {
    final seconds = (days * 86400).round();
    return '${seconds ~/ 86400} d ${two(seconds ~/ 3600 % 24)}:${two(seconds ~/ 60 % 60)}:${two(seconds % 60)}';
  }

  String? _fastSeconds(double days) =>
      !widget.data.fast || days == 0 ? null : '${(days * widget.data.daySeconds).round()} s at this speed';
}

class _KeyDialog extends StatefulWidget {
  const _KeyDialog();

  @override
  State<_KeyDialog> createState() => _KeyDialogState();
}

class _KeyDialogState extends State<_KeyDialog> {
  final _text = TextEditingController();

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Access key'),
      content: TextField(
        controller: _text,
        autofocus: true,
        obscureText: true,
        decoration: const InputDecoration(helperText: 'The same key as on the phone page'),
        onSubmitted: (value) => Navigator.pop(context, value),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(context, _text.text), child: const Text('OK')),
      ],
    );
  }
}
