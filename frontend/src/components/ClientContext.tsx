"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, Client, getStoredToken } from "@/lib/api";

interface ClientContextValue {
  clients: Client[];
  activeClient: Client | null;
  activeClientId: string | null;
  setActiveClientId: (id: string | null) => void;
  refreshClients: () => Promise<void>;
  loading: boolean;
}

const ACTIVE_CLIENT_KEY = "seo_dashboard_active_client";

const ClientContext = createContext<ClientContextValue>({
  clients: [],
  activeClient: null,
  activeClientId: null,
  setActiveClientId: () => {},
  refreshClients: async () => {},
  loading: true,
});

export function ClientProvider({ children }: { children: React.ReactNode }) {
  const [clients, setClients] = useState<Client[]>([]);
  const [activeClientId, setActiveClientIdState] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const setActiveClientId = useCallback((id: string | null) => {
    setActiveClientIdState(id);
    if (typeof window !== "undefined") {
      if (id) {
        localStorage.setItem(ACTIVE_CLIENT_KEY, id);
      } else {
        localStorage.removeItem(ACTIVE_CLIENT_KEY);
      }
    }
  }, []);

  const refreshClients = useCallback(async () => {
    if (!getStoredToken()) {
      setLoading(false);
      return;
    }
    try {
      const list = await api.listClients();
      setClients(list);
      const saved =
        typeof window !== "undefined" ? localStorage.getItem(ACTIVE_CLIENT_KEY) : null;
      if (saved && list.some((c) => c.id === saved)) {
        setActiveClientIdState(saved);
      } else if (list.length > 0) {
        setActiveClientId(list[0].id);
      } else {
        setActiveClientId(null);
      }
    } catch {
      // Handled by api wrapper on 401
    } finally {
      setLoading(false);
    }
  }, [setActiveClientId]);

  useEffect(() => {
    refreshClients();
  }, [refreshClients]);

  const activeClient = clients.find((c) => c.id === activeClientId) ?? null;

  return (
    <ClientContext.Provider
      value={{
        clients,
        activeClient,
        activeClientId,
        setActiveClientId,
        refreshClients,
        loading,
      }}
    >
      {children}
    </ClientContext.Provider>
  );
}

export function useClients() {
  return useContext(ClientContext);
}
