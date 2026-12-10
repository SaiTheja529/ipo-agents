import type { Config, IpoList, ReportSummary, Result, RunPoll } from "./types";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      detail = (await response.json()).detail ?? detail;
    } catch {
      /* body was not JSON */
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export const api = {
  config: () => call<Config>("/api/config"),
  ipos: (demo: boolean) => call<IpoList>(`/api/ipos?demo=${demo}`),
  start: (demo: boolean) =>
    call<{ id: string }>("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ demo }),
    }),
  poll: (id: string, since: number) => call<RunPoll>(`/api/runs/${id}?since=${since}`),
  reports: () => call<ReportSummary[]>("/api/reports"),
  report: (id: string) => call<Result>(`/api/reports/${encodeURIComponent(id)}`),
};
