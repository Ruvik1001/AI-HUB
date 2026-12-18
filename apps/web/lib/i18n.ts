/** Minimal RU/EN strings for product chrome. Prefer keys over inline mixed language. */

export type Locale = "en" | "ru";

const STORAGE_KEY = "aihub_locale";

export function getLocale(): Locale {
  if (typeof window === "undefined") return "en";
  const v = localStorage.getItem(STORAGE_KEY);
  return v === "ru" ? "ru" : "en";
}

export function setLocale(locale: Locale) {
  if (typeof window === "undefined") return;
  localStorage.setItem(STORAGE_KEY, locale);
  document.documentElement.lang = locale;
}

const EN = {
  nav_home: "Home",
  nav_setup: "Setup",
  nav_chat: "Chat",
  nav_projects: "Projects",
  nav_tasks: "Tasks",
  nav_agents: "Agents",
  nav_skills: "Skills",
  nav_integrations: "Integrations",
  nav_models: "Models",
  nav_tools: "Tools",
  nav_usage: "Usage",
  nav_settings: "Settings",
  skip_main: "Skip to main content",
  sign_in: "Sign in",
  register: "Register",
  sign_out: "Sign out",
  loading: "Loading…",
  empty_default: "Nothing here yet",
  error_title: "Something went wrong",
  error_recovery: "Try again, or open Setup to check configuration.",
  retry: "Retry",
  setup_title: "First-run setup",
  setup_subtitle: "Configure this Hub without developer guesswork",
  chat_vs_task: "Chat answers are sync. Background work lives under Tasks.",
  budget_warn: "Approaching budget limit",
  capability_source: "Statuses from runtime capabilities API — not marketing toggles.",
} as const;

const RU: Record<keyof typeof EN, string> = {
  nav_home: "Главная",
  nav_setup: "Настройка",
  nav_chat: "Чат",
  nav_projects: "Проекты",
  nav_tasks: "Задачи",
  nav_agents: "Агенты",
  nav_skills: "Навыки",
  nav_integrations: "Интеграции",
  nav_models: "Модели",
  nav_tools: "Инструменты",
  nav_usage: "Расход",
  nav_settings: "Настройки",
  skip_main: "К основному содержимому",
  sign_in: "Войти",
  register: "Регистрация",
  sign_out: "Выйти",
  loading: "Загрузка…",
  empty_default: "Пока пусто",
  error_title: "Ошибка",
  error_recovery: "Повторите попытку или откройте Настройку и проверьте конфигурацию.",
  retry: "Повторить",
  setup_title: "Первичная настройка",
  setup_subtitle: "Настройте Hub без участия разработчика",
  chat_vs_task: "Ответ чата — синхронный. Фоновая работа — в Задачах.",
  budget_warn: "Близко к лимиту бюджета",
  capability_source: "Статусы из runtime capabilities API — не маркетинговые переключатели.",
};

export type MsgKey = keyof typeof EN;

export function t(key: MsgKey, locale?: Locale): string {
  const loc = locale || (typeof window !== "undefined" ? getLocale() : "en");
  return (loc === "ru" ? RU : EN)[key] || EN[key];
}
