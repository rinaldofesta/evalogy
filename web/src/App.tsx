import { Suspense, lazy } from "react";
import { NavLink, Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { NAV_COPY } from "@/copy";
import { useApiHealth, useTheme } from "@/hooks";
import { cn } from "@/lib/utils";

const Connect = lazy(() => import("@/views/Connect"));
const Run = lazy(() => import("@/views/Run"));
const Reports = lazy(() => import("@/views/Reports"));
const Report = lazy(() => import("@/views/Report"));

const NAV = [
  { to: "/", label: NAV_COPY.run, end: true },
  { to: "/reports", label: NAV_COPY.reports, end: false },
  { to: "/connect", label: NAV_COPY.connect, end: false },
] as const;

function RootRedirect() {
  const { search } = useLocation();
  return <Navigate to={{ pathname: "/", search }} replace />;
}

function ReportRedirect() {
  const { id = "" } = useParams();
  return <Navigate to={`/reports/${id}`} replace />;
}

export default function App() {
  const healthy = useApiHealth();
  const { theme, cycleTheme } = useTheme();

  return (
    <div className="min-h-screen bg-background">
      <header className="app-nav border-b border-line bg-background">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-8 gap-y-2 px-6 py-3.5 md:px-10">
          <NavLink to="/" className="text-[15px] font-semibold tracking-tight text-foreground">
            {NAV_COPY.brand}
          </NavLink>
          <nav className="order-3 flex w-full flex-wrap items-center gap-1 md:order-none md:w-auto" aria-label={NAV_COPY.label}>
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) => cn(
                  "rounded-md px-2.5 py-1.5 text-sm transition-colors",
                  isActive
                    ? "bg-raised font-medium text-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <a href="/learn" className="text-sm text-muted-foreground transition-colors hover:text-foreground">
              {NAV_COPY.howItWorks}
            </a>
            <button
              type="button"
              className="inline-flex size-8 items-center justify-center rounded-md text-sm text-muted-foreground transition-colors hover:bg-raised hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/30 focus-visible:outline-none"
              title={NAV_COPY.themeTitle(theme)}
              aria-label={NAV_COPY.themeTitle(theme)}
              onClick={cycleTheme}
            >
              ◐
            </button>
            <span
              role="status"
              aria-label={healthy ? NAV_COPY.apiConnected : NAV_COPY.apiDisconnected}
              title={healthy ? NAV_COPY.apiConnected : NAV_COPY.apiDisconnected}
              className={cn(
                "size-2 rounded-full",
                healthy
                  ? "bg-verdict-reliable"
                  : "border-2 border-verdict-unreliable bg-transparent",
              )}
            />
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl px-6 py-8 md:px-10 md:py-12">
        <Suspense fallback={<div className="py-12 text-sm text-faint">Loading…</div>}>
          <Routes>
            <Route path="/" element={<Run />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/reports/:id" element={<Report />} />
            <Route path="/connect" element={<Connect />} />
            <Route path="/suites" element={<Navigate to="/?edit=new" replace />} />
            <Route path="/new" element={<RootRedirect />} />
            <Route path="/runs" element={<Navigate to="/reports" replace />} />
            <Route path="/runs/:id" element={<ReportRedirect />} />
            <Route path="/providers" element={<Navigate to="/connect" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </main>
      <Toaster position="bottom-right" closeButton theme={theme} />
    </div>
  );
}
