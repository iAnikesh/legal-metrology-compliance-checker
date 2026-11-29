import api from './api';
import { PaginatedResponse, ProductRecord, ScanListItem } from '../types';

export interface ProductQueryParams {
  search?: string;
  category?: string;
  status?: string;
  page?: number;
  limit?: number;
}

export const productService = {
  async listProducts(
    params?: ProductQueryParams
  ): Promise<PaginatedResponse<ProductRecord> | ProductRecord[]> {
    const { data } = await api.get<PaginatedResponse<ProductRecord> | ProductRecord[]>('/products', {
      params,
    });
    return data;
  },

  async getProduct(productId: string): Promise<ProductRecord> {
    const { data } = await api.get<ProductRecord>(`/products/${productId}`);
    return data;
  },

  async getProductScans(productId: string): Promise<ScanListItem[]> {
    const { data } = await api.get<ScanListItem[] | PaginatedResponse<ScanListItem>>(
      `/products/${productId}/scans`
    );
    return Array.isArray(data) ? data : data.items;
  },
};
