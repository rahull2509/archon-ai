import { describe, expect, it, vi } from "vitest";
import { ArchonApiClient, ArchonApiError } from "../src";

describe("ArchonApiClient", () => {
  it("attaches Bearer token and serializes project list query params", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [], next_cursor: null, total: 0 }), {
        status: 200,
        headers: { "content-type": "application/json" },
      })
    );
    const client = new ArchonApiClient({
      baseUrl: "https://api.archon.test/",
      getToken: async () => "jwt-token-123",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    const result = await client.listProjects("org-1", {
      limit: 10,
      q: "Villa",
      status: "active",
      sort_by: "name",
      sort_order: "asc",
    });

    expect(result.total).toBe(0);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [calledUrl, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(calledUrl).toBe(
      "https://api.archon.test/v1/orgs/org-1/projects?limit=10&q=Villa&status=active&sort_by=name&sort_order=asc"
    );
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer jwt-token-123");
  });

  it("parses RFC 9457 application/problem+json into ArchonApiError", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          type: "https://errors.archon.ai/permission-denied",
          title: "Forbidden",
          status: 403,
          detail: "Missing required permission 'projects.delete'.",
          code: "PERMISSION_DENIED",
          request_id: "req-abc",
        }),
        { status: 403, headers: { "content-type": "application/problem+json" } }
      )
    );
    const client = new ArchonApiClient({
      baseUrl: "https://api.archon.test",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    await expect(client.deleteProject("org-1", "proj-1", true)).rejects.toSatisfy(
      (err: unknown) =>
        err instanceof ArchonApiError &&
        err.status === 403 &&
        err.code === "PERMISSION_DENIED" &&
        err.requestId === "req-abc"
    );
  });

  it("handles 204 No Content cleanly", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    const client = new ArchonApiClient({
      baseUrl: "https://api.archon.test",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    await expect(client.removeMember("org-1", "user-2")).resolves.toBeUndefined();
  });

  it("posts AI Architect runs and proposal approvals to scoped endpoints", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "run-1", status: "awaiting_approval", proposals: [] }), {
        status: 201,
        headers: { "content-type": "application/json" },
      })
    );
    const client = new ArchonApiClient({
      baseUrl: "https://api.archon.test",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    const run = await client.createAIRun("org-1", "proj-1", "mdl-1", {
      prompt: "Generate 3BR house",
      num_candidates: 3,
    });
    expect(run.id).toBe("run-1");
    expect(fetchMock.mock.calls[0]?.[0]).toBe(
      "https://api.archon.test/v1/orgs/org-1/projects/proj-1/models/mdl-1/ai/runs"
    );
  });
});
