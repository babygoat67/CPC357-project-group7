import 'package:material_ui/material_ui.dart';

const page = Color(0xFFF9F9F9);
const ink = Color(0xFF191919);
const softInk = Color(0xFF666666);
const gridLine = Color(0xFFE7E7E7);
const axisLine = Color(0xFFC2C2C2);

const blue = Color(0xFF257DE0);

const good = Color(0xFF0AAC23);
const warning = Color(0xFFFBB315);
const critical = Color(0xFFDC3C3D);

const note = TextStyle(fontSize: 13, fontWeight: FontWeight.w400, color: softInk);

String two(int n) => n.toString().padLeft(2, '0');

String clock(DateTime time) {
  final t = time.toLocal();
  return '${two(t.hour)}:${two(t.minute)}:${two(t.second)}';
}

String duration(num seconds) {
  if (seconds < 90) return '${seconds.round()} s';
  if (seconds < 5400) return '${(seconds / 60).round()} min';
  if (seconds < 172800) return '${(seconds / 3600).toStringAsFixed(1)} h';
  return '${(seconds / 86400).toStringAsFixed(1)} days';
}

String days(double value) => value < 1 ? 'less than a day' : 'about ${value.round()} day${value.round() == 1 ? '' : 's'}';

class Panel extends StatelessWidget {
  final String title;
  final String? subtitle;
  final Widget child;
  const Panel({super.key, required this.title, this.subtitle, required this.child});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        border: Border.all(color: gridLine),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text.rich(TextSpan(
            text: title,
            style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: ink),
            children: [if (subtitle != null) TextSpan(text: '  $subtitle', style: note)],
          )),
          const SizedBox(height: 12),
          child,
        ],
      ),
    );
  }
}

class DataGrid extends StatelessWidget {
  final List<String> head;
  final List<List<String>> rows;
  const DataGrid(this.head, this.rows, {super.key});

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, box) => SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: ConstrainedBox(
          constraints: BoxConstraints(minWidth: box.maxWidth),
          child: DataTable(
            headingRowHeight: 36,
            dataRowMinHeight: 34,
            dataRowMaxHeight: 34,
            horizontalMargin: 8,
            columnSpacing: 24,
            headingTextStyle: note,
            columns: [
              for (final (i, name) in head.indexed) DataColumn(label: Text(name), numeric: i > 0),
            ],
            rows: [
              for (final row in rows) DataRow(cells: [for (final cell in row) DataCell(Text(cell))]),
            ],
          ),
        ),
      ),
    );
  }
}
