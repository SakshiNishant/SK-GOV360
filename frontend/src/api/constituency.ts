import { apiRequest } from "./client";
import type {
  Area,
  AreaCreate,
  Constituency,
  ConstituencyCreate,
  ConstituencyUpdate,
} from "./types";

export const constituencyApi = {
  list(): Promise<Constituency[]> {
    return apiRequest<Constituency[]>("/api/v1/constituencies");
  },

  get(constituencyId: string): Promise<Constituency> {
    return apiRequest<Constituency>(`/api/v1/constituencies/${constituencyId}`);
  },

  create(payload: ConstituencyCreate): Promise<Constituency> {
    return apiRequest<Constituency>("/api/v1/constituencies", {
      method: "POST",
      body: payload,
    });
  },

  update(constituencyId: string, payload: ConstituencyUpdate): Promise<Constituency> {
    return apiRequest<Constituency>(`/api/v1/constituencies/${constituencyId}`, {
      method: "PATCH",
      body: payload,
    });
  },

  listAreas(constituencyId: string): Promise<Area[]> {
    return apiRequest<Area[]>(`/api/v1/constituencies/${constituencyId}/areas`);
  },

  createArea(payload: AreaCreate): Promise<Area> {
    return apiRequest<Area>("/api/v1/constituencies/areas", {
      method: "POST",
      body: payload,
    });
  },
};
