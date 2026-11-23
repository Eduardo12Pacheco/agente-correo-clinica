import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import ts from "typescript";
import { describe, expect, it } from "vitest";

import { es } from "@/i18n/es-EC";
import { interpolate, t } from "@/i18n/useT";

const SRC = join(process.cwd(), "src");

function sourceFiles(directory: string): string[] {
  const result: string[] = [];
  for (const entry of readdirSync(directory)) {
    const path = join(directory, entry);
    if (statSync(path).isDirectory()) {
      result.push(...sourceFiles(path));
    } else if (path.endsWith(".tsx") && !path.endsWith(".test.tsx")) {
      result.push(path);
    }
  }
  return result;
}

function literalTextNodes(path: string): string[] {
  const source = readFileSync(path, "utf8");
  const file = ts.createSourceFile(path, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const violations: string[] = [];
  function visit(node: ts.Node): void {
    if (node.kind === ts.SyntaxKind.JsxText) {
      const text = node.getText(file).trim();
      if (/\p{L}/u.test(text)) {
        violations.push(text.slice(0, 60));
      }
    }
    ts.forEachChild(node, visit);
  }
  visit(file);
  return violations;
}

describe("i18n", () => {
  it("looks up Spanish strings by typed key", () => {
    expect(t("login.title")).toBe("Ingresar a la consola");
    expect(es.nav.bandeja).toBe("Bandeja");
  });

  it("interpolates named parameters", () => {
    expect(interpolate("{h} h {m} min", { h: 2, m: 5 })).toBe("2 h 5 min");
    expect(t("shell.modelOk", { model: "qwen2.5:7b-instruct" })).toBe(
      "Ollama · qwen2.5:7b-instruct",
    );
  });

  it("leaves unknown placeholders untouched", () => {
    expect(interpolate("Hola {nombre}", { otro: 1 })).toBe("Hola {nombre}");
  });

  it("keeps every component and feature text inside the locale file", () => {
    const offenders: Array<{ file: string; text: string }> = [];
    for (const directory of ["components", "features"]) {
      for (const file of sourceFiles(join(SRC, directory))) {
        for (const text of literalTextNodes(file)) {
          offenders.push({ file, text });
        }
      }
    }
    expect(offenders).toEqual([]);
  });
});
