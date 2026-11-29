import api from './api';
import {
  ComplianceDistributionItem,
  DashboardSummary,
  ScanListItem,
  TopViolationItem,
} from '../types';

export const dashboardService = {
  async getSummary(): Promise<DashboardSummary> {
    const { data } = await api.get<DashboardSummary>('/dashboard/summary');
    return data;
  },

  async getComplianceDistribution(): Promise<ComplianceDistributionItem[]> {
    const { data } = await api.get<ComplianceDistributionItem[] | { items: ComplianceDistributionItem[] }>(
      '/dashboard/compliance-distribution'
    );
    return Array.isArray(data) ? data : data.items ?? [];
  },

  async getTopViolations(): Promise<TopViolationItem[]> {
    const { data } = await api.get<TopViolationItem[] | { items: TopViolationItem[] }>(
      '/dashboard/top-violations'
    );
    return Array.isArray(data) ? data : data.items ?? [];
  },

  async getRecentScans(): Promise<ScanListItem[]> {
    const { data } = await api.get<ScanListItem[] | { items: ScanListItem[] }>(
      '/dashboard/recent-scans'
    );
    return Array.isArray(data) ? data : data.items ?? [];
  },
};
