import React, { useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Bell,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FileCheck,
  FileSpreadsheet,
  FileText,
  GitCompare,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Plus,
  Scale,
  Settings,
  Shield,
  ShieldCheck,
  X,
} from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { ThemeToggleButton } from '@/hooks/useTheme';

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  end?: boolean;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  const navGroups: NavGroup[] = [
    {
      title: 'Overview',
      items: [{ to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard }],
    },
    {
      title: 'Policies & Docs',
      items: [
        { to: '/policies', label: 'Policies', icon: Shield, end: true },
        { to: '/policies/compare', label: 'Compare Policies', icon: GitCompare },
        { to: '/documents', label: 'Documents', icon: FileSpreadsheet },
      ],
    },
    {
      title: 'Claims & AI',
      items: [
        { to: '/claims/new', label: 'New Claim', icon: FileCheck },
        { to: '/claims', label: 'Claim History', icon: FileText, end: true },
        { to: '/appeals', label: 'Appeal Assistant', icon: Scale },
        { to: '/chat', label: 'AI Assistant', icon: MessageSquare },
      ],
    },
    {
      title: 'Account',
      items: [
        { to: '/notifications', label: 'Notifications', icon: Bell },
        { to: '/settings', label: 'Settings', icon: Settings },
      ],
    },
  ];

  const staffItems: NavItem[] = [];
  if (user?.role === 'reviewer' || user?.role === 'admin') {
    staffItems.push({ to: '/reviewer', label: 'Reviewer Queue', icon: ClipboardCheck });
  }
  if (user?.role === 'admin') {
    staffItems.push({ to: '/admin', label: 'Admin Console', icon: ShieldCheck });
  }
  if (staffItems.length > 0) {
    navGroups.push({ title: 'Staff', items: staffItems });
  }

  const handleLogout = async () => {
    setMobileMenuOpen(false);
    await logout();
    navigate('/login');
  };

  const renderNavLink = (item: NavItem, isCollapsed: boolean, onClick?: () => void) => {
    const Icon = item.icon;
    return (
      <NavLink
        key={item.to}
        to={item.to}
        end={item.end}
        onClick={onClick}
        title={isCollapsed ? item.label : undefined}
        className={({ isActive }) =>
          `group flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150 ${
            isCollapsed ? 'justify-center px-2' : ''
          } ${
            isActive
              ? 'bg-brand-50 text-brand-700 dark:bg-brand-950/70 dark:text-brand-300'
              : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/80 dark:hover:text-slate-100'
          }`
        }
      >
        <Icon className="h-4 w-4 shrink-0" />
        {!isCollapsed && <span className="truncate">{item.label}</span>}
      </NavLink>
    );
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900 transition-colors duration-200 dark:bg-slate-950 dark:text-slate-100">
      {/* Desktop Collapsible Sidebar */}
      <aside
        className={`hidden shrink-0 flex-col border-r border-slate-200 bg-white transition-all duration-200 dark:border-slate-800 dark:bg-slate-900 md:flex ${
          collapsed ? 'w-[72px] p-3' : 'w-64 p-4'
        }`}
      >
        <Link
          to="/dashboard"
          className={`mb-5 flex items-center gap-2.5 px-1.5 ${collapsed ? 'justify-center' : ''}`}
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white shadow-sm">
            C
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="text-base font-bold tracking-tight text-slate-900 dark:text-white">
                ClaimAI
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">
                Claim Intelligence
              </div>
            </div>
          )}
        </Link>

        <nav className="flex-1 space-y-5 overflow-y-auto">
          {navGroups.map((group) => (
            <div key={group.title}>
              {!collapsed && (
                <div className="mb-1.5 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                  {group.title}
                </div>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => renderNavLink(item, collapsed))}
              </div>
            </div>
          ))}
        </nav>

        <div className="mt-4 border-t border-slate-200 pt-3 dark:border-slate-800">
          {!collapsed && (
            <div className="mb-2.5 rounded-lg bg-slate-50 px-3 py-2 dark:bg-slate-800/60">
              <div className="truncate text-xs font-medium text-slate-800 dark:text-slate-200">
                {user?.full_name}
              </div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-brand-600 dark:text-brand-400">
                {user?.role}
              </div>
            </div>
          )}
          <button
            type="button"
            onClick={handleLogout}
            title="Sign Out"
            className={`flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700`}
          >
            <LogOut className="h-3.5 w-3.5 shrink-0" />
            {!collapsed && <span>Sign Out</span>}
          </button>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Unified Application Header */}
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95 sm:px-6">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              aria-label="Toggle navigation menu"
              className="inline-flex rounded-lg border border-slate-200 p-2 text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800 md:hidden"
            >
              {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
            <button
              type="button"
              onClick={() => setCollapsed((v) => !v)}
              aria-label="Collapse sidebar"
              className="hidden rounded-lg border border-slate-200 p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200 md:inline-flex"
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
            </button>
            <Link to="/dashboard" className="flex items-center gap-2 md:hidden">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-brand-600 text-xs font-bold text-white">
                C
              </div>
              <span className="text-sm font-bold text-slate-900 dark:text-white">ClaimAI</span>
            </Link>
            <span className="hidden text-xs text-slate-500 dark:text-slate-400 lg:inline">
              Advisory platform — evidence-backed claim intelligence, not an insurer or TPA.
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <Link
              to="/claims/new"
              className="hidden items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-medium text-white shadow-sm transition-colors hover:bg-brand-700 sm:inline-flex"
            >
              <Plus className="h-3.5 w-3.5" /> New Claim
            </Link>
            <ThemeToggleButton />
          </div>
        </header>

        {/* Mobile Slide-Down Drawer */}
        {mobileMenuOpen && (
          <div className="border-b border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 md:hidden">
            <nav className="space-y-4">
              {navGroups.map((group) => (
                <div key={group.title}>
                  <div className="mb-1 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                    {group.title}
                  </div>
                  <div className="space-y-0.5">
                    {group.items.map((item) =>
                      renderNavLink(item, false, () => setMobileMenuOpen(false))
                    )}
                  </div>
                </div>
              ))}
            </nav>
            <div className="mt-4 border-t border-slate-200 pt-3 dark:border-slate-800">
              <button
                type="button"
                onClick={handleLogout}
                className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <LogOut className="h-3.5 w-3.5" /> Sign Out
              </button>
            </div>
          </div>
        )}

        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <div className="mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
