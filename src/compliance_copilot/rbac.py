"""Role-based retrieval filtering. Applied BEFORE ranking, so restricted text never reaches the LLM."""
from .config import CLEARANCE, ROLES


def allowed(role: str, chunk_clearance: str) -> bool:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}; choose from {list(ROLES)}")
    return CLEARANCE[chunk_clearance] <= ROLES[role]


def filter_indices(chunks: list[dict], role: str) -> list[int]:
    return [i for i, c in enumerate(chunks) if allowed(role, c["clearance"])]
