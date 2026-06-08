"""
Skills engine: load/invoke SKILL.md (frontmatter + steps) for vehicle workflows.
Inspired by Grok TUI skills. Discovers from packaged data + source.
Ties to device actions + local analysis guidance. Phase 1 completion item.
"""
from __future__ import annotations
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Any, Dict, List, Optional
from importlib import resources

try:
    from importlib.resources import files  # py>=3.9
except ImportError:
    files = None  # fallback


@dataclass
class Skill:
    name: str
    description: str = ""
    when_to_use: str = ""
    user_invocable: bool = True
    steps: List[str] = field(default_factory=list)
    raw_body: str = ""
    path: Optional[str] = None


_REGISTRY: Dict[str, Skill] = {}
_ACTION_MAP: Dict[str, Callable] = {}  # optional device-tied actions


def register(name: str, skill: Skill) -> None:
    _REGISTRY[name] = skill


def register_action(name: str, fn: Callable) -> None:
    """Register a callable for a skill step prefix, e.g. device orchestrations."""
    _ACTION_MAP[name] = fn


def invoke(name: str, *a: Any, **k: Any) -> Any:
    """Invoke a skill by name. If device/app context passed in k, can drive actions."""
    if name not in _REGISTRY:
        raise KeyError(f"no skill {name}")
    skill = _REGISTRY[name]
    device = k.get("device")
    traffic = k.get("traffic")  # for writing guidance
    context = k.get("context", {})
    return _execute_skill(skill, device=device, traffic=traffic, context=context)


def _execute_skill(skill: Skill, device: Any = None, traffic: Any = None, context: dict = None) -> str:
    """Core: print/run the workflow. For known prefixes, call registered actions."""
    context = context or {}
    lines = [f"=== Skill: {skill.name} ===", skill.description]
    if skill.when_to_use:
        lines.append(f"When: {skill.when_to_use}")
    lines.append("Steps:")
    for i, step in enumerate(skill.steps, 1):
        lines.append(f"  {i}. {step}")
        # Tie to device: auto-orchestrate simple known prefixes if device present
        step_lower = step.lower()
        if device:
            if "/profile volvo" in step_lower or "profile volvo" in step_lower:
                # caller should have switched already; here just note
                pass
            if "/volvo" in step_lower:
                # If action registered, use it; else guidance
                if "volvo" in _ACTION_MAP:
                    try:
                        res = _ACTION_MAP["volvo"](device)
                        lines.append(f"     [auto] volvo_diagnostic_mode -> {res}")
                    except Exception as e:
                        lines.append(f"     [err] {e}")
            if "/start-bg-log" in step_lower:
                if "start-bg" in _ACTION_MAP:
                    try:
                        res = _ACTION_MAP["start-bg"](device)
                        lines.append(f"     [auto] start_bg_logging -> {res}")
                    except Exception as e:
                        lines.append(f"     [err] {e}")
            if "/feed" in step_lower:
                if "feed" in _ACTION_MAP:
                    n = 300
                    try:
                        res = _ACTION_MAP["feed"](device, n)
                        lines.append(f"     [auto] feed_logger({n}) -> {res}")
                    except Exception as e:
                        lines.append(f"     [err] {e}")
            if "/stop" in step_lower:
                if "stop" in _ACTION_MAP:
                    try:
                        res = _ACTION_MAP["stop"](device)
                        lines.append(f"     [auto] stop_logging -> {res}")
                    except Exception as e:
                        lines.append(f"     [err] {e}")
            if "/export" in step_lower:
                if "export" in _ACTION_MAP:
                    try:
                        res = _ACTION_MAP["export"](device)
                        lines.append(f"     [auto] export -> {res}")
                    except Exception as e:
                        lines.append(f"     [err] {e}")
    guidance = "\n".join(lines)
    if traffic:
        try:
            traffic.write(guidance)  # if richlog like
        except Exception:
            pass
    return guidance


def list_skills() -> List[str]:
    return sorted(_REGISTRY.keys())


def load_skill_md(path: str) -> Optional[Skill]:
    """Parse a SKILL.md with YAML-ish frontmatter (--- ... ---) + markdown body steps."""
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    name = os.path.basename(os.path.dirname(path)) or "unknown"
    desc = ""
    when = ""
    invocable = True
    steps: List[str] = []
    body = content
    # Frontmatter
    fm_match = re.search(r"---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if fm_match:
        fm = fm_match.group(1)
        body = content[fm_match.end():].strip()
        for line in fm.splitlines():
            line = line.strip()
            if line.startswith("name:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("description:"):
                desc = line.split(":", 1)[1].strip()
            elif line.startswith("when-to-use:"):
                when = line.split(":", 1)[1].strip()
            elif line.startswith("user-invocable:"):
                invocable = "true" in line.lower()
    # Extract numbered steps from body or content
    for line in body.splitlines():
        line = line.strip()
        if re.match(r"^\d+\.\s", line):
            steps.append(line)
    if not steps:
        # fallback any lines
        for line in body.splitlines():
            if line.strip():
                steps.append(line.strip())
    return Skill(name=name, description=desc, when_to_use=when, user_invocable=invocable, steps=steps, raw_body=body, path=path)


def discover_and_load(base_paths: Optional[List[str]] = None) -> int:
    """Discover SKILL.md under skills/ dirs (packaged + source). Returns count loaded."""
    loaded = 0
    candidates: List[str] = []
    if base_paths:
        candidates.extend(base_paths)
    # Packaged location (after pip -e or install)
    try:
        if files:
            pkg_root = files("esp32_vehicle_client")
            skills_pkg = pkg_root.joinpath("skills")
            # Try to resolve to fs path
            try:
                pkg_path = str(skills_pkg)
                if os.path.isdir(pkg_path):
                    candidates.append(pkg_path)
            except Exception:
                pass
    except Exception:
        pass
    # Source dev locations relative to this file (client/src/.../skills/engine.py -> client/skills , and sibling)
    here = os.path.dirname(__file__)
    candidates.extend([
        os.path.join(here, "..", "..", "..", "..", "skills"),  # client/skills when in src
        os.path.join(here, "skills"),  # inside package
        os.path.join(here, "..", "..", "skills"),  # fallback
    ])
    seen = set()
    for base in candidates:
        if not base or base in seen:
            continue
        seen.add(base)
        if not os.path.isdir(base):
            continue
        for entry in os.listdir(base):
            skill_dir = os.path.join(base, entry)
            md = os.path.join(skill_dir, "SKILL.md")
            if os.path.isfile(md):
                sk = load_skill_md(md)
                if sk:
                    register(sk.name, sk)
                    loaded += 1
    # Ensure builtins if nothing
    if not _REGISTRY:
        register("volvo-roof", Skill(name="volvo-roof", description="Volvo roof workflow", steps=["/profile volvo", "/volvo", "/start-bg-log"]))
        register("honda-pcm", Skill(name="honda-pcm", description="Honda PCM workflow", steps=["/profile honda", "/reconfig 500", "/start-bg-log"]))
        # capture-replay-to-device: the interactive what-if bench feature (ties real capture + notes -> replay/mods on bench for e.g. radio decoder RE)
        register("capture-replay", Skill(name="capture-replay-to-device", description="Capture real traffic (w/ notes), replay or subsets w/ what-if mods (fuzz/drop/delay/inject/signal via DBC) to bench-isolated module. Dry-run + audit + timeline diff.", steps=["/profile volvo", "/pull <captured-log>", "/bench-replay-with-mods <log> --dry-run --speed 1.0 --sig 0x672:RoofState=3", "/export txt  # modified sim", "Use device debug/monitor during replay; BENCH ONLY confirm; see CAN_BENCH_TESTING_PLAN.md"]))
    return loaded


# Auto-discover on import for convenience (app can call too)
discover_and_load()
