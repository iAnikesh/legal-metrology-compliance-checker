import { ChangeEvent, FormEvent, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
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
import { PanelType, ScanDetail, ScanQualityResponse } from '../../types';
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
  { key: 'GENERATING_RESULTS', label: 'Generating final results' },
];

const CATEGORIES = [
  { value: 'food', label: 'Food & Beverages' },
  { value: 'cosmetics', label: 'Cosmetics & Personal Care' },
  { value: 'pharmaceuticals', label: 'Pharmaceuticals' },
  { value: 'electronics', label: 'Electronics' },
  { value: 'packaged_goods', label: 'General Packaged Goods' },
];

const MAX_FILE_SIZE_MB = 15;

export function ScanPage() {
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);

  const [images, setImages] = useState<StagedImage[]>([]);
  const [category, setCategory] = useState('food');
  const [productName, setProductName] = useState('');
  const [defaultPanel, setDefaultPanel] = useState<PanelType>('front');
  const [submitting, setSubmitting] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const [activeScanId, setActiveScanId] = useState<string | null>(null);
  const [scanDetail, setScanDetail] = useState<ScanDetail | null>(null);
  const [qualityResult, setQualityResult] = useState<ScanQualityResponse | null>(null);

  // Clean up object URLs on unmount
  useEffect(() => {
    return () => {
      images.forEach((img) => URL.revokeObjectURL(img.previewUrl));
    };
  }, [images]);

  const validateAndStageFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setError(null);

    const added: StagedImage[] = Array.from(fileList).map((file) => {
      let validationError: string | undefined;
      if (!file.type.startsWith('image/')) {
        validationError = 'Invalid file type. Only image files are supported.';
      } else if (file.size > MAX_FILE_SIZE_MB * 1024 * 1024) {
        validationError = `File exceeds ${MAX_FILE_SIZE_MB} MB limit.`;
      }

      return {
        id: `${file.name}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        previewUrl: URL.createObjectURL(file),
        panelType: defaultPanel,
        validationError,
        uploadStatus: validationError ? 'error' : 'ready',
      };
    });

    setImages((prev) => [...prev, ...added]);
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    validateAndStageFiles(e.target.files);
    e.target.value = '';
  };

  const removeImage = (id: string) => {
    setImages((prev) => {
      const target = prev.find((img) => img.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((img) => img.id !== id);
    });
  };

  const updateImagePanel = (id: string, panelType: PanelType) => {
    setImages((prev) => prev.map((img) => (img.id === id ? { ...img, panelType } : img)));
  };

  // Poll backend for actual processing status
  useEffect(() => {
    if (!activeScanId) return;
    let cancelled = false;

    const pollStatus = async () => {
      try {
        const detail = await scanService.getScan(activeScanId);
        if (cancelled) return;
        setScanDetail(detail);

        if (detail.quality && !qualityResult) {
          setQualityResult(detail.quality);
        } else if (!qualityResult) {
          try {
            const q = await scanService.getScanQuality(activeScanId);
            if (!cancelled) setQualityResult(q);
          } catch {
            // Quality may not be ready yet during early stages
          }
        }

        if (detail.status === 'FAILED') {
          setError(detail.error_message || 'Scan processing failed on the backend.');
          return;
        }

        if (detail.status !== 'COMPLETED') {
          setTimeout(() => {
            if (!cancelled) void pollStatus();
          }, 2000);
        }
      } catch (err) {
        if (!cancelled) {
          setError(getApiErrorMessage(err, 'Failed to fetch scan processing status.'));
        }
      }
    };

    void pollStatus();

    return () => {
      cancelled = true;
    };
  }, [activeScanId, qualityResult]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    const validImages = images.filter((img) => !img.validationError);
    if (validImages.length === 0) {
      setError('Please add at least one valid product image before submitting.');
      return;
    }

    setSubmitting(true);
    setUploadProgress(0);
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
        },
        (pct) => setUploadProgress(pct)
      );

      setImages((prev) =>
        prev.map((img) => (img.validationError ? img : { ...img, uploadStatus: 'uploaded' }))
      );
      setActiveScanId(res.scan_id);
      setScanDetail({
        scan_id: res.scan_id,
        product_id: res.product_id,
        status: (res.status as ScanDetail['status']) || 'PROCESSING',
      });
    } catch (err) {
      setImages((prev) =>
        prev.map((img) => (img.validationError ? img : { ...img, uploadStatus: 'error' }))
      );
      setError(getApiErrorMessage(err, 'Failed to submit scan to backend.'));
    } finally {
      setSubmitting(false);
    }
  };

  const getStageState = (stageKey: string): 'done' | 'active' | 'pending' | 'failed' => {
    if (!scanDetail) return 'pending';
    if (scanDetail.status === 'COMPLETED') return 'done';
    if (scanDetail.status === 'FAILED') {
      const current = scanDetail.current_stage || 'CHECKING_QUALITY';
      return current === stageKey ? 'failed' : 'pending';
    }

    const activeKey = scanDetail.current_stage || scanDetail.status;
    const currentIndex = PROCESSING_STAGES.findIndex((s) => s.key === activeKey);
    const stageIndex = PROCESSING_STAGES.findIndex((s) => s.key === stageKey);

    if (currentIndex === -1) {
      // Generic PROCESSING status from backend
      return stageIndex === 0 ? 'done' : stageIndex === 1 ? 'active' : 'pending';
    }
    if (stageIndex < currentIndex) return 'done';
    if (stageIndex === currentIndex) return 'active';
    return 'pending';
  };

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
                accept="image/*"
                multiple
                onChange={handleFileChange}
                className="hidden"
              />
              <input
                ref={cameraInputRef}
                type="file"
                accept="image/*"
                capture="environment"
                onChange={handleFileChange}
                className="hidden"
              />
            </div>

            {images.length === 0 ? (
              <div className="mt-4 rounded-md border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">
                No images selected yet. Upload front, back, or side panels of the package.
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
                    <div className="grid grid-cols-3 gap-2 text-slate-600">
                      <div>Blur: {q.blur_score}</div>
                      <div>Glare: {q.glare_score}</div>
                      <div>Tilt: {q.tilt_angle}°</div>
                    </div>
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

            <button
              type="submit"
              disabled={submitting || images.filter((i) => !i.validationError).length === 0}
              className="w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {submitting ? `Uploading (${uploadProgress}%)...` : 'Submit Scan'}
            </button>
          </div>

          {/* Processing Pipeline Status */}
          {scanDetail && (
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Processing Status</h2>
                <StatusBadge status={scanDetail.status} />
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

              {scanDetail.status === 'COMPLETED' && (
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
