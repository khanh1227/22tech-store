// Typed API client backed by OpenAPI schema (`src/lib/api-schema.d.ts`).
// Keeps single-flight refresh, credentials: "include", X-Request-ID, and error envelope parsing.
import type { components, paths } from "./api-schema";
import type {
  Address,
  ApiError,
  AuditEvent,
  AuthRegisterResult,
  AuthToken,
  Cart,
  CatalogFacets,
  Category,
  ClientErrorPayload,
  ErrorLog,
  InventoryItem,
  LowStockItem,
  Order,
  OrderListItem,
  PaymentOverview,
  PaymentReviewItem,
  Product,
  ProductImage,
  ProductVariant,
  RevenueReport,
  ReviewResolutionAction,
  SpecDefinition,
  StockAdjustment,
  StockMovement,
  StockReceipt,
  User,
  VariantLookup,
} from "./types";

type Schemas = components["schemas"];

export type AdminCategoryParams = NonNullable<paths["/api/v1/admin/categories"]["get"]["parameters"]["query"]>;
export type AdminProductParams = NonNullable<paths["/api/v1/admin/products"]["get"]["parameters"]["query"]>;
export type AdminUserParams = NonNullable<paths["/api/v1/admin/users"]["get"]["parameters"]["query"]>;

function withQuery(path: string, params: Record<string, string | number | null | undefined>): string {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(params)) {
    if (value != null && value !== "") query.set(name, String(value));
  }
  return query.size ? `${path}?${query}` : path;
}

// Compile-time guard helper ensuring path + method exist in OpenAPI `paths`.
export type ApiPath = keyof paths;

export const API_BASE =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL ??
  "/api/v1";

export class ApiClientError extends Error {
  code: string;
  status: number;
  details?: unknown;
  requestId?: string;
  constructor(
    status: number,
    code: string,
    message: string,
    details?: unknown,
    requestId?: string,
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

type AuthBridge = {
  onTokenRefreshed?: (session: AuthToken) => void;
  onAuthExpired?: () => void;
};

let authBridge: AuthBridge = {};
let inflightRefresh: Promise<AuthToken | null> | null = null;

export function setAuthBridge(bridge: AuthBridge) {
  authBridge = bridge;
}

export function newRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `req-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

export async function refreshAccessToken(): Promise<AuthToken | null> {
  if (inflightRefresh) return inflightRefresh;
  inflightRefresh = (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-Request-ID": newRequestId(),
        },
      });
      if (!res.ok) {
        authBridge.onAuthExpired?.();
        return null;
      }
      const data = (await res.json()) as AuthToken;
      authBridge.onTokenRefreshed?.(data);
      return data;
    } catch {
      return null;
    } finally {
      inflightRefresh = null;
    }
  })();
  return inflightRefresh;
}

export interface RequestOptions extends RequestInit {
  token?: string;
  skipAuthRetry?: boolean;
  responseType?: "json" | "text" | "blob";
}

function isFormDataBody(body: BodyInit | null | undefined): boolean {
  return typeof FormData !== "undefined" && body instanceof FormData;
}

async function parseErrorAndThrow(res: Response): Promise<never> {
  const reqIdHeader = res.headers.get("X-Request-ID") ?? undefined;
  const body = await res.json().catch(() => ({}));
  const err = body as ApiError;
  throw new ApiClientError(
    res.status,
    err.error?.code ?? "UNKNOWN",
    err.error?.message ?? (res.statusText || `HTTP ${res.status}`),
    err.error?.details,
    err.error?.request_id ?? reqIdHeader,
  );
}

export async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { token, skipAuthRetry, responseType = "json", headers: optHeaders, ...fetchOpts } = options;

  const buildHeaders = (tok?: string): Record<string, string> => {
    const h: Record<string, string> = {};
    if (!isFormDataBody(fetchOpts.body)) {
      h["Content-Type"] = "application/json";
    }
    if (optHeaders) {
      if (optHeaders instanceof Headers) {
        optHeaders.forEach((v, k) => {
          h[k] = v;
        });
      } else if (Array.isArray(optHeaders)) {
        optHeaders.forEach(([k, v]) => {
          h[k] = v;
        });
      } else {
        Object.assign(h, optHeaders);
      }
    }
    if (!h["X-Request-ID"]) {
      h["X-Request-ID"] = newRequestId();
    }
    if (tok) h["Authorization"] = `Bearer ${tok}`;
    return h;
  };

  let res = await fetch(`${API_BASE}${path}`, {
    ...fetchOpts,
    credentials: "include",
    headers: buildHeaders(token),
  });

  const canAttemptRefresh =
    res.status === 401 &&
    !skipAuthRetry &&
    !path.startsWith("/auth/login") &&
    !path.startsWith("/auth/register") &&
    !path.startsWith("/auth/refresh") &&
    !path.startsWith("/auth/logout");

  if (canAttemptRefresh) {
    const refreshed = await refreshAccessToken();
    if (refreshed?.access_token) {
      res = await fetch(`${API_BASE}${path}`, {
        ...fetchOpts,
        credentials: "include",
        headers: buildHeaders(refreshed.access_token),
      });
    }
  }

  if (res.status === 204) return undefined as T;
  if (!res.ok) {
    await parseErrorAndThrow(res);
  }
  if (responseType === "text") {
    return (await res.text()) as T;
  }
  if (responseType === "blob") {
    return (await res.blob()) as T;
  }
  return (await res.json().catch(() => ({}))) as T;
}

// Helper ensuring path literal aligns with OpenAPI schema `/api/v1${P}`
function apiPath<P extends string>(p: `/api/v1${P}` extends ApiPath ? P : never): P {
  return p;
}

export const api = {
  // -- Auth
  register: (data: Schemas["AuthRegister"]) =>
    request<AuthRegisterResult>(apiPath("/auth/register"), {
      method: "POST",
      body: JSON.stringify(data),
    }),
  login: (data: Schemas["AuthLogin"]) =>
    request<AuthToken>(apiPath("/auth/login"), { method: "POST", body: JSON.stringify(data) }),
  refresh: () => refreshAccessToken(),
  me: (token: string) => request<User>(apiPath("/auth/me"), { token }),
  logout: (token?: string | null) =>
    request<void>(apiPath("/auth/logout"), {
      method: "POST",
      token: token ?? undefined,
      skipAuthRetry: true,
    }),
  logoutAll: (token: string) =>
    request<void>(apiPath("/auth/logout-all"), { method: "POST", token, skipAuthRetry: true }),
  requestVerifyEmail: (token: string) =>
    request<Schemas["MessageOut"]>(apiPath("/auth/verify-email/request"), {
      method: "POST",
      token,
    }),
  confirmVerifyEmail: (verificationToken: string) =>
    request<User>(apiPath("/auth/verify-email/confirm"), {
      method: "POST",
      body: JSON.stringify({ token: verificationToken } satisfies Schemas["VerifyEmailConfirmRequest"]),
    }),
  forgotPassword: (email: string) =>
    request<Schemas["MessageOut"]>(apiPath("/auth/password/forgot"), {
      method: "POST",
      body: JSON.stringify({ email } satisfies Schemas["PasswordForgotRequest"]),
    }),
  resetPassword: (resetToken: string, new_password: string) =>
    request<Schemas["MessageOut"]>(apiPath("/auth/password/reset"), {
      method: "POST",
      body: JSON.stringify({
        token: resetToken,
        new_password,
      } satisfies Schemas["PasswordResetRequest"]),
    }),
  changePassword: (token: string, current_password: string, new_password: string) =>
    request<Schemas["MessageOut"]>(apiPath("/me/password"), {
      method: "POST",
      token,
      body: JSON.stringify({
        current_password,
        new_password,
      } satisfies Schemas["PasswordChangeRequest"]),
      skipAuthRetry: true,
    }),

  // -- Profile & Addresses
  patchMe: (token: string, data: Schemas["ProfilePatch"]) =>
    request<User>(apiPath("/me"), { method: "PATCH", token, body: JSON.stringify(data) }),
  addresses: async (token: string): Promise<Address[]> => {
    const res = await request<Schemas["AddressListOut"] | Address[]>(apiPath("/me/addresses"), {
      token,
    });
    return Array.isArray(res) ? res : (res?.items ?? []);
  },
  addressDetail: (token: string, id: string) =>
    request<Address>(`/me/addresses/${id}`, { token }),
  createAddress: (token: string, data: Schemas["AddressInput"]) =>
    request<Address>(apiPath("/me/addresses"), {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  updateAddress: (token: string, id: string, data: Schemas["AddressPatch"]) =>
    request<Address>(`/me/addresses/${id}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  deleteAddress: (token: string, id: string) =>
    request<void>(`/me/addresses/${id}`, { method: "DELETE", token }),

  // -- Catalog
  features: () => request<Schemas["FeaturesOut"]>(apiPath("/config/features")),
  categories: () => request<Category[]>(apiPath("/categories")),
  categorySpecs: (id: string) => request<SpecDefinition[]>(`/categories/${id}/specs`),
  catalogFacets: (categoryId?: string) => {
    const q = new URLSearchParams();
    if (categoryId) q.set("category_id", categoryId);
    const qs = q.toString() ? `?${q.toString()}` : "";
    return request<CatalogFacets>(`/catalog/facets${qs}`);
  },
  products: (params: Record<string, string | string[] | undefined>) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (Array.isArray(v)) {
        v.forEach((item) => {
          if (item) q.append(k, item);
        });
      } else if (v !== undefined && v !== "") {
        q.set(k, v);
      }
    });
    return request<{ items: Product[]; total: number; page: number; page_size: number }>(
      `/products?${q.toString()}`,
    );
  },
  product: (id: string) => request<Product>(`/products/${id}`),

  // -- Cart
  cart: (token: string) => request<Cart>(apiPath("/cart"), { token }),
  addCartItem: (token: string, variant_id: string, quantity: number) =>
    request<Cart>(apiPath("/cart/items"), {
      method: "POST",
      token,
      body: JSON.stringify({ variant_id, quantity } satisfies Schemas["CartItemInput"]),
    }),
  updateCartItem: (token: string, item_id: string, quantity: number) =>
    request<Cart>(`/cart/items/${item_id}`, {
      method: "PATCH",
      token,
      body: JSON.stringify({ quantity } satisfies Schemas["QuantityPatch"]),
    }),
  removeCartItem: (token: string, item_id: string) =>
    request<void>(`/cart/items/${item_id}`, { method: "DELETE", token }),

  // -- Orders
  checkout: (
    token: string,
    data: {
      fulfillment: "DELIVERY" | "PICKUP";
      payment_method: "SANDBOX" | "COD" | "STORE";
      address_id?: string;
      cart_item_ids?: string[];
    },
    idempotencyKey?: string,
  ) =>
    request<{ order: Order; next_action: string }>(apiPath("/orders"), {
      method: "POST",
      token,
      headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
      body: JSON.stringify(data satisfies Schemas["CheckoutRequest"]),
    }),
  myOrders: (token: string, page = 1) =>
    request<{ items: OrderListItem[]; total: number; page: number; page_size: number }>(
      `/orders?page=${page}`,
      { token },
    ),
  order: (token: string, id: string) => request<Order>(`/orders/${id}`, { token }),
  cancelOrder: (token: string, id: string, reason?: string) =>
    request<Order>(`/orders/${id}/cancel`, {
      method: "POST",
      token,
      body: JSON.stringify({ reason } satisfies Schemas["CancelRequest"]),
    }),

  // -- Payments
  sandboxAttempt: (token: string, orderId: string) =>
    request<Schemas["PaymentAttemptStart"]>(`/orders/${orderId}/payments/sandbox-attempts`, {
      method: "POST",
      token,
    }),
  orderPayment: (token: string, orderId: string) =>
    request<PaymentOverview>(`/orders/${orderId}/payments`, { token }),
  submitSimulatedPayment: (token: string, orderId: string, attemptId: string, outcome: Schemas["SimulatedPaymentResult"]["outcome"]) =>
    request<void>(`/orders/${orderId}/payments/simulated-attempts/${attemptId}/result`, {
      method: "POST",
      token,
      body: JSON.stringify({ outcome }),
    }),

  // -- Staff
  shippingQuote: (token: string, addressId: string, signal: AbortSignal, cartItemIds?: string[]) => {
    const params = new URLSearchParams({ address_id: addressId });
    cartItemIds?.forEach((id) => params.append("cart_item_ids", id));
    return request<Schemas["ShippingQuoteOut"]>(
      apiPath("/cart/shipping-quote") + "?" + params.toString(),
      { token, signal },
    );
  },

  adminRoles: (token: string) =>
    request<Schemas["RbacOverviewOut"]>(apiPath("/admin/roles"), { token }),
  adminShippingRules: (token: string, page: number) =>
    request<paths["/api/v1/admin/shipping-rules"]["get"]["responses"][200]["content"]["application/json"]>(
      apiPath("/admin/shipping-rules") + "?" + new URLSearchParams({ page: String(page) }), { token },
    ),
  saveShippingRule: (token: string, input: Schemas["ShippingRuleInput"], rule?: Schemas["ShippingRuleOut"]) =>
    request<Schemas["ShippingRuleOut"]>(rule ? `/admin/shipping-rules/${rule.id}` : apiPath("/admin/shipping-rules"), {
      method: rule ? "PATCH" : "POST",
      token,
      body: JSON.stringify(rule ? { ...input, version: rule.version } : input),
    }),
  deleteShippingRule: (token: string, rule: Schemas["ShippingRuleOut"]) =>
    request<void>(`/admin/shipping-rules/${rule.id}`, {
      method: "DELETE", token, headers: { "If-Match": String(rule.version) },
    }),

  staffOrders: (token: string, params: Record<string, string | undefined> = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) q.set(k, v);
    });
    return request<{ items: OrderListItem[]; total: number; page: number; page_size: number }>(
      `/staff/orders?${q.toString()}`,
      { token },
    );
  },
  staffOrder: (token: string, id: string) => request<Order>(`/staff/orders/${id}`, { token }),
  staffDispatch: (token: string, id: string, payload: Schemas["DispatchRequest"]) =>
    request<Order>(`/staff/orders/${id}/dispatch`, { method: "POST", token, body: JSON.stringify(payload) }),
  staffMarkReady: (token: string, id: string) =>
    request<Order>(`/staff/orders/${id}/mark-ready`, { method: "POST", token }),
  staffComplete: (token: string, id: string, payment_collected?: boolean) =>
    request<Order>(`/staff/orders/${id}/complete`, {
      method: "POST",
      token,
      body: JSON.stringify({ payment_collected } satisfies Schemas["CompleteRequest"]),
    }),
  staffCancelOverdue: (token: string, id: string) =>
    request<Order>(`/staff/orders/${id}/cancel-overdue-pickup`, { method: "POST", token }),
  staffCounter: (
    token: string,
    items: Schemas["CartItemInput"][],
    idempotencyKey?: string,
  ) =>
    request<Order>(apiPath("/staff/counter-orders"), {
      method: "POST",
      token,
      headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
      body: JSON.stringify({
        items,
        payment_collected: true,
      } satisfies Schemas["CounterOrderInput"]),
    }),
  staffInventory: (token: string, page = 1, pageSize = 20) =>
    request<{ items: InventoryItem[]; total: number }>(
      `/staff/inventory?page=${page}&page_size=${pageSize}`,
      { token },
    ),
  staffLowStock: (token: string, page = 1, pageSize = 20) =>
    request<{ items: LowStockItem[]; total: number }>(
      `/staff/inventory/low-stock?page=${page}&page_size=${pageSize}`,
      { token },
    ),
  staffStockMovements: (token: string, variantId?: string, page = 1) => {
    const q = new URLSearchParams({ page: String(page) });
    if (variantId) q.set("variant_id", variantId);
    return request<{ items: StockMovement[]; total: number }>(
      `/staff/stock-movements?${q.toString()}`,
      { token },
    );
  },
  staffVariantLookup: (token: string, code: string) =>
    request<VariantLookup>(`/staff/variants/lookup?code=${encodeURIComponent(code)}`, { token }),
  staffOrderReceiptHtml: (token: string, orderId: string): Promise<string> =>
    request<string>(`/staff/orders/${orderId}/receipt`, {
      token,
      responseType: "text",
    }),
  staffProducts: (token: string, page_size = 200, page = 1) =>
    request<{ items: Product[]; total: number; page: number; page_size: number }>(
      `/staff/products?page=${page}&page_size=${page_size}`,
      { token },
    ),
  staffReceipts: (token: string, page = 1) =>
    request<{ items: StockReceipt[]; total: number }>(`/staff/stock-receipts?page=${page}`, {
      token,
    }),
  staffReceipt: (token: string, id: string) =>
    request<StockReceipt>(`/staff/stock-receipts/${id}`, { token }),
  staffCreateReceipt: (token: string, items: Schemas["ReceiptItemInput"][]) =>
    request<StockReceipt>(apiPath("/staff/stock-receipts"), {
      method: "POST",
      token,
      body: JSON.stringify({ items } satisfies Schemas["ReceiptInput"]),
    }),
  staffReplaceReceipt: (token: string, id: string, items: Schemas["ReceiptItemInput"][]) =>
    request<StockReceipt>(`/staff/stock-receipts/${id}`, {
      method: "PUT",
      token,
      body: JSON.stringify({ items } satisfies Schemas["ReceiptInput"]),
    }),
  staffConfirmReceipt: (token: string, id: string) =>
    request<StockReceipt>(`/staff/stock-receipts/${id}/confirm`, { method: "POST", token }),
  staffDeleteReceipt: (token: string, id: string) =>
    request<void>(`/staff/stock-receipts/${id}`, { method: "DELETE", token }),

  // -- Admin
  adminCategories: (token: string, params: AdminCategoryParams = {}) =>
    request<Schemas["PageOut_CategoryOut_"]>(withQuery(apiPath("/admin/categories"), params), { token }),
  adminCreateCategory: (
    token: string,
    data: { name: string; description?: string | null; status?: "ACTIVE" | "INACTIVE" },
  ) =>
    request<Category>(apiPath("/admin/categories"), {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  adminPatchCategory: (
    token: string,
    id: string,
    data: { name?: string; description?: string | null; status?: "ACTIVE" | "INACTIVE" },
  ) =>
    request<Category>(`/admin/categories/${id}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data satisfies Schemas["CategoryPatch"]),
    }),
  adminDeleteCategory: (token: string, id: string) =>
    request<void>(`/admin/categories/${id}`, { method: "DELETE", token }),
  adminProducts: (token: string, params: AdminProductParams = {}) =>
    request<{ items: Product[]; total: number; page: number; page_size: number }>(
      withQuery(apiPath("/admin/products"), params),
      { token },
    ),
  adminProduct: (token: string, productId: string) =>
    request<Product>(`/admin/products/${encodeURIComponent(productId)}`, { token }),
  adminCreateProduct: (
    token: string,
    data: {
      category_id: string;
      name: string;
      brand?: string | null;
      description?: string | null;
      image_url?: string | null;
      status?: "ACTIVE" | "INACTIVE";
    },
  ) =>
    request<Product>(apiPath("/admin/products"), {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  adminPatchProduct: (token: string, id: string, data: Schemas["ProductPatch"]) =>
    request<Product>(`/admin/products/${id}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  adminDeleteProduct: (token: string, id: string, version?: number) =>
    request<void>(`/admin/products/${id}`, {
      method: "DELETE",
      token,
      headers: version != null ? { "If-Match": String(version) } : undefined,
    }),
  adminProductImages: (token: string, productId: string) =>
    request<ProductImage[]>(`/admin/products/${productId}/images`, { token }),
  adminUploadProductImage: (
    token: string,
    productId: string,
    file: File,
    alt?: string,
    variantId?: string | null,
  ): Promise<ProductImage> => {
    const fd = new FormData();
    fd.append("file", file);
    if (alt) fd.append("alt", alt);
    if (variantId) fd.append("variant_id", variantId);
    return request<ProductImage>(`/admin/products/${productId}/images`, {
      method: "POST",
      token,
      body: fd,
    });
  },
  adminReorderProductImages: (token: string, productId: string, imageIds: string[]) =>
    request<ProductImage[]>(`/admin/products/${productId}/images/reorder`, {
      method: "PUT",
      token,
      body: JSON.stringify({
        image_ids: imageIds,
      } satisfies Schemas["ProductImageReorderInput"]),
    }),
  adminPatchProductImage: (
    token: string,
    productId: string,
    imageId: string,
    data: Schemas["ProductImagePatch"],
  ) =>
    request<ProductImage>(`/admin/products/${productId}/images/${imageId}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  adminDeleteProductImage: (token: string, productId: string, imageId: string) =>
    request<void>(`/admin/products/${productId}/images/${imageId}`, {
      method: "DELETE",
      token,
    }),
  adminCreateVariant: (
    token: string,
    productId: string,
    data: {
      sku: string;
      variant_name: string;
      price_vnd: number;
      barcode?: string | null;
      low_stock_threshold?: number | null;
      status?: "ACTIVE" | "INACTIVE";
    },
  ) =>
    request<ProductVariant>(`/admin/products/${productId}/variants`, {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  adminPatchVariant: (token: string, id: string, data: Schemas["VariantPatch"]) =>
    request<ProductVariant>(`/admin/variants/${id}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  adminDeleteVariant: (token: string, id: string, version?: number) =>
    request<void>(`/admin/variants/${id}`, {
      method: "DELETE",
      token,
      headers: version != null ? { "If-Match": String(version) } : undefined,
    }),
  adminSpecDefinitions: (token: string, categoryId: string) =>
    request<SpecDefinition[]>(`/admin/categories/${categoryId}/spec-definitions`, { token }),
  adminCreateSpecDefinition: (
    token: string,
    categoryId: string,
    data: { code: string; name: string; unit?: string | null; is_filterable?: boolean },
  ) =>
    request<SpecDefinition>(`/admin/categories/${categoryId}/spec-definitions`, {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  adminPatchSpecDefinition: (
    token: string,
    id: string,
    data: Schemas["SpecDefinitionPatch"],
  ) =>
    request<SpecDefinition>(`/admin/spec-definitions/${id}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  adminDeleteSpecDefinition: (token: string, id: string) =>
    request<void>(`/admin/spec-definitions/${id}`, { method: "DELETE", token }),
  adminUpsertVariantSpecs: (
    token: string,
    variantId: string,
    specs: Schemas["SpecValueInput"][],
  ) =>
    request<ProductVariant>(`/admin/variants/${variantId}/spec-values`, {
      method: "PUT",
      token,
      body: JSON.stringify(specs),
    }),
  adminUsers: (token: string, params: AdminUserParams = {}) =>
    request<Omit<Schemas["PageOut_UserOut_"], "items"> & { items: User[] }>(
      withQuery(apiPath("/admin/users"), params), { token },
    ),
  adminCreateUser: (
    token: string,
    data: {
      full_name: string;
      email: string;
      password: string;
      role: "STAFF" | "CUSTOMER";
      phone?: string | null;
    },
  ) =>
    request<User>(apiPath("/admin/users"), {
      method: "POST",
      token,
      body: JSON.stringify(data satisfies Schemas["AdminUserInput"]),
    }),
  adminPatchUser: (token: string, id: string, data: Schemas["AdminUserPatch"]) =>
    request<User>(`/admin/users/${id}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  adminAdjustStock: (token: string, variant_id: string, quantity_delta: number, reason: string) =>
    request<StockAdjustment>(`/admin/inventory/${variant_id}/adjustments`, {
      method: "POST",
      token,
      body: JSON.stringify({
        quantity_delta,
        reason,
      } satisfies Schemas["AdjustmentInput"]),
    }),
  adminAdjustments: (token: string, page = 1, page_size = 20) =>
    request<{ items: StockAdjustment[]; total: number; page: number; page_size: number }>(
      `${apiPath("/admin/inventory/adjustments")}?page=${page}&page_size=${page_size}`,
      { token },
    ),
  adminReconcileInventory: (token: string) =>
    request<{ drift_count: number; drifts: unknown[] }>(apiPath("/admin/inventory/reconcile"), {
      method: "POST",
      token,
    }),
  adminRevenue: (token: string, from?: string, to?: string, source?: string) => {
    const q = new URLSearchParams();
    if (from) q.set("from_date", from);
    if (to) q.set("to_date", to);
    if (source) q.set("source", source);
    const qs = q.toString() ? `?${q.toString()}` : "";
    return request<RevenueReport>(`/admin/reports/revenue${qs}`, { token });
  },
  adminExportRevenue: (
    token: string,
    format: "csv" | "xlsx",
    from?: string,
    to?: string,
    source?: string,
  ) => {
    const q = new URLSearchParams({ format });
    if (from) q.set("from_date", from);
    if (to) q.set("to_date", to);
    if (source) q.set("source", source);
    return request<Blob>(`/admin/reports/revenue?${q.toString()}`, {
      token,
      responseType: "blob",
    });
  },
  adminTopProducts: (
    token: string,
    params?: {
      from?: string;
      to?: string;
      source?: string;
      sort_by?: "qty" | "revenue";
      limit?: number;
    },
  ) => {
    const q = new URLSearchParams();
    if (params?.from) q.set("from_date", params.from);
    if (params?.to) q.set("to_date", params.to);
    if (params?.source) q.set("source", params.source);
    if (params?.sort_by) q.set("sort_by", params.sort_by);
    if (params?.limit != null) q.set("limit", String(params.limit));
    const qs = q.toString() ? `?${q.toString()}` : "";
    return request<Schemas["TopProductsReport"]>(`/admin/reports/top-products${qs}`, { token });
  },
  adminExportTopProducts: (
    token: string,
    format: "csv" | "xlsx",
    params?: { from?: string; to?: string; source?: string; sort_by?: "qty" | "revenue"; limit?: number },
  ) => {
    const q = new URLSearchParams({ format });
    if (params?.from) q.set("from_date", params.from);
    if (params?.to) q.set("to_date", params.to);
    if (params?.source) q.set("source", params.source);
    if (params?.sort_by) q.set("sort_by", params.sort_by);
    if (params?.limit != null) q.set("limit", String(params.limit));
    return request<Blob>(`/admin/reports/top-products?${q.toString()}`, {
      token,
      responseType: "blob",
    });
  },
  adminInventoryReport: (
    token: string,
    page = 1,
    page_size = 20,
    sort_by?: "on_hand_qty" | "held_qty" | "available_qty",
    sort_dir?: "asc" | "desc",
  ) => {
    const q = new URLSearchParams({
      page: String(page),
      page_size: String(page_size),
    });
    if (sort_by) {
      q.set("sort_by", sort_by);
      if (sort_dir) q.set("sort_dir", sort_dir);
    }
    return request<Schemas["PageOut_InventoryItemOut_"]>(
      `/admin/reports/inventory?${q.toString()}`,
      { token },
    );
  },
  adminErrorLogs: (
    token: string,
    params?: { level?: string; error_code?: string; page?: string; page_size?: string },
  ) => {
    const q = new URLSearchParams();
    if (params?.level) q.set("level", params.level);
    if (params?.error_code) q.set("error_code", params.error_code);
    if (params?.page) q.set("page", params.page);
    if (params?.page_size) q.set("page_size", params.page_size);
    const qs = q.toString() ? `?${q.toString()}` : "";
    return request<{ items: ErrorLog[]; total: number }>(`/admin/error-logs${qs}`, { token });
  },
  adminPaymentReviews: (token: string, page = 1, page_size = 20) =>
    request<{ items: PaymentReviewItem[]; total: number; page: number; page_size: number }>(
      `/admin/payments/review?page=${page}&page_size=${page_size}`,
      { token },
    ),
  adminResolvePaymentReview: (
    token: string,
    paymentId: string,
    action: ReviewResolutionAction,
    note: string,
  ) =>
    request<PaymentReviewItem>(`/admin/payments/${paymentId}/resolve`, {
      method: "POST",
      token,
      body: JSON.stringify({
        action,
        note,
      } satisfies Schemas["PaymentReviewResolveRequest"]),
    }),
  adminAuditEvents: (
    token: string,
    params?: {
      entity_type?: string;
      entity_id?: string;
      actor_user_id?: string;
      action?: string;
      from_date?: string;
      to_date?: string;
      page?: string;
      page_size?: string;
    },
  ) => {
    const q = new URLSearchParams();
    if (params?.entity_type) q.set("entity_type", params.entity_type);
    if (params?.entity_id) q.set("entity_id", params.entity_id);
    if (params?.actor_user_id) q.set("actor_user_id", params.actor_user_id);
    if (params?.action) q.set("action", params.action);
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.page) q.set("page", params.page);
    if (params?.page_size) q.set("page_size", params.page_size);
    const qs = q.toString() ? `?${q.toString()}` : "";
    return request<{ items: AuditEvent[]; total: number; page: number; page_size: number }>(
      `/admin/audit-events${qs}`,
      { token },
    );
  },

  // -- Client error reporting
  reportClientError: (payload: Partial<ClientErrorPayload> & { message: string }) =>
    request<Schemas["MessageOut"]>(apiPath("/client-errors"), {
      method: "POST",
      skipAuthRetry: true,
      body: JSON.stringify({
        level: "ERROR",
        error_code: "CLIENT_ERROR",
        ...payload,
      }),
    }),
};
