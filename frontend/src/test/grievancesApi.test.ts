import { afterEach, describe, expect, it, vi } from "vitest";
import { grievancesApi } from "../api/grievances";

const grievance = { id: "g-1", reference_code: "GRV-001", constituency_id: "c-1", area_id: null, department_id: null, assigned_to_id: null, created_by_id: "u-1", category: "water_supply", priority: "high", status: "submitted", language: "mr", channel: "office", created_at: "2026-12-11T10:00:00Z", updated_at: "2026-12-11T10:00:00Z", assigned_at: null, resolved_at: null };

function mockResponse(body: unknown, status = 200) {
  const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("Grievance API contract", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("lists cases with status, constituency and bounded pagination", async () => {
    const fetchMock = mockResponse([grievance]);
    await expect(grievancesApi.list({ constituency_id: "c-1", status: "submitted", limit: 25, offset: 50 })).resolves.toEqual([grievance]);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/grievances?constituency_id=c-1&status=submitted&limit=25&offset=50");
  });

  it("creates a grievance with citizen fields only in the authenticated request body", async () => {
    const fetchMock = mockResponse(grievance, 201);
    const payload = { constituency_id: "c-1", category: "water_supply", priority: "high" as const, language: "mr" as const, channel: "office" as const, citizen_name: "Test Citizen", citizen_mobile: "9999999999", subject: "Water issue", description: "Test case" };
    await expect(grievancesApi.create(payload)).resolves.toEqual(grievance);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/grievances");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual(payload);
  });

  it("updates workflow through PATCH", async () => {
    const updated = { ...grievance, status: "in_progress", priority: "urgent" };
    const fetchMock = mockResponse(updated);
    await expect(grievancesApi.update("g-1", { status: "in_progress", priority: "urgent" })).resolves.toEqual(updated);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/grievances/g-1");
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("PATCH");
  });

  it("fetches protected contact and narrative through separate permission-gated routes", async () => {
    const fetchMock = mockResponse({ citizen_name: "Test Citizen", citizen_mobile: null, citizen_email: null });
    await grievancesApi.getContact("g-1");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/grievances/g-1/contact");
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ subject: "Subject", description: "Narrative", resolution_summary: null }), { status: 200, headers: { "content-type": "application/json" } }));
    await expect(grievancesApi.getContent("g-1")).resolves.toMatchObject({ subject: "Subject" });
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/grievances/g-1/content");
  });
});
