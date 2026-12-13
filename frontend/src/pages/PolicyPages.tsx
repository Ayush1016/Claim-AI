import React, { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Shield, Upload } from 'lucide-react';
import { api } from '@/services/api';
import { Badge, Button, Card, EmptyState, ErrorBanner, LoadingState } from '@/components/ui';

export function PoliciesPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['policies'],
    queryFn: api.listPolicies,
  });

  if (isLoading) return <LoadingState label="Loading policies..." />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Insurance Policies</h1>
          <p className="text-sm text-slate-500">Upload and inspect normalized Indian health insurance terms.</p>
        </div>
        <div className="flex gap-2">
          <Link to="/policies/compare">
            <Button variant="secondary">Compare Policies</Button>
          </Link>
          <Link to="/policies/upload">
            <Button>
              <Plus className="h-4 w-4" /> Upload Policy
            </Button>
          </Link>
        </div>
      </div>

      {!data?.length ? (
        <EmptyState
          title="No policies uploaded yet"
          description="Upload a health insurance policy PDF to extract sum insured, co-payment, and exclusions."
          action={
            <Link to="/policies/upload">
              <Button>Upload Policy PDF</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.map((p: any) => (
            <Card key={p.id}>
              <div className="flex items-start justify-between">
                <div>
                  <h3 className="font-semibold text-slate-900 dark:text-white">{p.insurer_name}</h3>
                  <p className="text-xs text-slate-500">Policy #{p.policy_number}</p>
                </div>
                <Badge tone="info">{p.policy_type}</Badge>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-2 text-sm">
                <div>
                  <span className="text-slate-500">Sum Insured:</span>{' '}
                  <span className="font-medium">
                    {p.current_version?.sum_insured_inr
                      ? `₹${p.current_version.sum_insured_inr.toLocaleString('en-IN')}`
                      : 'Unknown'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500">Co-pay:</span>{' '}
                  <span className="font-medium">
                    {p.current_version?.copayment_percent !== null &&
                    p.current_version?.copayment_percent !== undefined
                      ? `${p.current_version.copayment_percent}%`
                      : 'Unknown'}
                  </span>
                </div>
              </div>
              <div className="mt-4">
                <Link to={`/policies/${p.id}`}>
                  <Button variant="secondary" className="w-full">
                    View Coverage Summary
                  </Button>
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function PolicyUploadPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [insurer, setInsurer] = useState('');
  const [policyNumber, setPolicyNumber] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setError('');
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      if (insurer) fd.append('insurer_name', insurer);
      if (policyNumber) fd.append('policy_number', policyNumber);
      const res = await api.uploadPolicy(fd);
      await qc.invalidateQueries({ queryKey: ['policies'] });
      navigate(`/policies/${res.id}`);
    } catch (err: any) {
      setError(err.message || 'Upload failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-xl space-y-5">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Upload Insurance Policy</h1>
      <Card>
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && <ErrorBanner message={error} />}
          <div>
            <label className="block text-sm font-medium">Policy PDF</label>
            <input
              type="file"
              accept=".pdf"
              required
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="mt-1 block w-full text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium">Insurer Name (optional override)</label>
            <input
              type="text"
              value={insurer}
              onChange={(e) => setInsurer(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              placeholder="e.g. Star Health / HDFC Ergo"
            />
          </div>
          <div>
            <label className="block text-sm font-medium">Policy Number (optional override)</label>
            <input
              type="text"
              value={policyNumber}
              onChange={(e) => setPolicyNumber(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <Button type="submit" disabled={loading || !file}>
            <Upload className="h-4 w-4" /> {loading ? 'Indexing Policy...' : 'Upload & Index Policy'}
          </Button>
        </form>
      </Card>
    </div>
  );
}

export function PolicyDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { data, isLoading, error } = useQuery({
    queryKey: ['policy', id],
    queryFn: () => api.getPolicy(id!),
    enabled: !!id,
  });

  if (isLoading) return <LoadingState label="Loading policy details..." />;
  if (error) return <ErrorBanner message={(error as Error).message} />;
  const v = data.current_version || {};

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">{data.insurer_name}</h1>
          <p className="text-sm text-slate-500">Policy #{data.policy_number}</p>
        </div>
        <Badge tone="info">{data.policy_type}</Badge>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <div className="text-xs text-slate-500">Sum Insured</div>
          <div className="mt-1 text-xl font-bold">
            {v.sum_insured_inr ? `₹${v.sum_insured_inr.toLocaleString('en-IN')}` : 'Unknown'}
          </div>
        </Card>
        <Card>
          <div className="text-xs text-slate-500">Co-payment</div>
          <div className="mt-1 text-xl font-bold">
            {v.copayment_percent !== null && v.copayment_percent !== undefined
              ? `${v.copayment_percent}%`
              : 'Unknown'}
          </div>
        </Card>
        <Card>
          <div className="text-xs text-slate-500">Pre / Post Hospitalization</div>
          <div className="mt-1 text-xl font-bold">
            {v.pre_hosp_days ?? '?'}d / {v.post_hosp_days ?? '?'}d
          </div>
        </Card>
        <Card>
          <div className="text-xs text-slate-500">OPD / Daycare</div>
          <div className="mt-1 text-sm font-semibold">
            OPD: {v.opd_covered === null ? 'Unknown' : v.opd_covered ? 'Covered' : 'No'} | Daycare:{' '}
            {v.daycare_covered === null ? 'Unknown' : v.daycare_covered ? 'Covered' : 'No'}
          </div>
        </Card>
      </div>

      <Card>
        <h2 className="font-semibold text-slate-900 dark:text-white">
          Extracted Policy Clauses ({data.clauses?.length || 0})
        </h2>
        <div className="mt-3 space-y-2">
          {data.clauses?.map((c: any) => (
            <div key={c.id} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800">
              <div className="flex items-center justify-between">
                <Badge tone="neutral">{c.clause_type}</Badge>
                <span className="text-xs text-slate-500">Page {c.page_number}</span>
              </div>
              <p className="mt-1.5 text-slate-700 dark:text-slate-300">{c.clause_text}</p>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function PolicyComparePage() {
  const { data: policies } = useQuery({ queryKey: ['policies'], queryFn: api.listPolicies });
  const [selected, setSelected] = useState<string[]>([]);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState('');

  const toggle = (id: string) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const runCompare = async () => {
    setError('');
    try {
      const res = await api.comparePolicies(selected);
      setResult(res);
    } catch (err: any) {
      setError(err.message || 'Comparison failed');
    }
  };

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Policy Comparison</h1>
      <Card>
        <p className="text-sm text-slate-500">Select at least 2 uploaded policies to compare side by side.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {policies?.map((p: any) => (
            <button
              key={p.id}
              onClick={() => toggle(p.id)}
              className={`rounded-lg border px-3 py-1.5 text-sm ${
                selected.includes(p.id)
                  ? 'border-brand-600 bg-brand-50 text-brand-700'
                  : 'border-slate-300 text-slate-700 dark:border-slate-700 dark:text-slate-300'
              }`}
            >
              <Shield className="mr-1 inline h-3.5 w-3.5" />
              {p.insurer_name} ({p.policy_number})
            </button>
          ))}
        </div>
        <div className="mt-4">
          <Button onClick={runCompare} disabled={selected.length < 2}>
            Compare Selected ({selected.length})
          </Button>
        </div>
        {error && <div className="mt-3"><ErrorBanner message={error} /></div>}
      </Card>

      {result && (
        <Card>
          <p className="mb-3 text-xs text-slate-500">{result.comparison_note}</p>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800">
                  <th className="py-2 pr-4">Term</th>
                  {result.policies.map((p: any) => (
                    <th key={p.policy_id} className="py-2 pr-4">
                      {p.insurer_name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {[
                  ['Sum Insured (INR)', 'sum_insured_inr'],
                  ['Co-payment (%)', 'copayment_percent'],
                  ['Deductible (INR)', 'deductible_inr'],
                  ['Pre-Hosp Days', 'pre_hosp_days'],
                  ['Post-Hosp Days', 'post_hosp_days'],
                  ['OPD Covered', 'opd_covered'],
                  ['Daycare Covered', 'daycare_covered'],
                ].map(([label, key]) => (
                  <tr key={key}>
                    <td className="py-2 pr-4 font-medium">{label}</td>
                    {result.policies.map((p: any) => (
                      <td key={p.policy_id} className="py-2 pr-4">
                        {p.terms?.[key] === null || p.terms?.[key] === undefined
                          ? 'Unknown'
                          : String(p.terms[key])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
