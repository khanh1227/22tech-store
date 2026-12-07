import type { ProductImage } from "../../lib/types";

interface ProductImgProps {
  image?: ProductImage | null;
  images?: ProductImage[];
  fallbackUrl?: string | null;
  alt: string;
  sizes?: string;
  width?: number;
  height?: number;
  loading?: "lazy" | "eager";
  className?: string;
  style?: React.CSSProperties;
}

export function ProductImg({
  image,
  images,
  fallbackUrl,
  alt,
  sizes = "(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 320px",
  width = 400,
  height = 300,
  loading = "lazy",
  className,
  style,
}: ProductImgProps) {
  const primary = image ?? images?.[0] ?? null;

  if (primary) {
    const w = primary.width || width;
    const h = primary.height || height;
    return (
      <img
        src={primary.url_800}
        srcSet={`${primary.url_320} 320w, ${primary.url_800} 800w, ${primary.url_1600} 1600w`}
        sizes={sizes}
        alt={primary.alt || alt}
        width={w}
        height={h}
        loading={loading}
        decoding="async"
        className={className}
        style={style}
      />
    );
  }

  if (fallbackUrl) {
    return (
      <img
        src={fallbackUrl}
        alt={alt}
        width={width}
        height={height}
        loading={loading}
        decoding="async"
        className={className}
        style={style}
      />
    );
  }

  return null;
}
