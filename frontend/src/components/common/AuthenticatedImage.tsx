import { forwardRef, ImgHTMLAttributes, useEffect, useState } from 'react';
import api from '../../services/api';

interface AuthenticatedImageProps extends Omit<ImgHTMLAttributes<HTMLImageElement>, 'src'> {
  src?: string;
  fallbackText?: string;
}

function normalizeApiImagePath(url: string): string {
  if (url.startsWith('/api/v1/')) {
    return url.slice('/api/v1'.length);
  }
  return url;
}

/**
 * Fetches protected backend images via the configured Axios client so JWT Authorization headers
 * are included without exposing tokens in query parameters.
 */
export const AuthenticatedImage = forwardRef<HTMLImageElement, AuthenticatedImageProps>(
  function AuthenticatedImage({ src, alt, fallbackText = 'Unable to load image', className, ...rest }, ref) {
    const [objectUrl, setObjectUrl] = useState<string | null>(null);
    const [loadError, setLoadError] = useState(false);

    useEffect(() => {
      if (!src) {
        setObjectUrl(null);
        setLoadError(true);
        return;
      }

      if (src.startsWith('blob:') || src.startsWith('data:')) {
        setObjectUrl(src);
        setLoadError(false);
        return;
      }

      const controller = new AbortController();
      let activeBlobUrl: string | null = null;
      setLoadError(false);
      setObjectUrl(null);

      api
        .get<Blob>(normalizeApiImagePath(src), {
          responseType: 'blob',
          signal: controller.signal,
        })
        .then(({ data }) => {
          if (controller.signal.aborted) return;
          activeBlobUrl = URL.createObjectURL(data);
          setObjectUrl(activeBlobUrl);
        })
        .catch(() => {
          if (!controller.signal.aborted) {
            setLoadError(true);
          }
        });

      return () => {
        controller.abort();
        if (activeBlobUrl) {
          URL.revokeObjectURL(activeBlobUrl);
        }
      };
    }, [src]);

    if (loadError) {
      return (
        <div
          className={`flex min-h-[140px] items-center justify-center rounded border border-slate-200 bg-slate-100 p-4 text-xs text-slate-500 ${
            className || ''
          }`}
        >
          {fallbackText}
        </div>
      );
    }

    if (!objectUrl) {
      return (
        <div
          className={`flex min-h-[140px] items-center justify-center rounded border border-slate-200 bg-slate-100 p-4 text-xs text-slate-400 ${
            className || ''
          }`}
        >
          Loading image...
        </div>
      );
    }

    return <img ref={ref} src={objectUrl} alt={alt} className={className} {...rest} />;
  }
);
