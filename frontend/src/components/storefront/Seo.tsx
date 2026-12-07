export function productPath(product: { id: string; slug?: string | null }) {
  return `/products/${encodeURIComponent(product.slug || product.id)}`;
}

export function publicUrl(path: string) {
  return new URL(path, import.meta.env.VITE_FRONTEND_BASE_URL || window.location.origin).href;
}

export function Seo({ title, description, path, image, product }: {
  title: string;
  description: string;
  path: string;
  image?: string | null;
  product?: object;
}) {
  const url = publicUrl(path);
  const fullTitle = `${title} | 22Tech`;
  return (
    <>
      <title>{fullTitle}</title>
      <meta name="description" content={description} />
      <link rel="canonical" href={url} />
      <meta property="og:title" content={fullTitle} />
      <meta property="og:description" content={description} />
      <meta property="og:url" content={url} />
      <meta property="og:type" content={product ? "product" : "website"} />
      {image ? <meta property="og:image" content={publicUrl(image)} /> : null}
      {product ? (
        <script type="application/ld+json">
          {JSON.stringify(product).replace(/</g, "\\u003c")}
        </script>
      ) : null}
    </>
  );
}
