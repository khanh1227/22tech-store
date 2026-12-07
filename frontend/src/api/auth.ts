import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import type { components } from "../lib/api-schema";
import { useAuth } from "../lib/auth";
import { queryKeys } from "./keys";

export function useMeQuery() {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.auth.me(),
    queryFn: () => api.me(token!),
    enabled: !!token,
    staleTime: 60_000,
  });
}

export function useAddressesQuery() {
  const { token } = useAuth();
  return useQuery({
    queryKey: queryKeys.auth.addresses(),
    queryFn: () => api.addresses(token!),
    enabled: !!token,
    staleTime: 60_000,
  });
}

export function usePatchMeMutation() {
  const { token, refreshUser } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { full_name?: string; phone?: string }) => api.patchMe(token!, data),
    onSuccess: async () => {
      await refreshUser();
      await qc.invalidateQueries({ queryKey: queryKeys.auth.me() });
    },
  });
}

export function useCreateAddressMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: {
      recipient_name: string;
      phone: string;
      full_address: string;
      is_default: boolean;
    }) => api.createAddress(token!, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.auth.addresses() }),
  });
}

export function useDeleteAddressMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.deleteAddress(token!, id),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.auth.addresses() }),
  });
}

export function useUpdateAddressMutation() {
  const { token } = useAuth();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: components["schemas"]["AddressPatch"] }) =>
      api.updateAddress(token!, id, data),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: queryKeys.auth.addresses() }),
        qc.invalidateQueries({ queryKey: queryKeys.cart.all }),
      ]);
    },
  });
}

export function useRequestVerifyEmailMutation() {
  const { token } = useAuth();
  return useMutation({
    mutationFn: () => api.requestVerifyEmail(token!),
  });
}

export function useConfirmVerifyEmailMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (verificationToken: string) => api.confirmVerifyEmail(verificationToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.auth.me() }),
  });
}

export function useForgotPasswordMutation() {
  return useMutation({
    mutationFn: (email: string) => api.forgotPassword(email),
  });
}

export function useResetPasswordMutation() {
  return useMutation({
    mutationFn: ({ token, new_password }: { token: string; new_password: string }) =>
      api.resetPassword(token, new_password),
  });
}

export function useChangePasswordMutation() {
  const { token } = useAuth();
  return useMutation({
    mutationFn: ({
      current_password,
      new_password,
    }: {
      current_password: string;
      new_password: string;
    }) => api.changePassword(token!, current_password, new_password),
  });
}
