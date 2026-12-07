import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import type { components } from "../lib/api-schema";
import { useAuth } from "../lib/auth";
import { queryKeys } from "./keys";

export function useOrderPaymentQuery(orderId: string, enabled: boolean) {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.payments.overview(orderId),
    queryFn: () => api.orderPayment(token!, orderId),
    enabled: !!token && !!orderId && enabled,
    staleTime: 10_000,
    refetchInterval: 5_000,
  });
}

export function useStartSandboxAttemptMutation(orderId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.sandboxAttempt(token!, orderId),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.payments.overview(orderId) });
      void qc.invalidateQueries({ queryKey: queryKeys.orders.detail(orderId) });
    },
  });
}

export function useSimulatedPaymentMutation(orderId: string, attemptId: string) {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (outcome: components["schemas"]["SimulatedPaymentResult"]["outcome"]) =>
      api.submitSimulatedPayment(token!, orderId, attemptId, outcome),
    onSettled: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: queryKeys.payments.overview(orderId) }),
        qc.invalidateQueries({ queryKey: queryKeys.orders.detail(orderId) }),
        qc.invalidateQueries({ queryKey: queryKeys.orders.all }),
      ]);
    },
  });
}
