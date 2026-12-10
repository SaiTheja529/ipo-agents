import { Outlet } from "react-router";
import { Navbar } from "./Navbar";
import { Footer } from "./Footer";

export function Layout() {
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="absolute -top-20 left-4 z-50 rounded-lg bg-ink px-4 py-2 text-white focus:top-4">Skip to content</a>
      <Navbar />
      <main id="main" className="flex-1 pt-8 sm:pt-12">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}
