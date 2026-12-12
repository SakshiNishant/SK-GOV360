import { apiRequest } from "./client";
import type {
  AuditLogListResponse,
  PermissionRecord,
  RolePermissionsResponse,
  RoleRecord,
  ScopeAssignment,
  ScopeAssignmentCreate,
  UserCreate,
  UserRecord,
} from "./types";

export interface AuditListParams {
  page?: number;
  page_size?: number;
  action?: string;
  module?: string;
  date_from?: string;
  date_to?: string;
  user_id?: string;
}

export const adminApi = {
  listUsers(): Promise<UserRecord[]> {
    return apiRequest<UserRecord[]>("/api/v1/users/");
  },

  createUser(payload: UserCreate): Promise<UserRecord> {
    return apiRequest<UserRecord>("/api/v1/users/", {
      method: "POST",
      body: payload,
    });
  },

  updateUserStatus(userId: string, is_active: boolean): Promise<UserRecord> {
    return apiRequest<UserRecord>(`/api/v1/users/${userId}/status`, {
      method: "PATCH",
      body: { is_active },
    });
  },

  listRoles(): Promise<RoleRecord[]> {
    return apiRequest<RoleRecord[]>("/api/v1/roles/");
  },

  listPermissions(): Promise<PermissionRecord[]> {
    return apiRequest<PermissionRecord[]>("/api/v1/roles/permissions");
  },

  createRole(payload: { name: string; description?: string | null }): Promise<RoleRecord> {
    return apiRequest<RoleRecord>("/api/v1/roles/", {
      method: "POST",
      body: payload,
    });
  },

  updateRole(roleId: number, payload: { name?: string; description?: string | null }): Promise<RoleRecord> {
    return apiRequest<RoleRecord>(`/api/v1/roles/${roleId}`, {
      method: "PATCH",
      body: payload,
    });
  },

  getRolePermissions(roleId: number): Promise<RolePermissionsResponse> {
    return apiRequest<RolePermissionsResponse>(`/api/v1/roles/${roleId}/permissions`);
  },

  updateRolePermissions(roleId: number, permission_ids: number[]): Promise<RolePermissionsResponse> {
    return apiRequest<RolePermissionsResponse>(`/api/v1/roles/${roleId}/permissions`, {
      method: "PUT",
      body: { permission_ids },
    });
  },

  listUserScopes(userId: string, includeInactive = false): Promise<ScopeAssignment[]> {
    return apiRequest<ScopeAssignment[]>(`/api/v1/access-scopes/users/${userId}`, {
      query: { include_inactive: includeInactive },
    });
  },

  grantUserScope(userId: string, payload: ScopeAssignmentCreate): Promise<ScopeAssignment> {
    return apiRequest<ScopeAssignment>(`/api/v1/access-scopes/users/${userId}`, {
      method: "POST",
      body: payload,
    });
  },

  updateScopeExpiry(assignmentId: string, expires_at: string): Promise<ScopeAssignment> {
    return apiRequest<ScopeAssignment>(`/api/v1/access-scopes/assignments/${assignmentId}`, {
      method: "PATCH",
      body: { expires_at },
    });
  },

  revokeScope(assignmentId: string): Promise<ScopeAssignment> {
    return apiRequest<ScopeAssignment>(`/api/v1/access-scopes/assignments/${assignmentId}/revoke`, {
      method: "POST",
    });
  },

  listAuditLogs(params: AuditListParams = {}): Promise<AuditLogListResponse> {
    return apiRequest<AuditLogListResponse>("/api/v1/audit/", {
      query: {
        page: params.page ?? 1,
        page_size: params.page_size ?? 20,
        action: params.action || undefined,
        module: params.module || undefined,
        date_from: params.date_from || undefined,
        date_to: params.date_to || undefined,
        user_id: params.user_id || undefined,
      },
    });
  },
};
