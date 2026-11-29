import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { productService } from '../../services/product.service';
import { getApiErrorMessage } from '../../services/api';
import { ProductRecord, ScanListItem } from '../../types';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { ErrorBanner } from '../../components/feedback/ErrorBanner';
import { StatusBadge } from '../../components/common/StatusBadge';

export function ProductDetailPage() {
  const { productId } = useParams<{ productId: string }>();
  const [product, setProduct] = useState<ProductRecord | null>(null);
  const [scans, setScans] = useState<ScanListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    if (!productId) return;
    setLoading(true);
    setError(null);
    try {
      const [prodRes, scansRes] = await Promise.all([
        productService.getProduct(productId),
        productService.getProductScans(productId),
      ]);
      setProduct(prodRes);
      setScans(scansRes);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load product details.'));
    } finally {
      setLoading(false);
    }
  }, [productId]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  if (loading) return <LoadingSpinner label="Loading product record..." />;
  if (error) return <ErrorBanner message={error} onRetry={loadDetail} />;
  if (!product) return null;

  return (
    <div className="space-y-6">
      <Link
        to="/products"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Repository
      </Link>

      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold text-slate-900">{product.name}</h1>
            <p className="text-xs text-slate-500">
              Brand: {product.brand || 'N/A'} • Category: {product.category} • Barcode:{' '}
              {product.barcode || 'N/A'}
            </p>
          </div>
          <StatusBadge status={product.status} size="md" />
        </div>

        <div className="mt-4 grid grid-cols-2 gap-4 border-t border-slate-100 pt-4 text-xs sm:grid-cols-4">
          <div>
            <span className="text-slate-500">First Scanned</span>
            <p className="mt-0.5 font-medium text-slate-900">
              {new Date(product.first_scanned_at).toLocaleString()}
            </p>
          </div>
          <div>
            <span className="text-slate-500">Last Scanned</span>
            <p className="mt-0.5 font-medium text-slate-900">
              {new Date(product.last_scanned_at).toLocaleString()}
            </p>
          </div>
          <div>
            <span className="text-slate-500">Total Scans</span>
            <p className="mt-0.5 font-medium text-slate-900">{product.scan_count}</p>
          </div>
          <div>
            <span className="text-slate-500">Product ID</span>
            <p className="mt-0.5 truncate font-mono text-slate-700">{product.id}</p>
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="mb-3 text-sm font-semibold text-slate-900">Scan History</h2>
        {scans.length === 0 ? (
          <p className="py-6 text-center text-sm text-slate-400">No scans recorded.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2.5 pr-4 font-medium">Scan ID</th>
                  <th className="py-2.5 pr-4 font-medium">Processing</th>
                  <th className="py-2.5 pr-4 font-medium">Compliance</th>
                  <th className="py-2.5 pr-4 font-medium">Dataset</th>
                  <th className="py-2.5 pr-4 font-medium">Timestamp</th>
                  <th className="py-2.5 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {scans.map((s) => (
                  <tr key={s.scan_id} className="hover:bg-slate-50">
                    <td className="py-2.5 pr-4 font-mono text-slate-800">{s.scan_id}</td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge status={s.status} />
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge status={s.overall_status || 'PENDING'} />
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge status={s.dataset_status || 'UNVERIFIED'} />
                    </td>
                    <td className="py-2.5 pr-4 text-slate-500">
                      {new Date(s.created_at).toLocaleString()}
                    </td>
                    <td className="py-2.5 text-right">
                      <Link
                        to={`/results/${s.scan_id}`}
                        className="font-medium text-slate-900 underline"
                      >
                        View Results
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
  );
}
