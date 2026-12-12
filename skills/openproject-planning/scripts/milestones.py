"""Remaining work per deadline and milestone of an OpenProject plan, as Markdown."""

import argparse
import sys
from collections import defaultdict
from datetime import date, timedelta

from gateway import GatewayError
from openproject import Snapshot, WorkPackage
from planning import (
    Settings,
    add_settings_argument,
    load_plan,
    own_deadline,
    plan_deadlines,
    read_settings,
    remaining,
    version_label,
    version_names,
)


def working_hours(hours_per_day: float, non_working_days: frozenset[date], first: date, last: date) -> float:
    """Working hours from the first day through the last, Monday to Friday except non-working days."""
    days = (first + timedelta(n) for n in range((last - first).days + 1))
    return hours_per_day * sum(1 for d in days if d.weekday() < 5 and d not in non_working_days)


def render(settings: Settings, snapshot: Snapshot, today: date, until: date | None, list_items: bool) -> str:
    wps = snapshot.work_packages
    deadlines = plan_deadlines(settings, snapshot)
    names = version_names(settings, snapshot)

    def link(wp_id: int) -> str:
        return f"[{wps[wp_id].ref or f'#{wp_id}'}]({settings.url}/work_packages/{wp_id})"

    def label(versions: frozenset[int]) -> str:
        return version_label(names, versions)

    def hours(value: float) -> str:
        return f"{round(value, 2):g} h"

    def item_line(wp: WorkPackage) -> str:
        work = remaining(wp)
        return f"- {link(wp.id)} {wp.subject} ({wp.status}, {hours(work) if work is not None else 'no estimate'})"

    groups: dict[tuple[date, str], list[WorkPackage]] = defaultdict(list)
    undated: dict[tuple[str, str], list[WorkPackage]] = defaultdict(list)
    for wp_id, deadline in deadlines.items():
        wp = wps[wp_id]
        if wp.type not in settings.work_types:
            continue
        if deadline is None:
            undated[wp.project, wp.type].append(wp)
        elif until is None or deadline.date <= until:
            groups[deadline.date, label(deadline.labels)].append(wp)

    capacity = settings.hours_per_day

    def by_date(day: date, cumulative: float) -> list[str]:
        if capacity is None:
            return [hours(cumulative)]
        available = working_hours(capacity, settings.non_working_days, today, day)
        if day < today:
            return [hours(cumulative), hours(available), "overdue"]
        return [hours(cumulative), hours(available), f"{cumulative / available:.0%}" if available else "n/a"]

    header = ["Deadline", "Milestone", "Items", "Remaining work", "No estimate", "Cumulative"]
    header += [] if capacity is None else ["Available", "Utilization"]
    out = [f"## Remaining work by deadline from {today}", "", "| " + " | ".join(header) + " |",
           "|---|---|" + "---:|" * (len(header) - 2)]
    rows = sorted(groups.items())
    cumulative = 0.0
    for index, ((day, name), members) in enumerate(rows):
        total = sum(remaining(wp) or 0.0 for wp in members)
        cumulative += total
        missing = sum(1 for wp in members if remaining(wp) is None)
        # the totals up to a date go on its last row
        last_of_day = index + 1 == len(rows) or rows[index + 1][0][0] != day
        dated = by_date(day, cumulative) if last_of_day else [""] * (len(header) - 5)
        out.append("| " + " | ".join([str(day), name, str(len(members)), hours(total), str(missing), *dated]) + " |")

    out += ["", "## No deadline", "", "| Project | Type | Items | Remaining work |", "|---|---|---:|---:|"]
    for (project, kind), members in sorted(undated.items()):
        out.append(f"| {project} | {kind} | {len(members)} | {hours(sum(remaining(wp) or 0.0 for wp in members))} |")

    conflicts = []
    for wp_id, deadline in sorted(deadlines.items()):
        own = own_deadline(snapshot.versions, wps[wp_id])
        if deadline and own and own[0] > deadline.date:
            chain, step = [], deadline.via
            while step:
                chain.append(f"{step[1]} {link(step[0])}")
                next_deadline = deadlines[step[0]]
                step = next_deadline.via if next_deadline else None
            conflicts.append(f"- {link(wp_id)} is in {label(own[1])} ({own[0]}) but needed by "
                             f"{deadline.date} for {label(deadline.labels)}: {', '.join(chain)}")
    out += ["", "## Version later than deadline", ""] + (conflicts or ["None."])

    dateless = sorted({names[v] for wp_id in deadlines for v in wps[wp_id].version_ids
                       if v in snapshot.versions and snapshot.versions[v].end is None})
    if dateless:
        out += ["", f"Versions without an end date, which set no deadline: {', '.join(dateless)}."]

    if list_items:
        out += ["", "## Items"]
        for (day, name), members in sorted(groups.items()):
            out += ["", f"### {day} {name}", ""] + [item_line(wp) for wp in sorted(members, key=lambda w: w.id)]
        for (project, kind), members in sorted(undated.items()):
            out += ["", f"### No deadline: {project}, {kind}", ""]
            out += [item_line(wp) for wp in sorted(members, key=lambda w: w.id)]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_settings_argument(parser)
    parser.add_argument("--until", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="show only deadlines up to this date")
    parser.add_argument("--items", action="store_true", help="list the items of every group")
    args = parser.parse_args(argv)
    try:
        settings = read_settings(args.settings)
        print(render(settings, load_plan(settings), date.today(), args.until, args.items))
    except (OSError, ValueError, GatewayError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
