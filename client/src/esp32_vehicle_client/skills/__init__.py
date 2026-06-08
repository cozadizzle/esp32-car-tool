"""Skills package. Full engine with SKILL.md loader/invoker (Grok-inspired).
See engine.py for discover_and_load, invoke.
"""
from .engine import register, invoke, discover_and_load, list_skills, Skill, register_action

__all__ = ["register", "invoke", "discover_and_load", "list_skills", "Skill", "register_action"]
