import { ArrowLeft, Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, constituencyApi, type Area, type AreaType, type Constituency } from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  DataTable,
  ErrorState,
  InputField,
  LoadingState,
  Modal,
  PageHeader,
  SelectField,
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";

export function ConstituencyDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { hasPermission } = useAuth();
  const { t } = useI18n();
  const canManage = hasPermission("constituency.manage");

  const [constituency, setConstituency] = useState<Constituency | null>(null);
  const [areas, setAreas] = useState<Area[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);

  const [areaSearch, setAreaSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<string>("");

  const [modalOpen, setModalOpen] = useState(false);
  const [areaName, setAreaName] = useState("");
  const [areaCode, setAreaCode] = useState("");
  const [areaType, setAreaType] = useState<AreaType>("village");
  const [parentId, setParentId] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const [c, a] = await Promise.all([constituencyApi.get(id), constituencyApi.listAreas(id)]);
      setConstituency(c);
      setAreas(a);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [id, t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  const areaLookup = useMemo(() => {
    const map = new Map<string, Area>();
    areas.forEach((a) => map.set(a.id, a));
    return map;
  }, [areas]);

  const filteredAreas = useMemo(() => {
    const q = areaSearch.trim().toLowerCase();
    return areas.filter((a) => {
      if (typeFilter && a.area_type !== typeFilter) return false;
      if (!q) return true;
      return a.name.toLowerCase().includes(q) || a.code.toLowerCase().includes(q);
    });
  }, [areas, areaSearch, typeFilter]);

  const handleCreateArea = async (e: FormEvent) => {
    e.preventDefault();
    if (!id) return;
    setFormError(null);
    if (!areaName.trim() || !areaCode.trim()) {
      setFormError(t.common.invalidForm);
      return;
    }
    setSaving(true);
    try {
      await constituencyApi.createArea({
        constituency_id: id,
        name: areaName.trim(),
        code: areaCode.trim().toUpperCase(),
        area_type: areaType,
        parent_id: parentId || null,
      });
      setModalOpen(false);
      setAreaName("");
      setAreaCode("");
      setParentId("");
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingState />;
  if (error || !constituency) {
    return (
      <ErrorState
        description={error?.message}
        isForbidden={error?.isForbidden}
        onRetry={() => void load()}
      />
    );
  }

  const columns: ColumnDef<Area>[] = [
    {
      key: "name",
      header: t.common.name,
      render: (row) => (
        <div>
          <p className="font-medium">{row.name}</p>
          <p className="font-mono text-xs text-[var(--text-muted)]">{row.code}</p>
        </div>
      ),
    },
    {
      key: "type",
      header: t.constituency.areaType,
      render: (row) => (
        <Badge tone="info">
          {(t.constituency.areaTypes as Record<string, string>)[row.area_type] ?? row.area_type}
        </Badge>
      ),
    },
    {
      key: "parent",
      header: t.constituency.parentArea,
      render: (row) => (row.parent_id ? areaLookup.get(row.parent_id)?.name ?? row.parent_id : "—"),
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
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title={constituency.name}
        subtitle={`${constituency.code} • ${constituency.district}, ${constituency.state}`}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.constituency, to: "/constituencies" },
          { label: constituency.name },
        ]}
        actions={
          <>
            <Link to="/constituencies">
              <Button variant="outline" size="sm" icon={<ArrowLeft className="h-3.5 w-3.5" />}>
                {t.common.back}
              </Button>
            </Link>
            {canManage && (
              <Button size="sm" onClick={() => setModalOpen(true)} icon={<Plus className="h-3.5 w-3.5" />}>
                {t.constituency.newArea}
              </Button>
            )}
          </>
        }
      />

      <Card>
        <CardHeader
          title={t.constituency.areasTitle}
          action={
            <Badge tone={constituency.is_active ? "success" : "neutral"}>
              {constituency.is_active ? t.common.active : t.common.inactive}
            </Badge>
          }
        />
        <CardBody className="space-y-4">
          {constituency.description && (
            <p className="text-sm text-[var(--text-secondary)]">{constituency.description}</p>
          )}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <InputField
              label={t.common.search}
              value={areaSearch}
              onChange={(e) => setAreaSearch(e.target.value)}
            />
            <SelectField
              label={t.constituency.areaType}
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
            >
              <option value="">{t.common.all}</option>
              <option value="village">{t.constituency.areaTypes.village}</option>
              <option value="gram_panchayat">{t.constituency.areaTypes.gram_panchayat}</option>
              <option value="municipal_council">{t.constituency.areaTypes.municipal_council}</option>
              <option value="ward">{t.constituency.areaTypes.ward}</option>
              <option value="other">{t.constituency.areaTypes.other}</option>
            </SelectField>
          </div>
          <DataTable
            columns={columns}
            rows={filteredAreas}
            rowKey={(r) => r.id}
            renderMobileCard={(row) => (
              <div className="space-y-1.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-semibold">{row.name}</p>
                    <p className="font-mono text-xs text-[var(--text-muted)]">{row.code}</p>
                  </div>
                  <Badge tone="info">
                    {(t.constituency.areaTypes as Record<string, string>)[row.area_type] ?? row.area_type}
                  </Badge>
                </div>
                {row.parent_id && (
                  <p className="text-xs text-[var(--text-secondary)]">
                    {t.constituency.parentArea}: {areaLookup.get(row.parent_id)?.name ?? row.parent_id}
                  </p>
                )}
              </div>
            )}
          />
        </CardBody>
      </Card>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={t.constituency.newArea}>
        <form onSubmit={handleCreateArea} className="space-y-3.5">
          {formError && <AlertBanner tone="danger">{formError}</AlertBanner>}
          <InputField
            label={t.common.name}
            requiredMark
            value={areaName}
            onChange={(e) => setAreaName(e.target.value)}
            maxLength={200}
          />
          <InputField
            label={t.common.code}
            requiredMark
            value={areaCode}
            onChange={(e) => setAreaCode(e.target.value)}
            maxLength={50}
          />
          <SelectField
            label={t.constituency.areaType}
            value={areaType}
            onChange={(e) => setAreaType(e.target.value as AreaType)}
          >
            <option value="village">{t.constituency.areaTypes.village}</option>
            <option value="gram_panchayat">{t.constituency.areaTypes.gram_panchayat}</option>
            <option value="municipal_council">{t.constituency.areaTypes.municipal_council}</option>
            <option value="ward">{t.constituency.areaTypes.ward}</option>
            <option value="other">{t.constituency.areaTypes.other}</option>
          </SelectField>
          <SelectField
            label={t.constituency.parentArea}
            value={parentId}
            onChange={(e) => setParentId(e.target.value)}
          >
            <option value="">{t.common.none}</option>
            {areas.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} ({a.code})
              </option>
            ))}
          </SelectField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setModalOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={saving}>
              {t.common.create}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
