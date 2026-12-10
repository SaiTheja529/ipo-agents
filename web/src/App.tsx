import { useEffect } from "react";
import { Route, Routes, useLocation } from "react-router";
import { AppStateProvider } from "./state";
import { Layout } from "./layout/Layout";
import { TodayPage } from "./pages/TodayPage";
import { ResultsPage } from "./pages/ResultsPage";
import { HistoryPage } from "./pages/HistoryPage";
import { HowItWorksPage } from "./pages/HowItWorksPage";
import { card, container, h1 } from "./ui";

const titles: Record<string, string> = {
  "/": "Today", "/results": "Results", "/history": "History", "/how-it-works": "How it works",
};

/** Page title per route, and scroll to the top (or to #section) on every page change. */
function RouteEffects() {
  const { pathname, hash } = useLocation();
  useEffect(() => {
    document.title = `${titles[pathname] ?? "Not found"} · Proof desk`;
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
    else window.scrollTo(0, 0);
  }, [pathname, hash]);
  return null;
}

function NotFound() {
  return (
    <div className={container}>
      <section className={card}><h1 className={h1}>Page not found</h1></section>
    </div>
  );
}

export default function App() {
  return (
    <AppStateProvider>
      <RouteEffects />
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<TodayPage />} />
          <Route path="results" element={<ResultsPage />} />
          <Route path="history" element={<HistoryPage />} />
          <Route path="how-it-works" element={<HowItWorksPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </AppStateProvider>
  );
}
