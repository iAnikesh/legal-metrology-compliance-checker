import { useAuth } from '../../context/AuthContext';

export function SettingsPage() {
  const { user } = useAuth();
  const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Settings</h1>
        <p className="text-sm text-slate-500">Account profile and API integration configuration.</p>
      </div>

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">Authenticated User</h2>
          <div className="space-y-2 text-xs text-slate-600">
            <p>
              <span className="font-medium text-slate-800">Name:</span> {user?.name}
            </p>
            <p>
              <span className="font-medium text-slate-800">Role:</span> {user?.role}
            </p>
            <p>
              <span className="font-medium text-slate-800">User ID:</span>{' '}
              <span className="font-mono">{user?.id}</span>
            </p>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">Backend Connection</h2>
          <div className="space-y-2 text-xs text-slate-600">
            <p>
              <span className="font-medium text-slate-800">API Base URL:</span>{' '}
              <span className="font-mono">{apiBaseUrl}</span>
            </p>
            <p className="text-slate-500">
              Configured via <code className="rounded bg-slate-100 px-1">VITE_API_BASE_URL</code>.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
