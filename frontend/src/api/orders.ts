import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { queryKeys } from "./keys";

export function useMyOrdersQuery(page = 1) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.orders.list(page),
    queryFn: () => api.myOrders(token!, page),
    enabled: !!token,
    staleTime: 15_000,
  });
}

export function useOrderQuery(id: string) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.orders.detail(id),
    queryFn: () => api.order(token!, id),
    enabled: !!token && !!id,
    staleTime: 10_000,
    refetchInterval: (query) => query.state.data?.status === "PENDING_PAYMENT" ? 5_000 : false,
  });
}

export function useCheckoutMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      payload,
      idempotencyKey,
    }: {
      payload: {
        fulfillment: "DELIVERY" | "PICKUP";
        payment_method: "SANDBOX" | "COD" | "STORE";
        address_id?: string;
        cart_item_ids?: string[];
      };
      idempotencyKey: string;
    }) => api.checkout(token!, payload, idempotencyKey),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.cart.all });
      void qc.invalidateQueries({ queryKey: queryKeys.orders.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
    },
  });
}

export function useCancelOrderMutation(orderId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (reason?: string) => api.cancelOrder(token!, orderId, reason),
    onSuccess: (updated) => {
      qc.setQueryData(queryKeys.orders.detail(orderId), updated);
      void qc.invalidateQueries({ queryKey: queryKeys.orders.all });
      void qc.invalidateQueries({ queryKey: queryKeys.catalog.all });
      void qc.invalidateQueries({ queryKey: queryKeys.staff.all });
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.orders.detail(orderId) });
      void qc.invalidateQueries({ queryKey: queryKeys.payments.overview(orderId) });
    },
  });
}
