import { describe, expect, it } from "vitest";
import { useOrgStore } from "../org-store";

describe("useOrgStore", () => {
  it("tracks and clears activeOrgId", () => {
    expect(useOrgStore.getState().activeOrgId).toBeNull();
    useOrgStore.getState().setActiveOrgId("org-123");
    expect(useOrgStore.getState().activeOrgId).toBe("org-123");
    useOrgStore.getState().setActiveOrgId(null);
    expect(useOrgStore.getState().activeOrgId).toBeNull();
  });
});
