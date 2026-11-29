import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  CheckCircle2,
  ClipboardList,
  Clock,
  Package,
  ScanLine,
  XCircle,
  AlertTriangle,
} from 'lucide-react';
import { dashboardService } from '../../services/dashboard.service';
import { getApiErrorMessage } from '../../services/api';
import {
  ComplianceDistributionItem,
  DashboardSummary,
  ScanListItem,
  TopViolationItem,
} from '../../types';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { ErrorBanner } from '../../components/feedback/ErrorBanner';
import { EmptyState } from '../../components/common/EmptyState';
import { StatusBadge } from '../../components/common/StatusBadge';

const COMPLIANCE_COLORS: Record<string, string> = {
  PASS: '#10b981',
  FAIL: '#ef4444',
  NEEDS_REVIEW: '#f59e0b',
  PENDING: '#9ca3af',
};

export function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [distribution, setDistribution] = useState<ComplianceDistributionItem[]>([]);
  const [violations, setViolations] = useState<TopViolationItem[]>([]);
  const [recentScans, setRecentScans] = useState<ScanListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, distRes, violRes, recentRes] = await Promise.all([
        dashboardService.getSummary(),
        dashboardService.getComplianceDistribution(),
        dashboardService.getTopViolations(),
        dashboardService.getRecentScans(),
      ]);
      setSummary(sumRes);
      setDistribution(distRes);
      setViolations(violRes);
      setRecentScans(recentRes);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load dashboard data from backend.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  if (loading) return <LoadingSpinner label="Loading dashboard metrics..." />;

  const hasData =
    summary &&
    (summary.total_products > 0 || summary.total_inspections > 0 || recentScans.length > 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Compliance Dashboard</h1>
          <p className="text-sm text-slate-500">
            Real-time Legal Metrology inspection overview and compliance analytics.
          </p>
        </div>
        <Link
          to="/scan"
          className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          <ScanLine className="h-4 w-4" />
          New Product Scan
        </Link>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadDashboard} />}

      {!error && !hasData ? (
        <EmptyState
          title="No products scanned yet"
          description="Submit your first packaged product scan to view compliance metrics, violation trends, and recent inspections."
          action={
            <Link
              to="/scan"
              className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              <ScanLine className="h-4 w-4" />
              Scan First Product
            </Link>
          }
        />
      ) : null}

      {summary && (
        <>
          {/* Summary Cards */}
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <SummaryCard
              label="Total Products"
              value={summary.total_products}
              icon={<Package className="h-4 w-4 text-slate-600" />}
            />
            <SummaryCard
              label="Total Inspections"
              value={summary.total_inspections}
              icon={<ClipboardList className="h-4 w-4 text-slate-600" />}
            />
            <SummaryCard
              label="PASS"
              value={summary.pass_count}
              accent="text-emerald-700"
              icon={<CheckCircle2 className="h-4 w-4 text-emerald-600" />}
            />
            <SummaryCard
              label="FAIL"
              value={summary.fail_count}
              accent="text-red-700"
              icon={<XCircle className="h-4 w-4 text-red-600" />}
            />
            <SummaryCard
              label="NEEDS REVIEW"
              value={summary.needs_review_count}
              accent="text-amber-700"
              icon={<AlertTriangle className="h-4 w-4 text-amber-600" />}
            />
            <SummaryCard
              label="Pending Reviews"
              value={summary.pending_reviews}
              accent="text-slate-700"
              icon={<Clock className="h-4 w-4 text-slate-500" />}
            />
          </div>

          {/* Charts Row 1 */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="mb-4 text-sm font-semibold text-slate-900">
                Compliance Distribution
              </h2>
              {distribution.length === 0 ? (
                <p className="py-12 text-center text-sm text-slate-400">No distribution data</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={distribution}
                        dataKey="count"
                        nameKey="status"
                        cx="50%"
                        cy="50%"
                        innerRadius={55}
                        outerRadius={90}
                        paddingAngle={2}
                      >
                        {distribution.map((entry) => (
                          <Cell
                            key={entry.status}
                            fill={COMPLIANCE_COLORS[entry.status.toUpperCase()] ?? '#64748b'}
                          />
                        ))}
                      </Pie>
                      <Tooltip />
                      <Legend />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="mb-4 text-sm font-semibold text-slate-900">
                Most Common Violations
              </h2>
              {violations.length === 0 ? (
                <p className="py-12 text-center text-sm text-slate-400">No violations recorded</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={violations} layout="vertical" margin={{ left: 16, right: 16 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" allowDecimals={false} />
                      <YAxis
                        type="category"
                        dataKey="rule_id"
                        width={95}
                        tick={{ fontSize: 12 }}
                      />
                      <Tooltip />
                      <Bar dataKey="count" fill="#ef4444" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          {/* Charts Row 2 */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-2">
              <h2 className="mb-4 text-sm font-semibold text-slate-900">Inspection Trends</h2>
              {!summary.inspection_trends || summary.inspection_trends.length === 0 ? (
                <p className="py-12 text-center text-sm text-slate-400">
                  No trend data available yet
                </p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={summary.inspection_trends}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="date" tick={{ fontSize: 12 }} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Legend />
                      <Line type="monotone" dataKey="pass" stroke="#10b981" name="PASS" />
                      <Line type="monotone" dataKey="fail" stroke="#ef4444" name="FAIL" />
                      <Line
                        type="monotone"
                        dataKey="needs_review"
                        stroke="#f59e0b"
                        name="NEEDS REVIEW"
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="mb-4 text-sm font-semibold text-slate-900">
                Product Category Distribution
              </h2>
              {!summary.category_distribution || summary.category_distribution.length === 0 ? (
                <p className="py-12 text-center text-sm text-slate-400">No category data</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={summary.category_distribution}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="category" tick={{ fontSize: 12 }} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#334155" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          {/* Ingredient Alerts & Recent Activity */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">Ingredient Alerts</h2>
              {!summary.ingredient_alerts || summary.ingredient_alerts.length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-400">
                  No ingredient alerts detected
                </p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {summary.ingredient_alerts.map((alert) => (
                    <li
                      key={alert.name}
                      className="flex items-center justify-between py-2.5 text-sm"
                    >
                      <div>
                        <p className="font-medium text-slate-800">{alert.name}</p>
                        <p className="text-xs text-slate-500">{alert.count} detections</p>
                      </div>
                      <StatusBadge status={alert.status} />
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-2">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">
                  Recent Scans &amp; Inspections
                </h2>
                <Link to="/products" className="text-xs font-medium text-slate-700 hover:underline">
                  View Repository
                </Link>
              </div>
              {recentScans.length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-400">No recent scans</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 text-xs text-slate-500">
                        <th className="pb-2 font-medium">Product</th>
                        <th className="pb-2 font-medium">Category</th>
                        <th className="pb-2 font-medium">Status</th>
                        <th className="pb-2 font-medium">Date</th>
                        <th className="pb-2 text-right font-medium">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {recentScans.map((scan) => (
                        <tr key={scan.scan_id} className="hover:bg-slate-50">
                          <td className="py-2.5 font-medium text-slate-900">
                            {scan.product_name || scan.scan_id.slice(0, 8)}
                          </td>
                          <td className="py-2.5 capitalize text-slate-600">
                            {scan.category || '-'}
                          </td>
                          <td className="py-2.5">
                            <StatusBadge status={scan.overall_status || scan.status} />
                          </td>
                          <td className="py-2.5 text-xs text-slate-500">
                            {new Date(scan.created_at).toLocaleDateString()}
                          </td>
                          <td className="py-2.5 text-right">
                            <Link
                              to={`/results/${scan.scan_id}`}
                              className="text-xs font-medium text-slate-900 underline"
                            >
                              Inspect
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function SummaryCard({
  label,
  value,
  icon,
  accent = 'text-slate-900',
}: {
  label: string;
  value: number;
  icon: React.ReactNode;
  accent?: string;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-slate-500">{label}</span>
        {icon}
      </div>
      <p className={`mt-2 text-2xl font-semibold ${accent}`}>{value}</p>
    </div>
  );
}
