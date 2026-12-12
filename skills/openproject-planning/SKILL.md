---
name: openproject-planning
description: "Reports on an OpenProject plan: remaining work per deadline and milestone with version conflicts, work items that can start now, blockers ranked by the work they hold up, inputs to push others for, items whose specification is unclear, and open and closed deficits per milestone with their Epics and the share of work done, for progress reports. Also holds the daily routine of agent batch and blocker discussion built on these reports. Use when the user asks what is left per milestone, what can be done next, what blocks the most or what to chase others for, how far the deficits of each milestone are for a weekly report, and when a working day starts or ends. Reads OpenProject through the MCP gateway, so it needs no OpenProject token."
---

# OpenProject planning

This skill gives an agent reports on an OpenProject plan without loading the
work packages into the conversation. The scripts read OpenProject through the
MCP gateway and print only their result: the milestone report as Markdown, the
item lists as TSV.

For a working day with the user, follow [daily-work.md](daily-work.md).

## Running the scripts

Run a script by its path from the plan's working directory, without `-I`,
because it imports the modules beside it:

```sh
python3 <skill folder>/scripts/milestones.py [--settings FILE] [--until YYYY-MM-DD] [--items]
python3 <skill folder>/scripts/deficits.py [--settings FILE] [--no-links]
python3 <skill folder>/scripts/ready.py [--settings FILE]
python3 <skill folder>/scripts/blockers.py [--settings FILE] [--others]
python3 <skill folder>/scripts/unclear.py [--settings FILE]
python3 <skill folder>/scripts/details.py ITEM [ITEM ...] [--settings FILE] [--max-chars N]
python3 <skill folder>/scripts/update.py ID [--status NAME] [--version NAME] [--add-label NAME] [--remove-label NAME] [--set FIELD=VALUE] [--comment TEXT | --comment-file FILE]
```

`--settings` names the plan's settings file. The default is `openproject.toml`
in the current directory. The reports, and `details.py` given a Ref, read the
whole plan, which takes about 20 seconds for 600 work packages, so allow a
timeout of a few minutes.

## Dependencies and deadlines

An item must finish before:

- the items it precedes or blocks;
- its parent;
- every item that includes it.

Other relation types, such as `relates`, `duplicates` and `requires`, order
nothing. A summary type, such as an Epic that carries the version of its last
content, does not wait for its children or for what it includes.

An item's deadline is the earliest end date among its own target versions and
the deadlines of the items it must finish before. Closed items and items in an
inactive status set no deadline and carry no remaining work.

Every script stops with an error naming the work packages for a dependency cycle
among active items, and for a dependency on a work package outside the
configured projects, whose state it cannot see.

Remaining work is the item's Remaining work, or its Work where that is empty.

### Milestone names

The milestone names the versions that set the deadline. A version of the
milestone project is named after its milestone work package when exactly one
carries it, and after the version otherwise. A milestone work package is one
whose type OpenProject marks as a milestone. Versions of supporting projects
carry the project's name.

Where several versions end on the same date, a milestone wins over a version of
a supporting project, and an item's own milestone wins over the milestones it
feeds. An item without a milestone of its own shows every milestone it feeds,
such as `M3 + M4`.

## Milestone report

`milestones.py` prints the remaining work per deadline and milestone.

- `--until` leaves out deadlines after the date.
- `--items` adds the items of every group, with links.

Bash output does not reach the user, so repeat the tables and conflicts in the
reply. With `--items`, summarize rather than paste long lists.

"No estimate" counts the items without Remaining work or Work. The last row of
each deadline holds the totals up to that date. "Cumulative" is the remaining
work of every item due by then. With `hours_per_day` set, two more columns
follow:

- "Available" is the working hours from the day of the run through the deadline,
    both included. Working days are Monday to Friday, except the
    `non_working_days`.
- "Utilization" divides Cumulative by Available. Above 100% the work does not
    fit. A deadline before the day of the run shows "overdue".

"Version later than deadline" lists the items whose own version ends after their
deadline, with the chain of links that sets it. Each one is a planning conflict
for the user to decide: either the item moves to an earlier version or one of
the links is wrong.

## Deficit report

`deficits.py` prints the deficits per milestone, grouped by Epic, as Markdown
for a progress report. A deficit is an item of a `deficit_types` type. Its
milestone is its earliest version of the milestone project, and its Epic is its
nearest ancestor of a summary type.

The table and every heading show two figures:

- the deficits closed and open, with the closed share;
- the share of work done, never the hours themselves.

The share of work done follows OpenProject's work-based progress: the share of
Work that is no longer Remaining work. It uses the sums OpenProject shows on
each deficit over the deficit and its descendants, so `includes` links add
nothing. Closing an item sets its Remaining work to 0. A deficit whose tree has
no Work shows "no estimate". Deficits in a status that OpenProject excludes from
totals are listed as "not counted" and left out of both figures.

`--no-links` prints Refs without links, for readers outside OpenProject.

## Item lists

`ready.py`, `blockers.py` and `unclear.py` print TSV with a header row and one
item per row. They share these columns:

- `ID`, which links as `<url>/work_packages/<ID>`;
- `Ref`, `Project`, `Type`, `Status`, `Labels`, `Assignee` and `Accountable`;
- `Remaining h`, empty for an item without an estimate;
- `Deadline` and `Milestone`, empty for an item without a deadline.

`Subject` is the last column. Other items named in a row appear as `Ref #ID`.
Read an item's description, comments and decision fields only for the items you
act on, with `details.py`.

### Ready items

`ready.py` lists the active items of the work types that can start now, sorted
by deadline and then by remaining work. Input types and unclear items are left
out. An item can start when each open item it must finish after is a simple
decision of the user's own: an active, clear item of an input type whose
Accountable is the user the gateway acts for, and which waits for nothing
itself.

- `Decisions waited for` names those decisions.
- `Closed predecessors` names the closed items before it, with their status. A
    decision recorded on a closed input settles the question it answered, so
    read it before describing the item.

The status shows items whose own work is done and that wait only for a
deployment or a test.

### Blockers

`blockers.py` lists the open items, inactive ones included, that hold up at
least one active work item.

- `Unlocks` names the items whose only open predecessor it is.
- `Holds up` counts every active work item after it, directly or through other
    items, and `Holds up h` sums their remaining work.

Rows are sorted by deadline, then by the hours held up per hour of the blocker's
own remaining work. A blocker without an estimate comes first within its
deadline. `--others` keeps only the inputs that another person or group is
accountable for, or nobody: the list of what to push others for.

### Unclear items

`unclear.py` lists the active items that carry a label from `unclear_labels`,
sorted by deadline.

## Item details

`details.py` prints, for each work package ID or Ref given, its Ref, type,
status and subject, the custom fields named in `detail_fields`, its relations
with the status of the other item, its description and every comment, oldest
first. A Ref stands for every item carrying it, such as the MFS DE and the
Landing Zone item of one task. Relations include the parent but not the
children. A field the item's type does not have is left out, and an empty one
shows as "none". The full text is the default, because a shortened comment can
hide a recorded decision. `--max-chars` shortens each text for a quick scan,
such as of the unclear items.

## Changing an item

`update.py` changes one work package in a single update: its status, its only
target version from its own project, labels added or removed, and custom fields
by name, `yes` or `no` for a boolean field. It checks every name against
OpenProject before it changes anything, and the comment follows only once the
update has succeeded. A change someone made in between makes the update fail
instead of being overwritten, so read the item again and repeat.

## Settings

Each plan has a TOML settings file, usually `openproject.toml` in its working
directory:

```toml
# instance, for links
url = "https://openproject.example"
# project whose versions are the milestones
milestone_project = 12
# projects whose items feed those milestones
supporting_projects = [13]
# types whose remaining work is counted
work_types = ["Task", "Bug", "Input"]
# types whose version is derived from their contents
summary_types = ["Epic"]
# types of decisions and deliveries that work waits for
input_types = ["Input"]
# types of the deficits that deficits.py counts per milestone
deficit_types = ["User story"]
# open statuses that mean the item is not planned
inactive_statuses = ["On hold"]
# labels that mean the specification must be clarified before work starts
unclear_labels = ["unclear"]
# custom field that names an item, which shows as #id without it
ref_field = "Ref"
# custom fields that details.py shows
detail_fields = ["Breaking", "Decision"]
# working hours per working day, across everyone doing the counted work
hours_per_day = 8
# copy of the non-working days in OpenProject, which has no MCP tool for its calendar
non_working_days = [2026-12-24, 2026-12-25]
```

`url`, `milestone_project` and `work_types` are required. Without
`hours_per_day`, the report leaves out Available and Utilization, and
`non_working_days` is then refused. Without `input_types`, `ready.py` lists only
items with no open predecessor, and `blockers.py --others` lists nothing.
`unclear.py` needs `unclear_labels`, and `deficits.py` needs `deficit_types`. An
unknown key, type, status, label or custom field stops the script with an error
that names it.

## Requirements

- Python 3.12 or later. The scripts use only the standard library.
- `MCP_GATEWAY_URL` points at the gateway's streamable-HTTP endpoint, and the
    sandbox proxy replaces the `proxy-managed` bearer token with credentials.
    The gateway must hold an authorized OpenProject server.

The tests need no gateway:

```sh
python3 -m unittest discover -s <skill folder>/tests
```
