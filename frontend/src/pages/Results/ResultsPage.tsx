import { useCallback, useEffect, useMemo, useState } from 'react';
import { useParams } from 'react-router-dom';
import { Download, Edit3, Save, X } from 'lucide-react';
import { scanService } from '../../services/scan.service';
import { reportService, triggerBlobDownload } from '../../services/report.service';
import { getApiErrorMessage } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import {
  ComplianceRuleResult,
  ExtractedFieldData,
  IngredientResult,
  ScanDetail,
} from '../../types';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { ErrorBanner } from '../../components/feedback/ErrorBanner';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EvidenceViewer, OverlayBox } from '../../features/compliance/EvidenceViewer';

const DECLARATION_FIELDS: Array<{ key: string; label: string }> = [
  { key: 'manufacturer_name', label: 'Manufacturer Name' },
  { key: 'manufacturer_address', label: 'Manufacturer Address' },
  { key: 'packer_name', label: 'Packer Name' },
  { key: 'packer_address', label: 'Packer Address' },
  { key: 'importer_name', label: 'Importer Name' },
  { key: 'importer_address', label: 'Importer Address' },
  { key: 'generic_name', label: 'Generic Product Name' },
  { key: 'net_quantity', label: 'Net Quantity' },
  { key: 'manufacturing_date', label: 'Manufacturing Date' },
  { key: 'packing_date', label: 'Packing Date' },
  { key: 'mrp', label: 'MRP' },
  { key: 'best_before_date', label: 'Best-Before Date' },
  { key: 'consumer_care', label: 'Consumer Care Details' },
  { key: 'country_of_origin', label: 'Country of Origin' },
  { key: 'ingredients', label: 'Ingredients' },
];

type ActiveTab = 'compliance' | 'extraction' | 'ingredients';

export function ResultsPage() {
  const { scanId } = useParams<{ scanId: string }>();
  const { hasRole } = useAuth();
  const canEditExtraction = hasRole(['ADMIN', 'INSPECTOR', 'REVIEWER']);

  const [scan, setScan] = useState<ScanDetail | null>(null);
  const [complianceResults, setComplianceResults] = useState<ComplianceRuleResult[]>([]);
  const [overallStatus, setOverallStatus] = useState<string>('PENDING');
  const [ingredients, setIngredients] = useState<IngredientResult[]>([]);
  const [extractionMap, setExtractionMap] = useState<Record<string, ExtractedFieldData>>({});

  const [activeTab, setActiveTab] = useState<ActiveTab>('compliance');
  const [selectedBoxId, setSelectedBoxId] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [draftValues, setDraftValues] = useState<Record<string, string>>({});
  const [savingDraft, setSavingDraft] = useState(false);
  const [downloading, setDownloading] = useState<'pdf' | 'docx' | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadResults = useCallback(async () => {
    if (!scanId) return;
    setLoading(true);
    setError(null);
    try {
      const [scanRes, compRes, ingRes] = await Promise.all([
        scanService.getScan(scanId),
        scanService.getCompliance(scanId).catch(() => null),
        scanService.getIngredients(scanId).catch(() => null),
      ]);

      setScan(scanRes);
      const rules = compRes?.results ?? scanRes.compliance_results ?? [];
      setComplianceResults(rules);
      setOverallStatus(compRes?.overall_status ?? scanRes.overall_status ?? scanRes.status);
      setIngredients(ingRes?.ingredients ?? scanRes.ingredient_results ?? []);

      // Normalize extracted fields
      const rawFields = scanRes.extracted_fields ?? {};
      const normalized: Record<string, ExtractedFieldData> = {};
      DECLARATION_FIELDS.forEach(({ key, label }) => {
        const entry = rawFields[key];
        if (!entry) {
          normalized[key] = {
            field_name: key,
            label,
            ai_value: null,
            corrected_value: null,
            confidence: null,
            source_text: null,
            status: 'MISSING',
          };
        } else if (typeof entry === 'string') {
          normalized[key] = {
            field_name: key,
            label,
            ai_value: entry,
            confidence: null,
            source_text: entry,
            status: 'EXTRACTED',
          };
        } else {
          normalized[key] = {
            ...entry,
            field_name: key,
            label: entry.label || label,
          };
        }
      });
      setExtractionMap(normalized);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load scan results.'));
    } finally {
      setLoading(false);
    }
  }, [scanId]);

  useEffect(() => {
    void loadResults();
  }, [loadResults]);

  const overlayBoxes: OverlayBox[] = useMemo(() => {
    return complianceResults
      .filter((r) => r.evidence && r.evidence.bounding_box)
      .map((r) => ({
        id: `${r.rule_id}-${r.field}`,
        label: `${r.field} (${r.rule_number})`,
        status: r.status,
        imageId: r.evidence!.image_id,
        boundingBox: r.evidence!.bounding_box,
        sourceText: r.source_text,
        confidence: r.confidence,
        message: r.message,
      }));
  }, [complianceResults]);

  const startEditing = () => {
    const initial: Record<string, string> = {};
    DECLARATION_FIELDS.forEach(({ key }) => {
      const field = extractionMap[key];
      initial[key] = field?.corrected_value ?? field?.ai_value ?? '';
    });
    setDraftValues(initial);
    setEditing(true);
  };

  const handleSaveCorrections = async () => {
    if (!scanId) return;
    setSavingDraft(true);
    setError(null);
    try {
      await scanService.updateExtraction(scanId, draftValues);
      setEditing(false);
      await loadResults();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to save manual corrections.'));
    } finally {
      setSavingDraft(false);
    }
  };

  const handleDownload = async (format: 'pdf' | 'docx') => {
    if (!scanId) return;
    setDownloading(format);
    setError(null);
    try {
      const blob =
        format === 'pdf'
          ? await reportService.downloadPdf(scanId)
          : await reportService.downloadDocx(scanId);
      triggerBlobDownload(blob, `compliance-report-${scanId.slice(0, 8)}.${format}`);
    } catch (err) {
      setError(getApiErrorMessage(err, `Failed to download ${format.toUpperCase()} report.`));
    } finally {
      setDownloading(null);
    }
  };

  if (loading) return <LoadingSpinner label="Loading compliance inspection results..." />;
  if (error && !scan) return <ErrorBanner message={error} onRetry={loadResults} />;
  if (!scan) return null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 rounded-lg border border-slate-200 bg-white p-5 sm:flex-row sm:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-semibold text-slate-900">
              {scan.product_name || `Scan ${scan.scan_id.slice(0, 8)}`}
            </h1>
            <StatusBadge status={overallStatus} size="md" />
            {scan.novelty?.status && <StatusBadge status={scan.novelty.status} />}
            {scan.dataset_status && <StatusBadge status={scan.dataset_status} />}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Scan ID: {scan.scan_id} • Category: {scan.category || 'N/A'}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => handleDownload('pdf')}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            {downloading === 'pdf' ? 'Generating PDF...' : 'Download PDF'}
          </button>
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => handleDownload('docx')}
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            {downloading === 'docx' ? 'Generating DOCX...' : 'Download DOCX'}
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      {/* Tabs */}
      <div className="border-b border-slate-200">
        <nav className="-mb-px flex gap-6">
          {(
            [
              { id: 'compliance', label: `Compliance Rules (${complianceResults.length})` },
              { id: 'extraction', label: 'Extracted Declarations' },
              { id: 'ingredients', label: `Ingredient Screening (${ingredients.length})` },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`border-b-2 pb-3 text-sm font-medium transition-colors ${
                activeTab === tab.id
                  ? 'border-slate-900 text-slate-900'
                  : 'border-transparent text-slate-500 hover:text-slate-700'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>

      {/* Tab Content */}
      {activeTab === 'compliance' && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-7">
            {complianceResults.length === 0 ? (
              <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
                No compliance rule evaluations returned for this scan.
              </div>
            ) : (
              complianceResults.map((rule) => {
                const boxId = `${rule.rule_id}-${rule.field}`;
                const isSelected = selectedBoxId === boxId;
                return (
                  <button
                    key={boxId}
                    type="button"
                    onClick={() => setSelectedBoxId(boxId)}
                    className={`w-full rounded-lg border bg-white p-4 text-left transition-colors ${
                      isSelected
                        ? 'border-slate-900 ring-1 ring-slate-900'
                        : 'border-slate-200 hover:border-slate-300'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="text-sm font-semibold text-slate-900">
                          {rule.field.replace(/_/g, ' ')}
                        </span>
                        <span className="ml-2 text-xs text-slate-500">
                          Rule {rule.rule_number} ({rule.rule_id})
                        </span>
                      </div>
                      <StatusBadge status={rule.status} />
                    </div>
                    {rule.rule_description && (
                      <p className="mt-1 text-xs text-slate-600">{rule.rule_description}</p>
                    )}
                    <p className="mt-2 text-xs text-slate-800">{rule.message}</p>
                    <div className="mt-2 flex flex-wrap gap-4 text-[11px] text-slate-500">
                      <span>Value: {rule.extracted_value || rule.source_text || 'Not detected'}</span>
                      {rule.confidence !== null && (
                        <span>Confidence: {Math.round(rule.confidence * 100)}%</span>
                      )}
                      <span>Version: {rule.rule_version}</span>
                      {rule.effective_date && <span>Effective: {rule.effective_date}</span>}
                      {rule.regulatory_source && <span>Source: {rule.regulatory_source}</span>}
                    </div>
                  </button>
                );
              })
            )}
          </div>

          <div className="lg:col-span-5">
            <div className="sticky top-6 rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">Evidence Viewer</h2>
              <EvidenceViewer
                images={scan.images ?? []}
                boxes={overlayBoxes}
                selectedBoxId={selectedBoxId}
                onSelectBox={(b) => setSelectedBoxId(b.id)}
              />
            </div>
          </div>
        </div>
      )}

      {activeTab === 'extraction' && (
        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Extracted Product Declarations
              </h2>
              <p className="text-xs text-slate-500">
                Original AI predictions are preserved separately from manual corrections.
              </p>
            </div>
            {canEditExtraction && !editing && (
              <button
                type="button"
                onClick={startEditing}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Edit3 className="h-3.5 w-3.5" />
                Correct Values
              </button>
            )}
            {editing && (
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setEditing(false)}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <X className="h-3.5 w-3.5" />
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={savingDraft}
                  onClick={handleSaveCorrections}
                  className="inline-flex items-center gap-1 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" />
                  {savingDraft ? 'Saving...' : 'Save Corrections'}
                </button>
              </div>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2.5 pr-4 font-medium">Declaration</th>
                  <th className="py-2.5 pr-4 font-medium">AI Extracted Value</th>
                  <th className="py-2.5 pr-4 font-medium">Manual Correction</th>
                  <th className="py-2.5 pr-4 font-medium">Confidence</th>
                  <th className="py-2.5 pr-4 font-medium">Source Text</th>
                  <th className="py-2.5 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {DECLARATION_FIELDS.map(({ key, label }) => {
                  const field = extractionMap[key];
                  return (
                    <tr key={key} className="hover:bg-slate-50">
                      <td className="py-3 pr-4 font-medium text-slate-900">{label}</td>
                      <td className="py-3 pr-4 text-slate-700">
                        {field?.ai_value || <span className="italic text-slate-400">Missing</span>}
                      </td>
                      <td className="py-3 pr-4">
                        {editing ? (
                          <input
                            type="text"
                            value={draftValues[key] ?? ''}
                            onChange={(e) =>
                              setDraftValues((prev) => ({ ...prev, [key]: e.target.value }))
                            }
                            className="w-full rounded border border-slate-300 px-2 py-1 text-xs focus:border-slate-900 focus:outline-none"
                          />
                        ) : field?.corrected_value ? (
                          <span className="font-medium text-blue-700">{field.corrected_value}</span>
                        ) : (
                          <span className="text-slate-400">-</span>
                        )}
                      </td>
                      <td className="py-3 pr-4 text-slate-600">
                        {field?.confidence !== null && field?.confidence !== undefined
                          ? `${Math.round(field.confidence * 100)}%`
                          : '-'}
                      </td>
                      <td className="max-w-xs truncate py-3 pr-4 text-slate-500">
                        {field?.source_text || '-'}
                      </td>
                      <td className="py-3">
                        <StatusBadge
                          status={field?.corrected_value ? 'CORRECTED' : field?.status || 'MISSING'}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'ingredients' && (
        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="mb-1 text-sm font-semibold text-slate-900">
            Ingredient Regulatory Screening
          </h2>
          <p className="mb-4 text-xs text-slate-500">
            Regulatory status across jurisdictions is provided for compliance reference only.
          </p>

          {ingredients.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-400">
              No flagged or screened ingredients found for this scan.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2.5 pr-4 font-medium">Ingredient</th>
                    <th className="py-2.5 pr-4 font-medium">INS Number</th>
                    <th className="py-2.5 pr-4 font-medium">Group</th>
                    <th className="py-2.5 pr-4 font-medium">India</th>
                    <th className="py-2.5 pr-4 font-medium">EU</th>
                    <th className="py-2.5 pr-4 font-medium">US</th>
                    <th className="py-2.5 pr-4 font-medium">Source</th>
                    <th className="py-2.5 font-medium">Last Verified</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {ingredients.map((ing) => (
                    <tr key={`${ing.name}-${ing.ins_number}`} className="hover:bg-slate-50">
                      <td className="py-3 pr-4 font-medium text-slate-900">{ing.name}</td>
                      <td className="py-3 pr-4 text-slate-600">{ing.ins_number || '-'}</td>
                      <td className="py-3 pr-4 font-medium text-slate-700">{ing.group}</td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={ing.india_status} />
                      </td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={ing.eu_status} />
                      </td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={ing.us_status} />
                      </td>
                      <td className="py-3 pr-4 text-slate-600">{ing.source}</td>
                      <td className="py-3 text-slate-500">{ing.last_verified}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
