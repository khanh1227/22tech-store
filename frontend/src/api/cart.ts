import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Cart } from "../lib/types";
import { queryKeys } from "./keys";

export function useCartQuery() {
  const { token, user } = useAuth();
  return useQuery({
    queryKey: queryKeys.cart.detail(),
    queryFn: () => api.cart(token!),
    enabled: !!token && user?.role === "CUSTOMER",
    staleTime: 15_000,
  });
}

type CartMutationCtx = { previousCart: Cart | undefined };

export function useAddCartItemMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation<
    Cart,
    Error,
    { variant_id: string; quantity: number; unit_price_vnd?: number; variant_name?: string; sku?: string },
    CartMutationCtx
  >({
    mutationFn: ({ variant_id, quantity }) => api.addCartItem(token!, variant_id, quantity),
    onMutate: async (vars) => {
      await qc.cancelQueries({ queryKey: queryKeys.cart.all });
      const previousCart = qc.getQueryData<Cart>(queryKeys.cart.detail());
      const cur: Cart = previousCart ?? { items: [], total_amount_vnd: 0 };
      const existing = cur.items.find((i) => i.variant_id === vars.variant_id);
      const unitPrice = existing?.unit_price_vnd ?? vars.unit_price_vnd ?? 0;
      const nextItems = existing
        ? cur.items.map((i) =>
            i.variant_id === vars.variant_id
              ? {
                  ...i,
                  quantity: i.quantity + vars.quantity,
                  line_total_vnd: (i.quantity + vars.quantity) * i.unit_price_vnd,
                }
              : i,
          )
        : [
            ...cur.items,
            {
              id: `optimistic-${vars.variant_id}`,
              variant_id: vars.variant_id,
              quantity: vars.quantity,
              unit_price_vnd: unitPrice,
              line_total_vnd: unitPrice * vars.quantity,
              variant_name: vars.variant_name ?? null,
              sku: vars.sku ?? null,
              available_qty: null,
            },
          ];
      const nextTotal = nextItems.reduce((sum, it) => sum + it.line_total_vnd, 0);
      qc.setQueryData<Cart>(queryKeys.cart.detail(), {
        items: nextItems,
        total_amount_vnd: nextTotal,
      });
      return { previousCart };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previousCart !== undefined) {
        qc.setQueryData<Cart>(queryKeys.cart.detail(), ctx.previousCart);
      } else {
        qc.removeQueries({ queryKey: queryKeys.cart.detail() });
      }
    },
    onSuccess: (data) => {
      qc.setQueryData<Cart>(queryKeys.cart.detail(), data);
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.cart.all });
    },
  });
}

export function useUpdateCartItemMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation<Cart, Error, { item_id: string; quantity: number }, CartMutationCtx>({
    mutationFn: ({ item_id, quantity }) => api.updateCartItem(token!, item_id, quantity),
    onMutate: async ({ item_id, quantity }) => {
      await qc.cancelQueries({ queryKey: queryKeys.cart.all });
      const previousCart = qc.getQueryData<Cart>(queryKeys.cart.detail());
      if (previousCart) {
        const nextItems = previousCart.items.map((it) =>
          it.id === item_id
            ? {
                ...it,
                quantity,
                line_total_vnd: it.unit_price_vnd * quantity,
              }
            : it,
        );
        qc.setQueryData<Cart>(queryKeys.cart.detail(), {
          items: nextItems,
          total_amount_vnd: nextItems.reduce((s, it) => s + it.line_total_vnd, 0),
        });
      }
      return { previousCart };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previousCart !== undefined) {
        qc.setQueryData<Cart>(queryKeys.cart.detail(), ctx.previousCart);
      }
    },
    onSuccess: (data) => {
      qc.setQueryData<Cart>(queryKeys.cart.detail(), data);
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.cart.all });
    },
  });
}

export function useRemoveCartItemMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation<void, Error, string, CartMutationCtx>({
    mutationFn: (item_id) => api.removeCartItem(token!, item_id),
    onMutate: async (item_id) => {
      await qc.cancelQueries({ queryKey: queryKeys.cart.all });
      const previousCart = qc.getQueryData<Cart>(queryKeys.cart.detail());
      if (previousCart) {
        const nextItems = previousCart.items.filter((it) => it.id !== item_id);
        qc.setQueryData<Cart>(queryKeys.cart.detail(), {
          items: nextItems,
          total_amount_vnd: nextItems.reduce((s, it) => s + it.line_total_vnd, 0),
        });
      }
      return { previousCart };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previousCart !== undefined) {
        qc.setQueryData<Cart>(queryKeys.cart.detail(), ctx.previousCart);
      }
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.cart.all });
    },
  });
}

export function useShippingQuoteQuery(addressId: string, enabled: boolean, cartItemIds?: string[]) {
  const { token, user } = useAuth();
  const idsKey = cartItemIds ? [...cartItemIds].sort().join(",") : "all";
  return useQuery({
    queryKey: [...queryKeys.cart.all, "shipping-quote", user?.id, addressId, idsKey],
    queryFn: ({ signal }) =>
      api.shippingQuote(token!, addressId, AbortSignal.any([signal, AbortSignal.timeout(10_000)]), cartItemIds),
    enabled: !!token && enabled && !!addressId && (cartItemIds === undefined || cartItemIds.length > 0),
    retry: false,
  });
}
