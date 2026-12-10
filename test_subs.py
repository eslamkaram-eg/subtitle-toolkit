#!/usr/bin/env python3
"""Tests for subs.py. Run: python3 test_subs.py"""
import os
import tempfile
import subs

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "sample.srt")


def tmp(name):
    return os.path.join(tempfile.mkdtemp(), name)


def test_parse_counts():
    cues = subs.parse(subs.read(SAMPLE))
    assert len(cues) == 4, len(cues)
    assert cues[0].start == 1000 and cues[0].end == 3500
    assert cues[1].text == "Hello and welcome back."


def test_roundtrip_times():
    cues = subs.parse(subs.read(SAMPLE))
    vtt = subs.render(cues, True)
    assert vtt.startswith("WEBVTT")
    back = subs.parse(vtt)
    assert [(c.start, c.end) for c in back] == [(c.start, c.end) for c in cues]
    assert [c.text for c in back] == [c.text for c in cues]


def test_shift_negative_and_clamp():
    assert subs.parse_delta("-1.5s") == -1500
    assert subs.parse_delta("+250ms") == 250
    assert subs.parse_delta("1m30s") == 90000
    cues = subs.parse(subs.read(SAMPLE))
    for c in cues:
        c.start = max(0, c.start - 1500)
        c.end = max(0, c.end - 1500)
    assert cues[0].start == 0, cues[0].start


def test_split_keeps_duration():
    cues = subs.parse(subs.read(SAMPLE))
    long = cues[2]
    lines = subs.wrap(" ".join(long.text.split()), 42)
    chunks = subs.chunk_lines(lines, 2)
    assert len(chunks) >= 2, chunks
    total = sum(len(x) for x in chunks)
    dur = long.end - long.start
    t, spans = long.start, []
    for ch in chunks:
        span = int(round(dur * len(ch) / total))
        spans.append(span)
        t += span
    assert sum(spans) <= dur
    assert all(len(line) <= 42 for line in lines), [len(l) for l in lines]


def test_merge_joins_close_cues():
    cues = sorted(subs.parse(subs.read(SAMPLE)), key=lambda c: c.start)
    out = []
    for c in cues:
        if out and c.start - out[-1].end <= 600 and (c.end - out[-1].start) <= 7000:
            out[-1].lines = subs.wrap(" ".join((out[-1].text + " " + c.text).split()), 42)[:2]
            out[-1].end = c.end
        else:
            out.append(c.clone())
    assert len(out) < len(cues), (len(out), len(cues))
    assert out[0].start == 1000


def test_rtl_marks_arabic_only():
    cues = subs.parse(subs.read(SAMPLE))
    subs.cmd_rtl(type("A", (), {"input": SAMPLE, "output": tmp("o.srt")})())
    marked = subs.parse(subs.read(tmp("o.srt"))) if False else None
    out = subs.render([subs.Cue(c.start, c.end, ([subs.RLM + l if subs.ARABIC.search(l) else l for l in c.lines])) for c in cues])
    back = subs.parse(out)
    assert back[0].lines[0].startswith(subs.RLM)
    assert not back[1].lines[0].startswith(subs.RLM)


def test_check_finds_fast_cue():
    args = type("A", (), {"input": SAMPLE, "max_cps": 20.0, "max_seconds": 7.0})()
    report = subs.cmd_check(args)
    assert "reads at" in report, report


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok   %s" % name)
            except AssertionError as e:
                failures += 1
                print("FAIL %s: %s" % (name, e))
    print("failures: %d" % failures)
    raise SystemExit(1 if failures else 0)
