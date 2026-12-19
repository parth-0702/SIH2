/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_ENABLE_DEMO_AUTOFILL?: string;
  readonly VITE_DEMO_PASSWORDS?: string;
  readonly VITE_DEMO_ADMIN_PASSWORD?: string;
  readonly VITE_LOCAL_DEMO_PASSWORDS?: Partial<Record<'health_worker' | 'doctor' | 'admin', string>>;
  readonly VITE_COMPETITION_MODE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
