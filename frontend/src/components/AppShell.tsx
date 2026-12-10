"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bot,
  Bug,
  FileBarChart2,
  GitPullRequest,
  Globe,
  LayoutDashboard,
  LineChart,
  LogOut,
  Moon,
  Settings,
  Sun,
  Users,
} from "lucide-react";
import { api, clearStoredToken, getStoredToken } from "@/lib/api";
import { ClientProvider, useClients } from "@/components/ClientContext";
import { ThemeProvider, useTheme } from "@/components/ThemeContext";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/clients", label: "Clienti & Siti", icon: Users },
  { href: "/spider", label: "SEO Spider", icon: Bug },
  { href: "/gsc", label: "Search Console", icon: LineChart },
  { href: "/monitoring", label: "Monitoraggio", icon: Activity },
  { href: "/analytics", label: "Analytics & SERP", icon: BarChart3 },
  { href: "/reports", label: "Report Settimanali", icon: FileBarChart2 },
  { href: "/agent", label: "Agente Schede", icon: Bot },
  { href: "/autofix", label: "AI Auto-Fix", icon: GitPullRequest },
  { href: "/settings", label: "Impostazioni", icon: Settings },
];

function ShellInner({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { clients, activeClientId, setActiveClientId } = useClients();
  const { resolvedTheme, toggleQuick } = useTheme();
  const [username, setUsername] = useState<string | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);

  const isPublicPage = pathname.startsWith("/login") || pathname.startsWith("/share");

  useEffect(() => {
    if (isPublicPage) {
      setCheckingAuth(false);
      return;
    }

    const token = getStoredToken();
    if (!token) {
      router.replace("/login");
      setCheckingAuth(false);
      return;
    }

    api
      .getMe()
      .then((user) => setUsername(user.username))
      .catch(() => {
        clearStoredToken();
        router.replace("/login");
      })
      .finally(() => setCheckingAuth(false));
  }, [isPublicPage, router]);

  if (isPublicPage) {
    return <>{children}</>;
  }

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Verifica sessione in corso...
      </div>
    );
  }

  const handleLogout = () => {
    clearStoredToken();
    router.push("/login");
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="flex w-64 flex-col border-r border-slate-200 bg-white">
        <div className="flex items-center gap-2.5 border-b border-slate-200 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Globe className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold leading-tight text-slate-900">SEO Dashboard</p>
            <p className="text-xs text-slate-500">Homelab v1.1</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="space-y-1.5 border-t border-slate-200 p-3">
          <div className="mb-1 px-2 text-xs text-slate-500">
            Utente: <span className="font-medium text-slate-700">{username || "admin"}</span>
          </div>
          <button
            type="button"
            onClick={toggleQuick}
            aria-label={
              resolvedTheme === "dark" ? "Passa al tema chiaro" : "Passa al tema scuro"
            }
            className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-xs font-medium text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900"
          >
            <span className="flex items-center gap-2">
              {resolvedTheme === "dark" ? (
                <Sun className="h-4 w-4 text-amber-400" />
              ) : (
                <Moon className="h-4 w-4 text-indigo-600" />
              )}
              {resolvedTheme === "dark" ? "Tema Chiaro" : "Tema Scuro"}
            </span>
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-rose-50 hover:text-rose-700"
          >
            <LogOut className="h-4 w-4" />
            Esci
          </button>
        </div>
      </aside>

      <div className="flex flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-6">
          <div className="flex items-center gap-3">
            <label htmlFor="active-client-select" className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Cliente attivo
            </label>
            <select
              id="active-client-select"
              value={activeClientId ?? ""}
              onChange={(e) => setActiveClientId(e.target.value || null)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 shadow-sm focus:border-indigo-500 focus:outline-none"
            >
              {clients.length === 0 ? (
                <option value="">Nessun cliente configurato</option>
              ) : (
                clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.sites.length} siti)
                  </option>
                ))
              )}
            </select>
          </div>
          <Link
            href="/clients"
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            Gestisci Clienti
          </Link>
        </header>

        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider>
      <ClientProvider>
        <ShellInner>{children}</ShellInner>
      </ClientProvider>
    </ThemeProvider>
  );
}
