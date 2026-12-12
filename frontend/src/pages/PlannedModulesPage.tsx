import { BarChart3, Clock, Newspaper } from "lucide-react";
import { AlertBanner, Badge, Card, CardBody, CardHeader, PageHeader } from "../components/ui";
import { useI18n } from "../i18n";

export function PlannedModulePage({ kind }: { kind: "news" | "reports" }) {
  const { t } = useI18n();
  const isNews = kind === "news";
  const title = isNews ? t.planned.newsTitle : t.planned.reportsTitle;
  const subtitle = isNews ? t.planned.newsSubtitle : t.planned.reportsSubtitle;
  const items = isNews ? t.planned.newsItems : t.planned.reportItems;
  const deps = isNews ? t.planned.newsDeps : t.planned.reportDeps;
  const Icon = isNews ? Newspaper : BarChart3;

  return (
    <div className="space-y-5">
      <PageHeader
        title={title}
        subtitle={subtitle}
        breadcrumbs={[{ label: t.nav.dashboard, to: "/dashboard" }, { label: title }]}
        actions={
          <Badge tone="warning">
            <Clock className="mr-1 h-3 w-3" />
            {t.nav.plannedBadge}
          </Badge>
        }
      />

      <AlertBanner tone="info">{t.planned.plannedNotice}</AlertBanner>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title={t.planned.plannedCapabilities} />
          <CardBody>
            <ul className="space-y-2.5 text-sm text-[var(--text-secondary)]">
              {items.map((item) => (
                <li key={item} className="flex items-start gap-2.5">
                  <Icon className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent-primary)]" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title={t.planned.dependencies} />
          <CardBody>
            <p className="text-sm leading-relaxed text-[var(--text-secondary)]">{deps}</p>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
