#!/usr/bin/env python3
"""subs.py - subtitle toolkit for SRT and VTT files. Standard library only.

Commands
  shift    move every cue by a fixed amount
  convert  SRT <-> VTT
  split    break long cues into shorter ones, timed by text length
  merge    join cues that are separated by a small gap
  rtl      put a right-to-left mark before end punctuation in Arabic lines
  stats    cue count, duration, longest cue, characters per second
  check    report overlapping cues and cues that are too fast or too long
"""
import argparse
import re
import sys

TIME_RE = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})")


def parse_time(s):
    m = TIME_RE.search(s)
    if not m:
        raise ValueError("bad timestamp: %r" % s)
    h, mi, sec, ms = (int(x) for x in m.groups())
    return ((h * 60 + mi) * 60 + sec) * 1000 + ms


def fmt_time(ms, vtt=False):
    ms = max(0, int(round(ms)))
    h, rem = divmod(ms, 3600000)
    mi, rem = divmod(rem, 60000)
    s, msec = divmod(rem, 1000)
    sep = "." if vtt else ","
    return "%02d:%02d:%02d%s%03d" % (h, mi, s, sep, msec)


class Cue(object):
    __slots__ = ("start", "end", "lines")

    def __init__(self, start, end, lines):
        self.start = start
        self.end = end
        self.lines = lines

    @property
    def text(self):
        return "\n".join(self.lines)

    def clone(self, **kw):
        c = Cue(self.start, self.end, list(self.lines))
        for k, v in kw.items():
            setattr(c, k, v)
        return c


def parse(text):
    """Read SRT or VTT into cues. Ignores index numbers, NOTE blocks and styling."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n{2,}", text.strip())
    cues = []
    for block in blocks:
        lines = [l for l in block.split("\n") if l.strip() != ""]
        if not lines:
            continue
        if lines[0].strip().upper().startswith("WEBVTT") or lines[0].strip().upper().startswith("NOTE"):
            continue
        idx = 0
        if "-->" not in lines[0] and len(lines) > 1 and "-->" in lines[1]:
            idx = 1
        if "-->" not in lines[idx]:
            continue
        left, right = lines[idx].split("-->")
        start = parse_time(left)
        end = parse_time(right)
        body = lines[idx + 1:]
        if not body:
            continue
        cues.append(Cue(start, end, body))
    return cues


def render(cues, vtt=False):
    out = ["WEBVTT", ""] if vtt else []
    for i, c in enumerate(cues, 1):
        if not vtt:
            out.append(str(i))
        out.append("%s --> %s" % (fmt_time(c.start, vtt), fmt_time(c.end, vtt)))
        out.extend(c.lines)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def wrap(text, max_chars):
    """Greedy word wrap to at most max_chars per line. A single word longer than
    max_chars is kept whole on its own line rather than cut."""
    lines, cur = [], ""
    for w in text.split():
        cand = (cur + " " + w).strip()
        if len(cand) <= max_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def chunk_lines(lines, max_lines):
    """Group wrapped lines into blocks of at most max_lines lines."""
    return ["\n".join(lines[i:i + max_lines]) for i in range(0, len(lines), max_lines)]


def cmd_shift(args):
    by = parse_delta(args.by)
    cues = parse(read(args.input))
    for c in cues:
        c.start = max(0, c.start + by)
        c.end = max(0, c.end + by)
    cues.sort(key=lambda c: c.start)
    write(args.output, render(cues, args.output.lower().endswith(".vtt")))
    return "%d cues shifted by %+d ms" % (len(cues), by)


def parse_delta(s):
    s = s.strip().lower()
    sign = -1 if s.startswith("-") else 1
    s = s.lstrip("+-")
    total = 0
    for value, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(ms|s|m|h)?", s):
        v = float(value)
        unit = unit or "ms"
        total += v * {"ms": 1, "s": 1000, "m": 60000, "h": 3600000}[unit]
    return sign * int(round(total))


def cmd_convert(args):
    cues = parse(read(args.input))
    vtt = args.to == "vtt"
    write(args.output, render(cues, vtt))
    return "%d cues written as %s" % (len(cues), args.to.upper())


def cmd_split(args):
    cues = parse(read(args.input))
    out = []
    for c in cues:
        plain = " ".join(c.text.split())
        if len(plain) <= args.max_chars and len(c.lines) <= args.max_lines:
            out.append(c)
            continue
        chunks = chunk_lines(wrap(plain, args.max_chars), args.max_lines)
        total = sum(len(x) for x in chunks) or 1
        dur = c.end - c.start
        t = c.start
        for ch in chunks:
            span = int(round(dur * len(ch) / total))
            end = min(c.end, t + span)
            out.append(Cue(t, end, ch.split("\n")))
            t = end
    write(args.output, render(out, args.output.lower().endswith(".vtt")))
    return "%d cues in, %d cues out" % (len(cues), len(out))


def cmd_merge(args):
    cues = sorted(parse(read(args.input)), key=lambda c: c.start)
    out = []
    for c in cues:
        if out and c.start - out[-1].end <= args.gap and (c.end - out[-1].start) <= args.max_ms:
            prev = out[-1]
            joined = " ".join((prev.text + " " + c.text).split())
            prev.lines = wrap(joined, args.max_chars)[:args.max_lines]
            prev.end = c.end
        else:
            out.append(c.clone())
    write(args.output, render(out, args.output.lower().endswith(".vtt")))
    return "%d cues in, %d cues out" % (len(cues), len(out))


RLM = "\u200f"
ARABIC = re.compile(r"[\u0600-\u06ff]")


def cmd_rtl(args):
    cues = parse(read(args.input))
    changed = 0
    for c in cues:
        new_lines = []
        for line in c.lines:
            if ARABIC.search(line) and not line.startswith(RLM):
                line = RLM + line
                changed += 1
            new_lines.append(line)
        c.lines = new_lines
    write(args.output, render(cues, args.output.lower().endswith(".vtt")))
    return "%d lines marked right-to-left" % changed


def cmd_stats(args):
    cues = sorted(parse(read(args.input)), key=lambda c: c.start)
    if not cues:
        return "no cues found"
    dur = cues[-1].end - cues[0].start
    chars = sum(len(c.text.replace("\n", " ")) for c in cues)
    fastest = max(cues, key=lambda c: len(c.text) / max(1, (c.end - c.start) / 1000.0))
    cps = len(fastest.text) / max(1, (fastest.end - fastest.start) / 1000.0)
    longest = max(cues, key=lambda c: len(c.text))
    return ("cues: %d\nduration: %s\ncharacters: %d\naverage reading speed: %.1f chars/s\n"
            "fastest cue: %.1f chars/s at %s\nlongest cue: %d characters at %s") % (
        len(cues), fmt_time(dur), chars, chars / max(1, dur / 1000.0), cps,
        fmt_time(fastest.start), len(longest.text), fmt_time(longest.start))


def cmd_check(args):
    cues = sorted(parse(read(args.input)), key=lambda c: c.start)
    problems = []
    for i, c in enumerate(cues):
        dur = (c.end - c.start) / 1000.0
        cps = len(c.text.replace("\n", " ")) / max(0.1, dur)
        if c.end <= c.start:
            problems.append("cue at %s ends before it starts" % fmt_time(c.start))
        if cps > args.max_cps:
            problems.append("cue at %s reads at %.1f chars/s (limit %.1f)" % (fmt_time(c.start), cps, args.max_cps))
        if dur > args.max_seconds:
            problems.append("cue at %s lasts %.1fs (limit %.0fs)" % (fmt_time(c.start), dur, args.max_seconds))
        if i and c.start < cues[i - 1].end:
            problems.append("cue at %s overlaps the one before it" % fmt_time(c.start))
    return "\n".join(problems) if problems else "no problems found in %d cues" % len(cues)


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main(argv=None):
    p = argparse.ArgumentParser(description="Subtitle toolkit for SRT and VTT files.")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("shift", help="move every cue by a fixed amount, e.g. --by -1.5s")
    s.add_argument("input"); s.add_argument("output"); s.add_argument("--by", required=True)
    s.set_defaults(func=cmd_shift)

    s = sub.add_parser("convert", help="convert between SRT and VTT")
    s.add_argument("input"); s.add_argument("output"); s.add_argument("--to", choices=["srt", "vtt"], required=True)
    s.set_defaults(func=cmd_convert)

    s = sub.add_parser("split", help="split long cues into readable ones")
    s.add_argument("input"); s.add_argument("output")
    s.add_argument("--max-chars", type=int, default=42)
    s.add_argument("--max-lines", type=int, default=2)
    s.set_defaults(func=cmd_split)

    s = sub.add_parser("merge", help="join cues separated by a small gap")
    s.add_argument("input"); s.add_argument("output")
    s.add_argument("--gap", type=int, default=600, help="milliseconds")
    s.add_argument("--max-ms", type=int, default=7000, help="never make a cue longer than this")
    s.add_argument("--max-chars", type=int, default=42)
    s.add_argument("--max-lines", type=int, default=2)
    s.set_defaults(func=cmd_merge)

    s = sub.add_parser("rtl", help="add a right-to-left mark to Arabic lines")
    s.add_argument("input"); s.add_argument("output")
    s.set_defaults(func=cmd_rtl)

    s = sub.add_parser("stats", help="counts and reading speed")
    s.add_argument("input")
    s.set_defaults(func=cmd_stats)

    s = sub.add_parser("check", help="overlaps, fast cues, long cues")
    s.add_argument("input")
    s.add_argument("--max-cps", type=float, default=20.0)
    s.add_argument("--max-seconds", type=float, default=7.0)
    s.set_defaults(func=cmd_check)

    args = p.parse_args(argv)
    if not getattr(args, "func", None):
        p.print_help()
        return 2
    print(args.func(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
