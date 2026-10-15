import type { CareTemplate } from './api';

export function templatePlanDefaults(template: CareTemplate | null): Record<string, string> {
  const config = template?.config ?? {};
  const followUp = (config.follow_up ?? {}) as Record<string, unknown>;
  return {
    approved_activities: '',
    step_goal: '',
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
