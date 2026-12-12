import { afterEach, describe, expect, it, vi } from "vitest";
import { officeTasksApi } from "../api/officeTasks";

const task = { id: "t-1", title: "Follow up", description: null, constituency_id: "c-1", area_id: null, department_id: null, office_id: null, assigned_to_id: null, created_by_id: "u-1", priority: "normal", status: "open", due_at: null, completed_at: null, created_at: "2026-12-11T10:00:00Z", updated_at: "2026-12-11T10:00:00Z" };

function mockResponse(body: unknown, status = 200) {
  const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("Office Tasks API contract", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("lists tasks with workflow filters and overdue flag", async () => {
    const fetchMock = mockResponse([task]);
    await expect(officeTasksApi.list({ status: "open", priority: "urgent", constituency_id: "c-1", search: "road", overdue: true, limit: 25, offset: 25 })).resolves.toEqual([task]);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/office-tasks?status=open&priority=urgent&constituency_id=c-1&search=road&overdue=true&limit=25&offset=25");
  });

  it("creates and updates a task using the documented endpoints", async () => {
    const fetchMock = mockResponse(task, 201);
    const payload = { title: "Follow up", constituency_id: "c-1", priority: "normal" as const };
    await expect(officeTasksApi.create(payload)).resolves.toEqual(task);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/office-tasks");
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("POST");
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...task, status: "in_progress" }), { status: 200, headers: { "content-type": "application/json" } }));
    await expect(officeTasksApi.update("t-1", { status: "in_progress" })).resolves.toMatchObject({ status: "in_progress" });
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/office-tasks/t-1");
    expect((fetchMock.mock.calls[1][1] as RequestInit).method).toBe("PATCH");
  });

  it("loads status and assignment histories", async () => {
    const fetchMock = mockResponse([{ id: "h-1", task_id: "t-1", actor_id: "u-1", from_status: null, to_status: "open", created_at: "2026-12-11T10:00:00Z" }]);
    await officeTasksApi.history("t-1");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/office-tasks/t-1/history");
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } }));
    await officeTasksApi.assignmentHistory("t-1");
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/office-tasks/t-1/assignment-history");
  });

  it("links and unlinks documents through the task-scoped routes", async () => {
    const fetchMock = mockResponse({ id: "link-1", task_id: "t-1", document_id: "d-1", added_by_id: "u-1", created_at: "2026-12-11T10:00:00Z" });
    await officeTasksApi.attachDocument("t-1", "d-1");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/office-tasks/t-1/documents/d-1");
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("POST");
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await officeTasksApi.detachDocument("t-1", "d-1");
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/office-tasks/t-1/documents/d-1");
    expect((fetchMock.mock.calls[1][1] as RequestInit).method).toBe("DELETE");
  });
});
