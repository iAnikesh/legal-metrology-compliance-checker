import api from './api';
import { PaginatedResponse, ReviewQueueItem } from '../types';

export const reviewService = {
  async listQueue(): Promise<ReviewQueueItem[]> {
    const { data } = await api.get<ReviewQueueItem[] | PaginatedResponse<ReviewQueueItem>>('/review-queue');
    return Array.isArray(data) ? data : data.items ?? [];
  },

  async getReviewDetail(scanId: string): Promise<ReviewQueueItem> {
    const { data } = await api.get<ReviewQueueItem>(`/review-queue/${scanId}`);
    return data;
  },

  async approve(scanId: string, reviewerComment: string): Promise<unknown> {
    const { data } = await api.post(`/review-queue/${scanId}/approve`, {
      reviewer_comment: reviewerComment,
    });
    return data;
  },

  async reject(scanId: string, reviewerComment: string): Promise<unknown> {
    const { data } = await api.post(`/review-queue/${scanId}/reject`, {
      reviewer_comment: reviewerComment,
    });
    return data;
  },
};
