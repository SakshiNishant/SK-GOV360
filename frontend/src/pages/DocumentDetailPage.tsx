import { ArrowLeft, Download, FileUp } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ApiError,
  documentsApi,
  type DocumentItem,
  type DocumentVersionItem,
} from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Button,
  Card,
  CardBody,
  CardHeader,
  DataTable,
  ErrorState,
  LoadingState,
  Modal,
  PageHeader,
  StatusBadge,
  type ColumnDef,
} from "../components/ui";
import { useI18n } from "../i18n";
import { formatBytes, formatDateTime } from "../utils/format";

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

export function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { hasPermission } = useAuth();
  const { language, t } = useI18n();
  const canManage = hasPermission("documents.manage");

  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [latestVersion, setLatestVersion] = useState<DocumentVersionItem | null>(null);
  const [versions, setVersions] = useState<DocumentVersionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; isForbidden?: boolean } | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  // Version upload modal
  const [versionOpen, setVersionOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const [detail, vers] = await Promise.all([
        documentsApi.get(id),
        documentsApi.listVersions(id),
      ]);
      setDoc(detail.document);
      setLatestVersion(detail.latest_version);
      setVersions(vers.items);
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

  const handleDownloadVersion = async (version?: DocumentVersionItem) => {
    if (!id || !doc) return;
    setDownloadError(null);
    try {
      const { blob, filename } = version
        ? await documentsApi.downloadVersion(id, version.id)
        : await documentsApi.downloadLatest(id);
      triggerBlobDownload(blob, filename ?? version?.original_filename ?? doc.title);
    } catch (err) {
      setDownloadError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    }
  };

  const handleUploadVersion = async (e: FormEvent) => {
    e.preventDefault();
    if (!id || !file) {
      setUploadError(t.common.requiredField);
      return;
    }
    const lowerName = file.name.toLowerCase();
    if (!lowerName.endsWith(".pdf") && !lowerName.endsWith(".docx")) {
      setUploadError(t.documents.invalidFileType);
      return;
    }
    setUploadError(null);
    setUploading(true);
    try {
      await documentsApi.uploadVersion(id, file);
      setVersionOpen(false);
      setFile(null);
      await load();
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.detail : t.common.errorTitle);
    } finally {
      setUploading(false);
    }
  };

  if (loading) return <LoadingState />;
  if (error || !doc) {
    return (
      <ErrorState
        description={error?.message}
        isForbidden={error?.isForbidden}
        onRetry={() => void load()}
      />
    );
  }

  const columns: ColumnDef<DocumentVersionItem>[] = [
    {
      key: "version",
      header: t.documents.versionNumber,
      render: (row) => <span className="font-mono font-semibold">v{row.version_number}</span>,
    },
    {
      key: "filename",
      header: t.documents.filename,
      render: (row) => row.original_filename,
    },
    {
      key: "size",
      header: t.documents.fileSize,
      render: (row) => <span className="text-xs">{formatBytes(row.file_size_bytes)}</span>,
    },
    {
      key: "status",
      header: t.documents.processingStatus,
      render: (row) => <StatusBadge status={row.processing_status} />,
    },
    {
      key: "sha",
      header: t.documents.checksum,
      render: (row) => (
        <span className="font-mono text-[11px] text-[var(--text-muted)]" title={row.sha256}>
          {row.sha256.slice(0, 12)}…
        </span>
      ),
    },
    {
      key: "created",
      header: t.common.createdAt,
      render: (row) => (
        <span className="text-xs text-[var(--text-muted)]">
          {formatDateTime(row.created_at, language)}
        </span>
      ),
    },
    {
      key: "actions",
      header: t.common.actions,
      render: (row) => (
        <Button
          variant="outline"
          size="sm"
          onClick={() => void handleDownloadVersion(row)}
          icon={<Download className="h-3.5 w-3.5" />}
        >
          {t.documents.downloadVersion}
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title={doc.title}
        subtitle={doc.description ?? doc.id}
        breadcrumbs={[
          { label: t.nav.dashboard, to: "/dashboard" },
          { label: t.nav.documents, to: "/documents" },
          { label: doc.title },
        ]}
        actions={
          <>
            <Link to="/documents">
              <Button variant="outline" size="sm" icon={<ArrowLeft className="h-3.5 w-3.5" />}>
                {t.common.back}
              </Button>
            </Link>
            {latestVersion && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => void handleDownloadVersion()}
                icon={<Download className="h-3.5 w-3.5" />}
              >
                {t.documents.downloadLatest}
              </Button>
            )}
            {canManage && doc.status !== "archived" && (
              <Button
                size="sm"
                onClick={() => {
                  setFile(null);
                  setUploadError(null);
                  setVersionOpen(true);
                }}
                icon={<FileUp className="h-3.5 w-3.5" />}
              >
                {t.documents.uploadNewVersion}
              </Button>
            )}
          </>
        }
      />

      {downloadError && <AlertBanner tone="danger">{downloadError}</AlertBanner>}

      <Card>
        <CardHeader
          title={t.documents.latestVersion}
          action={<StatusBadge status={doc.status} />}
        />
        <CardBody className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.documents.filename}</p>
            <p className="font-medium">{latestVersion?.original_filename ?? "—"}</p>
          </div>
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.documents.mimeType}</p>
            <p className="font-mono text-xs">{latestVersion?.mime_type ?? "—"}</p>
          </div>
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.documents.fileSize}</p>
            <p className="font-medium">{formatBytes(latestVersion?.file_size_bytes)}</p>
          </div>
          <div>
            <p className="text-xs text-[var(--text-muted)]">{t.documents.processingStatus}</p>
            {latestVersion ? <StatusBadge status={latestVersion.processing_status} /> : "—"}
          </div>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title={t.documents.versions} />
        <CardBody>
          <DataTable
            columns={columns}
            rows={versions}
            rowKey={(r) => r.id}
            renderMobileCard={(row) => (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold">v{row.version_number}</span>
                  <StatusBadge status={row.processing_status} />
                </div>
                <p className="text-xs font-medium">{row.original_filename}</p>
                <div className="flex items-center justify-between text-xs text-[var(--text-muted)]">
                  <span>{formatBytes(row.file_size_bytes)}</span>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => void handleDownloadVersion(row)}
                  >
                    {t.documents.downloadVersion}
                  </Button>
                </div>
              </div>
            )}
          />
        </CardBody>
      </Card>

      <Modal
        open={versionOpen}
        onClose={() => setVersionOpen(false)}
        title={t.documents.uploadNewVersion}
      >
        <form onSubmit={handleUploadVersion} className="space-y-4">
          {uploadError && <AlertBanner tone="danger">{uploadError}</AlertBanner>}
          <div className="space-y-1">
            <label htmlFor="doc-version-file" className="block text-xs font-medium text-[var(--text-secondary)]">
              {t.documents.file} <span className="text-red-600">*</span>
            </label>
            <input
              id="doc-version-file"
              type="file"
              accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 text-xs text-[var(--text-primary)]"
            />
            <p className="text-xs text-[var(--text-muted)]">{t.documents.selectFile}</p>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setVersionOpen(false)}>
              {t.common.cancel}
            </Button>
            <Button type="submit" loading={uploading}>
              {t.documents.uploadNewVersion}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
