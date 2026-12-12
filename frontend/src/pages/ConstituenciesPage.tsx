import { Edit2, Eye, MapPin, Plus, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ApiError, constituencyApi, type Constituency } from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Badge,
  Button,
  DataTable,
  InputField,
  Modal,
  PageHeader,
  SelectField,
  TextareaField,
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";

export function ConstituenciesPage() {
  const { hasPermission } = useAuth();
  const { t } = useI18n();
  const canManage = hasPermission("constituency.manage");

  const [items, setItems] = useState<Constituency[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("all");

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Constituency | null>(null);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [district, setDistrict] = useState("");
  const [stateName, setStateName] = useState("Maharashtra");
  const [description, setDescription] = useState("");
  const [isActive, setIsActive] = useState(true);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await constituencyApi.list();
      setItems(data);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((item) => {
      if (statusFilter === "active" && !item.is_active) return false;
      if (statusFilter === "inactive" && item.is_active) return false;
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q) ||
        item.code.toLowerCase().includes(q) ||
        item.district.toLowerCase().includes(q) ||
        item.state.toLowerCase().includes(q)
      );
    });
  }, [items, search, statusFilter]);

  const openCreate = () => {
    setEditing(null);
    setName("");
    setCode("");
    setDistrict("");
    setStateName("Maharashtra");
    setDescription("");
    setIsActive(true);
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (item: Constituency) => {
    setEditing(item);
    setName(item.name);
    setCode(item.code);
    setDistrict(item.district);
    setStateName(item.state);
    setDescription(item.description ?? "");
    setIsActive(item.is_active);
    setFormError(null);
    setModalOpen(true);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!name.trim() || !district.trim() || !stateName.trim() || (!editing && !code.trim())) {
      setFormError(t.common.invalidForm);
      return;
    }
    setSaving(true);
    try {
      if (editing) {
        await constituencyApi.update(editing.id, {
          name: name.trim(),
          district: district.trim(),
          state: stateName.trim(),
          description: description.trim() || null,
          is_active: isActive,
        });
      } else {
        await constituencyApi.create({
          name: name.trim(),
          code: code.trim().toUpperCase(),
          district: district.trim(),
          state: stateName.trim(),
          description: description.trim() || null,
        });
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSaving(false);
    }
  };

  const columns: ColumnDef<Constituency>[] = [
    {
      key: "name",
      header: t.common.name,
      render: (row) => (
        <div className="space-y-0.5">
          <Link
            to={`/constituencies/${row.id}`}
            className="font-semibold text-[var(--accent-primary)] hover:underline"
          >
            {row.name}
          </Link>
          <p className="font-mono text-xs text-[var(--text-muted)]">{row.code}</p>
        </div>
      ),
    },
    {
      key: "district",
      header: t.constituency.district,
      render: (row) => row.district,
    },
    {
      key: "state",
      header: t.constituency.state,
      render: (row) => row.state,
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
      render: (row) => (
        <div className="flex items-center gap-1.5">
          <Link to={`/constituencies/${row.id}`}>
            <Button variant="ghost" size="sm" icon={<Eye className="h-3.5 w-3.5" />}>
              {t.common.viewDetails}
            </Button>
          </Link>
          {canManage && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => openEdit(row)}
              icon={<Edit2 className="h-3.5 w-3.5" />}
            >
              {t.common.edit}
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.constituency.title}
        subtitle={t.constituency.subtitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: t.nav.constituency }]}
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              icon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              {t.common.refresh}
            </Button>
            {canManage && (
              <Button size="sm" onClick={openCreate} icon={<Plus className="h-3.5 w-3.5" />}>
                {t.constituency.newConstituency}
              </Button>
            )}
          </>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <InputField
          label={t.common.search}
          placeholder={`${t.common.name}, ${t.common.code}, ${t.constituency.district}...`}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <SelectField
          label={t.common.status}
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as "all" | "active" | "inactive")}
        >
          <option value="all">{t.common.all}</option>
          <option value="active">{t.common.active}</option>
          <option value="inactive">{t.common.inactive}</option>
        </SelectField>
      </div>

      <DataTable
        columns={columns}
        rows={filtered}
        rowKey={(r) => r.id}
        loading={loading}
        error={error}
        onRetry={() => void load()}
        renderMobileCard={(row) => (
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div>
                <Link
                  to={`/constituencies/${row.id}`}
                  className="font-semibold text-[var(--accent-primary)] hover:underline"
                >
                  {row.name}
                </Link>
                <p className="font-mono text-xs text-[var(--text-muted)]">{row.code}</p>
              </div>
              <Badge tone={row.is_active ? "success" : "neutral"}>
                {row.is_active ? t.common.active : t.common.inactive}
              </Badge>
            </div>
            <div className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
              <MapPin className="h-3.5 w-3.5" />
              <span>
                {row.district}, {row.state}
              </span>
            </div>
            <div className="flex items-center gap-2 pt-1">
              <Link to={`/constituencies/${row.id}`}>
                <Button variant="outline" size="sm">
                  {t.common.viewDetails}
                </Button>
              </Link>
              {canManage && (
                <Button variant="ghost" size="sm" onClick={() => openEdit(row)}>
                  {t.common.edit}
                </Button>
              )}
            </div>
          </div>
        )}
      />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? t.constituency.editConstituency : t.constituency.newConstituency}
      >
        <form onSubmit={handleSubmit} className="space-y-3.5">
          {formError && <AlertBanner tone="danger">{formError}</AlertBanner>}

          <InputField
            label={t.common.name}
            requiredMark
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={200}
          />
          {!editing && (
            <InputField
              label={t.common.code}
              requiredMark
              hint={t.constituency.codeHint}
              value={code}
              onChange={(e) => setCode(e.target.value)}
              maxLength={50}
            />
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <InputField
              label={t.constituency.district}
              requiredMark
              value={district}
              onChange={(e) => setDistrict(e.target.value)}
              maxLength={150}
            />
            <InputField
              label={t.constituency.state}
              requiredMark
              value={stateName}
              onChange={(e) => setStateName(e.target.value)}
              maxLength={150}
            />
          </div>
          <TextareaField
            label={t.common.description}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          {editing && (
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
            <Button variant="outline" onClick={() => setModalOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={saving}>
              {editing ? t.common.save : t.common.create}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
