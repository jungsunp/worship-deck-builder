# 🎶 Worship Deck Builder

**Sunday slides, without the Saturday-night scramble.** ✨

Every week someone at our Korean church sits down and builds the slide deck for Sunday worship:
song lyrics, Bible passages, the offering hymn, announcements… slide by slide, by hand. 😮‍💨
This app does that tedious part for you. You drop in this week's files, check what it made,
and press a button. Out comes a ready-to-run deck. 🎉

The same deck works for every service (9am, 11am, …), so you build it once a week.

> 🙋 **A person always has the final say.** The app makes a *draft*. Nothing reaches the
> screen until you've reviewed it, and you can still hand-edit the finished deck.

---

## 📥 What you give it

| | What | Where it usually comes from |
|---|---|---|
| 📄 | **The bulletin (주보) PDF** | The order of worship, Bible readings, sermon title, offering hymn and announcements are all read from it |
| 🎸 | **Band lead sheets (찬양)** | Photos shared on Kakao. The app reads each song's title and finds the full, correct lyrics online |
| 🎤 | **Choir lyrics (성가대)** | Paste the text right into the app |

That's it! The app does the rest on its own:

- 📖 **Bible verses** in Korean (개역한글) and English
- 🎹 **The offering hymn (봉헌)** slides, downloaded for the hymn number in the bulletin
- 📚 **Songs you've saved before** are reused automatically, so a returning song comes back
  just the way you fixed it last time

## 📽 What you get back

A finished deck you can put straight on the screen:

- 🌟 **ProPresenter** (the main one): one file you carry to the church Mac and open
- 🗂 **Keynote** (the backup): still available while the church finishes moving to ProPresenter

Everything is real, editable text, not pictures of text. A typo you spot on Sunday morning is a
quick fix. ✏️

---

## 🗓 Your week, in five steps

1. 📤 **Upload.** Drag the bulletin, the lead-sheet photos and the choir lyrics onto the home page.
2. 🪄 **Assemble.** One click. The app reads everything and fills in each section (about a minute).
3. 👀 **Review.** Go through the service section by section. If the app wasn't sure which song a
   sheet was, it shows a few likely matches. Just pick the right one. Fix any wording, then **저장**.
4. 🔨 **Build.** Press **ProPresenter 덱** (takes seconds) or **Keynote 덱** (about a minute).
5. ⛪ **Hand over.** Take the file to the church Mac, open it in ProPresenter, and you're done. 🙌

The full walkthrough is in the
👉 **[Preparer's guide](docs/preparer-guide.md)**.

## 🚀 Getting started

You don't need to be technical. There's an installer you double-click, and after that it's a
normal Mac app called **Worship Deck** in your Dock. 🍎

The [Preparer's guide](docs/preparer-guide.md#1-install-once) walks you through installing it,
including the one time macOS asks *"are you sure?"* about the installer.

You'll need:

- 💻 A Mac
- 🔑 A free English-Bible key from [api.esv.org](https://api.esv.org/) (takes a minute to get)
- 🗂 Keynote, and the church's Keynote template file (you'll be given it privately)
- 🌟 ProPresenter, to open the finished deck

---

## 💡 Good to know

- 🔄 **It keeps itself up to date.** Each time you open the app it quietly installs the latest
  tested version, plus any helper programs it needs.
- 🛑 **Sundays are frozen.** The app never updates on a Sunday, so the service always runs on the
  same version you prepared with.
- 🧹 **It tidies up after itself.** Old weekly decks are cleared out after 8 weeks, so your disk
  doesn't fill up.
- 🤖 **Optional AI helper.** If you use [Claude Code](https://claude.com/claude-code), the
  `/prep-week` command can read the band's handwritten arrangement marks and suggest song order
  and announcement fixes. You still approve every suggestion, and the app works fine without it.

## 🔒 Your church's data stays on your Mac

Bulletins include member names and offering amounts, so the app is careful with them:

- 🏠 It runs **only on your own Mac**. Nobody else on the network or the internet can open it.
  (It only goes online to look up lyrics, Bible verses and the hymn.)
- 🚫 It has no accounts or passwords to manage.
- 🙈 Your bulletins, photos and decks live in a private `data/` folder on your Mac. They're never
  shared or added to this project.

---

## 🛠 For the curious and the technical

- 🧑‍💻 **[Developer guide](docs/developer-guide.md)**: how it all fits together, dev setup, the Keynote template
- 🎛 **[Church presentation Mac setup](docs/church-mac-setup.md)**: one-time setup for the ProPresenter machine
- 🧩 **[How the ProPresenter file is made](docs/propresenter-architecture.md)**: the file format, explained
- ⚠️ **[Gotchas](docs/gotchas.md)**: hard-won lessons, area by area

Made with ❤️ (and a lot of coffee ☕) for Sunday mornings.
