import type { CadTool } from "./studio-store";

export type ShortcutAction =
  | { type: "tool"; tool: CadTool }
  | { type: "undo" }
  | { type: "redo" }
  | { type: "fit" }
  | { type: "toggle_ortho" }
  | { type: "delete_selected" }
  | { type: "escape" };

const TOOL_KEY_MAP: Record<string, CadTool> = {
  v: "select",
  w: "wall",
  b: "rect",
  r: "room",
  d: "door",
  n: "window",
  t: "dimension",
  m: "measure",
  s: "split",
  x: "erase",
  h: "pan",
};

/**
 * Pure keyboard shortcut resolver for the 2D CAD studio.
 * Returns null when the event should not be intercepted (e.g. typing in an input).
 */
export function resolveStudioShortcut(evt: {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  shiftKey: boolean;
  isEditableTarget?: boolean;
}): ShortcutAction | null {
  if (evt.isEditableTarget) return null;
  const mod = evt.ctrlKey || evt.metaKey;
  const lower = evt.key.toLowerCase();

  if (mod && lower === "z") {
    return evt.shiftKey ? { type: "redo" } : { type: "undo" };
  }
  if (mod && lower === "y") {
    return { type: "redo" };
  }
  if (mod) return null;

  if (evt.key === "Escape") return { type: "escape" };
  if (evt.key === "Delete" || evt.key === "Backspace") return { type: "delete_selected" };
  if (lower === "f") return { type: "fit" };
  if (lower === "o") return { type: "toggle_ortho" };

  const mappedTool = TOOL_KEY_MAP[lower];
  if (mappedTool) {
    return { type: "tool", tool: mappedTool };
  }
  return null;
}
