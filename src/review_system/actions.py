"""Stable logical roles; the configured registry determines their numeric action IDs."""

from enum import StrEnum


class AgentRole(StrEnum):
    RETRIEVAL = "retrieval"
    SUMMARY = "summary"
    VERIFICATION = "verification"
    WRITING = "writing"


class AgentTier(StrEnum):
    WEAK = "weak"
    STRONG = "strong"


def dispatch(name: str) -> tuple[AgentRole, AgentTier]:
    role, tier = name.split(".")
    return AgentRole(role), AgentTier(tier)
