import { afterEach, describe, expect, it, vi } from "vitest";
import { departmentsApi } from "../api/departments";

const office = { id: "office-1", department_id: "dept-1", constituency_id: "const-1", area_id: "area-1", name_en: "Nandgaon Office", name_mr: "??????? ????????", name_hi: null, address: "Nandgaon", public_phone: "02554-000000", public_email: null, is_active: true };

function mockResponse(body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("Department Office API", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("lists offices within the selected constituency", async () => {
    const fetchMock = mockResponse([office]);
    await expect(departmentsApi.listOffices("const-1")).resolves.toEqual([office]);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/departments/offices?constituency_id=const-1&include_inactive=false");
  });

  it("requests inactive offices only when explicitly selected", async () => {
    const fetchMock = mockResponse([office, { ...office, id: "office-2", is_active: false }]);
    await expect(departmentsApi.listOffices("const-1", true)).resolves.toHaveLength(2);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/departments/offices?constituency_id=const-1&include_inactive=true");
  });

  it("updates office contact and lifecycle fields through the scoped PATCH route", async () => {
    const updated = { ...office, name_en: "Updated Office", is_active: false };
    const fetchMock = mockResponse(updated);
    const payload = { name_en: "Updated Office", public_phone: "02554-111111", is_active: false };
    await expect(departmentsApi.updateOffice("office-1", payload)).resolves.toEqual(updated);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/departments/offices/office-1");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(String(init.body))).toEqual(payload);
  });
});
