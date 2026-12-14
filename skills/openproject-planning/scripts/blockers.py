"""Open items of an OpenProject plan that hold up other work, as TSV.

"Unlocks" names the items whose only open predecessor the blocker is. "Holds up"
counts every active work item after it, directly or through other items, and
"Holds up h" their remaining work. Rows are sorted by deadline, then by the
hours held up per hour of the blocker's own remaining work. A blocker without
an estimate comes first within its deadline.
"""

import argparse
import math
import sys

from gateway import GatewayError
from openproject import Snapshot
from planning import (
    ITEM_COLUMNS,
    Settings,
    add_settings_argument,
    deadline_order,
    is_active,
    item_cells,
    load_plan,
    mention,
    must_finish_before,
    plan_deadlines,
    predecessors,
    read_settings,
    remaining,
    tsv,
    version_names,
)


def render(settings: Settings, snapshot: Snapshot, others_only: bool) -> str:
    wps = snapshot.work_packages
    deadlines = plan_deadlines(settings, snapshot)
    names = version_names(settings, snapshot)
    before = predecessors(settings, snapshot)
    open_items = {i: wp for i, wp in wps.items() if not wp.closed}
    after = {i: sorted({j for j, _ in links}) for i, links in
             must_finish_before(open_items, snapshot, settings.summary_types).items()}

    def counts(wp_id: int) -> bool:
        return is_active(settings, wps[wp_id]) and wps[wp_id].type in settings.work_types

    def downstream(wp_id: int) -> set[int]:
        seen: set[int] = set()
        stack = list(after.get(wp_id, []))
        while stack:
            current = stack.pop()
            if current not in seen:
                seen.add(current)
                stack.extend(after.get(current, []))
        return seen

    def belongs_to_others(wp_id: int) -> bool:
        wp = wps[wp_id]
        return wp.type in settings.input_types and (wp.accountable is None
                                                    or wp.accountable.href not in snapshot.user_hrefs)

    rows = []
    for wp_id, wp in open_items.items():
        held = sorted(d for d in downstream(wp_id) if counts(d))
        if not held or (others_only and not belongs_to_others(wp_id)):
            continue
        unlocks = [d for d in after.get(wp_id, []) if counts(d)
                   and [p for p in before.get(d, []) if not wps[p].closed] == [wp_id]]
        held_hours = sum(remaining(wps[d]) or 0.0 for d in held)
        own = remaining(wp)
        leverage = held_hours / own if own else math.inf
        deadline = deadlines.get(wp_id)
        order = (deadline_order(deadline), -leverage, -held_hours, -len(held), wp_id)
        cells = [*item_cells(wp, deadline, names), ", ".join(mention(wps[d]) for d in unlocks), str(len(held)),
                 f"{round(held_hours, 2):g}", wp.subject]
        rows.append((order, cells))
    header = [*ITEM_COLUMNS, "Unlocks", "Holds up", "Holds up h", "Subject"]
    return tsv(header, [cells for _, cells in sorted(rows)])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_settings_argument(parser)
    parser.add_argument("--others", action="store_true",
                        help="only inputs another person or group is accountable for, or nobody")
    args = parser.parse_args(argv)
    try:
        settings = read_settings(args.settings)
        print(render(settings, load_plan(settings), args.others))
    except (OSError, ValueError, GatewayError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
