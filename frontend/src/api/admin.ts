import type { components } from "../lib/api-schema";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AdminCategoryParams, type AdminProductParams, type AdminUserParams } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { ReviewResolutionAction } from "../lib/types";
import { queryKeys } from "./keys";

export function useAdminCategoriesQuery(params: AdminCategoryParams = {}) {
  const { token } = useAuth();
  return useQuery({
    queryKey: [...queryKeys.admin.categories(), params],
    queryFn: () => api.adminCategories(token!, params),
    enabled: !!token,
    staleTime: 60_000,
  });
}

export function useAdminCategoryOptionsQuery() {
  const { token } = useAuth();
  return useQuery({
    queryKey: [...queryKeys.admin.categories(), "options"],
    queryFn: async () => {
      const pageSize = 200;
      const first = await api.adminCategories(token!, { page_size: pageSize });
      const categories = [...first.items];
      for (let page = 2; (page - 1) * pageSize < first.total; page += 1) {
        const next = await api.adminCategories(token!, { page, page_size: pageSize });
        categories.push(...next.items);
      }
      return categories;
    },
    enabled: !!token,
    staleTime: 60_000,
  });
}

export function useAdminCreateCategoryMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { name: string; description?: string | null; status?: "ACTIVE" | "INACTIVE" }) =>
      api.adminCreateCategory(token!, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.categories() });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.categories() });
    },
  });
}

export function useAdminPatchCategoryMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data: { name?: string; description?: string | null; status?: "ACTIVE" | "INACTIVE" };
    }) => api.adminPatchCategory(token!, id, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.categories() });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.categories() });
    },
  });
}

export function useAdminDeleteCategoryMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.adminDeleteCategory(token!, id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.categories() });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.categories() });
    },
  });
}

export function useAdminSpecDefinitionsQuery(categoryId: string | undefined) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.specDefinitions(categoryId ?? ""),
    queryFn: () => api.adminSpecDefinitions(token!, categoryId!),
    enabled: !!token && !!categoryId,
    staleTime: 60_000,
  });
}

export function useAdminCreateSpecDefinitionMutation(categoryId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { code: string; name: string; unit?: string | null; is_filterable?: boolean }) =>
      api.adminCreateSpecDefinition(token!, categoryId, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.specDefinitions(categoryId) });
    },
  });
}

export function useAdminPatchSpecDefinitionMutation(categoryId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data: components["schemas"]["SpecDefinitionPatch"];
    }) => api.adminPatchSpecDefinition(token!, id, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.specDefinitions(categoryId) });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
    },
  });
}

export function useAdminDeleteSpecDefinitionMutation(categoryId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (specDefId: string) => api.adminDeleteSpecDefinition(token!, specDefId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.specDefinitions(categoryId) });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
    },
  });
}

export function useAdminProductsQuery(params: AdminProductParams = {}) {
  const { token } = useAuth();
  return useQuery({
    queryKey: [...queryKeys.admin.products(), params],
    queryFn: () => api.adminProducts(token!, params),
    enabled: !!token,
    staleTime: 30_000,
  });
}

export function useAdminCreateProductMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: {
      category_id: string;
      name: string;
      brand?: string | null;
      description?: string | null;
      image_url?: string | null;
      status?: "ACTIVE" | "INACTIVE";
    }) => api.adminCreateProduct(token!, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.products() });
    },
  });
}

export function useAdminPatchProductMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data: {
        category_id?: string | null;
        name?: string | null;
        brand?: string | null;
        description?: string | null;
        image_url?: string | null;
        status?: "ACTIVE" | "INACTIVE" | null;
        version?: number | null;
      };
    }) => api.adminPatchProduct(token!, id, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.products() });
    },
  });
}

export function useAdminDeleteProductMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, version }: { id: string; version?: number }) =>
      api.adminDeleteProduct(token!, id, version),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.products() });
    },
  });
}

export function useAdminCreateVariantMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      productId,
      data,
    }: {
      productId: string;
      data: {
        sku: string;
        variant_name: string;
        price_vnd: number;
        barcode?: string | null;
        low_stock_threshold?: number | null;
        status?: "ACTIVE" | "INACTIVE";
      };
    }) => api.adminCreateVariant(token!, productId, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.products() });
    },
  });
}

export function useAdminPatchVariantMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data: {
        sku?: string | null;
        barcode?: string | null;
        variant_name?: string | null;
        price_vnd?: number | null;
        low_stock_threshold?: number | null;
        status?: "ACTIVE" | "INACTIVE" | null;
        version?: number | null;
      };
    }) => api.adminPatchVariant(token!, id, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.products() });
    },
  });
}

export function useAdminDeleteVariantMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, version }: { id: string; version?: number }) =>
      api.adminDeleteVariant(token!, id, version),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.products() });
    },
  });
}

export function useAdminUpsertVariantSpecsMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      variantId,
      specs,
    }: {
      variantId: string;
      specs: { definition_id: string; value_text: string }[];
    }) => api.adminUpsertVariantSpecs(token!, variantId, specs),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
    },
  });
}

export function useAdminProductImagesQuery(productId: string | undefined) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.productImages(productId ?? ""),
    queryFn: () => api.adminProductImages(token!, productId!),
    enabled: !!token && !!productId,
    staleTime: 15_000,
  });
}

export function useAdminProductImageMutations(productId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: queryKeys.admin.productImages(productId) });
    void qc.invalidateQueries({ queryKey: queryKeys.admin.products() });
    void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
  };
  return {
    upload: useMutation({
      mutationFn: ({ file, alt, variantId }: { file: File; alt?: string; variantId?: string | null }) =>
        api.adminUploadProductImage(token!, productId, file, alt, variantId),
      onSuccess: invalidate,
    }),
    reorder: useMutation({
      mutationFn: (imageIds: string[]) =>
        api.adminReorderProductImages(token!, productId, imageIds),
      onSuccess: invalidate,
    }),
    patch: useMutation({
      mutationFn: ({
        imageId,
        data,
      }: {
        imageId: string;
        data: { alt?: string; variant_id?: string | null };
      }) => api.adminPatchProductImage(token!, productId, imageId, data),
      onSuccess: invalidate,
    }),
    remove: useMutation({
      mutationFn: (imageId: string) =>
        api.adminDeleteProductImage(token!, productId, imageId),
      onSuccess: invalidate,
    }),
  };
}

export function useAdminUsersQuery(params: AdminUserParams = {}) {
  const { token } = useAuth();
  return useQuery({
    queryKey: [...queryKeys.admin.users(), params],
    queryFn: () => api.adminUsers(token!, params),
    enabled: !!token,
    staleTime: 15_000,
  });
}

export function useAdminCreateUserMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: {
      full_name: string;
      email: string;
      password: string;
      role: "STAFF" | "CUSTOMER";
      phone?: string | null;
    }) => api.adminCreateUser(token!, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["admin", "users"] });
    },
  });
}

export function useAdminPatchUserMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data: components["schemas"]["AdminUserPatch"];
    }) => api.adminPatchUser(token!, id, data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["admin", "users"] });
    },
  });
}

export function useAdminAdjustmentsQuery(page = 1, pageSize = 20) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.adjustments(page, pageSize),
    queryFn: () => api.adminAdjustments(token!, page, pageSize),
    enabled: !!token,
    staleTime: 15_000,
    placeholderData: keepPreviousData,
  });
}

export function useAdminAllVariantsQuery() {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.allVariants(),
    queryFn: async () => {
      const pageSize = 200;
      const first = await api.staffProducts(token!, pageSize, 1);
      const products = [...first.items];
      for (let page = 2; (page - 1) * pageSize < first.total; page += 1) {
        const next = await api.staffProducts(token!, pageSize, page);
        products.push(...next.items);
      }
      const invMap = new Map<string, { on_hand_qty: number; held_qty: number; available_qty: number }>();
      try {
        const invFirst = await api.adminInventoryReport(token!, 1, pageSize);
        for (const item of invFirst.items) invMap.set(item.variant_id, item);
        for (let page = 2; (page - 1) * pageSize < invFirst.total; page += 1) {
          const invNext = await api.adminInventoryReport(token!, page, pageSize);
          for (const item of invNext.items) invMap.set(item.variant_id, item);
        }
      } catch {
        // Fallback to variant.available_qty if inventory report endpoint is unavailable
      }
      return products.flatMap((p) =>
        p.variants.map((v) => {
          const inv = invMap.get(v.id);
          const stock_qty = inv?.on_hand_qty ?? v.available_qty ?? 0;
          const held_qty = inv?.held_qty ?? 0;
          const available_qty = inv?.available_qty ?? v.available_qty ?? 0;
          return {
            id: v.id,
            product_name: p.name,
            variant_name: v.variant_name,
            sku: v.sku,
            stock_qty,
            held_qty,
            available_qty,
            label: `${p.name} — ${v.variant_name} (${v.sku})`,
          };
        }),
      );
    },
    enabled: !!token,
    staleTime: 60_000,
  });
}

export function useAdminReconcileInventoryMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.adminReconcileInventory(token!),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
    },
  });
}

export function useAdminAdjustStockMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      variant_id,
      quantity_delta,
      reason,
    }: {
      variant_id: string;
      quantity_delta: number;
      reason: string;
    }) => api.adminAdjustStock(token!, variant_id, quantity_delta, reason),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
    },
  });
}

export function useAdminRevenueQuery(from?: string, to?: string, source?: string) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.revenue(from, to, source),
    queryFn: () => api.adminRevenue(token!, from, to, source),
    enabled: !!token,
    staleTime: 30_000,
  });
}

export function useAdminTopProductsQuery(params: {
  from?: string;
  to?: string;
  source?: string;
  sort_by?: "qty" | "revenue";
  limit?: number;
}) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.topProducts(params),
    queryFn: () => api.adminTopProducts(token!, params),
    enabled: !!token,
    staleTime: 30_000,
  });
}

export function useAdminInventoryReportQuery(
  page = 1,
  pageSize = 20,
  sortBy?: "on_hand_qty" | "held_qty" | "available_qty",
  sortDir: "asc" | "desc" = "desc",
) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.inventoryReport(page, pageSize, sortBy, sortBy ? sortDir : undefined),
    queryFn: () =>
      api.adminInventoryReport(token!, page, pageSize, sortBy, sortBy ? sortDir : undefined),
    enabled: !!token,
    staleTime: 20_000,
    placeholderData: keepPreviousData,
  });
}

export function useAdminErrorLogsQuery(params: {
  level?: string;
  error_code?: string;
  page?: string;
  page_size?: string;
}) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.errorLogs(params),
    queryFn: () => api.adminErrorLogs(token!, params),
    enabled: !!token,
    staleTime: 15_000,
    placeholderData: keepPreviousData,
  });
}

export function useAdminPaymentReviewsQuery(page = 1, pageSize = 20) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.paymentReviews(page, pageSize),
    queryFn: () => api.adminPaymentReviews(token!, page, pageSize),
    enabled: !!token,
    staleTime: 15_000,
    placeholderData: keepPreviousData,
  });
}

export function useAdminResolvePaymentReviewMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      paymentId,
      action,
      note,
    }: {
      paymentId: string;
      action: ReviewResolutionAction;
      note: string;
    }) => api.adminResolvePaymentReview(token!, paymentId, action, note),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["admin", "paymentReviews"] });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
    },
  });
}

export function useAdminAuditEventsQuery(params: {
  entity_type?: string;
  entity_id?: string;
  actor_user_id?: string;
  action?: string;
  from_date?: string;
  to_date?: string;
  page?: string;
  page_size?: string;
}) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.admin.auditEvents(params),
    queryFn: () => api.adminAuditEvents(token!, params),
    enabled: !!token,
    staleTime: 15_000,
    placeholderData: keepPreviousData,
  });
}

export function useAdminRolesQuery() {
  const { token } = useAuth();
  return useQuery({
    queryKey: ["admin", "roles"],
    queryFn: () => api.adminRoles(token!),
    enabled: !!token,
  });
}

export function useShippingRulesQuery(page: number) {
  const { token } = useAuth();
  return useQuery({
    queryKey: ["admin", "shipping-rules", page],
    queryFn: () => api.adminShippingRules(token!, page),
    enabled: !!token,
  });
}

export function useShippingRuleMutations() {
  const { token } = useAuth();
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: ["admin", "shipping-rules"] });
  type Schema = components["schemas"];
  return {
    save: useMutation({
      mutationFn: ({ input, rule }: { input: Schema["ShippingRuleInput"]; rule?: Schema["ShippingRuleOut"] }) =>
        api.saveShippingRule(token!, input, rule),
      onSettled: refresh,
    }),
    remove: useMutation({
      mutationFn: (rule: Schema["ShippingRuleOut"]) => api.deleteShippingRule(token!, rule),
      onSettled: refresh,
    }),
  };
}
