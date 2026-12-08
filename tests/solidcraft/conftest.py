"""让 `lib/` 进入 sys.path：solidcraft 包内部按 `from core...` 导入。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))
