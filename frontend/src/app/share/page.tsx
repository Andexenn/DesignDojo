"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Award, Loader2 } from "lucide-react";

import { SharedScorecardView } from "@/components/SharedScorecardView";
import { apiUrl } from "@/lib/dojo-constants";
import type { SharedScorecard } from "@/lib/types";

function ShareLoading() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-sumi-vignette bg-tatami-grid">
      <div className="flex items-center gap-2 text-xs text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin text-bamboo" />
        Loading scorecard…
      </div>
    </div>
  );
}

function ShareError({ message }: { message: string }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-sumi-vignette bg-tatami-grid px-4">
      <div className="w-full max-w-md rounded-2xl border border-white/[0.08] bg-tatami/90 p-6 text-center">
        <Award className="mx-auto h-6 w-6 text-slate-500" />
        <h1 className="mt-3 text-lg font-bold text-white">Scorecard unavailable</h1>
        <p className="mt-2 text-xs leading-relaxed text-slate-400">{message}</p>
        <Link
          href="/"
          className="mt-5 inline-flex h-9 items-center rounded-lg bg-torii px-4 text-xs font-semibold text-white transition-colors hover:bg-orange-500"
        >
          Go to DesignDojo
        </Link>
      </div>
    </div>
  );
}

function ShareContent() {
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [scorecard, setScorecard] = useState<SharedScorecard | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setError("This link is missing its share token.");
      return;
    }
    let cancelled = false;
    fetch(apiUrl(`/interview/shared/${encodeURIComponent(token)}`))
      .then(async (response) => {
        if (response.ok) return response.json();
        const data = await response.json().catch(() => ({}));
        const detail = typeof data.detail === "string" ? data.detail : null;
        throw new Error(
          detail ||
            (response.status === 404
              ? "This share link is invalid or has expired."
              : "The scorecard could not be loaded.")
        );
      })
      .then((data) => {
        if (!cancelled) setScorecard(data as SharedScorecard);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "The scorecard could not be loaded.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  useEffect(() => {
    if (scorecard) {
      document.title = `${scorecard.title} · DesignDojo Scorecard`;
    }
  }, [scorecard]);

  if (error) return <ShareError message={error} />;
  if (!scorecard) return <ShareLoading />;
  return <SharedScorecardView scorecard={scorecard} />;
}

export default function SharePage() {
  return (
    <Suspense fallback={<ShareLoading />}>
      <ShareContent />
    </Suspense>
  );
}
