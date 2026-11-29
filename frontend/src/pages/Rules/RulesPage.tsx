import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Plus, CheckCircle2, History, Edit3 } from 'lucide-react';
import { ruleService, RuleDraftPayload } from '../../services/rule.service';
import { getApiErrorMessage } from '../../services/api';
import { RuleRecord } from '../../types';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { ErrorBanner } from '../../components/feedback/ErrorBanner';
import { StatusBadge } from '../../components/common/StatusBadge';

export function RulesPage() {
  const [rules, setRules] = useState<RuleRecord[]>([]);
  const [selectedRule, setSelectedRule] = useState<RuleRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showForm, setShowForm] = useState(false);
  const [editingRuleId, setEditingRuleId] = useState<string | null>(null);
  const [formState, setFormState] = useState<RuleDraftPayload>({
    rule_number: '',
    description: '',
    category: 'food',
    effective_date: new Date().toISOString().slice(0, 10),
    source: 'Legal Metrology (Packaged Commodities) Rules',
  });
  const [saving, setSaving] = useState(false);

  const loadRules = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await ruleService.listRules();
      setRules(data);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load compliance rules.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadRules();
  }, [loadRules]);

  const openCreateForm = () => {
    setEditingRuleId(null);
    setFormState({
      rule_number: '',
      description: '',
      category: 'food',
      effective_date: new Date().toISOString().slice(0, 10),
      source: 'Legal Metrology (Packaged Commodities) Rules',
    });
    setShowForm(true);
  };

  const openEditForm = (rule: RuleRecord) => {
    setEditingRuleId(rule.rule_id);
    setFormState({
      rule_number: rule.rule_number,
      description: rule.description,
      category: rule.category,
      effective_date: rule.effective_date,
      source: rule.source,
    });
    setShowForm(true);
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (editingRuleId) {
        await ruleService.updateRule(editingRuleId, formState);
      } else {
        await ruleService.createRuleDraft(formState);
      }
      setShowForm(false);
      await loadRules();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to save rule draft.'));
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async (ruleId: string) => {
    setError(null);
    try {
      await ruleService.approveRule(ruleId);
      await loadRules();
      if (selectedRule?.rule_id === ruleId) {
        const updated = await ruleService.getRule(ruleId);
        setSelectedRule(updated);
      }
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to approve rule.'));
    }
  };

  const handleSelectRule = async (rule: RuleRecord) => {
    try {
      const detail = await ruleService.getRule(rule.rule_id);
      setSelectedRule(detail);
    } catch {
      setSelectedRule(rule);
    }
  };

  if (loading) return <LoadingSpinner label="Loading regulatory rules..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Rule Management</h1>
          <p className="text-sm text-slate-500">
            Administer versioned Legal Metrology rules, drafts, and approval workflows.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateForm}
          className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          <Plus className="h-4 w-4" />
          Create Rule Draft
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadRules} />}

      {showForm && (
        <form
          onSubmit={handleSave}
          className="rounded-lg border border-slate-200 bg-white p-5 space-y-4"
        >
          <h2 className="text-sm font-semibold text-slate-900">
            {editingRuleId ? `Edit Rule Draft (${editingRuleId})` : 'New Rule Draft'}
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-medium text-slate-700">Rule Number</label>
              <input
                type="text"
                required
                value={formState.rule_number}
                onChange={(e) => setFormState({ ...formState, rule_number: e.target.value })}
                placeholder="e.g., 6(1)(a)"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">Category</label>
              <input
                type="text"
                required
                value={formState.category}
                onChange={(e) => setFormState({ ...formState, category: e.target.value })}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">Effective Date</label>
              <input
                type="date"
                required
                value={formState.effective_date}
                onChange={(e) => setFormState({ ...formState, effective_date: e.target.value })}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">Regulatory Source</label>
            <input
              type="text"
              required
              value={formState.source}
              onChange={(e) => setFormState({ ...formState, source: e.target.value })}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">Description</label>
            <textarea
              required
              rows={2}
              value={formState.description}
              onChange={(e) => setFormState({ ...formState, description: e.target.value })}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-md bg-slate-900 px-4 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {saving ? 'Saving...' : 'Save Draft'}
            </button>
          </div>
        </form>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white lg:col-span-8">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-medium">Rule ID</th>
                  <th className="px-4 py-3 font-medium">Rule #</th>
                  <th className="px-4 py-3 font-medium">Description</th>
                  <th className="px-4 py-3 font-medium">Version</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rules.map((rule) => (
                  <tr
                    key={rule.rule_id}
                    onClick={() => void handleSelectRule(rule)}
                    className="cursor-pointer hover:bg-slate-50"
                  >
                    <td className="px-4 py-3 font-mono text-slate-800">{rule.rule_id}</td>
                    <td className="px-4 py-3 font-medium text-slate-900">{rule.rule_number}</td>
                    <td className="max-w-xs truncate px-4 py-3 text-slate-600">
                      {rule.description}
                    </td>
                    <td className="px-4 py-3 text-slate-600">{rule.version}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={rule.approval_status} />
                    </td>
                    <td
                      className="px-4 py-3 text-right space-x-2"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        onClick={() => openEditForm(rule)}
                        title="Edit rule"
                        className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-[11px] text-slate-700 hover:bg-slate-100"
                      >
                        <Edit3 className="h-3 w-3" />
                        Edit
                      </button>
                      {rule.approval_status !== 'APPROVED' && (
                        <button
                          type="button"
                          onClick={() => void handleApprove(rule.rule_id)}
                          className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 text-[11px] text-white hover:bg-emerald-700"
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          Approve
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Rule Details & History */}
        <div className="rounded-lg border border-slate-200 bg-white p-5 lg:col-span-4">
          {!selectedRule ? (
            <p className="py-12 text-center text-xs text-slate-500">
              Select a rule to inspect full metadata and version history.
            </p>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold text-slate-900">
                  {selectedRule.rule_id}
                </span>
                <StatusBadge status={selectedRule.approval_status} />
              </div>
              <p className="text-slate-700">{selectedRule.description}</p>
              <div className="space-y-1 border-t border-slate-100 pt-3 text-slate-600">
                <p>Rule Number: {selectedRule.rule_number}</p>
                <p>Category: {selectedRule.category}</p>
                <p>Version: {selectedRule.version}</p>
                <p>Effective Date: {selectedRule.effective_date}</p>
                <p>Source: {selectedRule.source}</p>
              </div>

              <div className="border-t border-slate-100 pt-3">
                <h3 className="mb-2 flex items-center gap-1.5 font-semibold text-slate-900">
                  <History className="h-3.5 w-3.5" />
                  Version History
                </h3>
                {!selectedRule.history || selectedRule.history.length === 0 ? (
                  <p className="text-slate-400">No prior versions recorded.</p>
                ) : (
                  <ul className="space-y-2">
                    {selectedRule.history.map((h) => (
                      <li key={h.version} className="rounded border border-slate-200 p-2">
                        <div className="flex justify-between font-medium text-slate-800">
                          <span>v{h.version}</span>
                          <span className="text-slate-500">
                            {new Date(h.updated_at).toLocaleDateString()}
                          </span>
                        </div>
                        {h.change_summary && (
                          <p className="mt-1 text-slate-600">{h.change_summary}</p>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
