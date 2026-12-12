import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest, configureApiAuth } from "../api/client";

describe("API Client", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    configureApiAuth({
      getToken: () => "test-jwt-token",
      onUnauthorized: vi.fn(),
    });
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it("attaches Authorization header and serializes query params", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    globalThis.fetch = fetchMock;

    const res = await apiRequest<{ ok: boolean }>("/api/v1/grievances", {
      query: { status: "submitted", limit: 25, empty: "" },
    });

    expect(res).toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/grievances?status=submitted&limit=25");
    expect((init.headers as Headers).get("Authorization")).toBe("Bearer test-jwt-token");
  });

  it("triggers onUnauthorized callback on 401 and normalizes FastAPI 422 validation errors", async () => {
    const onUnauthorized = vi.fn();
    configureApiAuth({ getToken: () => "expired", onUnauthorized });

    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Invalid or expired authentication token" }), {
        status: 401,
        headers: { "content-type": "application/json" },
      }),
    );

    await expect(apiRequest("/api/v1/auth/me")).rejects.toMatchObject({
      status: 401,
      detail: "Invalid or expired authentication token",
    });
    expect(onUnauthorized).toHaveBeenCalledTimes(1);

    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: [{ loc: ["body", "title"], msg: "Field must not be blank", type: "value_error" }],
        }),
        { status: 422, headers: { "content-type": "application/json" } },
      ),
    );

    try {
      await apiRequest("/api/v1/office-tasks", { method: "POST", body: { title: "" } });
      expect.unreachable();
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      const apiErr = err as ApiError;
      expect(apiErr.status).toBe(422);
      expect(apiErr.validationErrors).toHaveLength(1);
      expect(apiErr.detail).toContain("Field must not be blank");
    }
  });

  it("retries safe GET once on 503 but never retries POST", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Temporary outage" }), {
          status: 503,
          headers: { "content-type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify([{ id: "1" }]), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      );
    globalThis.fetch = fetchMock;

    const data = await apiRequest<Array<{ id: string }>>("/api/v1/constituencies");
    expect(data).toEqual([{ id: "1" }]);
    expect(fetchMock).toHaveBeenCalledTimes(2);

    const postMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Service unavailable" }), {
        status: 503,
        headers: { "content-type": "application/json" },
      }),
    );
    globalThis.fetch = postMock;

    await expect(apiRequest("/api/v1/grievances", { method: "POST", body: {} })).rejects.toMatchObject({
      status: 503,
    });
    expect(postMock).toHaveBeenCalledTimes(1);
  });

  it("parses Retry-After header on 429 rate-limit responses", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Too many login attempts" }), {
        status: 429,
        headers: { "content-type": "application/json", "Retry-After": "120" },
      }),
    );

    await expect(
      apiRequest("/api/v1/auth/login", {
        method: "POST",
        body: { identity: "admin", password: "wrong" },
        skipAuth: true,
      }),
    ).rejects.toMatchObject({
      status: 429,
      retryAfterSeconds: 120,
    });
  });
});
