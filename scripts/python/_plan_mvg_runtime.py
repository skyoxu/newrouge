"""Live module proxy shared by flat _plan_mvg_* helper modules."""

from __future__ import annotations

from typing import Any


class _LiveModuleProxy:
    """Resolve patchable plan_mvg symbols dynamically from plan_mvg.__dict__."""

    def __init__(self) -> None:
        super().__setattr__("_ns", {})

    def bind(self, namespace: dict[str, Any]) -> None:
        super().__setattr__("_ns", namespace)

    def _ensure_bound(self) -> dict[str, Any]:
        ns = super().__getattribute__("_ns")
        if not ns:
            import plan_mvg as _owner
            ns = _owner.__dict__
            super().__setattr__("_ns", ns)
        return ns

    def __getattr__(self, name: str) -> Any:
        return self._ensure_bound()[name]

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "_ns":
            super().__setattr__(name, value)
        else:
            self._ensure_bound()[name] = value


pm = _LiveModuleProxy()
