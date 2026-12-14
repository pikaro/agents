"""Chosen custom fields, relations, description and comments of work packages, as Markdown.

Reads only the given work packages and the items they relate to. Relations
include the parent but not the children. Shows every comment, oldest first.
"""

import argparse
import sys
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from gateway import Gateway, GatewayError
from openproject import OpenProjectGateway, all_pages, custom_field_key, href_id
from planning import Settings, add_settings_argument, load_plan, read_settings


@dataclass(frozen=True)
class Detail:
    id: int
    ref: str | None
    type: str
    status: str
    subject: str
    # custom field name -> value as text, None where empty
    # a field the work package's type does not have is left out
    fields: dict[str, str | None]
    # (how this item relates, the other item), the parent included
    relations: list[tuple[str, str]]
    description: str | None
    # (date, text), oldest first
    comments: list[tuple[str, str]]


# relation type as the API names it from the from side -> (wording from that side, type from the to side)
_RELATIONS = {
    "follows": ("follows", "precedes"),
    "precedes": ("precedes", "follows"),
    "blocks": ("blocks", "blocked"),
    "blocked": ("is blocked by", "blocks"),
    "includes": ("includes", "partof"),
    "partof": ("is part of", "includes"),
    "requires": ("requires", "required"),
    "required": ("is required by", "requires"),
    "duplicates": ("duplicates", "duplicated"),
    "duplicated": ("is duplicated by", "duplicates"),
    "relates": ("relates to", "relates"),
}


def fetch(gateway: Gateway, settings: Settings, ids: list[int]) -> list[Detail]:
    keys = {name: custom_field_key(gateway, name) for name in settings.detail_fields}
    ref_key = custom_field_key(gateway, settings.ref_field) if settings.ref_field else None
    raws = _work_packages(gateway, ids)
    linked: dict[int, list[tuple[str, int]]] = {}
    for wp_id, listing in zip(ids, gateway.map("list_work_package_relations",
                                               ({"work_package_id": i} for i in ids)), strict=True):
        if listing["total"] != len(listing["items"]):
            raise ValueError(f"work package {wp_id}: listed {len(listing['items'])} of {listing['total']} relations")
        linked[wp_id] = [_relation(wp_id, r) for r in listing["items"]]
        parent = raws[wp_id]["_links"].get("parent") or {}
        if parent.get("href"):
            linked[wp_id].append(("child of", href_id(parent["href"])))
    others = raws | _work_packages(gateway, sorted({j for pairs in linked.values() for _, j in pairs} - raws.keys()))

    def describe(wp_id: int) -> str:
        raw = others[wp_id]
        ref = raw.get(ref_key) if ref_key else None
        return f"{ref + ' ' if ref else ''}#{wp_id} {raw['_links']['status']['title']}: {raw['subject']}"

    details = []
    for wp_id in ids:
        raw = raws[wp_id]
        links = raw["_links"]
        comments = all_pages(gateway, "list_work_package_comments", {"work_package_id": wp_id})
        details.append(Detail(
            id=wp_id,
            ref=raw.get(ref_key) if ref_key else None,
            type=links["type"]["title"],
            status=links["status"]["title"],
            subject=raw["subject"],
            fields={name: _text(raw[key] if key in raw else links[key])
                    for name, key in keys.items() if key in raw or key in links},
            relations=[(kind, describe(j)) for kind, j in linked[wp_id]],
            description=_text(raw.get("description")),
            comments=[(c["createdAt"][:10], _text(c["comment"]) or "") for c in comments],
        ))
    return details


def _work_packages(gateway: Gateway, ids: list[int]) -> dict[int, dict[str, Any]]:
    found = gateway.map("search_work_packages", ({"id": i, "level_of_detail": "full"} for i in ids))
    result = {}
    for wp_id, listing in zip(ids, found, strict=True):
        matches = [w for w in listing["items"] if w["id"] == wp_id]
        if len(matches) != 1:
            raise ValueError(f"work package {wp_id} not found")
        result[wp_id] = matches[0]
    return result


def _relation(wp_id: int, raw: dict[str, Any]) -> tuple[str, int]:
    """How the item relates to the other end of a relation, and that other item."""
    if raw["type"] not in _RELATIONS:
        raise ValueError(f"work package {wp_id}: unknown relation type {raw['type']!r}")
    from_id, to_id = href_id(raw["_links"]["from"]["href"]), href_id(raw["_links"]["to"]["href"])
    wording, reverse = _RELATIONS[raw["type"]]
    return (wording, to_id) if from_id == wp_id else (_RELATIONS[reverse][0], from_id)


def _text(value: Any) -> str | None:
    match value:
        case None | "" | {"href": None} | []:
            return None
        case bool():
            return "yes" if value else "no"
        case {"raw": raw}:
            return str(raw).strip() or None
        case {"title": title}:
            return str(title)
        case [*links]:
            return ", ".join(str(link.get("title")) for link in links)
        case _:
            return str(value)


def render(details: list[Detail], max_chars: int | None) -> str:
    def text(value: str) -> str:
        if max_chars is None or len(value) <= max_chars:
            return value
        return " ".join(value.split())[:max_chars] + "…"

    def indented(value: str) -> str:
        return text(value).replace("\n", "\n  ")

    out = []
    for d in details:
        out += [f"## {d.ref + ' ' if d.ref else ''}#{d.id} {d.type}, {d.status}: {d.subject}", ""]
        out += [f"- {name}: {indented(value) if value else 'none'}" for name, value in d.fields.items()]
        out += [f"- {kind} {other}" for kind, other in d.relations]
        out += ["", text(d.description) if d.description else "No description.", ""]
        out += [f"- {day}: {indented(comment)}" for day, comment in d.comments] or ["No comments."]
        out.append("")
    return "\n".join(out)


def resolve(settings: Settings, items: list[str]) -> list[int]:
    """Work package ids for ids and Refs, in the order given, a Ref expanded to every item carrying it."""
    refs = {item for item in items if not item.isdigit()}
    by_ref: dict[str, list[int]] = defaultdict(list)
    if refs:
        for wp in load_plan(settings).work_packages.values():
            if wp.ref in refs:
                by_ref[wp.ref].append(wp.id)
    if missing := sorted(refs - by_ref.keys()):
        raise ValueError(f"no work package in the plan's projects has the Ref {', '.join(missing)}")
    return [i for item in items for i in ([int(item)] if item.isdigit() else sorted(by_ref[item]))]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("items", nargs="+", metavar="ITEM",
                        help="work package id, or Ref, which reads the whole plan to find every item carrying it")
    add_settings_argument(parser)
    parser.add_argument("--max-chars", type=int, metavar="N",
                        help="shorten each description, field and comment to N characters, for a quick scan")
    args = parser.parse_args(argv)
    if args.max_chars is not None and args.max_chars < 1:
        parser.error("--max-chars must be positive")
    try:
        settings = read_settings(args.settings)
        ids = resolve(settings, args.items)
        with OpenProjectGateway() as gateway:
            print(render(fetch(gateway, settings, ids), args.max_chars))
    except (OSError, ValueError, GatewayError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
