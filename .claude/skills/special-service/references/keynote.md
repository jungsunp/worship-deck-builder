# Keynote notes for special-service decks

Learned on the 2026 Thanksgiving and Christmas decks (Keynote 14.4). See also the "Keynote
AppleScript gotchas" in `docs/gotchas.md`.

## Can hang, crash or lose work
- **Don't delete an image from a slide layout by script.** It fails, then later text edits error
  and Keynote crashed. Put the new full-size background on top of the old one instead.
- **Spelling bubbles hang scripts when the screen is locked.** Presenter notes trigger them. Set
  notes last, after saving. `open -a Keynote` with the screen unlocked dismisses the bubble.
- Keynote autosaves. For mockups and experiments, open a scratch *copy* of the deck.
- After a crash: check the file with `unzip -tq`, reopen it, dump it and diff before going on.
- Close only documents you opened. Never quit or kill Keynote to reset a stuck run.

## Text
- New text items are always left-aligned. For centered text use a placeholder: `default title
  item`, or the two boxes of the "Quote" layout in the "White" theme (good for side-by-side verses).
- Setting `object text` resets its formatting, so set font, size and colour again.
- A placeholder title box shrinks text to fit. Enlarge the box if text looks too small.
- Keynote breaks Hangul mid-word. Wrap at spaces yourself (PIL `getlength`) and join lines with
  U+2028; a linefeed starts a new paragraph.
- Inside `tell object text of x`, write `set its color to ...`; plain `set color` won't compile.
- Address text items by index in helper handlers. References kept in lists failed.
- Text items include placeholders, so find a label by its text, not by `last text item`.
- `kind` and `fixed` are reserved words.
- Unused placeholders show "click to edit" boxes. Set `title showing` / `body showing` to false
  (`deck.py clean`). Off-slide items at position 0,0 are hidden and harmless.

## Backgrounds, video and colour
- A looping MP4 on a slide **layout** (`make new image` with the mp4, then `set repetition method
  of m to loop`) starts by itself, loops, and stays behind editable text. Render 8 s seamless
  loops at 1920x1080, 30 fps, H.264, bt709.
- A video on a layout plays by itself with sound when its slide appears.
- New images on a slide always land on top; scripts can't change the order.
- Changing a slide's base layout drops placeholder text but keeps text items you made.
- Renaming layouts fails silently. Record layout numbers in the kit.
- Exported JPEGs use Display P3. Convert to sRGB before judging colour (`deck.py sheet` does).
- Draw the lyric bar as a full-slide green image on a layout. Measure the longest line against
  the part of the bar the art leaves free, and size each slide to fit.
