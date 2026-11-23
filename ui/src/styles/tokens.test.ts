import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { pairs } from "@/styles/pairs";

const SRC = join(process.cwd(), "src");
const TOKENS = readFileSync(join(process.cwd(), "src/styles/tokens.css"), "utf8");

function declarations(block: string): Map<string, string> {
  const result = new Map<string, string>();
  const pattern = /(--[\w-]+)\s*:\s*([^;]+);/g;
  for (const match of block.matchAll(pattern)) {
    const name = match[1];
    const value = match[2];
    if (name && value) {
      result.set(name, value.trim());
    }
  }
  return result;
}

function block(selector: string, source = TOKENS): string {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = new RegExp(`${escaped}\\s*\\{([^}]*)\\}`, "s").exec(source);
  if (!match?.[1]) {
    throw new Error(`Missing CSS block ${selector}`);
  }
  return match[1];
}

function hexToRgb(hex: string): [number, number, number] {
  const value = hex.replace("#", "");
  return [
    Number.parseInt(value.slice(0, 2), 16),
    Number.parseInt(value.slice(2, 4), 16),
    Number.parseInt(value.slice(4, 6), 16),
  ];
}

function rgbToHex(rgb: [number, number, number]): string {
  return `#${rgb.map((channel) => Math.round(channel).toString(16).padStart(2, "0")).join("")}`;
}

function mix(a: string, b: string, weight: number): string {
  const left = hexToRgb(a);
  const right = hexToRgb(b);
  return rgbToHex([
    left[0] * weight + right[0] * (1 - weight),
    left[1] * weight + right[1] * (1 - weight),
    left[2] * weight + right[2] * (1 - weight),
  ]);
}

function resolve(name: string, variables: Map<string, string>, seen: Set<string> = new Set()): string {
  if (seen.has(name)) {
    throw new Error(`Circular token ${name}`);
  }
  seen.add(name);
  const raw = variables.get(name);
  if (!raw) {
    throw new Error(`Unknown token ${name}`);
  }
  if (raw.startsWith("#")) {
    return raw;
  }
  const direct = /^var\((--[\w-]+)\)$/.exec(raw);
  if (direct?.[1]) {
    return resolve(direct[1], variables, seen);
  }
  const formula = /^color-mix\(\s*in srgb,\s*var\((--[\w-]+)\)\s+(\d+)%,\s*var\((--[\w-]+)\)\s*\)$/.exec(
    raw,
  );
  if (formula?.[1] && formula[2] && formula[3]) {
    const first = resolve(formula[1], variables, seen);
    const second = resolve(formula[3], variables, seen);
    return mix(first, second, Number(formula[2]) / 100);
  }
  throw new Error(`Unsupported token value ${name}: ${raw}`);
}

function luminance(hex: string): number {
  const [r, g, b] = hexToRgb(hex).map((channel) => {
    const value = channel / 255;
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const first = luminance(a);
  const second = luminance(b);
  const high = Math.max(first, second);
  const low = Math.min(first, second);
  return (high + 0.05) / (low + 0.05);
}

function sourceFiles(directory: string): string[] {
  const result: string[] = [];
  for (const entry of readdirSync(directory)) {
    const path = join(directory, entry);
    if (statSync(path).isDirectory()) {
      result.push(...sourceFiles(path));
    } else if (!path.endsWith("tokens.css") && !path.endsWith(".test.ts") && !path.endsWith(".test.tsx")) {
      result.push(path);
    }
  }
  return result;
}

describe("design tokens", () => {
  const root = declarations(block(":root"));
  const dark = new Map(root);
  for (const [name, value] of declarations(block('[data-theme="dark"]'))) {
    dark.set(name, value);
  }

  for (const theme of [
    { name: "light", variables: root },
    { name: "dark", variables: dark },
  ]) {
    describe(theme.name, () => {
      for (const pair of pairs) {
        it(`${pair.label} meets WCAG AA (>= ${pair.min})`, () => {
          const fg = resolve(pair.fg, theme.variables);
          const bg = resolve(pair.bg, theme.variables);
          expect(contrast(fg, bg)).toBeGreaterThanOrEqual(pair.min);
        });
      }
    });
  }

  it("uses no raw colours outside tokens.css", () => {
    const pattern = /#[0-9a-fA-F]{3,8}\b|\brgba?\(/;
    const offenders: string[] = [];
    for (const file of sourceFiles(SRC)) {
      if (file.endsWith("pairs.ts")) {
        continue;
      }
      const source = readFileSync(file, "utf8");
      if (pattern.test(source)) {
        offenders.push(file);
      }
    }
    expect(offenders).toEqual([]);
  });
});
