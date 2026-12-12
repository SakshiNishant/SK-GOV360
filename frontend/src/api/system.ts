import { apiRequest } from "./client";
import type { DatabaseHealthResponse, HealthResponse } from "./types";

export const systemApi = {
  health(): Promise<HealthResponse> {
    return apiRequest<HealthResponse>("/health", { skipAuth: true });
  },

  databaseHealth(): Promise<DatabaseHealthResponse> {
    return apiRequest<DatabaseHealthResponse>("/health/database", { skipAuth: true });
  },
};
