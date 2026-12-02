/**
 * Cliente API Clínica da Beleza — barrel de compatibilidade.
 * Implementação modular em ./clinica-beleza-api/
 */
export * from "./clinica-beleza-api/fetch";
export * from "./clinica-beleza-api/pagination";
export * from "./clinica-beleza-api/types-memed";
export * from "./clinica-beleza-api/types-entities";
export type { PacientesResumo } from "./clinica-beleza-api/client-entities";
export { ClinicaBelezaAPI } from "./clinica-beleza-api/client";
