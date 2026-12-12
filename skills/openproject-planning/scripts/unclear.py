"""Active items of an OpenProject plan whose specification must be clarified, as TSV.

These are the items carrying a label from the setting unclear_labels, sorted by
deadline.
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
    is_unclear,
    item_cells,
    load_plan,
    plan_deadlines,
    read_settings,
    tsv,
    version_names,
)


def render(settings: Settings, snapshot: Snapshot) -> str:
    wps = snapshot.work_packages
    names = version_names(settings, snapshot)
    rows = sorted((deadline_order(deadline), wp_id, [*item_cells(wps[wp_id], deadline, names), wps[wp_id].subject])
                  for wp_id, deadline in plan_deadlines(settings, snapshot).items() if is_unclear(settings, wps[wp_id]))
    return tsv([*ITEM_COLUMNS, "Subject"], [cells for _, _, cells in rows])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_settings_argument(parser)
    args = parser.parse_args(argv)
    try:
        settings = read_settings(args.settings)
        if not settings.unclear_labels:
            raise ValueError(f"{args.settings}: unclear_labels is not set")
        print(render(settings, load_plan(settings)))
    except (OSError, ValueError, GatewayError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
