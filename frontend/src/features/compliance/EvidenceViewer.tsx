import { useEffect, useRef, useState } from 'react';
import { ZoomIn, ZoomOut, RotateCcw } from 'lucide-react';
import { ComplianceStatus, ScanImageInfo } from '../../types';
import { StatusBadge } from '../../components/common/StatusBadge';
import { AuthenticatedImage } from '../../components/common/AuthenticatedImage';

export interface OverlayBox {
  id: string;
  label: string;
  status: ComplianceStatus;
  imageId: string;
  boundingBox: [number, number, number, number]; // [x1, y1, x2, y2] in natural image pixels
  sourceText?: string | null;
  confidence?: number | null;
  message?: string;
}

interface EvidenceViewerProps {
  images: ScanImageInfo[];
  boxes: OverlayBox[];
  selectedBoxId?: string | null;
  onSelectBox?: (box: OverlayBox) => void;
}

const BOX_COLORS: Record<string, string> = {
  PASS: 'border-emerald-500 bg-emerald-500/15',
  FAIL: 'border-red-500 bg-red-500/15',
  NEEDS_REVIEW: 'border-amber-500 bg-amber-500/15',
  PENDING: 'border-gray-400 bg-gray-400/15',
};

export function EvidenceViewer({
  images,
  boxes,
  selectedBoxId,
  onSelectBox,
}: EvidenceViewerProps) {
  const [activeImageId, setActiveImageId] = useState<string>(images[0]?.image_id ?? '');
  const [zoom, setZoom] = useState(1);
  const [naturalSize, setNaturalSize] = useState<{ width: number; height: number }>({
    width: 1,
    height: 1,
  });
  const [renderedSize, setRenderedSize] = useState<{ width: number; height: number }>({
    width: 1,
    height: 1,
  });
  const imgRef = useRef<HTMLImageElement | null>(null);

  // Switch active image automatically when a box on another image is selected
  useEffect(() => {
    if (!selectedBoxId) return;
    const match = boxes.find((b) => b.id === selectedBoxId);
    if (match && match.imageId && match.imageId !== activeImageId) {
      setActiveImageId(match.imageId);
    }
  }, [selectedBoxId, boxes, activeImageId]);

  useEffect(() => {
    if (!activeImageId && images.length > 0) {
      setActiveImageId(images[0].image_id);
    }
  }, [images, activeImageId]);

  const updateRenderedSize = () => {
    if (imgRef.current) {
      setRenderedSize({
        width: imgRef.current.clientWidth || 1,
        height: imgRef.current.clientHeight || 1,
      });
    }
  };

  useEffect(() => {
    window.addEventListener('resize', updateRenderedSize);
    return () => window.removeEventListener('resize', updateRenderedSize);
  }, []);

  const activeImage = images.find((img) => img.image_id === activeImageId) ?? images[0];
  const visibleBoxes = boxes.filter(
    (b) => !activeImage || !b.imageId || b.imageId === activeImage.image_id
  );
  const selectedBox = boxes.find((b) => b.id === selectedBoxId);

  const scaleX = renderedSize.width / (naturalSize.width || 1);
  const scaleY = renderedSize.height / (naturalSize.height || 1);

  if (images.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-8 text-center text-sm text-slate-500">
        No product images available for evidence overlay.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
        <div className="flex flex-wrap items-center gap-1.5">
          {images.map((img, idx) => (
            <button
              key={img.image_id}
              type="button"
              onClick={() => setActiveImageId(img.image_id)}
              className={`rounded px-2.5 py-1 text-xs font-medium ${
                activeImage?.image_id === img.image_id
                  ? 'bg-slate-900 text-white'
                  : 'bg-white text-slate-700 border border-slate-300 hover:bg-slate-100'
              }`}
            >
              {img.panel_type ? img.panel_type.toUpperCase() : `Image ${idx + 1}`}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
            aria-label="Zoom out"
            className="rounded border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-100"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <span className="min-w-[3rem] text-center text-xs font-medium text-slate-700">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(2.5, Number((z + 0.25).toFixed(2))))}
            aria-label="Zoom in"
            className="rounded border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-100"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setZoom(1)}
            aria-label="Reset zoom"
            className="rounded border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-100"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Image + Bounding Box Overlay */}
      <div className="max-h-[520px] overflow-auto rounded-lg border border-slate-200 bg-slate-900/5 p-3">
        <div
          className="relative inline-block origin-top-left"
          style={{ width: `${zoom * 100}%` }}
        >
          <AuthenticatedImage
            ref={imgRef}
            src={activeImage.url}
            alt={activeImage.file_name || 'Scanned package'}
            onLoad={(e) => {
              const target = e.currentTarget;
              setNaturalSize({
                width: activeImage.width || target.naturalWidth || 1,
                height: activeImage.height || target.naturalHeight || 1,
              });
              updateRenderedSize();
            }}
            className="block h-auto w-full select-none rounded"
          />

          {visibleBoxes.map((box) => {
            const [x1, y1, x2, y2] = box.boundingBox;
            const left = x1 * scaleX;
            const top = y1 * scaleY;
            const width = Math.max(8, (x2 - x1) * scaleX);
            const height = Math.max(8, (y2 - y1) * scaleY);
            const isSelected = box.id === selectedBoxId;
            const colorClass = BOX_COLORS[box.status] ?? BOX_COLORS.PENDING;

            return (
              <button
                key={box.id}
                type="button"
                onClick={() => onSelectBox?.(box)}
                title={`${box.label}: ${box.status}`}
                style={{ left, top, width, height }}
                className={`absolute border-2 transition-shadow ${colorClass} ${
                  isSelected ? 'ring-2 ring-slate-900 ring-offset-1 z-10' : 'hover:z-10'
                }`}
              >
                <span className="sr-only">{box.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Selected Box Evidence Details */}
      {selectedBox && (
        <div className="rounded-md border border-slate-200 bg-white p-3 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-slate-900">{selectedBox.label}</span>
            <StatusBadge status={selectedBox.status} />
          </div>
          {selectedBox.sourceText && (
            <p className="mt-1.5 text-slate-700">
              <span className="font-medium">OCR Text:</span> &ldquo;{selectedBox.sourceText}&rdquo;
            </p>
          )}
          {selectedBox.message && (
            <p className="mt-1 text-slate-600">{selectedBox.message}</p>
          )}
          {selectedBox.confidence !== null && selectedBox.confidence !== undefined && (
            <p className="mt-1 text-slate-500">
              Confidence: {Math.round(selectedBox.confidence * 100)}%
            </p>
          )}
        </div>
      )}
    </div>
  );
}
