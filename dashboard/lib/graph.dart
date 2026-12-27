import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';
import 'style.dart';

class Series {
  final String name;
  final Color color;
  final List<double?> values;
  const Series(this.name, this.color, this.values);
}

class Graph extends StatelessWidget {
  final List<String> labels;
  final List<Series> series;
  final double min, max;
  final String unit;
  const Graph({
    super.key,
    required this.labels,
    required this.series,
    required this.min,
    required this.max,
    this.unit = '',
  });

  @override
  Widget build(BuildContext context) {
    if (labels.isEmpty) {
      return const SizedBox(height: 190, child: Center(child: Text('No readings yet', style: note)));
    }
    final step = (max - min) / 4;
    return Column(children: [
      SizedBox(
        height: 190,
        child: LineChart(
          LineChartData(
            minX: 0,
            maxX: labels.length > 1 ? labels.length - 1 : 1,
            minY: min,
            maxY: max,
            clipData: const FlClipData.all(),
            borderData: FlBorderData(show: false),
            gridData: FlGridData(
              drawVerticalLine: false,
              horizontalInterval: step,
              getDrawingHorizontalLine: (_) => const FlLine(color: gridLine, strokeWidth: 1),
            ),
            titlesData: FlTitlesData(
              topTitles: const AxisTitles(),
              rightTitles: const AxisTitles(),
              bottomTitles: const AxisTitles(),
              leftTitles: AxisTitles(
                sideTitles: SideTitles(
                  showTitles: true,
                  reservedSize: 40,
                  interval: step,
                  getTitlesWidget: (value, meta) => SideTitleWidget(
                    meta: meta,
                    child: Text(value.toStringAsFixed(step % 1 == 0 ? 0 : 1),
                        style: const TextStyle(fontSize: 12, color: softInk)),
                  ),
                ),
              ),
            ),
            lineTouchData: LineTouchData(
              touchTooltipData: LineTouchTooltipData(
                getTooltipColor: (_) => ink,
                fitInsideHorizontally: true,
                fitInsideVertically: true,
                getTooltipItems: (spots) => [
                  for (final (i, spot) in spots.indexed)
                    LineTooltipItem(
                      '${i == 0 ? '${labels[spot.x.toInt()]}\n' : ''}'
                      '${series.length > 1 ? '${series[spot.barIndex].name}: ' : ''}'
                      '${spot.y.toStringAsFixed(spot.y % 1 == 0 ? 0 : 1)}$unit',
                      const TextStyle(color: Colors.white, fontSize: 13),
                    ),
                ],
              ),
            ),
            lineBarsData: [
              for (final s in series)
                LineChartBarData(
                  spots: [
                    for (final (i, value) in s.values.indexed)
                      value == null ? FlSpot.nullSpot : FlSpot(i.toDouble(), value),
                  ],
                  color: s.color,
                  barWidth: 2,
                  dotData: FlDotData(show: labels.length == 1),
                ),
            ],
          ),
          duration: Duration.zero,
        ),
      ),
      Padding(
        padding: const EdgeInsets.only(left: 40, top: 4),
        child: Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Text(labels.first, style: note),
          if (labels.length > 1) Text(labels.last, style: note),
        ]),
      ),
    ]);
  }
}
