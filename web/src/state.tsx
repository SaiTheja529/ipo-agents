import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { api } from "./api";
import type { Config, IpoList, ReportSummary, Result, RunEvent } from "./types";

export type RunPhase = "idle" | "starting" | "running" | "done" | "failed";

interface AppState {
  config: Config | null;
  demo: boolean;
  setDemo: (demo: boolean) => void;
  list: IpoList | null;
  listError: string | null;
  phase: RunPhase;
  events: RunEvent[];
  runError: string | null;
  start: () => void;
  canRun: boolean;
  missingKeys: string[];
  result: Result | null;
  fresh: boolean;
  openReport: (id: string) => Promise<void>;
  reports: ReportSummary[];
}

const Ctx = createContext<AppState | null>(null);

export const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function AppStateProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const [config, setConfig] = useState<Config | null>(null);
  const [demo, setDemoState] = useState(() => localStorage.getItem("demo") === "1");
  const [list, setList] = useState<IpoList | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [phase, setPhase] = useState<RunPhase>("idle");
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [runError, setRunError] = useState<string | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [fresh, setFresh] = useState(false);
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const running = useRef(false);

  const loadReports = useCallback(() => api.reports().then(setReports).catch(() => setReports([])), []);

  useEffect(() => {
    api.config().then(setConfig).catch(() => setConfig(null));
    loadReports();
  }, [loadReports]);

  useEffect(() => {
    localStorage.setItem("demo", demo ? "1" : "0");
    setList(null);
    setListError(null);
    api.ipos(demo).then(setList).catch((e: Error) => setListError(e.message));
  }, [demo]);

  const missingKeys: string[] = [];
  if (!demo && config && !config.has_search_key) missingKeys.push("TAVILY_API_KEY");
  if (!demo && config && !config.has_model_key) missingKeys.push("OPENAI_API_KEY");
  const busy = phase === "starting" || phase === "running";
  const canRun = !busy && (list?.active.length ?? 0) > 0 && missingKeys.length === 0;

  const start = useCallback(async () => {
    if (running.current) return;
    running.current = true;
    navigate("/");
    setPhase("starting");
    setEvents([]);
    setRunError(null);
    try {
      const { id } = await api.start(demo);
      setPhase("running");
      let since = 0;
      for (;;) {
        await new Promise((r) => setTimeout(r, 500));
        const poll = await api.poll(id, since);
        since = poll.next;
        if (poll.events.length) setEvents((prev) => [...prev, ...poll.events]);
        if (poll.status === "done" && poll.result) {
          setPhase("done");
          setFresh(!reducedMotion());
          setResult(poll.result);
          loadReports();
          navigate("/results");
          window.scrollTo({ top: 0 });
          return;
        }
        if (poll.status === "failed") {
          setPhase("failed");
          setRunError(poll.error);
          return;
        }
      }
    } catch (e) {
      setPhase("failed");
      setRunError((e as Error).message);
    } finally {
      running.current = false;
    }
  }, [demo, loadReports, navigate]);

  const openReport = useCallback(async (id: string) => {
    setFresh(false);
    setResult(await api.report(id));
    navigate("/results");
    window.scrollTo({ top: 0 });
  }, [navigate]);

  const value: AppState = {
    config, demo, setDemo: setDemoState, list, listError, phase, events, runError,
    start, canRun, missingKeys, result, fresh, openReport, reports,
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp(): AppState {
  const value = useContext(Ctx);
  if (!value) throw new Error("useApp must be used inside AppStateProvider");
  return value;
}
