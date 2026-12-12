import { Bot, Send } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { ApiError, aiApi, newsMonitoringApi, type AIAssistantResponse, type Language, type NewsItem } from "../api";
import { useAuth } from "../auth/AuthContext";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  InputField,
  PageHeader,
  SelectField,
  TextareaField,
} from "../components/ui";
import { useI18n } from "../i18n";

export function AIAssistantPage() {
  const { language: uiLanguage, t } = useI18n();
  const { hasPermission } = useAuth();
  const canReadNews = hasPermission("news_monitoring.view");

  const [prompt, setPrompt] = useState("");
  const [aiLanguage, setAiLanguage] = useState<Language>(uiLanguage);
  const [maxTokens, setMaxTokens] = useState(1000);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<AIAssistantResponse | null>(null);
  const [reviewedNews,setReviewedNews]=useState<NewsItem[]>([]);
  const [selectedNewsIds,setSelectedNewsIds]=useState<string[]>([]);
  const [newsLoading,setNewsLoading]=useState(false);
  const [situationLoading,setSituationLoading]=useState(false);
  const [situationError,setSituationError]=useState<string|null>(null);
  const [situationResponse,setSituationResponse]=useState<Awaited<ReturnType<typeof aiApi.situationAnalysis>>|null>(null);
  useEffect(()=>{if(!canReadNews)return;setNewsLoading(true);newsMonitoringApi.listItems({limit:100}).then(items=>setReviewedNews(items.filter(item=>item.status==="reviewed"))).catch(()=>setReviewedNews([])).finally(()=>setNewsLoading(false));},[canReadNews]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!prompt.trim()) {
      setError(t.common.requiredField);
      return;
    }
    setLoading(true);
    try {
      const res = await aiApi.assistant({
        prompt: prompt.trim(),
        language: aiLanguage,
        max_output_tokens: maxTokens,
      });
      setResponse(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 503) {
        setError(t.ai.unavailableBanner);
      } else {
        setError(err instanceof ApiError ? err.detail : t.common.errorTitle);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSituationAnalysis=async()=>{setSituationError(null);if(selectedNewsIds.length===0){setSituationError(t.ai.situationSelectRequired);return;}setSituationLoading(true);try{setSituationResponse(await aiApi.situationAnalysis({news_item_ids:selectedNewsIds,language:aiLanguage,max_output_tokens:1800}));}catch(err){setSituationError(err instanceof ApiError?err.detail:t.common.errorTitle);}finally{setSituationLoading(false);}};

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.ai.title}
        subtitle={t.ai.subtitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: t.nav.aiAssistant }]}
      />

      <AlertBanner tone="warning">{t.ai.advisoryBanner}</AlertBanner>

      <Card>
        <CardBody>
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && <AlertBanner tone="danger">{error}</AlertBanner>}

            <TextareaField
              label={t.ai.promptLabel}
              requiredMark
              rows={5}
              placeholder={t.ai.promptPlaceholder}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              maxLength={12000}
            />

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <SelectField
                label={t.common.languageLabel}
                value={aiLanguage}
                onChange={(e) => setAiLanguage(e.target.value as Language)}
              >
                <option value="mr">मराठी</option>
                <option value="hi">हिन्दी</option>
                <option value="en">English</option>
              </SelectField>

              <InputField
                label={t.ai.maxTokens}
                type="number"
                min={1}
                max={8000}
                value={maxTokens}
                onChange={(e) => setMaxTokens(Number(e.target.value))}
              />
            </div>

            <div className="flex justify-end">
              <Button type="submit" loading={loading} icon={<Send className="h-3.5 w-3.5" />}>
                {loading ? t.ai.generating : t.ai.sendPrompt}
              </Button>
            </div>
          </form>
        </CardBody>
      </Card>

      {canReadNews && (
        <Card>
          <CardHeader title={t.ai.situationTitle} action={<Badge tone="info">{t.ai.situationReviewedOnly}</Badge>} />
          <CardBody className="space-y-3">
            <p className="text-sm text-[var(--text-secondary)]">{t.ai.situationSubtitle}</p>
            <AlertBanner tone="warning">{t.ai.situationNote}</AlertBanner>
            {situationError&&<AlertBanner tone="danger">{situationError}</AlertBanner>}
            {newsLoading?<p className="text-sm text-[var(--text-muted)]">{t.common.loading}</p>:reviewedNews.length===0?<p className="text-sm text-[var(--text-muted)]">{t.ai.situationNoSources}</p>:<div className="max-h-80 space-y-2 overflow-y-auto rounded-lg border border-[var(--border-subtle)] p-3">{reviewedNews.map(item=><label key={item.id} className="flex items-start gap-2 border-b border-[var(--border-subtle)] pb-2 text-sm last:border-0"><input type="checkbox" className="mt-1" checked={selectedNewsIds.includes(item.id)} disabled={!selectedNewsIds.includes(item.id)&&selectedNewsIds.length>=8} onChange={e=>setSelectedNewsIds(current=>e.target.checked?[...current,item.id]:current.filter(id=>id!==item.id))}/><span><span className="font-medium">{item.headline}</span><span className="mt-1 block text-xs text-[var(--text-muted)]">{item.language} ? {item.published_at?new Date(item.published_at).toLocaleDateString():t.ai.unknownDate}</span></span></label>)}</div>}
            <div className="flex flex-wrap items-center justify-between gap-2"><span className="text-xs text-[var(--text-muted)]">{selectedNewsIds.length}/8 {t.ai.situationSelected}</span><Button onClick={()=>void handleSituationAnalysis()} loading={situationLoading} disabled={selectedNewsIds.length===0}>{situationLoading?t.ai.generating:t.ai.situationAnalyze}</Button></div>
          </CardBody>
        </Card>
      )}
      {situationResponse&&<Card><CardHeader title={t.ai.situationResult} action={<Badge tone="info">{situationResponse.provider}</Badge>}/><CardBody className="space-y-3"><div className="whitespace-pre-wrap text-sm leading-relaxed">{situationResponse.content}</div><div className="border-t border-[var(--border-subtle)] pt-3"><p className="mb-2 text-xs font-semibold text-[var(--text-muted)]">{t.ai.situationSources}</p>{situationResponse.sources.map(source=><div key={source.id} className="text-xs text-[var(--text-secondary)]">[{source.ref}] {source.headline}</div>)}</div><p className="text-xs text-[var(--text-muted)]">{t.ai.requestId}: {situationResponse.request_id}</p></CardBody></Card>}

      {response && (
        <Card>
          <CardHeader
            title={t.ai.responseTitle}
            action={
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="info">
                  {t.ai.provider}: {response.provider}
                </Badge>
                <Badge tone="neutral">
                  {t.ai.tokens}: {response.input_tokens} / {response.output_tokens}
                </Badge>
              </div>
            }
          />
          <CardBody className="space-y-3">
            <div className="flex items-start gap-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4">
              <Bot className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent-primary)]" />
              <div className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--text-primary)]">
                {response.content}
              </div>
            </div>
            <p className="font-mono text-[11px] text-[var(--text-muted)]">
              {t.ai.requestId}: {response.request_id}
            </p>
          </CardBody>
        </Card>
      )}
    </div>
  );
}
