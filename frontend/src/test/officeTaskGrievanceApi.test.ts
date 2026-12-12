import { afterEach, describe, expect, it, vi } from "vitest";
import { officeTasksApi } from "../api/officeTasks";

describe("Office Task grievance-link API", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("lists task grievance links using the task-scoped endpoint", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify([]), {
      status: 200,
      headers: { "content-type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(officeTasksApi.listGrievances("task-1")).resolves.toEqual([]);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/office-tasks/task-1/grievances");
  });

  it("links and unlinks a grievance without sending narrative or contact data", async () => {
    const link = {
      id: "link-1",
      task_id: "task-1",
      grievance_id: "grievance-1",
      added_by_id: "user-1",
      created_at: "2026-12-11T10:00:00Z",
    };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(link), {
        status: 201,
        headers: { "content-type": "application/json" },
      }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(officeTasksApi.linkGrievance("task-1", "grievance-1")).resolves.toEqual(link);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/office-tasks/task-1/grievances/grievance-1");
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("POST");
    expect((fetchMock.mock.calls[0][1] as RequestInit).body).toBeUndefined();

    await officeTasksApi.unlinkGrievance("task-1", "grievance-1");
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/office-tasks/task-1/grievances/grievance-1");
    expect((fetchMock.mock.calls[1][1] as RequestInit).method).toBe("DELETE");
  });
});
