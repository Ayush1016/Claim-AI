import React, { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertTriangle, CheckCircle, Download, FileCheck2, FileText, IndianRupee, Play, Plus, Shield, Upload } from 'lucide-react';
import { api, downloadAuthenticatedFile } from '@/services/api';
import { useTheme } from '@/hooks/useTheme';
import { Badge, Button, Card, EmptyState, ErrorBanner, LoadingState, StatCard } from '@/components/ui';

export function DashboardPage() {
  const { isDark } = useTheme();
  const { data: summary, isLoading, error } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: api.dashboardSummary,
  });
  const { data: claims } = useQuery({ queryKey: ['claims'], queryFn: () => api.listClaims() });
  const { data: documents } = useQuery({ queryKey: ['documents'], queryFn: api.listDocuments });

  if (isLoading) return <LoadingState label="Loading dashboard metrics..." />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  const chartData = Object.entries(summary?.status_distribution || {}).map(([name, count]) => ({
    name,
    count,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">ClaimAI Dashboard</h1>
          <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
            Overview of your policies, medical documents, and reimbursement assessments.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link to="/policies/upload">
            <Button variant="secondary">
              <Shield className="h-4 w-4" /> Upload Policy
            </Button>
          </Link>
          <Link to="/claims/new">
            <Button>
              <Plus className="h-4 w-4" /> New Claim
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total Claims"
          value={summary.total_claims}
          icon={<FileText className="h-5 w-5" />}
        />
        <StatCard
          label="Ready for Submission"
          value={summary.claims_ready_for_submission}
          accent="emerald"
          icon={<FileCheck2 className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />}
        />
        <StatCard
          label="Total Claimed (INR)"
          value={`₹${summary.total_claimed_inr.toLocaleString('en-IN')}`}
          icon={<IndianRupee className="h-5 w-5" />}
        />
        <StatCard
          label="Estimated Eligible (INR)"
          value={`₹${summary.estimated_eligible_inr.toLocaleString('en-IN')}`}
          accent="brand"
          icon={<IndianRupee className="h-5 w-5 text-brand-600 dark:text-brand-400" />}
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <h2 className="font-semibold text-slate-900 dark:text-white">Claim Status Distribution</h2>
          {chartData.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                title="No claims recorded yet"
                description="Create a claim or upload a policy to see status metrics."
              />
            </div>
          ) : (
            <div className="mt-4 h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 11, fill: isDark ? '#94a3b8' : '#64748b' }}
                    axisLine={{ stroke: isDark ? '#334155' : '#cbd5e1' }}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fontSize: 11, fill: isDark ? '#94a3b8' : '#64748b' }}
                    axisLine={{ stroke: isDark ? '#334155' : '#cbd5e1' }}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: isDark ? '#0f172a' : '#ffffff',
                      borderColor: isDark ? '#1e293b' : '#e2e8f0',
                      color: isDark ? '#f8fafc' : '#0f172a',
                      borderRadius: '0.5rem',
                    }}
                  />
                  <Bar dataKey="count" fill="#0284c7" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card>
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-slate-900 dark:text-white">Recent Claims</h2>
            <Link to="/claims" className="text-xs font-medium text-brand-600 hover:underline dark:text-brand-400">
              View all
            </Link>
          </div>
          {!claims?.length ? (
            <div className="mt-4">
              <EmptyState
                title="No claims yet"
                description="Start a new claim to run eligibility and reimbursement checks."
                action={
                  <Link to="/claims/new">
                    <Button>Create Claim</Button>
                  </Link>
                }
              />
            </div>
          ) : (
            <div className="mt-3 space-y-2">
              {claims.slice(0, 5).map((c: any) => (
                <Link
                  key={c.id}
                  to={`/claims/${c.id}/assessment`}
                  className="flex items-center justify-between rounded-lg border border-slate-200 bg-white p-3 text-sm transition-colors hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900/60 dark:hover:bg-slate-800/70"
                >
                  <div>
                    <div className="font-medium text-slate-900 dark:text-slate-100">{c.claim_reference}</div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">{c.category}</div>
                  </div>
                  <div className="text-right">
                    <Badge tone="info">{c.status}</Badge>
                    <div className="mt-1 text-xs font-semibold text-slate-800 dark:text-slate-200">
                      ₹{c.claimed_amount_inr.toLocaleString('en-IN')}
                    </div>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </Card>
      </div>

      <Card>
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-slate-900 dark:text-white">Recent Documents</h2>
          <Link to="/documents" className="text-xs font-medium text-brand-600 hover:underline dark:text-brand-400">
            Manage documents
          </Link>
        </div>
        {!documents?.length ? (
          <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
            No medical documents uploaded yet. Upload hospital bills or diagnostic reports in Documents.
          </p>
        ) : (
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {documents.slice(0, 3).map((d: any) => (
              <Link
                key={d.id}
                to={`/documents/${d.id}/review`}
                className="flex items-center justify-between rounded-lg border border-slate-200 p-3 text-sm transition-colors hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/70"
              >
                <div className="min-w-0 pr-2">
                  <div className="truncate font-medium text-slate-900 dark:text-slate-100">{d.original_filename}</div>
                  <div className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{d.document_type}</div>
                </div>
                <Badge tone="neutral">
                  {d.ocr_confidence !== null ? `${Math.round(d.ocr_confidence * 100)}%` : 'PDF'}
                </Badge>
              </Link>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

export function ClaimWizardPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: policies } = useQuery({ queryKey: ['policies'], queryFn: api.listPolicies });
  const { data: documents } = useQuery({ queryKey: ['documents'], queryFn: api.listDocuments });

  const [policyId, setPolicyId] = useState('');
  const [category, setCategory] = useState('hospitalization_reimbursement');
  const [patientName, setPatientName] = useState('');
  const [hospitalName, setHospitalName] = useState('');
  const [diagnosis, setDiagnosis] = useState('');
  const [claimedAmount, setClaimedAmount] = useState('');
  const [selectedDocs, setSelectedDocs] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploadingPolicy, setUploadingPolicy] = useState(false);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [error, setError] = useState('');

  const handleInlinePolicyUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError('');
    setUploadingPolicy(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const created = await api.uploadPolicy(fd);
      await qc.invalidateQueries({ queryKey: ['policies'] });
      setPolicyId(created.id);
    } catch (err: any) {
      setError(err.message || 'Policy upload failed');
    } finally {
      setUploadingPolicy(false);
      e.target.value = '';
    }
  };

  const handleInlineDocUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    setError('');
    setUploadingDoc(true);
    try {
      const newIds: string[] = [];
      for (const file of files) {
        const fd = new FormData();
        fd.append('file', file);
        const uploaded = await api.uploadDocument(fd);
        newIds.push(uploaded.id);
        // Auto-fill empty wizard fields from extracted document fields if available
        const detail = await api.getDocument(uploaded.id).catch(() => null);
        const fmap: Record<string, string> = {};
        for (const f of detail?.extracted_fields || []) {
          if (f.field_value) fmap[f.field_name] = f.field_value;
        }
        if (!patientName && fmap.patient_name) setPatientName(fmap.patient_name);
        if (!hospitalName && fmap.hospital_name) setHospitalName(fmap.hospital_name);
        if (!diagnosis && (fmap.diagnosis || fmap.modality_or_test)) {
          setDiagnosis(fmap.diagnosis || fmap.modality_or_test);
        }
        if (!claimedAmount && fmap.total_amount_inr) setClaimedAmount(fmap.total_amount_inr);
      }
      await qc.invalidateQueries({ queryKey: ['documents'] });
      setSelectedDocs((prev) => Array.from(new Set([...prev, ...newIds])));
    } catch (err: any) {
      setError(err.message || 'Document upload failed');
    } finally {
      setUploadingDoc(false);
      e.target.value = '';
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const claim = await api.createClaim({
        policy_id: policyId || null,
        category,
        patient_name: patientName || null,
        hospital_name: hospitalName || null,
        diagnosis_summary: diagnosis || null,
        claimed_amount_inr: Number(claimedAmount || 0),
      });
      for (const docId of selectedDocs) {
        await api.attachDocument(claim.id, docId);
      }
      await api.assessClaim(claim.id);
      await qc.invalidateQueries({ queryKey: ['claims'] });
      navigate(`/claims/${claim.id}/assessment`);
    } catch (err: any) {
      setError(err.message || 'Failed to create and assess claim');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-5">
      <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Claim Creation Wizard</h1>
      <Card>
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && <ErrorBanner message={error} />}
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-medium">Claim Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              >
                <option value="hospitalization_reimbursement">Hospitalization Reimbursement</option>
                <option value="cashless_hospitalization">Cashless Hospitalization</option>
                <option value="pre_hospitalization">Pre-Hospitalization</option>
                <option value="post_hospitalization">Post-Hospitalization</option>
                <option value="opd">OPD Expenses</option>
                <option value="diagnostic">Diagnostic Tests</option>
                <option value="daycare">Daycare Procedure</option>
                <option value="pharmacy">Pharmacy Expenses</option>
              </select>
            </div>
            <div>
              <div className="flex items-center justify-between">
                <label className="block text-sm font-medium">Insurance Policy</label>
                <label className="cursor-pointer text-xs font-medium text-brand-600 hover:underline">
                  <input
                    type="file"
                    accept=".pdf"
                    className="hidden"
                    onChange={handleInlinePolicyUpload}
                    disabled={uploadingPolicy}
                  />
                  {uploadingPolicy ? 'Indexing policy...' : '+ Upload Policy PDF'}
                </label>
              </div>
              <select
                value={policyId}
                onChange={(e) => setPolicyId(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              >
                <option value="">
                  {policies?.length
                    ? '-- Select Policy (Optional) --'
                    : '-- No policies uploaded yet (use + Upload Policy PDF) --'}
                </option>
                {policies?.map((p: any) => (
                  <option key={p.id} value={p.id}>
                    {p.insurer_name} ({p.policy_number})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-medium">Patient Name</label>
              <input
                type="text"
                value={patientName}
                onChange={(e) => setPatientName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
            <div>
              <label className="block text-sm font-medium">Hospital Name</label>
              <input
                type="text"
                value={hospitalName}
                onChange={(e) => setHospitalName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-sm font-medium">Diagnosis (as recorded)</label>
              <input
                type="text"
                value={diagnosis}
                onChange={(e) => setDiagnosis(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
            <div>
              <label className="block text-sm font-medium">Claimed Amount (INR)</label>
              <input
                type="number"
                min="0"
                step="0.01"
                required
                value={claimedAmount}
                onChange={(e) => setClaimedAmount(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 p-3.5 dark:border-slate-800">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <label className="block text-sm font-medium">Supporting Medical Documents</label>
                <p className="text-xs text-slate-500">
                  Select uploaded bills/reports or upload new PDF, JPG, or PNG files directly.
                </p>
              </div>
              <label className="cursor-pointer">
                <input
                  type="file"
                  multiple
                  accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff"
                  className="hidden"
                  onChange={handleInlineDocUpload}
                  disabled={uploadingDoc}
                />
                <span className="inline-flex items-center gap-1.5 rounded-lg border border-brand-600 bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-700 hover:bg-brand-100 dark:bg-brand-900/30 dark:text-brand-100">
                  <Upload className="h-3.5 w-3.5" />
                  {uploadingDoc ? 'Uploading & running OCR...' : 'Upload File(s)'}
                </span>
              </label>
            </div>

            {!documents?.length ? (
              <div className="mt-3 rounded-lg border border-dashed border-slate-300 py-4 text-center text-xs text-slate-500 dark:border-slate-700">
                No documents uploaded in your account yet. Click <strong>Upload File(s)</strong> above to attach bills, prescriptions, or scan reports.
              </div>
            ) : (
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                {documents.map((d: any) => {
                  const active = selectedDocs.includes(d.id);
                  return (
                    <button
                      key={d.id}
                      type="button"
                      onClick={async () => {
                        const willSelect = !active;
                        setSelectedDocs((prev) =>
                          active ? prev.filter((x) => x !== d.id) : [...prev, d.id]
                        );
                        if (willSelect) {
                          const detail = await api.getDocument(d.id).catch(() => null);
                          const fmap: Record<string, string> = {};
                          for (const f of detail?.extracted_fields || []) {
                            if (f.field_value) fmap[f.field_name] = f.field_value;
                          }
                          if (!patientName && fmap.patient_name) setPatientName(fmap.patient_name);
                          if (!hospitalName && fmap.hospital_name) setHospitalName(fmap.hospital_name);
                          if (!diagnosis && (fmap.diagnosis || fmap.modality_or_test)) {
                            setDiagnosis(fmap.diagnosis.replace(/^[.,\s]+/, '') || fmap.modality_or_test);
                          }
                          if (!claimedAmount && fmap.total_amount_inr) setClaimedAmount(fmap.total_amount_inr);
                        }
                      }}
                      className={`flex items-center justify-between rounded-lg border px-3 py-2 text-left text-xs transition ${
                        active
                          ? 'border-brand-600 bg-brand-50 text-brand-800 dark:bg-brand-900/40 dark:text-brand-100'
                          : 'border-slate-200 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800'
                      }`}
                    >
                      <span className="truncate pr-2 font-medium">
                        <FileText className="mr-1.5 inline h-3.5 w-3.5 text-brand-600" />
                        {d.original_filename}
                      </span>
                      <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] dark:bg-slate-800">
                        {d.document_type}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <Button type="submit" disabled={loading}>
            <Play className="h-4 w-4" /> {loading ? 'Running Claim Assessment...' : 'Create & Run Assessment'}
          </Button>
        </form>
      </Card>
    </div>
  );
}

export function ClaimsHistoryPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['claims'],
    queryFn: () => api.listClaims(),
  });

  if (isLoading) return <LoadingState label="Loading claims..." />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Claim History</h1>
        <Link to="/claims/new">
          <Button>
            <Plus className="h-4 w-4" /> New Claim
          </Button>
        </Link>
      </div>
      {!data?.length ? (
        <EmptyState title="No claims found" description="Create a claim using the Claim Wizard." />
      ) : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500 dark:border-slate-800 dark:bg-slate-800/50">
              <tr>
                <th className="px-4 py-3">Reference</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Claimed</th>
                <th className="px-4 py-3">Estimated</th>
                <th className="px-4 py-3">Readiness</th>
                <th className="px-4 py-3 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.map((c: any) => (
                <tr key={c.id}>
                  <td className="px-4 py-3 font-medium">{c.claim_reference}</td>
                  <td className="px-4 py-3">{c.category}</td>
                  <td className="px-4 py-3">
                    <Badge tone="info">{c.status}</Badge>
                  </td>
                  <td className="px-4 py-3">₹{c.claimed_amount_inr.toLocaleString('en-IN')}</td>
                  <td className="px-4 py-3">
                    {c.estimated_reimbursement_inr !== null
                      ? `₹${c.estimated_reimbursement_inr.toLocaleString('en-IN')}`
                      : 'Indeterminate'}
                  </td>
                  <td className="px-4 py-3">{c.readiness_score ?? '-'} / 100</td>
                  <td className="px-4 py-3 text-right">
                    <Link to={`/claims/${c.id}/assessment`} className="text-brand-600 hover:underline">
                      Open
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

export function ClaimDetailView({ section }: { section: 'progress' | 'assessment' | 'calculation' | 'readiness' | 'risks' | 'anomalies' }) {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ['claim', id],
    queryFn: () => api.getClaim(id!),
    enabled: !!id,
  });
  const { data: allDocs } = useQuery({ queryKey: ['documents'], queryFn: api.listDocuments });
  const [rerunning, setRerunning] = useState(false);
  const [extStatus, setExtStatus] = useState('');
  const [lifecycleState, setLifecycleState] = useState('SUBMITTED_BY_USER');
  const [attachDocId, setAttachDocId] = useState('');

  if (isLoading) return <LoadingState label="Loading claim details..." />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  const tabs = [
    { key: 'assessment', label: 'Assessment', path: `/claims/${id}/assessment` },
    { key: 'calculation', label: 'Reimbursement', path: `/claims/${id}/calculation` },
    { key: 'readiness', label: 'Readiness', path: `/claims/${id}/readiness` },
    { key: 'risks', label: 'Rejection Risks', path: `/claims/${id}/risks` },
    { key: 'anomalies', label: 'Billing Anomalies', path: `/claims/${id}/anomalies` },
    { key: 'progress', label: 'Progress', path: `/claims/${id}/progress` },
  ];

  const rerun = async () => {
    setRerunning(true);
    try {
      await api.assessClaim(data.id);
      await qc.invalidateQueries({ queryKey: ['claim', id] });
    } finally {
      setRerunning(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
            Claim {data.claim_reference}
          </h1>
          <p className="text-sm text-slate-500">
            {data.category} | Status: <span className="font-medium">{data.status}</span>
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={rerun} disabled={rerunning}>
            {rerunning ? 'Re-running...' : 'Re-run Assessment'}
          </Button>
          <Button
            onClick={() =>
              downloadAuthenticatedFile(
                `/claims/${data.id}/report/pdf`,
                `${data.claim_reference}_assessment.pdf`
              )
            }
          >
            <Download className="h-4 w-4" /> Export PDF
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
        {tabs.map((t) => (
          <Link
            key={t.key}
            to={t.path}
            className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
              section === t.key
                ? 'bg-brand-600 text-white'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            {t.label}
          </Link>
        ))}
      </div>

      {section === 'assessment' && (
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">Eligibility Assessment</h2>
            <Badge tone={data.assessment?.requires_human_review ? 'warning' : 'success'}>
              {data.assessment?.eligibility_status || 'pending'}
            </Badge>
          </div>
          <p className="text-sm text-slate-700 dark:text-slate-300">
            {data.assessment?.summary || 'Assessment not yet run.'}
          </p>
          {data.assessment?.applicable_clauses?.length > 0 && (
            <div className="pt-2">
              <h3 className="text-xs font-semibold uppercase text-slate-500">Cited Policy Excerpts</h3>
              <div className="mt-2 space-y-2">
                {data.assessment.applicable_clauses.map((cl: any, idx: number) => (
                  <div key={idx} className="rounded border border-slate-200 p-2.5 text-xs dark:border-slate-800">
                    <span className="font-semibold">Page {cl.page_number}:</span> {cl.content}
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      )}

      {section === 'calculation' && (
        <Card className="space-y-3">
          <h2 className="font-semibold">Deterministic Reimbursement Breakdown (INR)</h2>
          {data.calculation ? (
            <>
              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <div className="text-xs text-slate-500">Claimed</div>
                  <div className="text-lg font-bold">₹{data.calculation.total_claimed_inr}</div>
                </div>
                <div>
                  <div className="text-xs text-slate-500">Deductions + Co-pay</div>
                  <div className="text-lg font-bold text-amber-600">
                    ₹{data.calculation.applicable_deductions_inr + data.calculation.copayment_inr}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-slate-500">Estimated Reimbursement</div>
                  <div className="text-lg font-bold text-emerald-600">
                    {data.calculation.estimated_reimbursement_inr !== null
                      ? `₹${data.calculation.estimated_reimbursement_inr}`
                      : 'Indeterminate'}
                  </div>
                </div>
              </div>
              <div className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.calculation.line_items?.map((li: any) => (
                  <div key={li.step_order} className="flex justify-between py-2 text-sm">
                    <span>
                      {li.step_order}. {li.label}{' '}
                      <span className="text-xs text-slate-400">({li.rule_reference})</span>
                    </span>
                    <span className="font-mono font-medium">₹{li.amount_inr}</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="text-sm text-slate-500">No calculation available yet.</p>
          )}
        </Card>
      )}

      {section === 'readiness' && (
        <Card className="space-y-4">
          <h2 className="font-semibold">Claim Readiness Score: {data.readiness_score ?? 0} / 100</h2>
          <p className="text-xs text-slate-500">
            Measures documentation & validation completeness. Not a probability of claim approval.
          </p>
          {data.metadata_json?.readiness?.breakdown && (
            <div className="grid gap-3 sm:grid-cols-5">
              {Object.entries(data.metadata_json.readiness.breakdown).map(([k, v]: [string, any]) => (
                <div key={k} className="rounded-lg border border-slate-200 p-2.5 text-center dark:border-slate-800">
                  <div className="text-[11px] capitalize text-slate-500">{k.replace(/_/g, ' ')}</div>
                  <div className="mt-1 text-lg font-bold text-brand-600">{v} pts</div>
                </div>
              ))}
            </div>
          )}
          <div className="space-y-1 text-sm">
            <div className="font-medium">Missing Information / Documents:</div>
            {data.assessment?.missing_information?.length ? (
              data.assessment.missing_information.map((m: string, i: number) => (
                <div key={i} className="flex items-center gap-2 text-amber-700 dark:text-amber-300">
                  <AlertTriangle className="h-4 w-4" /> {m}
                </div>
              ))
            ) : (
              <div className="flex items-center gap-2 text-emerald-600">
                <CheckCircle className="h-4 w-4" /> All required checklist items present.
              </div>
            )}
          </div>
          {data.metadata_json?.readiness?.recommended_actions?.length > 0 && (
            <div className="space-y-1 text-sm">
              <div className="font-medium">Recommended Next Actions:</div>
              <ul className="list-inside list-disc text-slate-600 dark:text-slate-300">
                {data.metadata_json.readiness.recommended_actions.map((act: string, idx: number) => (
                  <li key={idx}>{act}</li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      )}

      {section === 'risks' && (
        <Card className="space-y-3">
          <h2 className="font-semibold">Rejection Risk Indicators ({data.risk_indicators?.length || 0})</h2>
          {!data.risk_indicators?.length ? (
            <p className="text-sm text-slate-500">No rejection risks flagged.</p>
          ) : (
            data.risk_indicators.map((r: any) => (
              <div key={r.id} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{r.code}</span>
                  <Badge tone={r.severity === 'high' ? 'danger' : 'warning'}>{r.severity}</Badge>
                </div>
                <p className="mt-1">{r.reason}</p>
                <p className="mt-1 text-xs text-slate-500">Action: {r.recommended_action}</p>
              </div>
            ))
          )}
        </Card>
      )}

      {section === 'anomalies' && (
        <Card className="space-y-3">
          <h2 className="font-semibold">Billing Anomaly Report ({data.anomalies?.length || 0})</h2>
          {!data.anomalies?.length ? (
            <p className="text-sm text-slate-500">No billing anomalies detected.</p>
          ) : (
            data.anomalies.map((a: any) => (
              <div key={a.id} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{a.anomaly_type}</span>
                  <Badge tone="warning">{a.detector_type}</Badge>
                </div>
                <p className="mt-1">{a.description}</p>
              </div>
            ))
          )}
        </Card>
      )}

      {section === 'progress' && (
        <div className="space-y-4">
          <Card className="space-y-2 text-sm">
            <h2 className="font-semibold">Claim Processing Lifecycle</h2>
            <div>
              Current Status: <Badge tone="info">{data.status}</Badge>
            </div>
            {data.external_status && (
              <div>
                External Insurer/TPA Note: <span className="font-medium">{data.external_status}</span>
              </div>
            )}
            <div>
              Workflow Trace ID:{' '}
              <span className="font-mono text-xs">{data.assessment?.workflow_trace_id || 'N/A'}</span>
            </div>
            <div>Attached Documents: {data.documents?.length || 0}</div>
          </Card>

          <Card className="space-y-3">
            <h3 className="text-sm font-semibold">Attach Additional Document</h3>
            <div className="flex gap-2">
              <select
                value={attachDocId}
                onChange={(e) => setAttachDocId(e.target.value)}
                className="flex-1 rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              >
                <option value="">-- Select Uploaded Document --</option>
                {allDocs?.map((d: any) => (
                  <option key={d.id} value={d.id}>
                    {d.original_filename} ({d.document_type})
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                disabled={!attachDocId}
                onClick={async () => {
                  await api.attachDocument(data.id, attachDocId);
                  setAttachDocId('');
                  await qc.invalidateQueries({ queryKey: ['claim', id] });
                }}
              >
                Attach
              </Button>
            </div>
          </Card>

          <Card className="space-y-3">
            <h3 className="text-sm font-semibold">Record External Insurer / TPA Status</h3>
            <div className="grid gap-2 sm:grid-cols-3">
              <select
                value={lifecycleState}
                onChange={(e) => setLifecycleState(e.target.value)}
                className="rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              >
                <option value="SUBMITTED_BY_USER">SUBMITTED_BY_USER</option>
                <option value="EXTERNAL_STATUS_UPDATED">EXTERNAL_STATUS_UPDATED</option>
                <option value="CLOSED">CLOSED</option>
              </select>
              <input
                type="text"
                placeholder="e.g. Submitted on TPA portal #TPA-8821"
                value={extStatus}
                onChange={(e) => setExtStatus(e.target.value)}
                className="rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
              <Button
                disabled={!extStatus}
                onClick={async () => {
                  await api.updateExternalStatus(data.id, extStatus, lifecycleState);
                  setExtStatus('');
                  await qc.invalidateQueries({ queryKey: ['claim', id] });
                }}
              >
                Update Status
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
