"""Deterministic pure-Python Vector Architectural Drawing Sheet PDF 1.4 generator.

Produces a standards-compliant A3 landscape PDF (1190 x 842 pt) with scaled
floor-plan vector geometry, room area schedule, and a formal architectural
title block with approval status stamp.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import date

from archon_cbm import BuildingModel
from archon_cbm.entities import WallKind
from archon_geometry import DerivedModel, derive


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _draw_text(
    cmds: list[str], x: float, y: float, text: str, *, size: float = 9.0, bold: bool = False
) -> None:
    font = "/F2" if bold else "/F1"
    cmds.append(f"BT {font} {size:.1f} Tf 1 0 0 1 {x:.2f} {y:.2f} Tm ({_pdf_escape(text)}) Tj ET")


def _build_pdf_document(stream_body: str) -> bytes:
    stream_bytes = stream_body.encode("latin-1", errors="replace")
    objects: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 1190 842] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >> endobj\n",
        (
            f"6 0 obj << /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


def _draw_plan_geometry(
    cmds: list[str],
    model: BuildingModel,
    dm: DerivedModel,
    target_level: str,
    *,
    px: Callable[[float], float],
    py: Callable[[float], float],
    scale: float,
) -> None:
    for wall in model.walls.values():
        if wall.level_id != target_level:
            continue
        ja = model.wall_joints.get(wall.start_joint_id)
        jb = model.wall_joints.get(wall.end_joint_id)
        if not (ja and jb):
            continue
        lw = max(1.2, wall.thickness_mm * scale)
        rgb = "0.08 0.12 0.18" if wall.kind is WallKind.EXTERIOR else "0.32 0.38 0.46"
        cmds.append(f"{rgb} RG {lw:.2f} w")
        cmds.append(
            f"{px(ja.position.x):.2f} {py(ja.position.y):.2f} m "
            f"{px(jb.position.x):.2f} {py(jb.position.y):.2f} l S"
        )

    for win in model.windows.values():
        host = model.walls.get(win.wall_id)
        if not host or host.level_id != target_level:
            continue
        ja = model.wall_joints.get(host.start_joint_id)
        jb = model.wall_joints.get(host.end_joint_id)
        if not (ja and jb):
            continue
        dx, dy = float(jb.position.x - ja.position.x), float(jb.position.y - ja.position.y)
        length = math.hypot(dx, dy)
        if length <= 1e-6:
            continue
        ux, uy = dx / length, dy / length
        s_d = win.center_offset_mm - win.width_mm / 2.0
        e_d = win.center_offset_mm + win.width_mm / 2.0
        cmds.append("0.05 0.55 0.85 RG 2.2 w")
        cmds.append(
            f"{px(ja.position.x + ux * s_d):.2f} {py(ja.position.y + uy * s_d):.2f} m "
            f"{px(ja.position.x + ux * e_d):.2f} {py(ja.position.y + uy * e_d):.2f} l S"
        )

    dl = dm.levels.get(target_level)
    cmds.append("0.10 0.15 0.22 rg")
    for room in model.rooms.values():
        if room.level_id != target_level:
            continue
        area = dl.rooms[room.id].area_m2 if (dl and room.id in dl.rooms) else 0.0
        if room.anchor is not None:
            rx, ry = px(room.anchor.x), py(room.anchor.y)
        elif room.boundary is not None and room.boundary.outer:
            pts = room.boundary.outer
            rx = px(sum(p.x for p in pts) / len(pts))
            ry = py(sum(p.y for p in pts) / len(pts))
        else:
            continue
        _draw_text(cmds, rx - 22.0, ry + 4.0, room.name[:20], size=8.5, bold=True)
        _draw_text(cmds, rx - 18.0, ry - 7.0, f"{area:.1f} m2", size=7.5)


def _draw_title_block(
    cmds: list[str],
    model: BuildingModel,
    dm: DerivedModel,
    target_level: str | None,
    *,
    project_name: str,
    sheet_number: str,
    approval_status: str,
) -> None:
    level_name = model.levels[target_level].name if target_level and target_level in model.levels else "Plan"
    cmds.append("0.08 0.12 0.18 rg")
    _draw_text(cmds, 938, 785, "ARCHON AI ARCHITECTURE STUDIO", size=10.5, bold=True)
    _draw_text(cmds, 938, 768, f"PROJECT: {project_name[:28]}", size=8.5, bold=True)
    _draw_text(cmds, 938, 753, f"MODEL: {model.metadata.name[:30]}", size=8.0)
    _draw_text(cmds, 938, 738, f"LEVEL: {level_name}  |  REV: {model.revision}", size=8.0)
    _draw_text(cmds, 938, 723, f"SHEET: {sheet_number}  |  DATE: {date.today().isoformat()}", size=8.0)

    cmds.append("0.72 0.18 0.18 rg")
    _draw_text(cmds, 938, 695, approval_status[:34], size=8.0, bold=True)

    cmds.append("0.10 0.14 0.20 rg")
    _draw_text(cmds, 938, 660, "ROOM AREA SCHEDULE", size=9.0, bold=True)
    y_cursor = 642.0
    total_area = 0.0
    dl = dm.levels.get(target_level) if target_level else None
    for room in sorted(
        (r for r in model.rooms.values() if r.level_id == target_level),
        key=lambda r: r.name,
    )[:24]:
        area = dl.rooms[room.id].area_m2 if (dl and room.id in dl.rooms) else 0.0
        total_area += area
        _draw_text(cmds, 938, y_cursor, f"{room.name[:20]:<20} {area:>6.1f} m2", size=7.8)
        y_cursor -= 13.0
    _draw_text(
        cmds, 938, max(80.0, y_cursor - 8.0), f"TOTAL NET AREA: {total_area:.1f} m2", size=8.5, bold=True
    )
    _draw_text(
        cmds,
        938,
        52,
        f"WALLS: {len(model.walls)}  DOORS: {len(model.doors)}  WIN: {len(model.windows)}",
        size=7.5,
    )


def export_model_to_pdf_sheet(
    model: BuildingModel,
    *,
    level_id: str | None = None,
    project_name: str = "ARCHON AI Project",
    sheet_number: str = "A-101",
    approval_status: str = "PRELIMINARY - NOT FOR CONSTRUCTION",
    derived: DerivedModel | None = None,
) -> bytes:
    """Render an A3 landscape architectural drawing sheet PDF directly from CBM."""
    dm = derived or derive(model)
    sorted_levels = sorted(model.levels.values(), key=lambda lv: lv.index)
    target_level = level_id or (sorted_levels[0].id if sorted_levels else None)

    cmds: list[str] = [
        "0.15 0.18 0.24 RG 1.2 w 24 24 1142 794 re S",
        "0.3 0.35 0.42 RG 0.6 w 32 32 885 778 re S",
        "0.15 0.18 0.24 RG 0.9 w 925 32 233 778 re S",
    ]

    xs = [float(p.x) for p in model.site.plot.boundary.outer]
    ys = [float(p.y) for p in model.site.plot.boundary.outer]
    for j in model.wall_joints.values():
        if target_level is None or j.level_id == target_level:
            xs.append(float(j.position.x))
            ys.append(float(j.position.y))
    min_x, max_x = (min(xs), max(xs)) if xs else (0.0, 10000.0)
    min_y, max_y = (min(ys), max(ys)) if ys else (0.0, 10000.0)
    span_x, span_y = max(1000.0, max_x - min_x), max(1000.0, max_y - min_y)

    frame_w, frame_h = 810.0, 690.0
    scale = min(frame_w / span_x, frame_h / span_y)
    ox = 70.0 + (frame_w - span_x * scale) / 2.0 - min_x * scale
    oy = 80.0 + (frame_h - span_y * scale) / 2.0 - min_y * scale

    def px(wx: float) -> float:
        return ox + wx * scale

    def py(wy: float) -> float:
        return oy + wy * scale

    plot_pts = model.site.plot.boundary.outer
    if len(plot_pts) >= 3:
        cmds.append("0.55 0.60 0.68 RG 0.7 w [4 3] 0 d")
        cmds.append(f"{px(plot_pts[0].x):.2f} {py(plot_pts[0].y):.2f} m")
        for p in plot_pts[1:]:
            cmds.append(f"{px(p.x):.2f} {py(p.y):.2f} l")
        cmds.append("s [] 0 d")

    if target_level:
        _draw_plan_geometry(cmds, model, dm, target_level, px=px, py=py, scale=scale)

    _draw_title_block(
        cmds,
        model,
        dm,
        target_level,
        project_name=project_name,
        sheet_number=sheet_number,
        approval_status=approval_status,
    )
    return _build_pdf_document("\n".join(cmds))
