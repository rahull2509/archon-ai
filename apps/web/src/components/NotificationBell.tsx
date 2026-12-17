"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useArchonClient } from "@/lib/api";

export function NotificationBell({ orgId }: { orgId: string }): React.ReactElement {
  const client = useArchonClient();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);

  const notifsQuery = useQuery({
    queryKey: ["notifications", orgId],
    queryFn: () => client.listNotifications(orgId),
    enabled: Boolean(orgId),
  });

  const markReadMut = useMutation({
    mutationFn: (id: string) => client.markNotificationRead(orgId, id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["notifications", orgId] }),
  });

  const markAllMut = useMutation({
    mutationFn: () => client.markAllNotificationsRead(orgId),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["notifications", orgId] }),
  });

  const unread = (notifsQuery.data ?? []).filter((n) => !n.is_read).length;

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="relative rounded-md border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        title="Notifications"
      >
        Alerts
        {unread > 0 && (
          <span className="ml-1.5 rounded-full bg-blue-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">
            {unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 top-10 z-50 w-80 rounded-lg border border-slate-200 bg-white p-3 shadow-lg">
          <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-2">
            <span className="text-xs font-semibold text-slate-900">Notifications</span>
            {unread > 0 && (
              <button
                type="button"
                onClick={() => markAllMut.mutate()}
                className="text-[11px] font-medium text-blue-600 hover:underline"
              >
                Mark all read
              </button>
            )}
          </div>
          {(notifsQuery.data ?? []).length === 0 ? (
            <p className="py-4 text-center text-xs text-slate-500">No notifications yet.</p>
          ) : (
            <div className="max-h-72 space-y-2 overflow-y-auto">
              {(notifsQuery.data ?? []).map((n) => (
                <div
                  key={n.id}
                  className={`rounded-md border p-2 text-xs ${
                    n.is_read ? "border-slate-100 bg-white text-slate-500" : "border-blue-100 bg-blue-50/50 text-slate-900"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-semibold">{n.title}</span>
                    {!n.is_read && (
                      <button
                        type="button"
                        onClick={() => markReadMut.mutate(n.id)}
                        className="shrink-0 text-[10px] text-blue-600 hover:underline"
                      >
                        Read
                      </button>
                    )}
                  </div>
                  <p className="mt-0.5 text-[11px] opacity-80">{n.body}</p>
                  {n.link_path && (
                    <Link
                      href={n.link_path}
                      onClick={() => setOpen(false)}
                      className="mt-1 inline-block text-[10px] font-medium text-blue-600 hover:underline"
                    >
                      Open →
                    </Link>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
