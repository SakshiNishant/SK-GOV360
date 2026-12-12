import { apiRequest } from "./client";
import type {
  Department,
  DepartmentCreate,
  DepartmentOffice,
  DepartmentOfficeCreate,
  DepartmentOfficeUpdate,
  DepartmentUpdate,
} from "./types";

export const departmentsApi = {
  list(includeInactive = false): Promise<Department[]> {
    return apiRequest<Department[]>("/api/v1/departments", {
      query: { include_inactive: includeInactive },
    });
  },

  get(departmentId: string): Promise<Department> {
    return apiRequest<Department>(`/api/v1/departments/${departmentId}`);
  },

  create(payload: DepartmentCreate): Promise<Department> {
    return apiRequest<Department>("/api/v1/departments", {
      method: "POST",
      body: payload,
    });
  },

  update(departmentId: string, payload: DepartmentUpdate): Promise<Department> {
    return apiRequest<Department>(`/api/v1/departments/${departmentId}`, {
      method: "PATCH",
      body: payload,
    });
  },

  listOffices(constituencyId: string, includeInactive = false): Promise<DepartmentOffice[]> {
    return apiRequest<DepartmentOffice[]>("/api/v1/departments/offices", {
      query: { constituency_id: constituencyId, include_inactive: includeInactive },
    });
  },

  createOffice(payload: DepartmentOfficeCreate): Promise<DepartmentOffice> {
    return apiRequest<DepartmentOffice>("/api/v1/departments/offices", {
      method: "POST",
      body: payload,
    });
  },

  updateOffice(officeId: string, payload: DepartmentOfficeUpdate): Promise<DepartmentOffice> {
    return apiRequest<DepartmentOffice>(`/api/v1/departments/offices/${officeId}`, {
      method: "PATCH",
      body: payload,
    });
  },
};
