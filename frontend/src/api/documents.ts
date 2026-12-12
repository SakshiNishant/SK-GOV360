import { apiDownloadBlob, apiRequest } from "./client";
import type {
  DocumentDetailResponse,
  DocumentListResponse,
  DocumentUploadResponse,
  DocumentVersionUploadResponse,
  DocumentVersionsResponse,
  GeographyLevel,
  OrganizationLevel,
} from "./types";

export interface DocumentUploadForm {
  title: string;
  description?: string;
  category_id?: string;
  geography_level?: GeographyLevel;
  constituency_id?: string;
  geography_name?: string;
  organization_level?: OrganizationLevel;
  department_id?: string;
  office_id?: string;
  file: File;
}

export const documentsApi = {
  list(skip = 0, limit = 50): Promise<DocumentListResponse> {
    return apiRequest<DocumentListResponse>("/api/v1/documents/", {
      query: { skip, limit },
    });
  },

  get(documentId: string): Promise<DocumentDetailResponse> {
    return apiRequest<DocumentDetailResponse>(`/api/v1/documents/${documentId}`);
  },

  listVersions(documentId: string): Promise<DocumentVersionsResponse> {
    return apiRequest<DocumentVersionsResponse>(`/api/v1/documents/${documentId}/versions`);
  },

  upload(input: DocumentUploadForm): Promise<DocumentUploadResponse> {
    const form = new FormData();
    form.append("title", input.title);
    if (input.description) form.append("description", input.description);
    if (input.category_id) form.append("category_id", input.category_id);
    if (input.geography_level) form.append("geography_level", input.geography_level);
    if (input.constituency_id) form.append("constituency_id", input.constituency_id);
    if (input.geography_name) form.append("geography_name", input.geography_name);
    if (input.organization_level) form.append("organization_level", input.organization_level);
    if (input.department_id) form.append("department_id", input.department_id);
    if (input.office_id) form.append("office_id", input.office_id);
    form.append("file", input.file);

    return apiRequest<DocumentUploadResponse>("/api/v1/documents/upload", {
      method: "POST",
      body: form,
      timeoutMs: 60000,
    });
  },

  uploadVersion(documentId: string, file: File): Promise<DocumentVersionUploadResponse> {
    const form = new FormData();
    form.append("file", file);
    return apiRequest<DocumentVersionUploadResponse>(`/api/v1/documents/${documentId}/versions`, {
      method: "POST",
      body: form,
      timeoutMs: 60000,
    });
  },

  downloadLatest(documentId: string) {
    return apiDownloadBlob(`/api/v1/documents/${documentId}/download`);
  },

  downloadVersion(documentId: string, versionId: string) {
    return apiDownloadBlob(`/api/v1/documents/${documentId}/versions/${versionId}/download`);
  },
};
