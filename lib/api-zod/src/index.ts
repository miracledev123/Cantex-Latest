// Zod runtime schemas (used for validation).
// Re-exported first so they win the name. Body interface types from the
// types module that have the same name as a zod schema are renamed below.
export * from "./generated/api";

// Type-only exports from the generated TS types. Re-export everything that
// does NOT collide with the zod schema names above. The colliding ones are
// re-exported with a `T` suffix.
export type {
  Account,
  AccountStatus,
  ActivityEvent,
  ActivityEventLevel,
  BotSettings,
  BotSettingsSwapMode,
  BotStatus,
  HealthStatus,
  ListActivityParams,
  ListSwapsParams,
  SwapEvent,
  SwapEventLeg,
  SwapEventStatus,
  UpdateBotSettingsBody,
  UpdateBotSettingsBodySwapMode,
  CreateAccountBody as CreateAccountBodyT,
  ToggleAccountPauseBody as ToggleAccountPauseBodyT,
  ToggleBotBody as ToggleBotBodyT,
} from "./generated/types";
