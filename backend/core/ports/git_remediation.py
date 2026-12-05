"""Draft-only Git remediation boundary; implementations cannot grant approval."""

from typing import Any, Mapping, Protocol, Sequence


class GitRemediation(Protocol):
    def draft_revert(
        self,
        incident: Mapping[str, Any],
        revisions: Sequence[Mapping[str, Any]],
        approval_roles: Sequence[str],
    ) -> dict[str, Any] | None: ...
