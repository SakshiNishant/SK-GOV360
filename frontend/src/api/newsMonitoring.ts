import { apiRequest } from "./client";

export type NewsSourceType =
  | "newspaper"
  | "digital_news"
  | "youtube"
  | "facebook"
  | "instagram"
  | "x"
  | "other";

export type NewsLanguage = "mr" | "hi" | "en" | "unknown";

export interface NewsSource {
  id: string;
  source_type: NewsSourceType;
  name: string;
  canonical_url: string;
  language: NewsLanguage;
  is_active: boolean;
  created_by_id: string;
  created_at: string;
}

export interface NewsItem {
  id: string;
  source_id: string;
  canonical_url: string;
  headline: string;
  summary: string | null;
  language: NewsLanguage;
  published_at: string | null;
  constituency_id: string;
  area_id: string | null;
  status: "captured" | "reviewed" | "rejected";
  captured_by_id: string;
  created_at: string;
}

export interface NewsSourceCreate {
  source_type: NewsSourceType;
  name: string;
  canonical_url: string;
  language: NewsLanguage;
}

export interface NewsItemCreate {
  source_id: string;
  url: string;
  headline: string;
  summary?: string | null;
  language: NewsLanguage;
  published_at?: string | null;
  constituency_id: string;
  area_id?: string | null;
}

export interface NewsIngestionJobCreate {
  constituency_id: string;
  area_id?: string | null;
  max_attempts?: number;
}

export interface NewsIngestionJobResult {
  job_id: string;
  status: "queued" | "cancelled";
}

export const newsMonitoringApi = {
  listSources(includeInactive = false): Promise<NewsSource[]> {
    return apiRequest<NewsSource[]>("/api/v1/news-monitoring/sources", {
      query: { include_inactive: includeInactive },
    });
  },
  createSource(payload: NewsSourceCreate): Promise<NewsSource> {
    return apiRequest<NewsSource>("/api/v1/news-monitoring/sources", {
      method: "POST",
      body: payload,
    });
  },
  updateSource(sourceId: string, payload: Partial<Pick<NewsSource, "name" | "language" | "is_active">>): Promise<NewsSource> {
    return apiRequest<NewsSource>("/api/v1/news-monitoring/sources/" + sourceId, {
      method: "PATCH",
      body: payload,
    });
  },
  listItems(params: { constituency_id?: string; language?: NewsLanguage; limit?: number; offset?: number } = {}): Promise<NewsItem[]> {
    return apiRequest<NewsItem[]>("/api/v1/news-monitoring/items", { query: params });
  },
  captureItem(payload: NewsItemCreate): Promise<NewsItem> {
    return apiRequest<NewsItem>("/api/v1/news-monitoring/items", {
      method: "POST",
      body: payload,
    });
  },
  enqueueIngestion(sourceId: string, payload: NewsIngestionJobCreate): Promise<NewsIngestionJobResult> {
    return apiRequest<NewsIngestionJobResult>(`/api/v1/news-monitoring/sources/${encodeURIComponent(sourceId)}/ingestion-jobs`, {
      method: "POST",
      body: payload,
    });
  },
  cancelIngestion(jobId: string): Promise<NewsIngestionJobResult> {
    return apiRequest<NewsIngestionJobResult>(`/api/v1/news-monitoring/ingestion-jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: "POST",
    });
  },
};
