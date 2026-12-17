"""Deterministic layout solver (OR-Tools CP-SAT primary, pure-Python BSP fallback) & CBM converter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from archon_ai.safety import MANDATED_ADVISORY_NOTICE
from archon_ai.schemas import (
    CandidateProposal,
    DesignBrief,
    LayoutCandidateMetrics,
    RoomRequirement,
    SolvedRoomBox,
)
from archon_cbm import BuildingModel, ChangeSet, EntityKind, make_changeset, new_id
from archon_cbm.entities import (
    Door,
    DoorKind,
    Room,
    RoomBoundaryMode,
    RoomFunction,
    Side,
    Wall,
    WallJoint,
    WallKind,
    Window,
    WindowKind,
)
from archon_cbm.primitives import Point2D
from archon_geometry import analyze_plot, derive, validate_geometry

GRID_MM = 100
EXTERIOR_WALL_MM = 200
INTERIOR_WALL_MM = 120
HABITABLE_FUNCTIONS = frozenset(
    {
        RoomFunction.LIVING,
        RoomFunction.DINING,
        RoomFunction.KITCHEN,
        RoomFunction.BEDROOM,
        RoomFunction.STUDY,
        RoomFunction.OFFICE,
    }
)


@dataclass(frozen=True)
class SolverStrategy:
    name: str
    title: str
    area_weight: int
    compact_weight: int
    adjacency_weight: int
    aspect_weight: int
    prefer_horizontal: bool


STRATEGIES: tuple[SolverStrategy, ...] = (
    SolverStrategy(
        name="balanced_compact",
        title="Option A — Balanced Compact Plan",
        area_weight=25,
        compact_weight=18,
        adjacency_weight=30,
        aspect_weight=10,
        prefer_horizontal=True,
    ),
    SolverStrategy(
        name="adjacency_priority",
        title="Option B — Social & Adjacency Flow",
        area_weight=18,
        compact_weight=10,
        adjacency_weight=45,
        aspect_weight=8,
        prefer_horizontal=False,
    ),
    SolverStrategy(
        name="daylight_proportion",
        title="Option C — Daylight & Room Proportions",
        area_weight=32,
        compact_weight=12,
        adjacency_weight=22,
        aspect_weight=24,
        prefer_horizontal=True,
    ),
)


class SolverInfeasibleError(RuntimeError):
    """Raised when the solver cannot fit the requested program inside the buildable envelope."""


@dataclass
class _CpVars:
    x: list[Any]
    y: list[Any]
    w: list[Any]
    h: list[Any]
    xe: list[Any]
    ye: list[Any]
    xi: list[Any]
    yi: list[Any]


def _buildable_bbox_mm(model: BuildingModel) -> tuple[int, int, int, int]:
    """Compute conservative inscribed axis-aligned buildable rectangle (in mm) inset for walls."""
    plot_res = analyze_plot(model)
    ring = (
        plot_res.buildable_rings[0]
        if plot_res.buildable_rings
        else [(p.x, p.y) for p in model.site.plot.boundary.outer]
    )
    xs = [round(p[0]) for p in ring]
    ys = [round(p[1]) for p in ring]
    inset = EXTERIOR_WALL_MM
    min_x = ((min(xs) + inset + GRID_MM - 1) // GRID_MM) * GRID_MM
    max_x = ((max(xs) - inset) // GRID_MM) * GRID_MM
    min_y = ((min(ys) + inset + GRID_MM - 1) // GRID_MM) * GRID_MM
    max_y = ((max(ys) - inset) // GRID_MM) * GRID_MM
    if max_x - min_x < 2400 or max_y - min_y < 2400:
        raise SolverInfeasibleError("Buildable plot envelope is too small (< 2.4 m × 2.4 m).")
    return min_x, min_y, max_x, max_y


def _add_shared_edge_bool(cp: Any, v: _CpVars, i: int, j: int, *, min_shared: int = 12) -> Any:
    """Create BoolVar equal to 1 iff rooms i and j share an edge >= min_shared grid units."""
    tag = f"{i}_{j}"
    lr = cp.new_bool_var(f"lr_{tag}")
    rl = cp.new_bool_var(f"rl_{tag}")
    bt = cp.new_bool_var(f"bt_{tag}")
    tb = cp.new_bool_var(f"tb_{tag}")

    cp.add(v.xe[i] == v.x[j]).only_enforce_if(lr)
    cp.add(v.ye[i] - v.y[j] >= min_shared).only_enforce_if(lr)
    cp.add(v.ye[j] - v.y[i] >= min_shared).only_enforce_if(lr)

    cp.add(v.xe[j] == v.x[i]).only_enforce_if(rl)
    cp.add(v.ye[i] - v.y[j] >= min_shared).only_enforce_if(rl)
    cp.add(v.ye[j] - v.y[i] >= min_shared).only_enforce_if(rl)

    cp.add(v.ye[i] == v.y[j]).only_enforce_if(bt)
    cp.add(v.xe[i] - v.x[j] >= min_shared).only_enforce_if(bt)
    cp.add(v.xe[j] - v.x[i] >= min_shared).only_enforce_if(bt)

    cp.add(v.ye[j] == v.y[i]).only_enforce_if(tb)
    cp.add(v.xe[i] - v.x[j] >= min_shared).only_enforce_if(tb)
    cp.add(v.xe[j] - v.x[i] >= min_shared).only_enforce_if(tb)

    adj = cp.new_bool_var(f"adj_{tag}")
    cp.add_bool_or([lr, rl, bt, tb]).only_enforce_if(adj)
    for dvar in (lr, rl, bt, tb):
        cp.add(dvar == 0).only_enforce_if(~adj)
    return adj


def _build_cp_room_vars(
    cp: Any,
    rooms: list[RoomRequirement],
    *,
    env_w: int,
    env_h: int,
    scale_factor: float,
    strategy: SolverStrategy,
) -> tuple[_CpVars, list[Any], dict[str, int]]:
    v = _CpVars([], [], [], [], [], [], [], [])
    terms: list[Any] = []
    name_to_idx: dict[str, int] = {}

    for i, req in enumerate(rooms):
        name_to_idx[req.name.lower()] = i
        scaled_area_m2 = max(2.2, req.target_area_m2 * scale_factor)
        min_w = max(12, min(env_w, int((req.min_width_mm * min(1.0, scale_factor)) // GRID_MM)))
        min_d = max(12, min(env_h, int((req.min_depth_mm * min(1.0, scale_factor)) // GRID_MM)))
        ideal_side = max(min_w, round((scaled_area_m2**0.5) * 10))
        max_w = min(env_w, max(min_w, round(ideal_side * 1.9)))
        max_d = min(env_h, max(min_d, round(ideal_side * 1.9)))

        w = cp.new_int_var(min_w, max_w, f"w_{i}")
        h = cp.new_int_var(min_d, max_d, f"h_{i}")
        x = cp.new_int_var(0, max(0, env_w - min_w), f"x_{i}")
        y = cp.new_int_var(0, max(0, env_h - min_d), f"y_{i}")
        xe = cp.new_int_var(min_w, env_w, f"xe_{i}")
        ye = cp.new_int_var(min_d, env_h, f"ye_{i}")
        cp.add(xe == x + w)
        cp.add(ye == y + h)
        cp.add(w * 10 <= h * 26)
        cp.add(h * 10 <= w * 26)

        v.x.append(x)
        v.y.append(y)
        v.w.append(w)
        v.h.append(h)
        v.xe.append(xe)
        v.ye.append(ye)
        v.xi.append(cp.new_interval_var(x, w, xe, f"xi_{i}"))
        v.yi.append(cp.new_interval_var(y, h, ye, f"yi_{i}"))

        target_hp = round((scaled_area_m2**0.5) * 20)
        pdiff = cp.new_int_var(0, env_w + env_h, f"pdiff_{i}")
        cp.add(pdiff >= (w + h) - target_hp)
        cp.add(pdiff >= target_hp - (w + h))
        terms.append(pdiff * strategy.area_weight)

        adiff = cp.new_int_var(0, max(env_w, env_h), f"adiff_{i}")
        cp.add(adiff >= w - h)
        cp.add(adiff >= h - w)
        terms.append(adiff * strategy.aspect_weight)
        if req.zone == "public":
            terms.append(y * 3)
        elif req.zone == "private":
            terms.append((env_h - ye) * 2)

    return v, terms, name_to_idx


def _solve_with_cpsat(
    cp_model_mod: Any,
    brief: DesignBrief,
    envelope_mm: tuple[int, int, int, int],
    *,
    strategy: SolverStrategy,
    seed: int,
    scale_factor: float,
    time_limit_s: float,
) -> list[SolvedRoomBox]:
    min_x_mm, min_y_mm, max_x_mm, max_y_mm = envelope_mm
    env_w = (max_x_mm - min_x_mm) // GRID_MM
    env_h = (max_y_mm - min_y_mm) // GRID_MM
    rooms = brief.rooms
    n = len(rooms)
    cp = cp_model_mod.CpModel()

    v, terms, name_to_idx = _build_cp_room_vars(
        cp, rooms, env_w=env_w, env_h=env_h, scale_factor=scale_factor, strategy=strategy
    )
    cp.add_no_overlap_2d(v.xi, v.yi)

    bb_x = cp.new_int_var(0, env_w, "bb_max_x")
    bb_y = cp.new_int_var(0, env_h, "bb_max_y")
    cp.add_max_equality(bb_x, v.xe)
    cp.add_max_equality(bb_y, v.ye)
    terms.extend([bb_x * strategy.compact_weight, bb_y * strategy.compact_weight])

    if n > 0:
        cp.add(v.y[0] == 0)
        if strategy.prefer_horizontal:
            cp.add(v.x[0] == 0)
        else:
            terms.append(v.x[0] * 4)

    pair_adj: dict[tuple[int, int], Any] = {}
    if n >= 2:
        for i in range(n):
            for j in range(i + 1, n):
                pair_adj[(i, j)] = _add_shared_edge_bool(cp, v, i, j)
        for i in range(n):
            cp.add_bool_or([pair_adj[(min(i, j), max(i, j))] for j in range(n) if j != i])

    for adj_req in brief.adjacencies:
        ia = name_to_idx.get(adj_req.room_a.lower())
        ib = name_to_idx.get(adj_req.room_b.lower())
        if ia is None or ib is None or ia == ib:
            continue
        bvar = pair_adj[(min(ia, ib), max(ia, ib))]
        if adj_req.hard and scale_factor >= 0.99:
            cp.add(bvar == 1)
        else:
            terms.append((1 - bvar) * adj_req.weight * strategy.adjacency_weight)

    cp.minimize(sum(terms))
    solver = cp_model_mod.CpSolver()
    solver.parameters.random_seed = seed
    solver.parameters.num_search_workers = 1
    solver.parameters.max_deterministic_time = max(0.15, min(0.4, time_limit_s * 0.08))

    status = solver.solve(cp)
    if status not in (cp_model_mod.OPTIMAL, cp_model_mod.FEASIBLE):
        raise SolverInfeasibleError(
            f"CP-SAT could not fit {n} rooms inside {env_w * GRID_MM}x{env_h * GRID_MM} mm envelope "
            f"(status={solver.status_name(status)})."
        )

    return [
        SolvedRoomBox(
            name=req.name,
            function=req.function,
            zone=req.zone,
            x_mm=min_x_mm + int(solver.value(v.x[i])) * GRID_MM,
            y_mm=min_y_mm + int(solver.value(v.y[i])) * GRID_MM,
            width_mm=int(solver.value(v.w[i])) * GRID_MM,
            depth_mm=int(solver.value(v.h[i])) * GRID_MM,
            target_area_m2=req.target_area_m2,
        )
        for i, req in enumerate(rooms)
    ]


def _bsp_partition(
    rooms: list[RoomRequirement],
    x_mm: int,
    y_mm: int,
    w_mm: int,
    d_mm: int,
    *,
    horizontal_bias: bool,
    depth: int,
) -> list[SolvedRoomBox]:
    """Recursive 100 mm-grid guillotine space partitioning guaranteeing zero overlap & full connectivity."""
    if len(rooms) == 1:
        r = rooms[0]
        if w_mm < 1200 or d_mm < 1200:
            raise SolverInfeasibleError(f"Partition too narrow for {r.name}: {w_mm}x{d_mm} mm.")
        return [
            SolvedRoomBox(
                name=r.name,
                function=r.function,
                zone=r.zone,
                x_mm=x_mm,
                y_mm=y_mm,
                width_mm=w_mm,
                depth_mm=d_mm,
                target_area_m2=r.target_area_m2,
            )
        ]

    total_area = sum(r.target_area_m2 for r in rooms)
    acc = 0.0
    split_idx = 1
    for i in range(1, len(rooms)):
        acc += rooms[i - 1].target_area_m2
        split_idx = i
        if acc >= total_area * 0.48:
            break

    left_rooms = rooms[:split_idx]
    right_rooms = rooms[split_idx:]
    frac = sum(r.target_area_m2 for r in left_rooms) / max(0.1, total_area)

    split_vert = (w_mm >= d_mm) if (horizontal_bias or depth > 0) else (w_mm > d_mm * 1.2)
    min_slice = 1600
    if split_vert and w_mm >= min_slice * 2:
        w1 = max(min_slice, min(w_mm - min_slice, round((w_mm * frac) / GRID_MM) * GRID_MM))
        w2 = w_mm - w1
        return _bsp_partition(
            left_rooms, x_mm, y_mm, w1, d_mm, horizontal_bias=horizontal_bias, depth=depth + 1
        ) + _bsp_partition(
            right_rooms, x_mm + w1, y_mm, w2, d_mm, horizontal_bias=horizontal_bias, depth=depth + 1
        )

    d1 = max(min_slice, min(d_mm - min_slice, round((d_mm * frac) / GRID_MM) * GRID_MM))
    d2 = d_mm - d1
    return _bsp_partition(
        left_rooms, x_mm, y_mm, w_mm, d1, horizontal_bias=horizontal_bias, depth=depth + 1
    ) + _bsp_partition(
        right_rooms, x_mm, y_mm + d1, w_mm, d2, horizontal_bias=horizontal_bias, depth=depth + 1
    )


def _solve_with_deterministic_bsp(
    brief: DesignBrief,
    envelope_mm: tuple[int, int, int, int],
    *,
    strategy: SolverStrategy,
    seed: int,
    scale_factor: float,
) -> list[SolvedRoomBox]:
    """Pure-Python deterministic 100 mm-grid BSP fallback used when native OR-Tools DLLs are blocked."""
    min_x, min_y, max_x, max_y = envelope_mm
    env_w = max_x - min_x
    env_h = max_y - min_y
    target_total = sum(r.target_area_m2 for r in brief.rooms) * scale_factor
    max_env_area = (env_w * env_h) / 1_000_000.0
    foot_area = min(max_env_area, max(target_total * 1.04, 24.0))

    # Choose compact footprint inside buildable envelope according to strategy
    aspect = 1.25 if strategy.prefer_horizontal else 0.85
    if strategy.name == "daylight_proportion":
        aspect = 1.4
    fp_w = min(env_w, max(3600, round(((foot_area * aspect) ** 0.5) * 1000 / GRID_MM) * GRID_MM))
    fp_d = min(env_h, max(3600, round((foot_area / (fp_w / 1000.0)) * 1000 / GRID_MM) * GRID_MM))

    # Deterministic zone-grouped room ordering varied cleanly by strategy & seed
    zone_rank = {"public": 0, "service": 1, "circulation": 1, "private": 2}
    ordered = sorted(
        brief.rooms,
        key=lambda r: (
            zone_rank.get(r.zone, 1)
            if strategy.name != "adjacency_priority"
            else (0 if r.zone != "private" else 1),
            -r.target_area_m2 if (seed % 2 == 0) else r.name,
        ),
    )
    return _bsp_partition(
        ordered,
        min_x,
        min_y,
        fp_w,
        fp_d,
        horizontal_bias=strategy.prefer_horizontal,
        depth=0,
    )


def solve_layout_boxes(
    brief: DesignBrief,
    envelope_mm: tuple[int, int, int, int],
    *,
    strategy: SolverStrategy,
    seed: int = 42,
    scale_factor: float = 1.0,
    time_limit_s: float = 4.0,
) -> list[SolvedRoomBox]:
    """Solve deterministic non-overlapping room placement on a 100 mm grid.

    Uses Google OR-Tools CP-SAT natively where available, falling back to pure-Python
    deterministic BSP dissection only when native OR-Tools DLLs cannot load (e.g. WDAC hosts).
    """
    try:
        from ortools.sat.python import cp_model as cp_model_mod  # noqa: PLC0415
    except (ImportError, OSError):
        return _solve_with_deterministic_bsp(
            brief, envelope_mm, strategy=strategy, seed=seed, scale_factor=scale_factor
        )
    return _solve_with_cpsat(
        cp_model_mod,
        brief,
        envelope_mm,
        strategy=strategy,
        seed=seed,
        scale_factor=scale_factor,
        time_limit_s=time_limit_s,
    )


def _build_wall_grid(
    base_model: BuildingModel,
    level_id: str,
    boxes: list[SolvedRoomBox],
    xs: list[int],
    ys: list[int],
) -> tuple[
    dict[str, WallJoint],
    dict[str, Wall],
    list[tuple[str, int, int, int]],
    list[tuple[str, int, int]],
]:
    joints: dict[str, WallJoint] = {k: v for k, v in base_model.wall_joints.items() if v.level_id != level_id}
    walls: dict[str, Wall] = {k: v for k, v in base_model.walls.items() if v.level_id != level_id}
    coord_to_joint: dict[tuple[int, int], str] = {}

    def _get_joint(x: int, y: int) -> str:
        key = (x, y)
        if key not in coord_to_joint:
            jid = new_id(EntityKind.WALL_JOINT)
            joints[jid] = WallJoint(id=jid, level_id=level_id, position=Point2D(x=x, y=y))
            coord_to_joint[key] = jid
        return coord_to_joint[key]

    ext_asm = next((k for k, a in base_model.wall_assemblies.items() if "exterior" in a.name.lower()), None)
    int_asm = next((k for k, a in base_model.wall_assemblies.items() if "interior" in a.name.lower()), None)
    shared_walls: list[tuple[str, int, int, int]] = []
    exterior_walls: list[tuple[str, int, int]] = []

    for y in ys:
        for k in range(len(xs) - 1):
            x0, x1 = xs[k], xs[k + 1]
            if x1 <= x0:
                continue
            below = [
                i
                for i, b in enumerate(boxes)
                if b.y_mm + b.depth_mm == y and b.x_mm <= x0 and b.x_mm + b.width_mm >= x1
            ]
            above = [
                i for i, b in enumerate(boxes) if b.y_mm == y and b.x_mm <= x0 and b.x_mm + b.width_mm >= x1
            ]
            touching = below + above
            if not touching:
                continue
            is_ext = len(touching) == 1
            wid = new_id(EntityKind.WALL)
            walls[wid] = Wall(
                id=wid,
                level_id=level_id,
                start_joint_id=_get_joint(x0, y),
                end_joint_id=_get_joint(x1, y),
                kind=WallKind.EXTERIOR if is_ext else WallKind.INTERIOR,
                thickness_mm=EXTERIOR_WALL_MM if is_ext else INTERIOR_WALL_MM,
                assembly_id=ext_asm if is_ext else int_asm,
                is_load_bearing=is_ext,
            )
            if is_ext:
                exterior_walls.append((wid, x1 - x0, touching[0]))
            else:
                shared_walls.append((wid, x1 - x0, touching[0], touching[1]))

    for x in xs:
        for m in range(len(ys) - 1):
            y0, y1 = ys[m], ys[m + 1]
            if y1 <= y0:
                continue
            left = [
                i
                for i, b in enumerate(boxes)
                if b.x_mm + b.width_mm == x and b.y_mm <= y0 and b.y_mm + b.depth_mm >= y1
            ]
            right = [
                i for i, b in enumerate(boxes) if b.x_mm == x and b.y_mm <= y0 and b.y_mm + b.depth_mm >= y1
            ]
            touching = left + right
            if not touching:
                continue
            is_ext = len(touching) == 1
            wid = new_id(EntityKind.WALL)
            walls[wid] = Wall(
                id=wid,
                level_id=level_id,
                start_joint_id=_get_joint(x, y0),
                end_joint_id=_get_joint(x, y1),
                kind=WallKind.EXTERIOR if is_ext else WallKind.INTERIOR,
                thickness_mm=EXTERIOR_WALL_MM if is_ext else INTERIOR_WALL_MM,
                assembly_id=ext_asm if is_ext else int_asm,
                is_load_bearing=is_ext,
            )
            if is_ext:
                exterior_walls.append((wid, y1 - y0, touching[0]))
            else:
                shared_walls.append((wid, y1 - y0, touching[0], touching[1]))

    return joints, walls, shared_walls, exterior_walls


def _place_openings(
    base_model: BuildingModel,
    kept_wall_ids: set[str],
    boxes: list[SolvedRoomBox],
    shared_walls: list[tuple[str, int, int, int]],
    exterior_walls: list[tuple[str, int, int]],
) -> tuple[dict[str, Door], dict[str, Window], set[tuple[int, int]], set[int], float]:
    doors: dict[str, Door] = {k: v for k, v in base_model.doors.items() if v.wall_id in kept_wall_ids}
    windows: dict[str, Window] = {k: v for k, v in base_model.windows.items() if v.wall_id in kept_wall_ids}
    walls_with_openings: set[str] = set()
    connected_pairs: set[tuple[int, int]] = set()

    for wid, seg_len, ia, ib in sorted(shared_walls, key=lambda item: -item[1]):
        pair = (min(ia, ib), max(ia, ib))
        if pair in connected_pairs or seg_len < 1200:
            continue
        door_w = min(900, seg_len - 300)
        if door_w < 700:
            continue
        did = new_id(EntityKind.DOOR)
        doors[did] = Door(
            id=did,
            wall_id=wid,
            center_offset_mm=seg_len // 2,
            width_mm=door_w,
            height_mm=2100,
            sill_height_mm=0,
            kind=DoorKind.SINGLE_SWING,
            swing_side=Side.LEFT,
        )
        connected_pairs.add(pair)
        walls_with_openings.add(wid)

    entry_candidates = [
        item
        for item in exterior_walls
        if boxes[item[2]].function in (RoomFunction.LIVING, RoomFunction.LOBBY) and item[1] >= 1500
    ] or [item for item in exterior_walls if item[1] >= 1500]
    if entry_candidates:
        wid, seg_len, _ = max(entry_candidates, key=lambda item: item[1])
        did = new_id(EntityKind.DOOR)
        doors[did] = Door(
            id=did,
            wall_id=wid,
            center_offset_mm=seg_len // 2,
            width_mm=1000,
            height_mm=2100,
            sill_height_mm=0,
            kind=DoorKind.SINGLE_SWING,
            swing_side=Side.LEFT,
        )
        walls_with_openings.add(wid)

    rooms_with_daylight: set[int] = set()
    total_window_area_m2 = 0.0
    for wid, seg_len, ridx in sorted(exterior_walls, key=lambda item: -item[1]):
        if wid in walls_with_openings or seg_len < 1500:
            continue
        fn = boxes[ridx].function
        if fn not in HABITABLE_FUNCTIONS and ridx in rooms_with_daylight:
            continue
        win_w = min(1500, seg_len - 600)
        if win_w < 800:
            continue
        win_id = new_id(EntityKind.WINDOW)
        windows[win_id] = Window(
            id=win_id,
            wall_id=wid,
            center_offset_mm=seg_len // 2,
            width_mm=win_w,
            height_mm=1200,
            sill_height_mm=900,
            kind=WindowKind.CASEMENT,
        )
        walls_with_openings.add(wid)
        rooms_with_daylight.add(ridx)
        total_window_area_m2 += (win_w * 1200) / 1_000_000.0

    return doors, windows, connected_pairs, rooms_with_daylight, total_window_area_m2


def _compute_candidate_metrics(
    *,
    boxes: list[SolvedRoomBox],
    brief: DesignBrief,
    xs: list[int],
    ys: list[int],
    total_net_m2: float,
    door_count: int,
    window_count: int,
    connected_pairs: set[tuple[int, int]],
    rooms_with_daylight: set[int],
    total_window_area_m2: float,
    error_count: int,
    warning_count: int,
) -> LayoutCandidateMetrics:
    footprint_m2 = max(0.1, ((max(xs) - min(xs)) / 1000.0) * ((max(ys) - min(ys)) / 1000.0))
    compactness = min(1.0, sum(b.area_m2 for b in boxes) / footprint_m2)
    area_errs = [abs(b.area_m2 - b.target_area_m2) / max(1.0, b.target_area_m2) for b in boxes]
    area_accuracy = max(0.0, 1.0 - (sum(area_errs) / max(1, len(area_errs))))

    name_to_idx = {b.name.lower(): i for i, b in enumerate(boxes)}
    adj_ratio = 1.0
    if brief.adjacencies:
        sat = 0
        valid_reqs = 0
        for ar in brief.adjacencies:
            ia_opt = name_to_idx.get(ar.room_a.lower())
            ib_opt = name_to_idx.get(ar.room_b.lower())
            if ia_opt is not None and ib_opt is not None and ia_opt != ib_opt:
                valid_reqs += 1
                if (min(ia_opt, ib_opt), max(ia_opt, ib_opt)) in connected_pairs:
                    sat += 1
        if valid_reqs:
            adj_ratio = sat / valid_reqs

    habitable = [i for i, b in enumerate(boxes) if b.function in HABITABLE_FUNCTIONS]
    daylight_ratio = (
        len([i for i in habitable if i in rooms_with_daylight]) / len(habitable) if habitable else 1.0
    )
    wtf_ratio = min(1.0, total_window_area_m2 / max(1.0, total_net_m2))
    est_cost = round(footprint_m2 * 1450.0 + door_count * 650.0 + window_count * 520.0, 2)
    raw_score = (
        area_accuracy * 32.0
        + compactness * 23.0
        + adj_ratio * 25.0
        + daylight_ratio * 20.0
        - error_count * 40.0
    )
    score = max(0.0, min(100.0, round(raw_score, 1)))

    return LayoutCandidateMetrics(
        geometry_valid=error_count == 0,
        error_count=error_count,
        warning_count=warning_count,
        room_count=len(boxes),
        total_net_area_m2=round(total_net_m2, 2),
        footprint_area_m2=round(footprint_m2, 2),
        compactness_ratio=round(compactness, 3),
        area_accuracy_score=round(area_accuracy, 3),
        adjacency_satisfaction=round(adj_ratio, 3),
        daylight_access_ratio=round(daylight_ratio, 3),
        window_to_floor_ratio=round(wtf_ratio, 3),
        estimated_cost_usd=est_cost,
        overall_score=score,
    )


def boxes_to_cbm_candidate(
    base_model: BuildingModel,
    *,
    level_id: str,
    boxes: list[SolvedRoomBox],
    brief: DesignBrief,
    strategy: SolverStrategy,
    seed: int,
    repair_attempts: int = 0,
) -> tuple[BuildingModel, ChangeSet, CandidateProposal]:
    """Convert solved room rectangles into a planar-valid CBM candidate, ChangeSet & metrics."""
    xs = sorted({b.x_mm for b in boxes} | {b.x_mm + b.width_mm for b in boxes})
    ys = sorted({b.y_mm for b in boxes} | {b.y_mm + b.depth_mm for b in boxes})

    kept_wall_ids = {k for k, v in base_model.walls.items() if v.level_id != level_id}
    joints, walls, shared_walls, exterior_walls = _build_wall_grid(base_model, level_id, boxes, xs, ys)
    doors, windows, connected_pairs, rooms_with_daylight, total_win_m2 = _place_openings(
        base_model, kept_wall_ids, boxes, shared_walls, exterior_walls
    )

    rooms: dict[str, Room] = {k: v for k, v in base_model.rooms.items() if v.level_id != level_id}
    for b in boxes:
        rid = new_id(EntityKind.ROOM)
        rooms[rid] = Room(
            id=rid,
            level_id=level_id,
            name=b.name,
            function=b.function,
            boundary_mode=RoomBoundaryMode.WALLS,
            anchor=Point2D(x=b.x_mm + b.width_mm // 2, y=b.y_mm + b.depth_mm // 2),
        )

    data = base_model.model_dump(mode="json")
    data["wall_joints"] = {k: v.model_dump(mode="json") for k, v in joints.items()}
    data["walls"] = {k: v.model_dump(mode="json") for k, v in walls.items()}
    data["doors"] = {k: v.model_dump(mode="json") for k, v in doors.items()}
    data["windows"] = {k: v.model_dump(mode="json") for k, v in windows.items()}
    data["rooms"] = {k: v.model_dump(mode="json") for k, v in rooms.items()}
    candidate = BuildingModel.model_validate(data)

    derived = derive(candidate)
    report = validate_geometry(candidate, derived=derived)
    changeset = make_changeset(
        base_model,
        candidate,
        changeset_id=f"ai-{strategy.name}-{seed}",
        summary=f"AI Layout: {strategy.title}",
        command_type="ai.generate_layout",
    )

    dl = derived.levels.get(level_id)
    total_net_m2 = sum(rt.area_m2 for rt in dl.rooms.values()) if dl else sum(b.area_m2 for b in boxes)
    metrics = _compute_candidate_metrics(
        boxes=boxes,
        brief=brief,
        xs=xs,
        ys=ys,
        total_net_m2=total_net_m2,
        door_count=len(doors),
        window_count=len(windows),
        connected_pairs=connected_pairs,
        rooms_with_daylight=rooms_with_daylight,
        total_window_area_m2=total_win_m2,
        error_count=len(report.errors),
        warning_count=len(report.warnings),
    )

    proposal = CandidateProposal(
        proposal_key=f"{strategy.name}-s{seed}",
        title=strategy.title,
        strategy=strategy.name,
        seed=seed,
        rationale=(
            f"Generated {len(boxes)} connected rooms ({metrics.total_net_area_m2:.1f} m² net across "
            f"{metrics.footprint_area_m2:.1f} m² footprint) via deterministic layout optimization "
            f"(compactness {metrics.compactness_ratio * 100:.0f}%, adjacency "
            f"{metrics.adjacency_satisfaction * 100:.0f}%, "
            f"daylight {metrics.daylight_access_ratio * 100:.0f}%)."
        ),
        advisory_notice=MANDATED_ADVISORY_NOTICE,
        metrics=metrics,
        rooms=boxes,
        changeset=changeset.model_dump(mode="json"),
        validation_issues=[
            {
                "code": i.code.value,
                "severity": i.severity.value,
                "entity_id": i.entity_id,
                "message": i.message,
            }
            for i in report.issues
        ],
        repair_attempts=repair_attempts,
    )
    return candidate, changeset, proposal


def generate_layout_candidates(
    base_model: BuildingModel,
    *,
    level_id: str,
    brief: DesignBrief,
    num_candidates: int = 3,
    base_seed: int = 42,
    max_repair_attempts: int = 3,
) -> list[CandidateProposal]:
    """Generate N diverse, validated architectural layout candidates with bounded infeasibility repair."""
    envelope = _buildable_bbox_mm(base_model)
    env_area_m2 = ((envelope[2] - envelope[0]) * (envelope[3] - envelope[1])) / 1_000_000.0
    req_area_m2 = sum(r.target_area_m2 for r in brief.rooms)
    initial_scale = min(1.0, (env_area_m2 * 0.88) / max(1.0, req_area_m2))

    proposals: list[CandidateProposal] = []
    count = max(1, min(len(STRATEGIES), num_candidates))

    for idx in range(count):
        strategy = STRATEGIES[idx]
        seed = base_seed + idx * 17
        scale = initial_scale
        last_err: Exception | None = None

        for attempt in range(max_repair_attempts):
            try:
                boxes = solve_layout_boxes(
                    brief,
                    envelope,
                    strategy=strategy,
                    seed=seed + attempt,
                    scale_factor=scale,
                )
                _cand, _cs, proposal = boxes_to_cbm_candidate(
                    base_model,
                    level_id=level_id,
                    boxes=boxes,
                    brief=brief,
                    strategy=strategy,
                    seed=seed + attempt,
                    repair_attempts=attempt,
                )
                if proposal.metrics.geometry_valid:
                    proposals.append(proposal)
                    break
                scale *= 0.90
            except SolverInfeasibleError as exc:
                last_err = exc
                scale *= 0.85
        else:
            if last_err is not None and not proposals:
                raise last_err

    proposals.sort(key=lambda p: p.metrics.overall_score, reverse=True)
    return proposals


def default_program_rooms(
    bedrooms: int, bathrooms: int, *, include_study: bool = False
) -> list[RoomRequirement]:
    """Build a realistic baseline architectural room list for natural-language extraction."""
    rooms: list[RoomRequirement] = [
        RoomRequirement(
            name="Living Room",
            function=RoomFunction.LIVING,
            target_area_m2=24.0,
            min_width_mm=3600,
            min_depth_mm=3600,
            requires_exterior_wall=True,
            zone="public",
        ),
        RoomRequirement(
            name="Kitchen",
            function=RoomFunction.KITCHEN,
            target_area_m2=12.0,
            min_width_mm=2600,
            min_depth_mm=2600,
            requires_exterior_wall=True,
            zone="service",
        ),
        RoomRequirement(
            name="Dining",
            function=RoomFunction.DINING,
            target_area_m2=12.0,
            min_width_mm=2600,
            min_depth_mm=2600,
            requires_exterior_wall=True,
            zone="public",
        ),
    ]
    for i in range(1, bedrooms + 1):
        rooms.append(
            RoomRequirement(
                name="Master Bedroom" if i == 1 else f"Bedroom {i}",
                function=RoomFunction.BEDROOM,
                target_area_m2=16.0 if i == 1 else 13.0,
                min_width_mm=3000,
                min_depth_mm=3000,
                requires_exterior_wall=True,
                zone="private",
            )
        )
    for i in range(1, bathrooms + 1):
        rooms.append(
            RoomRequirement(
                name=f"Bathroom {i}",
                function=RoomFunction.BATHROOM,
                target_area_m2=5.5,
                min_width_mm=1800,
                min_depth_mm=2000,
                requires_exterior_wall=False,
                zone="service",
            )
        )
    if include_study:
        rooms.append(
            RoomRequirement(
                name="Study",
                function=RoomFunction.STUDY,
                target_area_m2=10.0,
                min_width_mm=2400,
                min_depth_mm=2400,
                requires_exterior_wall=True,
                zone="private",
            )
        )
    return rooms
