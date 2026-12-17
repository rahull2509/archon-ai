import type { BuildingModel, Material, Roof, Room, Slab, Wall } from "@archon/cbm-ts";

export interface PbrMaterialSpec {
  color: string;
  roughness: number;
  metalness: number;
  opacity?: number;
  transparent?: boolean;
}

const DEFAULT_BY_ROOM_FUNCTION: Record<string, PbrMaterialSpec> = {
  living: { color: "#C8A47E", roughness: 0.62, metalness: 0.0 },
  dining: { color: "#B88B5A", roughness: 0.6, metalness: 0.0 },
  bedroom: { color: "#D4B48C", roughness: 0.72, metalness: 0.0 },
  kitchen: { color: "#CBD2D9", roughness: 0.35, metalness: 0.05 },
  bathroom: { color: "#B8D0D9", roughness: 0.28, metalness: 0.06 },
  toilet: { color: "#B8D0D9", roughness: 0.28, metalness: 0.06 },
  balcony: { color: "#9AA5B1", roughness: 0.85, metalness: 0.02 },
  terrace: { color: "#9AA5B1", roughness: 0.85, metalness: 0.02 },
  garage: { color: "#7B8794", roughness: 0.9, metalness: 0.02 },
  office: { color: "#C29B70", roughness: 0.65, metalness: 0.0 },
};

function fromMaterial(mat: Material | undefined): PbrMaterialSpec | null {
  if (!mat) return null;
  const isGlass = mat.category === "glass";
  return {
    color: mat.appearance.base_color,
    roughness: mat.appearance.roughness,
    metalness: mat.appearance.metalness,
    opacity: isGlass ? 0.35 : 1.0,
    transparent: isGlass,
  };
}

export function resolveWallMaterial(model: BuildingModel, wall: Wall): PbrMaterialSpec {
  if (wall.assembly_id) {
    const asm = model.wall_assemblies[wall.assembly_id];
    if (asm && asm.layers.length > 0) {
      const preferred =
        asm.layers.find((l) => l.function === "finish_exterior") ??
        asm.layers.find((l) => l.function === "finish_interior") ??
        asm.layers[0];
      const spec = preferred ? fromMaterial(model.materials[preferred.material_id]) : null;
      if (spec) return spec;
    }
  }
  if (wall.kind === "exterior") {
    return { color: "#E6E3DA", roughness: 0.84, metalness: 0.02 };
  }
  if (wall.kind === "parapet" || wall.kind === "boundary") {
    return { color: "#9AA5B1", roughness: 0.88, metalness: 0.02 };
  }
  return { color: "#F1F3F5", roughness: 0.88, metalness: 0.0 };
}

export function resolveRoomFloorMaterial(model: BuildingModel, room: Room): PbrMaterialSpec {
  if (room.floor_finish_id) {
    const spec = fromMaterial(model.materials[room.floor_finish_id]);
    if (spec) return spec;
  }
  return DEFAULT_BY_ROOM_FUNCTION[room.function] ?? { color: "#CBD5E1", roughness: 0.7, metalness: 0.0 };
}

export function resolveRoomCeilingMaterial(model: BuildingModel, room: Room): PbrMaterialSpec {
  if (room.ceiling_finish_id) {
    const spec = fromMaterial(model.materials[room.ceiling_finish_id]);
    if (spec) return spec;
  }
  return { color: "#F8FAFC", roughness: 0.92, metalness: 0.0 };
}

export function resolveSlabMaterial(model: BuildingModel, slab: Slab): PbrMaterialSpec {
  if (slab.material_id) {
    const spec = fromMaterial(model.materials[slab.material_id]);
    if (spec) return spec;
  }
  if (slab.kind === "ceiling") {
    return { color: "#F1F5F9", roughness: 0.9, metalness: 0.0 };
  }
  return { color: "#94A3B8", roughness: 0.85, metalness: 0.04 };
}

export function resolveRoofMaterial(model: BuildingModel, roof: Roof): PbrMaterialSpec {
  if (roof.material_id) {
    const spec = fromMaterial(model.materials[roof.material_id]);
    if (spec) return spec;
  }
  return roof.kind === "flat"
    ? { color: "#64748B", roughness: 0.85, metalness: 0.05 }
    : { color: "#475569", roughness: 0.72, metalness: 0.08 };
}

export const DOOR_FRAME_MATERIAL: PbrMaterialSpec = {
  color: "#5C4033",
  roughness: 0.55,
  metalness: 0.05,
};

export const DOOR_LEAF_MATERIAL: PbrMaterialSpec = {
  color: "#8B5E3C",
  roughness: 0.48,
  metalness: 0.04,
};

export const WINDOW_FRAME_MATERIAL: PbrMaterialSpec = {
  color: "#334155",
  roughness: 0.35,
  metalness: 0.65,
};

export const WINDOW_GLASS_MATERIAL: PbrMaterialSpec = {
  color: "#93C5FD",
  roughness: 0.08,
  metalness: 0.1,
  opacity: 0.36,
  transparent: true,
};
