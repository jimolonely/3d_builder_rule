"""SolidCraft 适配器。

契约与 FreeCAD 适配层相同：把真实几何投影成 `lib/core` 要的数据，
不在这里重复判据。

    from solidcraft import primitives as P, gates
    from solidcraft.geom import Shape

    base = Shape.box(100, 80, 50, origin=(-50, -40, 0), body="base")
    base = P.heat_insert_boss((0, 0, 50), "+Z").apply(base)
    report = gates.gate2({"base": base})

单独投影 / 求交 / 朝向：

    project_part(shape)      -> {bbox, size, solids, volume_cm3, thin_faces}
    interference(a, b)       -> 共同体积 mm³
    best_orientation(shape)  -> {overhang_mm2, bed_mm2, height_mm, rotation}

需要本机 `solidcraft-cli`（桌面版自带）。几何用命令脚本重建，判据仍来自
`lib/core`；没有第二套阈值。
"""

from . import primitives  # noqa: F401
from .analysis import best_orientation, interference, project_part
from .backend import Backend, SolidCraftError, SolidCraftUnavailable, available
from .geom import Cylinder, Cone, Difference, Feature, OrientedBox, Shape

__all__ = [
    "Backend",
    "Cylinder",
    "Cone",
    "Difference",
    "Feature",
    "OrientedBox",
    "Shape",
    "SolidCraftError",
    "SolidCraftUnavailable",
    "available",
    "best_orientation",
    "interference",
    "primitives",
    "project_part",
]
