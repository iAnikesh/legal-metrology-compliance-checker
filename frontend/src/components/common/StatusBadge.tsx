interface StatusBadgeProps {
  status?: string | null;
  size?: 'sm' | 'md';
}

const STATUS_STYLES: Record<string, string> = {
  PASS: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  APPROVED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  VERIFIED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  ACCEPTABLE: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  COMPLETED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  PERMITTED: 'bg-emerald-50 text-emerald-700 border-emerald-200',

  FAIL: 'bg-red-50 text-red-700 border-red-200',
  FAILED: 'bg-red-50 text-red-700 border-red-200',
  FAILED_QUALITY: 'bg-red-50 text-red-700 border-red-200',
  FAILED_OCR: 'bg-red-50 text-red-700 border-red-200',
  FAILED_EXTRACTION: 'bg-red-50 text-red-700 border-red-200',
  REJECTED: 'bg-red-50 text-red-700 border-red-200',
  NOT_PERMITTED: 'bg-red-50 text-red-700 border-red-200',
  MISSING: 'bg-red-50 text-red-700 border-red-200',

  NEEDS_REVIEW: 'bg-amber-50 text-amber-800 border-amber-200',
  POOR: 'bg-amber-50 text-amber-800 border-amber-200',
  LOW_CONFIDENCE: 'bg-amber-50 text-amber-800 border-amber-200',
  REQUIRES_VERIFICATION: 'bg-amber-50 text-amber-800 border-amber-200',
  CORRECTION_REQUESTED: 'bg-amber-50 text-amber-800 border-amber-200',
  PENDING_APPROVAL: 'bg-amber-50 text-amber-800 border-amber-200',
  QUARANTINE: 'bg-amber-50 text-amber-800 border-amber-200',
  NEW: 'bg-amber-50 text-amber-800 border-amber-200',

  PENDING: 'bg-gray-100 text-gray-700 border-gray-300',
  SKIPPED: 'bg-gray-100 text-gray-700 border-gray-300',
  UNVERIFIED: 'bg-gray-100 text-gray-700 border-gray-300',
  DRAFT: 'bg-gray-100 text-gray-700 border-gray-300',
  CORRECTED: 'bg-blue-50 text-blue-700 border-blue-200',
  PROCESSING: 'bg-blue-50 text-blue-700 border-blue-200',
  RECEIVED: 'bg-blue-50 text-blue-700 border-blue-200',
  QUALITY_CHECK: 'bg-blue-50 text-blue-700 border-blue-200',
  OCR: 'bg-blue-50 text-blue-700 border-blue-200',
  EXTRACTION: 'bg-blue-50 text-blue-700 border-blue-200',
  RULE_CHECK: 'bg-blue-50 text-blue-700 border-blue-200',
  UPLOADING: 'bg-blue-50 text-blue-700 border-blue-200',
  CHECKING_QUALITY: 'bg-blue-50 text-blue-700 border-blue-200',
  OCR_PROCESSING: 'bg-blue-50 text-blue-700 border-blue-200',
  EXTRACTING: 'bg-blue-50 text-blue-700 border-blue-200',
  CHECKING_COMPLIANCE: 'bg-blue-50 text-blue-700 border-blue-200',
  SCREENING_INGREDIENTS: 'bg-blue-50 text-blue-700 border-blue-200',
};

export function StatusBadge({ status, size = 'sm' }: StatusBadgeProps) {
  const normalized = (status || 'PENDING').toUpperCase();
  const style = STATUS_STYLES[normalized] ?? 'bg-gray-100 text-gray-700 border-gray-300';
  const padding = size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-2.5 py-1 text-sm';

  return (
    <span
      className={`inline-flex items-center rounded-md border font-medium tracking-wide ${padding} ${style}`}
    >
      {normalized.replace(/_/g, ' ')}
    </span>
  );
}
