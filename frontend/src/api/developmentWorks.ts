import { apiRequest } from "./client";
import type {
  DevelopmentWork,
  DevelopmentWorkCreate,
  DevelopmentWorkUpdate,
  WorkDocumentLink,
  WorkMilestone,
  WorkMilestoneCreate,
  WorkMilestoneUpdate,
  WorkProgressHistory,
  WorkStatus,
  WorkStatusHistory,
  WorkTaskLink,
} from "./types";

export interface DevelopmentWorkListParams {
  status?: WorkStatus | "";
  category?: string;
  constituency_id?: string;
  department_id?: string;
  district?: string;
  state?: string;
  financial_year?: string;
  search?: string;
  delayed?: boolean;
  limit?: number;
  offset?: number;
}

export const developmentWorksApi = {
  list(params: DevelopmentWorkListParams = {}): Promise<DevelopmentWork[]> {
    return apiRequest<DevelopmentWork[]>("/api/v1/development-works", {
      query: {
        status: params.status || undefined,
        category: params.category || undefined,
        constituency_id: params.constituency_id || undefined,
        department_id: params.department_id || undefined,
        district: params.district || undefined,
        state: params.state || undefined,
        financial_year: params.financial_year || undefined,
        search: params.search || undefined,
        delayed: params.delayed ? true : undefined,
        limit: params.limit ?? 50,
        offset: params.offset ?? 0,
      },
    });
  },

  get(workId: string): Promise<DevelopmentWork> {
    return apiRequest<DevelopmentWork>(`/api/v1/development-works/${workId}`);
  },

  create(payload: DevelopmentWorkCreate): Promise<DevelopmentWork> {
    return apiRequest<DevelopmentWork>("/api/v1/development-works", {
      method: "POST",
      body: payload,
    });
  },

  update(workId: string, payload: DevelopmentWorkUpdate): Promise<DevelopmentWork> {
    return apiRequest<DevelopmentWork>(`/api/v1/development-works/${workId}`, {
      method: "PATCH",
      body: payload,
    });
  },

  statusHistory(workId: string): Promise<WorkStatusHistory[]> {
    return apiRequest<WorkStatusHistory[]>(`/api/v1/development-works/${workId}/status-history`);
  },

  progressHistory(workId: string): Promise<WorkProgressHistory[]> {
    return apiRequest<WorkProgressHistory[]>(`/api/v1/development-works/${workId}/progress-history`);
  },

  listMilestones(workId: string): Promise<WorkMilestone[]> {
    return apiRequest<WorkMilestone[]>(`/api/v1/development-works/${workId}/milestones`);
  },

  createMilestone(workId: string, payload: WorkMilestoneCreate): Promise<WorkMilestone> {
    return apiRequest<WorkMilestone>(`/api/v1/development-works/${workId}/milestones`, {
      method: "POST",
      body: payload,
    });
  },

  updateMilestone(
    workId: string,
    milestoneId: string,
    payload: WorkMilestoneUpdate,
  ): Promise<WorkMilestone> {
    return apiRequest<WorkMilestone>(`/api/v1/development-works/${workId}/milestones/${milestoneId}`, {
      method: "PATCH",
      body: payload,
    });
  },

  listDocuments(workId: string): Promise<WorkDocumentLink[]> {
    return apiRequest<WorkDocumentLink[]>(`/api/v1/development-works/${workId}/documents`);
  },

  attachDocument(workId: string, documentId: string): Promise<WorkDocumentLink> {
    return apiRequest<WorkDocumentLink>(`/api/v1/development-works/${workId}/documents/${documentId}`, {
      method: "POST",
    });
  },

  detachDocument(workId: string, documentId: string): Promise<void> {
    return apiRequest<void>(`/api/v1/development-works/${workId}/documents/${documentId}`, {
      method: "DELETE",
    });
  },

  listTasks(workId: string): Promise<WorkTaskLink[]> {
    return apiRequest<WorkTaskLink[]>(`/api/v1/development-works/${workId}/tasks`);
  },

  linkTask(workId: string, taskId: string): Promise<WorkTaskLink> {
    return apiRequest<WorkTaskLink>(`/api/v1/development-works/${workId}/tasks/${taskId}`, {
      method: "POST",
    });
  },

  unlinkTask(workId: string, taskId: string): Promise<void> {
    return apiRequest<void>(`/api/v1/development-works/${workId}/tasks/${taskId}`, {
      method: "DELETE",
    });
  },
};
