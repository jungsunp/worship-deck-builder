"""Safe helpers for an existing Keynote deck: open, dump, diff, backup, clean, sheet.

python deck.py open   deck.key
python deck.py dump   deck.key out.json
python deck.py diff   before.json after.json
python deck.py backup deck.key label
python deck.py clean  deck.key
python deck.py sheet  deck.key out.png [--slides 2,63,240-246] [--cols 3] [--width 640]
"""
import argparse
import difflib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REC, FIELD, ITEM = "\x1e", "\x1f", "\x1d"


def osa(body, timeout=500):
    src = f"with timeout of {timeout} seconds\n{body}\nend timeout"
    r = subprocess.run(["osascript", "-e", src], capture_output=True, text=True, check=False)
    if r.returncode:
        sys.exit(f"Keynote error: {r.stderr.strip()}")
    return r.stdout.rstrip("\n")


def document(deck):
    """Open the deck if needed; return an AppleScript reference to exactly that file."""
    deck = Path(deck).resolve()
    if not deck.exists():
        sys.exit(f"no such deck: {deck}")
    subprocess.run(["open", "-g", "-a", "Keynote", str(deck)], check=True)
    return "document id " + json.dumps(osa(f'''tell application "Keynote"
repeat 240 times
repeat with x in documents
try
if (POSIX path of (file of x as alias)) is {json.dumps(str(deck), ensure_ascii=False)} and (count of slides of x) > 0 then return id of x
end try
end repeat
delay 0.5
end repeat
error "deck did not open"
end tell''', 200))


def dump(deck):
    out = osa(f'''set R to character id 30
set F to character id 31
set G to character id 29
tell application "Keynote"
set d to {document(deck)}
set o to ""
repeat with i from 1 to count of slides of d
set s to slide i of d
set o to o & R & (skipped of s) & F & (name of base layout of s) & F & (count of images of s) & F & (presenter notes of s) & F
repeat with t in text items of s
set p to position of t
set o to o & G & (object text of t) & F & (item 1 of p) & "," & (item 2 of p) & "," & (width of t) & "," & (size of object text of t)
end repeat
end repeat
return o
end tell''')
    slides = []
    for rec in out.split(REC)[1:]:
        skipped, layout, images, notes, items = rec.split(FIELD, 4)
        texts = [t.rsplit(FIELD, 1) for t in items.split(ITEM)[1:]]
        slides.append({"skipped": skipped == "true", "layout": layout, "images": int(images), "notes": notes.strip(),
                       "texts": [[a, b.strip()] for a, b in texts]})
    return slides


def words(s):
    return sorted({re.sub(r"\s+", "", t) for t, _ in s["texts"] if t.strip()})


def label(s):
    return next((" ".join(t.split())[:40] for t, _ in s["texts"] if t.strip()), f"({s['layout']}, no text)")


def empties(slides):
    return [i for i, s in enumerate(slides, 1) if any(not t.strip() and not p.startswith("0,0,") for t, p in s["texts"])]


def diff(a, b):
    key = lambda s: json.dumps(s, ensure_ascii=False, sort_keys=True)
    ops = [o for o in difflib.SequenceMatcher(None, [key(s) for s in a], [key(s) for s in b], autojunk=False).get_opcodes() if o[0] != "equal"]
    print(f"{len(a)} -> {len(b)} slides" + ("" if ops else ", identical"))
    for op, i1, i2, j1, j2 in ops:
        if op == "replace" and i2 - i1 == j2 - j1:
            for x, y, n in zip(a[i1:i2], b[j1:j2], range(j1 + 1, j2 + 1)):
                kinds = [k for k, ch in (("wording", words(x) != words(y)), ("notes", x["notes"] != y["notes"]), ("skipped", x["skipped"] != y["skipped"])) if ch]
                print(f"  slide {n}: {', '.join(kinds) or 'look or position'}: {label(x)} -> {label(y)}")
            continue
        for s, n in zip(a[i1:i2], range(i1 + 1, i2 + 1)):
            print(f"  removed (was {n}): {label(s)}")
        for s, n in zip(b[j1:j2], range(j1 + 1, j2 + 1)):
            print(f"  added {n}: {label(s)}")


def backup(deck, name):
    deck = Path(deck).resolve()
    osa(f'tell application "Keynote" to save {document(deck)}')
    to = deck.with_name(f"{deck.stem}.backup-{name}.key")
    if to.exists():
        sys.exit(f"backup already exists, choose another label: {to.name}")
    shutil.copy2(deck, to)
    print(to)


def clean(deck):
    print("slides cleaned:", osa(f'''tell application "Keynote"
set d to {document(deck)}
set n to 0
repeat with i from 1 to count of slides of d
tell slide i of d
set hit to 0
if title showing then
if (object text of default title item) is "" then
set title showing to false
set hit to 1
end if
end if
if body showing then
if (object text of default body item) is "" then
set body showing to false
set hit to 1
end if
end if
set n to n + hit
end tell
end repeat
save d
return n
end tell'''))


def sheet(deck, out, spec, cols, width):
    from PIL import Image, ImageCms, ImageDraw
    with tempfile.TemporaryDirectory() as tmp:
        osa(f'''tell application "Keynote" to export {document(deck)} to POSIX file "{tmp}/png" as slide images with properties {{image format:JPEG, compression factor:0.8, skipped slides:true}}''')
        files = sorted(Path(tmp, "png").iterdir())
        nums = range(1, len(files) + 1)
        if spec:
            nums = [n for p in spec.split(",") for n in range(int(p.split("-")[0]), int(p.split("-")[-1]) + 1)]
            if bad := [n for n in nums if not 1 <= n <= len(files)]:
                sys.exit(f"no such slides: {bad} (deck has {len(files)})")
        h = width * 9 // 16
        o = Image.new("RGB", (cols * (width + 6), -(-len(nums) // cols) * (h + 26)), "white")
        for k, n in enumerate(nums):
            im = Image.open(files[n - 1])
            icc = im.info.get("icc_profile")
            im = im.convert("RGB")
            if icc:
                im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"))
            x, y = k % cols * (width + 6), k // cols * (h + 26)
            ImageDraw.Draw(o).text((x + 4, y + 2), str(n), fill="black", font_size=18)
            o.paste(im.resize((width, h), Image.LANCZOS), (x, y + 24))
        o.save(out)
    print(out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd, args in {"open": ["deck"], "dump": ["deck", "out"], "diff": ["before", "after"], "backup": ["deck", "label"], "clean": ["deck"], "sheet": ["deck", "out"]}.items():
        c = sub.add_parser(cmd)
        for x in args:
            c.add_argument(x)
        if cmd == "sheet":
            c.add_argument("--slides", default="")
            c.add_argument("--cols", type=int, default=3)
            c.add_argument("--width", type=int, default=640)
    a = p.parse_args()
    if a.cmd == "open":
        print(document(a.deck))
    elif a.cmd == "dump":
        s = dump(a.deck)
        Path(a.out).write_text(json.dumps(s, ensure_ascii=False, indent=1))
        print(f"{len(s)} slides | skipped {[i for i, x in enumerate(s, 1) if x['skipped']]} | unused boxes on {empties(s)}")
    elif a.cmd == "diff":
        diff(*(json.loads(Path(f).read_text()) for f in (a.before, a.after)))
    elif a.cmd == "backup":
        backup(a.deck, a.label)
    elif a.cmd == "clean":
        clean(a.deck)
    else:
        sheet(a.deck, a.out, a.slides, a.cols, a.width)


if __name__ == "__main__":
    main()
