import api from './api';
import { PaginatedResponse, RuleRecord } from '../types';

export interface RuleDraftPayload {
  rule_number: string;
  description: string;
  category: string;
  effective_date: string;
  source: string;
}

export const ruleService = {
  async listRules(): Promise<RuleRecord[]> {
    const { data } = await api.get<RuleRecord[] | PaginatedResponse<RuleRecord>>('/rules');
    return Array.isArray(data) ? data : data.items ?? [];
  },

  async getRule(ruleId: string): Promise<RuleRecord> {
    const { data } = await api.get<RuleRecord>(`/rules/${ruleId}`);
    return data;
  },

  async createRuleDraft(payload: RuleDraftPayload): Promise<RuleRecord> {
    const { data } = await api.post<RuleRecord>('/rules', payload);
    return data;
  },

  async updateRule(ruleId: string, payload: Partial<RuleDraftPayload>): Promise<RuleRecord> {
    const { data } = await api.put<RuleRecord>(`/rules/${ruleId}`, payload);
    return data;
  },

  async approveRule(ruleId: string): Promise<RuleRecord> {
    const { data } = await api.post<RuleRecord>(`/rules/${ruleId}/approve`);
    return data;
  },
};
