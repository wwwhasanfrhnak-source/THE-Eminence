"""Display labels owned by the UI, extending core mappings safely."""

from electrocalc.core import projects as projects_module


_PROJECT_STATUS_FA = dict(projects_module.STATUS_FA)
_PROJECT_STATUS_FA.setdefault("completed", "تکمیل‌شده")
# Android-created rows use "planned" for the same stage core calls "planning".
_PROJECT_STATUS_FA.setdefault("planned", _PROJECT_STATUS_FA["planning"])


def project_status_fa(status):
    """Persian label for a project status without modifying core data."""
    if not status:
        return "—"
    return _PROJECT_STATUS_FA.get(status, status)
