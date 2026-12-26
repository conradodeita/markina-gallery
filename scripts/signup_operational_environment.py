"""Exact environment delta for the protected tenant signup configuration change."""

API_FLAGS = frozenset({
    "PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED",
    "PHOTOGRAPHER_SIGNUP_EMAIL_DELIVERY_ENABLED",
    "PHOTOGRAPHER_EMAIL_RECOVERY_PRODUCTION_ENABLED",
    "PHOTOGRAPHER_SIGNUP_RETENTION_ENABLED",
})
WORKER_FLAGS = frozenset({"PHOTOGRAPHER_SIGNUP_RETENTION_ENABLED"})


def signup_environment(role: str, entries: list[str]) -> list[str]:
    """Enable only the approved flags for the selected service."""
    flags = {"api": API_FLAGS, "worker": WORKER_FLAGS}.get(role)
    if flags is None:
        raise ValueError("signup_service_outside_scope")
    updated = []
    seen = set()
    for entry in entries:
        name, separator, value = entry.partition("=")
        if name not in flags:
            updated.append(entry)
            continue
        if name in seen or not separator or value.strip().lower() not in {"", "false", "true"}:
            raise ValueError("signup_flag_baseline_invalid")
        seen.add(name)
        updated.append(f"{name}=true")
    updated.extend(f"{name}=true" for name in sorted(flags - seen))
    return updated
