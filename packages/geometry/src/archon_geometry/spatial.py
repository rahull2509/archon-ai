"""STRtree spatial indexing and deterministic collision detection."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from shapely import STRtree
from shapely.geometry import Point, box
from shapely.geometry import Polygon as ShapelyPolygon

from archon_cbm import BuildingModel
from archon_cbm.entities import CircleProfile, Column, FurnitureItem, RectProfile
from archon_geometry.primitives import BBox2D, Vec2D, round_mm

IndexedKind = Literal["wall", "room", "opening", "furniture", "column"]


@dataclass(frozen=True, slots=True)
class IndexedEntity:
    entity_id: str
    kind: IndexedKind
    geometry: ShapelyPolygon


@dataclass(frozen=True, slots=True)
class Collision:
    level_id: str
    entity_a_id: str
    kind_a: IndexedKind
    entity_b_id: str
    kind_b: IndexedKind
    overlap_area_mm2: float
    message: str


class LevelSpatialIndex:
    """Immutable per-level STRtree over derived entity polygons for fast spatial queries."""

    def __init__(self, level_id: str, items: list[IndexedEntity]) -> None:
        self.level_id = level_id
        self._items = tuple(sorted(items, key=lambda it: (it.kind, it.entity_id)))
        self._geoms = [it.geometry for it in self._items]
        self._tree = STRtree(self._geoms) if self._geoms else None

    def __len__(self) -> int:
        return len(self._items)

    def query_bbox(self, bbox: BBox2D, *, kinds: set[IndexedKind] | None = None) -> list[IndexedEntity]:
        if self._tree is None:
            return []
        probe = box(bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y)
        hits = [self._items[int(idx)] for idx in self._tree.query(probe, predicate="intersects")]
        if kinds is not None:
            hits = [h for h in hits if h.kind in kinds]
        hits.sort(key=lambda it: (it.kind, it.entity_id))
        return hits

    def query_point(
        self, x: float, y: float, *, kinds: set[IndexedKind] | None = None
    ) -> list[IndexedEntity]:
        if self._tree is None:
            return []
        pt = Point(x, y)
        hits = [self._items[int(idx)] for idx in self._tree.query(pt, predicate="intersects")]
        if kinds is not None:
            hits = [h for h in hits if h.kind in kinds]
        hits.sort(key=lambda it: (it.kind, it.entity_id))
        return hits

    def query_intersections(
        self, geom: ShapelyPolygon, *, kinds: set[IndexedKind] | None = None
    ) -> list[IndexedEntity]:
        if self._tree is None or geom.is_empty:
            return []
        hits = [self._items[int(idx)] for idx in self._tree.query(geom, predicate="intersects")]
        if kinds is not None:
            hits = [h for h in hits if h.kind in kinds]
        hits.sort(key=lambda it: (it.kind, it.entity_id))
        return hits


def furniture_footprint(item: FurnitureItem) -> ShapelyPolygon:
    """Compute rotated 2D footprint polygon of a ``FurnitureItem``."""
    cx, cy = float(item.position.x), float(item.position.y)
    hw = item.size.width_mm / 2.0
    hd = item.size.depth_mm / 2.0
    corners = [Vec2D(-hw, -hd), Vec2D(hw, -hd), Vec2D(hw, hd), Vec2D(-hw, hd)]
    pts = [
        (round_mm(cx + c.rotate_deg(item.rotation_deg).x), round_mm(cy + c.rotate_deg(item.rotation_deg).y))
        for c in corners
    ]
    return ShapelyPolygon(pts)


def column_footprint(col: Column) -> ShapelyPolygon:
    """Compute 2D footprint polygon of a rectangular or circular ``Column``."""
    cx, cy = float(col.position.x), float(col.position.y)
    if isinstance(col.profile, RectProfile):
        hw = col.profile.width_mm / 2.0
        hd = col.profile.depth_mm / 2.0
        corners = [Vec2D(-hw, -hd), Vec2D(hw, -hd), Vec2D(hw, hd), Vec2D(-hw, hd)]
        pts = [
            (round_mm(cx + c.rotate_deg(col.rotation_deg).x), round_mm(cy + c.rotate_deg(col.rotation_deg).y))
            for c in corners
        ]
        return ShapelyPolygon(pts)
    if not isinstance(col.profile, CircleProfile):
        raise TypeError(f"Unsupported column profile: {type(col.profile).__name__}")
    r = col.profile.diameter_mm / 2.0
    steps = 24
    pts = [
        (
            round_mm(cx + r * math.cos(2.0 * math.pi * k / steps)),
            round_mm(cy + r * math.sin(2.0 * math.pi * k / steps)),
        )
        for k in range(steps)
    ]
    return ShapelyPolygon(pts)


# Pairs of entity kinds whose interior overlap constitutes a physical collision
_COLLISION_PAIRS: frozenset[tuple[IndexedKind, IndexedKind]] = frozenset(
    {
        ("furniture", "furniture"),
        ("furniture", "wall"),
        ("column", "furniture"),
        ("column", "opening"),
        ("column", "column"),
        ("room", "room"),
    }
)


def detect_level_collisions(
    model: BuildingModel,
    level_id: str,
    spatial_index: LevelSpatialIndex,
    *,
    min_overlap_mm2: float = 100.0,
) -> list[Collision]:
    """Detect geometric collisions on a level using the STRtree spatial index."""
    _ = model
    if spatial_index._tree is None:
        return []

    collisions: list[Collision] = []
    seen: set[tuple[str, str]] = set()
    items = spatial_index._items

    for i, item_a in enumerate(items):
        for j_raw in spatial_index._tree.query(item_a.geometry, predicate="intersects"):
            j = int(j_raw)
            if j <= i:
                continue
            item_b = items[j]
            pair_kinds = (
                (item_a.kind, item_b.kind) if item_a.kind <= item_b.kind else (item_b.kind, item_a.kind)
            )
            if pair_kinds not in _COLLISION_PAIRS:
                continue
            key = (min(item_a.entity_id, item_b.entity_id), max(item_a.entity_id, item_b.entity_id))
            if key in seen:
                continue
            seen.add(key)

            overlap = item_a.geometry.intersection(item_b.geometry)
            area = round_mm(overlap.area)
            if area >= min_overlap_mm2:
                a_id, a_k, b_id, b_k = (
                    (item_a.entity_id, item_a.kind, item_b.entity_id, item_b.kind)
                    if item_a.entity_id < item_b.entity_id
                    else (item_b.entity_id, item_b.kind, item_a.entity_id, item_a.kind)
                )
                collisions.append(
                    Collision(
                        level_id=level_id,
                        entity_a_id=a_id,
                        kind_a=a_k,
                        entity_b_id=b_id,
                        kind_b=b_k,
                        overlap_area_mm2=area,
                        message=f"{a_k} {a_id} overlaps {b_k} {b_id} by {area:.1f} mm^2",
                    )
                )

    collisions.sort(key=lambda c: (c.level_id, c.entity_a_id, c.entity_b_id))
    return collisions
