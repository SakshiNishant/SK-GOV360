import { afterEach, describe, expect, it, vi } from "vitest";
import { issueMonitoringApi } from "../api/issueMonitoring";

describe("Issue Monitoring API", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("creates a new internal issue without sending inferred verification", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: "issue-1" }), { status: 201, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    await issueMonitoringApi.create({ title: "Road repair follow-up", constituency_id: "const-1", classification: "internal" });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/issues"); expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ title: "Road repair follow-up", constituency_id: "const-1", classification: "internal" });
  });
  it("links an existing office task through the issue-task association endpoint", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: "task-1" }), { status: 201, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    await issueMonitoringApi.linkTask("issue/1", "task/2");
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/issues/issue%2F1/tasks"); expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ task_id: "task/2" });
  });
  it("submits a review against the exact observation resource", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: "obs-1", assessment: "corroborates" }), { status: 200, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    await issueMonitoringApi.reviewObservation("issue/1", "obs/2", { assessment: "corroborates", reason_code: "HUMAN_REVIEW", rationale: "Reviewed a primary source and supporting record." });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/issues/issue%2F1/observations/obs%2F2/review"); expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body)).assessment).toBe("corroborates");
  });
});
