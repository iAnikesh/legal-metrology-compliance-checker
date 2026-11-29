import api from './api';

export const reportService = {
  async downloadPdf(scanId: string): Promise<Blob> {
    const { data } = await api.post<Blob>(`/reports/${scanId}/pdf`, null, {
      responseType: 'blob',
    });
    return data;
  },

  async downloadDocx(scanId: string): Promise<Blob> {
    const { data } = await api.post<Blob>(`/reports/${scanId}/docx`, null, {
      responseType: 'blob',
    });
    return data;
  },
};

export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = window.URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.URL.revokeObjectURL(url);
}
