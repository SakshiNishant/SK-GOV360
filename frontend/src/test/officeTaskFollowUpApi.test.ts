import { afterEach, describe, expect, it, vi } from "vitest";
import { officeTasksApi } from "../api/officeTasks";

describe("Office Task follow-up API", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("lists follow-ups for a task", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify([]), {
      status: 200,
      headers: { "content-type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(officeTasksApi.listFollowUps("task-1")).resolves.toEqual([]);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/office-tasks/task-1/follow-ups");
  });

  it("creates a follow-up with due date and optional assignee", async () => {
    const followUp = {
      id: "follow-up-1",
      task_id: "task-1",
      due_at: "2031-02-03T10:00:00Z",
      assigned_to_id: "user-1",
      created_by_id: "user-2",
      status: "open",
      completed_at: null,
      created_at: "2031-02-01T10:00:00Z",
      updated_at: "2031-02-01T10:00:00Z",
    };
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(followUp), {
      status: 201,
      headers: { "content-type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(officeTasksApi.createFollowUp("task-1", {
      due_at: followUp.due_at,
      assigned_to_id: "user-1",
    })).resolves.toEqual(followUp);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/office-tasks/task-1/follow-ups");
    expect(JSON.parse(String((fetchMock.mock.calls[0][1] as RequestInit).body))).toEqual({
      due_at: followUp.due_at,
      assigned_to_id: "user-1",
    });
  });

  it("marks a follow-up completed or cancelled through the state endpoint", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ id: "follow-up-1", status: "completed" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ id: "follow-up-2", status: "cancelled" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }));
    vi.stubGlobal("fetch", fetchMock);

    await officeTasksApi.updateFollowUp("task-1", "follow-up-1", "completed");
    await officeTasksApi.updateFollowUp("task-1", "follow-up-2", "cancelled");
    expect(JSON.parse(String((fetchMock.mock.calls[0][1] as RequestInit).body))).toEqual({ status: "completed" });
    expect(JSON.parse(String((fetchMock.mock.calls[1][1] as RequestInit).body))).toEqual({ status: "cancelled" });
  });
});
