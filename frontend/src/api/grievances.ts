import { apiRequest } from "./client";
import type {
  Grievance,
  GrievanceContact,
  GrievanceContent,
  GrievanceCreate,
  GrievanceStatus,
  GrievanceUpdate,
} from "./types";

export interface GrievanceListParams {
  constituency_id?: string;
  status?: GrievanceStatus | "";
  limit?: number;
  offset?: number;
}

export const grievancesApi = {
  list(params: GrievanceListParams = {}): Promise<Grievance[]> {
    return apiRequest<Grievance[]>("/api/v1/grievances", {
      query: {
        constituency_id: params.constituency_id,
        status: params.status || undefined,
        limit: params.limit ?? 50,
        offset: params.offset ?? 0,
      },
    });
  },

  get(grievanceId: string): Promise<Grievance> {
    return apiRequest<Grievance>(`/api/v1/grievances/${grievanceId}`);
  },

  create(payload: GrievanceCreate): Promise<Grievance> {
    return apiRequest<Grievance>("/api/v1/grievances", {
      method: "POST",
      body: payload,
    });
  },

  update(grievanceId: string, payload: GrievanceUpdate): Promise<Grievance> {
    return apiRequest<Grievance>(`/api/v1/grievances/${grievanceId}`, {
      method: "PATCH",
      body: payload,
    });
  },

  getContact(grievanceId: string): Promise<GrievanceContact> {
    return apiRequest<GrievanceContact>(`/api/v1/grievances/${grievanceId}/contact`);
  },

  getContent(grievanceId: string): Promise<GrievanceContent> {
    return apiRequest<GrievanceContent>(`/api/v1/grievances/${grievanceId}/content`);
  },
};
