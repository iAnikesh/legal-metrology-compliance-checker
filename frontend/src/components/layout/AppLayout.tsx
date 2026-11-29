import { useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  ScanLine,
  Package,
  ClipboardCheck,
  Scale,
  FileText,
  Settings,
  LogOut,
  Menu,
  X,
  ShieldCheck,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { UserRole } from '../../types';

interface NavItem {
  label: string;
  to: string;
  icon: typeof LayoutDashboard;
  roles: UserRole[];
}

const NAV_ITEMS: NavItem[] = [
  { label: 'Dashboard', to: '/dashboard', icon: LayoutDashboard, roles: ['ADMIN', 'INSPECTOR', 'REVIEWER', 'PUBLIC'] },
  { label: 'Scan Product', to: '/scan', icon: ScanLine, roles: ['ADMIN', 'INSPECTOR', 'PUBLIC'] },
  { label: 'Products', to: '/products', icon: Package, roles: ['ADMIN', 'INSPECTOR', 'REVIEWER', 'PUBLIC'] },
  { label: 'Review Queue', to: '/review-queue', icon: ClipboardCheck, roles: ['ADMIN', 'REVIEWER'] },
  { label: 'Rules', to: '/rules', icon: Scale, roles: ['ADMIN'] },
  { label: 'Reports', to: '/reports', icon: FileText, roles: ['ADMIN', 'INSPECTOR', 'REVIEWER'] },
  { label: 'Settings', to: '/settings', icon: Settings, roles: ['ADMIN', 'INSPECTOR', 'REVIEWER', 'PUBLIC'] },
];

export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const visibleNavItems = NAV_ITEMS.filter((item) => user && item.roles.includes(user.role));

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 lg:flex">
      {/* Mobile Header */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 lg:hidden">
        <Link to="/dashboard" className="flex items-center gap-2 font-semibold text-slate-900">
          <ShieldCheck className="h-6 w-6 text-slate-800" />
          <span className="text-sm">Legal Metrology</span>
        </Link>
        <button
          type="button"
          aria-label="Toggle navigation"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
          className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100"
        >
          {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      {/* Sidebar */}
      <aside
        className={`${
          mobileMenuOpen ? 'fixed inset-y-0 left-0 z-40 block' : 'hidden'
        } w-64 shrink-0 border-r border-slate-200 bg-white lg:sticky lg:top-0 lg:block lg:h-screen`}
      >
        <div className="flex h-full flex-col">
          <div className="hidden items-center gap-2.5 border-b border-slate-200 px-5 py-4 lg:flex">
            <ShieldCheck className="h-6 w-6 text-slate-800" />
            <div>
              <p className="text-sm font-semibold leading-tight text-slate-900">Legal Metrology</p>
              <p className="text-xs text-slate-500">Compliance Checker</p>
            </div>
          </div>

          <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
            {visibleNavItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setMobileMenuOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>

          <div className="border-t border-slate-200 p-4">
            <div className="mb-3">
              <p className="truncate text-sm font-medium text-slate-900">{user?.name}</p>
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                {user?.role}
              </p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="flex w-full items-center justify-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <LogOut className="h-4 w-4" />
              Sign out
            </button>
          </div>
        </div>
      </aside>

      {/* Backdrop for mobile drawer */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      {/* Main content */}
      <main className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">
        <div className="mx-auto max-w-7xl">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
