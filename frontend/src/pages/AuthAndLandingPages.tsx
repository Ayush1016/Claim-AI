import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, CheckCircle2, FileSearch, ShieldCheck } from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { Button, Card, ErrorBanner } from '@/components/ui';

export function LandingPage() {
  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950">
      <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 font-bold text-white">
              C
            </div>
            <span className="text-lg font-bold text-slate-900 dark:text-white">ClaimAI</span>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/login" className="text-sm font-medium text-slate-600 hover:text-slate-900 dark:text-slate-300">
              Sign In
            </Link>
            <Link to="/register">
              <Button>Get Started</Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-16">
        <div className="max-w-3xl">
          <span className="inline-block rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700 dark:bg-brand-900/50 dark:text-brand-100">
            Indian Health Insurance Claim Intelligence
          </span>
          <h1 className="mt-4 text-4xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-5xl">
            Understand your policy, validate medical bills, and prepare evidence-backed claims.
          </h1>
          <p className="mt-4 text-lg text-slate-600 dark:text-slate-300">
            ClaimAI combines deterministic INR reimbursement rules, hybrid RAG policy retrieval, OCR document
            intelligence, and explainable anomaly checks to help policyholders navigate cashless and
            reimbursement claims.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/register">
              <Button className="px-6 py-2.5">
                Create Free Account <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link to="/login">
              <Button variant="secondary" className="px-6 py-2.5">
                Sign In to Workspace
              </Button>
            </Link>
          </div>
          <p className="mt-4 text-xs text-slate-500">
            Advisory Platform: ClaimAI provides evidence-backed assessments and is not an insurer, TPA, or medical authority.
          </p>
        </div>

        <div className="mt-14 grid gap-6 md:grid-cols-3">
          <Card>
            <ShieldCheck className="h-6 w-6 text-brand-600" />
            <h3 className="mt-3 font-semibold text-slate-900 dark:text-white">Policy Clause Intelligence</h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Extract room rent caps, co-payments, waiting periods, and sublimits with page-level citations.
            </p>
          </Card>
          <Card>
            <FileSearch className="h-6 w-6 text-brand-600" />
            <h3 className="mt-3 font-semibold text-slate-900 dark:text-white">Deterministic INR Engine</h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Exact Decimal calculations for proportionate deductions, deductibles, and co-payments—never guessed by an LLM.
            </p>
          </Card>
          <Card>
            <CheckCircle2 className="h-6 w-6 text-brand-600" />
            <h3 className="mt-3 font-semibold text-slate-900 dark:text-white">Readiness & Appeals</h3>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Detect missing documents, billing anomalies, and draft evidence-grounded appeal letters.
            </p>
          </Card>
        </div>
      </main>
    </div>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await login(email, password);
      navigate('/dashboard');
    } catch (err: any) {
      setError(err.message || 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 dark:bg-slate-950">
      <Card className="w-full max-w-md">
        <h1 className="text-xl font-bold text-slate-900 dark:text-white">Sign in to ClaimAI</h1>
        <p className="mt-1 text-sm text-slate-500">Access your policies, claims, and AI assistant.</p>
        <form onSubmit={onSubmit} className="mt-5 space-y-4">
          {error && <ErrorBanner message={error} />}
          <div>
            <label htmlFor="login-email" className="block text-sm font-medium text-slate-700 dark:text-slate-300">Email</label>
            <input
              id="login-email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              placeholder="asha@example.com"
            />
          </div>
          <div>
            <label htmlFor="login-password" className="block text-sm font-medium text-slate-700 dark:text-slate-300">Password</label>
            <input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? 'Signing in...' : 'Sign In'}
          </Button>
        </form>
        <p className="mt-4 text-center text-sm text-slate-500">
          No account?{' '}
          <Link to="/register" className="font-medium text-brand-600 hover:underline">
            Register
          </Link>
        </p>
      </Card>
    </div>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await register(email, password, fullName);
      navigate('/dashboard');
    } catch (err: any) {
      setError(err.message || 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 dark:bg-slate-950">
      <Card className="w-full max-w-md">
        <h1 className="text-xl font-bold text-slate-900 dark:text-white">Create ClaimAI Account</h1>
        <p className="mt-1 text-sm text-slate-500">Start managing health insurance claims locally.</p>
        <form onSubmit={onSubmit} className="mt-5 space-y-4">
          {error && <ErrorBanner message={error} />}
          <div>
            <label htmlFor="reg-fullname" className="block text-sm font-medium text-slate-700 dark:text-slate-300">Full Name</label>
            <input
              id="reg-fullname"
              name="fullName"
              type="text"
              autoComplete="name"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              placeholder="Asha Sharma"
            />
          </div>
          <div>
            <label htmlFor="reg-email" className="block text-sm font-medium text-slate-700 dark:text-slate-300">Email</label>
            <input
              id="reg-email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <div>
            <label htmlFor="reg-password" className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              Password (min 8 chars)
            </label>
            <input
              id="reg-password"
              name="password"
              type="password"
              autoComplete="new-password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? 'Creating Account...' : 'Register'}
          </Button>
        </form>
        <p className="mt-4 text-center text-sm text-slate-500">
          Already registered?{' '}
          <Link to="/login" className="font-medium text-brand-600 hover:underline">
            Sign In
          </Link>
        </p>
      </Card>
    </div>
  );
}
