import { useEffect } from "react";

export type HotkeyHandler = (event: KeyboardEvent) => void;

function isEditable(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    target.isContentEditable
  );
}

export function useHotkeys(
  bindings: Record<string, HotkeyHandler>,
  options: { allowInInputs?: boolean } = {},
): void {
  const { allowInInputs = false } = options;

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (!allowInInputs && isEditable(event.target)) {
        return;
      }
      const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
      const handler = bindings[key];
      if (handler) {
        handler(event);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [bindings, allowInInputs]);
}
