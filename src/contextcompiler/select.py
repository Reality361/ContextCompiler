"""Select complete units under serialized and category budget constraints."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from .analysis import utility
from .ir import BudgetError, ContextError, DependencyError, IR, Transformation, Unit


@dataclass(slots=True)
class Selection:
    units: list[Unit]
    decisions: dict[str, dict]
    aliases: dict[str, str]


def deduplicate(ir: IR, enabled: bool) -> dict[str, str]:
    groups: dict[tuple, list[Unit]] = defaultdict(list)
    for unit in ir.units:
        # Identical code at distinct paths can have different import and runtime roles.
        if unit.kind == "reference" and not unit.mandatory:
            groups[(unit.content_hash, unit.trust, tuple(unit.dependencies))].append(unit)
    aliases = {}
    if enabled:
        for units in groups.values():
            ordered = sorted(units, key=lambda u: (-utility(u), u.path, u.id))
            for duplicate in ordered[1:]:
                aliases[duplicate.id] = ordered[0].id
                duplicate.transformations.append(Transformation(
                    "exact_duplicate", False, ordered[0].id))
    return aliases


def select(
    ir: IR, measure: Callable[[list[Unit]], int], budget: int, *, reserve: int = 0,
    caps: dict[str, int] | None = None, ranking: str = "dependency",
    dedup: bool = True,
) -> Selection:
    if budget < 1 or reserve < 0 or ranking not in {"dependency", "relevance", "ratio"}:
        raise ContextError("Invalid budget, reserve, or ranking")
    caps = caps or {}
    for unit in ir.units:
        unit.transformations[:] = [t for t in unit.transformations if t.name != "exact_duplicate"]
    aliases = deduplicate(ir, dedup)
    by_id = {unit.id: unit for unit in ir.units}
    chosen: set[str] = set()
    decisions: dict[str, dict] = {}

    def closure(root: str) -> tuple[set[str], set[str]]:
        visited: set[str] = set()
        unresolved: set[str] = set()
        pending = [root]
        while pending:
            node = pending.pop()
            node = aliases.get(node, node)
            if node in visited or node in chosen:
                continue
            visited.add(node)
            for edge in by_id[node].dependencies:
                if edge.target is not None and (edge.required or ranking == "dependency"):
                    pending.append(edge.target)
                elif edge.required:
                    unresolved.add(edge.reference)
        return visited, unresolved

    def ordered(ids: set[str]) -> list[Unit]:
        return [unit for unit in ir.units if unit.id in ids]

    def fits(ids: set[str]) -> str | None:
        units = ordered(ids)
        costs: dict[str, int] = defaultdict(int)
        for unit in units:
            costs[unit.kind] += unit.tokens
        for category, cap in sorted(caps.items()):
            if costs[category] > cap:
                return f"category_budget:{category}"
        return "total_budget" if measure(units) + reserve > budget else None

    for unit in (u for u in ir.units if u.mandatory):
        add, missing = closure(unit.id)
        if missing:
            raise DependencyError(
                f"Mandatory dependency unresolved for {unit.path}: {', '.join(sorted(missing))}")
        chosen.update(add)
        for identity in add:
            decisions[identity] = {"reason": "mandatory_dependency"}
        decisions[unit.id] = {"reason": "mandatory"}
    if violation := fits(chosen):
        raise BudgetError(f"Mandatory context exceeds {violation}. Serialized count "
                          f"{measure(ordered(chosen))}, reserve {reserve}, budget {budget}.")

    roots = [u for u in ir.units if not u.mandatory and u.id not in aliases]

    def rank(u: Unit) -> tuple[float, str, int]:
        if ranking == "dependency":
            marginal, _ = closure(u.id)
            cost = sum(by_id[i].tokens for i in marginal)
        else:
            cost = u.tokens
        score = utility(u) / max(1, cost) if ranking != "relevance" else utility(u)
        return (-score, u.path, u.start)

    for unit in sorted(roots, key=rank):
        if unit.id in chosen:
            continue
        if utility(unit) <= 0:
            decisions[unit.id] = {"reason": "no_lexical_signal"}
            continue
        add, missing = closure(unit.id)
        if missing:
            decisions[unit.id] = {"reason": "unresolved_dependency", "references": sorted(missing)}
            continue
        if blocked := fits(chosen | add):
            decisions[unit.id] = {"reason": blocked}
            continue
        chosen.update(add)
        for identity in add:
            decisions[identity] = {"reason": "dependency", "root": unit.id}
        decisions[unit.id] = {"reason": "relevance"}
    for identity, representative in aliases.items():
        decisions[identity] = {"reason": "exact_duplicate", "representative": representative,
                               "representative_selected": representative in chosen}
    for unit in ir.units:
        decisions[unit.id].update(selected=unit.id in chosen, utility=utility(unit))
    return Selection(ordered(chosen), decisions, aliases)
