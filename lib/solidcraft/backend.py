"""调用本机 `solidcraft-cli`：跑命令脚本、量体积、导快照。

只用标准库（subprocess/json/tempfile），不 import SolidCraft 的 Python 绑定。
所有阈值仍由 `lib/core` 决定；这里只负责把几何变成数字。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path


class SolidCraftError(RuntimeError):
    """solidcraft-cli 返回非零，或输出无法解析。"""


class SolidCraftUnavailable(SolidCraftError):
    """本机没有 solidcraft-cli。"""


def cli_path() -> str | None:
    return shutil.which("solidcraft-cli") or shutil.which("solidcraft")


def available() -> bool:
    return cli_path() is not None


class Backend:
    """一个临时工作目录 + 结果缓存。"""

    def __init__(self, cli: str | None = None, workdir: str | None = None,
                 timeout: float = 120.0, keep_files: bool = False):
        self.cli = cli or cli_path()
        if not self.cli:
            raise SolidCraftUnavailable(
                "找不到 solidcraft-cli；装 SolidCraft 或把它放进 PATH")
        self._timeout = timeout
        self._keep = keep_files
        self._tmp = None
        self._root = Path(workdir) if workdir else None
        if self._root is None:
            self._tmp = tempfile.TemporaryDirectory(prefix="3d-builder-sc-")
            self._root = Path(self._tmp.name)
        self._root.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, object] = {}
        self._counter = 0

    # -- 进程 ---------------------------------------------------------
    def _run(self, args: list[str], what: str) -> str:
        try:
            proc = subprocess.run(
                [self.cli, *args], capture_output=True, text=True,
                timeout=self._timeout, cwd=self._root,
            )
        except subprocess.TimeoutExpired as exc:
            raise SolidCraftError(f"{what} 超时（{self._timeout:.0f}s）") from exc
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            raise SolidCraftError(f"{what} 失败（exit {proc.returncode}）: {detail}")
        return proc.stdout

    def _new_path(self, suffix: str) -> Path:
        self._counter += 1
        return self._root / f"sc{self._counter:05d}{suffix}"

    @staticmethod
    def _key(script: dict, kind: str) -> str:
        raw = json.dumps(script, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False)
        return kind + ":" + hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _script_file(self, script: dict) -> Path:
        raw = json.dumps(script, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False)
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
        path = self._root / f"script-{digest}.json"
        if not path.exists():
            path.write_text(json.dumps(script, ensure_ascii=False, indent=1),
                            encoding="utf-8")
        return path

    def _read_json(self, path: Path) -> object:
        if not path.exists():
            raise SolidCraftError(f"solidcraft-cli 没有写出 {path.name}")
        return json.loads(path.read_text(encoding="utf-8"))

    # -- 测量 ---------------------------------------------------------
    def eval(self, script: dict) -> dict:
        """建一遍并返回 `measure` 结构（bodies/total）。"""
        key = self._key(script, "eval")
        if key in self._cache:
            return self._cache[key]  # type: ignore[return-value]
        src = self._script_file(script)
        out = self._new_path(".json")
        self._run(["eval", str(src), "--json-out", str(out), "--quiet"],
                  "eval")
        data = self._read_json(out)
        if not isinstance(data, dict):
            raise SolidCraftError("eval 输出不是测量对象")
        self._cache[key] = data
        return data

    def results(self, script: dict) -> list[dict]:
        """跑一遍并返回每一步的返回值。"""
        key = self._key(script, "results")
        if key in self._cache:
            return self._cache[key]  # type: ignore[return-value]
        src = self._script_file(script)
        out = self._new_path(".json")
        self._run(["run", str(src), "--results", "--json-out", str(out),
                   "--quiet"], "run --results")
        data = self._read_json(out)
        if not isinstance(data, list):
            raise SolidCraftError("run --results 输出不是步骤数组")
        self._cache[key] = data
        return data

    def save(self, script: dict) -> Path:
        key = self._key(script, "save")
        if key in self._cache:
            return self._cache[key]  # type: ignore[return-value]
        src = self._script_file(script)
        design = self._new_path(".sc")
        self._run(["run", str(src), "--save", str(design), "--quiet"], "save")
        self._cache[key] = design
        return design

    def design_script(self, path: str | Path) -> dict:
        """把已保存的 .sc 转成可重放的命令脚本。"""
        src = Path(path).resolve()
        if not src.exists():
            raise SolidCraftError(f"设计文件不存在: {src}")
        out = self._new_path(".json")
        self._run(["script", str(src), "--out", str(out)], "script")
        data = self._read_json(out)
        if not isinstance(data, dict) or "commands" not in data:
            raise SolidCraftError("script 输出不是命令脚本")
        return data

    def snapshot(self, script: dict, relative_tolerance: float = 2e-4) -> dict:
        """导出交换快照：焊接网格 + 命名面/边，供 `analysis.py` 用。"""
        key = self._key(script, f"snapshot:{relative_tolerance}")
        if key in self._cache:
            return self._cache[key]  # type: ignore[return-value]
        design = self.save(script)
        out = self._new_path(".snapshot.json")
        self._run(["export-snapshot", str(design), "--out", str(out),
                   "--relative-tolerance", str(relative_tolerance)],
                  "export-snapshot")
        data = self._read_json(out)
        if not isinstance(data, dict):
            raise SolidCraftError("export-snapshot 输出不是对象")
        self._cache[key] = data
        return data

    def overhang(self, script: dict, bodies: list[str],
                 directions: list[tuple[float, float, float]],
                 angle: float = 45.0) -> dict[tuple[str, tuple], dict]:
        """对每个 body × direction 调 `inspect.overhang.report`。"""
        run = {"commands": list(script["commands"])}
        keys: list[tuple[str, tuple]] = []
        for body in bodies:
            for d in directions:
                dd = tuple(float(v) for v in d)
                keys.append((body, dd))
                run["commands"].append({"command": "inspect.overhang.report",
                                        "params": {"body": body,
                                                   "direction": list(dd),
                                                   "angle": angle}})
        results = self.results(run)
        reports = results[-len(keys):]
        if len(reports) != len(keys):
            raise SolidCraftError("overhang 报告数量不匹配")
        return dict(zip(keys, reports))

    def close(self) -> None:
        if self._tmp is not None and not self._keep:
            self._tmp.cleanup()
            self._tmp = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
