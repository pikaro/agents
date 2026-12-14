import argparse
import csv
import sys
import tempfile
import unittest
import unittest.mock
from collections.abc import Iterable
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import blockers
import deficits
import details
import milestones
import ready
import unclear
import update
from gateway import Gateway
from openproject import Principal, Relation, Snapshot, Version, WorkPackage
from planning import DEFAULT_SETTINGS_TEMPLATE, Settings, check_links, plan_deadlines, read_settings

PLAN, MODULES = 1, 2
M2, M3, M4, RELEASE = 10, 11, 12, 13
DEC_23, JAN_22 = date(2026, 12, 23), date(2027, 1, 22)
VERSIONS = {
    M2: Version(M2, "0.4", DEC_23, PLAN, "Plan"),
    M3: Version(M3, "0.5", JAN_22, PLAN, "Plan"),
    M4: Version(M4, "0.6", JAN_22, PLAN, "Plan"),
    RELEASE: Version(RELEASE, "1.0", DEC_23, MODULES, "Modules"),
}
ME = Principal("/api/v3/users/1", "Me")
PLATFORM = Principal("/api/v3/groups/2", "Platform")
SETTINGS = Settings(url="https://op.example", milestone_project=PLAN, supporting_projects=(MODULES,),
                    work_types=frozenset({"Task", "Input"}), summary_types=frozenset({"Epic"}),
                    input_types=frozenset({"Input"}), deficit_types=frozenset({"User story"}),
                    inactive_statuses=frozenset({"On hold"}),
                    unclear_labels=frozenset({"unclear"}), ref_field="Ref", detail_fields=("Breaking", "Decision"),
                    hours_per_day=None, non_working_days=frozenset(),
                    user_names=frozenset({"Me"}))


def item(wp_id: int, *versions: int, project: int = PLAN, kind: str = "Task", status: str = "New",
         closed: bool = False, parent: int | None = None, work: float | None = 1.0,
         accountable: Principal | None = None, labels: tuple[str, ...] = ()) -> WorkPackage:
    return WorkPackage(wp_id, project, "", f"subject {wp_id}", kind, status, closed, versions, parent, work, None,
                       f"R-{wp_id}", ME, accountable, labels)


def snapshot(items: list[WorkPackage], *edges: tuple[str, int, int]) -> Snapshot:
    return Snapshot({w.id: w for w in items}, tuple(Relation(i, k, a, b) for i, (k, a, b) in enumerate(edges)),
                    VERSIONS, {"Task": False, "Epic": False, "Input": False},
                    frozenset({"New", "On hold", "Closed"}), frozenset({"unclear"}), frozenset({ME.href}))


def rows(table: str) -> dict[int, dict[str, str]]:
    return {int(row["ID"]): row for row in csv.DictReader(table.splitlines(), delimiter="\t")}


type Resolved = tuple[date, frozenset[int]] | None


def plan(items: list[WorkPackage], *edges: tuple[str, int, int], settings: Settings = SETTINGS) -> dict[int, Resolved]:
    return {i: (d.date, d.labels) if d else None for i, d in plan_deadlines(settings, snapshot(items, *edges)).items()}


class Deadlines(unittest.TestCase):
    def test_module_work_takes_the_milestone_of_the_rollout_it_precedes(self) -> None:
        result = plan([item(1, M2), item(2, project=MODULES), item(3, RELEASE, project=MODULES)],
                      ("follows", 1, 2), ("follows", 1, 3))
        self.assertEqual(result[2], (DEC_23, {M2}))
        self.assertEqual(result[3], (DEC_23, {M2}))

    def test_milestones_on_one_date_keep_the_own_one_or_name_all_fed(self) -> None:
        result = plan([item(1, M3), item(2, M4), item(3, project=MODULES), item(4, M3)],
                      ("follows", 1, 3), ("follows", 2, 3), ("follows", 2, 4))
        self.assertEqual(result[3], (JAN_22, {M3, M4}))
        self.assertEqual(result[4], (JAN_22, {M3}))

    def test_summary_items_pass_no_deadline_down(self) -> None:
        items = [item(1, M2, kind="Epic"), item(2, M3), item(3, M4, parent=1)]
        edges = ("includes", 1, 2)
        self.assertEqual(plan(items, edges)[2], (JAN_22, {M3}))
        self.assertEqual(plan(items, edges)[3], (JAN_22, {M4}))
        without_summaries = replace(SETTINGS, summary_types=frozenset())
        self.assertEqual(plan(items, edges, settings=without_summaries)[2], (DEC_23, {M2}))

    def test_closed_and_inactive_items_set_no_deadline(self) -> None:
        result = plan([item(1, M2, status="On hold"), item(2), item(3, M2, status="Closed", closed=True), item(4)],
                      ("follows", 1, 2), ("follows", 3, 4))
        self.assertIsNone(result[2])
        self.assertIsNone(result[4])

    def test_cycle_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            plan([item(1, M2), item(2)], ("follows", 1, 2), ("follows", 2, 1))

    def test_dependency_outside_the_plan_is_rejected(self) -> None:
        check_links(snapshot([item(1)], ("relates", 1, 99)))
        with self.assertRaises(ValueError):
            check_links(snapshot([item(1)], ("follows", 1, 99)))


class Report(unittest.TestCase):
    def test_item_with_a_later_version_than_its_deadline_is_flagged_with_its_chain(self) -> None:
        flagged = milestones.render(SETTINGS, snapshot([item(1, M2), item(2, M4, parent=1), item(3, M4)]),
                                    DEC_23, None, False).split("## Version later than deadline")[1]
        self.assertIn("[R-2](https://op.example/work_packages/2)", flagged)
        self.assertIn("[R-1](https://op.example/work_packages/1)", flagged)
        self.assertNotIn("work_packages/3", flagged)

    def test_working_hours_include_both_ends_and_skip_weekends_and_non_working_days(self) -> None:
        friday, monday, tuesday = date(2026, 12, 18), date(2026, 12, 21), date(2026, 12, 22)
        self.assertEqual(milestones.working_hours(8.0, frozenset({monday}), friday, tuesday), 16.0)
        self.assertEqual(milestones.working_hours(8.0, frozenset(), tuesday, friday), 0.0)


class Ready(unittest.TestCase):
    def test_item_is_ready_once_its_predecessors_are_closed(self) -> None:
        items = [item(1, M2), item(2, status="Closed", closed=True), item(3, M2), item(4)]
        result = rows(ready.render(SETTINGS, snapshot(items, ("follows", 1, 2), ("follows", 3, 4))))
        self.assertEqual(result[1]["Closed predecessors"], "R-2 #2 Closed")
        self.assertNotIn(3, result)
        self.assertIn(4, result)

    def test_only_simple_own_decisions_may_be_waited_for(self) -> None:
        items = [item(1, M2), item(2, kind="Input", accountable=ME),
                 item(3, M2), item(4, kind="Input", accountable=PLATFORM),
                 item(5, M2), item(6, kind="Input", accountable=ME, labels=("unclear",)),
                 item(7, M2), item(8, kind="Input", accountable=ME), item(9)]
        edges = [("follows", 1, 2), ("follows", 3, 4), ("follows", 5, 6), ("follows", 7, 8), ("follows", 8, 9)]
        result = rows(ready.render(SETTINGS, snapshot(items, *edges)))
        self.assertEqual(result[1]["Decisions waited for"], "R-2 #2")
        self.assertEqual(sorted(result), [1, 9])

    def test_unclear_items_are_listed_apart(self) -> None:
        items = [item(1, M2, labels=("unclear",)), item(2, M2), item(3, labels=("unclear",), closed=True)]
        self.assertEqual(sorted(rows(ready.render(SETTINGS, snapshot(items)))), [2])
        self.assertEqual(sorted(rows(unclear.render(SETTINGS, snapshot(items)))), [1])


class Blockers(unittest.TestCase):
    def test_unlocks_only_where_last_open_predecessor_and_holds_up_everything_after(self) -> None:
        items = [item(1, work=2.0), item(2, work=3.0), item(3, M2, work=5.0), item(4, M2, work=7.0), item(5)]
        edges = [("follows", 2, 1), ("follows", 3, 2), ("follows", 4, 1), ("follows", 4, 5)]
        blocker = rows(blockers.render(SETTINGS, snapshot(items, *edges), False))[1]
        self.assertEqual(blocker["Unlocks"], "R-2 #2")
        self.assertEqual((blocker["Holds up"], blocker["Holds up h"]), ("3", "15"))

    def test_sorted_by_held_up_work_per_own_hour_with_unestimated_first(self) -> None:
        items = [item(1, work=1.0), item(2, work=0.5), item(3, work=None), item(4, M2, work=8.0)]
        edges = [("follows", 4, 1), ("follows", 4, 2), ("follows", 4, 3)]
        table = blockers.render(SETTINGS, snapshot(items, *edges), False)
        self.assertEqual(list(rows(table)), [3, 2, 1])

    def test_push_list_keeps_inputs_of_others(self) -> None:
        items = [item(1, M2), item(2, kind="Input", accountable=PLATFORM), item(3, kind="Input", accountable=ME),
                 item(4, kind="Input"), item(5)]
        edges = [("follows", 1, 2), ("follows", 1, 3), ("follows", 1, 4), ("follows", 1, 5)]
        self.assertEqual(sorted(rows(blockers.render(SETTINGS, snapshot(items, *edges), True))), [2, 4])


class CannedGateway(Gateway):
    """Answers each tool from canned results, by work package id where a tool takes one, without a gateway."""

    def __init__(self, fixed: dict[str, Any], by_id: dict[str, dict[int, Any]]) -> None:
        self.fixed = fixed
        self.by_id = by_id

    def call(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        if tool in self.by_id:
            args = arguments or {}
            return self.by_id[tool][args["id"] if "id" in args else args["work_package_id"]]
        return self.fixed[tool]

    def map(self, tool: str, argument_sets: Iterable[dict[str, Any]]) -> list[Any]:
        return [self.call(tool, a) for a in argument_sets]


def raw_item(wp_id: int, kind: str, status: str, **attributes: Any) -> dict[str, Any]:
    return {"total": 1, "items": [{"id": wp_id, "subject": f"subject {wp_id}", "customField1": f"F-{wp_id}",
                                   "_links": {"type": {"title": kind}, "status": {"title": status}},
                                   **attributes}]}


class Details(unittest.TestCase):
    def test_shows_fields_the_type_has_relations_and_every_comment_in_order(self) -> None:
        gateway = CannedGateway(
            {"search_custom_fields": {"total": 3, "items": [
                {"id": 1, "name": "Ref"}, {"id": 34, "name": "Breaking"}, {"id": 37, "name": "Decision"}]}},
            {"search_work_packages": {
                5: raw_item(5, "Bug", "New", customField34=False,
                            description={"format": "markdown", "raw": "What is wrong"}),
                6: raw_item(6, "Input", "Closed")},
             "list_work_package_relations": {5: {"total": 1, "items": [{"type": "precedes", "_links": {
                 "from": {"href": "/api/v3/work_packages/6"}, "to": {"href": "/api/v3/work_packages/5"}}}]}},
             "list_work_package_comments": {5: {"total": 2, "items": [
                 {"createdAt": "2026-12-01T10:00:00Z", "comment": {"raw": "first"}},
                 {"createdAt": "2026-12-02T10:00:00Z", "comment": {"raw": "second"}}]}}},
        )
        shown = details.render(details.fetch(gateway, SETTINGS, [5]), None)
        self.assertIn("Breaking: no", shown)
        self.assertNotIn("Decision", shown)
        self.assertIn("follows F-6 #6 Closed", shown)
        self.assertIn("What is wrong", shown)
        self.assertLess(shown.index("first"), shown.index("second"))


class DefaultSettings(unittest.TestCase):
    def test_default_file_is_created_once_and_needs_the_projects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "openproject.toml"
            with unittest.mock.patch("planning.DEFAULT_SETTINGS_PATH", path):
                with self.assertRaisesRegex(ValueError, "milestone_project"):
                    read_settings(path)
            self.assertEqual(path.read_text(), DEFAULT_SETTINGS_TEMPLATE.read_text())
            with self.assertRaisesRegex(ValueError, "milestone_project"):
                read_settings(path)
            path.write_text(path.read_text() + "milestone_project = 5\n")
            self.assertEqual(read_settings(path).milestone_project, 5)


if __name__ == "__main__":
    unittest.main()


UPDATE_STATUSES = {"Closed": "/api/v3/statuses/12"}
UPDATE_LABELS = {"A": "/api/v3/labels/6", "unclear": "/api/v3/labels/7", "keep": "/api/v3/labels/8"}
# the Bug type has Breaking but not Ref
UPDATE_FIELDS = {"Breaking": ("customField34", "bool"), "Ref": ("customField1", "string")}
UPDATE_RAW = {"lockVersion": 3, "customField34": False,
              "_links": {"labels": [{"href": "/api/v3/labels/7", "title": "unclear"},
                                    {"href": "/api/v3/labels/8", "title": "keep"}]}}


class Update(unittest.TestCase):
    def body(self, *argv: str) -> dict[str, Any]:
        args = argparse.Namespace(status=None, version=None, add_label=[], remove_label=[], set=[])
        for option, value in zip(argv[::2], argv[1::2], strict=True):
            current = getattr(args, option)
            setattr(args, option, [*current, value] if isinstance(current, list) else value)
        return update.build(UPDATE_RAW, UPDATE_STATUSES, {}, UPDATE_LABELS, UPDATE_FIELDS, args)

    def test_keeps_other_labels_and_converts_fields(self) -> None:
        body = self.body("remove_label", "unclear", "add_label", "A", "set", "Breaking=yes", "status", "Closed")
        self.assertEqual(sorted(link["href"] for link in body["_links"]["labels"]),
                         ["/api/v3/labels/6", "/api/v3/labels/8"])
        self.assertIs(body["customField34"], True)
        self.assertEqual(body["lockVersion"], 3)

    def test_refuses_unknown_names_and_fields_the_type_lacks(self) -> None:
        for argv in (("status", "Done"), ("add_label", "urgent"), ("set", "Ref=F-1"), ("set", "Breaking=maybe")):
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                self.body(*argv)


class Deficits(unittest.TestCase):
    def test_counts_deficits_per_milestone_and_epic_with_the_share_of_work_done(self) -> None:
        def deficit(wp_id: int, version: int, parent: int | None = None, **changes: Any) -> WorkPackage:
            return replace(item(wp_id, version, kind="User story", parent=parent, work=None), **changes)

        items = [
            item(1, M3, kind="Epic", work=None),
            item(2, M2, kind="Milestone", work=None),
            deficit(10, M2, 1, total_work=4.0, total_remaining_work=1.0),
            deficit(3, M2, 1, status="Closed", closed=True, total_work=4.0, total_remaining_work=0.0),
            deficit(4, M2, 1, status="Rejected", closed=True, excluded=True, total_work=8.0, total_remaining_work=0.0),
            deficit(5, M3),
            item(6, M2, parent=10),
        ]
        plan_snapshot = replace(snapshot(items), types={"Task": False, "Epic": False, "User story": False,
                                                        "Milestone": True})
        report = deficits.render(SETTINGS, plan_snapshot, date(2026, 12, 11), links=False)
        self.assertIn("| R-2 | 2026-12-23 | 1 | 1 | 50% | 88% |", report)
        self.assertIn("| 0.5 | 2027-01-22 | 0 | 1 | 0% | no estimate |", report)
        self.assertIn("| All |  | 1 | 2 | 33% | 88% |", report)
        self.assertLess(report.index("### R-2"), report.index("### 0.5"))
        self.assertIn("**R-1 subject 1**: 1 closed, 1 open (50% closed), 88% of work done", report)
        self.assertIn("**Without Epic**: 0 closed, 1 open (0% closed), no estimate", report)
        epic_lines = [line for line in report.splitlines() if line.startswith("- R-")][:3]
        self.assertEqual(epic_lines, ["- R-3 subject 3: Closed, 100% of work done",
                                      "- R-4 subject 4: Rejected, not counted",
                                      "- R-10 subject 10: New, 75% of work done"])
        self.assertNotIn("R-6", report)
