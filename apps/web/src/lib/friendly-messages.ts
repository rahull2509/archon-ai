/**
 * Plain-English translation utilities for geometry validation issues, API errors,
 * and homeowner-friendly dimension formatting (feet/inches, meters, millimeters).
 */

import type { ValidationIssueDTO } from "@archon/api-client";

export type FriendlyUnit = "ft" | "m" | "mm";

export interface FriendlyValidationMessage {
  code: string;
  severity: "error" | "warning";
  entityId: string;
  title: string;
  explanation: string;
  suggestion: string;
}

const VALIDATION_MAP: Record<
  string,
  { title: string; explanation: string; suggestion: string }
> = {
  OPENING_OUT_OF_BOUNDS: {
    title: "Door or window is too wide for this wall",
    explanation: "The selected door or window extends past the edge of its wall.",
    suggestion: "Move it toward the center of the wall, choose a narrower size, or place it on a longer wall.",
  },
  OPENING_OVERLAP: {
    title: "Two openings overlap",
    explanation: "A door or window is overlapping another opening on the same wall.",
    suggestion: "Slide one of the openings along the wall to leave space between them.",
  },
  WALL_TOO_SHORT: {
    title: "Wall is too short",
    explanation: "This wall segment is too small to form a valid room edge.",
    suggestion: "Extend the wall or delete the tiny segment.",
  },
  ZERO_LENGTH_WALL: {
    title: "Wall needs a start and end point",
    explanation: "Both ends of this wall are in the same spot.",
    suggestion: "Drag one end outward to give the wall length.",
  },
  WALL_SELF_INTERSECTION: {
    title: "Walls are crossing each other",
    explanation: "Two walls intersect without connecting cleanly at a corner.",
    suggestion: "Move the highlighted wall so its ends meet neatly at a corner.",
  },
  UNCLOSED_ROOM: {
    title: "Room boundary has an open gap",
    explanation: "The walls around this room do not connect completely.",
    suggestion: "Move or extend the highlighted wall closer to the neighboring wall to close the gap.",
  },
  SELF_INTERSECTING_POLYGON: {
    title: "Room shape folds over itself",
    explanation: "The walls around this room cross in an invalid loop.",
    suggestion: "Untangle the highlighted walls so they form a clean enclosed shape.",
  },
  OUT_OF_PLOT_BOUNDS: {
    title: "Outside your plot boundary",
    explanation: "Part of the building extends beyond your property plot lines.",
    suggestion: "Move the room or wall back inside the dashed buildable area.",
  },
  SETBACK_VIOLATION: {
    title: "Close to the plot setback line",
    explanation: "This part of the layout enters the outer margin around your plot.",
    suggestion: "Shift the room slightly inward to stay inside the recommended setback zone.",
  },
  DISCONNECTED_WALL_GRAPH: {
    title: "Wall is not connected to the home",
    explanation: "This wall stands on its own without connecting to another wall.",
    suggestion: "Snap its endpoints to nearby walls or remove it if it is not needed.",
  },
  DUPLICATE_JOINT: {
    title: "Overlapping wall corners",
    explanation: "Two wall corners are stacked almost on top of each other.",
    suggestion: "Drag one corner onto the other so they merge cleanly.",
  },
};

export function translateValidationIssue(issue: ValidationIssueDTO): FriendlyValidationMessage {
  const mapped = VALIDATION_MAP[issue.code];
  if (mapped) {
    return {
      code: issue.code,
      severity: issue.severity,
      entityId: issue.entity_id,
      ...mapped,
    };
  }
  const lower = issue.message.toLowerCase();
  if (lower.includes("exceeds wall") || lower.includes("opening")) {
    return {
      code: issue.code,
      severity: issue.severity,
      entityId: issue.entity_id,
      title: "Opening does not fit on this wall",
      explanation: "This door or window is too wide or too close to a wall corner.",
      suggestion: "Try a slightly smaller size or place it closer to the middle of the wall.",
    };
  }
  if (lower.includes("polygon") || lower.includes("topology") || lower.includes("unclosed")) {
    return {
      code: issue.code,
      severity: issue.severity,
      entityId: issue.entity_id,
      title: "Wall connection needs adjustment",
      explanation: "This wall does not connect cleanly with neighboring walls.",
      suggestion: "Move it closer to the highlighted wall until it snaps into place.",
    };
  }
  return {
    code: issue.code,
    severity: issue.severity,
    entityId: issue.entity_id,
    title: issue.severity === "error" ? "Design adjustment needed" : "Design tip",
    explanation: issue.message,
    suggestion: "Select the highlighted item to adjust its size or position.",
  };
}

export function translateApiError(rawMessage: string): string {
  const lower = rawMessage.toLowerCase();
  if (lower.includes("opening") && (lower.includes("bound") || lower.includes("wall"))) {
    return "This door or window is too wide for that wall. Try a narrower size or pick a longer wall.";
  }
  if (lower.includes("polygon") || lower.includes("topology")) {
    return "These walls do not connect cleanly. Move the wall closer to snap it to a corner.";
  }
  if (lower.includes("zero") || lower.includes("degenerate") || lower.includes("too short")) {
    return "That item is too small to place. Drag a little further to give it size.";
  }
  if (lower.includes("conflict") || lower.includes("revision")) {
    return "Your design was updated in another tab. Click Reload to sync the latest version.";
  }
  return rawMessage;
}

export function formatFriendlyLength(mm: number, unit: FriendlyUnit): string {
  if (unit === "mm") {
    return `${Math.round(mm)} mm`;
  }
  if (unit === "m") {
    return `${(mm / 1000).toFixed(2)} m`;
  }
  // Feet & inches (homeowner default)
  const totalInches = Math.round(mm / 25.4);
  const feet = Math.floor(totalInches / 12);
  const inches = totalInches % 12;
  return inches === 0 ? `${feet}'` : `${feet}' ${inches}"`;
}

export function formatFriendlyDimensions(widthMm: number, depthMm: number, unit: FriendlyUnit): string {
  return `${formatFriendlyLength(widthMm, unit)} × ${formatFriendlyLength(depthMm, unit)}`;
}

export function formatFriendlyArea(areaM2: number, unit: FriendlyUnit): string {
  if (unit === "ft") {
    return `${Math.round(areaM2 * 10.7639)} sq ft`;
  }
  return `${areaM2.toFixed(1)} m²`;
}
