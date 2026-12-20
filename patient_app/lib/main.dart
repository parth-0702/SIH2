import 'dart:math';
import 'dart:async';
import 'dart:convert';
import 'package:app_links/app_links.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter/services.dart';
import 'api.dart';
import 'pose_session.dart';
import 'health_steps.dart';
import 'clinical_text.dart';
import 'patient_language.dart';
import 'plan_sources.dart';
import 'patient_widgets.dart';
import 'exercise_guide.dart';
import 'exercise_video_link.dart';
import 'reminder_page.dart';
import 'reminder_service.dart';
import 'config_repository.dart';
import 'config_reminders.dart';
import 'netra_brand.dart';
import 'trend_card.dart';
import 'walkthrough_player.dart';
import 'package:health/health.dart';
import 'package:url_launcher/url_launcher.dart';

void main() => runApp(NetraPatientApp(api: PatientApi()));
const blue = Color(0xff43b77a);
const navy = Color(0xff173f38);
const pageBackground = Color(0xfff5f8f6);
const mintSurface = Color(0xffe9f7ef);
const softBorder = Color(0xffdce9e2);

Future<void> _saveDisplayPreference(
  BuildContext context,
  Future<void> Function() save,
) async {
  try {
    await save();
  } catch (error) {
    if (context.mounted) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text('$error')));
    }
  }
}

class NetraPatientApp extends StatefulWidget {
  const NetraPatientApp({super.key, required this.api});
  final PatientApi api;
  @override
  State<NetraPatientApp> createState() => _NetraPatientAppState();
}

class _NetraPatientAppState extends State<NetraPatientApp> {
  late final ConfigRepository configRepo;
  @override
  void initState() {
    super.initState();
    configRepo = ConfigRepository(
      widget.api,
      onVersionChanged: rescheduleConfigReminders,
    );
    widget.api.onCasesRefreshed = configRepo.refresh;
    configRepo.loadCached();
  }

  @override
  void dispose() {
    widget.api.onCasesRefreshed = null;
    configRepo.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: configRepo,
    builder: (context, _) => MaterialApp(
      title: 'Netra-Screen',
      debugShowCheckedModeBanner: false,
      locale: Locale(configRepo.language),
      supportedLocales: const [
        Locale('en'),
        Locale('hi'),
        Locale('gu'),
        Locale('te'),
      ],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: blue,
          brightness: Brightness.light,
        ),
        scaffoldBackgroundColor: pageBackground,
        appBarTheme: const AppBarTheme(
          backgroundColor: Colors.white,
          surfaceTintColor: Colors.transparent,
          elevation: 0,
          scrolledUnderElevation: 0,
        ),
        navigationBarTheme: NavigationBarThemeData(
          backgroundColor: Colors.white,
          indicatorColor: const Color(0xffdff4e8),
          height: 72,
          labelTextStyle: WidgetStateProperty.resolveWith(
            (states) => TextStyle(
              color: states.contains(WidgetState.selected)
                  ? navy
                  : const Color(0xff65736e),
              fontSize: 12,
              fontWeight: states.contains(WidgetState.selected)
                  ? FontWeight.w700
                  : FontWeight.w500,
            ),
          ),
        ),
        cardTheme: CardThemeData(
          color: Colors.white,
          elevation: 0,
          margin: EdgeInsets.zero,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(18),
            side: const BorderSide(color: softBorder),
          ),
        ),
        chipTheme: ChipThemeData(
          backgroundColor: Colors.white,
          selectedColor: mintSurface,
          side: const BorderSide(color: softBorder),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
          labelStyle: const TextStyle(fontWeight: FontWeight.w600, color: navy),
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(14),
            borderSide: const BorderSide(color: softBorder),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(14),
            borderSide: const BorderSide(color: softBorder),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(14),
            borderSide: const BorderSide(color: blue, width: 1.6),
          ),
          contentPadding: const EdgeInsets.symmetric(
            horizontal: 16,
            vertical: 16,
          ),
        ),
        elevatedButtonTheme: ElevatedButtonThemeData(
          style: ElevatedButton.styleFrom(
            backgroundColor: blue,
            foregroundColor: Colors.white,
            minimumSize: const Size.fromHeight(54),
            elevation: 0,
            textStyle: const TextStyle(
              fontSize: 16,
              fontWeight: FontWeight.w700,
            ),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14),
            ),
          ),
        ),
        outlinedButtonTheme: OutlinedButtonThemeData(
          style: OutlinedButton.styleFrom(
            foregroundColor: navy,
            minimumSize: const Size.fromHeight(50),
            side: const BorderSide(color: softBorder),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14),
            ),
          ),
        ),
      ),
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(
          context,
        ).copyWith(textScaler: TextScaler.linear(configRepo.textScale)),
        child: child!,
      ),
      home: Gate(api: widget.api, configRepo: configRepo),
    ),
  );
}

class Gate extends StatefulWidget {
  const Gate({super.key, required this.api, required this.configRepo});
  final PatientApi api;
  final ConfigRepository configRepo;
  @override
  State<Gate> createState() => _GateState();
}

class _GateState extends State<Gate> {
  bool? signedIn;
  String? activationToken, resetToken, claimToken;
  StreamSubscription<Uri>? links;
  @override
  void initState() {
    super.initState();
    widget.api.onSessionExpired = () {
      if (mounted) {
        Navigator.of(context).popUntil((route) => route.isFirst);
        ScaffoldMessenger.of(context).clearSnackBars();
        unawaited(clearPatientReminders(widget.api));
        widget.configRepo.reset();
        setState(() => signedIn = false);
      }
    };
    links = AppLinks().uriLinkStream.listen((uri) async {
      if (uri.scheme != 'netrascreen' || uri.host != 'patient') {
        return;
      }
      final raw = uri.queryParameters['token'];
      if (raw == null || raw.isEmpty) {
        return;
      }
      if (uri.path == '/activation' || uri.path == '/reset') {
        if (!mounted) return;
        if (signedIn != false && await widget.api.token != null) {
          if (!mounted) return;
          final proceed = await showDialog<bool>(
            context: context,
            builder: (dialog) => AlertDialog(
              title: const Text('Open account link?'),
              content: const Text(
                'Continuing signs you out and clears reminders on this device.',
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialog, false),
                  child: const Text('Cancel'),
                ),
                FilledButton(
                  onPressed: () => Navigator.pop(dialog, true),
                  child: const Text('Continue'),
                ),
              ],
            ),
          );
          if (proceed != true) return;
        }
        if (!mounted) return;
        Navigator.of(context).popUntil((route) => route.isFirst);
        widget.configRepo.reset();
        setState(() {
          activationToken = uri.path == '/activation' ? raw : null;
          resetToken = uri.path == '/reset' ? raw : null;
          claimToken = null;
          signedIn = false;
        });
        await widget.api.signOut();
        await clearPatientReminders(widget.api);
      } else if (uri.path == '/claim') {
        if (signedIn == true) {
          try {
            await widget.api.claim(raw);
            if (mounted) {
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(
                  content: Text(
                    'Screening linked to your account. Refresh Eye health.',
                  ),
                ),
              );
            }
          } catch (e) {
            if (mounted) {
              ScaffoldMessenger.of(
                context,
              ).showSnackBar(SnackBar(content: Text('$e')));
            }
          }
        } else {
          setState(() => claimToken = raw);
        }
      }
    });
    widget.api.loadConnection().then((_) => widget.api.token).then((x) {
      if (mounted && signedIn == null) {
        setState(() => signedIn = x != null);
      }
    });
  }

  @override
  void dispose() {
    links?.cancel();
    widget.api.onSessionExpired = null;
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => signedIn == null
      ? const Scaffold(
          body: Center(child: NetraLoader(label: 'Opening Netra-Screen…')),
        )
      : signedIn!
      ? PatientShell(
          api: widget.api,
          configRepo: widget.configRepo,
          onSignOut: () {
            widget.configRepo.reset();
            setState(() {
              signedIn = false;
              activationToken = null;
              resetToken = null;
            });
          },
        )
      : AuthScreen(
          api: widget.api,
          configRepo: widget.configRepo,
          initialToken: activationToken,
          resetToken: resetToken,
          onSignIn: () {
            final pendingClaim = claimToken;
            if (mounted) {
              setState(() {
                signedIn = true;
                activationToken = null;
                resetToken = null;
              });
            }
            // Display preferences are optional and can take longer than login
            // when the service wakes. Never hold the signed-in screen for them.
            unawaited(
              widget.configRepo
                  .savePreferences(language: widget.configRepo.language)
                  .catchError((_) {}),
            );
            if (pendingClaim != null) {
              unawaited(
                widget.api
                    .claim(pendingClaim)
                    .then((_) async {
                      claimToken = null;
                      await widget.api.cases();
                    })
                    .catchError((_) {
                      // Keep the invitation for another attempt or a fresh link.
                    }),
              );
            }
          },
        );
}

class AuthScreen extends StatefulWidget {
  const AuthScreen({
    super.key,
    required this.api,
    required this.configRepo,
    required this.onSignIn,
    this.initialToken,
    this.resetToken,
  });
  final PatientApi api;
  final ConfigRepository configRepo;
  final VoidCallback onSignIn;
  final String? initialToken, resetToken;
  @override
  State<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends State<AuthScreen> {
  final email = TextEditingController(),
      password = TextEditingController(),
      linkToken = TextEditingController();
  String mode = 'login';
  String? message;
  bool busy = false;
  @override
  void initState() {
    super.initState();
    if (widget.initialToken != null) {
      mode = 'activate';
      linkToken.text = widget.initialToken!;
    }
    if (widget.resetToken != null) {
      mode = 'reset';
      linkToken.text = widget.resetToken!;
    }
  }

  @override
  void didUpdateWidget(covariant AuthScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.initialToken != null &&
        widget.initialToken != oldWidget.initialToken) {
      mode = 'activate';
      linkToken.text = widget.initialToken!;
    }
    if (widget.resetToken != null &&
        widget.resetToken != oldWidget.resetToken) {
      mode = 'reset';
      linkToken.text = widget.resetToken!;
    }
  }

  @override
  void dispose() {
    email.dispose();
    password.dispose();
    linkToken.dispose();
    super.dispose();
  }

  Future<void> submit() async {
    setState(() {
      busy = true;
      message = null;
    });
    try {
      if (mode == 'login') {
        await widget.api.login(email.text.trim(), password.text);
        if (mounted) widget.onSignIn();
      } else if (mode == 'activate') {
        await widget.api.activate(linkToken.text.trim(), password.text);
        if (!mounted) return;
        linkToken.clear();
        password.clear();
        setState(() {
          mode = 'login';
          message = widget.configRepo.tr('account_activated');
        });
      } else if (mode == 'reset') {
        await widget.api.resetPassword(linkToken.text.trim(), password.text);
        if (!mounted) return;
        linkToken.clear();
        password.clear();
        setState(() {
          mode = 'login';
          message = widget.configRepo.tr('password_changed');
        });
      } else {
        await widget.api.recovery(email.text.trim());
        if (!mounted) return;
        setState(() => message = widget.configRepo.tr('recovery_sent'));
      }
    } catch (e) {
      if (mounted) setState(() => message = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const FittedBox(
                  fit: BoxFit.scaleDown,
                  child: NetraBrand(symbolSize: 74, fontSize: 34),
                ),
                const SizedBox(height: 18),
                DropdownButtonFormField<String>(
                  key: ValueKey(widget.configRepo.language),
                  initialValue: widget.configRepo.language,
                  decoration: InputDecoration(
                    labelText: widget.configRepo.tr('language'),
                  ),
                  items: const [
                    DropdownMenuItem(value: 'en', child: Text('English')),
                    DropdownMenuItem(value: 'hi', child: Text('हिन्दी')),
                    DropdownMenuItem(value: 'gu', child: Text('ગુજરાતી')),
                    DropdownMenuItem(value: 'te', child: Text('తెలుగు')),
                  ],
                  onChanged: (value) {
                    if (value != null) widget.configRepo.chooseLanguage(value);
                  },
                ),
                const SizedBox(height: 8),
                Text(
                  widget.configRepo.tr('welcome'),
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 17, color: navy),
                ),
                const SizedBox(height: 28),
                CardBlock(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(
                        mode == 'login'
                            ? widget.configRepo.tr('sign_in')
                            : mode == 'activate'
                            ? widget.configRepo.tr('activate')
                            : mode == 'reset'
                            ? widget.configRepo.tr('reset_password')
                            : widget.configRepo.tr('recover'),
                        style: Theme.of(context).textTheme.headlineSmall
                            ?.copyWith(fontWeight: FontWeight.bold),
                      ),
                      const SizedBox(height: 16),
                      if (mode != 'activate' && mode != 'reset') ...[
                        TextField(
                          controller: email,
                          keyboardType: TextInputType.emailAddress,
                          decoration: InputDecoration(
                            labelText: widget.configRepo.tr('email'),
                          ),
                        ),
                        const SizedBox(height: 12),
                      ],
                      if (mode == 'activate' || mode == 'reset') ...[
                        TextField(
                          controller: linkToken,
                          decoration: InputDecoration(
                            labelText: widget.configRepo.tr(
                              mode == 'reset'
                                  ? 'reset_token'
                                  : 'activation_token',
                            ),
                          ),
                        ),
                        const SizedBox(height: 12),
                      ],
                      if (mode != 'recover') ...[
                        TextField(
                          controller: password,
                          obscureText: true,
                          decoration: InputDecoration(
                            labelText: widget.configRepo.tr(
                              mode == 'activate' || mode == 'reset'
                                  ? 'choose_password'
                                  : 'password',
                            ),
                          ),
                        ),
                        const SizedBox(height: 18),
                      ],
                      if (message != null) ...[
                        Text(
                          message!,
                          style: const TextStyle(color: navy, fontSize: 16),
                        ),
                        const SizedBox(height: 12),
                      ],
                      if (busy)
                        const NetraLoader(label: 'Signing in…', compact: true),
                      ElevatedButton(
                        onPressed: busy ? null : submit,
                        child: Text(
                          busy
                              ? widget.configRepo.tr('please_wait')
                              : mode == 'login'
                              ? widget.configRepo.tr('sign_in')
                              : mode == 'activate'
                              ? widget.configRepo.tr('activate')
                              : mode == 'reset'
                              ? widget.configRepo.tr('reset_password')
                              : widget.configRepo.tr('send_recovery'),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                if (PatientApi.localDemo)
                  LocalConnectionPanel(
                    api: widget.api,
                    onChanged: () {
                      widget.configRepo.reset();
                      setState(() => message = null);
                    },
                  ),
                TextButton(
                  onPressed: () => setState(() {
                    mode = mode == 'activate' || mode == 'reset'
                        ? 'login'
                        : 'activate';
                    message = null;
                  }),
                  child: Text(
                    widget.configRepo.tr(
                      mode == 'activate' || mode == 'reset'
                          ? 'back_to_sign_in'
                          : 'invitation',
                    ),
                  ),
                ),
                TextButton(
                  onPressed: () => setState(() {
                    mode = mode == 'recover' ? 'login' : 'recover';
                    message = null;
                  }),
                  child: Text(
                    widget.configRepo.tr(
                      mode == 'recover' ? 'back_to_sign_in' : 'forgot_password',
                    ),
                  ),
                ),
                Text(
                  widget.configRepo.tr('review_boundary'),
                  textAlign: TextAlign.center,
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}

Future<void> clearPatientReminders(PatientApi api) async {
  try {
    await ReminderService.instance.cancelAll();
  } catch (_) {
    // Notification settings may be unavailable on this device.
  }
  for (var id = 1; id <= 5; id++) {
    await api.storage.delete(key: 'reminder_$id');
  }
}

class PatientShell extends StatefulWidget {
  const PatientShell({
    super.key,
    required this.api,
    required this.configRepo,
    required this.onSignOut,
  });
  final PatientApi api;
  final ConfigRepository configRepo;
  final VoidCallback onSignOut;
  @override
  State<PatientShell> createState() => _PatientShellState();
}

class _PatientShellState extends State<PatientShell>
    with WidgetsBindingObserver {
  int tab = 0;
  final Set<String> visited = {'home'};
  final Map<String, int> pageRefresh = {};
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    widget.configRepo.loadCached().then((_) => widget.configRepo.refresh());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      widget.configRepo.requireFreshExerciseConfig();
      unawaited(widget.configRepo.refresh(force: true));
    }
  }

  @override
  Widget build(BuildContext context) {
    final repo = widget.configRepo;
    final tabs = repo.tabs;
    if (tab >= tabs.length) tab = 0;
    final pages = <String, Widget>{
      'home': HomePage(
        isVisible: tabs[tab] == 'home',
        api: widget.api,
        configRepo: repo,
        onNavigate: (key) => setState(() {
          visited.add(key);
          tab = tabs.indexOf(key);
        }),
      ),
      'eyes': EyePage(
        api: widget.api,
        configRepo: repo,
        isVisible: tabs[tab] == 'eyes',
      ),
      'records': RecordsPage(api: widget.api, configRepo: repo),
      'activity': ActivityPage(api: widget.api, configRepo: repo),
      'profile': ProfilePage(
        api: widget.api,
        configRepo: repo,
        onSignOut: widget.onSignOut,
      ),
    };
    final icons = <String, IconData>{
      'home': Icons.home_outlined,
      'eyes': Icons.remove_red_eye_outlined,
      'records': Icons.monitor_heart_outlined,
      'activity': Icons.directions_walk_outlined,
      'profile': Icons.person_outline,
    };
    return PopScope(
      canPop: tab == 0,
      onPopInvokedWithResult: (didPop, result) {
        if (!didPop && tab != 0) setState(() => tab = 0);
      },
      child: Scaffold(
        appBar: AppBar(
          titleSpacing: 18,
          actions: [
            IconButton(
              tooltip: 'Refresh current page',
              icon: const Icon(Icons.refresh),
              onPressed: () {
                widget.api.invalidateReads();
                unawaited(repo.refresh(force: true));
                setState(
                  () => pageRefresh[tabs[tab]] =
                      (pageRefresh[tabs[tab]] ?? 0) + 1,
                );
              },
            ),
          ],
          title: const FittedBox(
            fit: BoxFit.scaleDown,
            child: NetraBrand(
              symbolSize: 29,
              fontSize: 21,
              alignment: MainAxisAlignment.start,
            ),
          ),
          bottom: const PreferredSize(
            preferredSize: Size.fromHeight(1),
            child: Divider(height: 1, color: softBorder),
          ),
        ),
        body: Column(
          children: [
            if (repo.updatedNotice)
              Semantics(
                label: repo.tr('plan_updated'),
                child: MaterialBanner(
                  content: Text(repo.tr('plan_updated')),
                  actions: [
                    TextButton(
                      onPressed: repo.dismissNotice,
                      child: Text(repo.tr('dismiss')),
                    ),
                  ],
                ),
              ),
            Expanded(
              child: IndexedStack(
                index: tab,
                children: [
                  for (final key in tabs)
                    visited.contains(key) || tabs.indexOf(key) == tab
                        ? KeyedSubtree(
                            key: ValueKey('$key:${pageRefresh[key] ?? 0}'),
                            child: pages[key]!,
                          )
                        : const SizedBox.shrink(),
                ],
              ),
            ),
          ],
        ),
        bottomNavigationBar: NavigationBar(
          selectedIndex: tab,
          onDestinationSelected: (x) {
            if (tabs[x] == 'activity') {
              repo.requireFreshExerciseConfig();
              unawaited(repo.refresh(force: true));
              widget.api.invalidateReads();
              pageRefresh['activity'] = (pageRefresh['activity'] ?? 0) + 1;
            }
            setState(() {
              visited.add(tabs[x]);
              tab = x;
            });
          },
          destinations: [
            for (final key in tabs)
              NavigationDestination(
                icon: Icon(icons[key], semanticLabel: repo.tr(key)),
                label: repo.tr(key),
              ),
          ],
        ),
      ),
    );
  }
}

class CardBlock extends StatelessWidget {
  const CardBlock({super.key, required this.child, this.tint = Colors.white});
  final Widget child;
  final Color tint;
  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    padding: const EdgeInsets.all(18),
    decoration: BoxDecoration(
      color: tint,
      borderRadius: BorderRadius.circular(18),
      border: Border.all(color: softBorder),
      boxShadow: const [
        BoxShadow(
          color: Color(0x0d173f38),
          blurRadius: 16,
          offset: Offset(0, 6),
        ),
      ],
    ),
    child: Material(type: MaterialType.transparency, child: child),
  );
}

class NextAppointmentCard extends StatelessWidget {
  const NextAppointmentCard({super.key, required this.appointment});

  final Object? appointment;

  @override
  Widget build(BuildContext context) {
    final data = appointment;
    if (data is! Map || data['date'] is! String) return const SizedBox.shrink();
    final date = DateTime.tryParse(data['date'] as String);
    if (date == null) return const SizedBox.shrink();
    final notes = data['notes'] is String ? data['notes'] as String : '';
    final (title, notesLabel) = switch (Localizations.localeOf(context).languageCode) {
      'hi' => ('अगली मुलाकात', 'मुलाकात के निर्देश'),
      'gu' => ('આગામી મુલાકાત', 'મુલાકાત માટેની સૂચનાઓ'),
      'te' => ('తదుపరి అపాయింట్‌మెంట్', 'అపాయింట్‌మెంట్ సూచనలు'),
      _ => ('Next appointment', 'Appointment notes'),
    };
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: CardBlock(
        tint: mintSurface,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              const Icon(Icons.event_available_outlined, color: blue),
              const SizedBox(width: 10),
              Expanded(child: Text(title, style: const TextStyle(
                color: navy, fontWeight: FontWeight.bold, fontSize: 18,
              ))),
            ]),
            const SizedBox(height: 6),
            Text(MaterialLocalizations.of(context).formatFullDate(date),
              style: const TextStyle(color: navy, fontWeight: FontWeight.w700, fontSize: 20)),
            if (notes.trim().isNotEmpty) ...[
              const SizedBox(height: 12),
              Text(notesLabel, style: const TextStyle(fontWeight: FontWeight.bold)),
              Text(notes),
            ],
          ],
        ),
      ),
    );
  }
}

class PageFrame extends StatelessWidget {
  const PageFrame({super.key, required this.children});
  final List<Widget> children;
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.fromLTRB(18, 20, 18, 24),
    children: [
      ...children.expand((x) => [x, const SizedBox(height: 14)]),
      const SizedBox(height: 70),
    ],
  );
}

class PageTitle extends StatelessWidget {
  const PageTitle(this.title, {super.key, this.subtitle});
  final String title;
  final String? subtitle;
  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(
        title,
        style: Theme.of(context).textTheme.headlineMedium?.copyWith(
          color: navy,
          fontWeight: FontWeight.w800,
          letterSpacing: -.5,
        ),
      ),
      if (subtitle != null) ...[
        const SizedBox(height: 5),
        Text(
          subtitle!,
          style: const TextStyle(
            color: Color(0xff687873),
            fontSize: 15,
            height: 1.4,
          ),
        ),
      ],
    ],
  );
}

bool _showPlanItem(MapEntry<String, dynamic> item) {
  if (item.key == 'config' || item.key == 'schema_version') return false;
  final value = item.value;
  return value != null &&
      '$value'.trim().isNotEmpty &&
      '$value' != '[]' &&
      '$value' != '{}';
}

String _planLabel(String key) {
  return patientPlanLabel(key);
}

String _planValue(dynamic value) {
  if (value is List) return value.map((item) => '$item').join(' • ');
  if (value is Map) {
    return value.entries
        .where((entry) => entry.key != 'schema_version')
        .map((entry) => '${_planLabel('${entry.key}')}: ${entry.value}')
        .join('\n');
  }
  return '$value';
}

class HomePage extends StatefulWidget {
  const HomePage({
    super.key,
    required this.api,
    required this.configRepo,
    required this.onNavigate,
    this.isVisible = true,
  });
  final PatientApi api;
  final ConfigRepository configRepo;
  final void Function(String) onNavigate;
  final bool isVisible;
  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> with WidgetsBindingObserver {
  late Future<List<Map<String, dynamic>>> future;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    future = widget.api.cases();
  }

  @override
  void didUpdateWidget(covariant HomePage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.isVisible && !oldWidget.isVisible) future = widget.api.refreshCases();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (widget.isVisible && state == AppLifecycleState.resumed) {
      setState(() => future = widget.api.refreshCases());
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => FutureBuilder(
    future: future,
    builder: (context, snapshot) {
      final rows = snapshot.data ?? [];
      return RefreshIndicator(
        onRefresh: () async {
          widget.api.invalidateReads();
          final next = widget.api.cases();
          next.ignore();
          setState(() {
            future = next;
          });
          await future;
        },
        child: PageFrame(
          children: [
            CardBlock(
              tint: mintSurface,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(13),
                    ),
                    child: const Icon(
                      Icons.favorite_outline,
                      color: blue,
                      size: 28,
                    ),
                  ),
                  const SizedBox(height: 14),
                  Text(
                    widget.configRepo.tr('home_title'),
                    style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                      color: navy,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    widget.configRepo.tr('home_subtitle'),
                    style: const TextStyle(fontSize: 16),
                  ),
                ],
              ),
            ),
            if (rows.isNotEmpty)
              NextAppointmentCard(appointment: rows.first['next_appointment']),
            NavigationMenuTable(
              repo: widget.configRepo,
              onNavigate: widget.onNavigate,
            ),
            if (snapshot.hasError)
              RetryPanel(
                title: 'Your care could not be loaded',
                error: snapshot.error,
                onRetry: () {
                  widget.api.invalidateReads();
                  final next = widget.api.cases();
                  next.ignore();
                  setState(() {
                    future = next;
                  });
                },
              )
            else if (!snapshot.hasData)
              const Center(
                child: NetraLoader(label: 'Loading your care…', compact: true),
              )
            else if (rows.isEmpty)
              CardBlock(child: Text(widget.configRepo.tr('no_review')))
            else
              CardBlock(
                tint: const Color(0xfffffdf6),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      widget.configRepo.tr('latest_decision'),
                      style: const TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Final grade: ${rows.first['doctor_grade']} • ${rows.first['status']}',
                      style: const TextStyle(fontSize: 20, color: navy),
                    ),
                    if (!widget.configRepo.simplified)
                      Text(
                        'AI screening grade: ${rows.first['ai_grade']} (screening only)',
                      ),
                    if (rows.first['care_plan'] != null)
                      Text(
                        'Plan version: ${rows.first['care_plan']['version']}',
                      ),
                  ],
                ),
              ),
            if (widget.configRepo.section('profile')['literacy_support'] ==
                    true &&
                !widget.configRepo.simplified)
              Semantics(
                label: 'Care at a glance',
                child: CardBlock(
                  child: Column(
                    children: [
                      const ListTile(
                        leading: Icon(
                          Icons.remove_red_eye_outlined,
                          color: blue,
                        ),
                        title: Text('Eye health'),
                        subtitle: Text('Read the doctor’s decision in Eyes'),
                      ),
                      if (widget.configRepo.enabled('glucose_logging'))
                        const ListTile(
                          leading: Icon(
                            Icons.monitor_heart_outlined,
                            color: blue,
                          ),
                          title: Text('Records'),
                          subtitle: Text('Your readings are your observations'),
                        ),
                    ],
                  ),
                ),
              ),
            CardBlock(child: Text(widget.configRepo.tr('urgent_notice'))),
            if (widget.configRepo.section('alerts')['banner_key']
                case final String bannerKey when bannerKey.isNotEmpty)
              Semantics(
                label: 'Care notice',
                child: CardBlock(
                  child: Text(
                    widget.configRepo.label(
                      bannerKey,
                      'Contact your care team for advice.',
                    ),
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      color:
                          widget.configRepo.section(
                                'alerts',
                              )['urgency_level'] ==
                              'urgent'
                          ? Colors.red.shade800
                          : navy,
                    ),
                  ),
                ),
              ),
            for (final key
                in (widget.configRepo.section('alerts')['warning_sign_keys']
                            as List? ??
                        [])
                    .whereType<String>())
              if (widget.configRepo.messages.containsKey(key))
                Semantics(
                  label: 'Warning sign',
                  child: CardBlock(
                    child: Row(
                      children: [
                        const Icon(Icons.warning_amber_outlined),
                        const SizedBox(width: 10),
                        Expanded(child: Text(widget.configRepo.messages[key]!)),
                      ],
                    ),
                  ),
                ),
            for (final key
                in (widget.configRepo.section('content')['message_keys']
                            as List? ??
                        [])
                    .whereType<String>())
              if (widget.configRepo.messages.containsKey(key))
                Semantics(
                  label: 'Care information',
                  child: CardBlock(
                    child: Text(widget.configRepo.messages[key]!),
                  ),
                ),
            if (widget.configRepo.glucoseCount > 0)
              CardBlock(
                child: Text(
                  'Your doctor’s blood sugar checking schedule: ${widget.configRepo.glucoseCount} times per day',
                ),
              ),
            if (widget.configRepo.enabled('reminders'))
              OutlinedButton.icon(
                onPressed: () => Navigator.push(
                  context,
                  MaterialPageRoute(
                    builder: (_) => ReminderPage(
                      api: widget.api,
                      configRepo: widget.configRepo,
                    ),
                  ),
                ),
                icon: const Icon(Icons.notifications_outlined),
                label: Text(widget.configRepo.tr('manage_reminders')),
              ),
            if (!widget.configRepo.simplified) ProgressCard(api: widget.api),
            if (widget.configRepo.enabled('assistant') &&
                !widget.configRepo.simplified)
              AssistantCard(api: widget.api),
          ],
        ),
      );
    },
  );
}

class EyePage extends StatefulWidget {
  const EyePage({
    super.key,
    required this.api,
    this.configRepo,
    this.isVisible = true,
  });
  final PatientApi api;
  final ConfigRepository? configRepo;
  final bool isVisible;
  @override
  State<EyePage> createState() => _EyePageState();
}

class _EyePageState extends State<EyePage> with WidgetsBindingObserver {
  late Future<List<Map<String, dynamic>>> future;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    future = widget.api.refreshCases();
  }

  @override
  void didUpdateWidget(EyePage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.isVisible && !oldWidget.isVisible) {
      future = widget.api.refreshCases();
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (widget.isVisible && state == AppLifecycleState.resumed) {
      refreshCases();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  void refreshCases() {
    setState(() {
      future = widget.api.refreshCases();
    });
  }

  Widget walkthroughButtons(BuildContext context, Map<String, dynamic> row) {
    final listedEyes = row['walkthrough_eyes'];
    final eyes = listedEyes is List
        ? listedEyes.whereType<String>().where((eye) => eye == 'right' || eye == 'left').toSet()
        : <String>{};
    final choices = eyes.isEmpty ? <String?>[null] : eyes.toList();
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final eye in choices)
            FilledButton.icon(
              icon: const Icon(Icons.play_circle_outline),
              label: Text(eye == null
                  ? uiWord(context, 'watch_explanation')
                  : '${uiWord(context, 'watch_explanation')} · ${uiWord(context, eye == 'right' ? 'right_eye' : 'left_eye')}'),
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => PatientWalkthroughPage(
                    api: widget.api,
                    caseId: row['id'] as String,
                    initialEye: eye,
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => FutureBuilder(
    future: future,
    builder: (context, snapshot) {
      if (snapshot.hasError) {
        return PageFrame(
          children: [
            PageTitle(uiWord(context, 'eyes')),
            RetryPanel(
              title: uiWord(context, 'eye_load_failed'),
              error: snapshot.error,
              onRetry: refreshCases,
            ),
          ],
        );
      }
      if (!snapshot.hasData) {
        return PageFrame(
          children: [
            PageTitle(uiWord(context, 'eyes')),
            CardBlock(
              tint: mintSurface,
              child: NetraLoader(
                label: uiWord(context, 'eye_loading'),
                compact: true,
              ),
            ),
          ],
        );
      }
      return PageFrame(
        children: [
          PageTitle(uiWord(context, 'eyes')),
          if (snapshot.data!.isEmpty)
            CardBlock(child: Text(uiWord(context, 'eye_waiting'))),
          for (final row in snapshot.data!)
            CardBlock(
              key: ValueKey(row['id']),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    row['status'] == 'Referred'
                        ? uiWord(context, 'eye_referred')
                        : uiWord(context, 'eye_reviewed'),
                    style: const TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.w700,
                      color: navy,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    [
                      if (DateTime.tryParse('${row['submitted_at']}')
                          case final date?)
                        MaterialLocalizations.of(
                          context,
                        ).formatMediumDate(date.toLocal()),
                      if (row['doctor_grade'] != null)
                        "${uiWord(context, 'eye_doctor_grade')} ${row['doctor_grade']}",
                    ].join(' · '),
                  ),
                  NextAppointmentCard(appointment: row['next_appointment']),
                  if (row['has_walkthrough'] == true &&
                      const {'Reviewed', 'Referred'}.contains(row['status']))
                    walkthroughButtons(context, row),
                  const SizedBox(height: 8),
                  if (row['doctor_name'] != null ||
                      row['ai_grade'] != null &&
                          widget.configRepo?.simplified != true ||
                      '${row['doctor_note'] ?? ''}'.isNotEmpty ||
                      '${row['referral_note'] ?? ''}'.isNotEmpty)
                    _EyeSection(
                      key: PageStorageKey('${row['id']}-review'),
                      icon: Icons.notes_outlined,
                      title: uiWord(context, 'eye_review_details'),
                      children: [
                        if ('${row['referral_note'] ?? ''}'.isNotEmpty)
                          Text("Referral: ${row['referral_note']}"),
                        if ('${row['doctor_note'] ?? ''}'.isNotEmpty)
                          Text("Doctor notes: ${row['doctor_note']}"),
                        if (row['doctor_name'] != null)
                          Text("Reviewed by: ${row['doctor_name']}"),
                        if (row['ai_grade'] != null &&
                            widget.configRepo?.simplified != true)
                          Text(
                            "Computer check: grade ${row['ai_grade']} (not a diagnosis)",
                          ),
                      ],
                    ),
                  if (row['care_plan']
                      case final Map<String, dynamic> versioned)
                    _EyeSection(
                      key: PageStorageKey('${row['id']}-care'),
                      icon: Icons.assignment_outlined,
                      title: uiWord(context, 'doctor_plan'),
                      children: [
                        if ((row['plan_changes'] as List? ?? []).isNotEmpty)
                          Text(
                            'Updated since the previous plan: ${(row['plan_changes'] as List).join(', ')}',
                            style: const TextStyle(
                              color: navy,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        for (final item in orderedPlanItems(
                          versioned['plan'] as Map<String, dynamic>,
                        ))
                          if (_showPlanItem(item) &&
                              !(item.key == 'follow_up_date' && row['next_appointment'] != null))
                            Padding(
                              padding: const EdgeInsets.only(top: 10),
                              child: Ink(
                                width: double.infinity,
                                padding: const EdgeInsets.all(13),
                                decoration: BoxDecoration(
                                  color: pageBackground,
                                  borderRadius: BorderRadius.circular(13),
                                  border: Border.all(color: softBorder),
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      _planLabel(item.key),
                                      style: const TextStyle(
                                        color: blue,
                                        fontSize: 12,
                                        fontWeight: FontWeight.w800,
                                        letterSpacing: .4,
                                      ),
                                    ),
                                    const SizedBox(height: 4),
                                    if (item.key == 'nutrition_guidance')
                                      DoctorPlanTable(
                                        guidance: patientPlanText(
                                          item.key,
                                          item.value,
                                        ),
                                      )
                                    else
                                      Text(
                                        patientPlanText(item.key, item.value),
                                        style: const TextStyle(height: 1.4),
                                      ),

                                    if (patientPlanText(item.key, item.value) !=
                                        _planValue(item.value))
                                      ExpansionTile(
                                        tilePadding: EdgeInsets.zero,
                                        title: const Text(
                                          'Original doctor wording',
                                          style: TextStyle(fontSize: 13),
                                        ),
                                        children: [
                                          Align(
                                            alignment: Alignment.centerLeft,
                                            child: Text(_planValue(item.value)),
                                          ),
                                        ],
                                      ),
                                  ],
                                ),
                              ),
                            ),
                        PlanSources(plan: versioned),
                      ],
                    ),
                  _EyeSection(
                    key: PageStorageKey('${row['id']}-photos'),
                    icon: Icons.remove_red_eye_outlined,
                    title: uiWord(context, 'eye_retinal_photos'),
                    children: [
                      for (final side in _reviewedEyes(row['eye_grades'])) ...[
                        if (side != null)
                          Text(
                            '${side == 'right' ? 'Right' : 'Left'} eye · '
                            'Doctor grade ${row['eye_grades'][side]}',
                          ),
                        _RetinaImage(
                          key: ValueKey('${row['id']}-$side'),
                          api: widget.api,
                          caseId: row['id'] as String,
                          side: side,
                        ),
                      ],
                    ],
                  ),
                ],
              ),
            ),
        ],
      );
    },
  );
}

class _EyeSection extends StatelessWidget {
  const _EyeSection({
    super.key,
    required this.icon,
    required this.title,
    required this.children,
  });

  final IconData icon;
  final String title;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => ExpansionTile(
    key: key,
    tilePadding: EdgeInsets.zero,
    leading: Icon(icon),
    title: Text(title),
    expandedCrossAxisAlignment: CrossAxisAlignment.start,
    childrenPadding: const EdgeInsets.only(bottom: 12),
    children: [
      for (final child in children)
        Padding(padding: const EdgeInsets.only(top: 4), child: child),
    ],
  );
}

List<String?> _reviewedEyes(Object? grades) {
  final sides = [
    if (grades is Map)
      for (final side in ['right', 'left'])
        if (grades[side] != null) side,
  ];
  return sides.isEmpty ? [null] : sides;
}

class _RetinaImage extends StatelessWidget {
  const _RetinaImage({
    super.key,
    required this.api,
    required this.caseId,
    required this.side,
  });
  final PatientApi api;
  final String caseId;
  final String? side;

  @override
  Widget build(BuildContext context) => PatientLoad(
    load: () =>
        side == null ? api.retinaImage(caseId) : api.eyeImage(caseId, side),
    builder: (context, snapshot, retry) {
      if (snapshot.hasData) {
        return ClipRRect(
          borderRadius: BorderRadius.circular(16),
          child: Image.memory(
            snapshot.data!,
            fit: BoxFit.contain,
            cacheWidth: 900,
          ),
        );
      }
      if (snapshot.hasError) {
        return RetryPanel(
          title: 'Retina image unavailable',
          error: snapshot.error,
          onRetry: retry,
        );
      }
      return const Center(
        child: NetraLoader(label: 'Loading retina image…', compact: true),
      );
    },
  );
}

class RecordsPage extends StatefulWidget {
  const RecordsPage({super.key, required this.api, required this.configRepo});
  final PatientApi api;
  final ConfigRepository configRepo;
  @override
  State<RecordsPage> createState() => _RecordsPageState();
}

class _RecordsPageState extends State<RecordsPage> {
  String kind = 'glucose';
  int refresh = 0;
  String? importMessage;
  bool importing = false;
  Future<void> edit(Map<String, dynamic> row) async {
    final changed = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (_) => EntryForm(api: widget.api, kind: kind, existing: row),
    );
    if (changed == true) setState(() => refresh++);
  }

  Future<void> delete(Map<String, dynamic> row) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Delete this observation?'),
        content: const Text('This removes your entry from the patient record.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Keep'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      await widget.api.deleteEntry(kind, '${row['id']}');
      if (mounted) setState(() => refresh++);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$e')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final kinds = <String, String>{
      'glucose': 'glucose_logging',
      'hba1c': 'hba1c_logging',
      'meal': 'meal_logging',
      'steps': 'steps',
    };
    final visible = kinds.keys
        .where((key) => widget.configRepo.enabled(kinds[key]!))
        .toList();
    if (visible.isNotEmpty && !visible.contains(kind)) kind = visible.first;
    return PageFrame(
      children: [
        PageTitle(
          widget.configRepo.tr('my_records'),
          subtitle: widget.configRepo.tr('records_notice'),
        ),
        if (visible.isEmpty)
          CardBlock(child: Text(widget.configRepo.tr('no_forms'))),
        Wrap(
          spacing: 8,
          children: [
            for (final value in visible)
              ChoiceChip(
                label: Text(widget.configRepo.tr(value)),
                selected: kind == value,
                onSelected: (_) => setState(() => kind = value),
              ),
          ],
        ),
        if (visible.isNotEmpty)
          ElevatedButton.icon(
            onPressed: () async {
              final added = await showModalBottomSheet<bool>(
                context: context,
                isScrollControlled: true,
                builder: (_) => EntryForm(api: widget.api, kind: kind),
              );
              if (added == true) setState(() => refresh++);
            },
            icon: const Icon(Icons.add),
            label: Text(
              '${widget.configRepo.tr('add')} ${widget.configRepo.tr(kind)}',
            ),
          ),
        if (visible.contains('steps') && kind == 'steps') ...[
          HealthConnectCard(
            importing: importing,
            explanation: widget.configRepo.tr('steps_explanation'),
            lastSync: widget.api.patientId.then(
              (id) =>
                  widget.api.storage.read(key: 'health_connect_last_sync_$id'),
            ),
            neverSynced: widget.configRepo.tr('never_synced'),
            lastSyncLabel: widget.configRepo.tr('last_sync'),
            onImport: () async {
              setState(() {
                importing = true;
                importMessage = null;
              });
              try {
                final result = await HealthSteps(widget.api).importToday();
                if (!mounted) return;
                setState(() {
                  importMessage = result.synced
                      ? '${result.count} steps imported from Health Connect today.'
                      : '${result.count} steps saved on this phone. Sync when online.';
                  refresh++;
                });
              } catch (e) {
                if (mounted) setState(() => importMessage = '$e');
              } finally {
                if (mounted) setState(() => importing = false);
              }
            },
            importLabel: importing
                ? widget.configRepo.tr('importing')
                : widget.configRepo.tr('import_steps'),
          ),
          if (importMessage != null)
            CardBlock(
              child: Text(
                importMessage!,
                key: const Key('health-connect-status'),
              ),
            ),
        ],
        PendingCard(
          api: widget.api,
          refresh: refresh,
          onChanged: () => setState(() => refresh++),
        ),
        if (visible.isNotEmpty)
          PatientLoad<List<Map<String, dynamic>>>(
            key: ValueKey('$kind:$refresh'),
            load: () => widget.api.entries(kind),
            builder: (context, snapshot, reload) {
              if (snapshot.hasError) {
                return RetryPanel(
                  title: 'Records could not be loaded',
                  error: snapshot.error,
                  onRetry: () {
                    widget.api.invalidateReads();
                    reload();
                  },
                );
              }
              if (!snapshot.hasData) {
                return Center(
                  child: NetraLoader(
                    label: widget.configRepo.tr('loading_records'),
                    compact: true,
                  ),
                );
              }
              if (snapshot.data!.isEmpty) {
                return CardBlock(
                  child: Text(widget.configRepo.tr('no_entries')),
                );
              }
              return Column(
                children: [
                  if (kind == 'glucose' || kind == 'hba1c' || kind == 'steps')
                    TrendCard(kind: kind, rows: snapshot.data!),
                  for (final row in snapshot.data!)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: CardBlock(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              row['recorded_at']
                                  .toString()
                                  .replaceFirst('T', ' ')
                                  .substring(
                                    0,
                                    min(
                                      16,
                                      row['recorded_at'].toString().length,
                                    ),
                                  ),
                              style: const TextStyle(
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                            Text(
                              kind == 'steps'
                                  ? '${row['count']} steps • ${row['source']}'
                                  : kind == 'meal'
                                  ? '${row['items']}'
                                  : '${row['value']} ${row['unit']} ${row['context'] ?? ''}',
                              style: const TextStyle(fontSize: 18),
                            ),
                            if (kind == 'steps' && row['sync_at'] != null)
                              Text('Synced: ${row['sync_at']}'),
                            if (kind == 'glucose' &&
                                row['value'] is num &&
                                glucoseSafety(
                                      (row['value'] as num).toDouble(),
                                      '${row['unit']}',
                                    ) !=
                                    null)
                              Text(
                                glucoseSafety(
                                  (row['value'] as num).toDouble(),
                                  '${row['unit']}',
                                )!,
                                style: const TextStyle(
                                  color: Color(0xffa52525),
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                            if (row['source'] != 'health_connect')
                              Row(
                                children: [
                                  TextButton.icon(
                                    onPressed: () => edit(row),
                                    icon: const Icon(Icons.edit_outlined),
                                    label: Text(
                                      widget.configRepo.tr('correct'),
                                    ),
                                  ),
                                  TextButton.icon(
                                    onPressed: () => delete(row),
                                    icon: const Icon(Icons.delete_outline),
                                    label: Text(widget.configRepo.tr('delete')),
                                  ),
                                ],
                              ),
                          ],
                        ),
                      ),
                    ),
                ],
              );
            },
          ),
      ],
    );
  }
}

class HealthConnectCard extends StatefulWidget {
  const HealthConnectCard({
    super.key,
    required this.importing,
    required this.explanation,
    required this.lastSync,
    required this.neverSynced,
    required this.lastSyncLabel,
    required this.onImport,
    required this.importLabel,
  });
  final bool importing;
  final String explanation;
  final Future<String?> lastSync;
  final String neverSynced;
  final String lastSyncLabel;
  final Future<void> Function() onImport;
  final String importLabel;
  @override
  State<HealthConnectCard> createState() => _HealthConnectCardState();
}

class _HealthConnectCardState extends State<HealthConnectCard>
    with WidgetsBindingObserver {
  late Future<({bool available, bool granted})> readiness;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    readiness = HealthConnectSetup.connection().catchError(
      (_) => (available: false, granted: false),
    );
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      setState(() {
        readiness = HealthConnectSetup.connection().catchError(
          (_) => (available: false, granted: false),
        );
      });
    }
  }

  @override
  Widget build(
    BuildContext context,
  ) => FutureBuilder<({bool available, bool granted})>(
    future: readiness,
    builder: (context, status) {
      final ready = status.data?.available == true;
      final granted = status.data?.granted == true;
      return CardBlock(
        tint: ready ? mintSurface : const Color(0xfffffbef),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(13),
                  ),
                  child: Icon(
                    ready
                        ? Icons.favorite_rounded
                        : Icons.health_and_safety_outlined,
                    color: ready ? blue : const Color(0xffd58a1f),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Health Connect',
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w800,
                          color: navy,
                        ),
                      ),
                      Text(
                        status.connectionState == ConnectionState.waiting
                            ? 'Checking connection…'
                            : ready
                            ? (granted
                                  ? 'Step-reading permission granted'
                                  : 'Available — step permission needed')
                            : 'Setup required on this device',
                        style: TextStyle(
                          color: ready
                              ? const Color(0xff287453)
                              : const Color(0xff94601a),
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            Text(widget.explanation, style: const TextStyle(height: 1.4)),
            const SizedBox(height: 12),
            const Text(
              '1. Open your phone’s health or fitness app and enable its Health Connect sharing for steps.\n2. Allow Netra-Screen to read Steps when asked.\n3. Return here and import today’s total. Some health apps do not share steps; manual entry remains available.',
            ),
            const SizedBox(height: 14),
            if (ready)
              ElevatedButton.icon(
                onPressed: widget.importing
                    ? null
                    : () async {
                        await widget.onImport();
                        if (mounted) {
                          final next = HealthConnectSetup.connection()
                              .catchError(
                                (_) => (available: false, granted: false),
                              );
                          setState(() {
                            readiness = next;
                          });
                        }
                      },
                icon: const Icon(Icons.sync_rounded),
                label: Text(
                  widget.importing || granted
                      ? widget.importLabel
                      : 'Connect & import today’s steps',
                ),
              ),
            OutlinedButton.icon(
              onPressed: status.connectionState == ConnectionState.waiting
                  ? null
                  : () async {
                      try {
                        await HealthConnectSetup.open();
                      } catch (_) {
                        if (context.mounted) {
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(
                              content: Text(
                                'Open Health Connect from Android Settings, or install it if supported on your phone.',
                              ),
                            ),
                          );
                        }
                      }
                    },
              icon: const Icon(Icons.settings_outlined),
              label: Text(
                ready
                    ? 'Manage health app connection'
                    : 'Set up Health Connect',
              ),
            ),
            const SizedBox(height: 10),
            FutureBuilder<String?>(
              future: widget.lastSync,
              builder: (context, sync) => Text(
                sync.data == null
                    ? widget.neverSynced
                    : '${widget.lastSyncLabel}: ${sync.data}',
                style: const TextStyle(color: Color(0xff687873), fontSize: 13),
              ),
            ),
          ],
        ),
      );
    },
  );
}

class PendingCard extends StatelessWidget {
  const PendingCard({
    super.key,
    required this.api,
    required this.refresh,
    required this.onChanged,
  });
  final PatientApi api;
  final int refresh;
  final VoidCallback onChanged;
  @override
  Widget build(BuildContext context) => FutureBuilder(
    key: ValueKey('pending:$refresh'),
    future: api.pendingEntries(),
    builder: (context, snapshot) {
      if (!snapshot.hasData || snapshot.data!.isEmpty) {
        return const SizedBox.shrink();
      }
      final items = snapshot.data!;
      return CardBlock(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${items.length} entry/entries saved on this phone',
              style: const TextStyle(
                fontSize: 18,
                color: navy,
                fontWeight: FontWeight.bold,
              ),
            ),
            const Text(
              'Not synced yet. The app keeps these entries in encrypted Android storage.',
            ),
            const SizedBox(height: 8),
            ElevatedButton(
              onPressed: () async {
                String message;
                try {
                  final remaining = await api.syncPending();
                  message = remaining == 0
                      ? 'All saved entries synced.'
                      : '$remaining saved entries still need sync.';
                } catch (error) {
                  message = error is ApiException
                      ? error.message
                      : 'Could not sync saved entries. Try again.';
                }
                if (!context.mounted) return;
                ScaffoldMessenger.of(
                  context,
                ).showSnackBar(SnackBar(content: Text(message)));
                onChanged();
              },
              child: const Text('Retry sync'),
            ),
            for (var index = 0; index < items.length; index++)
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(
                  '${items[index]['kind']} • ${(items[index]['body'] as Map)['recorded_at']}',
                ),
                subtitle: const Text(
                  'Saved locally, not visible to your clinic',
                ),
                trailing: IconButton(
                  tooltip: 'Discard unsynced entry',
                  icon: const Icon(Icons.delete_outline),
                  onPressed: () async {
                    final discard = await showDialog<bool>(
                      context: context,
                      builder: (dialogContext) => AlertDialog(
                        title: const Text('Discard this unsynced entry?'),
                        content: const Text('This action cannot be undone.'),
                        actions: [
                          TextButton(
                            onPressed: () =>
                                Navigator.pop(dialogContext, false),
                            child: const Text('Keep'),
                          ),
                          TextButton(
                            onPressed: () => Navigator.pop(dialogContext, true),
                            child: const Text('Discard'),
                          ),
                        ],
                      ),
                    );
                    if (discard != true || !context.mounted) return;
                    try {
                      await api.discardPending(items[index]);
                      if (context.mounted) onChanged();
                    } catch (error) {
                      if (!context.mounted) return;
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text(
                            error is ApiException
                                ? error.message
                                : 'Could not discard the entry. Try again.',
                          ),
                        ),
                      );
                    }
                  },
                ),
              ),
          ],
        ),
      );
    },
  );
}

class EntryForm extends StatefulWidget {
  const EntryForm({
    super.key,
    required this.api,
    required this.kind,
    this.existing,
  });
  final PatientApi api;
  final String kind;
  final Map<String, dynamic>? existing;
  @override
  State<EntryForm> createState() => _EntryFormState();
}

class _EntryFormState extends State<EntryForm> {
  final value = TextEditingController(),
      source = TextEditingController(),
      notes = TextEditingController();
  static const indianFoods = [
    '1 roti',
    '1 bowl dal',
    '1 cup rice',
    '1 idli',
    '1 dosa',
    '1 bowl sabzi',
    '1 cup curd',
  ];
  String unit = 'mg/dL', readingContext = 'fasting';
  bool busy = false;
  String? error;
  @override
  void initState() {
    super.initState();
    if (widget.kind == 'meal') readingContext = 'breakfast';
    final row = widget.existing;
    if (row != null) {
      value.text = widget.kind == 'meal'
          ? (row['items'] as List).join(', ')
          : '${widget.kind == 'steps' ? row['count'] : row['value']}';
      notes.text = '${row['notes'] ?? ''}';
      source.text = '${row['lab'] ?? ''}';
      unit = '${row['unit'] ?? 'mg/dL'}';
      readingContext =
          '${row[widget.kind == 'meal' ? 'meal_type' : 'context'] ?? readingContext}';
    }
  }

  Future<void> save() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final data = <String, dynamic>{
        'client_id':
            widget.existing?['client_id'] ??
            '${DateTime.now().microsecondsSinceEpoch}-${Random.secure().nextInt(1 << 30)}',
        'recorded_at':
            widget.existing?['recorded_at'] ??
            DateTime.now().toUtc().toIso8601String(),
        'notes': notes.text.trim(),
      };
      if (widget.kind == 'glucose') {
        data.addAll({
          'value': double.parse(value.text),
          'unit': unit,
          'context': readingContext,
        });
      } else if (widget.kind == 'hba1c') {
        data.addAll({
          'value': double.parse(value.text),
          'unit': '%',
          'lab': source.text.trim(),
        });
      } else if (widget.kind == 'steps') {
        data.addAll({'count': int.parse(value.text), 'source': 'manual'});
      } else {
        data.addAll({
          'items': value.text
              .split(',')
              .map((x) => x.trim())
              .where((x) => x.isNotEmpty)
              .toList(),
          'meal_type': readingContext,
        });
      }
      final synced = widget.existing == null
          ? await widget.api.addEntry(widget.kind, data)
          : await (() async {
              await widget.api.updateEntry(
                widget.kind,
                '${widget.existing!['id']}',
                data,
              );
              return true;
            })();
      if (!synced && mounted) {
        await showDialog<void>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: const Text('Saved on this phone'),
            content: const Text(
              'This entry is not synced yet. Open Records to retry when online.',
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialogContext),
                child: const Text('OK'),
              ),
            ],
          ),
        );
      }
      if (mounted && widget.kind == 'glucose') {
        final warning = glucoseSafety(data['value'] as double, unit);
        if (warning != null) {
          await showDialog<void>(
            context: context,
            builder: (dialogContext) => AlertDialog(
              title: const Text('Glucose safety'),
              content: Text(warning),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialogContext),
                  child: const Text('I understand'),
                ),
              ],
            ),
          );
        }
      }
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Padding(
    padding: EdgeInsets.fromLTRB(
      20,
      24,
      20,
      MediaQuery.viewInsetsOf(context).bottom + 24,
    ),
    child: SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            '${uiWord(context, widget.existing == null ? 'add' : 'correct')} ${uiWord(context, widget.kind)}',
            style: Theme.of(context).textTheme.headlineSmall,
          ),
          const SizedBox(height: 16),
          TextField(
            controller: value,
            keyboardType: widget.kind == 'meal'
                ? TextInputType.text
                : TextInputType.number,
            onChanged: widget.kind == 'meal' ? (_) => setState(() {}) : null,
            decoration: InputDecoration(
              labelText: uiWord(
                context,
                widget.kind == 'steps'
                    ? 'step_count'
                    : widget.kind == 'meal'
                    ? 'foods_portions'
                    : 'measured_value',
              ),
            ),
          ),
          if (widget.kind == 'meal')
            Wrap(
              spacing: 6,
              children: [
                for (final food in indianFoods)
                  if (value.text.split(',').last.trim().isEmpty ||
                      food.contains(
                        value.text.split(',').last.trim().toLowerCase(),
                      ))
                    ActionChip(
                      label: Text(food),
                      onPressed: () {
                        final parts = value.text.split(',');
                        parts[parts.length - 1] = food;
                        setState(() => value.text = '${parts.join(', ')}, ');
                      },
                    ),
              ],
            ),
          const SizedBox(height: 12),
          if (widget.kind == 'glucose') ...[
            DropdownButtonFormField<String>(
              initialValue: unit,
              items: [
                'mg/dL',
                'mmol/L',
              ].map((x) => DropdownMenuItem(value: x, child: Text(x))).toList(),
              onChanged: (x) => setState(() => unit = x!),
              decoration: InputDecoration(labelText: uiWord(context, 'unit')),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue: readingContext,
              items: [
                'fasting',
                'pre-meal',
                'post-meal',
                'bedtime',
                'other',
              ].map((x) => DropdownMenuItem(value: x, child: Text(x))).toList(),
              onChanged: (x) => setState(() => readingContext = x!),
              decoration: InputDecoration(
                labelText: uiWord(context, 'context'),
              ),
            ),
          ],
          if (widget.kind == 'meal')
            DropdownButtonFormField<String>(
              initialValue: readingContext,
              items: [
                'breakfast',
                'lunch',
                'dinner',
                'snack',
                'other',
              ].map((x) => DropdownMenuItem(value: x, child: Text(x))).toList(),
              onChanged: (x) => setState(() => readingContext = x!),
              decoration: InputDecoration(
                labelText: uiWord(context, 'meal_type'),
              ),
            ),
          if (widget.kind == 'hba1c')
            TextField(
              controller: source,
              decoration: InputDecoration(labelText: uiWord(context, 'source')),
            ),
          const SizedBox(height: 12),
          TextField(
            controller: notes,
            decoration: InputDecoration(labelText: uiWord(context, 'notes')),
          ),
          if (error != null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: Text(error!, style: const TextStyle(color: Colors.red)),
            ),
          if (busy) const NetraLoader(label: 'Saving entry…', compact: true),
          const SizedBox(height: 18),
          ElevatedButton(
            onPressed: busy ? null : save,
            child: Text(
              busy
                  ? uiWord(context, 'please_wait')
                  : uiWord(context, 'save_entry'),
            ),
          ),
        ],
      ),
    ),
  );
}

class ActivityPage extends StatefulWidget {
  const ActivityPage({super.key, required this.api, required this.configRepo});
  final PatientApi api;
  final ConfigRepository configRepo;
  @override
  State<ActivityPage> createState() => _ActivityPageState();
}

class _ActivityPageState extends State<ActivityPage> {
  late Future<List<Map<String, dynamic>>> future;
  @override
  void initState() {
    super.initState();
    future = widget.api.cases();
  }

  Future<void> _watch(String activity, String url) async {
    final messenger = ScaffoldMessenger.of(context);
    widget.configRepo.requireFreshExerciseConfig();
    await widget.configRepo.refresh(force: true);
    final exercise = widget.configRepo.section('exercise');
    final videos = exercise['videos'] as Map? ?? {};
    final current = videos[activity] as Map?;
    if (!mounted) return;
    if (!widget.configRepo.exerciseConfigCurrent ||
        !widget.configRepo.enabled('exercise') ||
        !(exercise['allowed_activities'] as List? ?? []).contains(activity) ||
        current?['url'] != url) {
      messenger.showSnackBar(
        const SnackBar(
          content: Text(
            'Your current care plan could not be confirmed. Refresh when connected or ask your care team.',
          ),
        ),
      );
      return;
    }
    final uri = reviewedYoutubeUri(url);
    if (uri == null) {
      messenger.showSnackBar(
        const SnackBar(
          content: Text(
            'This video is unavailable. Ask your care team for a demonstration.',
          ),
        ),
      );
      return;
    }
    try {
      if (!await reviewedVideoAvailable(widget.api.client, url)) {
        throw StateError('Video metadata unavailable');
      }
      if (!await launchUrl(uri, mode: LaunchMode.externalApplication)) {
        throw StateError('No external viewer');
      }
    } catch (_) {
      if (mounted) {
        messenger.showSnackBar(
          const SnackBar(
            content: Text(
              'This video could not be verified or opened. Check your connection and ask your care team for a demonstration.',
            ),
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) => FutureBuilder(
    future: future,
    builder: (context, snapshot) {
      final plan = widget.configRepo.section('doctor_plan');
      final exercise = widget.configRepo.section('exercise');
      final allowed =
          widget.configRepo.exerciseConfigCurrent &&
          widget.configRepo.enabled('exercise');
      final activities = (exercise['allowed_activities'] as List? ?? [])
          .whereType<String>();
      return PageFrame(
        children: [
          PageTitle(
            widget.configRepo.tr('activity'),
            subtitle:
                'Movement guidance from your care plan and your recorded sessions',
          ),
          if (snapshot.hasError)
            RetryPanel(
              title: 'Care plan could not be loaded',
              error: snapshot.error,
              onRetry: () {
                widget.api.invalidateReads();
                final next = widget.api.cases();
                next.ignore();
                setState(() {
                  future = next;
                });
              },
            )
          else if (!snapshot.hasData)
            const Center(
              child: NetraLoader(
                label: 'Loading your activity…',
                compact: true,
              ),
            )
          else if (!widget.configRepo.exerciseConfigCurrent)
            const CardBlock(
              child: Text(
                'Checking your latest care plan. Exercise videos and sessions are unavailable until it can be confirmed. Pull to refresh when connected.',
              ),
            )
          else if (!allowed)
            CardBlock(
              tint: mintSurface,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(
                    Icons.directions_walk_outlined,
                    color: blue,
                    size: 30,
                  ),
                  const SizedBox(height: 12),
                  Text(
                    exercise['review_needed'] == true
                        ? 'Your health assessment changed. Your doctor needs to review your activity plan before exercises resume.'
                        : widget.configRepo.tr('activity_locked'),
                    style: const TextStyle(fontSize: 16, height: 1.45),
                  ),
                ],
              ),
            )
          else
            CardBlock(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    widget.configRepo.tr('doctor_activities'),
                    style: const TextStyle(
                      fontSize: 19,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  for (final item in activities)
                    ExerciseGuideCard(
                      activity: item,
                      video: (exercise['videos'] as Map?)?[item] is Map
                          ? Map<String, dynamic>.from(
                              (exercise['videos'] as Map)[item] as Map,
                            )
                          : null,
                      restrictions: '${plan['activity_restrictions'] ?? ''}',
                      onWatch: (url) => _watch(item, url),
                      onCamera: () async {
                        widget.configRepo.requireFreshExerciseConfig();
                        await widget.configRepo.refresh(force: true);
                        if (!mounted ||
                            !widget.configRepo.exerciseConfigCurrent ||
                            !widget.configRepo.enabled('exercise') ||
                            !(widget.configRepo.section(
                                          'exercise',
                                        )['allowed_activities']
                                        as List? ??
                                    [])
                                .contains(item)) {
                          return;
                        }
                        await Navigator.push(
                          this.context,
                          MaterialPageRoute(
                            builder: (_) => PoseSession(api: widget.api),
                          ),
                        );
                        if (mounted) {
                          widget.api.invalidateReads();
                          final next = widget.api.cases();
                          next.ignore();
                          setState(() {
                            future = next;
                          });
                        }
                      },
                    ),
                  if (widget.configRepo.section('doctor_plan')['step_goal'] !=
                      null)
                    Text(
                      'Doctor set step goal: ${widget.configRepo.section('doctor_plan')['step_goal']}',
                    )
                  else
                    const Text(
                      'No daily step target is set. Follow your doctor’s activity limits.',
                    ),
                  if ('${plan['activity_restrictions'] ?? ''}'.isNotEmpty)
                    Text(
                      'Exercise safety: ${patientPlanText('activity_restrictions', plan['activity_restrictions'])}',
                    ),
                  const SizedBox(height: 14),
                  const Text(
                    'Stop if you feel pain, dizziness, unusual breathlessness or a change in vision. Seek urgent medical help for chest pain, fainting or sudden loss of vision. Follow your doctor’s safety instructions.',
                  ),
                ],
              ),
            ),
          CardBlock(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.info_outline_rounded, color: blue),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    widget.configRepo.tr('activity_notice'),
                    style: const TextStyle(height: 1.45),
                  ),
                ),
              ],
            ),
          ),
          if (allowed)
            FutureBuilder(
              future: widget.api.entries('exercise'),
              builder: (context, records) {
                if (records.hasError) {
                  return CardBlock(
                    child: Text(
                      'Exercise history unavailable: ${records.error}',
                    ),
                  );
                }
                if (!records.hasData) {
                  return const Center(
                    child: NetraLoader(
                      label: 'Loading sessions…',
                      compact: true,
                    ),
                  );
                }
                if (records.data!.isEmpty) {
                  return const CardBlock(
                    child: Text('No exercise sessions recorded yet.'),
                  );
                }
                return CardBlock(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Completed sessions',
                        style: TextStyle(
                          fontSize: 19,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      for (final record in records.data!)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          title: Text(
                            '${record['movement'] ?? 'Activity'} • ${record['repetitions'] ?? 0} repetitions',
                          ),
                          subtitle: Text(
                            '${record['recorded_at']?.toString().split('T').first ?? ''} • ${record['duration_seconds'] ?? 0} seconds',
                          ),
                        ),
                    ],
                  ),
                );
              },
            ),
        ],
      );
    },
  );
}

class ProgressCard extends StatelessWidget {
  const ProgressCard({super.key, required this.api});
  final PatientApi api;
  @override
  Widget build(BuildContext context) => FutureBuilder(
    future: api.summary(),
    builder: (context, snapshot) {
      if (snapshot.hasError) {
        return CardBlock(
          child: Text('Progress unavailable: ${snapshot.error}'),
        );
      }
      if (!snapshot.hasData) {
        return const CardBlock(
          child: NetraLoader(label: 'Loading progress…', compact: true),
        );
      }
      final data = snapshot.data!;
      final observed =
          data['patient_entered_observations'] as Map<String, dynamic>;
      final decision = data['doctor_decisions'] as Map<String, dynamic>?;
      return CardBlock(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Progress summary',
              style: TextStyle(fontSize: 19, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            const Text(
              'Patient-entered observations',
              style: TextStyle(color: navy, fontWeight: FontWeight.bold),
            ),
            for (final kind in [
              'glucose',
              'hba1c',
              'meal',
              'steps',
              'exercise',
            ])
              Text(
                '${kind == 'hba1c' ? 'Lab HbA1c' : kind}: ${(observed[kind] as List).length} recent entries',
              ),
            const SizedBox(height: 8),
            const Text(
              'Doctor decisions',
              style: TextStyle(color: navy, fontWeight: FontWeight.bold),
            ),
            Text(
              decision == null
                  ? 'No reviewed decision linked'
                  : 'Final grade ${decision['final_grade']}; plan version ${decision['plan_version'] ?? 'unavailable'}',
            ),
            const SizedBox(height: 8),
            const Text(
              'Automated summary',
              style: TextStyle(color: navy, fontWeight: FontWeight.bold),
            ),
            Text('${data['automated_summary']}'),
          ],
        ),
      );
    },
  );
}

class AssistantCard extends StatefulWidget {
  const AssistantCard({super.key, required this.api});
  final PatientApi api;
  @override
  State<AssistantCard> createState() => _AssistantCardState();
}

class _AssistantCardState extends State<AssistantCard> {
  String? answer, source;
  bool busy = false;
  Future<void> ask(String q) async {
    setState(() => busy = true);
    try {
      final result = await widget.api.assistant(q);
      setState(() {
        answer = result['answer'] as String;
        source = (result['sources'] as List).join(', ');
      });
    } catch (e) {
      setState(() => answer = '$e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => CardBlock(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Care assistant',
          style: TextStyle(fontSize: 19, fontWeight: FontWeight.bold),
        ),
        const Text('Summaries from your doctor plan and your own records.'),
        for (final q in [
          'What did my doctor ask me to do?',
          'When is my next follow-up?',
          'How are my fasting glucose readings?',
        ])
          TextButton(onPressed: busy ? null : () => ask(q), child: Text(q)),
        if (busy)
          const NetraLoader(label: 'Finding your answer…', compact: true),
        if (answer != null) ...[
          const Divider(),
          Text(answer!, style: const TextStyle(fontSize: 16)),
          if (source != null)
            Text('Source: $source', style: const TextStyle(color: navy)),
        ],
      ],
    ),
  );
}

class ProfilePage extends StatelessWidget {
  const ProfilePage({
    super.key,
    required this.api,
    required this.configRepo,
    required this.onSignOut,
  });
  final PatientApi api;
  final ConfigRepository configRepo;
  final VoidCallback onSignOut;
  @override
  Widget build(BuildContext context) => PatientLoad<Map<String, dynamic>>(
    load: api.me,
    builder: (context, snapshot, reload) => PageFrame(
      children: [
        PageTitle(
          configRepo.tr('profile_title'),
          subtitle:
              'Manage your preferences, privacy and connected health data',
        ),
        CardBlock(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (snapshot.hasData) ...[
                Text(
                  '${snapshot.data!['name']}',
                  style: const TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                Text('${snapshot.data!['email']}'),
              ] else if (snapshot.hasError)
                RetryPanel(
                  title: 'Profile could not be loaded',
                  error: snapshot.error,
                  onRetry: () {
                    api.invalidateReads();
                    reload();
                  },
                )
              else
                const NetraLoader(label: 'Loading profile…', compact: true),
              const SizedBox(height: 12),
              const Text(
                'Your eye-check records stay with your clinic after you uninstall this app. Ask the clinic about your records or account.',
              ),
            ],
          ),
        ),
        CardBlock(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                configRepo.tr('display_preferences'),
                style: const TextStyle(
                  fontSize: 19,
                  fontWeight: FontWeight.bold,
                ),
              ),
              DropdownButtonFormField<String>(
                key: ValueKey(configRepo.language),
                isExpanded: true,
                initialValue: configRepo.language,
                decoration: InputDecoration(
                  labelText: configRepo.tr('language'),
                ),
                items: const [
                  DropdownMenuItem(value: 'en', child: Text('English')),
                  DropdownMenuItem(value: 'hi', child: Text('Hindi')),
                  DropdownMenuItem(value: 'gu', child: Text('Gujarati')),
                  DropdownMenuItem(value: 'te', child: Text('తెలుగు')),
                ],
                onChanged: (value) {
                  if (value != null) {
                    _saveDisplayPreference(
                      context,
                      () => configRepo.savePreferences(language: value),
                    );
                  }
                },
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<double>(
                key: ValueKey(configRepo.textScale),
                isExpanded: true,
                initialValue: configRepo.textScale,
                decoration: InputDecoration(
                  labelText: configRepo.tr('text_size'),
                ),
                items: [
                  if (![1.0, 1.2, 1.4].contains(configRepo.textScale))
                    DropdownMenuItem(
                      value: configRepo.textScale,
                      child: Text('${configRepo.textScale}×'),
                    ),
                  const DropdownMenuItem(value: 1.0, child: Text('Standard')),
                  const DropdownMenuItem(value: 1.2, child: Text('Large')),
                  const DropdownMenuItem(
                    value: 1.4,
                    child: Text('Extra large'),
                  ),
                ],
                onChanged: (value) {
                  if (value != null) {
                    _saveDisplayPreference(
                      context,
                      () => configRepo.savePreferences(textScale: value),
                    );
                  }
                },
              ),
              SwitchListTile(
                key: const Key('simpler-screens-toggle'),
                title: Text(configRepo.tr('simple_screens')),
                subtitle: const Text(
                  'Hides extra summaries and technical detail. Your care plan and safety warnings stay visible.',
                ),
                value: configRepo.simplified,
                onChanged: (value) => _saveDisplayPreference(
                  context,
                  () => configRepo.savePreferences(simplified: value),
                ),
              ),
              if (configRepo.preferencesPending)
                const Text(
                  'Display changes are saved on this phone. Server sync will retry when connected.',
                ),
            ],
          ),
        ),
        if (PatientApi.localDemo)
          LocalConnectionPanel(
            api: api,
            onChanged: () {
              configRepo.reset();
              onSignOut();
            },
          ),
        OutlinedButton.icon(
          icon: const Icon(Icons.favorite_outline),
          label: const Text('Connect or manage phone health app'),
          onPressed: () async {
            try {
              await HealthConnectSetup.open();
            } catch (_) {
              if (context.mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text(
                      'Open Health Connect from Android Settings. Connect your health app there and allow Netra-Screen to read steps.',
                    ),
                  ),
                );
              }
            }
          },
        ),
        OutlinedButton(
          onPressed: () async {
            try {
              await Health().revokePermissions();
              if (context.mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text(
                      'Health Connect access revoked. Manual steps remain available.',
                    ),
                  ),
                );
              }
            } catch (_) {
              if (context.mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text(
                      'Open Health Connect settings to revoke access.',
                    ),
                  ),
                );
              }
            }
          },
          child: const Text('Revoke Health Connect access'),
        ),
        OutlinedButton(
          onPressed: () async {
            try {
              final data = await api.exportData();
              if (!context.mounted) return;
              final formatted = const JsonEncoder.withIndent(
                '  ',
              ).convert(data);
              await showDialog<void>(
                context: context,
                builder: (dialogContext) => AlertDialog(
                  title: const Text('Your data export'),
                  content: SizedBox(
                    width: double.maxFinite,
                    height: 320,
                    child: SingleChildScrollView(
                      child: SelectableText(formatted),
                    ),
                  ),
                  actions: [
                    TextButton(
                      onPressed: () async {
                        await Clipboard.setData(ClipboardData(text: formatted));
                        if (dialogContext.mounted) Navigator.pop(dialogContext);
                      },
                      child: const Text('Copy by choice'),
                    ),
                    TextButton(
                      onPressed: () => Navigator.pop(dialogContext),
                      child: const Text('Close'),
                    ),
                  ],
                ),
              );
            } catch (e) {
              if (context.mounted) {
                ScaffoldMessenger.of(
                  context,
                ).showSnackBar(SnackBar(content: Text('$e')));
              }
            }
          },
          child: const Text('View and copy my data export'),
        ),
        OutlinedButton(
          onPressed: () async {
            final approved = await showDialog<bool>(
              context: context,
              builder: (dialogContext) => AlertDialog(
                title: const Text('Request account deletion?'),
                content: const Text(
                  'Your clinic will check which records it must keep. Deleting this app does not delete your eye-check records.',
                ),
                actions: [
                  TextButton(
                    onPressed: () => Navigator.pop(dialogContext, false),
                    child: const Text('Cancel'),
                  ),
                  TextButton(
                    onPressed: () => Navigator.pop(dialogContext, true),
                    child: const Text('Send request'),
                  ),
                ],
              ),
            );
            if (approved != true) return;
            try {
              final result = await api.requestDeletion();
              if (context.mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(
                    content: Text(
                      '${result['message'] ?? 'Request recorded.'}',
                    ),
                  ),
                );
              }
            } catch (e) {
              if (context.mounted) {
                ScaffoldMessenger.of(
                  context,
                ).showSnackBar(SnackBar(content: Text('$e')));
              }
            }
          },
          child: const Text('Request account deletion'),
        ),
        ElevatedButton(
          onPressed: () async {
            await api.signOut();
            onSignOut();
            await clearPatientReminders(api);
          },
          child: Text(configRepo.tr('sign_out')),
        ),
      ],
    ),
  );
}
