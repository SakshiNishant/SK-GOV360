import { apiRequest } from "./client";
import type {
  OfficeTask,
  OfficeTaskAssignmentHistory,
  OfficeTaskCreate,
  OfficeTaskDocument,
  OfficeTaskGrievanceLink,
  OfficeTaskFollowUp,
  OfficeTaskHistory,
  OfficeTaskStatus,
  OfficeTaskUpdate,
  PriorityLevel,
} from "./types";

export interface OfficeTaskListParams {
  status?: OfficeTaskStatus | "";
  priority?: PriorityLevel | "";
  constituency_id?: string;
  department_id?: string;
  assigned_to_id?: string;
  search?: string;
  overdue?: boolean;
  limit?: number;
  offset?: number;
}

export const officeTasksApi = {
  list(params: OfficeTaskListParams = {}): Promise<OfficeTask[]> {
    return apiRequest<OfficeTask[]>("/api/v1/office-tasks", {
      query: {
        status: params.status || undefined,
        priority: params.priority || undefined,
        constituency_id: params.constituency_id || undefined,
        department_id: params.department_id || undefined,
        assigned_to_id: params.assigned_to_id || undefined,
        search: params.search || undefined,
        overdue: params.overdue ? true : undefined,
        limit: params.limit ?? 50,
        offset: params.offset ?? 0,
      },
    });
  },

  get(taskId: string): Promise<OfficeTask> {
    return apiRequest<OfficeTask>(`/api/v1/office-tasks/${taskId}`);
  },

  create(payload: OfficeTaskCreate): Promise<OfficeTask> {
    return apiRequest<OfficeTask>("/api/v1/office-tasks", {
      method: "POST",
      body: payload,
    });
  },

  update(taskId: string, payload: OfficeTaskUpdate): Promise<OfficeTask> {
    return apiRequest<OfficeTask>(`/api/v1/office-tasks/${taskId}`, {
      method: "PATCH",
      body: payload,
    });
  },

  history(taskId: string): Promise<OfficeTaskHistory[]> {
    return apiRequest<OfficeTaskHistory[]>(`/api/v1/office-tasks/${taskId}/history`);
  },

  assignmentHistory(taskId: string): Promise<OfficeTaskAssignmentHistory[]> {
    return apiRequest<OfficeTaskAssignmentHistory[]>(`/api/v1/office-tasks/${taskId}/assignment-history`);
  },

  listDocuments(taskId: string): Promise<OfficeTaskDocument[]> {
    return apiRequest<OfficeTaskDocument[]>(`/api/v1/office-tasks/${taskId}/documents`);
  },

  attachDocument(taskId: string, documentId: string): Promise<OfficeTaskDocument> {
    return apiRequest<OfficeTaskDocument>(`/api/v1/office-tasks/${taskId}/documents/${documentId}`, {
      method: "POST",
    });
  },

  detachDocument(taskId: string, documentId: string): Promise<void> {
    return apiRequest<void>(`/api/v1/office-tasks/${taskId}/documents/${documentId}`, {
      method: "DELETE",
    });
  },

  listGrievances(taskId: string): Promise<OfficeTaskGrievanceLink[]> {
    return apiRequest<OfficeTaskGrievanceLink[]>(`/api/v1/office-tasks/${taskId}/grievances`);
  },

  linkGrievance(taskId: string, grievanceId: string): Promise<OfficeTaskGrievanceLink> {
    return apiRequest<OfficeTaskGrievanceLink>(`/api/v1/office-tasks/${taskId}/grievances/${grievanceId}`, {
      method: "POST",
    });
  },

  unlinkGrievance(taskId: string, grievanceId: string): Promise<void> {
    return apiRequest<void>(`/api/v1/office-tasks/${taskId}/grievances/${grievanceId}`, {
      method: "DELETE",
    });
  },

  listFollowUps(taskId: string): Promise<OfficeTaskFollowUp[]> {
    return apiRequest<OfficeTaskFollowUp[]>(`/api/v1/office-tasks/${taskId}/follow-ups`);
  },

  createFollowUp(taskId: string, payload: { due_at: string; assigned_to_id?: string | null }): Promise<OfficeTaskFollowUp> {
    return apiRequest<OfficeTaskFollowUp>(`/api/v1/office-tasks/${taskId}/follow-ups`, {
      method: "POST",
      body: payload,
    });
  },

  updateFollowUp(taskId: string, followUpId: string, status: "completed" | "cancelled"): Promise<OfficeTaskFollowUp> {
    return apiRequest<OfficeTaskFollowUp>(`/api/v1/office-tasks/${taskId}/follow-ups/${followUpId}`, {
      method: "PATCH",
      body: { status },
    });
  },
};
