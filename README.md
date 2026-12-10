# Subtitle toolkit for SRT and VTT

One tool, two ways to run it: a command line script and a page that does the same work in the browser. No dependencies, no upload, no account.

**Web version:** https://jamesronaldo4711-pixel.github.io/subs-toolkit/

## What it does

- `shift` moves every cue by a fixed amount, e.g. `-1.5s` or `+800ms`, and never goes below zero
- `split` breaks long cues into readable ones, timed by how much text each one carries
- `merge` joins cues that are separated by a small gap
- `rtl` puts a right-to-left mark before Arabic lines, which fixes the punctuation that jumps to the wrong end on some players
- `convert` goes between SRT and VTT in both directions
- `stats` reports cue count, duration, characters and reading speed
- `check` lists overlapping cues, cues that read too fast, and cues that stay on screen too long

## Command line

```bash
python3 subs.py stats sample.srt
python3 subs.py check sample.srt
python3 subs.py shift in.srt out.srt --by -1.5s
python3 subs.py split in.srt out.srt --max-chars 42 --max-lines 2
python3 subs.py merge in.srt out.srt --gap 600
python3 subs.py rtl in.srt out.srt
python3 subs.py convert in.srt out.vtt --to vtt
```

Real output on `sample.srt`:

```
$ python3 subs.py stats sample.srt
cues: 4
duration: 00:00:12,000
characters: 162
average reading speed: 13.5 chars/s
fastest cue: 23.0 chars/s at 00:00:03,600
longest cue: 97 characters at 00:00:05,000

$ python3 subs.py check sample.srt
cue at 00:00:03,600 reads at 38.3 chars/s (limit 20.0)
cue at 00:00:12,500 reads at 28.0 chars/s (limit 20.0)

$ python3 subs.py split sample.srt out.srt --max-chars 42 --max-lines 2
4 cues in, 5 cues out
```

The split keeps the timeline: the original cue ran 00:00:05,000 to 00:00:12,000 and came out as 05,000 to 10,906 plus 10,906 to 12,000.

## Tests

```bash
python3 test_subs.py
```

Seven tests cover parsing, an SRT to VTT round trip that keeps every timestamp and line exactly, negative shifts that clamp at zero, splitting that never lengthens the original cue, merging, right-to-left marking that touches Arabic lines only, and the speed check. They all pass.

## Web version

Open the page, paste a file or choose one, then use the same seven actions. Everything runs in the browser, so the file never leaves the machine. The download button gives you the edited file back as `.srt` or `.vtt`.

## Notes

- SRT and VTT timestamps are parsed with either `,` or `.` before the milliseconds, so files exported from different tools all read.
- `WEBVTT` headers and `NOTE` blocks are skipped on read.
- A word longer than the character limit is kept whole on its own line instead of being cut.
