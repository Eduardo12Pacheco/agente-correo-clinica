import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useHotkeys } from "@/hooks/useHotkeys";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { useTheme } from "@/hooks/useTheme";

afterEach(() => {
  document.documentElement.removeAttribute("data-theme");
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("useHotkeys", () => {
  it("dispatches j and k navigation keys", () => {
    const down = vi.fn();
    const up = vi.fn();
    renderHook(() => useHotkeys({ j: down, k: up }));
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "j" }));
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "k" }));
    });
    expect(down).toHaveBeenCalledOnce();
    expect(up).toHaveBeenCalledOnce();
  });

  it("ignores keys typed inside inputs", () => {
    const down = vi.fn();
    renderHook(() => useHotkeys({ j: down }));
    const input = document.createElement("input");
    document.body.appendChild(input);
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "j", bubbles: true }));
    expect(down).not.toHaveBeenCalled();
    input.remove();
  });

  it("can opt into editable targets", () => {
    const handler = vi.fn();
    renderHook(() => useHotkeys({ Enter: handler }, { allowInInputs: true }));
    const input = document.createElement("input");
    document.body.appendChild(input);
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    expect(handler).toHaveBeenCalledOnce();
    input.remove();
  });
});

describe("useTheme", () => {
  it("toggles the document theme and persists the choice", () => {
    document.documentElement.setAttribute("data-theme", "light");
    const { result } = renderHook(() => useTheme());
    expect(result.current.theme).toBe("light");
    act(() => result.current.toggle());
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");
    expect(window.localStorage.getItem("theme")).toBe("dark");
  });

  it("sets an explicit theme", () => {
    const { result } = renderHook(() => useTheme());
    act(() => result.current.setTheme("dark"));
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");
  });
});

describe("useMediaQuery", () => {
  it("reads the initial media match", () => {
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: (query: string) => ({
        matches: query === "(min-width: 1280px)",
        media: query,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
      }),
    });
    const { result } = renderHook(() => useMediaQuery("(min-width: 1280px)"));
    expect(result.current).toBe(true);
  });
});
