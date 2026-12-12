import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { CheckCircle2, ExternalLink, Newspaper, Plus, Power, RefreshCw } from "lucide-react";
import {
  newsMonitoringApi,
  constituencyApi,
  type Area,
  type Constituency,
  type NewsItem,
  type NewsLanguage,
  type NewsSource,
  type NewsSourceType,
} from "../api";
import { useAuth } from "../auth/AuthContext";
import { useI18n } from "../i18n";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  ErrorState,
  InputField,
  LoadingState,
  PageHeader,
  SelectField,
  TextareaField,
} from "../components/ui";
import { ApiError } from "../api/client";

const SOURCE_TYPES: NewsSourceType[] = ["newspaper", "digital_news", "youtube", "facebook", "instagram", "x", "other"];
const LANGUAGES: NewsLanguage[] = ["mr", "hi", "en", "unknown"];

function sourceTypeLabel(type: NewsSourceType, t: ReturnType<typeof useI18n>["t"]) {
  const labels: Record<NewsSourceType, string> = {
    newspaper: t.newsMonitoring.newspaper,
    digital_news: t.newsMonitoring.digitalNews,
    youtube: t.newsMonitoring.youtube,
    facebook: t.newsMonitoring.facebook,
    instagram: t.newsMonitoring.instagram,
    x: t.newsMonitoring.x,
    other: t.newsMonitoring.other,
  };
  return labels[type];
}

function errorMessage(error: unknown, fallback: string) {
  if (error instanceof ApiError && error.status === 403) return error.message;
  return error instanceof Error ? error.message : fallback;
}

export function NewsMonitoringPage() {
  const { t, language } = useI18n();
  const { hasPermission } = useAuth();
  const canManage = hasPermission("news_monitoring.manage");
  const [sources, setSources] = useState<NewsSource[]>([]);
  const [items, setItems] = useState<NewsItem[]>([]);
  const [constituencies, setConstituencies] = useState<Constituency[]>([]);
  const [areas, setAreas] = useState<Area[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const [showSourceForm, setShowSourceForm] = useState(false);
  const [showItemForm, setShowItemForm] = useState(false);
  const [includeInactive, setIncludeInactive] = useState(false);
  const [filterConstituency, setFilterConstituency] = useState("");
  const [rssConstituencyId, setRssConstituencyId] = useState("");
  const [rssAreaId, setRssAreaId] = useState("");
  const [rssAreas, setRssAreas] = useState<Area[]>([]);
  const [rssSourceId, setRssSourceId] = useState("");
  const [rssJobId, setRssJobId] = useState("");
  const [rssJobStatus, setRssJobStatus] = useState<"queued" | "cancelled" | "">("");
  const [rssBusy, setRssBusy] = useState(false);

  const [sourceType, setSourceType] = useState<NewsSourceType>("newspaper");
  const [sourceName, setSourceName] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [sourceLanguage, setSourceLanguage] = useState<NewsLanguage>("mr");

  const [itemSourceId, setItemSourceId] = useState("");
  const [itemUrl, setItemUrl] = useState("");
  const [headline, setHeadline] = useState("");
  const [summary, setSummary] = useState("");
  const [itemLanguage, setItemLanguage] = useState<NewsLanguage>("mr");
  const [constituencyId, setConstituencyId] = useState("");
  const [areaId, setAreaId] = useState("");
  const [publishedAt, setPublishedAt] = useState("");

  const activeSources = useMemo(() => sources.filter((source) => source.is_active), [sources]);
  const sourceMap = useMemo(() => new Map(sources.map((source) => [source.id, source])), [sources]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setLoadError("");
    try {
      const [sourceRows, itemRows] = await Promise.all([
        newsMonitoringApi.listSources(includeInactive && canManage),
        newsMonitoringApi.listItems({
          constituency_id: filterConstituency || undefined,
          limit: 100,
          offset: 0,
        }),
      ]);
      const constituencyRows = await constituencyApi.list().catch(() => []);
      setSources(sourceRows);
      setItems(itemRows);
      setConstituencies(constituencyRows);
      setRssConstituencyId((current) => current || constituencyRows.find((row) => row.is_active)?.id || "");
      setRssSourceId((current) => current && sourceRows.some((source) => source.id === current && source.is_active)
        ? current : sourceRows.find((source) => source.is_active)?.id ?? "");
      setItemSourceId((current) => current && sourceRows.some((source) => source.id === current && source.is_active)
        ? current : sourceRows.find((source) => source.is_active)?.id ?? "");
    } catch (error) {
      setLoadError(errorMessage(error, t.newsMonitoring.loadError));
    } finally {
      setLoading(false);
    }
  }, [includeInactive, canManage, filterConstituency, t.newsMonitoring.loadError]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    let active = true;
    if (!rssConstituencyId) {
      setRssAreas([]);
      setRssAreaId("");
      return;
    }
    constituencyApi.listAreas(rssConstituencyId)
      .then((rows) => { if (active) setRssAreas(rows.filter((area) => area.is_active)); })
      .catch(() => { if (active) setRssAreas([]); });
    return () => { active = false; };
  }, [rssConstituencyId]);

  useEffect(() => {
    let active = true;
    if (!constituencyId) {
      setAreas([]);
      setAreaId("");
      return;
    }
    constituencyApi.listAreas(constituencyId)
      .then((rows) => {
        if (active) {
          setAreas(rows.filter((area) => area.is_active));
          setAreaId("");
        }
      })
      .catch(() => {
        if (active) setAreas([]);
      });
    return () => { active = false; };
  }, [constituencyId]);

  async function enqueueRss() {
    if (!rssSourceId || !rssConstituencyId) {
      setActionError(t.newsMonitoring.rssError);
      return;
    }
    setRssBusy(true);
    setActionError("");
    setNotice("");
    try {
      const result = await newsMonitoringApi.enqueueIngestion(rssSourceId, {
        constituency_id: rssConstituencyId,
        area_id: rssAreaId || null,
      });
      setRssJobId(result.job_id);
      setRssJobStatus(result.status);
      setNotice(t.newsMonitoring.rssQueued);
    } catch (error) {
      setActionError(errorMessage(error, t.newsMonitoring.rssError));
    } finally {
      setRssBusy(false);
    }
  }

  async function cancelRss() {
    if (!rssJobId) return;
    setRssBusy(true);
    setActionError("");
    setNotice("");
    try {
      const result = await newsMonitoringApi.cancelIngestion(rssJobId);
      setRssJobStatus(result.status);
      setNotice(t.newsMonitoring.rssCancelled);
    } catch (error) {
      setActionError(errorMessage(error, t.newsMonitoring.rssError));
    } finally {
      setRssBusy(false);
    }
  }

  async function submitSource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setActionError("");
    setNotice("");
    try {
      await newsMonitoringApi.createSource({
        source_type: sourceType,
        name: sourceName.trim(),
        canonical_url: sourceUrl.trim(),
        language: sourceLanguage,
      });
      setSourceName("");
      setSourceUrl("");
      setShowSourceForm(false);
      setNotice(t.newsMonitoring.savedSource);
      await loadData();
    } catch (error) {
      setActionError(errorMessage(error, t.newsMonitoring.loadError));
    } finally {
      setSaving(false);
    }
  }

  async function toggleSource(source: NewsSource) {
    setSaving(true);
    setActionError("");
    setNotice("");
    try {
      await newsMonitoringApi.updateSource(source.id, { is_active: !source.is_active });
      setNotice(source.is_active ? t.newsMonitoring.deactivateSource : t.newsMonitoring.activateSource);
      await loadData();
    } catch (error) {
      setActionError(errorMessage(error, t.newsMonitoring.loadError));
    } finally {
      setSaving(false);
    }
  }

  async function submitItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setActionError("");
    setNotice("");
    try {
      await newsMonitoringApi.captureItem({
        source_id: itemSourceId,
        url: itemUrl.trim(),
        headline: headline.trim(),
        summary: summary.trim() || null,
        language: itemLanguage,
        published_at: publishedAt ? new Date(publishedAt).toISOString() : null,
        constituency_id: constituencyId.trim(),
        area_id: areaId.trim() || null,
      });
      setItemUrl("");
      setHeadline("");
      setSummary("");
      setAreaId("");
      setPublishedAt("");
      setShowItemForm(false);
      setNotice(t.newsMonitoring.savedItem);
      await loadData();
    } catch (error) {
      setActionError(errorMessage(error, t.newsMonitoring.loadError));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.newsMonitoring.title}
        subtitle={t.newsMonitoring.subtitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: t.nav.newsIntelligence }]}
        actions={
          <>
            <Button variant="outline" size="sm" onClick={() => void loadData()} icon={<RefreshCw className="h-3.5 w-3.5" />}>
              {t.common.refresh}
            </Button>
            {canManage && (
              <>
                <Button size="sm" onClick={() => { setShowSourceForm((value) => !value); setShowItemForm(false); }} icon={<Plus className="h-3.5 w-3.5" />}>
                  {t.newsMonitoring.addSource}
                </Button>
                <Button size="sm" variant="secondary" onClick={() => { setShowItemForm((value) => !value); setShowSourceForm(false); }} icon={<Newspaper className="h-3.5 w-3.5" />}>
                  {t.newsMonitoring.captureItem}
                </Button>
              </>
            )}
          </>
        }
      />

      <AlertBanner tone="info">{t.newsMonitoring.permissionNote} {language === "mr" ? "RSS ?????????? ???????? ???????? ?????? ???. ??????? ?????????? ????????? ????? ?????? ???? ?????? ????." : language === "hi" ? "RSS ?????? ?? ??? ??? ???????? ?????? ??? ???? ?????? ?? ???????? ?????? ??? ?????? ???? ???" : "RSS ingestion controls are available. Automated social-media ingestion is not enabled."}</AlertBanner>
      {notice && <AlertBanner tone="success"><span className="inline-flex items-center gap-2"><CheckCircle2 className="h-4 w-4" />{notice}</span></AlertBanner>}
      {actionError && <AlertBanner tone="danger">{actionError}</AlertBanner>}
      {loadError && <ErrorState title={t.newsMonitoring.loadError} description={loadError} onRetry={() => void loadData()} />}

      {showSourceForm && canManage && (
        <Card>
          <CardHeader title={t.newsMonitoring.addSource} />
          <CardBody>
            <form onSubmit={submitSource} className="grid gap-4 md:grid-cols-2">
              <SelectField label={t.newsMonitoring.sourceType} value={sourceType} onChange={(event) => setSourceType(event.target.value as NewsSourceType)}>
                {SOURCE_TYPES.map((type) => <option key={type} value={type}>{sourceTypeLabel(type, t)}</option>)}
              </SelectField>
              <InputField label={t.newsMonitoring.sourceName} value={sourceName} onChange={(event) => setSourceName(event.target.value)} required maxLength={200} />
              <InputField label={t.newsMonitoring.sourceUrl} type="url" value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value)} required maxLength={2048} placeholder="https://..." />
              <SelectField label={t.newsMonitoring.sourceLanguage} value={sourceLanguage} onChange={(event) => setSourceLanguage(event.target.value as NewsLanguage)}>
                {LANGUAGES.map((language) => <option key={language} value={language}>{language.toUpperCase()}</option>)}
              </SelectField>
              <div className="flex justify-end gap-2 md:col-span-2">
                <Button variant="outline" onClick={() => setShowSourceForm(false)}>{t.common.cancel}</Button>
                <Button type="submit" loading={saving}>{t.common.save}</Button>
              </div>
            </form>
          </CardBody>
        </Card>
      )}

      {showItemForm && canManage && (
        <Card>
          <CardHeader title={t.newsMonitoring.captureItem} />
          <CardBody>
            <form onSubmit={submitItem} className="grid gap-4 md:grid-cols-2">
              <SelectField label={t.newsMonitoring.source} value={itemSourceId} onChange={(event) => setItemSourceId(event.target.value)} required>
                <option value="">{t.common.selectOption}</option>
                {activeSources.map((source) => <option key={source.id} value={source.id}>{source.name} ? {sourceTypeLabel(source.source_type, t)}</option>)}
              </SelectField>
              <SelectField label={t.newsMonitoring.language} value={itemLanguage} onChange={(event) => setItemLanguage(event.target.value as NewsLanguage)}>
                {LANGUAGES.map((language) => <option key={language} value={language}>{language.toUpperCase()}</option>)}
              </SelectField>
              <InputField label={t.newsMonitoring.url} type="url" value={itemUrl} onChange={(event) => setItemUrl(event.target.value)} required maxLength={2048} placeholder="https://..." />
              <InputField label={t.newsMonitoring.headline} value={headline} onChange={(event) => setHeadline(event.target.value)} required maxLength={500} />
              {constituencies.length > 0 ? (
                <SelectField label={t.newsMonitoring.constituency} value={constituencyId} onChange={(event) => setConstituencyId(event.target.value)} required>
                  <option value="">{t.common.selectOption}</option>
                  {constituencies.filter((row) => row.is_active).map((row) => <option key={row.id} value={row.id}>{row.name} ? {row.district}</option>)}
                </SelectField>
              ) : (
                <InputField label={t.newsMonitoring.constituency} value={constituencyId} onChange={(event) => setConstituencyId(event.target.value)} required placeholder="UUID" />
              )}
              {areas.length > 0 ? (
                <SelectField label={t.newsMonitoring.area} value={areaId} onChange={(event) => setAreaId(event.target.value)} disabled={!constituencyId}>
                  <option value="">{t.common.none}</option>
                  {areas.map((area) => <option key={area.id} value={area.id}>{area.name}</option>)}
                </SelectField>
              ) : (
                <InputField label={t.newsMonitoring.area} value={areaId} onChange={(event) => setAreaId(event.target.value)} placeholder="UUID (optional)" />
              )}
              <InputField label={t.newsMonitoring.publishedAt} type="datetime-local" value={publishedAt} onChange={(event) => setPublishedAt(event.target.value)} />
              <div className="md:col-span-2">
                <TextareaField label={t.newsMonitoring.summary} value={summary} onChange={(event) => setSummary(event.target.value)} rows={3} maxLength={4000} />
              </div>
              <div className="flex justify-end gap-2 md:col-span-2">
                <Button variant="outline" onClick={() => setShowItemForm(false)}>{t.common.cancel}</Button>
                <Button type="submit" loading={saving} disabled={!activeSources.length}>{t.newsMonitoring.captureItem}</Button>
              </div>
              {!activeSources.length && <p className="text-xs text-amber-700 md:col-span-2">{t.newsMonitoring.sourceRequired}</p>}
            </form>
          </CardBody>
        </Card>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardBody>
            <p className="text-xs text-[var(--text-muted)]">{t.newsMonitoring.sources}</p>
            <p className="mt-1 text-2xl font-bold text-[var(--text-primary)]">{sources.filter((source) => source.is_active).length}</p>
          </CardBody>
        </Card>
        <Card>
          <CardBody>
            <p className="text-xs text-[var(--text-muted)]">{t.newsMonitoring.items}</p>
            <p className="mt-1 text-2xl font-bold text-[var(--text-primary)]">{items.length}</p>
          </CardBody>
        </Card>
      </div>

      {canManage && (
        <Card>
          <CardHeader title={t.newsMonitoring.rssTitle} />
          <CardBody>
            <p className="mb-3 text-xs text-[var(--text-secondary)]">{t.newsMonitoring.rssNote}</p>
            <div className="grid gap-3 md:grid-cols-3">
              <SelectField label={t.newsMonitoring.source} value={rssSourceId} onChange={(event) => setRssSourceId(event.target.value)}>
                <option value="">{t.common.selectOption}</option>
                {activeSources.map((source) => <option key={source.id} value={source.id}>{source.name}</option>)}
              </SelectField>
              <SelectField label={t.newsMonitoring.constituency} value={rssConstituencyId} onChange={(event) => { setRssConstituencyId(event.target.value); setRssAreaId(""); }}>
                <option value="">{t.common.selectOption}</option>
                {constituencies.filter((row) => row.is_active).map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
              </SelectField>
              <SelectField label={t.newsMonitoring.area} value={rssAreaId} disabled={!rssConstituencyId} onChange={(event) => setRssAreaId(event.target.value)}>
                <option value="">{t.common.none}</option>
                {rssAreas.map((area) => <option key={area.id} value={area.id}>{area.name}</option>)}
              </SelectField>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Button size="sm" loading={rssBusy} disabled={!rssSourceId || !rssConstituencyId || Boolean(rssJobId && rssJobStatus === "queued")} onClick={() => void enqueueRss()}>
                {t.newsMonitoring.rssStart}
              </Button>
              {rssJobId && <span className="text-xs text-[var(--text-secondary)]">{t.newsMonitoring.rssJob}: <code>{rssJobId}</code> ? {rssJobStatus === "queued" ? t.newsMonitoring.rssQueuedStatus : t.newsMonitoring.rssCancelledStatus}</span>}
              {rssJobId && rssJobStatus === "queued" && <Button size="sm" variant="outline" loading={rssBusy} onClick={() => void cancelRss()}>{t.newsMonitoring.rssCancel}</Button>}
              {rssJobId && rssJobStatus === "cancelled" && <Button size="sm" variant="outline" onClick={() => { setRssJobId(""); setRssJobStatus(""); }}>{t.newsMonitoring.rssNewJob}</Button>}
            </div>
            {!activeSources.length && <p className="mt-2 text-xs text-amber-700">{t.newsMonitoring.sourceRequired}</p>}
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader
          title={t.newsMonitoring.sources}
          action={canManage ? (
            <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
              <input type="checkbox" checked={includeInactive} onChange={(event) => setIncludeInactive(event.target.checked)} />
              {t.newsMonitoring.includeInactive}
            </label>
          ) : undefined}
        />
        <CardBody>
          {loading ? <LoadingState /> : sources.length === 0 ? (
            <EmptyState title={t.newsMonitoring.noSources} icon={<Newspaper className="h-7 w-7" />} />
          ) : (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {sources.map((source) => (
                <div key={source.id} className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-semibold text-sm text-[var(--text-primary)]">{source.name}</p>
                    <Badge tone={source.is_active ? "success" : "neutral"}>{source.is_active ? t.newsMonitoring.active : t.newsMonitoring.inactive}</Badge>
                  </div>
                  {canManage && (
                    <Button size="sm" variant="outline" className="mt-2" loading={saving} onClick={() => void toggleSource(source)} icon={<Power className="h-3.5 w-3.5" />}>
                      {source.is_active ? t.newsMonitoring.deactivateSource : t.newsMonitoring.activateSource}
                    </Button>
                  )}
                  <p className="mt-1 text-xs text-[var(--text-muted)]">{sourceTypeLabel(source.source_type, t)} ? {source.language.toUpperCase()}</p>
                  <a href={source.canonical_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 break-all text-xs text-[var(--accent-primary)] hover:underline">
                    {source.canonical_url}<ExternalLink className="h-3 w-3 shrink-0" />
                  </a>
                </div>
              ))}
            </div>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title={t.newsMonitoring.items} action={
          <div className="flex items-center gap-2">
            {constituencies.length > 0 ? (
              <SelectField label={t.newsMonitoring.constituency} value={filterConstituency} onChange={(event) => setFilterConstituency(event.target.value)} className="w-56">
                <option value="">{t.common.all}</option>
                {constituencies.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
              </SelectField>
            ) : (
              <InputField label={t.newsMonitoring.constituency} value={filterConstituency} onChange={(event) => setFilterConstituency(event.target.value)} placeholder="UUID" className="w-56" />
            )}
            <Button size="sm" variant="outline" onClick={() => void loadData()}>{t.common.filter}</Button>
          </div>
        } />
        <CardBody>
          {loading ? <LoadingState /> : items.length === 0 ? (
            <EmptyState title={t.newsMonitoring.noItems} icon={<Newspaper className="h-7 w-7" />} />
          ) : (
            <div className="space-y-3">
              {items.map((item) => {
                const source = sourceMap.get(item.source_id);
                return (
                  <article key={item.id} className="rounded-lg border border-[var(--border-subtle)] p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge>{item.language.toUpperCase()}</Badge>
                      <Badge tone="info">{t.newsMonitoring.captured}</Badge>
                      <span className="text-xs text-[var(--text-muted)]">{source?.name ?? item.source_id}</span>
                      {item.published_at && <span className="text-xs text-[var(--text-muted)]">{new Date(item.published_at).toLocaleString()}</span>}
                    </div>
                    <h3 className="mt-2 text-sm font-semibold text-[var(--text-primary)]">{item.headline}</h3>
                    {item.summary && <p className="mt-1 whitespace-pre-wrap text-xs text-[var(--text-secondary)]">{item.summary}</p>}
                    <a href={item.canonical_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 break-all text-xs text-[var(--accent-primary)] hover:underline">
                      {item.canonical_url}<ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  </article>
                );
              })}
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
