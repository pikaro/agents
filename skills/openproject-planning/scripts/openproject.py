"""Loads the planning data of OpenProject projects through the MCP gateway."""

import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from gateway import Gateway, GatewayError


class OpenProjectGateway(Gateway):
    """Gateway that also raises for the refusals the OpenProject server reports as normal results."""

    def call(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        result = super().call(tool, arguments)
        # a refused request, such as a failed validation, comes back as {"error": ...}
        if isinstance(result, dict) and result.keys() == {"error"}:
            raise GatewayError(f"{tool}: {result['error']}")
        return result


_DURATION = re.compile(
    r"P(?:(?P<d>\d+(?:\.\d+)?)D)?(?:T(?:(?P<h>\d+(?:\.\d+)?)H)?(?:(?P<m>\d+(?:\.\d+)?)M)?(?:(?P<s>\d+(?:\.\d+)?)S)?)?")


@dataclass(frozen=True)
class Version:
    id: int
    name: str
    end: date | None
    project_id: int
    project: str


@dataclass(frozen=True)
class Principal:
    # API path, such as /api/v3/users/7 or /api/v3/groups/3
    href: str
    name: str


@dataclass(frozen=True)
class WorkPackage:
    id: int
    project_id: int
    project: str
    subject: str
    type: str
    status: str
    closed: bool
    version_ids: tuple[int, ...]
    parent_id: int | None
    # hours; None where the field is empty
    work: float | None
    remaining_work: float | None
    # value of the configured reference custom field, if any
    ref: str | None
    assignee: Principal | None
    # OpenProject's "Accountable", called responsible in the API
    accountable: Principal | None
    labels: tuple[str, ...]
    # the status is excluded from totals, a setting of the status in OpenProject
    excluded: bool = False
    # OpenProject's sums over the item and its descendants, in hours; None where it shows none
    total_work: float | None = None
    total_remaining_work: float | None = None


@dataclass(frozen=True)
class Relation:
    id: int
    # OpenProject relation type as stored, e.g. "follows" or "includes"
    kind: str
    from_id: int
    to_id: int


@dataclass(frozen=True)
class Snapshot:
    work_packages: dict[int, WorkPackage]
    relations: tuple[Relation, ...]
    versions: dict[int, Version]
    # type name -> whether OpenProject treats the type as a milestone
    types: dict[str, bool]
    statuses: frozenset[str]
    labels: frozenset[str]
    # hrefs of the user's accounts, whose decisions are the user's own
    user_hrefs: frozenset[str]


def load(gateway: Gateway, project_ids: list[int], ref_field: str | None,
         user_names: frozenset[str]) -> Snapshot:
    """Read every work package of the projects, closed ones included, with their relations."""
    user_hrefs = _user_hrefs(gateway, user_names)
    statuses = {s["id"]: s for s in gateway.call("list_statuses")["_embedded"]["elements"]}
    types = {t["name"]: t["isMilestone"] for t in gateway.call("list_types")["_embedded"]["elements"]}
    ref_key = custom_field_key(gateway, ref_field) if ref_field else None
    versions = {v["id"]: _version(v) for v in all_pages(gateway, "search_versions", {})}
    labels = frozenset(label["name"] for label in all_pages(gateway, "search_labels", {}))
    raw = [w for pid in project_ids for w in all_pages(
        gateway, "search_work_packages", {"project_id": pid, "level_of_detail": "full"})]
    work_packages = {w["id"]: _work_package(w, statuses, ref_key) for w in raw}
    relations: dict[int, Relation] = {}
    arguments = [{"work_package_id": i} for i in work_packages]
    for argument, listing in zip(arguments, gateway.map("list_work_package_relations", arguments), strict=True):
        # the tool has no pages, so a shortened listing cannot be completed
        _check_complete("list_work_package_relations", argument, listing["total"], listing["items"])
        for r in listing["items"]:
            links = r["_links"]
            relations[r["id"]] = Relation(r["id"], r["type"], href_id(links["from"]["href"]),
                                          href_id(links["to"]["href"]))
    return Snapshot(work_packages, tuple(relations.values()), versions, types,
                    frozenset(s["name"] for s in statuses.values()), labels, user_hrefs)


def _user_hrefs(gateway: Gateway, names: frozenset[str]) -> frozenset[str]:
    """Hrefs of the users with one of the display names, each of which must match an account."""
    found: dict[str, set[str]] = {name: set() for name in names}
    for user in all_pages(gateway, "search_users", {}):
        if user["name"] in found:
            found[user["name"]].add(user["_links"]["self"]["href"])
    if missing := sorted(name for name, hrefs in found.items() if not hrefs):
        raise ValueError(f"no user has the name: {', '.join(missing)}")
    return frozenset(href for hrefs in found.values() for href in hrefs)


def all_pages(gateway: Gateway, tool: str, arguments: dict[str, Any]) -> list[dict[str, Any]]:
    """Every item of a paged listing, with the page size the first page shows."""
    first = gateway.call(tool, {**arguments, "page": 1})
    items = list(first["items"])
    if 0 < len(items) < first["total"]:
        pages = math.ceil(first["total"] / len(items))
        for page in gateway.map(tool, ({**arguments, "page": p} for p in range(2, pages + 1))):
            items.extend(page["items"])
    _check_complete(tool, arguments, first["total"], items)
    return items


def _check_complete(tool: str, arguments: dict[str, Any], total: int, items: list[dict[str, Any]]) -> None:
    if len(items) != total:
        raise ValueError(f"{tool} {arguments}: listed {len(items)} of {total} items")


def custom_field_key(gateway: Gateway, name: str) -> str:
    """The work package attribute that holds the custom field of this name."""
    matches = [f["id"] for f in all_pages(gateway, "search_custom_fields", {}) if f["name"] == name]
    if len(matches) != 1:
        raise ValueError(f"custom field {name!r}: expected exactly one, found {len(matches)}")
    return f"customField{matches[0]}"


def _version(raw: dict[str, Any]) -> Version:
    project = raw["_links"]["definingProject"]
    return Version(raw["id"], raw["name"], _date(raw.get("endDate")), href_id(project["href"]), project["title"])


def _work_package(raw: dict[str, Any], statuses: dict[int, dict[str, Any]], ref_key: str | None) -> WorkPackage:
    links = raw["_links"]
    status = statuses[href_id(links["status"]["href"])]
    return WorkPackage(
        id=raw["id"],
        project_id=href_id(links["project"]["href"]),
        project=links["project"]["title"],
        subject=raw["subject"],
        type=links["type"]["title"],
        status=status["name"],
        closed=status["isClosed"],
        version_ids=tuple(href_id(v["href"]) for v in links.get("targetVersions") or []),
        parent_id=href_id(links["parent"]["href"]) if (links.get("parent") or {}).get("href") else None,
        work=_hours(raw["id"], raw.get("estimatedTime")),
        remaining_work=_hours(raw["id"], raw.get("remainingTime")),
        ref=raw.get(ref_key) if ref_key else None,
        assignee=_principal(links.get("assignee")),
        accountable=_principal(links.get("responsible")),
        labels=tuple(label["title"] for label in links.get("labels") or []),
        excluded=status["excludedFromTotals"],
        total_work=_hours(raw["id"], raw.get("derivedEstimatedTime")),
        total_remaining_work=_hours(raw["id"], raw.get("derivedRemainingTime")),
    )


def _principal(link: dict[str, Any] | None) -> Principal | None:
    return Principal(link["href"], link["title"]) if link and link.get("href") else None


def _hours(wp_id: int, duration: str | None) -> float | None:
    if duration is None:
        return None
    match = _DURATION.fullmatch(duration)
    if not match:
        raise ValueError(f"work package {wp_id}: cannot parse duration {duration!r}")
    part = {k: float(v) if v else 0.0 for k, v in match.groupdict().items()}
    # ISO 8601 day of the API is 24 hours, not a working day
    return part["d"] * 24 + part["h"] + part["m"] / 60 + part["s"] / 3600


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def href_id(href: str) -> int:
    return int(href.rsplit("/", 1)[1])
