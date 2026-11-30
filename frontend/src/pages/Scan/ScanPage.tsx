import { ChangeEvent, FormEvent, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Loader2,
  Trash2,
  Upload,
  XCircle,
  ArrowRight,
} from 'lucide-react';
import { scanService } from '../../services/scan.service';
import { getApiErrorMessage } from '../../services/api';
import { PanelType, ScanDetail, ScanQualityResponse, ScanUploadConfig } from '../../types';
import { ErrorBanner } from '../../components/feedback/ErrorBanner';
import { StatusBadge } from '../../components/common/StatusBadge';

interface StagedImage {
  id: string;
  file: File;
  previewUrl: string;
  panelType: PanelType;
  validationError?: string;
  uploadStatus: 'ready' | 'uploading' | 'uploaded' | 'error';
}

const PROCESSING_STAGES = [
  { key: 'UPLOADING', label: 'Uploading images' },
  { key: 'CHECKING_QUALITY', label: 'Checking image quality' },
  { key: 'OCR_PROCESSING', label: 'Reading text using OCR' },
  { key: 'EXTRACTING', label: 'Extracting product information' },
  { key: 'CHECKING_COMPLIANCE', label: 'Checking compliance rules' },
  { key: 'SCREENING_INGREDIENTS', label: 'Screening ingredients' },
  { key: 'COMPLETED', label: 'Completed' },
] as const;

const TERMINAL_STATUSES = new Set([
  'COMPLETED',
  'FAILED',
  'FAILED_QUALITY',
  'FAILED_OCR',
  'FAILED_EXTRACTION',
]);

const STATUS_TO_STAGE_INDEX: Record<string, number> = {
  UPLOADING: 0,
  RECEIVED: 0,
  PROCESSING: 1,
  QUALITY_CHECK: 1,
  CHECKING_QUALITY: 1,
  OCR: 2,
  OCR_PROCESSING: 2,
  EXTRACTION: 3,
  EXTRACTING: 3,
  RULE_CHECK: 4,
  CHECKING_COMPLIANCE: 4,
  SCREENING_INGREDIENTS: 5,
  COMPLETED: 6,
};

const FAILURE_STAGE_INDEX: Record<string, number> = {
  FAILED_QUALITY: 1,
  FAILED_OCR: 2,
  FAILED_EXTRACTION: 3,
};

const CATEGORIES = [
  { value: 'food', label: 'Food & Beverages' },
  { value: 'cosmetics', label: 'Cosmetics & Personal Care' },
  { value: 'pharmaceuticals', label: 'Pharmaceuticals' },
  { value: 'electronics', label: 'Electronics' },
  { value: 'packaged_goods', label: 'General Packaged Goods' },
];

const DEFAULT_UPLOAD_CONFIG: ScanUploadConfig = {
  max_upload_size_mb: 10,
  max_upload_files: 10,
  allowed_extensions: ['jpg', 'jpeg', 'png', 'webp'],
};

export function ScanPage() {
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);
  const previewUrlsRef = useRef<Set<string>>(new Set());
  const pollTimerRef = useRef<number | null>(null);
  const pollInFlightRef = useRef(false);

  const [uploadConfig, setUploadConfig] = useState<ScanUploadConfig>(DEFAULT_UPLOAD_CONFIG);
  const [images, setImages] = useState<StagedImage[]>([]);
  const [category, setCategory] = useState('food');
  const [productName, setProductName] = useState('');
  const [defaultPanel, setDefaultPanel] = useState<PanelType>('front');
  const [allowPoorQuality, setAllowPoorQuality] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [activeScanId, setActiveScanId] = useState<string | null>(null);
  const [scanDetail, setScanDetail] = useState<ScanDetail | null>(null);
  const [qualityResult, setQualityResult] = useState<ScanQualityResponse | null>(null);

  // Sync upload rules from backend configuration once on mount
  useEffect(() => {
    let mounted = true;
    scanService
      .getUploadConfig()
      .then((cfg) => {
        if (mounted && cfg?.max_upload_size_mb && cfg?.max_upload_files) {
          setUploadConfig(cfg);
        }
      })
      .catch(() => {
        // Keep defaults synchronized with backend config fallback
      });
    return () => {
      mounted = false;
    };
  }, []);

  // Clean up remaining object URLs only when component unmounts
  useEffect(() => {
    const urls = previewUrlsRef.current;
    return () => {
      urls.forEach((url) => URL.revokeObjectURL(url));
      urls.clear();
    };
  }, []);

  const validateAndStageFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setError(null);

    const incoming = Array.from(fileList);
    const remainingSlots = Math.max(0, uploadConfig.max_upload_files - images.length);
    if (incoming.length > remainingSlots) {
      setError(
        `Maximum ${uploadConfig.max_upload_files} images allowed per scan. ${remainingSlots} slot(s) remaining.`
      );
    }

    const acceptedBatch = incoming.slice(0, remainingSlots);
    const maxBytes = uploadConfig.max_upload_size_mb * 1024 * 1024;
    const allowedExts = new Set(uploadConfig.allowed_extensions.map((ext) => ext.toLowerCase()));

    const added: StagedImage[] = acceptedBatch.map((file) => {
      const ext = file.name.includes('.') ? file.name.split('.').pop()?.toLowerCase() || '' : '';
      let validationError: string | undefined;

      if (!file.type.startsWith('image/') && !allowedExts.has(ext)) {
        validationError = `Unsupported file type. Allowed formats: ${uploadConfig.allowed_extensions.join(', ').toUpperCase()}.`;
      } else if (ext && !allowedExts.has(ext)) {
        validationError = `Unsupported extension '.${ext}'. Allowed formats: ${uploadConfig.allowed_extensions.join(', ').toUpperCase()}.`;
      } else if (file.size === 0) {
        validationError = 'File is empty (0 bytes).';
      } else if (file.size > maxBytes) {
        validationError = `File exceeds ${uploadConfig.max_upload_size_mb} MB server limit.`;
      }

      const previewUrl = URL.createObjectURL(file);
      previewUrlsRef.current.add(previewUrl);

      return {
        id: `${file.name}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        previewUrl,
        panelType: defaultPanel,
        validationError,
        uploadStatus: validationError ? 'error' : 'ready',
      };
    });

    if (added.length > 0) {
      setImages((prev) => [...prev, ...added]);
    }
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    validateAndStageFiles(e.target.files);
    e.target.value = '';
  };

  const removeImage = (id: string) => {
    setImages((prev) => {
      const target = prev.find((img) => img.id === id);
      if (target) {
        URL.revokeObjectURL(target.previewUrl);
        previewUrlsRef.current.delete(target.previewUrl);
      }
      return prev.filter((img) => img.id !== id);
    });
  };

  const updateImagePanel = (id: string, panelType: PanelType) => {
    setImages((prev) => prev.map((img) => (img.id === id ? { ...img, panelType } : img)));
  };

  // Poll backend for real processing status without duplicate requests or timer leaks
  useEffect(() => {
    if (!activeScanId) return;
    let cancelled = false;

    const clearPendingTimer = () => {
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }
    };

    const pollStatus = async () => {
      if (cancelled || pollInFlightRef.current) return;
      pollInFlightRef.current = true;
      try {
        const statusRes = await scanService.getScanStatus(activeScanId);
        if (cancelled) return;

        if (statusRes.quality) {
          setQualityResult(statusRes.quality);
        }

        setScanDetail((prev) => ({
          scan_id: activeScanId,
          product_id: prev?.product_id ?? '',
          status: statusRes.status,
          current_stage: statusRes.current_stage,
          error_message: statusRes.error_message,
          processing_time_ms: statusRes.processing_time_ms,
          quality: statusRes.quality ?? prev?.quality,
        }));

        if (TERMINAL_STATUSES.has(statusRes.status)) {
          clearPendingTimer();
          if (statusRes.status === 'COMPLETED') {
            const fullDetail = await scanService.getScan(activeScanId);
            if (!cancelled) {
              setScanDetail(fullDetail);
              if (fullDetail.quality) setQualityResult(fullDetail.quality);
            }
          } else {
            setError(statusRes.error_message || 'Scan processing failed on the backend.');
          }
          return;
        }

        clearPendingTimer();
        pollTimerRef.current = window.setTimeout(() => {
          void pollStatus();
        }, 1500);
      } catch (err) {
        if (!cancelled) {
          clearPendingTimer();
          setError(getApiErrorMessage(err, 'Failed to fetch scan processing status.'));
        }
      } finally {
        pollInFlightRef.current = false;
      }
    };

    void pollStatus();

    return () => {
      cancelled = true;
      clearPendingTimer();
      pollInFlightRef.current = false;
    };
  }, [activeScanId]);

  const submitScan = async (overridePoor: boolean) => {
    setError(null);
    setQualityResult(null);
    setScanDetail(null);
    setActiveScanId(null);

    const validImages = images.filter((img) => !img.validationError);
    if (validImages.length === 0) {
      setError('Please add at least one valid product image before submitting.');
      return;
    }

    setSubmitting(true);
    setUploadProgress(null);
    setImages((prev) =>
      prev.map((img) => (img.validationError ? img : { ...img, uploadStatus: 'uploading' }))
    );

    try {
      const res = await scanService.submitScan(
        {
          images: validImages.map((img) => img.file),
          category,
          product_name: productName.trim() || undefined,
          panel_type: validImages[0].panelType,
          panel_types: validImages.map((img) => img.panelType),
          allow_poor_quality: overridePoor,
        },
        (pct) => setUploadProgress(pct)
      );

      setImages((prev) =>
        prev.map((img) => (img.validationError ? img : { ...img, uploadStatus: 'uploaded' }))
      );
      setScanDetail({
        scan_id: res.scan_id,
        product_id: res.product_id,
        status: (res.status as ScanDetail['status']) || 'PROCESSING',
        current_stage: res.current_stage || 'CHECKING_QUALITY',
      });
      setActiveScanId(res.scan_id);
    } catch (err) {
      setImages((prev) =>
        prev.map((img) => (img.validationError ? img : { ...img, uploadStatus: 'error' }))
      );
      setError(getApiErrorMessage(err, 'Failed to submit scan to backend.'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await submitScan(allowPoorQuality);
  };

  const getStageState = (stageKey: string): 'done' | 'active' | 'pending' | 'failed' => {
    const stageIndex = PROCESSING_STAGES.findIndex((s) => s.key === stageKey);
    if (submitting && !scanDetail) {
      return stageIndex === 0 ? 'active' : 'pending';
    }
    if (!scanDetail) return 'pending';

    if (scanDetail.status === 'COMPLETED') {
      return 'done';
    }

    if (
      scanDetail.status === 'FAILED' ||
      scanDetail.status === 'FAILED_QUALITY' ||
      scanDetail.status === 'FAILED_OCR' ||
      scanDetail.status === 'FAILED_EXTRACTION'
    ) {
      const failedIdx =
        FAILURE_STAGE_INDEX[scanDetail.status] ??
        STATUS_TO_STAGE_INDEX[scanDetail.current_stage || ''] ??
        1;
      if (stageIndex < failedIdx) return 'done';
      if (stageIndex === failedIdx) return 'failed';
      return 'pending';
    }

    const activeKey = scanDetail.current_stage || scanDetail.status;
    const currentIndex =
      STATUS_TO_STAGE_INDEX[activeKey] ?? STATUS_TO_STAGE_INDEX[scanDetail.status] ?? 1;

    if (stageIndex < currentIndex) return 'done';
    if (stageIndex === currentIndex) return 'active';
    return 'pending';
  };

  const hasPoorOverrideCandidate =
    scanDetail?.status === 'FAILED_QUALITY' &&
    Boolean(qualityResult?.images?.some((img) => img.quality_status === 'POOR')) &&
    !allowPoorQuality &&
    images.some((img) => !img.validationError);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Scan Packaged Product</h1>
        <p className="text-sm text-slate-500">
          Upload or capture clear photographs of product panels for Legal Metrology inspection.
        </p>
      </div>

      {error && <ErrorBanner message={error} />}

      <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left 2 columns: Upload & Previews */}
        <div className="space-y-4 lg:col-span-2">
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">1. Product Images</h2>

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                <Upload className="h-4 w-4" />
                Upload Images
              </button>

              <button
                type="button"
                onClick={() => cameraInputRef.current?.click()}
                className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                <Camera className="h-4 w-4" />
                Capture Photo
              </button>

              <input
                ref={fileInputRef}
                type="file"
                accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                multiple
                onChange={handleFileChange}
                className="hidden"
              />
              <input
                ref={cameraInputRef}
                type="file"
                accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                capture="environment"
                onChange={handleFileChange}
                className="hidden"
              />
            </div>

            {images.length === 0 ? (
              <div className="mt-4 rounded-md border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">
                No images selected yet. Upload front, back, or side panels of the package (up to{' '}
                {uploadConfig.max_upload_files} images, max {uploadConfig.max_upload_size_mb} MB each).
              </div>
            ) : (
              <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
                {images.map((img) => (
                  <div
                    key={img.id}
                    className="overflow-hidden rounded-lg border border-slate-200 bg-slate-50"
                  >
                    <div className="relative h-44 bg-slate-200">
                      <img
                        src={img.previewUrl}
                        alt={img.file.name}
                        className="h-full w-full object-contain"
                      />
                      <button
                        type="button"
                        onClick={() => removeImage(img.id)}
                        aria-label={`Remove ${img.file.name}`}
                        className="absolute right-2 top-2 rounded-md bg-white/90 p-1.5 text-slate-700 shadow hover:bg-red-50 hover:text-red-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                    <div className="space-y-2 p-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-medium text-slate-900">
                          {img.file.name}
                        </span>
                        <StatusBadge status={img.uploadStatus.toUpperCase()} />
                      </div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-slate-500">Panel:</span>
                        <select
                          value={img.panelType}
                          onChange={(e) => updateImagePanel(img.id, e.target.value as PanelType)}
                          className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                        >
                          <option value="front">Front</option>
                          <option value="back">Back</option>
                          <option value="side">Side</option>
                        </select>
                      </div>
                      {img.validationError && (
                        <p className="text-red-600">{img.validationError}</p>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Quality Results */}
          {qualityResult && (
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Image Quality Results</h2>
                <StatusBadge status={qualityResult.overall_status} />
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {qualityResult.images.map((q) => (
                  <div
                    key={q.image_id}
                    className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs"
                  >
                    <div className="mb-2 flex items-center justify-between">
                      <span className="font-medium text-slate-800">
                        Image {q.image_id.slice(0, 8)}
                      </span>
                      <StatusBadge status={q.quality_status} />
                    </div>
                    <div className="flex flex-wrap gap-4 text-slate-600">
                      <span>Blur: {q.blur_score}</span>
                      {q.width && q.height && (
                        <span>
                          Size: {q.width}&times;{q.height}
                        </span>
                      )}
                      {q.glare_score !== undefined && <span>Glare: {q.glare_score}</span>}
                      {q.tilt_angle !== undefined && <span>Tilt: {q.tilt_angle}°</span>}
                    </div>
                    {q.warning_message && (
                      <p className="mt-2 flex items-start gap-1.5 text-amber-800">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>{q.warning_message}</span>
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right column: Metadata & Processing Status */}
        <div className="space-y-4">
          <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">2. Product Metadata</h2>

            <div>
              <label htmlFor="category" className="block text-xs font-medium text-slate-700">
                Product Category
              </label>
              <select
                id="category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              >
                {CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="defaultPanel" className="block text-xs font-medium text-slate-700">
                Default Panel Type
              </label>
              <select
                id="defaultPanel"
                value={defaultPanel}
                onChange={(e) => setDefaultPanel(e.target.value as PanelType)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              >
                <option value="front">Front</option>
                <option value="back">Back</option>
                <option value="side">Side</option>
              </select>
            </div>

            <div>
              <label htmlFor="productName" className="block text-xs font-medium text-slate-700">
                Product Name (optional)
              </label>
              <input
                id="productName"
                type="text"
                value={productName}
                onChange={(e) => setProductName(e.target.value)}
                placeholder="e.g., Whole Wheat Biscuits"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              />
            </div>

            <label className="flex items-start gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={allowPoorQuality}
                onChange={(e) => setAllowPoorQuality(e.target.checked)}
                className="mt-0.5 rounded border-slate-300"
              />
              <span>Allow OCR on poor/blurry images (explicit quality override; rejected images still excluded)</span>
            </label>

            <button
              type="submit"
              disabled={submitting || images.filter((i) => !i.validationError).length === 0}
              className="w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {submitting
                ? uploadProgress !== null
                  ? `Uploading (${uploadProgress}%)...`
                  : 'Uploading images...'
                : 'Submit Scan'}
            </button>
          </div>

          {/* Processing Pipeline Status */}
          {(submitting || scanDetail) && (
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Processing Status</h2>
                <StatusBadge status={scanDetail?.status || 'UPLOADING'} />
              </div>

              <ol className="space-y-2.5 text-xs">
                {PROCESSING_STAGES.map((stage, idx) => {
                  const state = getStageState(stage.key);
                  return (
                    <li key={stage.key} className="flex items-center gap-2.5">
                      {state === 'done' && (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                      )}
                      {state === 'active' && (
                        <Loader2 className="h-4 w-4 shrink-0 animate-spin text-blue-600" />
                      )}
                      {state === 'failed' && (
                        <XCircle className="h-4 w-4 shrink-0 text-red-600" />
                      )}
                      {state === 'pending' && (
                        <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-slate-300 text-[10px] text-slate-500">
                          {idx + 1}
                        </span>
                      )}
                      <span
                        className={
                          state === 'done'
                            ? 'font-medium text-slate-900'
                            : state === 'active'
                            ? 'font-medium text-blue-700'
                            : state === 'failed'
                            ? 'font-medium text-red-700'
                            : 'text-slate-500'
                        }
                      >
                        {stage.label}
                      </span>
                    </li>
                  );
                })}
              </ol>

              {hasPoorOverrideCandidate && (
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => {
                    setAllowPoorQuality(true);
                    void submitScan(true);
                  }}
                  className="mt-4 w-full rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900 hover:bg-amber-100 disabled:opacity-50"
                >
                  Override Poor Quality Warning &amp; Re-scan
                </button>
              )}

              {scanDetail?.status === 'COMPLETED' && (
                <button
                  type="button"
                  onClick={() => navigate(`/results/${scanDetail.scan_id}`)}
                  className="mt-4 flex w-full items-center justify-center gap-2 rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700"
                >
                  View Compliance Results
                  <ArrowRight className="h-4 w-4" />
                </button>
              )}
            </div>
          )}
        </div>
      </form>
    </div>
  );
}
