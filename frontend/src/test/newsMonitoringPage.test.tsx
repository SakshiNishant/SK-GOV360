import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NewsMonitoringPage } from "../pages/NewsMonitoringPage";
import { MemoryRouter } from "react-router-dom";

const mocks = vi.hoisted(() => ({
  listSources: vi.fn(), listItems: vi.fn(), createSource: vi.fn(), updateSource: vi.fn(), captureItem: vi.fn(),
  enqueueIngestion: vi.fn(), cancelIngestion: vi.fn(), constituencyList: vi.fn(), listAreas: vi.fn(),
}));

vi.mock("../api", () => ({
  newsMonitoringApi: {
    listSources: mocks.listSources, listItems: mocks.listItems, createSource: mocks.createSource,
    updateSource: mocks.updateSource, captureItem: mocks.captureItem,
    enqueueIngestion: mocks.enqueueIngestion, cancelIngestion: mocks.cancelIngestion,
  },
  constituencyApi: { list: mocks.constituencyList, listAreas: mocks.listAreas },
}));
vi.mock("../auth/AuthContext", () => ({ useAuth: () => ({ hasPermission: () => true }) }));
vi.mock("../i18n", async () => {
  const { en } = await vi.importActual<typeof import("../i18n/en")>("../i18n/en");
  return { useI18n: () => ({ t: en, language: "en" }) };
});

const source = { id: "source-1", source_type: "digital_news", name: "Nashik News", canonical_url: "https://example.org/feed.xml", language: "mr", is_active: true, created_by_id: "user-1", created_at: "2026-12-11T10:00:00Z" };
const constituency = { id: "const-1", name: "Nandgaon", code: "NANDGAON", district: "Nashik", state: "Maharashtra", description: null, is_active: true };

describe("News Monitoring RSS controls", () => {
  beforeEach(() => {
    mocks.listSources.mockResolvedValue([source]);
    mocks.listItems.mockResolvedValue([]);
    mocks.constituencyList.mockResolvedValue([constituency]);
    mocks.listAreas.mockResolvedValue([]);
    mocks.enqueueIngestion.mockResolvedValue({ job_id: "job-1", status: "queued" });
    mocks.cancelIngestion.mockResolvedValue({ job_id: "job-1", status: "cancelled" });
  });
  afterEach(() => vi.clearAllMocks());

  it("queues an RSS job for the selected source and constituency, then cancels it", async () => {
    render(<MemoryRouter><NewsMonitoringPage /></MemoryRouter>);
    const queueButton = await screen.findByRole("button", { name: "Queue RSS collection" });
    await waitFor(() => expect(mocks.listAreas).toHaveBeenCalledWith("const-1"));
    fireEvent.click(queueButton);
    await waitFor(() => expect(mocks.enqueueIngestion).toHaveBeenCalledWith("source-1", {
      constituency_id: "const-1", area_id: null,
    }));
    expect(await screen.findByText("job-1")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel queued job" }));
    await waitFor(() => expect(mocks.cancelIngestion).toHaveBeenCalledWith("job-1"));
    expect(await screen.findByText("RSS collection job cancelled.")).toBeInTheDocument();
  });
});
