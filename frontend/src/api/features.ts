import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

export function useFeatures() {
  return useQuery({
    queryKey: ["features"],
    queryFn: api.features,
    staleTime: 5 * 60 * 1000,
  });
}
