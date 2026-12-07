import type { components } from "../lib/api-schema";
import { hasPermission } from "../lib/permissions";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { queryKeys } from "./keys";

export function useStaffOrdersQuery(params: Record<string, string | undefined> = {}) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.staff.orders(params),
    queryFn: () => api.staffOrders(token!, params),
    enabled: !!token,
    staleTime: 15_000,
  });
}

export function useStaffOrderQuery(id: string) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.staff.order(id),
    queryFn: () => api.staffOrder(token!, id),
    enabled: !!token && !!id,
    staleTime: 10_000,
  });
}

export function useStaffInventoryQuery(page = 1, pageSize = 20) {
  const { token, user } = useAuth();
  return useQuery({
    queryKey: queryKeys.staff.inventory(page, pageSize),
    queryFn: () => api.staffInventory(token!, page, pageSize),
    enabled: !!token && hasPermission(user, "inventory.view"),
    staleTime: 15_000,
  });
}

export function useStaffLowStockQuery(page = 1, pageSize = 20) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.staff.lowStock(page, pageSize),
    queryFn: () => api.staffLowStock(token!, page, pageSize),
    enabled: !!token,
    staleTime: 15_000,
  });
}

export function useStaffStockMovementsQuery(variantId?: string, page = 1) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.staff.stockMovements(variantId, page),
    queryFn: () => api.staffStockMovements(token!, variantId, page),
    enabled: !!token,
    staleTime: 15_000,
  });
}

export function useStaffProductsQuery() {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.staff.products(),
    queryFn: () => api.staffProducts(token!),
    enabled: !!token,
    staleTime: 60_000,
  });
}

export function useStaffReceiptsQuery(page = 1) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.staff.receipts(page),
    queryFn: () => api.staffReceipts(token!, page),
    enabled: !!token,
    staleTime: 15_000,
  });
}

export function useStaffReceiptQuery(id: string) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.staff.receipt(id),
    queryFn: () => api.staffReceipt(token!, id),
    enabled: !!token && !!id,
    staleTime: 10_000,
  });
}

export function useStaffOrderActions(orderId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
    void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
    void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
  };
  return {
    dispatch: useMutation({
      mutationFn: (payload: components["schemas"]["DispatchRequest"]) => api.staffDispatch(token!, orderId, payload),
      onSuccess: (updated) => {
        qc.setQueryData(queryKeys.staff.order(orderId), updated);
        invalidate();
      },
    }),
    markReady: useMutation({
      mutationFn: () => api.staffMarkReady(token!, orderId),
      onSuccess: (updated) => {
        qc.setQueryData(queryKeys.staff.order(orderId), updated);
        invalidate();
      },
    }),
    complete: useMutation({
      mutationFn: (payment_collected?: boolean) =>
        api.staffComplete(token!, orderId, payment_collected),
      onSuccess: (updated) => {
        qc.setQueryData(queryKeys.staff.order(orderId), updated);
        invalidate();
      },
    }),
    cancelOverdue: useMutation({
      mutationFn: () => api.staffCancelOverdue(token!, orderId),
      onSuccess: (updated) => {
        qc.setQueryData(queryKeys.staff.order(orderId), updated);
        invalidate();
      },
    }),
  };
}

export function useStaffCounterSaleMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      items,
      idempotencyKey,
    }: {
      items: { variant_id: string; quantity: number }[];
      idempotencyKey: string;
    }) => api.staffCounter(token!, items, idempotencyKey),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
    },
  });
}

export function useStaffCreateReceiptMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (items: { variant_id: string; quantity: number }[]) =>
      api.staffCreateReceipt(token!, items),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
    },
  });
}

export function useStaffConfirmReceiptMutation(receiptId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.staffConfirmReceipt(token!, receiptId),
    onSuccess: (updated) => {
      qc.setQueryData(queryKeys.staff.receipt(receiptId), updated);
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.admin.all });
    },
  });
}

export function useStaffReplaceReceiptMutation(receiptId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (items: { variant_id: string; quantity: number }[]) =>
      api.staffReplaceReceipt(token!, receiptId, items),
    onSuccess: (updated) => {
      qc.setQueryData(queryKeys.staff.receipt(receiptId), updated);
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
    },
  });
}

export function useStaffDeleteReceiptMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (receiptId: string) => api.staffDeleteReceipt(token!, receiptId),
    onSuccess: (_data, receiptId) => {
      qc.removeQueries({ queryKey: queryKeys.staff.receipt(receiptId) });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
    },
  });
}
