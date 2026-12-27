import 'package:material_ui/material_ui.dart';
import 'style.dart';

class StudyPanel extends StatelessWidget {
  final Map<String, dynamic> study;
  const StudyPanel(this.study, {super.key});

  @override
  Widget build(BuildContext context) {
    final List<dynamic> areas = study['areas'];
    final top = areas.first;
    final total = areas.fold(0, (sum, a) => sum + (a['gutters'] as int));
    return Panel(
      title: 'Risk by area',
      subtitle: '$total simulated gutters in ${areas.length} areas, ${study['days']} days, all using the system',
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(
          top['with_larvae'] == 0
              ? 'No larvae were found in any area.'
              : 'Check ${top['area']} first: larvae were found in ${top['with_larvae']} of its ${top['gutters']} gutters.',
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: ink),
        ),
        const SizedBox(height: 12),
        for (final area in areas) _AreaRow(area),
        const SizedBox(height: 12),
        DataGrid(
          const ['Area', 'Gutters with larvae', 'Times larvae found', 'Clogs', 'Larvicide used'],
          [
            for (final a in areas)
              [
                '${a['area']}',
                '${a['with_larvae']} of ${a['gutters']}',
                '${a['found']}',
                '${a['clogs']}',
                '${a['doses']}',
              ],
          ],
        ),
        const SizedBox(height: 12),
        const Text(
          "Risk is the share of an area's gutters where larvae were found: High from 50%, Medium from 25%. "
          'The areas and their data are simulated.',
          style: note,
        ),
      ]),
    );
  }
}

class _AreaRow extends StatelessWidget {
  final Map<String, dynamic> area;
  const _AreaRow(this.area);

  @override
  Widget build(BuildContext context) {
    final color = switch (area['risk']) { 'High' => critical, 'Medium' => warning, _ => good };
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(children: [
        SizedBox(width: 64, child: Text('${area['area']}')),
        Expanded(
          child: LinearProgressIndicator(
            value: (area['with_larvae'] as num) / (area['gutters'] as num),
            minHeight: 10,
            borderRadius: BorderRadius.circular(4),
            color: color,
            backgroundColor: gridLine,
          ),
        ),
        const SizedBox(width: 12),
        SizedBox(width: 64, child: Text('${area['risk']}', style: const TextStyle(fontWeight: FontWeight.w600))),
      ]),
    );
  }
}
