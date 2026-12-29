"""Carregador e validador de arquivos SKILL.md."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


@dataclass(frozen=True)
class SkillDefinition:
    name: str
    agent: str
    mcp_server: str
    human_gate: bool
    description: str
    body: str
    path: Path


def _parse_frontmatter(raw: str) -> tuple[Dict[str, str], str]:
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("SKILL.md sem cabeçalho YAML frontmatter")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError("Frontmatter YAML não fechado com ---")

    meta: Dict[str, str] = {}
    for line in lines[1:end_idx]:
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        meta[key.strip()] = val.strip()

    body = "\n".join(lines[end_idx + 1 :]).strip()
    return meta, body


def load_skills(skills_dir: Path | None = None) -> Dict[str, SkillDefinition]:
    base = skills_dir or (Path(__file__).resolve().parent / "skills")
    registry: Dict[str, SkillDefinition] = {}
    for skill_file in sorted(base.glob("*/SKILL.md")):
        meta, body = _parse_frontmatter(skill_file.read_text(encoding="utf-8"))
        required = ("name", "agent", "mcp_server", "description")
        missing = [k for k in required if not meta.get(k)]
        if missing:
            raise ValueError(f"{skill_file}: campos obrigatórios ausentes: {missing}")

        skill = SkillDefinition(
            name=meta["name"],
            agent=meta["agent"],
            mcp_server=meta["mcp_server"],
            human_gate=meta.get("human_gate", "true").lower() == "true",
            description=meta["description"],
            body=body,
            path=skill_file,
        )
        registry[skill.name] = skill
    return registry


def list_skill_summaries(skills_dir: Path | None = None) -> List[Dict[str, object]]:
    return [
        {
            "name": s.name,
            "agent": s.agent,
            "mcp_server": s.mcp_server,
            "human_gate": s.human_gate,
            "description": s.description,
        }
        for s in load_skills(skills_dir).values()
    ]
