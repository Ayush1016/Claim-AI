import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell, Check, Download, Send, Trash2 } from 'lucide-react';
import { api, downloadAuthenticatedFile } from '@/services/api';
import { useAuth } from '@/hooks/useAuth';
import { Badge, Button, Card, EmptyState, ErrorBanner, LoadingState } from '@/components/ui';

export function AppealsPage() {
  const qc = useQueryClient();
  const { data: claims } = useQuery({ queryKey: ['claims'], queryFn: () => api.listClaims() });
  const { data: appeals, isLoading } = useQuery({ queryKey: ['appeals'], queryFn: api.listAppeals });
  const [claimId, setClaimId] = useState('');
  const [reason, setReason] = useState('');
  const [amount, setAmount] = useState('');
  const [loading, setLoading] = useState(false);
  const [draftEdits, setDraftEdits] = useState<Record<string, string>>({});

  const generate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!claimId || !reason) return;
    setLoading(true);
    try {
      await api.createAppeal({
        claim_id: claimId,
        stated_rejection_reason: reason,
        rejected_amount_inr: amount ? Number(amount) : null,
      });
      setReason('');
      setAmount('');
      await qc.invalidateQueries({ queryKey: ['appeals'] });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">AI Appeal Assistant</h1>
      <Card>
        <form onSubmit={generate} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-medium">Claim</label>
              <select
                required
                value={claimId}
                onChange={(e) => setClaimId(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              >
                <option value="">-- Select Claim --</option>
                {claims?.map((c: any) => (
                  <option key={c.id} value={c.id}>
                    {c.claim_reference} ({c.category})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium">Rejected Amount (INR)</label>
              <input
                type="number"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium">Stated Rejection Reason</label>
            <textarea
              required
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              placeholder="Paste the insurer's rejection reason..."
            />
          </div>
          <Button type="submit" disabled={loading}>
            {loading ? 'Drafting Appeal...' : 'Generate Evidence-Backed Appeal'}
          </Button>
        </form>
      </Card>

      {isLoading ? (
        <LoadingState />
      ) : (
        <div className="space-y-4">
          {appeals?.map((a: any) => (
            <Card key={a.id} className="space-y-3">
              <div className="flex items-center justify-between">
                <Badge tone="info">{a.status}</Badge>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    className="px-3 py-1 text-xs"
                    onClick={async () => {
                      await api.updateAppeal(a.id, {
                        appeal_letter_text: draftEdits[a.id] ?? a.appeal_letter_text,
                        status: 'reviewed',
                      });
                      await qc.invalidateQueries({ queryKey: ['appeals'] });
                    }}
                  >
                    <Check className="h-3.5 w-3.5" /> Save Draft
                  </Button>
                  <Button
                    variant="secondary"
                    className="px-3 py-1 text-xs"
                    onClick={() =>
                      downloadAuthenticatedFile(`/appeals/${a.id}/pdf`, `appeal_${a.id.slice(0, 8)}.pdf`)
                    }
                  >
                    <Download className="h-3.5 w-3.5" /> Export PDF
                  </Button>
                </div>
              </div>
              <textarea
                rows={8}
                value={draftEdits[a.id] ?? a.appeal_letter_text}
                onChange={(e) => setDraftEdits({ ...draftEdits, [a.id]: e.target.value })}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 p-3 font-sans text-xs dark:border-slate-800 dark:bg-slate-950"
              />
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function ChatPage() {
  const qc = useQueryClient();
  const { data: policies } = useQuery({ queryKey: ['policies'], queryFn: api.listPolicies });
  const { data: conversations } = useQuery({
    queryKey: ['conversations'],
    queryFn: api.listConversations,
  });
  const [activeId, setActiveId] = useState<string>('');
  const [selectedPolicyId, setSelectedPolicyId] = useState<string>('');
  const [question, setQuestion] = useState('');
  const [sending, setSending] = useState(false);

  const { data: messages } = useQuery({
    queryKey: ['messages', activeId],
    queryFn: () => api.listMessages(activeId),
    enabled: !!activeId,
  });

  const startConv = async () => {
    const conv = await api.createConversation({
      title: 'Policy Q&A',
      policy_id: selectedPolicyId || null,
    });
    await qc.invalidateQueries({ queryKey: ['conversations'] });
    setActiveId(conv.id);
  };

  const sendQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setSending(true);
    try {
      let convId = activeId;
      if (!convId) {
        const conv = await api.createConversation({
          title: question.slice(0, 40),
          policy_id: selectedPolicyId || null,
        });
        convId = conv.id;
        setActiveId(convId);
        await qc.invalidateQueries({ queryKey: ['conversations'] });
      }
      await api.askAssistant(convId, question);
      setQuestion('');
      await qc.invalidateQueries({ queryKey: ['messages', convId] });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="grid gap-5 lg:grid-cols-4">
      <Card className="space-y-3 lg:col-span-1">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Conversations</h2>
          <Button variant="secondary" className="px-2 py-1 text-xs" onClick={startConv}>
            New
          </Button>
        </div>
        <select
          value={selectedPolicyId}
          onChange={(e) => setSelectedPolicyId(e.target.value)}
          className="w-full rounded border border-slate-300 px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
        >
          <option value="">All My Documents</option>
          {policies?.map((p: any) => (
            <option key={p.id} value={p.id}>
              {p.insurer_name} ({p.policy_number})
            </option>
          ))}
        </select>
        <div className="space-y-1">
          {conversations?.map((c: any) => (
            <div
              key={c.id}
              className={`flex items-center justify-between rounded px-2 py-1.5 text-xs ${
                activeId === c.id
                  ? 'bg-brand-50 text-brand-700 dark:bg-brand-950/60 dark:text-brand-300'
                  : 'hover:bg-slate-100 dark:hover:bg-slate-800'
              }`}
            >
              <button onClick={() => setActiveId(c.id)} className="flex-1 truncate text-left">
                {c.title}
              </button>
              <button
                onClick={async () => {
                  await api.deleteConversation(c.id);
                  if (activeId === c.id) setActiveId('');
                  await qc.invalidateQueries({ queryKey: ['conversations'] });
                }}
                className="text-slate-400 hover:text-red-500"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </Card>

      <Card className="flex h-[540px] flex-col lg:col-span-3">
        <div className="flex-1 space-y-3 overflow-y-auto pr-2">
          {!messages?.length ? (
            <EmptyState
              title="Ask ClaimAI about your policy"
              description="e.g., 'What is my room rent limit?' or 'Does my policy cover daycare procedures?'"
            />
          ) : (
            messages.map((m: any) => (
              <div
                key={m.id}
                className={`rounded-lg p-3 text-sm ${
                  m.role === 'user'
                    ? 'ml-auto max-w-xl bg-brand-600 text-white'
                    : 'bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-slate-100'
                }`}
              >
                <div className="whitespace-pre-wrap">{m.content}</div>
                {m.citations?.length > 0 && (
                  <div className="mt-2 space-y-1 border-t border-slate-200 pt-2 text-xs dark:border-slate-700">
                    {m.citations.map((cit: any, idx: number) => (
                      <div key={idx} className="text-slate-500 dark:text-slate-400">
                        [Page {cit.page_number}] {cit.excerpt}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
        <form onSubmit={sendQuestion} className="mt-3 flex gap-2 border-t border-slate-200 pt-3 dark:border-slate-800">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question grounded in your policy..."
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          />
          <Button type="submit" disabled={sending}>
            <Send className="h-4 w-4" /> {sending ? 'Thinking...' : 'Ask'}
          </Button>
        </form>
      </Card>
    </div>
  );
}

export function NotificationsPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ['notifications'],
    queryFn: api.listNotifications,
  });

  if (isLoading) return <LoadingState label="Loading notifications..." />;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Notifications & Deadlines</h1>
      {!data?.length ? (
        <EmptyState title="No notifications" description="Deadline and review reminders will appear here." />
      ) : (
        data.map((n: any) => (
          <Card key={n.id} className="flex items-center justify-between">
            <div className="flex items-start gap-3">
              <Bell className="mt-0.5 h-5 w-5 text-brand-600" />
              <div>
                <div className="font-semibold">{n.title}</div>
                <p className="text-sm text-slate-600 dark:text-slate-400">{n.message}</p>
              </div>
            </div>
            {!n.is_read && (
              <Button
                variant="secondary"
                className="px-3 py-1 text-xs"
                onClick={async () => {
                  await api.markNotificationRead(n.id);
                  await qc.invalidateQueries({ queryKey: ['notifications'] });
                }}
              >
                <Check className="h-3.5 w-3.5" /> Mark Read
              </Button>
            )}
          </Card>
        ))
      )}
    </div>
  );
}

export function SettingsPage() {
  const { user } = useAuth();
  const { data, isLoading } = useQuery({ queryKey: ['profile'], queryFn: api.getProfile });
  const [city, setCity] = useState('');
  const [state, setState] = useState('');
  const [saved, setSaved] = useState(false);

  if (isLoading) return <LoadingState />;

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.updateProfile({ city: city || data?.city, state: state || data?.state });
    setSaved(true);
  };

  return (
    <div className="max-w-lg space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">User Settings</h1>
        <p className="text-sm text-slate-500">
          Account: <span className="font-medium">{user?.email}</span> | Role:{' '}
          <Badge tone="info">{user?.role}</Badge>
        </p>
      </div>
      <Card>
        <form onSubmit={save} className="space-y-4">
          <div>
            <label className="block text-sm font-medium">City</label>
            <input
              type="text"
              defaultValue={data?.city || ''}
              onChange={(e) => setCity(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <div>
            <label className="block text-sm font-medium">State</label>
            <input
              type="text"
              defaultValue={data?.state || ''}
              onChange={(e) => setState(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <Button type="submit">Save Preferences</Button>
          {saved && <p className="text-xs text-emerald-600">Preferences saved.</p>}
        </form>
      </Card>
    </div>
  );
}
