from dataclasses import dataclass
from pathlib import Path

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
SKILLS_PATH = CONFIG_DIR / "skills.yaml"
AGENTS_PATH = CONFIG_DIR / "agents.yaml"


@dataclass
class AgentRunResult:
    agent_name: str
    status: str
    output: object
    reason: str = ""


def load_yaml(path):
    with open(path, "r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def load_skills():
    return load_yaml(SKILLS_PATH).get("skills", {})


def load_agents():
    return load_yaml(AGENTS_PATH).get("agents", {})


def get_skill(skill_name):
    skills = load_skills()
    if skill_name not in skills:
        raise KeyError(f"Skill not configured: {skill_name}")
    return skills[skill_name]


def get_agent(agent_name):
    agents = load_agents()
    if agent_name not in agents:
        raise KeyError(f"Agent not configured: {agent_name}")
    return agents[agent_name]


def build_skill_instruction_text(skill_name):
    skill = get_skill(skill_name)
    instructions = "\n".join([f"- {item}" for item in skill.get("instructions", [])])
    return (
        f"Skill goal: {skill.get('goal', '')}\n"
        f"Success condition: {skill.get('success_condition', '')}\n"
        f"Blocked condition: {skill.get('blocked_condition', '')}\n"
        "Instructions:\n"
        f"{instructions}"
    )


def build_agent_prompt(agent_name, skill_name, user_query, language, kb_context):
    agent = get_agent(agent_name)
    skill_text = build_skill_instruction_text(skill_name)
    return (
        f"Agent goal: {agent.get('goal', '')}\n"
        f"Agent graceful exit: {agent.get('graceful_exit', '')}\n\n"
        f"{skill_text}\n\n"
        f"User asked: {user_query}\n\n"
        f"Relevant knowledge base context:\n{kb_context}\n\n"
        f"Respond in {language}."
    )


def achieved(agent_name, output, reason="Goal achieved."):
    return AgentRunResult(
        agent_name=agent_name,
        status="achieved",
        output=output,
        reason=reason,
    )


def blocked(agent_name, output, reason="Goal could not be achieved."):
    return AgentRunResult(
        agent_name=agent_name,
        status="blocked",
        output=output,
        reason=reason,
    )
