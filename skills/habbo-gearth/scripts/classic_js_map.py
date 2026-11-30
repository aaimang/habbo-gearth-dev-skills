#!/usr/bin/env python3
"""Packet maps for the official Habbo HTML5 client ("classic-js").

Standard library only, Python 3.9+. See references/html5-classic-js.md.

Commands:
  fetch REV [-o DIR]            download HabboAirLauncher.browser.js of a build
                                (REV like 119_classic-js-1cffb05d3688)
  registry LAUNCHER [--json]    list the message registry (this.composers / this.events)
  check MAP LAUNCHER            map ids that the launcher does not register
  port OLD_MAP OLD_JS NEW_JS -o OUT
                                carry the names of a map to a new client build
  install MAP [--pin]           write MAP into G-Earth's Nitro cache (beta-29) so G-Earth
                                and extensions get the names; --pin keeps it in use
  restore                       remove the installed map, put the backup back
  lookup MAP KEY                find a message by name, HTML5 id or AIR id
  selftest                      offline checks

Port grades:
  unique            the class body occurs once in each build
  ordered           the body repeats, the same number of times in both builds
  ordered-anchored  the count differs, but the nearest unique matches keep the offset
  uncertain         the count differs and similar classes were added nearby (a guess)
  changed           the body changed; matched by place and similarity, layout may differ
"""

from __future__ import annotations

import argparse
import collections
import difflib
import json
import os
import re
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

CDN = "https://images.habbo.com/habbo-clients/classic-js/prod/{rev}/habbo-air/HabboAirLauncher.browser.js"

# G-Earth 1.5.4-beta-29 gives every Nitro connection this hotel version and reads names
# from the Sulek cache file below; it re-downloads files older than 5 minutes.
NITRO_HOTEL_VERSION = "PRODUCTION-201611291003-338511768"
CACHE_NAME = "SULEK_API-NITRO-" + NITRO_HOTEL_VERSION
BACKUP_SUFFIX = ".classic-js-backup"
MARKER = "classicJsMapRevision"
GEARTH_CACHE_MAX_AGE_S = 5 * 60
PIN_MTIME = 4102444800  # 2100-01-01 UTC: G-Earth only checks "modified after now - 5 min"
DIRECTIONS = ("incoming", "outgoing")

REGISTRY = re.compile(r"this\.(composers|events)\[([0-9e.]+)\]=([A-Za-z_$][\w$]*)")
CLASS_DEF = re.compile(r"(?<![\w$.])([A-Za-z_$][\w$]*)=class\b")
NAMESPACE = re.compile(r'static\{\w+\(this,"(_i[0-9a-f]{14})"\)\}')
PARSER_REF = re.compile(r"super\(\w+,([A-Za-z_$][\w$]*)\)")
REVISION = re.compile(r'"(\d+_classic-js-[0-9a-f]+)"')
HASHED = re.compile(r"_[ri][0-9a-f]{14}")
TOKEN = re.compile(r"[A-Za-z_$][\w$]*")
KEEP_WORDS = frozenset({
    "class", "extends", "static", "super", "this", "return", "let", "const", "var", "new", "if",
    "else", "for", "of", "in", "while", "do", "break", "continue", "function", "true", "false",
    "null", "void", "typeof", "get", "set", "constructor",
})
MAX_MINIFIED_LEN = 3  # minified names are short or contain "$"; longer names are stable
CONFIDENT_GRADES = frozenset({"unique", "ordered", "ordered-anchored"})
DIRECTION_OF = {"composers": "outgoing", "events": "incoming"}
_SUFFIX = re.compile(r"(((Message)?Composer)|((Message)?Event))$")


def default_cache_dir() -> Path:
    """Returns G-Earth's cache folder on macOS (the app bundle sets -Dgearth.cache.dir).

    On Windows and Linux G-Earth uses <its folder>/Cache: pass --cache-dir there.
    """
    return Path.home() / "Library" / "Caches" / "G-Earth"


# ---------------------------------------------------------------- map basics


def short_name(name: str) -> str:
    """Strips Composer/Event the same way G-Earth does for Sulek names."""
    return _SUFFIX.sub("", name)


def parse_id(value: object) -> int:
    """Parses a header id, including JS literals such as "4e3" (= 4000).

    Raises:
        ValueError: The value is not a whole number from 0 to 65535.
    """
    number = float(str(value))
    if not number.is_integer() or not 0 <= number <= 0xFFFF:
        raise ValueError(f"not a valid header id: {value!r}")
    return int(number)


def load_map(path: Path) -> dict:
    """Reads a map file with messages.incoming and messages.outgoing lists."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if "messages" not in data or not all(d in data["messages"] for d in DIRECTIONS):
        raise ValueError(f"{path}: no messages.incoming / messages.outgoing")
    return data


def to_sulek(data: dict) -> dict:
    """Converts a map to the Sulek shape G-Earth reads (int id + name, sorted).

    Raises:
        ValueError: A direction has a duplicate id or name.
    """
    out: dict = {MARKER: data.get("revision", "unknown"), "messages": {}}
    for direction in DIRECTIONS:
        seen_ids, seen_names, rows = set(), set(), []
        for entry in data["messages"][direction]:
            name = entry.get("name")
            if not name:
                continue
            header_id = parse_id(entry["id"])
            if header_id in seen_ids:
                raise ValueError(f"{direction}: duplicate id {header_id}")
            if short_name(name) in seen_names:
                raise ValueError(f"{direction}: duplicate name {name}")
            seen_ids.add(header_id)
            seen_names.add(short_name(name))
            rows.append({"id": header_id, "name": name})
        out["messages"][direction] = sorted(rows, key=lambda r: r["id"])
    return out


# ---------------------------------------------------------------- launcher registry


@dataclass(frozen=True)
class Entry:
    """One registered message class in a client build."""

    direction: str
    id: int
    cls: str
    pos: int
    namespace: str
    key: str


def class_body(js: str, start: int) -> str:
    """Returns the class text from start to its closing brace (skips quoted braces)."""
    i = js.index("{", start)
    depth, quote = 0, None
    while i < len(js):
        ch = js[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'`":
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return js[start : i + 1]
        i += 1
    return js[start : start + 2000]


def normalize(text: str) -> str:
    """Hides names that change per build, so the same class gives the same key."""
    text = HASHED.sub("_H", text)

    def keep_or_mask(m: re.Match) -> str:
        word = m.group(0)
        if word in KEEP_WORDS or (len(word) > MAX_MINIFIED_LEN and "$" not in word):
            return word
        return "_M"

    return TOKEN.sub(keep_or_mask, text)


def read_build(js: str) -> list[Entry]:
    """Reads the message registry of one build, in registration order.

    Raises:
        ValueError: No registry, or a registered class has no definition.
    """
    defs = {m.group(1): m.start() for m in CLASS_DEF.finditer(js)}
    entries = []
    for pos, (kind, raw_id, cls) in enumerate(REGISTRY.findall(js)):
        if cls not in defs:
            raise ValueError(f"no definition for registered class {cls}")
        body = class_body(js, defs[cls]).split("=", 1)[1]
        parser = ""
        ref = PARSER_REF.search(body)
        if ref and ref.group(1) in defs:
            parser = class_body(js, defs[ref.group(1)]).split("=", 1)[1]
        ns = NAMESPACE.search(body)
        entries.append(
            Entry(DIRECTION_OF[kind], int(float(raw_id)), cls, pos, ns.group(1) if ns else "",
                  normalize(body) + "||" + normalize(parser))
        )
    if not entries:
        raise ValueError("no this.composers[...] / this.events[...] registry found")
    return entries


def read_revision(js: str) -> str:
    """Finds the build name (for example 119_classic-js-1cffb05d3688) or "unknown"."""
    m = REVISION.search(js)
    return m.group(1) if m else "unknown"


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def align(old: list[Entry], new: list[Entry]) -> dict:
    """Matches old entries to new ones: (direction, old id) -> (new entry, grade, similarity)."""
    result: dict = {}
    for direction in ("outgoing", "incoming"):
        a = [e for e in old if e.direction == direction]
        b = [e for e in new if e.direction == direction]
        count_a = collections.Counter(e.key for e in a)
        count_b = collections.Counter(e.key for e in b)
        matcher = difflib.SequenceMatcher(None, [e.key for e in a], [e.key for e in b], autojunk=False)
        pairs = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    x, y = a[i1 + k], b[j1 + k]
                    if count_a[x.key] == 1 and count_b[x.key] == 1:
                        grade = "unique"
                    elif count_a[x.key] == count_b[x.key]:
                        grade = "ordered"
                    else:
                        grade = "count-differs"
                    pairs.append((x, y, grade, 1.0))
            elif tag == "replace":
                # Best similarity first; on a tie keep the registration order.
                scored = sorted(
                    (-_ratio(a[i].key, b[j].key), abs((i - i1) - (j - j1)), i, j)
                    for i in range(i1, i2)
                    for j in range(j1, j2)
                )
                used_a, used_b = set(), set()
                for neg_score, _, i, j in scored:
                    if i in used_a or j in used_b:
                        continue
                    used_a.add(i)
                    used_b.add(j)
                    pairs.append((a[i], b[j], "changed", -neg_score))

        anchors = sorted((x.pos, y.pos) for x, y, g, _ in pairs if g == "unique")
        for x, y, grade, score in pairs:
            if grade == "count-differs":
                before = [q for q in anchors if q[0] < x.pos]
                after = [q for q in anchors if q[0] > x.pos]
                offsets = {y.pos - x.pos}
                if before and after:
                    offsets |= {before[-1][1] - before[-1][0], after[0][1] - after[0][0]}
                    grade = "ordered-anchored" if len(offsets) == 1 else "uncertain"
                else:
                    grade = "uncertain"
            result[(direction, x.id)] = (y, grade, score)
    return result


def port(old_map: dict, old_js: str, new_js: str) -> tuple:
    """Makes a map for the new build from the map of the old build.

    Returns:
        (new map, collections.Counter of grades; "missing" for no match)

    Raises:
        ValueError: The old map does not agree with the old script's registry.
    """
    old, new = read_build(old_js), read_build(new_js)
    by_old = {(e.direction, e.id): e for e in old}
    matches = align(old, new)
    grades: collections.Counter = collections.Counter()
    out: dict = {"revision": read_revision(new_js), "portedFrom": old_map.get("revision"), "messages": {}}
    for direction in ("outgoing", "incoming"):
        rows = []
        for entry in old_map["messages"][direction]:
            old_id = parse_id(entry["id"])
            src = by_old.get((direction, old_id))
            if src is None:
                if old_id == 4000:  # ClientHello / DisconnectReason are not in the registry
                    rows.append(dict(entry, portGrade="special"))
                    grades["special"] += 1
                    continue
                raise ValueError(f"old map {direction} {old_id} is not in the old script's registry")
            if entry.get("asClass", src.cls) != src.cls:
                raise ValueError(f"old map {direction} {old_id} names class {entry['asClass']}, script has {src.cls}")
            match = matches.get((direction, old_id))
            if match is None:
                grades["missing"] += 1
                continue
            dst, grade, score = match
            grades[grade] += 1
            row = dict(entry)
            row.update(
                id=str(dst.id), asNamespace=dst.namespace, asClass=dst.cls,
                IsConfident=bool(entry.get("IsConfident")) and grade in CONFIDENT_GRADES,
                portGrade=grade, portSimilarity=round(score, 3),
            )
            if grade == "changed":
                row["layoutMayHaveChanged"] = True
            rows.append(row)
        out["messages"][direction] = rows
    return out, grades


def check(data: dict, js: str) -> list:
    """Returns (direction, id, name) for map entries the launcher does not register (except 4000)."""
    registered = {(e.direction, e.id) for e in read_build(js)}
    return [
        (d, parse_id(x["id"]), x.get("name", ""))
        for d in DIRECTIONS
        for x in data["messages"][d]
        if (d, parse_id(x["id"])) not in registered and parse_id(x["id"]) != 4000
    ]


# ---------------------------------------------------------------- G-Earth cache


def is_ours(path: Path) -> bool:
    """True if the cache file was written by this script."""
    try:
        return MARKER in json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False


def install(map_path: Path, cache_dir: Path, pin: bool = False) -> Path:
    """Writes the map into G-Earth's Nitro cache file (atomic; a foreign file is backed up).

    Args:
        map_path: Map file.
        cache_dir: G-Earth cache folder.
        pin: Set the modified time to 2100 so G-Earth never replaces the file.
    """
    sulek = to_sulek(load_map(map_path))
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / CACHE_NAME
    backup = cache_dir / (CACHE_NAME + BACKUP_SUFFIX)
    if target.exists() and not is_ours(target):
        os.replace(target, backup)
        print(f"Backed up the old file to {backup}")
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(sulek), encoding="utf-8")
    os.replace(tmp, target)
    if pin:
        os.utime(target, (PIN_MTIME, PIN_MTIME))
    counts = {d: len(sulek["messages"][d]) for d in DIRECTIONS}
    print(f"Installed {sulek[MARKER]} to {target}" + (" (pinned)" if pin else " (G-Earth replaces it after 5 min)"))
    print(f"  incoming: {counts['incoming']}  outgoing: {counts['outgoing']}")
    return target


def restore(cache_dir: Path) -> None:
    """Removes the installed file and puts the backup back, if there is one."""
    target = cache_dir / CACHE_NAME
    backup = cache_dir / (CACHE_NAME + BACKUP_SUFFIX)
    if target.exists() and is_ours(target):
        target.unlink()
        print(f"Removed {target}")
    if backup.exists():
        os.replace(backup, target)
        print(f"Restored {target}")
    print("Done. G-Earth downloads the normal Nitro names on its next connect.")


def lookup(data: dict, key: str) -> list:
    """Finds messages by full or short name (any case), HTML5 id or AIR id."""
    lines = []
    for direction in DIRECTIONS:
        for entry in data["messages"][direction]:
            html5_id, air_id = parse_id(entry["id"]), entry.get("airId")
            name = entry.get("name", "")
            if key.lower() in (name.lower(), short_name(name).lower()) or key in (str(html5_id), str(air_id)):
                sure = "confident" if entry.get("IsConfident") else "not confident"
                lines.append(f"{direction:8s} html5={html5_id:<5d} air={air_id!s:<5s} {short_name(name)} ({sure}) "
                             f"{entry.get('structure')}")
    return lines


def fetch(rev: str, out_dir: Path) -> Path:
    """Downloads the launcher of one build from the public CDN."""
    if not re.fullmatch(r"\d+_classic-js-[0-9a-f]+", rev):
        raise ValueError(f"not a classic-js build name: {rev!r}")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"HabboAirLauncher-{rev}.js"
    request = urllib.request.Request(CDN.format(rev=rev), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as response:  # fixed https CDN URL
        target.write_bytes(response.read())
    print(f"Saved {target} ({target.stat().st_size} bytes)")
    return target


# ---------------------------------------------------------------- selftest


def _fake_build(rev: str, composers: list, events: list) -> str:
    """Makes a tiny launcher: classes plus a registry, shaped like the real one."""
    parts, reg = [f'var V="{rev}";'], []
    for kind, items in (("composers", composers), ("events", events)):
        for header, cls, body in items:
            ns = "%014x" % (abs(hash((rev, cls))) % (16**14))
            parts.append(f'var {cls}=class{{static{{n(this,"_i{ns}")}}{body}}};')
            reg.append(f"this.{kind}[{header}]={cls}")
    return "".join(parts) + "function R(){" + ",".join(reg) + "}"


def selftest() -> int:
    """Offline checks of parsing, porting, checking and installing."""
    old_js = _fake_build(
        "114_classic-js-aaaaaaaaaaaa",
        [(3335, "Ab", "getMessageArray(){return[]}"),
         ("2385", "Cd", "getMessageArray(){return[this.text,this.style,this.slot]}"),
         (1647, "Ef", "getMessageArray(){return[this.sign]}"),
         (1915, "Gh", "getMessageArray(){return[this.dance]}")],
        [(3091, "Ij", "parse(e){this.users=e.readInt()}")],
    )
    new_js = _fake_build(
        "119_classic-js-bbbbbbbbbbbb",
        [(3279, "xH", "getMessageArray(){return[]}"),
         (777, "Zz", "getMessageArray(){return[this.brandNewThing]}"),
         (1385, "qQ", "getMessageArray(){return[this.text,this.style,this.slot]}"),
         (99, "Ef", "getMessageArray(){return[this.sign,this.extraField]}"),
         (1916, "Gh", "getMessageArray(){return[this.dance]}")],
        [(1234, "Ij", "parse(e){this.users=e.readInt()}")],
    )
    old_map = {"revision": "114_classic-js-aaaaaaaaaaaa", "messages": {
        "outgoing": [{"id": "3335", "name": "InitDiffieHandshakeMessageComposer", "asClass": "Ab", "IsConfident": True},
                     {"id": "2385", "name": "ChatMessageComposer", "airId": "3463", "asClass": "Cd", "IsConfident": True},
                     {"id": "1647", "name": "SignMessageComposer", "asClass": "Ef", "IsConfident": True},
                     {"id": "1915", "name": "DanceMessageComposer", "asClass": "Gh", "IsConfident": True},
                     {"id": "4e3", "name": "ClientHelloMessageComposer", "IsConfident": True}],
        "incoming": [{"id": "3091", "name": "UsersMessageEvent", "asClass": "Ij", "IsConfident": True}]}}

    failures = 0

    def ok(cond: bool, what: str) -> None:
        nonlocal failures
        if not cond:
            failures += 1
            print("FAIL", what)

    ok(parse_id("4e3") == 4000 and parse_id("12") == 12, "parse_id")
    ok(short_name("ChatMessageComposer") == "Chat" and short_name("UsersMessageEvent") == "Users", "short_name")
    ok(len(read_build(new_js)) == 6 and read_revision(new_js) == "119_classic-js-bbbbbbbbbbbb", "read_build")
    new_map, grades = port(old_map, old_js, new_js)
    ids = {x["name"]: (x["id"], x.get("portGrade")) for x in new_map["messages"]["outgoing"]}
    ok(ids["ChatMessageComposer"] == ("1385", "unique"), f"port chat {ids.get('ChatMessageComposer')}")
    ok(ids["InitDiffieHandshakeMessageComposer"][0] == "3279", "port init diffie")
    ok(ids["DanceMessageComposer"] == ("1916", "unique"), "port dance")
    ok(ids["SignMessageComposer"][0] == "99" and ids["SignMessageComposer"][1] == "changed", "port changed class")
    ok(ids["ClientHelloMessageComposer"][1] == "special", "port keeps 4000")
    ok(new_map["messages"]["incoming"][0]["id"] == "1234", "port incoming")
    ok(grades["special"] == 1 and sum(grades.values()) == 6, f"grades {dict(grades)}")
    ok(check(new_map, new_js) == [], "check ported map is clean")
    ok(check(old_map, new_js) != [], "check finds stale ids")
    ok(any("html5=1385" in line for line in lookup(new_map, "chat")), "lookup")
    sulek = to_sulek(new_map)
    ok(sulek["messages"]["outgoing"][0]["id"] == 99, "to_sulek sorted ints")

    with tempfile.TemporaryDirectory() as tmp:
        cache = Path(tmp)
        (cache / CACHE_NAME).write_text('{"messages": {"incoming": [], "outgoing": []}}')
        map_file = cache / "map.json"
        map_file.write_text(json.dumps(new_map))
        target = install(map_file, cache, pin=True)
        ok(is_ours(target) and (cache / (CACHE_NAME + BACKUP_SUFFIX)).exists(), "install with backup")
        ok(target.stat().st_mtime == PIN_MTIME, "pin")
        install(map_file, cache)
        ok(not is_ours(cache / (CACHE_NAME + BACKUP_SUFFIX)), "second install keeps the backup")
        restore(cache)
        ok(not is_ours(cache / CACHE_NAME) and not (cache / (CACHE_NAME + BACKUP_SUFFIX)).exists(), "restore")

    if failures:
        print(f"selftest FAILED ({failures})")
        return 1
    print("selftest OK")
    return 0


# ---------------------------------------------------------------- command line


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache-dir", type=Path, default=None, help="G-Earth cache folder (default: macOS path)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch")
    p.add_argument("rev")
    p.add_argument("-o", "--out-dir", type=Path, default=Path("."))
    p = sub.add_parser("registry")
    p.add_argument("launcher", type=Path)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("check")
    p.add_argument("map", type=Path)
    p.add_argument("launcher", type=Path)
    p = sub.add_parser("port")
    p.add_argument("old_map", type=Path)
    p.add_argument("old_js", type=Path)
    p.add_argument("new_js", type=Path)
    p.add_argument("-o", "--out", type=Path, required=True)
    p = sub.add_parser("install")
    p.add_argument("map", type=Path)
    p.add_argument("--pin", action="store_true", help="keep the file in use (modified time 2100)")
    sub.add_parser("restore")
    p = sub.add_parser("lookup")
    p.add_argument("map", type=Path)
    p.add_argument("key")
    sub.add_parser("selftest")
    args = parser.parse_args(argv)
    cache_dir = args.cache_dir or default_cache_dir()

    def read(path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="replace")

    if args.cmd == "selftest":
        return selftest()
    if args.cmd == "fetch":
        fetch(args.rev, args.out_dir)
    elif args.cmd == "registry":
        js = read(args.launcher)
        entries = read_build(js)
        if args.json:
            print(json.dumps([{"direction": e.direction, "id": e.id, "class": e.cls} for e in entries], indent=1))
        else:
            counts = collections.Counter(e.direction for e in entries)
            print(f"{read_revision(js)}: outgoing {counts['outgoing']}, incoming {counts['incoming']}")
    elif args.cmd == "check":
        stray = check(load_map(args.map), read(args.launcher))
        for direction, header, name in stray:
            print(f"not registered: {direction} {header} {name}")
        print(f"{len(stray)} map entries not in the launcher's registry")
        return 1 if stray else 0
    elif args.cmd == "port":
        new_map, grades = port(load_map(args.old_map), read(args.old_js), read(args.new_js))
        args.out.write_text(json.dumps(new_map, indent=2), encoding="utf-8")
        print(f"Wrote {new_map['revision']} to {args.out}")
        print("  grades: " + ", ".join(f"{g}={n}" for g, n in sorted(grades.items())))
    elif args.cmd == "install":
        install(args.map, cache_dir, pin=args.pin)
    elif args.cmd == "restore":
        restore(cache_dir)
    elif args.cmd == "lookup":
        lines = lookup(load_map(args.map), args.key)
        print("\n".join(lines) if lines else f"No match for {args.key!r}")
        return 0 if lines else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
