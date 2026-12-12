import { apiRequest } from "./client";
import type { AuthMeResponse, DashboardMeResponse, LoginRequest, LoginResponse } from "./types";

export const authApi = {
  login(payload: LoginRequest): Promise<LoginResponse> {
    return apiRequest<LoginResponse>("/api/v1/auth/login", {
      method: "POST",
      body: payload,
      skipAuth: true,
      skipUnauthorizedCallback: true,
    });
  },

  logout(): Promise<{ message: string }> {
    return apiRequest<{ message: string }>("/api/v1/auth/logout", {
      method: "POST",
      skipUnauthorizedCallback: true,
    });
  },

  me(): Promise<AuthMeResponse> {
    return apiRequest<AuthMeResponse>("/api/v1/auth/me");
  },

  dashboardProfile(): Promise<DashboardMeResponse> {
    return apiRequest<DashboardMeResponse>("/api/v1/dashboard/me");
  },
};
