import api from './api';
import {
  ComplianceResponse,
  ExtractedFieldData,
  IngredientsResponse,
  PaginatedResponse,
  PanelType,
  ScanDetail,
  ScanListItem,
  ScanQualityResponse,
  ScanStatusResponse,
  ScanUploadConfig,
} from '../types';

export interface SubmitScanPayload {
  images: File[];
  category: string;
  product_name?: string;
  panel_type?: PanelType;
  panel_types?: PanelType[];
  allow_poor_quality?: boolean;
}

export interface SubmitScanResponse {
  scan_id: string;
  product_id: string;
  status: string;
  current_stage?: string;
  message: string;
}

export interface ScanQueryParams {
  page?: number;
  limit?: number;
  status?: string;
  category?: string;
  date_from?: string;
  date_to?: string;
}

export const scanService = {
  async getUploadConfig(): Promise<ScanUploadConfig> {
    const { data } = await api.get<ScanUploadConfig>('/scans/config');
    return data;
  },

  async submitScan(
    payload: SubmitScanPayload,
    onUploadProgress?: (percent: number | null) => void
  ): Promise<SubmitScanResponse> {
    const formData = new FormData();
    payload.images.forEach((file) => {
      formData.append('images', file);
    });
    formData.append('category', payload.category);
    if (payload.product_name) {
      formData.append('product_name', payload.product_name);
    }
    if (payload.panel_type) {
      formData.append('panel_type', payload.panel_type);
    }
    if (payload.panel_types && payload.panel_types.length > 0) {
      payload.panel_types.forEach((pt) => formData.append('panel_types', pt));
    }
    if (payload.allow_poor_quality !== undefined) {
      formData.append('allow_poor_quality', String(payload.allow_poor_quality));
    }

    const { data } = await api.post<SubmitScanResponse>('/scans', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
      onUploadProgress: (evt) => {
        if (onUploadProgress) {
          onUploadProgress(evt.total ? Math.round((evt.loaded * 100) / evt.total) : null);
        }
      },
    });
    return data;
  },

  async getScan(scanId: string): Promise<ScanDetail> {
    const { data } = await api.get<ScanDetail>(`/scans/${scanId}`);
    return data;
  },

  async getScanStatus(scanId: string): Promise<ScanStatusResponse> {
    const { data } = await api.get<ScanStatusResponse>(`/scans/${scanId}/status`);
    return data;
  },

  async listScans(params?: ScanQueryParams): Promise<PaginatedResponse<ScanListItem> | ScanListItem[]> {
    const { data } = await api.get<PaginatedResponse<ScanListItem> | ScanListItem[]>('/scans', { params });
    return data;
  },

  async getScanQuality(scanId: string): Promise<ScanQualityResponse> {
    const { data } = await api.get<ScanQualityResponse>(`/scans/${scanId}/quality`);
    return data;
  },

  async getExtraction(scanId: string): Promise<{ fields: Record<string, ExtractedFieldData> }> {
    const { data } = await api.get<{ fields: Record<string, ExtractedFieldData> }>(`/scans/${scanId}/extraction`);
    return data;
  },

  async updateExtraction(scanId: string, fields: Record<string, string>): Promise<unknown> {
    const { data } = await api.patch(`/scans/${scanId}/extraction`, { fields });
    return data;
  },

  async getCompliance(scanId: string): Promise<ComplianceResponse> {
    const { data } = await api.get<ComplianceResponse>(`/scans/${scanId}/compliance`);
    return data;
  },

  async getIngredients(scanId: string): Promise<IngredientsResponse> {
    const { data } = await api.get<IngredientsResponse>(`/scans/${scanId}/ingredients`);
    return data;
  },
};
