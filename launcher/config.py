"""Reads services.toml into ServiceSpec values and diffs two lists of them."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Fields whose change requires restarting a running service (spec R16).
RESTART_FIELDS = ("cwd", "cmd", "port", "env")

_ALLOWED = {"name", "description", "cwd", "cmd", "port", "autostart", "url", "env"}


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class ServiceSpec:
    name: str
    cwd: str
    cmd: str
    port: int
    description: str = ""
    autostart: bool = True
    url: str = ""
    env: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    @property
    def link(self) -> str:
        return self.url or f"http://localhost:{self.port}/"


@dataclass
class ConfigDiff:
    added: list[ServiceSpec]
    removed: list[str]
    restart: list[ServiceSpec]
    meta_only: list[ServiceSpec]


def load(path: Path) -> list[ServiceSpec]:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"목록 파일이 없습니다: {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path.name} 문법 오류: {e}") from None

    entries = data.get("service", [])
    if not isinstance(entries, list):
        raise ConfigError("[[service]] 항목 배열이어야 합니다")

    specs: list[ServiceSpec] = []
    seen: set[str] = set()
    for i, raw in enumerate(entries, start=1):
        specs.append(_parse(raw, i, path.parent))
        if specs[-1].name in seen:
            raise ConfigError(f"서비스 이름이 중복됩니다: {specs[-1].name}")
        seen.add(specs[-1].name)
    return specs


def _parse(raw: dict, index: int, base: Path) -> ServiceSpec:
    where = f"{index}번째 [[service]]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where}: 표 형식이 아닙니다")
    name = raw.get("name")
    if isinstance(name, str) and name:
        where = f"서비스 '{name}'"
    unknown = set(raw) - _ALLOWED
    if unknown:
        raise ConfigError(f"{where}: 알 수 없는 필드 {sorted(unknown)}")

    def need(key: str, typ: type):
        if key not in raw:
            raise ConfigError(f"{where}: '{key}' 필드가 필요합니다")
        value = raw[key]
        if not isinstance(value, typ) or isinstance(value, bool) and typ is int:
            raise ConfigError(f"{where}: '{key}'의 형식이 맞지 않습니다")
        return value

    name = need("name", str).strip()
    if not name or any(c in name for c in '/\\:*?"<>|'):
        raise ConfigError(f"{where}: 이름에 쓸 수 없는 문자가 있습니다")
    port = need("port", int)
    if not 1 <= port <= 65535:
        raise ConfigError(f"{where}: 포트 범위가 아닙니다 ({port})")
    cmd = need("cmd", str).strip()
    if not cmd:
        raise ConfigError(f"{where}: 'cmd'가 비어 있습니다")
    cwd = Path(need("cwd", str))
    if not cwd.is_absolute():
        cwd = (base / cwd).resolve()

    env = raw.get("env", {})
    if not isinstance(env, dict) or not all(isinstance(v, (str, int)) for v in env.values()):
        raise ConfigError(f"{where}: 'env'는 문자열 값의 표여야 합니다")
    autostart = raw.get("autostart", True)
    if not isinstance(autostart, bool):
        raise ConfigError(f"{where}: 'autostart'는 true/false여야 합니다")

    return ServiceSpec(
        name=name,
        cwd=str(cwd),
        cmd=cmd,
        port=port,
        description=str(raw.get("description", "")),
        autostart=autostart,
        url=str(raw.get("url", "")),
        env=tuple(sorted((str(k), str(v)) for k, v in env.items())),
    )


def diff(old: list[ServiceSpec], new: list[ServiceSpec]) -> ConfigDiff:
    before = {s.name: s for s in old}
    after = {s.name: s for s in new}
    result = ConfigDiff(added=[], removed=[], restart=[], meta_only=[])
    for name, spec in after.items():
        prev = before.get(name)
        if prev is None:
            result.added.append(spec)
        elif any(getattr(prev, f) != getattr(spec, f) for f in RESTART_FIELDS):
            result.restart.append(spec)
        elif prev != spec:
            result.meta_only.append(spec)
    result.removed = [name for name in before if name not in after]
    return result
