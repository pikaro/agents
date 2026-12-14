"""Settings, dependencies and deadlines of an OpenProject plan, shared by the scripts.

An item's deadline is the earliest end date among its own target versions and
the deadlines of the items it must finish before. The milestone labels say which
versions set that date.
"""

import argparse
import shutil
import tomllib
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from openproject import OpenProjectGateway, Snapshot, Version, WorkPackage, load

DEFAULT_SETTINGS_PATH = Path('.agents/openproject.toml')
DEFAULT_SETTINGS_TEMPLATE = Path(__file__).resolve().parent.parent / 'default-settings.toml'


@dataclass(frozen=True)
class Settings:
    url: str
    milestone_project: int
    supporting_projects: tuple[int, ...]
    work_types: frozenset[str]
    summary_types: frozenset[str]
    # types of decisions and deliveries that work waits for
    input_types: frozenset[str]
    # types of the deficits that the deficit report counts per milestone
    deficit_types: frozenset[str]
    inactive_statuses: frozenset[str]
    # labels that mean an item's specification must be clarified before work starts
    unclear_labels: frozenset[str]
    ref_field: str | None
    # custom fields that details.py shows, in this order
    detail_fields: tuple[str, ...]
    # None leaves out available hours and utilization
    hours_per_day: float | None
    # besides Saturdays and Sundays
    non_working_days: frozenset[date]
    # display names of the user's accounts, whose decisions are the user's own
    user_names: frozenset[str]


@dataclass(frozen=True)
class Deadline:
    date: date
    # version ids that name the deadline
    labels: frozenset[int]
    # next item on the chain that sets the date and how the two are linked
    # None where the item's own version sets it
    via: tuple[int, str] | None


_KEYS = {
    'url',
    'milestone_project',
    'supporting_projects',
    'work_types',
    'summary_types',
    'input_types',
    'deficit_types',
    'inactive_statuses',
    'unclear_labels',
    'ref_field',
    'detail_fields',
    'hours_per_day',
    'non_working_days',
    'user_names',
}

# relation kinds that order two items: whether the from side comes first, and the link's name
_ORDERING = {
    'follows': (False, 'precedes'),
    'precedes': (True, 'precedes'),
    'blocks': (True, 'blocks'),
    'blocked': (False, 'blocks'),
    'includes': (False, 'included by'),
    'partof': (True, 'included by'),
}


def add_settings_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        '--settings',
        type=Path,
        default=DEFAULT_SETTINGS_PATH,
        help='settings file of the plan (default: .agents/openproject.toml in the workspace root)',
    )


def read_settings(path: Path) -> Settings:
    if not path.exists() and path == DEFAULT_SETTINGS_PATH:
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DEFAULT_SETTINGS_TEMPLATE, path)
        raise ValueError(f'{path}: created with the defaults, now set milestone_project and supporting_projects')
    with path.open('rb') as file:
        raw = tomllib.load(file)
    if unknown := sorted(set(raw) - _KEYS):
        raise ValueError(f'{path}: unknown settings: {", ".join(unknown)}')

    # exact types, so that a bool is no int and a date-time no date
    def valid(value: object, kind: type) -> bool:
        return type(value) is kind

    def required[T](key: str, kind: type[T]) -> T:
        value = raw.get(key)
        if isinstance(value, kind) and valid(value, kind):
            return value
        raise ValueError(f'{path}: {key} must be a {kind.__name__}')

    def optional[T](key: str, kind: type[T]) -> T | None:
        return None if raw.get(key) is None else required(key, kind)

    def listed[T](key: str, kind: type[T], must_exist: bool) -> list[T]:
        value = raw.get(key)
        if value is None and not must_exist:
            return []
        if not isinstance(value, list) or not value or not all(valid(v, kind) for v in value):
            raise ValueError(f'{path}: {key} must be a non-empty list of {kind.__name__}')
        return value

    hours_per_day = raw.get('hours_per_day')
    if hours_per_day is not None and not (
        type(hours_per_day) in (int, float) and hours_per_day > 0
    ):
        raise ValueError(f'{path}: hours_per_day must be a positive number')
    non_working_days = frozenset(listed('non_working_days', date, must_exist=False))
    if non_working_days and hours_per_day is None:
        raise ValueError(f'{path}: non_working_days needs hours_per_day')

    return Settings(
        url=required('url', str).rstrip('/'),
        milestone_project=required('milestone_project', int),
        supporting_projects=tuple(listed('supporting_projects', int, must_exist=False)),
        work_types=frozenset(listed('work_types', str, must_exist=True)),
        summary_types=frozenset(listed('summary_types', str, must_exist=False)),
        input_types=frozenset(listed('input_types', str, must_exist=False)),
        deficit_types=frozenset(listed('deficit_types', str, must_exist=False)),
        inactive_statuses=frozenset(listed('inactive_statuses', str, must_exist=False)),
        unclear_labels=frozenset(listed('unclear_labels', str, must_exist=False)),
        ref_field=optional('ref_field', str),
        detail_fields=tuple(listed('detail_fields', str, must_exist=False)),
        hours_per_day=None if hours_per_day is None else float(hours_per_day),
        non_working_days=non_working_days,
        user_names=frozenset(listed('user_names', str, must_exist=True)),
    )


def check_names(settings: Settings, snapshot: Snapshot) -> None:
    """Reject type, status and label names the instance does not know."""
    types = (
        settings.work_types | settings.summary_types | settings.input_types | settings.deficit_types
    )
    if unknown := sorted(types - snapshot.types.keys()):
        raise ValueError(f'unknown types: {", ".join(unknown)}')
    if unknown := sorted(settings.inactive_statuses - snapshot.statuses):
        raise ValueError(f'unknown statuses: {", ".join(unknown)}')
    if unknown := sorted(settings.unclear_labels - snapshot.labels):
        raise ValueError(f'unknown labels: {", ".join(unknown)}')


def load_plan(settings: Settings) -> Snapshot:
    with OpenProjectGateway() as gateway:
        snapshot = load(
            gateway, [settings.milestone_project, *settings.supporting_projects], settings.ref_field,
            settings.user_names,
        )
    check_names(settings, snapshot)
    check_links(snapshot)
    return snapshot


def remaining(wp: WorkPackage) -> float | None:
    """Remaining work in hours, or the work where that is empty."""
    return wp.remaining_work if wp.remaining_work is not None else wp.work


def is_active(settings: Settings, wp: WorkPackage) -> bool:
    return not wp.closed and wp.status not in settings.inactive_statuses


def is_unclear(settings: Settings, wp: WorkPackage) -> bool:
    return not settings.unclear_labels.isdisjoint(wp.labels)


def must_finish_before(
    items: dict[int, WorkPackage], snapshot: Snapshot, summary_types: frozenset[str],
) -> dict[int, list[tuple[int, str]]]:
    """Map each of the items to those of them it must finish before, with the kind of link.

    A summary type's version is the last of its contents, so a summary item does
    not wait for its children or for what it includes.
    """
    before: dict[int, set[tuple[int, str]]] = defaultdict(set)

    def add(first: int, then: int, kind: str) -> None:
        if first in items and then in items:
            before[first].add((then, kind))

    def is_summary(wp_id: int) -> bool:
        return wp_id in items and items[wp_id].type in summary_types

    for wp in items.values():
        if wp.parent_id is not None and not is_summary(wp.parent_id):
            add(wp.id, wp.parent_id, 'child of')
    for r in snapshot.relations:
        if r.kind in _ORDERING:
            from_first, name = _ORDERING[r.kind]
            first, then = (r.from_id, r.to_id) if from_first else (r.to_id, r.from_id)
            if name != 'included by' or not is_summary(then):
                add(first, then, name)
    return {k: sorted(v) for k, v in before.items()}


def predecessors(settings: Settings, snapshot: Snapshot) -> dict[int, list[int]]:
    """Map each item to every item that must finish before it, closed ones included."""
    result: dict[int, set[int]] = defaultdict(set)
    for first, successors in must_finish_before(
        snapshot.work_packages, snapshot, settings.summary_types,
    ).items():
        for then, _ in successors:
            result[then].add(first)
    return {k: sorted(v) for k, v in result.items()}


def check_links(snapshot: Snapshot) -> None:
    """Reject ordering links to work packages outside the plan's projects, whose state is unknown."""
    wps = snapshot.work_packages
    outside = {
        (r.from_id, r.to_id)
        for r in snapshot.relations
        if r.kind in _ORDERING and (r.from_id in wps) != (r.to_id in wps)
    }
    outside |= {
        (wp.id, wp.parent_id)
        for wp in wps.values()
        if wp.parent_id is not None and wp.parent_id not in wps
    }
    if outside:
        pairs = ', '.join(f'{a} and {b}' for a, b in sorted(outside))
        raise ValueError(
            f"work packages linked across the plan's projects: {pairs}. "
            'Add the other projects to supporting_projects',
        )


def own_deadline(
    versions: dict[int, Version], wp: WorkPackage,
) -> tuple[date, frozenset[int]] | None:
    """The earliest end date among the item's own versions, with the versions ending on it."""
    dated: list[tuple[date, int]] = []
    for version_id in wp.version_ids:
        end = versions[version_id].end if version_id in versions else None
        if end is not None:
            dated.append((end, version_id))
    if not dated:
        return None
    first = min(d for d, _ in dated)
    return first, frozenset(v for d, v in dated if d == first)


def plan_deadlines(settings: Settings, snapshot: Snapshot) -> dict[int, Deadline | None]:
    """Deadline of every active item, None where it has none."""
    active = {i: wp for i, wp in snapshot.work_packages.items() if is_active(settings, wp)}
    milestone_versions = frozenset(
        v.id for v in snapshot.versions.values() if v.project_id == settings.milestone_project
    )
    before = must_finish_before(active, snapshot, settings.summary_types)
    done: dict[int, Deadline | None] = {}
    stack: list[int] = []

    def visit(wp_id: int) -> Deadline | None:
        if wp_id in done:
            return done[wp_id]
        if wp_id in stack:
            cycle = stack[stack.index(wp_id) :]
            raise ValueError(f'dependency cycle through work packages {", ".join(map(str, cycle))}')
        stack.append(wp_id)
        own = own_deadline(snapshot.versions, active[wp_id])
        best = own[0] if own else None
        via = None
        successors = [(j, kind, visit(j)) for j, kind in before.get(wp_id, [])]
        for j, kind, deadline in successors:
            if deadline and (best is None or deadline.date < best):
                best, via = deadline.date, (j, kind)
        result = None
        if best is not None:
            own_labels = own[1] if own and own[0] == best else frozenset()
            reached = frozenset(
                v for _, _, d in successors if d and d.date == best for v in d.labels
            )
            result = Deadline(best, _labels(own_labels, reached, milestone_versions), via)
        stack.pop()
        done[wp_id] = result
        return result

    for wp_id in active:
        visit(wp_id)
    return done


def _labels(
    own: frozenset[int], reached: frozenset[int], milestones: frozenset[int],
) -> frozenset[int]:
    # milestones name a deadline before other versions on the same date
    # and the item's own milestone before the milestones it feeds
    for candidates in (own & milestones, reached & milestones, own):
        if candidates:
            return candidates
    return reached


def version_names(settings: Settings, snapshot: Snapshot) -> dict[int, str]:
    """Name milestone versions after their milestone work package where there is exactly one."""
    milestone_items: dict[int, list[str]] = defaultdict(list)
    for wp in snapshot.work_packages.values():
        if wp.project_id == settings.milestone_project and snapshot.types.get(wp.type):
            for version_id in wp.version_ids:
                milestone_items[version_id].append(wp.ref or wp.subject)
    names = {}
    for version in snapshot.versions.values():
        if version.project_id != settings.milestone_project:
            names[version.id] = f'{version.project} {version.name}'
        elif len(milestone_items[version.id]) == 1:
            names[version.id] = milestone_items[version.id][0]
        else:
            names[version.id] = version.name
    return names


def version_label(names: dict[int, str], version_ids: frozenset[int]) -> str:
    return ' + '.join(sorted(names[v] for v in version_ids))


def deadline_order(deadline: Deadline | None) -> date:
    """Sort key that puts items without a deadline last."""
    return deadline.date if deadline else date.max


ITEM_COLUMNS = [
    'ID',
    'Ref',
    'Project',
    'Type',
    'Status',
    'Labels',
    'Remaining h',
    'Deadline',
    'Milestone',
    'Assignee',
    'Accountable',
]


def item_cells(wp: WorkPackage, deadline: Deadline | None, names: dict[int, str]) -> list[str]:
    """The ITEM_COLUMNS of an item."""
    work = remaining(wp)
    return [
        str(wp.id),
        wp.ref or '',
        wp.project,
        wp.type,
        wp.status,
        ', '.join(wp.labels),
        '' if work is None else f'{round(work, 2):g}',
        str(deadline.date) if deadline else '',
        version_label(names, deadline.labels) if deadline else '',
        wp.assignee.name if wp.assignee else '',
        wp.accountable.name if wp.accountable else '',
    ]


def mention(wp: WorkPackage) -> str:
    """An item named in another item's row, by Ref and id."""
    return f'{wp.ref} #{wp.id}' if wp.ref else f'#{wp.id}'


def tsv(header: list[str], rows: list[list[str]]) -> str:
    # tabs and line breaks inside a value would break the table
    return '\n'.join('\t'.join(' '.join(value.split()) for value in row) for row in [header, *rows])
