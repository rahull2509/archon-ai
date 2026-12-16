"""DerivedModel orchestration, LRU caching, and incremental level recomputation."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

from archon_cbm import BuildingModel, ChangeSet, apply_changeset, content_hash
from archon_geometry.openings import OpeningGeometry, OpeningJunctionCollision, WallSpan, derive_openings
from archon_geometry.plot import PlotAnalysis, analyze_plot
from archon_geometry.rooms import (
    ExtractedFace,
    RoomAdjacencyGraph,
    RoomResolutionIssue,
    RoomTopology,
    derive_rooms_and_adjacency,
)
from archon_geometry.spatial import (
    Collision,
    IndexedEntity,
    LevelSpatialIndex,
    column_footprint,
    detect_level_collisions,
    furniture_footprint,
)
from archon_geometry.walls import (
    WallGeometry,
    WallGraph,
    WallIntersectionIssue,
    build_wall_graph,
    compute_wall_geometries,
    detect_wall_intersections,
)


@dataclass(frozen=True, slots=True)
class DerivedLevel:
    level_id: str
    wall_graph: WallGraph
    walls: dict[str, WallGeometry]
    wall_intersections: tuple[WallIntersectionIssue, ...]
    openings: dict[str, OpeningGeometry]
    wall_spans: dict[str, tuple[WallSpan, ...]]
    opening_junction_collisions: tuple[OpeningJunctionCollision, ...]
    extracted_faces: tuple[ExtractedFace, ...]
    rooms: dict[str, RoomTopology]
    room_adjacency: RoomAdjacencyGraph
    room_resolution_issues: tuple[RoomResolutionIssue, ...]
    spatial_index: LevelSpatialIndex
    collisions: tuple[Collision, ...]


@dataclass(frozen=True, slots=True)
class DerivedModel:
    model_id: str
    content_hash: str
    plot: PlotAnalysis
    levels: dict[str, DerivedLevel]


def derive_level(model: BuildingModel, level_id: str) -> DerivedLevel:
    """Deterministically compute all derived geometry, topology, and spatial index for one level."""
    graph = build_wall_graph(model, level_id)
    wall_geoms = compute_wall_geometries(model, graph)
    wall_inters = detect_wall_intersections(graph)
    openings, wall_spans, op_junc_cols = derive_openings(model, level_id, graph, wall_geoms)
    faces, rooms, adjacency, room_issues = derive_rooms_and_adjacency(model, level_id, graph, wall_geoms)

    indexed: list[IndexedEntity] = []
    for wid, wg in wall_geoms.items():
        indexed.append(IndexedEntity(entity_id=wid, kind="wall", geometry=wg.footprint))
    for rid, rt in rooms.items():
        indexed.append(IndexedEntity(entity_id=rid, kind="room", geometry=rt.net_polygon))
    for oid, og in openings.items():
        indexed.append(IndexedEntity(entity_id=oid, kind="opening", geometry=og.footprint))
    for f in model.furniture.values():
        if f.level_id == level_id:
            indexed.append(IndexedEntity(entity_id=f.id, kind="furniture", geometry=furniture_footprint(f)))
    for c in model.columns.values():
        if c.level_id == level_id:
            indexed.append(IndexedEntity(entity_id=c.id, kind="column", geometry=column_footprint(c)))

    spatial_index = LevelSpatialIndex(level_id, indexed)
    collisions = detect_level_collisions(model, level_id, spatial_index)

    return DerivedLevel(
        level_id=level_id,
        wall_graph=graph,
        walls=wall_geoms,
        wall_intersections=tuple(wall_inters),
        openings=openings,
        wall_spans=wall_spans,
        opening_junction_collisions=tuple(op_junc_cols),
        extracted_faces=faces,
        rooms=rooms,
        room_adjacency=adjacency,
        room_resolution_issues=tuple(room_issues),
        spatial_index=spatial_index,
        collisions=tuple(collisions),
    )


def derive(model: BuildingModel) -> DerivedModel:
    """Compute the full deterministic DerivedModel for ``model``."""
    ch = content_hash(model)
    plot = analyze_plot(model)
    levels = {lid: derive_level(model, lid) for lid in sorted(model.levels)}
    return DerivedModel(model_id=model.model_id, content_hash=ch, plot=plot, levels=levels)


def _affected_levels(
    prev_model: BuildingModel, next_model: BuildingModel, changeset: ChangeSet
) -> tuple[bool, set[str]]:
    """Determine whether site/plot changed and which ``level_id``s are touched by ``changeset``."""
    site_dirty = False
    dirty_levels: set[str] = set()

    for op in changeset.ops:
        if op.section == "site":
            site_dirty = True
            continue
        if op.section == "levels":
            dirty_levels.add(op.id)
            continue
        for state in (op.before, op.after):
            if not state:
                continue
            lid = state.get("level_id")
            if isinstance(lid, str):
                dirty_levels.add(lid)
            wall_id = state.get("wall_id")
            if isinstance(wall_id, str):
                for m in (prev_model, next_model):
                    w = m.walls.get(wall_id)
                    if w is not None:
                        dirty_levels.add(w.level_id)

    return site_dirty, dirty_levels


def derive_incremental(
    prev_model: BuildingModel,
    prev_derived: DerivedModel,
    changeset: ChangeSet,
    *,
    next_model: BuildingModel | None = None,
) -> tuple[BuildingModel, DerivedModel, set[str]]:
    """Incrementally recompute ONLY levels touched by ``changeset``; reuse untouched levels.

    Returns ``(next_model, next_derived, recomputed_level_ids)``.
    """
    updated_model = next_model if next_model is not None else apply_changeset(prev_model, changeset)
    site_dirty, dirty_levels = _affected_levels(prev_model, updated_model, changeset)

    plot = analyze_plot(updated_model) if site_dirty else prev_derived.plot
    new_levels: dict[str, DerivedLevel] = {}
    recomputed: set[str] = set()

    for lid in sorted(updated_model.levels):
        if lid in dirty_levels or lid not in prev_derived.levels:
            new_levels[lid] = derive_level(updated_model, lid)
            recomputed.add(lid)
        else:
            new_levels[lid] = prev_derived.levels[lid]

    derived = DerivedModel(
        model_id=updated_model.model_id,
        content_hash=content_hash(updated_model),
        plot=plot,
        levels=new_levels,
    )
    return updated_model, derived, recomputed


class GeometryCache:
    """Thread-safe-style deterministic LRU cache of ``DerivedModel`` keyed by ``content_hash``."""

    def __init__(self, max_entries: int = 64) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be >= 1")
        self._max_entries = max_entries
        self._store: OrderedDict[str, DerivedModel] = OrderedDict()
        self.hits: int = 0
        self.misses: int = 0

    def get_or_derive(self, model: BuildingModel) -> DerivedModel:
        key = content_hash(model)
        cached = self._store.get(key)
        if cached is not None:
            self._store.move_to_end(key)
            self.hits += 1
            return cached
        self.misses += 1
        derived = derive(model)
        self.put(derived)
        return derived

    def put(self, derived: DerivedModel) -> None:
        self._store[derived.content_hash] = derived
        self._store.move_to_end(derived.content_hash)
        while len(self._store) > self._max_entries:
            self._store.popitem(last=False)

    def clear(self) -> None:
        self._store.clear()
        self.hits = 0
        self.misses = 0

    def __len__(self) -> int:
        return len(self._store)
