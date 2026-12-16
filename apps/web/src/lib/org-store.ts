"use client";

import { create } from "zustand";

interface OrgStoreState {
  activeOrgId: string | null;
  setActiveOrgId: (orgId: string | null) => void;
}

export const useOrgStore = create<OrgStoreState>((set) => ({
  activeOrgId: null,
  setActiveOrgId: (orgId) => set({ activeOrgId: orgId }),
}));
