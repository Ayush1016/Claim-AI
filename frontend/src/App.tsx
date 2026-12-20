import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from '@/hooks/useAuth';
import { ThemeProvider } from '@/hooks/useTheme';
import { AppLayout } from '@/components/AppLayout';
import { LoadingState } from '@/components/ui';
import { LandingPage, LoginPage, RegisterPage } from '@/pages/AuthAndLandingPages';
import {
  PoliciesPage,
  PolicyComparePage,
  PolicyDetailPage,
  PolicyUploadPage,
} from '@/pages/PolicyPages';
import { DocumentReviewPage, DocumentsPage } from '@/pages/DocumentPages';
import {
  ClaimDetailView,
  ClaimsHistoryPage,
  ClaimWizardPage,
  DashboardPage,
} from '@/pages/ClaimPages';
import {
  AppealsPage,
  ChatPage,
  NotificationsPage,
  SettingsPage,
} from '@/pages/IntelligencePages';
import {
  AdminDashboardPage,
  ReviewerDashboardPage,
} from '@/pages/OpsAndRolePages';

const queryClient = new QueryClient();

function ProtectedRoute({
  children,
  allowedRoles,
}: {
  children: React.ReactNode;
  allowedRoles?: Array<'policyholder' | 'reviewer' | 'admin'>;
}) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Restoring session..." />;
  if (!user) return <Navigate to="/login" replace />;
  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to="/dashboard" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />

            <Route
              element={
                <ProtectedRoute>
                  <AppLayout />
                </ProtectedRoute>
              }
            >
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/policies" element={<PoliciesPage />} />
              <Route path="/policies/upload" element={<PolicyUploadPage />} />
              <Route path="/policies/compare" element={<PolicyComparePage />} />
              <Route path="/policies/:id" element={<PolicyDetailPage />} />

              <Route path="/documents" element={<DocumentsPage />} />
              <Route path="/documents/:id/review" element={<DocumentReviewPage />} />

              <Route path="/claims" element={<ClaimsHistoryPage />} />
              <Route path="/claims/new" element={<ClaimWizardPage />} />
              <Route path="/claims/:id/progress" element={<ClaimDetailView section="progress" />} />
              <Route path="/claims/:id/assessment" element={<ClaimDetailView section="assessment" />} />
              <Route path="/claims/:id/calculation" element={<ClaimDetailView section="calculation" />} />
              <Route path="/claims/:id/readiness" element={<ClaimDetailView section="readiness" />} />
              <Route path="/claims/:id/risks" element={<ClaimDetailView section="risks" />} />
              <Route path="/claims/:id/anomalies" element={<ClaimDetailView section="anomalies" />} />

              <Route path="/appeals" element={<AppealsPage />} />
              <Route path="/chat" element={<ChatPage />} />
              <Route path="/notifications" element={<NotificationsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route
                path="/reviewer"
                element={
                  <ProtectedRoute allowedRoles={['reviewer', 'admin']}>
                    <ReviewerDashboardPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin"
                element={
                  <ProtectedRoute allowedRoles={['admin']}>
                    <AdminDashboardPage />
                  </ProtectedRoute>
                }
              />
            </Route>
          </Routes>
          </BrowserRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}

export default App;
