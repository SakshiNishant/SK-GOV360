import { Link } from "react-router-dom";
import { Button, EmptyState } from "../components/ui";
import { useI18n } from "../i18n";

export function NotFoundPage() {
  const { t } = useI18n();
  return (
    <EmptyState
      title={t.common.notFoundTitle}
      description={t.common.notFoundDesc}
      action={
        <Link to="/dashboard">
          <Button size="sm">{t.common.goDashboard}</Button>
        </Link>
      }
    />
  );
}
