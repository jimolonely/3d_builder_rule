"""门 2 的 SolidCraft 适配层：投影后交给 `lib/core/gate2`。"""

from __future__ import annotations

from core import gate2 as shared

from . import analysis
from .backend import Backend
from .geom import Shape


def thin_faces(shape: Shape, r_min: float = 0.35,
               backend: Backend | None = None) -> list[dict]:
    return analysis.thin_faces(shape, r_min=r_min, backend=backend)


def overhang_area(shape: Shape, down=(0, 0, -1),
                  backend: Backend | None = None) -> float:
    return analysis.overhang_area(shape, down=down, backend=backend)


def best_orientation(shape: Shape, backend: Backend | None = None) -> dict:
    return analysis.best_orientation(shape, backend=backend)


def orientation_report(objects: dict, backend: Backend | None = None) -> dict:
    return analysis.orientation_report(objects, backend=backend)


def gate2(objects: dict, pairs: list[tuple[str, str]] | None = None,
          r_min: float = 0.35, backend: Backend | None = None) -> dict:
    """与 `lib/fc3d/gates.gate2` 同输入、同输出、同判据。"""
    be = backend or analysis.default_backend()
    parts = analysis.project_parts(objects, r_min=r_min, backend=be)

    interferences = []
    for a, b in pairs or []:
        if a not in objects or b not in objects:
            continue
        interferences.append((a, b, analysis.interference(objects[a],
                                                          objects[b],
                                                          backend=be)))

    orientations = analysis.best_orientations(objects, backend=be)
    return shared.build_report(parts, interferences, orientations, r_min)
