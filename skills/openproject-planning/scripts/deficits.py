"""Open and closed deficits per milestone, with their Epics and the share of work done, as Markdown.

The share of work done follows OpenProject's work-based progress: the part of the
Work of a deficit and its descendants that is no longer Remaining work, from the
sums OpenProject shows on the deficit. Deficits in a status that OpenProject
excludes from totals are listed but not counted.
"""

import argparse
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from gateway import GatewayError
from openproject import Snapshot, WorkPackage
from planning import Settings, add_settings_argument, load_plan, read_settings, version_names


@dataclass
class Tally:
    closed: int = 0
    open: int = 0
    work: float = 0.0
    done: float = 0.0

    def add(self, wp: WorkPackage) -> None:
        if wp.excluded:
            return
        if wp.closed:
            self.closed += 1
        else:
            self.open += 1
        work, left = work_and_remaining(wp)
        self.work += work
        self.done += work - left

    def closed_share(self) -> str | None:
        counted = self.closed + self.open
        return f"{self.closed / counted:.0%}" if counted else None

    def row(self, *cells: str) -> str:
        return "| " + " | ".join([*cells, str(self.closed), str(self.open), self.closed_share() or "-",
                                  share_done(self.work, self.done) or "no estimate"]) + " |"

    def summary(self) -> str:
        share = self.closed_share()
        return f"{self.closed} closed, {self.open} open{f' ({share} closed)' if share else ''}, " \
               f"{work_done(self.work, self.done)}"


def work_and_remaining(wp: WorkPackage) -> tuple[float, float]:
    """Work and Remaining work in hours of an item and its descendants, as OpenProject sums them."""
    work = wp.total_work if wp.total_work is not None else wp.work
    left = wp.total_remaining_work if wp.total_remaining_work is not None else wp.remaining_work
    if not work:
        return 0.0, 0.0
    return work, work if left is None else min(left, work)


def share_done(work: float, done: float) -> str | None:
    return f"{done / work:.0%}" if work else None


def work_done(work: float, done: float) -> str:
    share = share_done(work, done)
    return f"{share} of work done" if share else "no estimate"


def natural(wp: WorkPackage) -> tuple[list[int | str], int]:
    """Sort key that puts U-IAM-2 before U-IAM-10."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", wp.ref or "")], wp.id


def render(settings: Settings, snapshot: Snapshot, today: date, links: bool) -> str:
    if not settings.deficit_types:
        raise ValueError("the deficit report needs deficit_types in the settings")
    wps = snapshot.work_packages
    names = version_names(settings, snapshot)

    def name(wp: WorkPackage) -> str:
        ref = wp.ref or f"#{wp.id}"
        return f"[{ref}]({settings.url}/work_packages/{wp.id})" if links else ref

    def epic(wp: WorkPackage) -> WorkPackage | None:
        parent = wp.parent_id
        while parent is not None and parent in wps:
            if wps[parent].type in settings.summary_types:
                return wps[parent]
            parent = wps[parent].parent_id
        return None

    def milestone(wp: WorkPackage) -> int | None:
        """The deficit's earliest version of the milestone project."""
        own = [snapshot.versions[v] for v in wp.version_ids
               if v in snapshot.versions and snapshot.versions[v].project_id == settings.milestone_project]
        return min(own, key=lambda v: (v.end or date.max, v.name)).id if own else None

    groups: dict[int | None, dict[int | None, list[WorkPackage]]] = defaultdict(lambda: defaultdict(list))
    for wp in wps.values():
        if wp.type in settings.deficit_types:
            parent = epic(wp)
            groups[milestone(wp)][parent.id if parent else None].append(wp)

    def due(version_id: int | None) -> str:
        end = snapshot.versions[version_id].end if version_id is not None else None
        return str(end) if end else "no date"

    def title(version_id: int | None) -> str:
        return names[version_id] if version_id is not None else "No milestone"

    def order(version_id: int | None) -> tuple[date, str]:
        if version_id is None:
            return date.max, "~"
        version = snapshot.versions[version_id]
        return version.end or date.max, names[version_id]

    def tally(members: list[WorkPackage]) -> Tally:
        result = Tally()
        for wp in members:
            result.add(wp)
        return result

    milestones = sorted(groups, key=order)
    out = [f"## Deficits per milestone on {today}", "",
           "| Milestone | Due | Closed | Open | Closed share | Work done |", "|---|---|---:|---:|---:|---:|"]
    for version_id in milestones:
        out.append(tally([wp for by_epic in groups[version_id].values() for wp in by_epic])
                   .row(title(version_id), due(version_id)))
    out.append(tally([wp for by_milestone in groups.values() for by_epic in by_milestone.values() for wp in by_epic])
               .row("All", ""))

    for version_id in milestones:
        by_epic = groups[version_id]
        members = [wp for deficits in by_epic.values() for wp in deficits]
        out += ["", f"### {title(version_id)}, due {due(version_id)}", "", tally(members).summary() + "."]
        epics = sorted((e for e in by_epic if e is not None), key=lambda e: natural(wps[e]))
        for epic_id in [*epics, None] if None in by_epic else epics:
            deficits = sorted(by_epic[epic_id], key=natural)
            heading = f"{name(wps[epic_id])} {wps[epic_id].subject}" if epic_id is not None else "Without Epic"
            out += ["", f"**{heading}**: {tally(deficits).summary()}", ""]
            for wp in deficits:
                work, left = work_and_remaining(wp)
                state = "not counted" if wp.excluded else work_done(work, work - left)
                out.append(f"- {name(wp)} {wp.subject}: {wp.status}, {state}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_settings_argument(parser)
    parser.add_argument("--no-links", action="store_true",
                        help="show Refs without links, for readers outside OpenProject")
    args = parser.parse_args(argv)
    try:
        settings = read_settings(args.settings)
        print(render(settings, load_plan(settings), date.today(), not args.no_links))
    except (OSError, ValueError, GatewayError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
