import type { Config, IpoList, ReportSummary, Result, RunPoll } from "./types";

// Where the Python backend lives. Empty locally: Vite passes /api to 127.0.0.1:8000.
// On Amplify it is set at build time, e.g. VITE_API_URL=https://1-2-3-4.sslip.io
const BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");
const PASSWORD_KEY = "ipo-agents-password";

async function send(path: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  const password = localStorage.getItem(PASSWORD_KEY);
  if (password) headers.set("X-App-Password", password);
  return fetch(BASE + path, { ...init, headers });
}

let asking: Promise<boolean> | null = null;

/** Ask once for the backend password, even when several calls get a 401 at the same time. */
function askPassword(): Promise<boolean> {
  asking ??= Promise.resolve().then(() => {
    const entered = window.prompt("Password for the IPO research backend:");
    if (entered) localStorage.setItem(PASSWORD_KEY, entered);
    return Boolean(entered);
  }).finally(() => setTimeout(() => (asking = null), 0));
  return asking;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const sent = localStorage.getItem(PASSWORD_KEY);
  let response = await send(path, init);
  if (response.status === 401) {
    // Forget it only if it is still the one that failed (another call may have just saved a new one).
    if (localStorage.getItem(PASSWORD_KEY) === sent) localStorage.removeItem(PASSWORD_KEY);
    if (await askPassword()) response = await send(path, init);
  }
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
