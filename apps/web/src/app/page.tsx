import Link from "next/link";
import React from "react";

export default function LandingPage(): React.ReactElement {
  return (
    <div className="min-h-screen bg-white text-slate-900">
      <header className="border-b border-slate-200">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2 font-semibold tracking-tight">
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-md bg-slate-900 font-mono text-xs text-white">
              AR
            </span>
            <span>ARCHON AI</span>
          </div>
          <nav className="flex items-center gap-3 text-sm">
            <Link
              href="/sign-in"
              className="rounded-md px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-100"
            >
              Sign in
            </Link>
            <Link
              href="/sign-up"
              className="rounded-md bg-blue-600 px-3.5 py-1.5 font-medium text-white hover:bg-blue-700"
            >
              Get started
            </Link>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-20">
        <p className="font-mono text-xs font-semibold uppercase tracking-widest text-blue-600">
          Geometry-Aware Architecture Platform
        </p>
        <h1 className="mt-3 max-w-3xl text-4xl font-bold tracking-tight text-slate-950 sm:text-5xl">
          From empty plot to verified 2D/3D building designs on one canonical model.
        </h1>
        <p className="mt-5 max-w-2xl text-lg text-slate-600">
          ARCHON AI combines deterministic computational geometry, multi-tenant project governance,
          and AI-assisted layout exploration with full revision history and auditability.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Link
            href="/dashboard"
            className="rounded-md bg-blue-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-700"
          >
            Open workspace
          </Link>
          <Link
            href="/sign-up"
            className="rounded-md border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-900 hover:bg-slate-50"
          >
            Create account
          </Link>
        </div>
      </main>
    </div>
  );
}
