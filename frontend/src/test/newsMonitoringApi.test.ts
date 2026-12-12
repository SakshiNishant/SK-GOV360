import { afterEach, describe, expect, it, vi } from "vitest";
import { newsMonitoringApi } from "../api/newsMonitoring";

describe("News Monitoring RSS ingestion API contract", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("enqueues a source using the backend route and constituency context", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ job_id: "job-123", status: "queued" }), {
        status: 202,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await newsMonitoringApi.enqueueIngestion("source/123", {
      constituency_id: "constituency-456",
      area_id: "area-789",
      max_attempts: 4,
    });

    expect(result).toEqual({ job_id: "job-123", status: "queued" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/news-monitoring/sources/source%2F123/ingestion-jobs");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({
      constituency_id: "constituency-456",
      area_id: "area-789",
      max_attempts: 4,
    });
  });

  it("cancels a queued job using the backend cancel route", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ job_id: "job-123", status: "cancelled" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await newsMonitoringApi.cancelIngestion("job-123");

    expect(result).toEqual({ job_id: "job-123", status: "cancelled" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/news-monitoring/ingestion-jobs/job-123/cancel");
    expect(init.method).toBe("POST");
    expect(init.body).toBeUndefined();
  });
});
