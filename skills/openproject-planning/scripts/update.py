"""Change one work package: status, target version, labels, custom fields, and a comment.

Reads the work package first and sends one update with its lock version, so a
change made in between fails instead of being overwritten. The comment follows
only once the update has succeeded.
"""

import argparse
import sys
from pathlib import Path
from typing import Any

from gateway import GatewayError
from openproject import OpenProjectGateway, all_pages, href_id


def build(raw: dict[str, Any], statuses: dict[str, str], versions: dict[str, str], labels: dict[str, str],
          fields: dict[str, tuple[str, str]], args: argparse.Namespace) -> dict[str, Any]:
    """The update body for the requested changes, after checking every name against what OpenProject has."""
    links: dict[str, Any] = {}
    body: dict[str, Any] = {"lockVersion": raw["lockVersion"], "_links": links}
    if args.status:
        links["status"] = {"href": _known("status", statuses, args.status)}
    if args.version:
        links["targetVersions"] = [{"href": _known("version of the item's project", versions, args.version)}]
    if args.add_label or args.remove_label:
        current = {link["title"] for link in raw["_links"].get("labels") or []}
        for name in [*args.add_label, *args.remove_label]:
            _known("label", labels, name)
        wanted = (current - set(args.remove_label)) | set(args.add_label)
        links["labels"] = [{"href": labels[name]} for name in sorted(wanted)]
    for assignment in args.set:
        name, separator, value = assignment.partition("=")
        if not separator:
            raise ValueError(f"--set {assignment!r}: expected FIELD=VALUE")
        key, field_format = _known("custom field", fields, name)
        if key not in raw:
            raise ValueError(f"custom field {name!r}: the work package's type does not have it")
        body[key] = _field_value(name, field_format, value)
    if not links:
        del body["_links"]
    return body


def _known[T](kind: str, known: dict[str, T], name: str) -> T:
    if name not in known:
        raise ValueError(f"unknown {kind} {name!r}, expected one of: {', '.join(sorted(known))}")
    return known[name]


def _field_value(name: str, field_format: str, value: str) -> Any:
    match field_format:
        case "bool":
            if value not in ("yes", "no"):
                raise ValueError(f"custom field {name!r}: expected yes or no, got {value!r}")
            return value == "yes"
        case "text":
            return {"raw": value}
        case "string":
            return value
        case _:
            raise ValueError(f"custom field {name!r}: format {field_format!r} is not supported")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", type=int, help="work package id")
    parser.add_argument("--status", metavar="NAME")
    parser.add_argument("--version", metavar="NAME", help="the only target version, from the item's project")
    parser.add_argument("--add-label", action="append", default=[], metavar="NAME")
    parser.add_argument("--remove-label", action="append", default=[], metavar="NAME")
    parser.add_argument("--set", action="append", default=[], metavar="FIELD=VALUE",
                        help="custom field by name, yes or no for a boolean field")
    comment = parser.add_mutually_exclusive_group()
    comment.add_argument("--comment", metavar="TEXT")
    comment.add_argument("--comment-file", type=Path, metavar="FILE")
    args = parser.parse_args(argv)
    try:
        text = args.comment_file.read_text().strip() if args.comment_file else args.comment
        with OpenProjectGateway() as gateway:
            listing = gateway.call("search_work_packages", {"id": args.id, "level_of_detail": "full"})
            found = [w for w in listing["items"] if w["id"] == args.id]
            if len(found) != 1:
                raise ValueError(f"work package {args.id} not found")
            raw = found[0]
            project = href_id(raw["_links"]["project"]["href"])
            statuses = {s["name"]: s["_links"]["self"]["href"]
                        for s in gateway.call("list_statuses")["_embedded"]["elements"]}
            versions = {v["name"]: v["_links"]["self"]["href"] for v in all_pages(gateway, "search_versions", {})
                        if href_id(v["_links"]["definingProject"]["href"]) == project}
            labels = {label["name"]: label["_links"]["self"]["href"]
                      for label in all_pages(gateway, "search_labels", {})}
            fields = {f["name"]: (f"customField{f['id']}", f["fieldFormat"])
                      for f in all_pages(gateway, "search_custom_fields", {})}
            body = build(raw, statuses, versions, labels, fields, args)
            if len(body) > 1:
                gateway.call("update_work_package", {"id": args.id, "data": body})
            if text:
                gateway.call("create_work_package_comment", {"work_package_id": args.id, "comment": text})
    except (OSError, ValueError, GatewayError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    changed = [option for option in ("status", "version", "add_label", "remove_label", "set") if getattr(args, option)]
    print(f"#{args.id}: changed {', '.join(changed) or 'nothing'}{', commented' if text else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
