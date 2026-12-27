import 'package:material_ui/material_ui.dart';
import 'dashboard.dart';
import 'style.dart';

void main() => runApp(const MainApp());

class MainApp extends StatelessWidget {
  const MainApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Aedes Gutter Monitor',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: blue, surface: page),
        scaffoldBackgroundColor: page,
      ),
      home: const Dashboard(),
    );
  }
}
