// Global cart context backed by TanStack Query (`useCartQuery`).
// Header cart badge + total automatically reflect optimistic updates and rollbacks.
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useCartQuery } from "../api/cart";
import { queryKeys } from "../api/keys";
import { api } from "./api";
import { useAuth } from "./auth";

import { productPath } from "../components/storefront/Seo";

export interface CartItemMeta {
  img: string | null;
  productName: string;
  productPath: string;
}

interface StoredSelection {
  ids: string[];
  explicit: boolean;
}

const SELECTION_KEY_PREFIX = "22tech_cart_selected_";

function readStoredSelection(userId?: string): StoredSelection {
  if (!userId || typeof window === "undefined") {
    return { ids: [], explicit: false };
  }
  try {
    const raw = window.localStorage.getItem(`${SELECTION_KEY_PREFIX}${userId}`);
    if (!raw) return { ids: [], explicit: false };
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      return { ids: parsed.filter((x): x is string => typeof x === "string"), explicit: true };
    }
    if (parsed && Array.isArray(parsed.ids)) {
      return { ids: parsed.ids.filter((x: unknown): x is string => typeof x === "string"), explicit: true };
    }
  } catch {
    /* ignore */
  }
  return { ids: [], explicit: false };
}

function writeStoredSelection(userId: string | undefined, ids: string[]) {
  if (!userId || typeof window === "undefined") return;
  try {
    window.localStorage.setItem(`${SELECTION_KEY_PREFIX}${userId}`, JSON.stringify(ids));
  } catch {
    /* ignore */
  }
}

interface CartContextValue {
  count: number;
  totalVnd: number;
  loading: boolean;
  refresh: () => Promise<void>;
  imgMap: Record<string, string | null>;
  metaMap: Record<string, CartItemMeta>;
  ensureImages: (variantIds: string[]) => Promise<void>;
  selectedIds: string[];
  hasExplicitSelection: boolean;
  toggleItemSelection: (itemId: string) => void;
  setAllSelected: (selected: boolean) => void;
  clearSelection: () => void;
  removeIdsFromSelection: (itemIds: string[]) => void;
  markSelectionTouched: () => void;
}

const CartCtx = createContext<CartContextValue | null>(null);

export function CartProvider({ children }: { children: ReactNode }) {
  const { token, user, loading: authLoading } = useAuth();
  const canLoadCart = !!token && user?.role === "CUSTOMER";
  const qc = useQueryClient();
  const { data: cart, isLoading } = useCartQuery();
  const [imgMap, setImgMap] = useState<Record<string, string | null>>({});
  const [metaMap, setMetaMap] = useState<Record<string, CartItemMeta>>({});
  const [selectionByUser, setSelectionByUser] = useState<Record<string, StoredSelection>>({});

  const userKey = user?.id ?? "__guest__";
  const currentSelection: StoredSelection = canLoadCart
    ? (selectionByUser[userKey] ?? readStoredSelection(user?.id))
    : { ids: [], explicit: false };

  const selectedIds = useMemo(() => {
    if (!canLoadCart) return [];
    const items = cart?.items;
    if (!items) return currentSelection.ids;
    const valid = new Set(items.map((it) => it.id));
    return currentSelection.ids.filter((id) => valid.has(id));
  }, [canLoadCart, cart, currentSelection.ids]);

  const commitSelection = useCallback(
    (nextIds: string[]) => {
      const uid = user?.id;
      if (!canLoadCart || !uid) return;
      const deduped = Array.from(new Set(nextIds));
      writeStoredSelection(uid, deduped);
      setSelectionByUser((prev) => ({
        ...prev,
        [uid]: { ids: deduped, explicit: true },
      }));
    },
    [canLoadCart, user],
  );

  const toggleItemSelection = useCallback(
    (itemId: string) => {
      const exists = selectedIds.includes(itemId);
      const next = exists ? selectedIds.filter((id) => id !== itemId) : [...selectedIds, itemId];
      commitSelection(next);
    },
    [commitSelection, selectedIds],
  );

  const setAllSelected = useCallback(
    (selected: boolean) => {
      const allIds = selected ? (cart?.items ?? []).map((it) => it.id) : [];
      commitSelection(allIds);
    },
    [cart?.items, commitSelection],
  );

  const clearSelection = useCallback(() => {
    commitSelection([]);
  }, [commitSelection]);

  const removeIdsFromSelection = useCallback(
    (itemIds: string[]) => {
      if (!itemIds.length) return;
      const drop = new Set(itemIds);
      commitSelection(selectedIds.filter((id) => !drop.has(id)));
    },
    [commitSelection, selectedIds],
  );

  const markSelectionTouched = useCallback(() => {
    if (!currentSelection.explicit) {
      commitSelection(selectedIds);
    }
  }, [commitSelection, currentSelection.explicit, selectedIds]);

  const refresh = useCallback(async () => {
    if (!canLoadCart) return;
    await qc.invalidateQueries({ queryKey: queryKeys.cart.all });
  }, [qc, canLoadCart]);

  const ensureImages = useCallback(
    async (variantIds: string[]) => {
      const needed = variantIds.filter((id) => !(id in imgMap));
      if (needed.length === 0) return;
      try {
        const products = await qc.fetchQuery({
          queryKey: queryKeys.catalog.products({ page_size: "100" }),
          queryFn: () => api.products({ page_size: "100" }),
          staleTime: 60_000,
        });
        setImgMap((prev) => {
          const next = { ...prev };
          products.items.forEach((p) => {
            const imgUrl = p.images?.[0]?.url_320 ?? p.image_url;
            p.variants.forEach((v) => {
              next[v.id] = imgUrl;
            });
          });
          return next;
        });
        setMetaMap((prev) => {
          const next = { ...prev };
          products.items.forEach((p) => {
            const imgUrl = p.images?.[0]?.url_320 ?? p.image_url;
            const path = productPath(p);
            p.variants.forEach((v) => {
              next[v.id] = { img: imgUrl, productName: p.name, productPath: path };
            });
          });
          return next;
        });
      } catch {
        /* ignore */
      }
    },
    [imgMap, qc],
  );

  const count = canLoadCart ? (cart?.items?.length ?? 0) : 0;
  const totalVnd = canLoadCart ? (cart?.total_amount_vnd ?? 0) : 0;

  const value = useMemo<CartContextValue>(
    () => ({
      count,
      totalVnd,
      loading: authLoading || (canLoadCart && isLoading),
      refresh,
      imgMap,
      metaMap,
      ensureImages,
      selectedIds,
      hasExplicitSelection: currentSelection.explicit,
      toggleItemSelection,
      setAllSelected,
      clearSelection,
      removeIdsFromSelection,
      markSelectionTouched,
    }),
    [
      count,
      totalVnd,
      authLoading,
      canLoadCart,
      isLoading,
      refresh,
      imgMap,
      metaMap,
      ensureImages,
      selectedIds,
      currentSelection.explicit,
      toggleItemSelection,
      setAllSelected,
      clearSelection,
      removeIdsFromSelection,
      markSelectionTouched,
    ],
  );

  return <CartCtx.Provider value={value}>{children}</CartCtx.Provider>;
}

export function useCart() {
  const ctx = useContext(CartCtx);
  if (!ctx) throw new Error("useCart outside CartProvider");
  return ctx;
}
