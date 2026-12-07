export const queryKeys = {
  auth: {
    all: ["auth"] as const,
    me: () => ["auth", "me"] as const,
    addresses: () => ["auth", "addresses"] as const,
  },
  catalog: {
    all: ["catalog"] as const,
    categories: () => ["catalog", "categories"] as const,
    facets: (categoryId?: string) => ["catalog", "facets", categoryId ?? "all"] as const,
    products: (params: Record<string, string | string[] | undefined>) =>
      ["catalog", "products", params] as const,
    suggestions: (q: string) => ["catalog", "suggestions", q] as const,
    product: (id: string) => ["catalog", "product", id] as const,
  },
  cart: {
    all: ["cart"] as const,
    detail: () => ["cart", "detail"] as const,
  },
  orders: {
    all: ["orders"] as const,
    list: (page: number) => ["orders", "list", page] as const,
    detail: (id: string) => ["orders", "detail", id] as const,
  },
  payments: {
    all: ["payments"] as const,
    overview: (orderId: string) => ["payments", "overview", orderId] as const,
  },
  staff: {
    all: ["staff"] as const,
    orders: (params: Record<string, string | undefined>) =>
      ["staff", "orders", params] as const,
    order: (id: string) => ["staff", "order", id] as const,
    inventory: (page: number, pageSize = 20) => ["staff", "inventory", page, pageSize] as const,
    lowStock: (page: number, pageSize = 20) => ["staff", "lowStock", page, pageSize] as const,
    stockMovements: (variantId?: string, page = 1) =>
      ["staff", "stockMovements", variantId ?? "all", page] as const,
    products: () => ["staff", "products"] as const,
    receipts: (page: number) => ["staff", "receipts", page] as const,
    receipt: (id: string) => ["staff", "receipt", id] as const,
  },
  admin: {
    all: ["admin"] as const,
    categories: () => ["admin", "categories"] as const,
    specDefinitions: (categoryId: string) => ["admin", "specDefs", categoryId] as const,
    products: () => ["admin", "products"] as const,
    productImages: (productId: string) => ["admin", "productImages", productId] as const,
    users: () => ["admin", "users"] as const,
    adjustments: (page = 1, pageSize = 20) => ["admin", "adjustments", page, pageSize] as const,
    revenue: (from?: string, to?: string, source?: string) =>
      ["admin", "revenue", from ?? "", to ?? "", source ?? ""] as const,
    topProducts: (params: Record<string, string | number | undefined>) =>
      ["admin", "topProducts", params] as const,
    inventoryReport: (page = 1, pageSize = 20, sortBy?: string, sortDir?: string) =>
      ["admin", "inventoryReport", page, pageSize, sortBy ?? "", sortDir ?? ""] as const,
    allVariants: () => ["admin", "allVariants"] as const,
    errorLogs: (params: Record<string, string | undefined>) =>
      ["admin", "errorLogs", params] as const,
    paymentReviews: (page: number, pageSize: number) =>
      ["admin", "paymentReviews", page, pageSize] as const,
    auditEvents: (params: Record<string, string | undefined>) =>
      ["admin", "auditEvents", params] as const,
  },
};
