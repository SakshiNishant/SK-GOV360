import { Building2, Edit2, Plus, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  ApiError,
  constituencyApi,
  departmentsApi,
  type Area,
  type Constituency,
  type Department,
  type DepartmentOffice,
} from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  DataTable,
  InputField,
  Modal,
  PageHeader,
  SelectField,
  TextareaField,
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";
import { localizedDepartmentName } from "../utils/format";

export function DepartmentsPage() {
  const { hasPermission } = useAuth();
  const { language, t } = useI18n();
  const canManage = hasPermission("departments.manage");
  const canViewConstituency = hasPermission("constituency.view");

  const [departments, setDepartments] = useState<Department[]>([]);
  const [includeInactive, setIncludeInactive] = useState(false);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  // Offices lookup
  const [constituencies, setConstituencies] = useState<Constituency[]>([]);
  const [selectedConstituencyId, setSelectedConstituencyId] = useState("");
  const [offices, setOffices] = useState<DepartmentOffice[]>([]);
  const [includeInactiveOffices, setIncludeInactiveOffices] = useState(false);
  const [officesLoading, setOfficesLoading] = useState(false);
  const [officesError, setOfficesError] = useState<string | null>(null);
  const [areasForOffice, setAreasForOffice] = useState<Area[]>([]);

  // Department Modal
  const [deptModalOpen, setDeptModalOpen] = useState(false);
  const [editingDept, setEditingDept] = useState<Department | null>(null);
  const [code, setCode] = useState("");
  const [nameEn, setNameEn] = useState("");
  const [nameMr, setNameMr] = useState("");
  const [nameHi, setNameHi] = useState("");
  const [departmentType, setDepartmentType] = useState("government");
  const [parentId, setParentId] = useState("");
  const [description, setDescription] = useState("");
  const [isActive, setIsActive] = useState(true);
  const [deptFormError, setDeptFormError] = useState<string | null>(null);
  const [savingDept, setSavingDept] = useState(false);

  // Office Modal
  const [officeModalOpen, setOfficeModalOpen] = useState(false);
  const [editingOffice, setEditingOffice] = useState<DepartmentOffice | null>(null);
  const [officeIsActive, setOfficeIsActive] = useState(true);
  const [officeDeptId, setOfficeDeptId] = useState("");
  const [officeConstId, setOfficeConstId] = useState("");
  const [officeAreaId, setOfficeAreaId] = useState("");
  const [officeNameEn, setOfficeNameEn] = useState("");
  const [officeNameMr, setOfficeNameMr] = useState("");
  const [officeNameHi, setOfficeNameHi] = useState("");
  const [officeAddress, setOfficeAddress] = useState("");
  const [officePhone, setOfficePhone] = useState("");
  const [officeEmail, setOfficeEmail] = useState("");
  const [officeFormError, setOfficeFormError] = useState<string | null>(null);
  const [savingOffice, setSavingOffice] = useState(false);

  const loadDepartments = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await departmentsApi.list(includeInactive);
      setDepartments(list);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [includeInactive, t.common.errorTitle]);

  useEffect(() => {
    void loadDepartments();
  }, [loadDepartments]);

  useEffect(() => {
    if (!canViewConstituency) return;
    constituencyApi
      .list()
      .then((list) => {
        setConstituencies(list);
        if (list.length > 0) {
          setSelectedConstituencyId((prev) => prev || list[0].id);
        }
      })
      .catch(() => {
        // Handled cleanly if constituency scope is unavailable
      });
  }, [canViewConstituency]);

  const loadOffices = useCallback(async (constituencyId: string) => {
    if (!constituencyId) {
      setOffices([]);
      return;
    }
    setOfficesLoading(true);
    setOfficesError(null);
    try {
      const list = await departmentsApi.listOffices(constituencyId, includeInactiveOffices);
      setOffices(list);
    } catch (err) {
      setOfficesError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setOfficesLoading(false);
    }
  }, [includeInactiveOffices, t.common.errorTitle]);

  useEffect(() => {
    if (selectedConstituencyId) {
      void loadOffices(selectedConstituencyId);
    }
  }, [selectedConstituencyId, loadOffices]);

  useEffect(() => {
    if (!officeConstId || !canViewConstituency) {
      setAreasForOffice([]);
      return;
    }
    constituencyApi
      .listAreas(officeConstId)
      .then(setAreasForOffice)
      .catch(() => setAreasForOffice([]));
  }, [officeConstId, canViewConstituency]);

  const deptMap = useMemo(() => {
    const map = new Map<string, Department>();
    departments.forEach((d) => map.set(d.id, d));
    return map;
  }, [departments]);

  const filteredDepts = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return departments;
    return departments.filter(
      (d) =>
        d.name_en.toLowerCase().includes(q) ||
        (d.name_mr ?? "").toLowerCase().includes(q) ||
        (d.name_hi ?? "").toLowerCase().includes(q) ||
        d.code.toLowerCase().includes(q) ||
        d.department_type.toLowerCase().includes(q),
    );
  }, [departments, search]);

  const openCreateDept = () => {
    setEditingDept(null);
    setCode("");
    setNameEn("");
    setNameMr("");
    setNameHi("");
    setDepartmentType("government");
    setParentId("");
    setDescription("");
    setIsActive(true);
    setDeptFormError(null);
    setDeptModalOpen(true);
  };

  const openEditDept = (dept: Department) => {
    setEditingDept(dept);
    setCode(dept.code);
    setNameEn(dept.name_en);
    setNameMr(dept.name_mr ?? "");
    setNameHi(dept.name_hi ?? "");
    setDepartmentType(dept.department_type);
    setParentId(dept.parent_id ?? "");
    setDescription(dept.description ?? "");
    setIsActive(dept.is_active);
    setDeptFormError(null);
    setDeptModalOpen(true);
  };

  const handleSaveDept = async (e: FormEvent) => {
    e.preventDefault();
    setDeptFormError(null);
    if (!nameEn.trim() || !departmentType.trim() || (!editingDept && !code.trim())) {
      setDeptFormError(t.common.invalidForm);
      return;
    }
    setSavingDept(true);
    try {
      if (editingDept) {
        await departmentsApi.update(editingDept.id, {
          name_en: nameEn.trim(),
          name_mr: nameMr.trim() || null,
          name_hi: nameHi.trim() || null,
          department_type: departmentType.trim(),
          parent_id: parentId || null,
          description: description.trim() || null,
          is_active: isActive,
        });
      } else {
        await departmentsApi.create({
          code: code.trim().toUpperCase(),
          name_en: nameEn.trim(),
          name_mr: nameMr.trim() || null,
          name_hi: nameHi.trim() || null,
          department_type: departmentType.trim(),
          parent_id: parentId || null,
          description: description.trim() || null,
        });
      }
      setDeptModalOpen(false);
      await loadDepartments();
    } catch (err) {
      setDeptFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSavingDept(false);
    }
  };

  const openCreateOffice = () => {
    setEditingOffice(null);
    setOfficeIsActive(true);
    setOfficeDeptId(departments.find((department) => department.is_active)?.id ?? "");
    setOfficeConstId(selectedConstituencyId || constituencies[0]?.id || "");
    setOfficeAreaId("");
    setOfficeNameEn("");
    setOfficeNameMr("");
    setOfficeNameHi("");
    setOfficeAddress("");
    setOfficePhone("");
    setOfficeEmail("");
    setOfficeFormError(null);
    setOfficeModalOpen(true);
  };

  const openEditOffice = (office: DepartmentOffice) => {
    setEditingOffice(office);
    setOfficeIsActive(office.is_active);
    setOfficeDeptId(office.department_id);
    setOfficeConstId(office.constituency_id);
    setOfficeAreaId(office.area_id ?? "");
    setOfficeNameEn(office.name_en);
    setOfficeNameMr(office.name_mr ?? "");
    setOfficeNameHi(office.name_hi ?? "");
    setOfficeAddress(office.address ?? "");
    setOfficePhone(office.public_phone ?? "");
    setOfficeEmail(office.public_email ?? "");
    setOfficeFormError(null);
    setOfficeModalOpen(true);
  };

  const handleSaveOffice = async (e: FormEvent) => {
    e.preventDefault();
    setOfficeFormError(null);
    if (!officeDeptId || !officeConstId || !officeNameEn.trim()) {
      setOfficeFormError(t.common.invalidForm);
      return;
    }
    setSavingOffice(true);
    try {
      if (editingOffice) {
        await departmentsApi.updateOffice(editingOffice.id, {
          name_en: officeNameEn.trim(),
          name_mr: officeNameMr.trim() || null,
          name_hi: officeNameHi.trim() || null,
          address: officeAddress.trim() || null,
          public_phone: officePhone.trim() || null,
          public_email: officeEmail.trim() || null,
          is_active: officeIsActive,
        });
      } else {
        await departmentsApi.createOffice({
          department_id: officeDeptId,
          constituency_id: officeConstId,
          area_id: officeAreaId || null,
          name_en: officeNameEn.trim(),
          name_mr: officeNameMr.trim() || null,
          name_hi: officeNameHi.trim() || null,
          address: officeAddress.trim() || null,
          public_phone: officePhone.trim() || null,
          public_email: officeEmail.trim() || null,
        });
      }
      setOfficeModalOpen(false);
      if (officeConstId === selectedConstituencyId) {
        await loadOffices(officeConstId);
      } else {
        setSelectedConstituencyId(officeConstId);
      }
    } catch (err) {
      setOfficeFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSavingOffice(false);
    }
  };

  const deptColumns: ColumnDef<Department>[] = [
    {
      key: "name",
      header: t.common.name,
      render: (row) => (
        <div className="space-y-0.5">
          <p className="font-semibold">{localizedDepartmentName(row, language)}</p>
          <p className="font-mono text-xs text-[var(--text-muted)]">{row.code}</p>
        </div>
      ),
    },
    {
      key: "type",
      header: t.departments.departmentType,
      render: (row) => <Badge tone="info">{row.department_type}</Badge>,
    },
    {
      key: "parent",
      header: t.departments.parentDepartment,
      render: (row) =>
        row.parent_id ? (deptMap.get(row.parent_id)?.name_en ?? row.parent_id) : "—",
    },
    {
      key: "status",
      header: t.common.status,
      render: (row) => (
        <Badge tone={row.is_active ? "success" : "neutral"}>
          {row.is_active ? t.common.active : t.common.inactive}
        </Badge>
      ),
    },
    {
      key: "actions",
      header: t.common.actions,
      render: (row) =>
        canManage ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => openEditDept(row)}
            icon={<Edit2 className="h-3.5 w-3.5" />}
          >
            {t.common.edit}
          </Button>
        ) : null,
    },
  ];

  const officeColumns: ColumnDef<DepartmentOffice>[] = [
    {
      key: "name",
      header: t.common.name,
      render: (row) => (
        <div>
          <p className="font-medium">{localizedDepartmentName(row, language)}</p>
          {row.address && <p className="text-xs text-[var(--text-muted)]">{row.address}</p>}
        </div>
      ),
    },
    {
      key: "department",
      header: t.nav.departments,
      render: (row) => deptMap.get(row.department_id)?.name_en ?? row.department_id,
    },
    {
      key: "contact",
      header: t.departments.publicPhone,
      render: (row) => (
        <div className="text-xs">
          <p>{row.public_phone || "—"}</p>
          <p className="text-[var(--text-muted)]">{row.public_email || ""}</p>
        </div>
      ),
    },
    {
      key: "status",
      header: t.common.status,
      render: (row) => (
        <Badge tone={row.is_active ? "success" : "neutral"}>
          {row.is_active ? t.common.active : t.common.inactive}
        </Badge>
      ),
    },
    {
      key: "actions",
      header: t.common.actions,
      render: (row) => canManage ? (
        <Button variant="ghost" size="sm" onClick={() => openEditOffice(row)} icon={<Edit2 className="h-3.5 w-3.5" />}>
          {t.common.edit}
        </Button>
      ) : null,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.departments.title}
        subtitle={t.departments.subtitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: t.nav.departments }]}
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadDepartments()}
              icon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              {t.common.refresh}
            </Button>
            {canManage && (
              <Button size="sm" onClick={openCreateDept} icon={<Plus className="h-3.5 w-3.5" />}>
                {t.departments.newDepartment}
              </Button>
            )}
          </>
        }
      />

      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[240px] flex-1">
          <InputField
            label={t.common.search}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={`${t.common.name}, ${t.common.code}...`}
          />
        </div>
        <label className="flex h-9 items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[var(--text-secondary)] cursor-pointer">
          <input
            type="checkbox"
            checked={includeInactive}
            onChange={(e) => setIncludeInactive(e.target.checked)}
          />
          <span>{t.departments.includeInactive}</span>
        </label>
      </div>

      <DataTable
        columns={deptColumns}
        rows={filteredDepts}
        rowKey={(r) => r.id}
        loading={loading}
        error={error}
        onRetry={() => void loadDepartments()}
        renderMobileCard={(row) => (
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="font-semibold">{localizedDepartmentName(row, language)}</p>
                <p className="font-mono text-xs text-[var(--text-muted)]">{row.code}</p>
              </div>
              <Badge tone={row.is_active ? "success" : "neutral"}>
                {row.is_active ? t.common.active : t.common.inactive}
              </Badge>
            </div>
            <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
              <span>{row.department_type}</span>
              {canManage && (
                <Button variant="ghost" size="sm" onClick={() => openEditDept(row)}>
                  {t.common.edit}
                </Button>
              )}
            </div>
          </div>
        )}
      />

      {/* Department Offices Section */}
      <Card>
        <CardHeader
          title={t.departments.officesTitle}
          subtitle={t.departments.selectConstituencyForOffices}
          action={
            canManage && (
              <Button
                variant="outline"
                size="sm"
                icon={<Plus className="h-3.5 w-3.5" />}
                onClick={openCreateOffice}
              >
                {t.departments.newOffice}
              </Button>
            )
          }
        />
        <CardBody className="space-y-4">
          <AlertBanner tone="info">{t.departments.officeLifecycleNote}</AlertBanner>
          {canManage && (
            <label className="inline-flex items-center gap-2 text-xs font-medium text-[var(--text-secondary)] cursor-pointer">
              <input type="checkbox" checked={includeInactiveOffices} onChange={(e) => setIncludeInactiveOffices(e.target.checked)} />
              <span>{t.departments.includeInactive}</span>
            </label>
          )}

          <div className="max-w-sm">
            {constituencies.length > 0 ? (
              <SelectField
                label={t.nav.constituency}
                value={selectedConstituencyId}
                onChange={(e) => setSelectedConstituencyId(e.target.value)}
              >
                <option value="">{t.common.selectOption}</option>
                {constituencies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.code})
                  </option>
                ))}
              </SelectField>
            ) : (
              <InputField
                label={`${t.nav.constituency} UUID`}
                value={selectedConstituencyId}
                onChange={(e) => setSelectedConstituencyId(e.target.value)}
                placeholder="UUID"
              />
            )}
          </div>

          {selectedConstituencyId && (
            <DataTable
              columns={officeColumns}
              rows={offices}
              rowKey={(r) => r.id}
              loading={officesLoading}
              error={officesError ? { message: officesError } : null}
              onRetry={() => void loadOffices(selectedConstituencyId)}
              renderMobileCard={(row) => (
                <div className="space-y-1">
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-semibold">{localizedDepartmentName(row, language)}</p>
                    <Building2 className="h-4 w-4 text-[var(--text-muted)]" />
                  </div>
                  <p className="text-xs text-[var(--text-secondary)]">
                    {deptMap.get(row.department_id)?.name_en ?? row.department_id}
                  </p>
                  {row.public_phone && <p className="text-xs">{row.public_phone}</p>}
                  {canManage && <Button variant="ghost" size="sm" onClick={() => openEditOffice(row)}>{t.common.edit}</Button>}
                </div>
              )}
            />
          )}
        </CardBody>
      </Card>

      {/* Department Modal */}
      <Modal
        open={deptModalOpen}
        onClose={() => setDeptModalOpen(false)}
        title={editingDept ? t.departments.editDepartment : t.departments.newDepartment}
      >
        <form onSubmit={handleSaveDept} className="space-y-3.5">
          {deptFormError && <AlertBanner tone="danger">{deptFormError}</AlertBanner>}
          {!editingDept && (
            <InputField
              label={t.common.code}
              requiredMark
              value={code}
              onChange={(e) => setCode(e.target.value)}
              maxLength={60}
            />
          )}
          <InputField
            label={t.departments.nameEn}
            requiredMark
            value={nameEn}
            onChange={(e) => setNameEn(e.target.value)}
            maxLength={200}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <InputField
              label={t.departments.nameMr}
              value={nameMr}
              onChange={(e) => setNameMr(e.target.value)}
              maxLength={200}
            />
            <InputField
              label={t.departments.nameHi}
              value={nameHi}
              onChange={(e) => setNameHi(e.target.value)}
              maxLength={200}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <InputField
              label={t.departments.departmentType}
              requiredMark
              value={departmentType}
              onChange={(e) => setDepartmentType(e.target.value)}
              maxLength={40}
            />
            <SelectField
              label={t.departments.parentDepartment}
              value={parentId}
              onChange={(e) => setParentId(e.target.value)}
            >
              <option value="">{t.common.none}</option>
              {departments
                .filter((d) => d.id !== editingDept?.id)
                .map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name_en} ({d.code})
                  </option>
                ))}
            </SelectField>
          </div>
          <TextareaField
            label={t.common.description}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          {editingDept && (
            <SelectField
              label={t.common.status}
              value={isActive ? "true" : "false"}
              onChange={(e) => setIsActive(e.target.value === "true")}
            >
              <option value="true">{t.common.active}</option>
              <option value="false">{t.common.inactive}</option>
            </SelectField>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setDeptModalOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={savingDept}>
              {editingDept ? t.common.save : t.common.create}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Office Modal */}
      <Modal
        open={officeModalOpen}
        onClose={() => setOfficeModalOpen(false)}
        title={editingOffice ? t.common.edit + " ? " + t.departments.officesTitle : t.departments.newOffice}
      >
        <form onSubmit={handleSaveOffice} className="space-y-3.5">
          {officeFormError && <AlertBanner tone="danger">{officeFormError}</AlertBanner>}
          {!editingOffice && <SelectField
            label={t.nav.departments}
            requiredMark
            value={officeDeptId}
            onChange={(e) => setOfficeDeptId(e.target.value)}
          >
            <option value="">{t.common.selectOption}</option>
            {departments
              .filter((d) => d.is_active)
              .map((d) => (
                <option key={d.id} value={d.id}>
                  {localizedDepartmentName(d, language)}
                </option>
              ))}
          </SelectField>}

          {!editingOffice && (constituencies.length > 0 ? (
            <SelectField
              label={t.nav.constituency}
              requiredMark
              value={officeConstId}
              onChange={(e) => setOfficeConstId(e.target.value)}
            >
              <option value="">{t.common.selectOption}</option>
              {constituencies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </SelectField>
          ) : (
            <InputField
              label={`${t.nav.constituency} UUID`}
              requiredMark
              value={officeConstId}
              onChange={(e) => setOfficeConstId(e.target.value)}
            />
          ))}

          {!editingOffice && areasForOffice.length > 0 && (
            <SelectField
              label={t.departments.area}
              value={officeAreaId}
              onChange={(e) => setOfficeAreaId(e.target.value)}
            >
              <option value="">{t.common.none}</option>
              {areasForOffice.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </SelectField>
          )}

          <InputField
            label={t.departments.nameEn}
            requiredMark
            value={officeNameEn}
            onChange={(e) => setOfficeNameEn(e.target.value)}
            maxLength={200}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <InputField
              label={t.departments.nameMr}
              value={officeNameMr}
              onChange={(e) => setOfficeNameMr(e.target.value)}
            />
            <InputField
              label={t.departments.nameHi}
              value={officeNameHi}
              onChange={(e) => setOfficeNameHi(e.target.value)}
            />
          </div>
          <TextareaField
            label={t.departments.address}
            value={officeAddress}
            onChange={(e) => setOfficeAddress(e.target.value)}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <InputField
              label={t.departments.publicPhone}
              value={officePhone}
              onChange={(e) => setOfficePhone(e.target.value)}
              maxLength={30}
            />
            <InputField
              label={t.departments.publicEmail}
              type="email"
              value={officeEmail}
              onChange={(e) => setOfficeEmail(e.target.value)}
              maxLength={255}
            />
          </div>
          {editingOffice && (
            <SelectField label={t.common.status} value={officeIsActive ? "true" : "false"} onChange={(e) => setOfficeIsActive(e.target.value === "true")}>
              <option value="true">{t.common.active}</option>
              <option value="false">{t.common.inactive}</option>
            </SelectField>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setOfficeModalOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={savingOffice}>
              {editingOffice ? t.common.save : t.common.create}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
