# Church presentation Mac — one-time setup

The church Mac mini that runs ProPresenter (mini #1, ProPresenter 18.4) only ever **opens a
`.probundle`**. It needs no repo, no Python and no `protoc`: decks are generated against the
ProPresenter 21.4 schema, and 18.4 has been verified to open and render them correctly
([#191](../../../issues/191)).

Done on mini #1 on 2026-09-09; repeat on any replacement:

1. **Install the deck font, NanumSquare Round.** ProPresenter silently substitutes a font it
   can't find, so a missing face looks like a style bug, not an error. Put
   `NanumSquareRoundR.ttf` and `NanumSquareRoundB.ttf` (full TTFs from Naver's CDN,
   `https://hangeul.pstatic.net/hangeul_static/webfont/NanumSquareRound/`, SIL OFL) in
   `~/Library/Fonts`, then check it is the same face the layout was measured against:

   ```bash
   swift scripts/measure_advance.swift NanumSquareRoundR
   # expect: body 0.7042  latin 0.5010  pitch 1.1350
   ```
2. **Set up the Glossa translation Prop** (live KO→EN lower third). It is machine-local
   ProPresenter configuration, not part of any deck — steps under "Glossa is a Prop" in
   [`propresenter-generator-design.md`](propresenter-generator-design.md).
3. **Keep ProPresenter's global transition on Cut.** Generated decks carry no transition of
   their own ([#174](../../../issues/174)).
