import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { queryKeys } from "./keys";

export function useCategoriesQuery() {
  return useQuery({
    queryKey: queryKeys.catalog.categories(),
    queryFn: () => api.categories(),
    staleTime: 5 * 60_000,
  });
}

export function useCatalogFacetsQuery(categoryId?: string) {
  return useQuery({
    queryKey: queryKeys.catalog.facets(categoryId),
    queryFn: () => api.catalogFacets(categoryId),
    staleTime: 2 * 60_000,
  });
}

export function useProductsQuery(
  params: Record<string, string | string[] | undefined>,
  enabled = true,
) {
  return useQuery({
    queryKey: queryKeys.catalog.products(params),
    queryFn: () => api.products(params),
    enabled,
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  });
}

export function useProductSuggestionsQuery(search: string) {
  const trimmed = search.trim();
  return useQuery({
    queryKey: queryKeys.catalog.suggestions(trimmed),
    queryFn: () => api.products({ search: trimmed, page_size: "6" }),
    enabled: trimmed.length > 0,
    staleTime: 30_000,
  });
}

export function useProductQuery(id: string) {
  return useQuery({
    queryKey: queryKeys.catalog.product(id),
    queryFn: () => api.product(id),
    enabled: !!id,
    staleTime: 60_000,
  });
}
