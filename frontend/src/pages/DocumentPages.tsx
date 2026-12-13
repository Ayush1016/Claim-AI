import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Eye, FileText, RefreshCw, Trash2, Upload } from 'lucide-react';
import { api, fetchAuthenticatedBlobUrl } from '@/services/api';
import { Badge, Button, Card, EmptyState, ErrorBanner, LoadingState } from '@/components/ui';

export function DocumentsPage() {
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ['documents'],
    queryFn: api.listDocuments,
  });
  const [uploading, setUploading] = useState(false);
  const [reprocessingId, setReprocessingId] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState('');

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadError('');
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      await api.uploadDocument(fd);
      await qc.invalidateQueries({ queryKey: ['documents'] });
    } catch (err: any) {
      setUploadError(err.message || 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id: string) => {
    await api.deleteDocument(id);
    await qc.invalidateQueries({ queryKey: ['documents'] });
  };

  if (isLoading) return <LoadingState label="Loading documents..." />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Documents</h1>
          <p className="text-sm text-slate-500">
            Upload hospital bills, discharge summaries, prescriptions, and diagnostic reports.
          </p>
        </div>
        <label className="cursor-pointer">
          <input type="file" accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff" className="hidden" onChange={handleUpload} />
          <span className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">
            <Upload className="h-4 w-4" /> {uploading ? 'Processing...' : 'Upload Document'}
          </span>
        </label>
      </div>
      {uploadError && <ErrorBanner message={uploadError} />}

      {!data?.length ? (
        <EmptyState
          title="No documents uploaded"
          description="Upload medical invoices, prescriptions, or discharge summaries to extract structured fields."
        />
      ) : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500 dark:border-slate-800 dark:bg-slate-800/50">
              <tr>
                <th className="px-4 py-3">Filename</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Pages</th>
                <th className="px-4 py-3">OCR Conf</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.map((d: any) => (
                <tr key={d.id}>
                  <td className="px-4 py-3 font-medium">
                    <FileText className="mr-2 inline h-4 w-4 text-slate-400" />
                    {d.original_filename}
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone="info">{d.document_type}</Badge>
                  </td>
                  <td className="px-4 py-3">{d.page_count}</td>
                  <td className="px-4 py-3">
                    {d.ocr_confidence !== null ? `${Math.round(d.ocr_confidence * 100)}%` : 'N/A'}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex gap-2">
                      <Button
                        variant="secondary"
                        className="px-2.5 py-1 text-xs"
                        disabled={reprocessingId === d.id}
                        onClick={async () => {
                          setReprocessingId(d.id);
                          try {
                            await api.reprocessDocument(d.id);
                            await qc.invalidateQueries({ queryKey: ['documents'] });
                          } finally {
                            setReprocessingId(null);
                          }
                        }}
                      >
                        <RefreshCw className={`h-3.5 w-3.5 ${reprocessingId === d.id ? 'animate-spin' : ''}`} />
                        {reprocessingId === d.id ? 'OCR...' : 'Re-run OCR'}
                      </Button>
                      <Link to={`/documents/${d.id}/review`}>
                        <Button variant="secondary" className="px-2.5 py-1 text-xs">
                          <Eye className="h-3.5 w-3.5" /> Review
                        </Button>
                      </Link>
                      <Button
                        variant="ghost"
                        className="px-2 py-1 text-red-600"
                        onClick={() => handleDelete(d.id)}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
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

export function DocumentReviewPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ['document', id],
    queryFn: () => api.getDocument(id!),
    enabled: !!id,
  });
  const [activePage, setActivePage] = useState(1);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [savingId, setSavingId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let url = '';
    fetchAuthenticatedBlobUrl(`/documents/${id}/file`)
      .then((u) => {
        url = u;
        setPreviewUrl(u);
      })
      .catch(() => setPreviewUrl(null));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [id]);

  if (isLoading) return <LoadingState label="Loading document extraction review..." />;
  if (error) return <ErrorBanner message={(error as Error).message} />;

  const pages = data.pages || [];
  const currentPage = pages.find((p: any) => p.page_number === activePage) || pages[0];

  const handleSave = async (fieldId: string, currentVal: string) => {
    setSavingId(fieldId);
    try {
      await api.updateExtraction(data.id, fieldId, edits[fieldId] ?? currentVal);
      await qc.invalidateQueries({ queryKey: ['document', id] });
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
            Extraction Review: {data.original_filename}
          </h1>
          <p className="text-sm text-slate-500">
            Type: {data.document_type} | Engine: {data.ocr_engine} | Pages: {data.page_count}
          </p>
        </div>
        <Badge tone={data.is_scanned ? 'warning' : 'success'}>
          {data.is_scanned ? 'Scanned / OCR' : 'Native Text'}
        </Badge>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">Document Page Viewer</h2>
            <div className="flex items-center gap-2 text-xs">
              <Button
                variant="secondary"
                className="px-2 py-1 text-xs"
                disabled={activePage <= 1}
                onClick={() => setActivePage((p) => p - 1)}
              >
                Prev
              </Button>
              <span>
                Page {activePage} / {data.page_count}
              </span>
              <Button
                variant="secondary"
                className="px-2 py-1 text-xs"
                disabled={activePage >= data.page_count}
                onClick={() => setActivePage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
          <div className="max-h-[260px] overflow-y-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 font-mono text-xs text-slate-700 dark:bg-slate-950 dark:text-slate-300">
            {currentPage?.raw_text || 'No extracted text on this page.'}
          </div>
          {previewUrl && (
            <div className="pt-2">
              <div className="mb-1 text-xs font-medium text-slate-500">Original Document Preview</div>
              {data.mime_type === 'application/pdf' ? (
                <iframe
                  src={`${previewUrl}#page=${activePage}`}
                  title="Document PDF Preview"
                  className="h-64 w-full rounded border border-slate-200 dark:border-slate-800"
                />
              ) : (
                <img
                  src={previewUrl}
                  alt={data.original_filename}
                  className="max-h-64 w-full rounded border border-slate-200 object-contain dark:border-slate-800"
                />
              )}
            </div>
          )}
        </Card>

        <Card className="space-y-3">
          <h2 className="font-semibold">Extracted Fields & Human Verification</h2>
          {!data.extracted_fields?.length ? (
            <p className="text-sm text-slate-500">No structured fields detected automatically.</p>
          ) : (
            <div className="space-y-3">
              {data.extracted_fields.map((f: any) => (
                <div key={f.id} className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold uppercase text-slate-600 dark:text-slate-300">
                      {f.field_name}
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => f.page_number && setActivePage(f.page_number)}
                        className="text-brand-600 hover:underline"
                      >
                        Page {f.page_number || 1}
                      </button>
                      <Badge tone={f.is_verified ? 'success' : f.needs_review ? 'warning' : 'info'}>
                        {f.is_verified ? 'Verified' : `${Math.round(f.confidence * 100)}% conf`}
                      </Badge>
                    </div>
                  </div>
                  <div className="mt-2 flex gap-2">
                    <input
                      type="text"
                      value={edits[f.id] ?? f.field_value ?? ''}
                      onChange={(e) => setEdits({ ...edits, [f.id]: e.target.value })}
                      className="flex-1 rounded border border-slate-300 px-2.5 py-1 text-sm dark:border-slate-700 dark:bg-slate-800"
                    />
                    <Button
                      variant="secondary"
                      className="px-3 py-1 text-xs"
                      disabled={savingId === f.id}
                      onClick={() => handleSave(f.id, f.field_value || '')}
                    >
                      <Check className="h-3.5 w-3.5" /> Verify
                    </Button>
                  </div>
                  {f.original_value !== f.field_value && (
                    <div className="mt-1 text-[11px] text-amber-600">
                      Original OCR value: {f.original_value}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
