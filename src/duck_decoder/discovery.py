from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class DiscoveryResult:
    paths: list[Path]
    ignored: int


def discover_inputs(inputs: Iterable[Path]) -> DiscoveryResult:
    found: dict[str, Path] = {}
    ignored = 0
    for raw in inputs:
        path = Path(raw)
        candidates = path.rglob("*") if path.is_dir() else [path]
        for candidate in candidates:
            if not candidate.is_file():
                continue
            if candidate.suffix.lower() != ".png":
                ignored += 1
                continue
            resolved = candidate.resolve()
            found[str(resolved).casefold()] = resolved
    paths = sorted(found.values(), key=lambda item: str(item).casefold())
    return DiscoveryResult(paths, ignored)


def discover_pngs(inputs: Iterable[Path]) -> list[Path]:
    return discover_inputs(inputs).paths
