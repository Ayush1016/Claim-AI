import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/services/api';
import { Badge, Button, Card, EmptyState, ErrorBanner, LoadingState } from '@/components/ui';

export function ReviewerDashboardPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ['reviews'], queryFn: api.listReviews });
  const [notes, setNotes] = useState<Record<string, string>>({});

  if (isLoading) return <LoadingState label="Loading review queue..." />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  const decide = async (taskId: string, outcome: string) => {
    await api.submitReviewDecision(taskId, {
      outcome,
      notes: notes[taskId] || `Internal review completed (${outcome}).`,
    });
    await qc.invalidateQueries({ queryKey: ['reviews'] });
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Reviewer Queue</h1>
        <p className="text-sm text-slate-500">
          Reviewer outcomes are internal quality checks, not official insurer approvals.
        </p>
      </div>
      {!data?.length ? (
        <EmptyState title="No review tasks" description="Claims requiring human verification appear here." />
      ) : (
        data.map((t: any) => (
          <Card key={t.id} className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Claim {t.claim_reference || t.claim_id}</span>
              <Badge tone={t.status === 'pending' ? 'warning' : 'success'}>{t.status}</Badge>
            </div>
            <p className="text-sm text-slate-600 dark:text-slate-400">{t.reason}</p>
            {t.status === 'pending' && (
              <div className="space-y-2">
                <input
                  type="text"
                  placeholder="Add review notes..."
                  value={notes[t.id] || ''}
                  onChange={(e) => setNotes({ ...notes, [t.id]: e.target.value })}
                  className="w-full rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
                <div className="flex gap-2">
                  <Button onClick={() => decide(t.id, 'approved_internal')}>Approve (Internal)</Button>
                  <Button variant="secondary" onClick={() => decide(t.id, 'needs_documents')}>
                    Request Documents
                  </Button>
                </div>
              </div>
            )}
          </Card>
        ))
      )}
    </div>
  );
}

export function AdminDashboardPage() {
  const qc = useQueryClient();
  const { data: overview, isLoading, error } = useQuery({
    queryKey: ['admin-overview'],
    queryFn: api.adminOverview,
  });
  const { data: users } = useQuery({ queryKey: ['admin-users'], queryFn: api.listUsers });
  const { data: logs } = useQuery({ queryKey: ['audit-logs'], queryFn: api.auditLogs });

  if (isLoading) return <LoadingState label="Loading admin console..." />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Admin Console</h1>
      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {Object.entries(overview || {}).map(([k, v]) => (
          <Card key={k}>
            <div className="text-xs capitalize text-slate-500">{k.replace(/_/g, ' ')}</div>
            <div className="mt-1 text-xl font-bold">{String(v)}</div>
          </Card>
        ))}
      </div>

      <Card>
        <h2 className="font-semibold">Registered Users & Role Management</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-4">Name</th>
                <th className="py-2 pr-4">Email</th>
                <th className="py-2 pr-4">Role</th>
                <th className="py-2 text-right">Change Role</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {users?.map((u) => (
                <tr key={u.id}>
                  <td className="py-2 pr-4 font-medium">{u.full_name}</td>
                  <td className="py-2 pr-4">{u.email}</td>
                  <td className="py-2 pr-4">
                    <Badge tone="info">{u.role}</Badge>
                  </td>
                  <td className="py-2 text-right">
                    <select
                      value={u.role}
                      onChange={async (e) => {
                        await api.updateUserRole(u.id, e.target.value);
                        await qc.invalidateQueries({ queryKey: ['admin-users'] });
                      }}
                      className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
                    >
                      <option value="policyholder">policyholder</option>
                      <option value="reviewer">reviewer</option>
                      <option value="admin">admin</option>
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h2 className="font-semibold">Recent Audit Logs</h2>
        <div className="mt-3 max-h-64 overflow-y-auto text-xs">
          {logs?.map((l: any) => (
            <div key={l.id} className="flex justify-between border-b border-slate-100 py-2 dark:border-slate-800">
              <span>
                <span className="font-semibold">{l.action}</span> ({l.resource_type})
              </span>
              <span className="text-slate-400">{l.created_at}</span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
