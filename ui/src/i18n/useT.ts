import { useCallback } from "react";

import { es } from "@/i18n/es-EC";

type Leaves<T> = {
  [K in keyof T & string]: T[K] extends string ? K : `${K}.${Leaves<T[K]>}`;
}[keyof T & string];

export type TranslationKey = Leaves<typeof es>;
export type TranslationParams = Record<string, string | number>;

function lookup(key: string): string {
  const parts = key.split(".");
  let node: unknown = es;
  for (const part of parts) {
    if (typeof node !== "object" || node === null || !(part in node)) {
      return key;
    }
    node = (node as Record<string, unknown>)[part];
  }
  return typeof node === "string" ? node : key;
}

export function interpolate(template: string, params?: TranslationParams): string {
  if (!params) {
    return template;
  }
  return template.replace(/\{(\w+)\}/g, (match, name: string) => {
    const value = params[name];
    return value === undefined ? match : String(value);
  });
}

export function t(key: TranslationKey, params?: TranslationParams): string {
  return interpolate(lookup(key), params);
}

export function useT(): (key: TranslationKey, params?: TranslationParams) => string {
  return useCallback((key: TranslationKey, params?: TranslationParams) => t(key, params), []);
}
