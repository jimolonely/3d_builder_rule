"""SolidCraft 适配器（TODO）。

契约与 FreeCAD 适配层相同：把真实几何投影成 `lib/core` 要的数据，
不在这里重复判据。

需要实现：
- `project_part(shape) -> dict`：bbox / solids / volume / thin_faces
- `interference(a, b) -> float`：两件共同体积 mm³
- `best_orientation(shape) -> dict`
- 原语落几何：`lib/fc3d/primitives.py` 的等价实现（可复用同一份参数表）

在做完之前，任何"支持 SolidCraft"的说法都是假的。
"""

TODO = "SolidCraft adapter not implemented"


def project_part(shape):
    raise NotImplementedError(TODO)


def interference(a, b):
    raise NotImplementedError(TODO)


def best_orientation(shape):
    raise NotImplementedError(TODO)