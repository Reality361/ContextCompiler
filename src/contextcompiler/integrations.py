"""Read optional ecosystem inputs without importing sibling applications."""

from pathlib import Path
import subprocess

from .bundle import read_json
from .ir import ContextError, relative_path
from .sources import safe_path


def changed_paths(root: Path) -> list[str]:
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(root),
             "status", "--porcelain=v1", "-z", "--no-renames",
             "--untracked-files=all", "--ignore-submodules=all"],
            capture_output=True, check=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ContextError("Could not read Git status for the input root") from exc
    return sorted(row[3:] for row in result.stdout.decode("utf-8").split("\x00") if row)


def routed_skills(report: Path, root: Path, skill_root: str) -> list[str]:
    relative_path(skill_root)
    value = read_json(report)
    ids = value.get("selected")
    if not isinstance(ids, list) or not all(isinstance(item, str) for item in ids):
        raise ContextError("SkillRouter JSON must contain a selected array of skill IDs")
    paths = []
    for identity in ids:
        if not identity or "/" in identity or "\\" in identity:
            raise ContextError("SkillRouter returned an invalid skill ID")
        path = relative_path(f"{skill_root}/{identity}/SKILL.md")
        if not safe_path(root, path).is_file():
            raise ContextError(f"Selected skill file does not exist: {path}")
        paths.append(path)
    return sorted(set(paths))


def skillcontract_checks(workspace: Path) -> dict:
    """Build a checks mapping for SkillContract's run function."""
    from skillcontract.runner import CheckResult

    from .bundle import verify

    def verify_bundle(context: dict) -> CheckResult:
        try:
            value = verify(safe_path(workspace, context["bundle"]))
        except (ValueError, OSError, KeyError) as exc:
            return CheckResult(False, str(exc))
        return CheckResult(True, f"Verified context bundle {value['run_id']}")

    return {"contextcompiler-verify": verify_bundle}
