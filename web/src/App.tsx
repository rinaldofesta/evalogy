import { Suspense, lazy } from "react";
import { NavLink, Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";
import { Monitor, Moon, Sun } from "lucide-react";
import { Toaster } from "@/components/ui/sonner";
import { NAV_COPY } from "@/copy";
import { useApiHealth, useTheme } from "@/hooks";
import { cn } from "@/lib/utils";

const Connect = lazy(() => import("@/views/Connect"));
const Run = lazy(() => import("@/views/Run"));
const Reports = lazy(() => import("@/views/Reports"));
const Report = lazy(() => import("@/views/Report"));
const Compare = lazy(() => import("@/views/Compare"));
const HowItWorks = lazy(() => import("@/views/HowItWorks"));
const Organisations = lazy(() => import("@/views/Organisations"));

const NAV = [
  { to: "/", label: NAV_COPY.run, end: true },
  { to: "/reports", label: NAV_COPY.reports, end: false },
  { to: "/organisations", label: NAV_COPY.organisations, end: false },
  { to: "/connect", label: NAV_COPY.connect, end: false },
  { to: "/how-it-works", label: NAV_COPY.howItWorks, end: false },
] as const;

const THEME_ICON = { system: Monitor, light: Sun, dark: Moon } as const;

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
  const ThemeIcon = THEME_ICON[theme];

  return (
    <div className="min-h-screen bg-background">
      <header className="app-nav sticky top-0 z-30 border-b border-line bg-background/90 backdrop-blur-sm">
        <div className="mx-auto flex h-12 max-w-6xl items-center gap-8 px-6">
          <NavLink to="/" className="text-[15px] font-semibold tracking-tight text-foreground">
            {NAV_COPY.brand}
          </NavLink>
          <nav className="flex h-full items-center gap-6" aria-label={NAV_COPY.label}>
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) => cn(
                  "relative flex h-full items-center text-[13px] transition-colors",
                  isActive
                    ? "font-medium text-foreground after:absolute after:inset-x-0 after:-bottom-px after:h-[2px] after:bg-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-5">
            {!healthy && (
              <span className="text-[12px] text-verdict-unreliable">{NAV_COPY.apiDisconnected}</span>
            )}
            <span
              role="status"
              aria-label={healthy ? NAV_COPY.apiConnected : NAV_COPY.apiDisconnected}
              title={healthy ? NAV_COPY.apiConnected : NAV_COPY.apiDisconnected}
              className={cn("size-1.5 rounded-full", healthy ? "bg-verdict-reliable" : "bg-verdict-unreliable")}
            />
            <button
              type="button"
              className="rounded-md p-1 text-muted-foreground hover:text-foreground"
              title={NAV_COPY.themeTitle(theme)}
              aria-label={NAV_COPY.themeTitle(theme)}
              onClick={cycleTheme}
            >
              <ThemeIcon className="size-4" strokeWidth={1.75} />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl px-6 pt-10 pb-24">
        <Suspense fallback={<p className="text-[13px] text-faint">Loading…</p>}>
          <Routes>
            <Route path="/" element={<Run />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/reports/:id" element={<Report />} />
            <Route path="/compare" element={<Compare />} />
            <Route path="/connect" element={<Connect />} />
            <Route path="/how-it-works" element={<HowItWorks />} />
            <Route path="/organisations" element={<Organisations />} />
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
