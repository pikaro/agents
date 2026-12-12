"""Work items of an OpenProject plan that can start now, as TSV.

An item can start when every open item it must finish after is closed, or is a
decision of the user's own that waits for nothing itself.
"""

import argparse
import sys

from gateway import GatewayError
from openproject import Snapshot
from planning import (
    ITEM_COLUMNS,
    Settings,
    add_settings_argument,
    deadline_order,
    is_active,
    is_unclear,
    item_cells,
    load_plan,
    mention,
    plan_deadlines,
    predecessors,
    read_settings,
    remaining,
    tsv,
    version_names,
)


def render(settings: Settings, snapshot: Snapshot) -> str:
    wps = snapshot.work_packages
    deadlines = plan_deadlines(settings, snapshot)
    names = version_names(settings, snapshot)
    before = predecessors(settings, snapshot)

    def open_predecessors(wp_id: int) -> list[int]:
        return [p for p in before.get(wp_id, []) if not wps[p].closed]

    def is_own_open_decision(wp_id: int) -> bool:
        wp = wps[wp_id]
        return (wp.type in settings.input_types and is_active(settings, wp) and not is_unclear(settings, wp)
                and wp.accountable is not None and wp.accountable.href == snapshot.current_user
                and not open_predecessors(wp_id))

    rows = []
    for wp_id, deadline in deadlines.items():
        wp = wps[wp_id]
        if wp.type not in settings.work_types or wp.type in settings.input_types or is_unclear(settings, wp):
            continue
        waiting = open_predecessors(wp_id)
        if not all(is_own_open_decision(p) for p in waiting):
            continue
        closed = [f"{mention(wps[p])} {wps[p].status}" for p in before.get(wp_id, []) if wps[p].closed]
        work = remaining(wp)
        order = (deadline_order(deadline), work is None, work or 0.0, wp_id)
        cells = [*item_cells(wp, deadline, names), ", ".join(mention(wps[p]) for p in waiting), ", ".join(closed),
                 wp.subject]
        rows.append((order, cells))
    header = [*ITEM_COLUMNS, "Decisions waited for", "Closed predecessors", "Subject"]
    return tsv(header, [cells for _, cells in sorted(rows)])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_settings_argument(parser)
    args = parser.parse_args(argv)
    try:
        settings = read_settings(args.settings)
        print(render(settings, load_plan(settings)))
    except (OSError, ValueError, GatewayError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
