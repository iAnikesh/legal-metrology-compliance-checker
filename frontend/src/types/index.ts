export type UserRole = 'ADMIN' | 'INSPECTOR' | 'REVIEWER' | 'PUBLIC';

export interface User {
  id: string;
  name: string;
  email?: string;
  role: UserRole;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export type ComplianceStatus = 'PASS' | 'FAIL' | 'NEEDS_REVIEW' | 'PENDING';

export type ScanProcessingStatus =
  | 'RECEIVED'
  | 'PROCESSING'
  | 'QUALITY_CHECK'
  | 'OCR'
  | 'EXTRACTION'
  | 'RULE_CHECK'
  | 'UPLOADING'
  | 'CHECKING_QUALITY'
  | 'OCR_PROCESSING'
  | 'EXTRACTING'
  | 'CHECKING_COMPLIANCE'
  | 'SCREENING_INGREDIENTS'
  | 'COMPLETED'
  | 'FAILED'
  | 'FAILED_QUALITY'
  | 'FAILED_OCR'
  | 'FAILED_EXTRACTION';

export type PanelType = 'front' | 'back' | 'side';

export interface ScanUploadConfig {
  max_upload_size_mb: number;
  max_upload_files: number;
  allowed_extensions: string[];
}

export interface ScanStatusResponse {
  scan_id: string;
  status: ScanProcessingStatus;
  current_stage?: string;
  compliance_status?: ComplianceStatus;
  violation_count?: number;
  quality?: ScanQualityResponse | null;
  error_message?: string | null;
  processing_time_ms?: number | null;
}

export interface ImageQualityItem {
  image_id: string;
  image_url?: string;
  file_name?: string;
  panel_type?: PanelType;
  is_valid?: boolean;
  blur_score: number;
  quality_status: 'ACCEPTABLE' | 'POOR' | 'REJECTED' | string;
  warning_message?: string | null;
  width?: number | null;
  height?: number | null;
  format?: string | null;
  glare_score?: number;
  tilt_angle?: number;
}

export interface ScanQualityResponse {
  overall_status: string;
  images: ImageQualityItem[];
}

export interface ExtractedFieldData {
  field_name: string;
  label?: string;
  ai_value: string | null;
  corrected_value?: string | null;
  effective_value?: string | null;
  confidence: number | null;
  source_text: string | null;
  evidence?: {
    image_id?: string;
    bounding_box?: [number, number, number, number];
  } | null;
  status: 'EXTRACTED' | 'CORRECTED' | 'MISSING' | 'LOW_CONFIDENCE' | string;
}

export interface EvidenceBox {
  image_id: string;
  bounding_box: [number, number, number, number];
}

export interface ComplianceRuleResult {
  rule_id: string;
  rule_number: string;
  rule_description?: string;
  field: string;
  extracted_value?: string | null;
  status: ComplianceStatus;
  message: string;
  confidence: number | null;
  source_text?: string | null;
  evidence?: EvidenceBox | null;
  rule_version: string;
  effective_date?: string;
  regulatory_source?: string;
}

export interface ComplianceResponse {
  scan_id: string;
  overall_status: ComplianceStatus;
  results: ComplianceRuleResult[];
}

export interface IngredientResult {
  name: string;
  ins_number: string | null;
  group: 'A' | 'B' | 'C' | string;
  india_status: string;
  eu_status: string;
  us_status: string;
  source: string;
  last_verified: string;
}

export interface IngredientsResponse {
  ingredients: IngredientResult[];
}

export interface ScanImageInfo {
  image_id: string;
  url: string;
  panel_type?: PanelType;
  file_name?: string;
  width?: number;
  height?: number;
}

export interface ScanDetail {
  scan_id: string;
  product_id: string;
  product_name?: string;
  category?: string;
  status: ScanProcessingStatus;
  current_stage?: string;
  error_message?: string | null;
  processing_time_ms?: number | null;
  created_at?: string;
  images?: ScanImageInfo[];
  quality?: ScanQualityResponse;
  extracted_fields?: Record<string, ExtractedFieldData | string | null>;
  compliance_results?: ComplianceRuleResult[];
  overall_status?: ComplianceStatus;
  ingredient_results?: IngredientResult[];
  novelty?: {
    status: 'NEW' | 'KNOWN' | string;
    confidence: number | null;
  };
  dataset_status?: 'QUARANTINE' | 'VERIFIED' | 'UNVERIFIED' | string;
}

export interface ScanListItem {
  scan_id: string;
  product_id: string;
  product_name?: string;
  category?: string;
  status: ScanProcessingStatus;
  overall_status?: ComplianceStatus;
  dataset_status?: string;
  created_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  limit: number;
}

export interface ProductRecord {
  id: string;
  name: string;
  brand?: string;
  category: string;
  barcode?: string | null;
  first_scanned_at: string;
  last_scanned_at: string;
  scan_count: number;
  status: 'VERIFIED' | 'UNVERIFIED' | 'QUARANTINE' | string;
  novelty_status?: string;
}

export interface ReviewQueueItem {
  scan_id: string;
  product_id?: string;
  product_name?: string;
  category?: string;
  reason: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'CORRECTION_REQUESTED' | string;
  confidence?: number | null;
  created_at: string;
  reviewer_comment?: string | null;
  ocr_results?: Array<{ text: string; confidence?: number; image_id?: string }>;
  reader_comparison?: Record<string, unknown>;
  extracted_fields?: Record<string, ExtractedFieldData>;
  compliance_results?: ComplianceRuleResult[];
  images?: ScanImageInfo[];
}

export interface RuleRecord {
  rule_id: string;
  rule_number: string;
  description: string;
  category: string;
  version: string;
  effective_date: string;
  source: string;
  approval_status: 'DRAFT' | 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | string;
  history?: Array<{
    version: string;
    updated_at: string;
    updated_by?: string;
    change_summary?: string;
  }>;
}

export interface DashboardSummary {
  total_products: number;
  total_inspections: number;
  pass_count: number;
  fail_count: number;
  needs_review_count: number;
  pending_reviews: number;
  category_distribution?: Array<{ category: string; count: number }>;
  inspection_trends?: Array<{ date: string; pass: number; fail: number; needs_review: number }>;
  ingredient_alerts?: Array<{ name: string; count: number; status: string }>;
}

export interface ComplianceDistributionItem {
  status: ComplianceStatus | string;
  count: number;
}

export interface TopViolationItem {
  rule_id: string;
  rule_number?: string;
  description: string;
  count: number;
}

export interface ApiErrorPayload {
  error?: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
  detail?: string;
}
