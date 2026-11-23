import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";

import { ApiError, login } from "@/api/client";
import { queryKeys, useMe } from "@/api/queries";
import { Button } from "@/components/Button";
import { Input } from "@/components/Input";
import { LogoMark } from "@/components/LogoMark";
import { useT } from "@/i18n/useT";

export function LoginPage() {
  const t = useT();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const { data: session } = useMe();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (session) {
    return <Navigate to="/bandeja" replace />;
  }

  const from = (location.state as { from?: string } | null)?.from;

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError(t("login.required"));
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const result = await login(username.trim(), password);
      queryClient.setQueryData(queryKeys.me, {
        username: result.username,
        role: result.role,
        csrf_token: result.csrf_token,
      });
      navigate(from && from !== "/login" ? from : "/bandeja", { replace: true });
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 429) {
        setError(t("login.rateLimited"));
      } else if (caught instanceof ApiError && caught.status === 401) {
        setError(t("login.invalid"));
      } else {
        setError(t("login.network"));
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-full flex-col items-center justify-center gap-6 bg-bg px-4 py-12">
      <div className="w-full max-w-[400px] rounded-[10px] border border-border bg-surface p-8 shadow-[var(--shadow-1)]">
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <LogoMark size={40} className="text-accent" />
          <p className="text-caption font-medium uppercase tracking-[0.04em] text-text-muted">
            {t("common.clinicName")}
          </p>
          <h1 className="text-h1 text-text">{t("login.title")}</h1>
        </div>
        <form className="flex flex-col gap-4" onSubmit={handleSubmit} noValidate>
          <Input
            label={t("login.username")}
            placeholder={t("login.usernamePlaceholder")}
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
          <Input
            label={t("login.password")}
            placeholder={t("login.passwordPlaceholder")}
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            error={error ?? undefined}
          />
          <Button type="submit" variant="primary" size="md" loading={submitting} className="w-full">
            {submitting ? t("login.submitting") : t("login.submit")}
          </Button>
        </form>
        <p className="mt-4 text-center text-caption text-text-muted">{t("login.demoHint")}</p>
      </div>
      <p className="text-center text-caption text-text-muted">{t("footer.synthetic")}</p>
    </main>
  );
}
