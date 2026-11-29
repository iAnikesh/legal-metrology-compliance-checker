import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Search, ChevronLeft, ChevronRight } from 'lucide-react';
import { productService } from '../../services/product.service';
import { getApiErrorMessage } from '../../services/api';
import { ProductRecord } from '../../types';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { ErrorBanner } from '../../components/feedback/ErrorBanner';
import { EmptyState } from '../../components/common/EmptyState';
import { StatusBadge } from '../../components/common/StatusBadge';

export function ProductsPage() {
  const [products, setProducts] = useState<ProductRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const limit = 15;

  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadProducts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await productService.listProducts({
        search: search.trim() || undefined,
        category: category || undefined,
        status: status || undefined,
        page,
        limit,
      });

      if (Array.isArray(res)) {
        setProducts(res);
        setTotal(res.length);
      } else {
        setProducts(res.items ?? []);
        setTotal(res.total ?? 0);
      }
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load product repository.'));
    } finally {
      setLoading(false);
    }
  }, [search, category, status, page]);

  useEffect(() => {
    void loadProducts();
  }, [loadProducts]);

  const totalPages = Math.max(1, Math.ceil(total / limit));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Product Repository</h1>
        <p className="text-sm text-slate-500">
          Searchable catalog of all scanned products, including unverified and quarantined designs.
        </p>
      </div>

      {/* Filters */}
      <div className="grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-4">
        <div className="relative sm:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search by product name, brand, or barcode..."
            className="w-full rounded-md border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-slate-900 focus:outline-none"
          />
        </div>

        <select
          value={category}
          onChange={(e) => {
            setPage(1);
            setCategory(e.target.value);
          }}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
        >
          <option value="">All Categories</option>
          <option value="food">Food &amp; Beverages</option>
          <option value="cosmetics">Cosmetics</option>
          <option value="pharmaceuticals">Pharmaceuticals</option>
          <option value="electronics">Electronics</option>
          <option value="packaged_goods">Packaged Goods</option>
        </select>

        <select
          value={status}
          onChange={(e) => {
            setPage(1);
            setStatus(e.target.value);
          }}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="VERIFIED">VERIFIED</option>
          <option value="UNVERIFIED">UNVERIFIED</option>
          <option value="QUARANTINE">QUARANTINE</option>
        </select>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadProducts} />}

      {loading ? (
        <LoadingSpinner label="Loading product repository..." />
      ) : products.length === 0 ? (
        <EmptyState
          title="No products found"
          description="Try adjusting your search filters or scan a new packaged product."
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-medium">Product Name</th>
                  <th className="px-4 py-3 font-medium">Brand</th>
                  <th className="px-4 py-3 font-medium">Category</th>
                  <th className="px-4 py-3 font-medium">Barcode</th>
                  <th className="px-4 py-3 font-medium">First Scanned</th>
                  <th className="px-4 py-3 font-medium">Last Scanned</th>
                  <th className="px-4 py-3 font-medium">Scans</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 text-right font-medium">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {products.map((product) => (
                  <tr key={product.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-medium text-slate-900">
                      <div className="flex items-center gap-2">
                        <span>{product.name}</span>
                        {product.novelty_status === 'NEW' && <StatusBadge status="NEW" />}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{product.brand || '-'}</td>
                    <td className="px-4 py-3 capitalize text-slate-600">{product.category}</td>
                    <td className="px-4 py-3 font-mono text-slate-600">
                      {product.barcode || '-'}
                    </td>
                    <td className="px-4 py-3 text-slate-500">
                      {new Date(product.first_scanned_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-3 text-slate-500">
                      {new Date(product.last_scanned_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-800">{product.scan_count}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={product.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/products/${product.id}`}
                        className="font-medium text-slate-900 underline"
                      >
                        View
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
            <span>
              Page {page} of {totalPages} ({total} total)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Prev
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
