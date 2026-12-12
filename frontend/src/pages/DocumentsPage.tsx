import { Download, Eye, FileUp, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  ApiError,
  constituencyApi,
  departmentsApi,
  documentsApi,
  type Constituency,
  type Department,
  type DocumentItem,
  type GeographyLevel,
  type OrganizationLevel,
} from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Button,
  DataTable,
  InputField,
  Modal,
  OffsetPagination,
  PageHeader,
  SelectField,
  StatusBadge,
  TextareaField,
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatDateTime, localizedDepartmentName } from "../utils/format";

const LIMIT = 25;

function triggerBlobDownload(blob: Blob, fallbackName: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function DocumentsPage() {
  const { profile, hasPermission } = useAuth();
  const { language, t } = useI18n();
  const canManage = hasPermission("documents.manage");

  const [items, setItems] = useState<DocumentItem[]>([]);
  const [skip, setSkip] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const [constituencies, setConstituencies] = useState<Constituency[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);

  // Upload modal
  const [uploadOpen, setUploadOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [geoLevel, setGeoLevel] = useState<GeographyLevel | "">("");
  const [geoConstituencyId, setGeoConstituencyId] = useState("");
  const [geoName, setGeoName] = useState("");
  const [orgLevel, setOrgLevel] = useState<OrganizationLevel | "">("");
  const [orgDeptId, setOrgDeptId] = useState("");
  const [orgOfficeId, setOrgOfficeId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await documentsApi.list(skip, LIMIT);
      setItems(res.items);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.detail, isForbidden: err.status === 403 });
      } else {
        setError({ message: t.common.errorTitle });
      }
    } finally {
      setLoading(false);
    }
  }, [skip, t.common.errorTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (hasPermission("constituency.view")) {
      constituencyApi.list().then(setConstituencies).catch(() => {});
    }
    if (hasPermission("departments.view")) {
      departmentsApi.list(false).then(setDepartments).catch(() => {});
    }
  }, [hasPermission]);

  const handleDownload = async (doc: DocumentItem) => {
    setDownloadError(null);
    try {
      const { blob, filename } = await documentsApi.downloadLatest(doc.id);
      triggerBlobDownload(blob, filename ?? `${doc.title}`);
    } catch (err) {
      setDownloadError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!title.trim() || !file) {
      setFormError(t.common.invalidForm);
      return;
    }
    const lowerName = file.name.toLowerCase();
    if (!lowerName.endsWith(".pdf") && !lowerName.endsWith(".docx")) {
      setFormError(t.documents.invalidFileType);
      return;
    }
    if (!profile?.user.is_super_admin && !geoLevel && !orgLevel) {
      setFormError(t.documents.scopeRequiredHint);
      return;
    }

    setUploading(true);
    try {
      await documentsApi.upload({
        title: title.trim(),
        description: description.trim() || undefined,
        category_id: categoryId.trim() || undefined,
        geography_level: geoLevel || undefined,
        constituency_id: geoLevel === "constituency" ? geoConstituencyId.trim() : undefined,
        geography_name:
          geoLevel === "district" || geoLevel === "state" ? geoName.trim() : undefined,
        organization_level: orgLevel || undefined,
        department_id: orgLevel === "department" ? orgDeptId.trim() : undefined,
        office_id: orgLevel === "office" ? orgOfficeId.trim() : undefined,
        file,
      });
      setUploadOpen(false);
      setSkip(0);
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setUploading(false);
    }
  };

  const columns: ColumnDef<DocumentItem>[] = [
    {
      key: "title",
      header: t.documents.docTitle,
      render: (row) => (
        <div className="space-y-0.5">
          <Link
            to={`/documents/${row.id}`}
            className="font-semibold text-[var(--accent-primary)] hover:underline"
          >
            {row.title}
          </Link>
          {row.description && (
            <p className="line-clamp-1 text-xs text-[var(--text-muted)]">{row.description}</p>
          )}
        </div>
      ),
    },
    {
      key: "status",
      header: t.common.status,
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "language",
      header: t.common.languageLabel,
      render: (row) => <span className="text-xs uppercase">{row.language}</span>,
    },
    {
      key: "created",
      header: t.common.createdAt,
      render: (row) => (
        <span className="text-xs text-[var(--text-secondary)]">
          {formatDateTime(row.created_at, language)}
        </span>
      ),
    },
    {
      key: "actions",
      header: t.common.actions,
      render: (row) => (
        <div className="flex items-center gap-1.5">
          <Link to={`/documents/${row.id}`}>
            <Button variant="ghost" size="sm" icon={<Eye className="h-3.5 w-3.5" />}>
              {t.common.viewDetails}
            </Button>
          </Link>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleDownload(row)}
            icon={<Download className="h-3.5 w-3.5" />}
          >
            {t.documents.downloadVersion}
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.documents.title}
        subtitle={t.documents.subtitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: t.nav.documents }]}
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
              <Button
                size="sm"
                icon={<FileUp className="h-3.5 w-3.5" />}
                onClick={() => {
                  setTitle("");
                  setDescription("");
                  setCategoryId("");
                  setGeoLevel("");
                  setGeoConstituencyId(constituencies[0]?.id ?? "");
                  setGeoName("");
                  setOrgLevel("");
                  setOrgDeptId("");
                  setOrgOfficeId("");
                  setFile(null);
                  setFormError(null);
                  setUploadOpen(true);
                }}
              >
                {t.documents.uploadDocument}
              </Button>
            )}
          </>
        }
      />

      {downloadError && <AlertBanner tone="danger">{downloadError}</AlertBanner>}

      <DataTable
        columns={columns}
        rows={items}
        rowKey={(r) => r.id}
        loading={loading}
        error={error}
        onRetry={() => void load()}
        renderMobileCard={(row) => (
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <Link
                to={`/documents/${row.id}`}
                className="font-semibold text-[var(--accent-primary)] hover:underline"
              >
                {row.title}
              </Link>
              <StatusBadge status={row.status} />
            </div>
            <div className="flex items-center justify-between text-xs text-[var(--text-muted)]">
              <span className="uppercase">{row.language}</span>
              <span>{formatDateTime(row.created_at, language)}</span>
            </div>
            <div className="flex gap-2 pt-1">
              <Link to={`/documents/${row.id}`} className="flex-1">
                <Button variant="outline" size="sm" className="w-full">
                  {t.common.viewDetails}
                </Button>
              </Link>
              <Button variant="secondary" size="sm" onClick={() => void handleDownload(row)}>
                {t.documents.downloadVersion}
              </Button>
            </div>
          </div>
        )}
      />

      <OffsetPagination offset={skip} limit={LIMIT} itemCount={items.length} onChange={setSkip} />

      <Modal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        title={t.documents.uploadDocument}
        size="lg"
      >
        <form onSubmit={handleUpload} className="space-y-3.5">
          {formError && <AlertBanner tone="danger">{formError}</AlertBanner>}

          <InputField
            label={t.documents.docTitle}
            requiredMark
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={300}
          />
          <TextareaField
            label={t.common.description}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          <InputField
            label={t.documents.categoryId}
            placeholder="UUID"
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value)}
          />

          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 space-y-3">
            <p className="text-xs font-semibold text-[var(--text-secondary)]">
              {t.documents.scopeSection}
            </p>
            <p className="text-[11px] text-[var(--text-muted)]">{t.documents.scopeRequiredHint}</p>

            <div className="grid gap-3 sm:grid-cols-2">
              <SelectField
                label={t.documents.geographyLevel}
                value={geoLevel}
                onChange={(e) => setGeoLevel(e.target.value as GeographyLevel | "")}
              >
                <option value="">{t.common.none}</option>
                <option value="constituency">{t.nav.constituency}</option>
                <option value="district">{t.constituency.district}</option>
                <option value="state">{t.constituency.state}</option>
              </SelectField>

              {geoLevel === "constituency" &&
                (constituencies.length > 0 ? (
                  <SelectField
                    label={t.nav.constituency}
                    requiredMark
                    value={geoConstituencyId}
                    onChange={(e) => setGeoConstituencyId(e.target.value)}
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
                    value={geoConstituencyId}
                    onChange={(e) => setGeoConstituencyId(e.target.value)}
                  />
                ))}

              {(geoLevel === "district" || geoLevel === "state") && (
                <InputField
                  label={t.documents.geographyName}
                  requiredMark
                  value={geoName}
                  onChange={(e) => setGeoName(e.target.value)}
                />
              )}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <SelectField
                label={t.documents.organizationLevel}
                value={orgLevel}
                onChange={(e) => setOrgLevel(e.target.value as OrganizationLevel | "")}
              >
                <option value="">{t.common.none}</option>
                <option value="department">{t.nav.departments}</option>
                <option value="office">{t.officeTasks.office}</option>
              </SelectField>

              {orgLevel === "department" &&
                (departments.length > 0 ? (
                  <SelectField
                    label={t.nav.departments}
                    requiredMark
                    value={orgDeptId}
                    onChange={(e) => setOrgDeptId(e.target.value)}
                  >
                    <option value="">{t.common.selectOption}</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {localizedDepartmentName(d, language)}
                      </option>
                    ))}
                  </SelectField>
                ) : (
                  <InputField
                    label={`${t.nav.departments} UUID`}
                    requiredMark
                    value={orgDeptId}
                    onChange={(e) => setOrgDeptId(e.target.value)}
                  />
                ))}

              {orgLevel === "office" && (
                <InputField
                  label={`${t.officeTasks.office} UUID`}
                  requiredMark
                  value={orgOfficeId}
                  onChange={(e) => setOrgOfficeId(e.target.value)}
                />
              )}
            </div>
          </div>

          <div className="space-y-1">
            <label htmlFor="doc-upload-file" className="block text-xs font-medium text-[var(--text-secondary)]">
              {t.documents.file} <span className="text-red-600">*</span>
            </label>
            <input
              id="doc-upload-file"
              type="file"
              accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 text-xs text-[var(--text-primary)] file:mr-3 file:rounded-md file:border-0 file:bg-[var(--accent-soft)] file:px-2.5 file:py-1 file:text-xs file:font-medium file:text-[var(--accent-primary)]"
            />
            <p className="text-xs text-[var(--text-muted)]">{t.documents.selectFile}</p>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setUploadOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={uploading}>
              {t.documents.uploadDocument}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
