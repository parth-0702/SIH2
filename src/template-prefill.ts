import type { CareTemplate } from './api';

export function templatePlanDefaults(template: CareTemplate | null): Record<string, string> {
  const config = template?.config ?? {};
  const exercise = (config.exercise ?? {}) as Record<string, unknown>;
  const monitoring = (config.monitoring ?? {}) as Record<string, unknown>;
  const followUp = (config.follow_up ?? {}) as Record<string, unknown>;
  return {
    approved_activities: Array.isArray(exercise.allowed_activities) ? exercise.allowed_activities.join(', ') : '',
    step_goal: monitoring.steps_goal_default == null ? '' : String(monitoring.steps_goal_default),
    follow_up_interval: followUp.interval_days == null ? '' : String(followUp.interval_days),
  };
}

export function applyTemplateDefaults<T extends Record<string, string>>(
  current: T, defaults: Record<string, string>, touched: ReadonlySet<string>, existingPlan: boolean,
): T {
  const next = {...current};
  if (existingPlan) return next;
  for (const [key, value] of Object.entries(defaults)) {
    if (!touched.has(key) && key in next) next[key as keyof T] = value as T[keyof T];
  }
  return next;
}
