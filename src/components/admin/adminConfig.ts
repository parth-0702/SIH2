/** Form helpers for care-template config (frontend only; schema unchanged). */

export type FeatureKey =
  | 'exercise'
  | 'meal_logging'
  | 'glucose_logging'
  | 'hba1c_logging'
  | 'steps'
  | 'assistant'
  | 'reminders';

export const FEATURE_KEYS: FeatureKey[] = [
  'exercise', 'meal_logging', 'glucose_logging', 'hba1c_logging', 'steps', 'assistant', 'reminders',
];

export const FEATURE_LABELS: Record<FeatureKey, string> = {
  exercise: 'Exercise tracking',
  meal_logging: 'Meal logging',
  glucose_logging: 'Glucose logging',
  hba1c_logging: 'HbA1c logging',
  steps: 'Steps',
  assistant: 'Assistant',
  reminders: 'Reminders',
};

export const GLUCOSE_CONTEXTS = ['fasting', 'pre-meal', 'post-meal', 'bedtime', 'other'] as const;
export const TAB_OPTIONS = ['home', 'eyes', 'records', 'activity', 'profile'] as const;
export const HIDDEN_TAB_OPTIONS = ['eyes', 'records', 'activity'] as const;

export interface ConfigFormState {
  features: Record<FeatureKey, boolean>;
  exerciseEnabled: boolean;
  allowedActivities: string;
  maxSessionSeconds: string;
  followUpIntervalDays: string;
  reminderLeadDays: string;
  overdueEscalationDays: string;
  glucosePerDay: string;
  glucoseContexts: string[];
  hba1cIntervalDays: string;
  stepsGoalSource: '' | 'care_plan' | 'template';
  stepsGoalDefault: string;
  urgencyLevel: '' | 'routine' | 'elevated' | 'urgent';
  bannerKey: string;
  warningSignKeys: string;
  messageKeys: string;
  tabOrder: string;
  hiddenTabs: string[];
}

export function emptyConfigForm(): ConfigFormState {
  return {
    features: {
      exercise: false, meal_logging: false, glucose_logging: false, hba1c_logging: false,
      steps: false, assistant: false, reminders: false,
    },
    exerciseEnabled: false,
    allowedActivities: '',
    maxSessionSeconds: '',
    followUpIntervalDays: '',
    reminderLeadDays: '',
    overdueEscalationDays: '',
    glucosePerDay: '',
    glucoseContexts: [],
    hba1cIntervalDays: '',
    stepsGoalSource: '',
    stepsGoalDefault: '',
    urgencyLevel: '',
    bannerKey: '',
    warningSignKeys: '',
    messageKeys: '',
    tabOrder: 'home,eyes,records,activity,profile',
    hiddenTabs: [],
  };
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown>
    : null;
}

function csv(list: unknown): string {
  return Array.isArray(list) ? list.map(String).filter(Boolean).join(', ') : '';
}

function splitCsv(value: string): string[] {
  return value.split(',').map(s => s.trim()).filter(Boolean);
}

function intOrNull(value: string): number | null {
  if (!value.trim()) return null;
  const n = Number(value);
  return Number.isFinite(n) ? Math.trunc(n) : null;
}

export function configToForm(config: Record<string, unknown>): ConfigFormState {
  const form = emptyConfigForm();
  const features = asRecord(config.features);
  if (features) {
    for (const key of FEATURE_KEYS) {
      form.features[key] = features[key] === true;
    }
  }
  const exercise = asRecord(config.exercise);
  if (exercise) {
    form.exerciseEnabled = true;
    form.allowedActivities = csv(exercise.allowed_activities);
    form.maxSessionSeconds = exercise.max_session_seconds == null ? '' : String(exercise.max_session_seconds);
  }
  const followUp = asRecord(config.follow_up);
  if (followUp) {
    form.followUpIntervalDays = followUp.interval_days == null ? '' : String(followUp.interval_days);
    form.reminderLeadDays = csv(followUp.reminder_lead_days);
    form.overdueEscalationDays = followUp.overdue_escalation_days == null ? '' : String(followUp.overdue_escalation_days);
  }
  const monitoring = asRecord(config.monitoring);
  if (monitoring) {
    const glucose = asRecord(monitoring.glucose_frequency);
    if (glucose) {
      form.glucosePerDay = glucose.per_day == null ? '' : String(glucose.per_day);
      form.glucoseContexts = Array.isArray(glucose.contexts) ? glucose.contexts.map(String) : [];
    }
    form.hba1cIntervalDays = monitoring.hba1c_interval_days == null ? '' : String(monitoring.hba1c_interval_days);
    if (monitoring.steps_goal_source === 'care_plan' || monitoring.steps_goal_source === 'template') {
      form.stepsGoalSource = monitoring.steps_goal_source;
    }
    form.stepsGoalDefault = monitoring.steps_goal_default == null ? '' : String(monitoring.steps_goal_default);
  }
  const alerts = asRecord(config.alerts);
  if (alerts) {
    if (alerts.urgency_level === 'routine' || alerts.urgency_level === 'elevated' || alerts.urgency_level === 'urgent') {
      form.urgencyLevel = alerts.urgency_level;
    }
    form.bannerKey = typeof alerts.banner_key === 'string' ? alerts.banner_key : '';
    form.warningSignKeys = csv(alerts.warning_sign_keys);
  }
  const content = asRecord(config.content);
  if (content) form.messageKeys = csv(content.message_keys);
  const ui = asRecord(config.ui);
  if (ui) {
    form.tabOrder = Array.isArray(ui.tab_order) ? ui.tab_order.map(String).join(',') : form.tabOrder;
    form.hiddenTabs = Array.isArray(ui.hidden_tabs) ? ui.hidden_tabs.map(String) : [];
  }
  return form;
}

export function formToConfig(form: ConfigFormState): Record<string, unknown> {
  const config: Record<string, unknown> = { schema_version: 1 };

  const featureEntries = Object.entries(form.features).filter(([, on]) => on);
  if (featureEntries.length) {
    config.features = Object.fromEntries(FEATURE_KEYS.map(k => [k, form.features[k]]));
  }

  if (form.exerciseEnabled || form.allowedActivities || form.maxSessionSeconds) {
    const exercise: Record<string, unknown> = { requires_doctor_clearance: true };
    const activities = splitCsv(form.allowedActivities);
    if (activities.length) exercise.allowed_activities = activities;
    const maxSeconds = intOrNull(form.maxSessionSeconds);
    if (maxSeconds !== null) exercise.max_session_seconds = maxSeconds;
    config.exercise = exercise;
  }

  if (form.followUpIntervalDays || form.reminderLeadDays || form.overdueEscalationDays) {
    const followUp: Record<string, unknown> = {};
    const interval = intOrNull(form.followUpIntervalDays);
    if (interval !== null) followUp.interval_days = interval;
    const leads = splitCsv(form.reminderLeadDays).map(Number).filter(n => Number.isFinite(n));
    if (leads.length) followUp.reminder_lead_days = leads.map(n => Math.trunc(n));
    const overdue = intOrNull(form.overdueEscalationDays);
    if (overdue !== null) followUp.overdue_escalation_days = overdue;
    config.follow_up = followUp;
  }

  const hasMonitoring = form.glucosePerDay || form.glucoseContexts.length
    || form.hba1cIntervalDays || form.stepsGoalSource || form.stepsGoalDefault;
  if (hasMonitoring) {
    const monitoring: Record<string, unknown> = {};
    if (form.glucosePerDay || form.glucoseContexts.length) {
      const glucose: Record<string, unknown> = {};
      const perDay = intOrNull(form.glucosePerDay);
      if (perDay !== null) glucose.per_day = perDay;
      if (form.glucoseContexts.length) glucose.contexts = form.glucoseContexts;
      monitoring.glucose_frequency = glucose;
    }
    const hba1c = intOrNull(form.hba1cIntervalDays);
    if (hba1c !== null) monitoring.hba1c_interval_days = hba1c;
    if (form.stepsGoalSource) monitoring.steps_goal_source = form.stepsGoalSource;
    const stepsDefault = intOrNull(form.stepsGoalDefault);
    if (stepsDefault !== null) monitoring.steps_goal_default = stepsDefault;
    config.monitoring = monitoring;
  }

  if (form.urgencyLevel || form.bannerKey || form.warningSignKeys) {
    const alerts: Record<string, unknown> = {};
    if (form.urgencyLevel) alerts.urgency_level = form.urgencyLevel;
    if (form.bannerKey.trim()) alerts.banner_key = form.bannerKey.trim();
    const warnings = splitCsv(form.warningSignKeys);
    if (warnings.length) alerts.warning_sign_keys = warnings;
    config.alerts = alerts;
  }

  const messages = splitCsv(form.messageKeys);
  if (messages.length) config.content = { message_keys: messages };

  const tabs = splitCsv(form.tabOrder);
  if (tabs.length || form.hiddenTabs.length) {
    const ui: Record<string, unknown> = {};
    if (tabs.length) ui.tab_order = tabs;
    if (form.hiddenTabs.length) ui.hidden_tabs = form.hiddenTabs;
    config.ui = ui;
  }

  return config;
}

export function flattenConfig(config: Record<string, unknown>, prefix = ''): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(config)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      Object.assign(out, flattenConfig(value as Record<string, unknown>, path));
    } else {
      out[path] = Array.isArray(value) ? value.join(', ') : value == null ? '—' : String(value);
    }
  }
  return out;
}

export function configDiff(
  before: Record<string, unknown>,
  after: Record<string, unknown>,
): Array<{ path: string; before: string; after: string }> {
  const a = flattenConfig(before);
  const b = flattenConfig(after);
  const keys = Array.from(new Set([...Object.keys(a), ...Object.keys(b)])).sort();
  return keys
    .filter(path => (a[path] ?? '—') !== (b[path] ?? '—'))
    .map(path => ({ path, before: a[path] ?? '—', after: b[path] ?? '—' }));
}

export function plainFieldError(field: string, messages: string[]): string {
  const joined = messages.join('; ');
  const map: Record<string, string> = {
    key: 'Enter a template key (1–100 characters).',
    scope: 'Choose global, grade, or profile.',
    grade: 'Grade templates need a doctor grade from 0 to 4.',
    profile_tag: 'Profile templates need a profile tag.',
    config: 'Fix the configuration values below.',
    source: 'Add a clinical validation source (required to mark validated).',
  };
  if (map[field]) return `${map[field]} ${joined !== map[field] ? `(${joined})` : ''}`.trim();
  if (field.startsWith('features') || field.startsWith('exercise') || field.startsWith('follow_up')
    || field.startsWith('monitoring') || field.startsWith('alerts') || field.startsWith('content')
    || field.startsWith('ui') || field === 'schema_version') {
    return `${field.replace(/\./g, ' → ')}: ${joined}`;
  }
  return `${field}: ${joined}`;
}

export function formatStamp(value?: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
}
