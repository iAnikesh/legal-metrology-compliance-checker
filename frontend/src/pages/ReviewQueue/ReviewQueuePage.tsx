import { useCallback, useEffect, useState } from 'react';
import { Check, X, RotateCcw } from 'lucide-react';
import { reviewService } from '../../services/review.service';
import { getApiErrorMessage } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { ReviewQueueItem } from '../../types';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { ErrorBanner } from '../../components/feedback/ErrorBanner';
import { EmptyState } from '../../components/common/EmptyState';
import { StatusBadge } from '../../components/common/StatusBadge';
import { AuthenticatedImage } from '../../components/common/AuthenticatedImage';

export function ReviewQueuePage() {
  const { hasRole } = useAuth();
  const canReview = hasRole(['ADMIN', 'REVIEWER']);

  const [queue, setQueue] = useState<ReviewQueueItem[]>([]);
  const [selectedItem, setSelectedItem] = useState<ReviewQueueItem | null>(null);
  const [comment, setComment] = useState('');
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await reviewService.listQueue();
      setQueue(items);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load review queue.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  const selectScan = async (scanId: string) => {
    setDetailLoading(true);
    setError(null);
    try {
      const detail = await reviewService.getReviewDetail(scanId);
      setSelectedItem(detail);
      setComment(detail.reviewer_comment || '');
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load review details.'));
    } finally {
      setDetailLoading(false);
    }
  };

  const handleAction = async (action: 'approve' | 'reject' | 'correction') => {
    if (!selectedItem) return;
    setSubmitting(true);
    setError(null);
    try {
      const text =
        action === 'correction'
          ? `[CORRECTION REQUESTED] ${comment || 'Please verify extracted fields'}`
          : comment || 'Reviewed manually';

      if (action === 'approve') {
        await reviewService.approve(selectedItem.scan_id, text);
      } else {
        await reviewService.reject(selectedItem.scan_id, text);
      }
      setSelectedItem(null);
      setComment('');
      await loadQueue();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to submit review decision.'));
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <LoadingSpinner label="Loading review queue..." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Review Queue</h1>
        <p className="text-sm text-slate-500">
          Inspect low-confidence scans, new product designs, reader disagreements, and quarantined records.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadQueue} />}

      {queue.length === 0 ? (
        <EmptyState
          title="Review queue is empty"
          description="There are no pending scans or dataset approvals awaiting review."
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Queue List */}
          <div className="space-y-2.5 lg:col-span-5">
            {queue.map((item) => {
              const active = selectedItem?.scan_id === item.scan_id;
              return (
                <button
                  key={item.scan_id}
                  type="button"
                  onClick={() => void selectScan(item.scan_id)}
                  className={`w-full rounded-lg border bg-white p-4 text-left transition-colors ${
                    active
                      ? 'border-slate-900 ring-1 ring-slate-900'
                      : 'border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-slate-900">
                      {item.product_name || `Scan ${item.scan_id.slice(0, 8)}`}
                    </span>
                    <StatusBadge status={item.status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-600">{item.reason}</p>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
                    <span>Category: {item.category || '-'}</span>
                    <span>{new Date(item.created_at).toLocaleDateString()}</span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Review Detail */}
          <div className="lg:col-span-7">
            {detailLoading ? (
              <LoadingSpinner label="Loading review details..." />
            ) : !selectedItem ? (
              <div className="rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
                Select a queue item on the left to inspect OCR output, AI extractions, and submit a review decision.
              </div>
            ) : (
              <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
                <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900">
                      {selectedItem.product_name || selectedItem.scan_id}
                    </h2>
                    <p className="text-xs text-slate-500">Reason: {selectedItem.reason}</p>
                  </div>
                  <StatusBadge status={selectedItem.status} />
                </div>

                {/* Original Images */}
                {selectedItem.images && selectedItem.images.length > 0 && (
                  <div>
                    <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Original Product Images
                    </h3>
                    <div className="grid grid-cols-2 gap-3">
                      {selectedItem.images.map((img) => (
                        <AuthenticatedImage
                          key={img.image_id}
                          src={img.url}
                          alt={img.file_name || 'Product'}
                          className="h-44 w-full rounded border border-slate-200 bg-slate-50 object-contain"
                        />
                      ))}
                    </div>
                  </div>
                )}

                {/* OCR Results */}
                {selectedItem.ocr_results && selectedItem.ocr_results.length > 0 && (
                  <div>
                    <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      OCR Results
                    </h3>
                    <div className="max-h-36 overflow-y-auto rounded border border-slate-200 bg-slate-50 p-3 font-mono text-xs text-slate-700">
                      {selectedItem.ocr_results.map((ocr, i) => (
                        <div key={i} className="py-0.5">
                          {ocr.text}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Extracted Fields */}
                {selectedItem.extracted_fields && (
                  <div>
                    <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      AI Extracted Fields
                    </h3>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 text-xs">
                      {Object.entries(selectedItem.extracted_fields).map(([key, val]) => (
                        <div key={key} className="rounded border border-slate-200 p-2">
                          <span className="font-medium text-slate-600">{key}:</span>{' '}
                          <span className="text-slate-900">{val.ai_value || 'Missing'}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Reviewer Comment & Actions */}
                {canReview && (
                  <div className="border-t border-slate-200 pt-4 space-y-3">
                    <div>
                      <label
                        htmlFor="reviewerComment"
                        className="block text-xs font-medium text-slate-700"
                      >
                        Reviewer Comment
                      </label>
                      <textarea
                        id="reviewerComment"
                        rows={3}
                        value={comment}
                        onChange={(e) => setComment(e.target.value)}
                        placeholder="Add verification notes or correction instructions..."
                        className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-xs focus:border-slate-900 focus:outline-none"
                      />
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={submitting}
                        onClick={() => void handleAction('approve')}
                        className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Approve
                      </button>
                      <button
                        type="button"
                        disabled={submitting}
                        onClick={() => void handleAction('correction')}
                        className="inline-flex items-center gap-1.5 rounded-md bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-50"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Request Correction
                      </button>
                      <button
                        type="button"
                        disabled={submitting}
                        onClick={() => void handleAction('reject')}
                        className="inline-flex items-center gap-1.5 rounded-md bg-red-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-700 disabled:opacity-50"
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
