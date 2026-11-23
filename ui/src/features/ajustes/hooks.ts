import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchJson } from "@/api/client";
import { queryKeys } from "@/api/queries";
import type {
  AccountTest,
  MailAccount,
  MailAccountList,
  MailAccountUpdate,
  Policy,
  RuntimeSettings,
  RuntimeSettingsUpdate,
} from "@/api/types";

export function useSettings() {
  return useQuery<RuntimeSettings>({
    queryKey: queryKeys.settings,
    queryFn: () => fetchJson<RuntimeSettings>("/settings"),
  });
}

export function useUpdateSettings() {
  const queryClient = useQueryClient();
  return useMutation<RuntimeSettings, Error, RuntimeSettingsUpdate>({
    mutationFn: (input) =>
      fetchJson<RuntimeSettings>("/settings", { method: "PUT", body: input }),
    onSuccess: (data) => {
      queryClient.setQueryData(queryKeys.settings, data);
      void queryClient.invalidateQueries({ queryKey: ["status"] });
    },
  });
}

export function useAccounts(enabled: boolean) {
  return useQuery<MailAccountList>({
    queryKey: queryKeys.accounts,
    queryFn: () => fetchJson<MailAccountList>("/mail/accounts"),
    enabled,
  });
}

export function useUpdateAccount() {
  const queryClient = useQueryClient();
  return useMutation<MailAccount, Error, { id: string; changes: MailAccountUpdate }>({
    mutationFn: ({ id, changes }) =>
      fetchJson<MailAccount>(`/mail/accounts/${id}`, {
        method: "PUT",
        body: changes,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.accounts }),
  });
}

export function useTestAccount() {
  return useMutation<AccountTest, Error, string>({
    mutationFn: (id) =>
      fetchJson<AccountTest>(`/mail/accounts/${id}/test`, { method: "POST", body: {} }),
  });
}

export function useSetAccountSecret() {
  return useMutation<void, Error, { id: string; secret: string }>({
    mutationFn: ({ id, secret }) =>
      fetchJson<void>(`/mail/accounts/${id}/secret`, {
        method: "PUT",
        body: { secret },
      }),
  });
}

export function usePolicy() {
  return useQuery<Policy>({
    queryKey: queryKeys.policy,
    queryFn: () => fetchJson<Policy>("/policy"),
  });
}

export function useErasePatient() {
  const queryClient = useQueryClient();
  return useMutation<Record<string, unknown>, Error, string>({
    mutationFn: (patientId) =>
      fetchJson<Record<string, unknown>>(`/privacy/erase/${patientId}`, {
        method: "POST",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["patients"] });
    },
  });
}
