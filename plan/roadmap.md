# Roadmap: from the current state to a release

This plan picks up where the milestones in the [project brief](project-brief.md)
left off. The brief stays the vision; this file is the work list. It is written
so that a coding session can take the next open task and finish it without
asking what was meant.

**State as of 2026-11-29** (branch `develop`):

- M1 to M6 of the brief are done: model, renderer, code generator with the
  pixel equivalence test, GUI with import, property panel, outline, undo/redo,
  zoom/pan, panels and insets, right y axis, histograms, notes, 2-D data, fits
  with residuals. Beyond the brief: the built-in assistant (Claude, ChatGPT,
  Gemini, local models), the MCP server and `figscribe bench`; since the
  first version of this plan also several figures in one project, units and
  a range per plot, fewer points drawn, the Allan deviation, error bands,
  reference lines, a search and a command palette for settings, and
  settings that grey out when they do nothing. Since 0.3.0: number formats
  and the decimal comma, broken and inverted axes, minor grid lines of their
  own, an open frame, a fit drawn beyond the data, *Use another file…* with a
  choice of columns, a check for updates, a function drawn without data,
  Excel, Calc and HDF5 files, date axes, smoothing, normalising, baseline and
  peaks, and three more examples (fifteen in all). Fits are now run again
  whenever what they were fitted to changes (0076), which fixes a fault of
  0.3.0.
- M7 is open: style templates, snapping and alignment guides, and the screenshots of R4.
- About 3,000 tests run in about five minutes in parallel; CI is green on
  Linux, Windows and macOS with Python 3.11 and 3.13, and a further job runs
  the fast tests at the oldest allowed versions (decision 0044). Decisions
  0001 to 0083 are in [`docs/decisions.md`](../docs/decisions.md).
- 0.1.0 (2026-10-26), 0.2.0 (2026-10-29) and 0.3.0 (2026-11-05) are released, on
  PyPI, and since 0.3.0 with installers for macOS, Windows and Linux on the
  GitHub release; `main` is at 0.3.0 (PR #136). What `develop` has gained since
  is under "Unreleased" in the [changelog](../CHANGELOG.md).

The findings below marked **(verified)** were reproduced on 2026-10-23; the
reproduction is given so a session can turn it into a failing test first.

---

## What is open (2026-11-27)

A map of the tasks below that are not finished; the tasks hold the detail.
`[decide]` needs the user's answer first (rule 2). A task that is not named
here is done; its follow-ups ("only if asked") stay in its text.

**Phase 0 — Bugs and robustness** (B1 to B6 are done)
- **B7**, the bug hunt, repeated before every release. Done: item 1 (the
  edge-data matrix), item 2 (undo stress), item 3 (fits that fail politely)
  and item 4 (files; only the Windows network share and other drive are left
  to the manual checklist); the fit whose range was narrowed to no row is
  fixed (2026-11-05, decision 0059). Open: item 5, what is left of the GUI at small
  sizes (150 % and 200 % scaling, dark mode on Windows and Linux, the panel
  by keyboard). Item 6 (every bench case through
  the equivalence test) is done, 2026-11-20.
- **B8** is done but for its follow-ups: ratios that no longer match the
  grid; a lower bound for font sizes and the figure size; marking columns of
  another length.
- **B10** faults found in the reviews of 2026-11-26 and 27: done but for what
  is left of 3 (`[decide]`).

**Phase 1 — The settings** (U1 to U5 and U7 to U12 are done)
- **U6** gaps between panels in mm (`[decide]`: model fields in mm, schema
  bump).

**Phase 2 — What a scientist needs**
- **F1** fits (L): the range dragged in the preview (1); the result as text
  in the figure (3); CSV and a LaTeX row (4); a confidence band (5); more
  models, such as sine, power law, logistic, Voigt, two peaks (6); weighting
  by none, y errors or Poisson (7); x errors (8, `[decide]`); the curve
  ~~drawn beyond the data (9)~~ done.
- **F4** plot types (M each): hollow markers, error bar colour and caps, an
  error bar on every n-th point (3); step plot (4); points coloured by a
  third column (5); waterfall (6); contours (7); bar chart (8).
- **F5** axes: ~~number format and the decimal comma (1)~~ done; ~~inverted axes (2)~~ done;
  a second x axis on top that converts (3); hiding (done) and offsetting spines
  (4); ~~date axes (5)~~ done; which side an axis is on (7, `[decide]`);
  ~~broken axes (6)~~ done; ~~minor grid lines of their own, thinner than the
  major ones (10)~~ done.
- **F6** several files as one series (M). **F7** data formats: ~~HDF5 (1)~~
  done, a check of whitespace-separated text (2); ~~Excel and Calc (3)~~ done.
  **F9** a
  data cursor (S). ~~**F10** smoothing, peak finding, baseline and
  normalising~~ done (0083).
- **F14** fit an Allan deviation (M): built and accepted (0064); named
  noise-type models are open. ~~**F15** draw a function~~ done (0078).

**Phase 3 — Speed and working faster**
- **E1** large data: render off the GUI thread (2), thin the preview only
  (3), a performance test (4); item 1 is done for zoom and pan only, changes
  from the property panel still render at once.
- **E2** is done (atomic save and `.bak`, autosave and recovery; 0054, 0063). **E3** save a figure as a template. **E4**
  fewer steps for the common path (everything except the plot dialog),
  among them ~~a source's file changed
  after all~~ done (*Use another file…*, 0075).

**Phase 4 — M7: polish and release**
- **R9** release 0.4, when the user says so.
- **R1** style templates for journals (`[decide]` `text.usetex`). **R2**
  snapping and alignment guides. **R3** the dpi at export (TIFF, EPS and the
  transparent background are built, 0065). **R4** installers (done in 0.3.0: PyInstaller, decision 0066; the macOS disk
  image tried by hand, the Windows installer and the AppImage only built and
  started in CI), screenshots in the README (one of the main window is
  there). **R5** measure models with `figscribe bench`.
  **R7** follow-up: wait out a rate limit in the chat.

**Phase 5** is later and optional.

**Where to start** (rule 1; the user, 2026-11-27): new features of Phase 2.
F15 is done (0078), Excel and Calc files (F7.3, 0079, asked for by the user
2026-11-27), HDF5 (F7.1, 0081) and date axes (F5.5, 0082). Next, asked for by
the user 2026-11-28: F10 (done, 0083). Then F6 several files as one series,
F1.5 a confidence band, and a legend entry for the part of a curve beyond the data.
**The release of 0.4 (R9) waits** until the user says so; no 0.3.1. B7 item 5,
the GUI at small sizes, needs no answer. The lab user's
requests of 2026-11-04 are all done.

---

## How to work on this plan

1. **Pick the first open task** of the lowest open phase, unless the user names
   another. Tasks within a phase are ordered by value.
2. **Tasks marked `[decide]` need the user's answer first.** Ask the question
   in the task, record the answer in `docs/decisions.md`, then implement. Do not
   guess; the working agreement in the brief says to ask.
3. **One theme, one branch, one pull request** into `develop`: a large task
   alone, or a few small related ones (at most four or five) with one commit
   each, so the checks run once for them. Branch from `develop`, name the
   branch after the task or theme (`b1-tick-limit`, `ui-navigation`). CI must
   be green on all three platforms before merging.
4. **Test first.** For a bug, the first commit is a failing test that
   reproduces it. Every model change gets a roundtrip test, every new command an
   undo test, every rendered feature an image baseline and a codegen
   equivalence case.
5. **Keep the four outputs in step.** A new model field must reach the
   renderer, the code generator (with an equivalence case), the property panel
   (with a plain name in `gui/names.py` and a tooltip) and the assistant tools
   (`tools/spec.py`). Task U1 turns this into a test.
6. **Record decisions** that are not obvious from the code in
   `docs/decisions.md` (context, decision, alternatives), numbered on from the
   last one.
7. **Update this file in the same pull request**: tick the task, add what was
   learned, add follow-up tasks you discovered.
8. Everything in the repository is written in English, commit messages
   included. Run `ruff check . && ruff format --check .` before pushing.
9. A schema change to the project file bumps `SCHEMA_VERSION` and adds a
   migration with a stored example file of the old version (see `_migrate` in
   `model/project.py`), unless the new field has a default and no released file
   predates it — say which in the pull request.
10. **Every GUI element is tested the way a person uses it.** A pull request
    that adds or changes a widget, dialog or action covers it in the field
    test or an operation test of task B8, and goes through the manual
    checklist in `docs/testing.md` if it changes what is seen. Tests click
    (`click()`, `activated`, `editingFinished`, `QTest` mouse events); they do
    not call `setChecked()` or `setCurrentIndex()` alone, which skips the code
    a real click runs.
11. **Others work on the same plan.** Before starting a task, look for a
    branch or pull request that already works on it (`git fetch`,
    `gh pr list`), and open a draft pull request as soon as the branch is
    pushed, so the next session sees it.

**Pulled forward** at the user's request (2026-10-25), both done: F1.2 (held
parameters and bounds), and F8 (several figures) before U3 and U4, because it
turned "the first figure" into "the current one" in eight modules.

Sizes: **S** is up to half a day, **M** a day or two, **L** more; split an L
into pull requests that each leave `develop` working.

---

## Phase 0 — Bugs and robustness

Nothing here adds features. The goal: no input, file or setting can freeze or
crash the application, and every error says in plain words what to do.

### B1 A small tick step freezes the application (verified) — S

*Repro:* x range 0 to 10 000, *Major tick every* 1. Rendering takes over 20 s
per redraw; time grows linearly at about 2.5 ms per tick (1 000 ticks: 2.4 s,
2 000: 5.2 s). The preview redraws on every change, so the window hangs.
Matplotlib only warns (`Locator.MAXTICKS`). Same with `minor_divisions` on top.

*Do:* refuse steps that would give more than a sane number of ticks (about 50
major ticks per axis; pick and justify the number). The axis form says so
inline ("every 1 gives 10 000 ticks; at most 50") and does not commit;
`validate_references` reports it for project files and assistant edits; the
renderer falls back to automatic ticks for a model that still has it, so a
loaded file never hangs. Code generator mirrors the fallback.

*Done when:* a test renders the repro under one second; the axis form and an
assistant edit both get a clear refusal.

**Done** (2026-10-24, decision 0027): at most 50 major and 250 minor ticks
per axis. *Learned:* the repro was worse than measured above, about 21 s for
2 000 major ticks, because the automatic minor ticks multiply the count by
five; so minor ticks are limited too. An automatic range is only known after
drawing, so the renderer now sets steps after all panels are drawn, and the
code generator draws the figure when it needs such a range. *Follow-up:*
`validate_references` cannot check an automatic range without data; give it
the data when B4 does.

### B2 A changed or moved data file is a dead end — M

*Now:* the preview shows "Cannot draw the figure … has changed since it was
imported", and nothing in the GUI fixes it. Same for a file that moved.

*Do:* a bar above the preview naming the file, with
- **Use the new version**: re-hash and re-read the columns, one undoable
  command; if columns used by plots are gone, list them;
- **Locate file…** for a missing file (relink, keep the options);
- **Show what changed**: rows and columns before and after.

Also for several files at once (one bar, a list). The assistant tools get the
same action. Record the decision (changes 0007).

*Done when:* GUI tests cover changed, missing, and changed-with-lost-columns.

**Done** (2026-10-24, decision 0007): `io/refresh.py` builds the commands,
`gui/databar.py` is the bar, `use_new_data_version` the tool. Sources record
`row_count` on import. *Learned:* `rows` as the field name collided with
`GridLayout.rows` in the property panel, which matches read-only fields by
name. Qt does not show widgets added to an already visible one, so the bar's
rows appeared empty in a shown window while tests of a hidden one passed;
the tests now show the window and only count visible labels and buttons.
*Follow-up:* the preview's own message still says "Cannot draw the figure";
it could point at the bar instead.

### B3 Text files from older instruments fail to import (verified) — S

*Repro:* a CSV in cp1252/Latin-1 with `µ` in the header: `csv_source` raises a
raw `UnicodeDecodeError` (not even a `DataError`), the import dialog has no way
around it. Lab software on Windows writes these often.

*Do:* add `CsvSource.encoding` (default `"utf-8-sig"`); the import dialog
detects it (UTF-8 if it decodes, else cp1252, else Latin-1) and shows it as an
option; the code generator passes `encoding=` to `np.loadtxt`. Any decode error
becomes a `DataError` that names the file and suggests the encoding option.

**Done** (2026-10-24, decision 0007): `CsvSource.encoding` is one of
`utf-8-sig`, `cp1252`, `latin-1`, detected in that order and chosen in the
import dialog (a chip says when it is not UTF-8) and the property panel.
*Follow-up:* for a UTF-8 file without byte order mark the script still writes
no `encoding=`, and NumPy 2 then uses the system's encoding: on Windows,
cp1252, which cannot decode some UTF-8 bytes (e.g. `0x81` in "Á"), so the
script may fail there on a header with such letters. Write `encoding="utf-8"`
whenever the file is not plain ASCII. **Done** (2026-10-26): the script names
`"utf-8-sig"` for a file with a byte order mark, `"utf-8"` for one with any
other byte than ASCII, and nothing for plain ASCII.

### B4 Raw library errors reach the user (verified) — S

*Repro:* x and y columns of different length give Matplotlib's "x and y must
have same first dimension, but have shapes (3,) and (4,)"; an invalid color
gives a long Matplotlib message. Both only appear at render time, after the
bad value is in the model.

*Do:*
- validate style strings when they are set, through a check shared by the
  property panel, the commands and the assistant tools: colors with
  `matplotlib.colors.is_color_like`, markers and line styles against what
  Matplotlib accepts (this settles the open point from decision 0002 to close
  these free strings);
- report columns of unequal length as a problem naming both columns and their
  lengths (in `validate_references` when data is available, otherwise in the
  renderer as a `DataError`);
- go through every `except Exception` in `gui/` and make sure the message shown
  is written for a scientist, not a developer.

**Done** (2026-10-24, decisions 0005 and 0006): the commands check style
strings through `model/styles.py`; `validate_references(project, data)`
reports bad styles from a file and columns of unequal length, which the
renderer refuses as a `DataError`; `gui/errors.explain` words every error the
GUI shows. *Learned:* three calls used a `ValueError` only to carry a message;
they pass text now. A broken project file reached the user as pydantic's
"1 validation error for Project"; it now says where the file is damaged.

### B5 Numbers typed the way people type them (verified) — S

*Repro:* the property panel refuses `1,5` (decimal comma) and `−3` (the
typographic minus that comes with text copied from a PDF), but accepts `inf`
and `nan`, which make no sense for a size or a range. `_pair("0,5; 1,5")` fails
with the confusing "'5; 1' is not a number".

*Do:* one number parser for every field in `gui/` (property panel, axis form,
fit dialog): accept `,` as decimal mark where unambiguous, `−` as minus, thin
and normal spaces as thousands separators; refuse non-finite values except
where a field means them; error messages quote what was typed. Pairs and lists
use `;` as the separator when the decimal mark is a comma. Also check whether
pydantic accepts `inf` for `gt=0` fields (`Figure(width_mm=inf)`) and close it
in the model.

**Done** (2026-10-24, decisions 0001 and 0006): `gui/numbers.py` reads every
number typed in the property panel, the axis form and the fit dialog. The
model refuses non-finite numbers except in fit results. *Learned:* pydantic
did accept `inf` for `gt=0` fields, and `nan` for any float. Spaces group
thousands only before three digits: otherwise "0.5 1", a list missing its
comma, would be read as 0.51. No field the GUI edits means an infinite value,
so the planned exception for such fields was not needed.

### B6 Optional parts break the test run without their extras (verified) — S

*Repro:* without the `mcp` extra, `tests/assistant/test_mcp.py` aborts the whole
collection; without `anthropic`/`openai`, four chat and bench tests fail.

*Do:* `pytest.importorskip` at the top of those modules or tests, so a plain
`pip install -e ".[dev]"`-less checkout still runs everything else. CI keeps
installing all extras so nothing is skipped there.

**Done** (2026-10-24): the three chat tests and the bench test skip without
`openai` or `anthropic`. In `test_mcp.py` only the seven tests that use the
`mcp` package skip; the endpoint file, the tool server and the window's
switches are tested without it. *Learned:* the module already had an
`importorskip("mcp")`, but below the import that failed first.

### B7 A systematic bug hunt — M, repeat before every release

Each item is its own pull request; write the failing tests first and fix what
they find.

1. **Edge-case data matrix**: for line, scatter, errorbar, histogram, image,
   fit: empty column, all NaN, one point, two points, constant values, values
   ≤ 0 on a log axis, 1e-30 and 1e30, integer columns, reversed and equal
   limits. Render, export, and run the generated script for each. Nothing may
   crash; a problem shows as a message.
   **Done** (2026-10-26): `tests/test_edge_data.py`, 55 column cases and 7
   images (slow; seconds on several cores). Nothing crashed; it found four
   things, all fixed: a file without rows said "column 'y' is out of range:
   has 1 columns" (now "has no rows of data"); the script of a histogram of
   one value failed (`ndmin=1`); an equal range was taken and widened by
   Matplotlib (now refused: "a range needs two different ends"); and a
   column of only NaN, or values at or below zero on a log axis or log color
   scale, vanished without a word (now in the problem list, given the data).
   *Learned:* fits with fewer points than parameters, and every other case,
   already refused or drew correctly.
2. **Undo stress**: random sequences of commands (add, change, delete, move
   panels, fit), then undo all: the project equals the start; redo all: equals
   the end. `[decide]` whether to add `hypothesis` as a dev dependency for this
   and for model roundtrips with generated projects.
   **Done** (2026-11-03, decision 0046; the user chose `hypothesis`):
   `tests/commands/test_undo_stress.py`, a state machine over the project of
   `tests/gui/everything.py` that drives `History` without Qt. Its rules are
   the primitives and the program's operations (remove, duplicate, add panel
   or figure, paste style, bring to front, same range, fit, refit, leave rows
   out, units, range), with undo, redo and save between them; the fields to
   set are found from the model, bad values included. After each step it
   checks that the project saves and loads to the same text, ids are unique,
   no panel is outside its grid, fits still have their plot, a refused step
   changed nothing, and each undo and redo reaches the state recorded when
   the step was made; at the end, undo all gives the start and redo all the
   end. It is the "model roundtrip with generated projects" too. Checked by
   breaking `RemoveItem.revert` on purpose: it fails at once, with a
   sequence of two or three steps. 1,000 sequences were clean; a
   run of 3,000 found one bug, and 3,000 more were clean once it was fixed.
   *Add panel* (and *Duplicate* on a panel) in a grid whose column widths or
   row heights did not match its columns or rows stopped with an
   `IndexError` or, with too many values, made the mismatch worse without a
   word. Such ratios come from changing the number of columns or rows while
   ratios are set (the open follow-up of B8.2), from a loaded file or from
   the assistant's `set_field`; the panel's own editor always offers one
   field per column. It is refused now, with the reason, in the dialog the
   GUI already shows for a refused panel (`commands/ops._insert_line`; a
   test in `test_panels.py`). *Learned:* the undo itself held up: every
   command and operation went back to the state it came from. The model
   still accepts such ratios, and the stress test would find other places
   that assume they fit; *Add fit with residuals* has its own row insertion
   that does not check them and silently keeps the mismatch (it does not
   crash). Run the test with more sequences before each release
   (`FIGSCRIBE_STRESS_EXAMPLES`, see `docs/testing.md`).
3. **Fits that should fail politely**: fewer points than parameters, all NaN,
   exponential on negative data, start values that overflow. Each gives a
   message in the fit dialog, never a traceback.
   **Done** (2026-11-01): the four named cases already gave a message or a
   result; a probe of every model on awkward data (all NaN, one or two
   points, constant x or y, 1e-300 and 1e300, zero errors, infinities) and a
   fuzz of expression fits with bounds found three more things, all fixed.
   The start-value guess (`models.guess`, documented as never raising) raised
   `LinAlgError` for values near the limits of floating point, in a slot of
   the dialog, which left the start fields of the old model. A bounded fit
   whose model turned non-finite at a value it tried (`sqrt(a*x+b)`) leaked
   scipy's `ValueError` ("array must not contain infs or NaNs") past
   `run_fit`; it is a `FitError` now, so the assistant's tools and the
   dialog say it in words. And a result whose uncertainties cannot be
   estimated (the covariance is singular: a product of two parameters, a
   constant x, data an exponential cannot follow) was shown as bare numbers;
   the dialog now says which uncertainties are missing and why. *Learned:*
   the covariance check was already there; only the telling was missing.
   *Follow-up, only if asked:* the same note on the panel's result card and
   in "Copy the result", which still show a parameter without its
   uncertainty and say nothing.
4. **Files**: paths with spaces and non-ASCII characters (verified fine for
   the code generator), network paths on Windows, read-only directories, a data
   file deleted while the project is open, a project file saved by a newer
   figscribe.
   **Done** (2026-11-03), as far as it can be from one machine. Probed: every
   menu action and every entry of the outline's menus, in a window whose data
   files were deleted and in one whose folder was read-only (12 runs, none
   ended in a bug message; kept out of the suite, it takes two minutes on
   four cores); the data provider on an unreadable file, a directory, an empty
   file, binary garbage, a symlink and a dangling one (all a `DataError`
   naming the file); `figscribe script` on a project that is a directory, empty,
   half-written, missing or of a newer version (all a message); a folder named
   `Mäß Daten ü` with a script named `Größe 1.py`, which ran. Found and fixed:
   `figscribe script` showed a traceback when its output could not be written
   (a folder that is not there, a path below a file, a read-only one); it
   says `figscribe: cannot write …` and exits with 1 now. Kept as tests:
   those cases that work the same on every platform (no `chmod` where it would
   not bind: Windows, root), the window saving and exporting into a folder
   that is not there and exporting with the data gone, the unusual folder
   names, the fallback to a whole path for a file on another drive
   (`os.path.relpath` raises `ValueError` there) and `stored_path`. A data file
   on a Windows network share or another drive is a step of the manual
   checklist (16), as it cannot be tried here. *Learned:* the program was
   better prepared than the list assumed; the one bug was in the command line,
   which the window's tests never reach. *Follow-ups, only if asked:* the
   window's *Export Script* stops when a data file is missing, while
   `figscribe script` writes the script without it; a script whose data file
   is missing ends with Python's `FileNotFoundError`, naming the path.
5. **GUI**: small window (1024 × 700), high-DPI scaling 150 % and 200 %, dark
   mode on all three platforms, keyboard-only use of the import dialog, fit
   dialog and property panel.
   **Partly done** (2026-11-20). *Small window:* at 1024 × 700 the main window
   fits and the property panel cuts nothing off for any of the 22 kinds of
   object (`tests/gui/test_small_screens.py`); the fit dialog was 840 px high,
   too much for a 1366 × 768 laptop screen, and it grows with the model (a
   polynomial has up to ten parameters). **Done** (2026-11-20, as the user
   chose): its settings scroll, the model list and the buttons stay, and it
   opens as high as its settings need, or as the screen allows; on a large
   screen it looks as before. The import and plot dialogs are
   about 1100 px wide, which fits a 1366-wide screen but not 1024. *Dark
   mode:* looked at on a Mac in dark mode (the offscreen platform ignores the
   color scheme): the main window and the dialogs stay light and readable,
   because the palette and the style sheet are fixed; message boxes too. Not
   looked at: the system's own file chooser. *Found on the way:* the
   chosen model in the fit dialog had white text on pale blue, and any model
   tile with the keyboard focus was white on white: the focus makes a button
   the dialog's default, and the rule for default buttons sets white text;
   fixed (`QPushButton#modelChoice` sets its color) with a test that measures
   the contrast of each tile. *Learned:* almost no GUI test runs with the
   style sheet, so nothing it alone does was tested; the `themed` fixture
   (`tests/conftest.py`) applies it. *Keyboard:* Tab reaches every control and
   the accept button of the fit and import dialogs, Escape leaves
   (`tests/gui/test_keyboard.py`, keys sent to the widget with the focus, as
   a person's are). It found that Tab kept moving from cell to cell in the
   import dialog's preview table, 80 presses for a file of 21 rows: the table
   only shows, so Tab leaves it now. *Found, and fixed on the user's word
   (2026-11-20):* a disabled check box and a disabled `QDoubleSpinBox` looked
   exactly like enabled ones, since the style sheet greyed `QSpinBox`,
   `QLineEdit`, `QComboBox` and `QLabel` but named neither; they are grey now
   (`tests/gui/test_dialog_contrast.py`). *Open:* the property panel by keyboard, 150 % and 200 % scaling, dark mode
   on Windows and Linux.
6. **Code generator**: every project in `examples/` and every bench case
   through the equivalence test (some bench cases may not be covered yet).
   **Done** (2026-11-20): `test_bench_cases` in `tests/codegen/test_equivalence.py`
   applies each case's reference solution to a copy of the example and compares
   the renderer's PNG with the script's, for every figure (21 cases, `slow`,
   six seconds on several cores). All were pixel-identical at once; nothing
   to fix. A new case is in the test without anyone adding it.

*Again before 0.4* (2026-11-29, after F5.5, F7 and F10): random projects over
all the features (`tests/codegen/test_random_projects.py`), the window used on
them, 2000 undo sequences with the new commands and a cross-check. Found and
fixed: preview and script differing (formulas with powers, shared log, minor
and rounded axes, `classic`, bad log ranges), crashes on a date axis holding
numbers, a right click on a log axis, ticks that froze the window, and typed
ranges or fits left out without a word. *Learned:* each feature's own review
missed what two features do together; random projects found it. Add every new
feature to `tests/random_projects.py`. *Open:* Allan deviations, images, color
meshes, insets and NumPy files are not in the generator yet. Not compared: a
script generated without data (only the command line does that, and it stops
where the data file changed). One random project in 5000 differs in two pixels
(a data limit one bit apart, scatter on a shared log axis).

### B8 Every GUI element is tested the way a person uses it (verified) — M

*Now:* GUI tests set widgets directly (`setChecked`, `setCurrentIndex`), so
code that only a real click runs is never tested. On 2026-10-25 a probe
operated each of the 56 editors of the property panel on the example project
like a user (click a box, pick an entry, type and press Enter) and checked:
the model changes, the figure still draws, the image changes, undo restores
the project. It found:

1. **Crash** (verified): clicking "Right y axis" on a panel kills the
   application with a segmentation fault, on `develop` too. The click adds an
   optional part, `PropertyPanel.rebuild` builds a new form, and `setWidget()`
   deletes the old one, with the box whose click Qt is still handling. "Color
   bar" goes the same way. Fix: `takeWidget()` and `deleteLater()` the old form,
   as `gui/databar.py` does. Look for the same pattern elsewhere (forms that
   rebuild from a signal of one of their own widgets).
   **Done** (2026-10-25): `rebuild` hides the old form and deletes it later;
   the right axis and color bar tests click their box. *Learned:* only
   `setWidget()` in the property panel replaced a form under its own widget;
   the import and fit dialogs, the data bar and the start page already delete
   later. Push buttons survive it anyway (Qt guards their click), check boxes
   do not. The outline clears its tree from its own clicks; the operation
   tests of item 2 below cover it.
2. **Values that break the figure are accepted** (verified): resolution `2`
   dpi (FreeType: "invalid ppem value"), style sheet `2` (unknown style), row
   or column `2` in a 1 × 1 grid (GridSpec IndexError). The command takes them
   and the preview shows the error afterwards. Refuse them in the command with
   a plain message, as B4 does for colors; give `dpi` a sensible lower bound.
   **Done** (2026-10-25, decisions 0003 and 0006): `dpi` is at least 72; a style sheet
   is a name Matplotlib has or a path ending in `.mplstyle`, checked like the
   other style strings; `History.push` refuses a command that puts a panel
   outside its grid, judged after a whole macro. *Learned:* three tests used
   a panel outside the grid as their example of a problem in the list; ratios
   that do not match the grid are that example now, since they stay allowed
   (no order of edits changes the number of rows without a mismatch on the
   way). *Follow-up:* such ratios still make the figure undrawable; the panel
   should adjust them when the number of rows or columns changes (after U2,
   which gives each ratio its own field). Font sizes far below 1 pt would hit
   the same FreeType limit as a tiny dpi; not checked yet.
3. **Format fields of a data source** (verified): a separator, decimal mark or
   comment mark that makes the file unreadable is taken, and the figure
   breaks. Read the file with the new setting first and refuse it with the
   reason, as B2's "Use the new version" does.
   **Done** (2026-10-25, decision 0007): `io/refresh.read_differently` reads
   the file with the new option and returns one undo step that also takes the
   columns and row count it then has, or a DataError that the panel and the
   assistant show; `reading_options` finds the options from the reader's
   parameters, as `reread` does. A file that changed since import is not read
   again that way, which would take its new version without saying so.
   *Learned:* the assistant's `apply_changes` builds its steps apart from
   `set_field`; both now go through one method. A header line that is fine
   for the reader but renames columns leaves plots of the old names, which
   `validate_references` reports (B2).
4. **Settings without effect, without a hint** (verified): while "Grid lines"
   is off, the grid's axes, tick choice and color do nothing; "Grid lines at:
   minor ticks" shows nothing while the axis has its minor ticks switched off.
   Disable such fields or say why they do nothing (relates to U2). The field
   test adds: a color mesh's x or y alone does nothing, the renderer uses
   them only as a pair. Do this after U2, which reworks the same panel code.
   The same holds for an error bar plot's line width while its line style is
   "none" (issue #71), and for the grid's line width and style (F5.8).
   **Done** (2026-10-26): `gui/effect.py` holds the rules, each a set of
   fields, what they wait for, and when they do nothing. The panel greys
   such a field and its name out, and its tooltip starts with "Does nothing
   while …". The rules cover:
   - the grid's options while it is off;
   - the legend's while it is hidden, and its location while it was dragged
     into place;
   - a line's width without a line, and its marker size without a marker;
   - cap size and error bar width while no bars are drawn;
   - the left-out style while no points are left out;
   - a vertical reference line's y axis;
   - a hidden color bar's label;
   - a fit's curve and outside options without a fit range.

   `tests/gui/test_without_effect.py` holds every rule to the renderer.
   *Learned* from it: a vertical shaded range does depend on its y axis
   (on the right axis it lies in another layer), so it has no rule. Grid
   lines at minor ticks on axes without minor ticks are a combination, not
   a dead field: they are a problem in the list instead. A color mesh's x
   or y alone now does what its tooltip promised, numbering the cells along
   the other. That brought up two raw Matplotlib errors, now said in words:
   positions that do not fit the cells, and a single column chosen as an
   image or a mesh. The field test's project has positions and a second
   array for the mesh, and `KNOWN` is empty.
5. **Missing API key** (verified, by hand): "Load models" in the assistant
   settings with Claude and no key anywhere prints a traceback to the terminal
   and shows nothing in the dialog. The Anthropic SDK raises a `TypeError`
   ("Could not resolve authentication method") before any request, which
   `_Translate` in `assistant/chat.py` does not map. Say "No valid API key …"
   as for an invalid one. Check sending a chat message without a key too.
   **Done** (2026-10-25): `ClaudeModel._errors` turns that `TypeError` into
   the message for a missing key, for listing models and for a chat message;
   any other `TypeError` stays a bug. The test clears the `ANTHROPIC_*`
   variables and points the home directory away, so a profile from `ant auth
   login` on the machine does not hide the case. The OpenAI client sends
   "not-needed" as its key and gets the server's refusal instead.

*Do*, so that a GUI change is tested again on every pull request:

1. **A field test**, the probe as a pytest module: one test per editor of the
   property panel and per field of the axis form, over a fixture project that
   has every kind of object (each plot type, a 2 × 2 grid, an inset, a right
   axis, a color bar, a fit, a note, CSV and NumPy sources). It operates the
   editor like a user and checks: no crash, the model changes, undo restores,
   the figure draws, the image changes. Since the panel is generated from the
   model, a new field is in the test without anyone adding it. Fields that
   rightly change nothing visible in the fixture are listed with the reason,
   as U1 lists fields without an editor; that list shows the settings of item
   4. A crash takes the test run down: run each editor in a subprocess, or
   accept that a crash fails CI and say so.
   **Done** (2026-10-25): `tests/gui/test_every_field.py` over
   `tests/gui/everything.py`, one test per object (17), each going through all
   its fields and reporting every one that fails; a crash fails the run, and
   pytest-qt fails a test on any exception in Qt's event loop. `EXPECTED`
   lists fields whose right outcome is not a visible change, `KNOWN` the
   problems still open with their item. Marked `slow` (about a minute): CI
   runs it, `-m "not slow"` skips it while iterating. Fixed on the way: a
   separator of more than one character reached NumPy, which raised a
   `TypeError` nothing caught; `CsvSource.delimiter` is one character now.
   *Learned:* a widget in a folded section is not visible either, so the test
   opens every section first, or it skips them silently; a list is tried
   entry by entry until something visible changes, since its first entries
   are often what is drawn anyway ("outward" ticks, "stepfilled" bars).
   *Follow-ups:* choosing a column of another length for x breaks the figure
   until y follows, with a plain message; mark such columns in the list. A
   figure of 2 mm collapses its panels (Matplotlib warns); give the size a
   sensible lower bound. Width and height ratios: see item 2.
2. **Operation tests for what is not generated**: axis form, import, plot,
   fit and assistant dialogs, the outline's context menus, the data bar, the
   preview's zoom, pan and legend drag. Plus one test that triggers every
   `QAction` of the main window once on the fixture project: no exception, no
   raw message. A new action or dialog missing from the list fails the test,
   like U1.
   **Partly done** (2026-10-25): `tests/gui/test_every_action.py` triggers
   every menu action of the main window (found on the window, so a new one is
   tested without being listed) in a fresh window, and every entry of the
   outline's context menus for every object, undoing what each changed;
   dialogs are answered in the test, and no action may end in a message that
   figscribe calls a bug. Both tests are `slow`; CI runs the slow tests on
   Ubuntu with Python 3.13 only, which keeps the other jobs at their former
   two to three minutes (the field test alone added two to four to each).
   That job then took ten minutes; since decision 0028 every job runs the
   tests in parallel with pytest-xdist, and the sweeps are split to spread.
   **Done** (2026-11-26): the dialog tests click and pick, and the preview's
   wheel zoom, pan and legend drag have mouse-event tests
   (`tests/gui/test_interaction.py`).
3. **A manual checklist** in `docs/testing.md`, about 15 minutes, for what a
   test cannot judge: the result looks right; real mouse and trackpad on macOS
   and Windows; high DPI; dark mode; small window. Run before every release
   (part of B7) and for every pull request that changes what is seen.
   **Done** (2026-10-25): `docs/testing.md`, with what the automatic tests
   cover and eleven steps by hand.
   Found by hand the same day: check boxes were hard to see, a 1.45:1 edge
   from the Fusion style on white. They have their own look now (14 px, a
   4.3:1 edge, accent and a check mark when on, hover and focus), and the
   checklist asks for every control in each state.

*Done when:* items 1 to 5 above have failing tests and fixes; the field test
and the action test run in CI; `docs/testing.md` exists; how-to rule 10 holds.

### B9 Data paths that follow the project file (verified) — S to M

Raised by a lab user (2026-11-04): "the absolute path is used; one relative
to the figscribe file would be better". Looked at the same day, with a bug
on top:

- **Save As loses the data** (verified): open a project with its data next to
  it (the example), *Save As…* into another folder. `Document.save` writes
  the project as it is and takes the new folder as the base, so the relative
  path `scan.csv` points at nothing there: `data_states()` says "missing"
  for every source. A project copied by hand works only if its data goes
  with it, but *Save As* offers a copy without it.
- **A file outside the project folder is stored by its whole path**:
  `io/files.stored_path` is relative only when the file lies *below* the
  project folder (`Path.relative_to`), so data in a neighbouring folder
  (`../daten/x.csv`) or a parent is absolute. Such a project does not
  survive being moved or shared, and the script it writes (which computes its
  own relative path, `_relative`) is better off than the project.
- **Imported before the first save**: a project with no file has no folder,
  so `ImportDialog` and `import_numpy` store the absolute path
  (`str(path.resolve())`), and saving does not turn it relative, even when the
  data lies right next to the new file.

*Do* (test first; each of the three has a failing test):
1. **`stored_path` writes `..`** where the file is not below the folder:
   `os.path.relpath` with forward slashes, and the absolute path only where
   there is no relative one (another drive, a network share: `ValueError`,
   the same fallback as `codegen/script._relative`). Decision 0007 says
   "relative when below"; record the change.
2. **Saving re-bases the paths.** At *Save As* into another folder, and the
   first save of a project, each source's path is rewritten to be right
   from the new folder (relative where it can be, else absolute), so the
   data is found there. `[decide]` whether this is one undo step before the
   save (`SetField` on each source's `path`, which `PROTECTED_SOURCE_FIELDS`
   keeps from the assistant but not from the program) or happens silently
   when the file is written; proposed: the commands, so that the project the
   window shows is the one that was saved and the "saved" mark stays true.
3. **A hand-made copy** of a folder keeps working, as it does now.
4. Tests: *Save As* into a sibling and a child folder, the first save after an
   import, a file in a neighbouring folder, and the other-drive fallback
   (monkeypatched, as in B7.4); an old project with an absolute path still
   opens; a roundtrip; the checklist step for a project moved to another
   folder.

**Done** (2026-11-05, decision 0052; no schema bump, the paths are text):
`stored_path` writes `..` and is absolute only on another drive; `rebase_path`
and `Document.save` write the paths for the folder the project is saved to, so
*Save As* keeps the data found and an import before the first save becomes
relative. Chosen against the proposed commands (the user agreed, 2026-11-04): a path is
where a file lies seen from the project, not an edit, and as an undo step it would
point the data back at the old folder after a save. A path through the root of the
file system (another volume, another drive) stays absolute. *Learned:* the one thing it costs is that undoing
the removal of a data file after a *Save As* elsewhere restores its old path, and
*Locate file…* repairs it. `resolve_path` now returns a path without the dots, so
messages name the file plainly.

---

### B10 Faults found in review, left for later — S each

Noted in the reviews of 2026-11-26 and 27, beside what they changed. Test
first for each.

1. to 4. **Done** (2026-11-27, decision 0077): a fit that did not converge is
   drawn nowhere; own formulas keep their start values across units; breaks
   follow a unit change panel by panel; the fit dialog keeps untouched
   numbers exact. **Left of 3:** a panel with two datasets of its own, or with
   none, keeps its range and breaks across unit changes (as ranges did in
   0.3.0), and leads a shared axis if it is first. Solving it means storing
   the unit typed numbers are in. `[decide]` whether that is worth it.
5. ~~**The assistant may set a fit's `result`**~~ **Done** (2026-11-27):
   setting it, or inserting a fit that has one, is refused.
6. ~~**The assistant's check for too many ticks** with old data~~ **Done**
   (2026-11-27): a change to the data files is judged with the new data; before,
   it was not judged at all, as the old record did not read the new file.

---

## Phase 1 — The settings: complete, tidy, easy to find

The property panel is generated from the model (decision 0006), which keeps it
complete, but also shows the model's technical terms. This phase makes every
setting reachable, explained and phrased for a scientist, and moves rarely used
ones out of the way.

### U1 A test that no setting is forgotten — S

*Do:* a test that walks every field of every model class and asserts that it
- has a plain name in `gui/names.py` (`FIELD_NAMES`),
- has a tooltip in `TIPS` (today about 25 of about 90 fields have one),
- has an editor, or is listed in `SKIPPED` / `READ_ONLY` with a reason,
- has a placeholder if it is optional,
- is described for the assistant in `tools/spec.py`.

Then fill the gaps it reports. From now on a new field fails this test until it
is wired up everywhere.

**Done** (2026-10-24, decisions 0006 and 0008): `tests/test_field_coverage.py`
over 239 fields of 28 classes. Filled: 112 docstrings, 89 tooltips, 26 names,
14 texts for empty values. *Learned:* the assistant saw no field descriptions
at all, since pydantic only puts docstrings into the schema with
`use_attribute_docstrings`. Tooltips were keyed by field name and therefore
left out of nested fields, where names collide (`label`); they now go by
`"Class.field"` first. The "assistant description in `tools/spec.py`" became
the field's docstring, so it lives next to the field.

### U2 Plain terms instead of model terms — M

Concrete changes found in `gui/properties.py` and `gui/names.py`:

- **Counting from 1** on screen: *Row*, *Column* ("starting at 0") and *Header
  line (first = 0)* show 1-based numbers; the model stays 0-based.
- **Drawing order** as a number becomes *Bring to front* / *Send to back* in
  the context menu; the number moves to *More*.
- **Marker sizes**: lines say *Marker size (pt)*, points say *Marker area
  (pt²)*. One term, *Marker size (pt)*, everywhere; points convert to area for
  Matplotlib. `[decide]` whether the model field changes (schema bump) or only
  the panel converts.
- **Gaps between panels** (`hspace`, `wspace`) are Matplotlib fractions of the
  average axes size; show them in mm and convert.
- **Resolution (dpi)** only matters for PNG; move it from *Size* to an export
  section and say so.
- **Style sheet** as free text becomes a list of the bundled styles plus
  *Choose file…*.
- **Inset bounds**, **image extent**, **width/height ratios** as typed lists:
  inset bounds are set by dragging (see U4); extent gets four labelled fields;
  ratios get one field per row/column.
- **Colors**: four swatches today. Offer the ten of the current color cycle,
  recently used colors, and *same as …* another plot.

**Done** (2026-10-24, decision 0006), except the gaps between panels, now
U6. Marker size: the panel converts, the model keeps the area (answered).
*Learned:* *Drawing order* was already under *More*; the context menu now
has *Bring to front* / *Send to back*. There are no bundled styles yet, so
the list offers Matplotlib's (R1 adds its own). Eleven swatches in one row
made the whole form wider than the panel and clipped every field; they go
six to a row. Inset bounds stay a typed quad until U4 makes them draggable.

### U6 Gaps between panels in mm — M

`hspace`/`wspace` are fractions of the average panel size, and with the
automatic layout they come on top of the space for labels. Measured: 0.2
gives 18 mm at 60 mm figure height and 24 mm at 120 mm; 0 still leaves
14.5 mm for an x label. A gap in mm therefore needs model fields in mm and a
conversion in the renderer and the code generator (Matplotlib's constrained
layout has pads in inches, `h_pad`/`w_pad`, which may serve); a conversion
in the panel alone would be wrong as soon as the size or labels change.
`[decide]` the model change, with a schema bump, before building it.

### U3 Find any setting quickly — M

- A **search field** on top of the property panel that filters fields by name
  and tooltip ("tick", "font", "legend").
- A **command palette** (Ctrl+K): every menu action and every setting of the
  selection, by typing.
- **Basic first**: per object type, the five most used settings open, the rest
  under *More*; decide the five from the bench cases and from what users ask
  the assistant.
- Settings that **apply to several objects**: select several plots in the
  outline and change color, marker size or line width for all at once (one
  undo step).

**Done** (2026-10-26, decisions 0038 and 0039): the search above the
property panel (Ctrl+F) and the command palette (Ctrl+K); the basic
settings per kind of object first, the rest under *More*; several plots
chosen with Ctrl or Shift in the outline, changed together or deleted as
one undo step. *Follow-ups:* the preview marks only the last of several
plots chosen; a right-click on one of several chosen chooses it alone.

### U4 Change things where they are drawn — M

- Double-click an axis label, title, legend entry or note to edit its text in
  place.
- Drag the corners of an inset to resize it and the gap between grid panels
  to change the ratios (one undo step on release, like the legend).
- Right-click a plot: *Style like…*, *Bring to front*, *Fit…*, *Hide*.
- **Done** (2026-10-25, asked for by the user): in an axis' frame, the one
  drawn around it when selected, the wheel zooms and dragging pans that axis
  alone. Over the panel, Shift with the wheel still zooms x only and Ctrl or
  Alt y only. Clicking in the frame's gaps still selects nothing.

**Done** (2026-10-26, decision 0040): double-click editing of axis labels,
titles, legend entries and notes; dragging an inset's corner and the gaps of
the grid, one undo step on release; a right-click on a plot with *Style
like*, *Bring to front*, *Send to back*, *Fit…* and *Hide*. *Follow-ups:* a
title not set yet cannot be double-clicked, there is nothing drawn; a
column's share from a drag is approximate under constrained layout.

### U5 Missing everyday actions — S each

- **Duplicate** a plot, a panel, a figure (Ctrl+D).
- **Copy style / paste style** between plots (the format painter).
- **Same range in all panels** for x or y, from the panel's context menu.
- **Copy figure to clipboard** as PNG and SVG, for slides and documents.
- **Reveal data file** in the file manager.

**Done** (2026-10-29, decision 0042; no model field changed, so no schema
bump): *Edit > Duplicate* (Ctrl+D) acts on the selection: plots (right after
the originals, "… (copy)" in the legend), a panel with its plots, fits and
insets (into the cell to its right), a figure (F8's command, now under the
same key). *Copy Style* and *Paste Style* (Ctrl+Alt+C, Ctrl+Alt+V) keep a
snapshot of the plot and paste it onto every chosen plot as one step; *Style
like* from U4 runs on the same code (`paste_style`). *Same x / y range in all
panels* is in the panel's menu in the outline and the preview. *Copy Figure*
(Ctrl+Shift+C) puts PNG, SVG and a bitmap on the clipboard, the bytes of
`render.export_bytes`, which `export` now writes too. A data file in the
outline has *Show in Finder* (Explorer, file manager).
*Learned:* the action sweep counts a disabled action as a failure, so its
window copies a style first, or *Paste Style* would never be tried; and it
would have opened the real file manager, so it replaces
`reveal.show_in_file_manager`. A command stores a deep copy of what it is
given, so a test that changes the object it pushed changes nothing in the
model; two of the new tests did that and passed for the wrong reason until
they took the plot from the model. *Follow-ups, only if asked:* Copy Style
and Paste Style in the outline's and the preview's menus (the keys and
*Style like* cover the need); a duplicated panel takes one grid cell, not
the original's span, and leaves its residual panel with the original; a PDF
on the clipboard for Keynote and Pages; *Same range* for the right y axis;
a duplicated note, line or range lies on its original until it is moved or
edited. *Not checked by a test:* what other programs take from the clipboard
and how Explorer reads `/select,` with a path that has spaces (manual
checklist, step 12).

### U7 The version under Help — S

Asked for by the user (2026-10-29). There is no *Help* menu yet. Add one as
the last menu with *About figscribe*, a `QMessageBox.about` that names the
versions a bug report needs: figscribe (`figscribe.__version__`), Python,
Matplotlib, PySide6/Qt, the platform, and the link to the repository. Also
`app.setApplicationVersion(__version__)` in `gui/app.py`.
- On macOS, Qt moves an action whose text starts with "About" into the
  application menu and leaves *Help* empty. The user asked for it under
  *Help*, so the action gets `QAction.MenuRole.NoRole`.
- The action sweep (`tests/gui/test_every_action.py`) replaces
  `QMessageBox.about`, or the modal box would hang the offscreen test.
- Tests: the text names each version; *Help* is the last menu and has the
  entry; the menu role; triggering it shows the version.

**Done** (2026-10-29): `gui/about.py` builds the text; *Help > About
figscribe* is the last menu, with the menu role `NoRole` so macOS leaves it
there; `app.set_application_identity` sets the application's name and
version. The action sweep lists *Help* among the menus and stubs
`QMessageBox.about`, which would block offscreen. *Not checked by a test:*
that macOS really leaves the entry in *Help* (manual checklist, step 13).

### U8 A background behind a note — S

Asked for by the user (2026-10-29): over a grid, a note is hard to read.
Proposed: `Annotation.background: Color | None` (None by default, so saved
files stay as they are), offered as a color with "none" and white first.
The renderer and the script pass `bbox=dict(boxstyle="round,pad=0.2",
facecolor=..., edgecolor="none")` to `annotate`. The whole chain for the
field, a roundtrip test, an image baseline with a grid, an equivalence case.
*Later, if asked:* a frame around the note; the same for panel labels drawn
inside the corner (F3).

**Done** (2026-10-29; no schema bump, the default draws no box):
`Annotation.background`, a color shown in the panel after *Color*, with white
first among the swatches; empty means none. The box has rounded corners and
no frame, in the renderer and in the script. Also named in `model/styles.py`
(`KINDS`) and the panel's color fields, as every color field must be.
*Follow-ups, only if asked:* a frame around the note; the same for panel
labels drawn inside the corner (F3). A lab user asked for it again on
2026-11-04 ("text fields with a white background, because of the grid
lines"); it is done.

### U9 Where am I: a path in the panel, and the axes in the outline — M

Asked for by the user (2026-10-29): from *X axis* or *Y axis* there is no
way back, other than clicking something else.
- **A path** instead of the kicker of the property panel's header
  ("X AXIS · PANEL A"): *Figure › Panel A › X axis*, each part a link that
  selects it (`document.select`); for a plot *Figure › Panel A › the plot*,
  for a fit also its plot; for an inset its parent panel. With several
  figures the first part is the figure's name.
- **The axes in the outline**: under each panel's heading, before its
  plots, a row for the x axis, the y axis and, if there is one, the right y
  axis, with `axis_summary` in the second column ("Time (s), 0–10"). The
  row selects the axis id that the preview's click on an axis already uses
  (`panel/x`), and the outline follows when the axis is chosen in the
  preview. Right-click: *Same x range in all panels* for that axis.
- Tests the way a person uses it (B8): click each part of the path; click
  an axis row and see the axis form; select an axis in the preview and see
  its row selected. The existing outline tests that count rows change.
- *Later, if asked:* fold a panel in the outline when there are many.

**Done** (2026-10-29; no model field changed): `gui/path.py` gives the path
of any object or axis, *Figure › Panel › item*, as the user put it (an inset
is reached through its host panel); the property panel shows it in place of
the kicker whenever it has more than one part, and its parts are flat
buttons. The outline has a row for the x and the y axis of every panel and
for the right y axis when there is one, with the axis's label and unit and
its summary as tooltip; the axis chosen in the figure selects its row. A
right-click on an x or y row offers the same range for all panels (not for
insets or the right y axis). Unlike the sketch above, a fit has no extra
part for its plot. *Learned:* `Document` already took axis ids, selecting
one in another figure brings that figure up; the preview's click and the
outline row use the same id. *Follow-ups, only if asked:* folding panels;
the path in the preview's status line.

### U10 The residuals' line width and zero line — S

Asked for by the user (2026-10-29): the residuals made with a fit have no
line width. `ResidualPlot` has color, marker, marker size and line style,
but no `linewidth`, and the dashed zero line is fixed in the renderer
(grey, 0.8 pt, `--`).
- `ResidualPlot.linewidth: float | None` (None follows the style), for the
  joining line and the error bars.
- Proposed with it: the zero line's color, width and style, or none
  (`zero_line: bool = True`, `zero_color`, `zero_linewidth`,
  `zero_linestyle`, defaults as drawn now, so saved files stay as they are).
- The whole chain for each field and the U1 test; the fit dialog stays as
  it is, the panel of the residual plot shows the new fields.

**Done** (2026-10-29; no schema bump, the defaults draw what was drawn):
`ResidualPlot.linewidth` (None follows the style) and `zero_line`,
`zero_color`, `zero_linewidth`, `zero_linestyle`, through the renderer, the
script, the panel (the width is among the first settings, the zero line
under *More*), the assistant's `set_field` and an image baseline
`residuals`. Two rules in `gui/effect.py`: the zero line's settings do
nothing while it is off, and the width does nothing while no line is joined
and the data has no y errors. *Learned:* a new color or line style field is
named in `model/styles.py` (`KINDS`), or a typed "2" is taken by the model
and breaks the drawing; the every-field test found it. *Not done:* the fit
dialog still offers no look for the residuals it adds; the panel does.

### U11 The settings panel rearranged, element by element — M

Asked for by the user (2026-11-03): go through the settings panel once more
and change the arrangement, for each kind of element on its own and talked
through with the user: the figure, a panel, an axis, each kind of plot, a
fit, a note, and so on.

How to work on it:
- One element at a time. For each, show the user how the panel looks now
  (the sections, the order of the fields, what is under *More*), propose
  another arrangement, and only build what the user has agreed to. Several
  small elements may share a branch, a large one has its own.
- It changes `SECTIONS`, `SECTION_NAMES` and the basic settings in
  `gui/properties.py`, not the model; the field coverage, the every-field
  and the search tests must stay green, and the manual checklist
  (`docs/testing.md`) is gone through for each element, since this is what
  is seen.
- Record what was agreed for each element in `docs/decisions.md` (the next
  free number, one entry for the work or one per element), so that the next
  session does not undo it.

**The figure: done** (2026-11-04, decision 0048). *Format* (name, size, PNG
resolution, style sheet), *Text* (font size, units in labels, line up axis
labels, panel labels with their letters under the box), *Ticks and frame* (the
two tick settings in view), *Widths and lengths* and *Panel layout* (both
folded); no *More* where one field would be in it. New figures start with
inward ticks on all sides; saved files keep what they have. **The sections stay
a column** (the user, on pictures and the advisor's opinion); tabs may be looked
at again after some days of use. **Rules for every element** (the advisor's, in
0048): a section name says what is in it without repeating the header; no
section of one or two fields and no *More* unless several rare settings are in
it; short nouns; the same word means the same everywhere; a folded section's
name says whether to open it; a caption makes sense on its own, since the search
shows rows alone; the groups in one order everywhere (what it is, what it shows,
how it looks, the rare). **The panel: done** (2026-11-05, decision 0049): *Title and axes* (the title first,
then the cards of the axes, the box for a right y axis with its card right after
it), *Grid* (the box with its settings under it), *Legend*, and the folded
*Place in layout* (an inset: *Place in panel*); no *More*; the legend's captions
*Columns of entries* and *Position (dragged)*. **The axis form: done** (2026-11-05, decision 0050): *Label* (with *Label size* and
*Label distance*), *Scale* (type, from … to, the linear zone, *Number size*) and
*Ticks* (major with *Distance* or *Values*, tick labels, minor), no *Text size*.
*Fixed on the way:* a section folded on an axis came back open, because the form
was built under the kind of the object before it. **Line, points and error bars: done**
(2026-11-05, decision 0051): *Label and data* (*Legend entry*), *Units and rows*
(with *Fewer points* under its box, the conversion rows saying *x:* or *y:*),
*Look* (marker size and line width with their marker and line), *Error bars*
(cap, width, the band under its box), the folded *Left-out points* and *More*
(opacity, visible, drawing order). *Still to do, one element at a time:* the
other kinds of plot (histogram, Allan deviation, image, color mesh), the fit and
residuals, the note, reference lines and ranges, the data files. *Also:* a thin line under every section (the stylesheet had always asked for
one, but a plain `QWidget` paints no border without `WA_StyledBackground`, so it
never showed) and every section folds with a click, the rare ones starting
folded, kept per kind of object while the program runs (the user's wishes; not
saved between runs). *Learned:* a test that passed on one pixel (a grey stretch
of a line in a small inset) failed when the new ticks hid it; check what a sweep
sees before a change of defaults.

**The rest: done** (2026-11-05, decisions 0060 to 0062, accepted after the
user had looked): the note, reference lines and ranges, the fit and its
residuals, histogram, Allan deviation, image and color mesh. The data files
are left as they are. Still to be looked at in the application: an image's
two boxes *Color bar* and *Color bar shown* (0062).

### U12 Finding the elements the examples use — S, with the user

Asked for by the user (2026-11-04), after opening some of the gallery's
examples: several elements they use are not easy to find, for instance the
shaded range, and how a note gets its arrow. Go through the twelve examples,
list every element and setting each one uses, and for each ask where a new
user would look for it (the *Insert* menu, the outline's context menu, the
command palette, the property panel, the search) and whether it is found
there. Propose the changes, such as menu entries, names, a hint in the empty
panel or an entry for *Insert > Add* that says what it makes; nothing is built
before the user has agreed to them, as in U11. Hold the result with a test that
every example's element kinds are reachable from the *Insert* menu or the
command palette under a name a person would search for.

**Agreed with the user (2026-11-04), in three branches.** The toolbar first
(decision 0055, **done**: kind icons, *Reference* and *Plot* menus, icons alone
in a narrow window). Then search and names (decision 0056, **done**: synonyms
for the command palette, a hint in the empty property panel, and the test
above, which fails when an example uses a kind without words). Then the settings of an
axis (log, symlog, limits, ticks; decision 0058, **done**: found from a
selected panel or plot too). Then the note's arrow by
right-clicking the note (decision 0057, **done**: *Add an arrow*, *Point the
note's arrow here*, *Remove the note's arrow*); dragging the tip is a later
step if that is not enough. Measured on the examples: *shade*
finds the shaded range, *band* and *region* do not; the arrow is only a typed
pair of numbers, and nothing is found for "arrow" when no note is selected.

---

## Phase 2 — What a scientist needs to analyse and publish

Ordered by how often the need comes up when evaluating measurements. Each new
artist or field goes through all four outputs (see "How to work", rule 5).

### F1 Fits that hold up in a paper — L

The fit core is sound (weighted `curve_fit`, 1σ, reduced χ², singular
covariance detected). Missing:
1. **Fit range**: fit only x in [a, b], typed or dragged in the preview; stored
   on `FitCurve`, applied in the script with a mask. Draw the curve over the
   fit range or the full range (option).
   **Typed: done** (2026-10-26, pulled forward at the user's request):
   `FitCurve.fit_range` and `extend_curve`; the dialog fits only the points
   in range ("17 of 41 points"), guesses untyped start values from them, and
   draws the curve over the range where there is data unless told to span
   all of it; residuals show the fitted points; the script uses a named mask
   `in_range`. *Open:* dragging the range in the preview.
2. **Fixed parameters and bounds** per parameter in the fit dialog (bounds go
   to `curve_fit(bounds=...)`, fixed ones become constants of the model).
   Asked for by the user (2026-10-25): a start value that is kept as it is.
   **Done** (2026-10-25, decision 0029): `FitCurve.fixed` and
   `parameter_bounds`, in the fit dialog ("held", and a range per parameter),
   the assistant's fit tool, the script and the panel's result card.
   *Learned:* the field could not be called `bounds`, which an inset already
   has, since the panel's lists go by field name. A guessed start value
   outside a bound the user set is moved in; a typed one is refused.
   Changing a fit that is there: **done** the same day. "Change the fit…" on
   the panel's result card opens the dialog on the fit as it is (model, start
   values, held, bounds, label) and "Update fit" is one undo step
   (`fit.update_fit`); its residuals and its look stay as they are.
3. **Show the result in the figure**: a text box (a note bound to the fit)
   with chosen parameters as `value ± error unit`, rounded to two significant
   digits of the error as `names.with_error` already does; updates on refit.
4. **Export the result**: copy as text, CSV, or a LaTeX table row.
   **As text: done** (2026-10-26, asked for by the user): the result card's
   values can be selected, "Copy the result" copies parameters, χ²ᵣ and the
   residuals, and the card now tells the points fitted, the residual RMS
   and the largest residual with its row (`fit.residuals`). *Open:* CSV and
   a LaTeX table row.
5. **Confidence band** (1σ) around the curve from the covariance, shaded.
6. **More models**: sine, power law, logistic, Voigt, sum of two Gaussians or
   Lorentzians, exponential with offset; templates for the custom expression.
7. **Weighting** choice: none, y errors (today's default), Poisson (√y).
8. `[decide]` **x errors**: orthogonal distance regression via `scipy.odr`
   when x errors exist, or document that they are ignored.
9. **The curve beyond the data.** Asked for by a lab user (2026-11-04): draw
   the fit over a larger range than the points, to extrapolate to a value
   not measured yet. Today `_draw_fit` draws over the fit range, or with
   `extend_curve` over all the data, never beyond. Proposed:
   `FitCurve.curve_range: tuple[float, float] | None` (None as now; no schema
   bump), typed in the fit dialog and in the panel as *Draw the curve from …
   to …*, in the unit the plot shows. `[decide]` whether a typed range is
   enough or "to the axis limits" is wanted as well. On a logarithmic axis
   the curve is sampled evenly in log x; the script makes the same
   `np.linspace` or `np.geomspace`; an equivalence case and a baseline; the
   assistant's `fit` tool and `set_field`; a range that does not reach the
   data is a problem in the list. Leave `extend_curve` as it is.

   **Done** (2026-11-26, decision 0074): `curve_range`, `curve_to_limits` for
   a typed x range, and the part beyond the data dashed,
   with a box to switch that off and its own line style, color and width, as the
   user asked. *Learned:* the curve's
   ends were worked out in three places; they now come from
   `FitCurve.curve_ends`. *Decided against:* automatic axis limits as ends.
   *Offered, not asked for yet:* a legend entry of its own for the part beyond
   the data.

### F2 Leave points out, reproducibly — M

Click points in the preview to exclude them from a plot or a fit (outliers,
detector glitches). Stored as indices on the plot, shown hollow or grey,
emitted in the script as a mask with a comment. Also a row range per plot
("rows 100 to 2 000"). The data file stays untouched.

**Decided with the user (2026-10-26)**, pulled forward after F1.1:
- Left-out points are stored **on the plot**, so every fit of it skips them,
  and are drawn in **another color**, light grey by default; the color and,
  if wanted, a marker of their own can be set.
- **Finding outliers** in the fit dialog: points whose residual exceeds k·σ
  (k = 3; σ the point's error bar, or a robust scatter (MAD) without one),
  refitting until nothing changes. They are **proposed**, and only left out
  once the user confirms; they then join the same list, with a note on how
  they were found. Not a rule stored on the fit: a list stays the same when
  fitted again and reads plainly in the script.
- Order: leaving points out by hand (right-click a point in the preview),
  then finding outliers.

**By hand: done** (2026-10-26): `left_out`, `left_out_color` and
`left_out_marker` on line, scatter and error bar plots; right-click a point
in the preview, "Leave out row 13" or "Take row 13 back in" (rows counted
from 1 on screen, from 0 in the model), which fits every fit of the plot
again in the same undo step and is refused if a fit would lack points; the
assistant's `set_field` on `left_out` does the same. Residuals skip them
too; the script names the mask `kept`. *Learned:* the click must pick the
nearest point over all drawn parts, since the kept line also lies within
the pick radius of a left-out point. *Open:* ~~a row range per plot~~
(planned as F11, by x values); the panel shows which rows are left out
only in the preview.

**Finding outliers: done** (2026-10-26): "Find outliers" in the fit dialog
proposes the points beyond k·σ (`fit.outliers`, iterated until the set
settles); "Leave them out" shows the fit without them, and only "Add fit" or
"Update fit" leaves them out of the plot, with the fit as one undo step and
`left_out_note` ("rows 11, 31: more than 3σ off the Gaussian fit"), which
the panel lets the user edit and the script prints. Also fixed: the dialog
fitted the plot's left-out rows, which `refit` skipped.

**The look, as the user asked (2026-10-26):** markers are chosen from a list
of every Matplotlib marker, each drawn (`gui/markers.py`), instead of four
buttons and a text field. A left-out point's marker is "like the plot" by
default (`"same"`), and "no marker" means none, as for the plot. A line runs
on through the left-out rows in their color, with `left_out_linestyle` (like
the plot by default, "none" for a gap), instead of joining the kept points
across them. Also asked for: a fit can draw the plot's points outside its range
like left-out ones (`outside_as_left_out`, a switch in the fit dialog and the
panel; only drawn so, not left out), and a marker list ends in "Custom…",
which asks for any Matplotlib marker such as `$\alpha$`. *Follow-up after U2
is merged:* remove the old `MarkerEditor` and its four `MARKERS` from
`gui/properties.py`, no longer used, and move the `QInputDialog` import of
`ask_marker` up to the others; both wait because U2 changes those lines.
**Done** (2026-10-26), with the theme's marker icons, which only it used.

### F3 Panel labels for journals — S

(a), (b), (c) on each panel, automatically in reading order: style `(a)`,
`a)`, `a`, `A`, bold or not, position inside or outside the corner, font size.
A setting on `Figure`; insets get none by default.

**Done** (2026-10-26, decision 0033): `Figure.panel_labels`, switched on in
the figure's *Style* section; style `(a)`, `a)`, `a` or `A`, bold, outside
or inside the top left corner, font size, and insets on request. The script
letters the panels in one loop. *Learned:* `ax.annotate` with
`textcoords="offset fontsize"` keeps the gap in step with the letter's size,
and the constrained layout makes room for it outside. *Follow-ups:* a panel
of residuals usually shares the letter of the plot above it: a switch per
panel to leave it out of the lettering. An inset lettered outside its corner
sits in its parent's plot and may meet the parent's title when the inset is
at the top.

### F4 Plot types that are missing — M each

In order of demand:
1. **Reference lines and shaded spans**: horizontal/vertical line at a value,
   shaded x or y interval (`axhline`, `axvline`, `axvspan`), with label.
   **Done** (2026-10-26, decision 0034): `ReferenceLine` and `ShadedSpan`,
   vertical or horizontal, grey by default, the range light and behind the
   data. *Insert > Add Line or Range*, the same in a panel's context menu in
   the outline (in the middle of what the panel shows), and a right-click in
   the preview, which puts one where it was clicked; values are rounded to a
   hundredth of the shown range. The problem list reports one at or below
   zero on a log axis. *Follow-ups:* drag a line or a range's edges in the
   preview, like a note; ~~the panel offers "y axis" for a vertical line,
   where it does nothing~~ (greyed out since B8 item 4).
2. **Error band**: a line with a shaded ±error region (`fill_between`), for
   dense data where error bars clutter.
   **Done** (2026-10-26, decision 0035): `ErrorbarPlot.band`, a check box
   "Error band" in the plot's "Look", draws the y errors as a band in the
   plot's color (or its own) just behind the line, with a gap at left-out
   rows; x errors stay bars, fits are weighted as before. A band without y
   errors is reported in the problem list. Typing a refused color into any
   color field no longer breaks the panel the next time it is built (the
   color was remembered before it was checked). *Follow-ups:* the legend
   could show the band behind the line; ~~cap size and error bar width show
   but do nothing while a band has no x errors beside it~~ (greyed out since
   B8 item 4).
3. **Hollow markers** and marker edge width; separate error bar color and cap
   thickness; *error bar on every n-th point* for dense data.
4. **Step plot** (drawstyle) for spectra and histograms of counts.
5. **Points colored by a third column**, with a color bar.
6. **Series with offset** (waterfall) for spectra or curves at several
   temperatures, with a colormap across the series.
7. **Contour lines** and filled contours for 2-D data.
8. **Bar chart** for categories.
9. **Allan deviation** (asked for by the user, 2026-10-26; decision 0036):
   σ_y(τ) of a time series against τ, on log-log axes, the standard figure
   for the stability of clocks, lasers, gyroscopes and sensors. A plot type
   of its own, computed like a histogram is: the model stores what is
   computed, the renderer and the script compute it with the same NumPy.
   - **Input**: one column of fractional frequency values y, or of phase
     x in s; the sample interval τ0 as a number, or from a column of times
     (refused, with a message, when the times are not evenly spaced).
   - **Variant**: overlapping ADEV first. From phase x (for frequency data
     x = τ0 · cumsum(y), with a leading 0), N phase points and τ = m·τ0:
     σ²(τ) = Σ (x[i+2m] − 2x[i+m] + x[i])² / (2 τ² (N − 2m)). Modified
     ADEV, Hadamard deviation and time deviation later, as a choice.
   - **τ values**: octaves (m = 1, 2, 4, …) by default, or decades (1, 2,
     5, 10, …), or every m; up to m = (N − 1) // 2.
   - **Error bars**: σ / √(N − 2m) at first; χ² confidence intervals
     (equivalent degrees of freedom, `scipy.stats.chi2`) later.
   - **Adding one** sets both axes of the panel to log and labels them
     τ (s) and σ_y(τ), as adding residuals sets up their panel.
   - **The script** defines a short function `overlapping_adev(phase, tau0,
     m)` and calls it; no `allantools`.
   - **Not offered**: points left out (F2), which would cut the series;
     NaN in the column is a problem in the list, not silently skipped.
   - **Tests**: the reference values in NIST SP 1065 (section 12, the
     1000-point test set), white frequency noise falling as τ^(−1/2) with
     the known level, both inputs (frequency and phase) giving the same
     curve, and the pixel equivalence of the script.

   **Done** (2026-10-26), as planned:
   - `AllanDeviationPlot` ("allan"), computed in `figscribe/allan.py`;
     the script defines `overlapping_adev` and repeats the steps.
   - A tile in the plot dialog, with "Values" and an optional "Times".
   - Added to an empty panel, the axes become log-log, τ (s) against
     σ_y(τ).
   - "Sample interval" is greyed while a column of times gives it.
   - A series with gaps is not drawn, in figscribe and the script alike,
     and the problem list says so; uneven times are refused in words.

   Checked against `allantools` outside the repository: agreement to 10⁻¹⁴
   for every spacing and for phase input. The NIST test series gives
   0.2922319 at τ = 1 and 0.09159953 at τ = 10, as published, and its
   mean 0.4897745 (the series starts with the seed itself).
   *Learned:* `2 ** np.arange(64)` overflows to a negative number at 2⁶³,
   which then passes `m <= top`; 62 octaves are enough. In the edge-data
   matrix, values at or below zero on a log axis are no problem for an
   Allan deviation: the axis shows σ, not the values.
   *Follow-ups:* modified ADEV, Hadamard and time deviation as a choice;
   χ² confidence intervals; the plot dialog could pick a column named "t"
   or "time" as the times.

### F5 Axes for publication — M

1. **Number format** of tick labels: automatic, fixed decimals, scientific
   (×10ⁿ at the axis end or per tick), and the **decimal comma** for German
   theses and journals. Per figure, overridable per axis. **Done** (2026-11-26,
   decision 0071; no schema bump), as the user chose from pictures: the format
   per axis (`AxisSpec.number_format`, `decimals`), the comma per figure
   (`Figure.decimal_comma`, off by default). Scientific is per tick. *Learned:*
   a comma in mathtext needs `{,}`; ticks every fixed step can put zero at
   1e-17, which a formatter of ours printed (fixed). *Follow-ups, only if
   asked:* ×10ⁿ once at the axis end; the comma in legends, notes and fit
   results; a format for color bars.
2. **Invert** an axis (wavenumbers, binding energies). **Done**
   (2026-11-20, decision 0067; no schema bump): `AxisSpec.inverted`, and a
   range typed highest end first reverses an axis as before; the box
   *Direction* in *Scale* shows both and clearing it puts the range right too.
   *Learned:* `set_inverted(True)` keeps an automatic range automatic, but
   `invert_xaxis()` toggles, which breaks panels that share an axis.
3. **Second x axis on top** that converts the bottom one (wavelength ↔
   energy, temperature ↔ 1/T), from a small set of conversions or an
   expression, like the right y axis.
4. **Frame**: hide the top/right spines; offset spines. **Hiding done**
   (2026-11-20, decision 0068; no schema bump): `Figure.open_frame`, a check
   box *Open frame* in *Ticks and frame*; the tick marks on top and right go
   with the lines, a right y axis keeps its own, and *Ticks on all sides* is
   greyed out meanwhile. *Learned:* hiding the lines alone leaves the tick
   marks standing in the empty, and a style sheet such as `classic` turns them
   on again unless they are written off. *Open:* offsetting the spines.
5. ~~**Date and time** axes for logged data.~~ **Done** (2026-11-28, decision
   0082; no schema bump): the sources record their time columns; a date axis
   for line, points and error bars, the time since the start by a conversion.
   *Learned:* Qt sets the system's language, so month names would differ
   between window and script (numbers only); NumPy converts time zones without
   a word; Matplotlib crowds date labels on narrow panels, so their number
   follows the axis length. *Open:* try files of real loggers and of a real
   Excel and Calc; date and time of day in two columns, and German dates, are
   not read; durations (`timedelta64`) of a NumPy file are plotted as the raw
   counts of their unit, as before 0082 (`[decide]`: refusing them would stop
   a 0.3.0 project that plots them). *Follow-ups, only if asked:* fits, histograms, reduced points,
   broken axes and color meshes over dates; a date format setting.
6. **Broken axes.** **Done** (2026-11-26, decision 0072; no schema bump):
   `AxisSpec.breaks`, one Matplotlib axis with a squeezed scale and clipping
   instead of the separate axes sketched below. *Learned:* `set_xscale` does
   not redo a range that `axhline` has settled; a script must find the cuts
   from its own data. Where two panels with data of their own share a broken
   axis, a change of units leaves the breaks in the old numbers (open). A
   review after the merge found ten faults, since fixed:
   renderer and script have to decide what to cut by one rule from the model,
   and whatever counts ticks, converts units or draws a line (the Allan
   deviation too) has to know of breaks. *Follow-ups, only if asked:* log axes;
   notes within a break; a magnified stretch; images.
   Before it was built: No longer later: asked for by a lab user (2026-11-04),
   who will add a measurement at the zinc point to a diagram after a break
   in an axis. `[decide]` before building; this is an L. Matplotlib has no
   broken axis, so it is drawn as two or more axes side by side (or one
   above the other) that share the other axis, with a gap and the usual
   slanted break marks, the widths following the lengths of the ranges. To
   settle with the user: one break or several; x only, or y too; how the
   ranges are given (`AxisSpec.breaks`, a list of (from, to)); what a plot,
   a fit, a note, a reference line, a shaded range and an inset do at a
   break (each is drawn in every part it reaches); the legend; shared axes,
   residual panels and colour bars next to it; the problem list; and the
   script, which must draw the same with the parts written out as a person
   would (`fig.add_subplot`, `sharey`, break marks). The model field and the
   assistant's tools come with it, and the property panel and the axis form
   (rows for each range).
7. `[decide]` **Which side an axis is on.** Matplotlib has four cases, and
   figscribe covers two:

   | Case | Matplotlib | figscribe |
   |---|---|---|
   | Tick marks on all sides, numbers only on one | `tick_params(top=True, right=True)` | `Figure.ticks_all_sides`, per figure |
   | The same axis, with numbers and label, on the other side | `yaxis.tick_right()`, `set_label_position("right")` | missing |
   | The same numbers on both sides | `tick_params(labelright=True)` | missing |
   | A second axis with its own scale and data | `twinx()` / `twiny()` | `Axes.y_right`; none on top |

   Proposal: keep placement and a second axis apart. `AxisSpec` gets `side`:
   `"left"`, `"right"` or `"both"` for y, `"bottom"`, `"top"` or `"both"` for
   x, set per panel, since in a grid with `share_y` the right column often
   wants its labels on the right. `y_right` stays the second axis with its own
   scale. While a panel has one, the right side is its: the command and
   `validate_references` refuse `side="right"` or `"both"` for y with a plain
   message, as B4 does. In the axis form a choice "Side: left / right / both",
   apart from the box "Second y axis with its own scale", whose tooltip says
   the difference. Nothing like it exists in the code yet (checked
   2026-10-25: no field, no `tick_right` or `set_label_position` in the
   renderer or the code generator). Questions:
   1. Are left/right/both enough, or also "label left, numbers right"?
      Proposed: enough; the split is rare.
   2. A second, independent x axis on top (`x_top`, `twiny`) along with it,
      like `y_right`? Not the same as item 3, which converts the bottom axis
      (`secondary_xaxis`); decide whether both are wanted.
   3. Adding a second y axis while `side="right"` is set: refuse and explain,
      or move the side back to the left? Proposed: refuse and explain.
8. **Line widths of frame, ticks and grid.** Journals ask for a frame and
   ticks of a stated width (often 0.5 to 1 pt), and a fine or dotted grid.
   **Done** (2026-10-26): per figure, as the tick direction is, so that every
   panel matches: `frame_width`, `tick_width`, `tick_length`,
   `minor_tick_width` and `minor_tick_length`, in pt, each empty for the
   style's. They become rcParams (`axes.linewidth`, `xtick.major.width`,
   …), which the script sets in the one `plt.rcParams.update` it already
   writes for the ticks; the frame width also reaches the colour bar's
   outline, as in Matplotlib. Per panel, beside the grid color:
   `grid_linewidth` and `grid_linestyle` (solid, dashed, dotted,
   dash-dotted; "none" is not offered, it would be no grid).
9. **Axis labels in line across panels, and their distance.** Asked for
   by the user (2026-10-29). Today a y label sits as far left as the tick
   numbers of its panel are wide, so in a column of panels the labels
   stagger. Decided with the user:
   - **Aligned automatically**: `Figure.align_labels: bool`, a switch in
     the figure's *Style* section; the renderer and the script call
     `fig.align_labels()` (x labels in a row, y labels in a column).
   - **A distance per axis in pt**: `AxisSpec.labelpad: float | None`
     (None follows the style), so the right y axis has it too; the script
     writes `labelpad=` on `set_xlabel`/`set_ylabel`. A field "Label
     distance" in the axis form.
   - Not wanted for now: dragging a label in the preview.
   - Only grid panels are aligned: no insets, no twin axes; panels that
     span several cells and residual panels need a look. Check that
     `align_labels` and the constrained layout agree, with a render test
     that compares label positions, and a figure with an inset and a right
     y axis.
   - The whole chain for each field (renderer, code generator, panel,
     `names.py`, `tools/spec.py`, `everything.py`), a roundtrip test, an
     image baseline and an equivalence case.
   - **On by default**, also for files saved before (decided with the user,
     2026-10-29): no schema bump and no migration, but a saved multi-panel
     figure looks different once opened. Update the image baselines and
     look at them, and say so in the CHANGELOG. Record it in a decision.

   **Done** (2026-10-29, decision 0043): `Figure.align_labels` (on; a switch
   in the figure's *Style*, greyed while there is one panel) and
   `AxisSpec.labelpad` (*Distance (pt)* in the axis form, at least 0). The
   renderer and the script line up the same axes: grid panels and their right
   y axes, never insets or colour bars, and without the constrained layout
   not a panel with a colour bar (`aligned_axes`); the script writes plain
   `fig.align_labels()` when that is every axes of the figure and a list
   otherwise. Only the `two_panels` baseline changed, looked at. *Learned:*
   without the constrained layout a colour bar splits its panel's grid cell,
   and the alignment then took the panel for one in the first column and
   pulled its label out of the figure; a test with the bar in the second
   column found it. *Not done:* a distance cannot be greyed without a label
   (the axis form has no such mechanism, the tooltip says it needs one).

10. **Minor grid lines of their own.** Asked for by a lab user (2026-11-04):
    thinner than the major lines, set apart. Today one width, style and color
    serve both (`ax.grid(True, which=…, **style)`). Proposed per panel, beside
    the grid's own settings: `grid_minor_linewidth`, `grid_minor_linestyle` and
    `grid_minor_color`, each empty meaning "as the major grid" so that saved
    files are drawn as before (no schema bump); the renderer and the script
    make a second `grid(which="minor")` call when any is set; greyed out
    while the grid shows only major lines (a B8.4 rule); the whole chain of rule
    5 and an image baseline with both kinds of lines. `[decide]` whether the
    minor lines should be thinner by default (say half) when *Grid lines at*
    is "both", instead of equal.

    **Done** (2026-11-26, decision 0073): the three fields as proposed, and
    the user chose half the width by default when both are shown. *Learned:*
    Matplotlib's `get_xgridlines()` gives the major lines only, so minor grid
    lines ran across an axis break; fixed in the same pull request.

### F6 Several files as one series — M

Import many files at once (a folder or a multi-selection) with the same
column choice, one plot per file, legend from the file name or a number in
it, colors from a colormap in file order. The everyday case of "the same
measurement at ten temperatures". The script loads them in a loop.

### F7 Data formats — M each

1. ~~**HDF5**~~ **Done** (2026-11-28, decision 0081): a group, a table of
   records or one dataset per data source, chosen in a tree; `h5py` built in.
   *Learned:* read from bytes in memory, HDF5 resolves an external link within
   the same bytes and fills a virtual dataset with zeros without a word.
   *Open:* try files from real instruments (the tests write their own); the
   whole file is held in memory, large files wait for E1; scale and offset
   attributes (netCDF) are not applied; MATLAB 7.3 `.mat` files are not
   offered. *Follow-ups, only if asked:* single datasets of several groups
   imported at once.
2. **Tab/whitespace `.txt` and `.dat`** are already readable; make sure the
   import dialog's detection finds them, including several blanks.
3. ~~**Excel and LibreOffice Calc**~~ **Done** (2026-11-27, decision 0079):
   `.xlsx`, `.xls`, `.ods` with `python-calamine`. *Learned:* a formula error
   and a formula without a stored result read as empty cells; every save of the
   workbook is a changed file; data files named like `2026-11-27 run.csv` gave
   scripts that did not run (fixed on the way, in 0.3.0 too). *Open:* try files
   saved by a real Excel and LibreOffice (the tests write their own); date and
   time columns wait for F5.5. The installers' notices name the Rust parts
   compiled in since 0080. *Follow-ups, only if asked:* `u(x)` recognised as the
   error of x; several sheets imported at once.

### F8 Several figures in one project — M

The model holds a list of figures, but the GUI and `figscribe script` only
use the first, and there is no *Add figure*. Add, duplicate, rename, reorder
and switch figures (tabs or the outline), *Export all*, and
`figscribe script --figure NAME` / `--all`. Asked for by the user
(2026-10-25): a scientist's project typically has several plots. The toolbar
adds things in the order a figure is built (Data, Panel, Plot, Fit, Note,
since 2026-10-26); *Figure* joins it after *Data*, as the user proposed.

**Done** (2026-10-26, decision 0037): a tab bar above the preview while a
project has several figures (the user's choice: tabs and the outline), the
same menu in both (rename, duplicate, move, delete), *Insert > Add Figure*
and *Duplicate Figure*, *Figure* in the toolbar, *File > Export All
Figures…*, `figscribe script --figure NAME` and `--all`. A new figure takes
the shown one's look. *Follow-ups:* the assistant's preview and script tools
use the shown figure and cannot name another; a figure from a template.

### F9 Reading values off the figure — S

A data cursor: hover shows the nearest point's x and y in the status bar; a
selected plot shows N, mean, standard deviation, min and max of its visible
data. Read-only, nothing stored: a quick look, not a statistics suite.

### F10 Questions of scope for analysis tools — `[decide]`

The brief excludes column formulas and a statistics suite. Some light analysis
is still asked for when plotting measurements. Decide each before building:
- **Scale and offset per plotted column** (unit conversion, baseline
  subtraction, normalise to maximum), stored on the column reference and
  written as one line in the script. Small, but touches the non-goal.
  *Decided* (2026-10-26, decision 0041): a factor and a start at zero per
  plot and axis, on the data, with a range per plot; planned as F11.
  Baseline subtraction and normalising stay open.
- **Smoothing** (moving average, Savitzky–Golay) as a derived plot.
- **Peak finding** (`scipy.signal.find_peaks`) that adds notes at the peaks.

*Decided in part* (2026-10-26, decision 0036): an analysis is in scope when
it is a standard figure of a field, a few lines of NumPy or SciPy in the
script, and a plot with a few settings; the model stores what is computed,
never the result. The Allan deviation is the first (F4.9). The three above
are judged by the same points when they come up.

*Smoothing and normalising done* (2026-11-28, decision 0083; no schema bump):
settings of a line, points or error bar plot in `figscribe/process.py`, called
by `plot_data`. *Learned:* normalising has to be its own step after the
baseline, not part of the unit conversion; a fit to smoothed data is listed,
since its uncertainties say nothing.
*Baseline and peaks done* (2026-11-28, decision 0083). F10 is built. *Open:*
try measured spectra; labels of close peaks can overlap. *Follow-ups, only if
asked:* the baseline's ranges dragged in the preview; peaks over dates; the
labels moved by hand; an asymmetric least squares baseline.

### F11 Units and a range per plot — M

Asked for by the user (2026-10-26): show times in min, h or days, counted
from the start, and draw a plot over part of its data only. Decided with
the user in decision 0041: the conversion acts on the data, it can start at
zero, and the range is given in x values.

1. **Model.** `Conversion(factor > 0, from_start: bool, unit: str | None)`;
   `x_conversion` and `y_conversion` (None by default) on line, points and
   error bars, `x_conversion` on a histogram (its values) and an Allan
   deviation (τ, factor only: `from_start` does nothing there and is greyed
   by a B8.4 rule). `x_range: tuple[float, float] | None` on the same five,
   ordered like `fit_range`, in shown values. Shown = (value − nanmin) ×
   factor; errors and bands × factor. Defaults leave every 0.1.0 file as it
   is, so no migration.
2. **One place for the arithmetic**, used by renderer and code generator,
   as `render/ticks.scaling` is for the prefix: the converted column, the
   kept rows of a plot (range, then left-out rows, then non-finite x), and
   how the script writes the factor (`/ 3600`, `* 1000`).
3. **Renderer.** Lines, points and error bars draw only the rows in range;
   left-out rows outside it are not drawn. A histogram counts the values in
   range, with the bins of a bin count spanning it (`np.histogram`'s
   `range`). An Allan deviation takes the samples whose time since the
   first lies in range, τ0 unchanged; its τ are then converted.
4. **Fits and residuals.** A fit and its residuals use the converted, kept
   rows; its `fit_range` must lie within `x_range` (else a problem in the
   list). A command for the conversion converts the plot's `x_range` and its
   fits' `fit_range` along and fits again in the same undo step, refused
   like leaving a point out when a fit then has too few points or fails;
   held values and bounds stay as typed.
5. **The axis follows**, in the same step: its unit text becomes the
   conversion's unit when it was the old one or empty; its fixed limits,
   ticks, step and the reference lines, ranges and notes on it are
   converted along when no other data plot is drawn against that axis.
6. **Code generator.** One line per converted column, named after column
   and unit (`t_h`, `t_scaled` without a unit, numbered on a clash), with a
   comment ("h since the start"); the range joins the plot's `kept` mask.
   Equivalence cases: error bars with both conversions, a band and a fit;
   a histogram with a range; an Allan deviation with a conversion and a
   range.
7. **Property panel.** In the plot's data section: "x in" with "as in the
   file", "min (÷ 60)", "h (÷ 3600)", "days (÷ 86 400)", "ms (× 1000)" and
   "another factor" (factor and unit fields); "Start at 0"; and "Use only x
   from … to …" (for a histogram "values", for an Allan deviation "times").
   Names, tooltips, a field-test object in `everything.py`.
8. **Problem list and edge data.** A range with no rows in it; a fit range
   outside the plot's range; an Allan range with a gap or too few samples;
   a conversion of a column that is all NaN. Cases in the edge matrix.
9. **Assistant.** `set_field` on the new fields goes through the same
   command as the panel, so the fits are run again; `tools/spec.py` names
   them.
10. **Docs.** CHANGELOG, README, the manual checklist in `docs/testing.md`.

**Done** (2026-10-27, decision 0041): `convert.py` holds the arithmetic,
`units.py` the commands `set_conversion` and `set_range`, which the panel
and the assistant's `set_field` both use; equivalence cases for error bars,
a histogram and an Allan deviation, a baseline image `converted`, edge cases
and a line in `everything.py` with a factor of its own and a range. Unlike
item 1, "Start at 0" is not offered for an Allan deviation rather than
greyed: no state would make it count, and a greying rule needs one.
*Learned:* the axis's unit can only follow when it is known what it showed
before, so a conversion without a unit counts the axis's own; the script
needs the range as a mask apart from `kept`, which also marks the rows drawn
apart.

*Follow-ups, only if asked:* the conversion in the plot dialog; dragging
the range in the preview; a row range; converted positions of a color
mesh; date axes (F5.5) for timestamps instead of hours since the start.
Since 2026-11-26 panels sharing an axis and the residuals follow a change of
units, and an SI prefix of the old unit is dropped. Open from the reviews of
that: `[decide]` a conversion without a unit leaves the old unit text and
prefix on the axis, which then name the wrong unit; an axis with a prefix and
no unit loses it when a factor-1 conversion first names one ("k", then "Hz").

### F12 Fewer points drawn: averaged or thinned — M

Asked for by the user (2026-10-29): show long measurements with fewer
points, averaged or thinned. This is not E1.3, which thins the preview alone
for speed; here the figure, the export and the script all show the reduced
data, and the data file stays untouched. An analysis by decision 0036, so it
gets a decision of its own before code (F10).

Decided with the user:
- **Four ways**, per plot: the **mean of every n rows**, the **median of
  every n rows**, **every n-th row**, and the **mean over x intervals** of a
  given width (for unevenly sampled data), the width in shown x, as
  `x_range` is.
- **Errors**: an averaged point gets the standard error as its error bar
  (std / √n, ddof = 1); error bars already there are propagated (√Σσ² / n).
- **Fits and residuals** use the reduced points, and the derived errors
  count as **absolute** (`absolute_sigma=True`): they are uncertainties
  estimated from the data, so the parameters' uncertainties follow from
  them and χ²ᵣ keeps its meaning.
- **Which plots**: error bar plots, with the derived errors drawn, line
  plots, for when the errors do not matter (a line is reduced the same way
  but draws no error), and points plots, reduced the same way as lines
  (answered 2026-11-01).
- **The median gets no error bar**, and the panel says so (1.2533 · std /
  √n is a poor estimate just where the median is chosen, with outliers).
- **A group of one row** has no scatter: it keeps its existing error, else
  it has none, and a fit gets neither NaN nor zero as its sigma.
- **An incomplete last group** (1003 rows, n = 10): a choice per plot,
  *keep it* (averaged over the rows it has, with a larger error) or *drop
  it*. Proposed default: keep it.
- **Left-out rows** (F2) still mean rows of the file and are taken out
  before the reduction. The groups stay where they are in the file (rows 1
  to 10, 11 to 20, …), so a group with a left-out row is averaged over one
  row fewer, with n − 1 in its error, and the groups after it do not shift.
  As an option per plot, a left-out row can instead be **replaced by the
  mean of the kept rows before and after it** (at the start or end of the
  data the one neighbour), so its group keeps n values. The mean is taken
  over all n values, but the error counts only the measured rows (n minus
  the replaced ones, in ddof = 1 and in √n), or the invented value would
  make the point look more certain than it is (answered 2026-11-01).
- **Clicking a reduced plot**: a drawn point is a group, not a row. On a
  reduced plot the preview's "Leave out row …" and the fit dialog's "Find
  outliers" are disabled, and say why (a B8.4 rule); left-out rows already
  there still count and are removed before the reduction as above, but are
  not drawn grey while the plot is reduced (answered 2026-11-01).

**Done** (2026-11-01; decision 0045; no schema bump, a file without
`reduction` is drawn as before): `Reduction` (`method` mean, median, every or
interval; `count`, `width`, `keep_last`, `replace_left_out`) on line, points
and error bar plots, calculated in `figscribe/reduce.py` and reached through
`plot_data` by the renderer, the fits, the residuals, the fit dialog and the
code generator, whose section "Fewer points" makes the same
`binned_statistic` calls (the equivalence tests hold them to it). The panel
has *Fewer points* under *Data* and a section for its settings; five rules in
`gui/effect.py` grey what does nothing, "Leave out row …" and "Find
outliers" are disabled on a reduced plot with the reason, and the assistant's
`set_field` takes `reduction`. A point without an error (a group of one row
and no error column) is not fitted, as the user chose; "Points fitted" says
so. An image baseline `reduced`. *Learned:* every user of `plot_data` indexed
its arrays by row of the file; `PlotData.rows_kept` is now the one place that
says which points a fit may use (all of them when reduced), or a left-out row
would have raised a false "row N is left out" for a group. Residuals now
leave out points without an error, as the fit does. *Follow-ups, only if
asked:* an error band from derived errors (a band still needs the plot's y
error column); a weighted mean; reduction for the Allan deviation and
histograms.

### F13 A linear formula for a plot's units — S to M

Asked for by the user (2026-11-03): "another factor" in a plot's units is a
multiplier only; dividing, adding and subtracting are wanted too, so a
formula field instead. Does it break the concept of decision 0041? Not while
the formula stays **linear** in x (`a·x + b`), and that is the limit:

- Errors are only scaled, never shifted, and a plot's axis, limits, ticks,
  marks, notes, ranges and fit ranges are remapped when the conversion
  changes (`units.py`); all of that is an affine map and stays one. A
  formula such as `log(x)` or `1/x` would need the derivative for the error
  bars, the inverse for the axis and the marks, a rule for a reversed order
  and for values at or below zero: a column formula, which the brief excludes
  and decision 0036 admits only as a standard figure of a field. 1/T for an
  Arrhenius plot would be a decision of its own, later.

Decided with the user (2026-11-03):
- **Order**: the start is subtracted first (`from_start`), the formula is
  applied to what is left, as the factor is today.
- **What is stored is the text**, e.g. `x / 7.5 - 273.15`, so that the
  script reads as typed (`/ 7.5` rather than `* 0.1333…`). Its factor and
  offset are found when the plot is drawn, with the fit language of
  `fit/expression.py` (x and numbers, no parameters), and the formula is
  refused in words unless it is linear in x, finite and not constant.
- **Model**: `Conversion` gets the formula beside `factor` (a file without it
  is drawn as before, so no schema bump); say in the decision whether the
  formula replaces the factor or stands beside it.
- **Where it acts**: errors scale by the absolute factor and are not
  shifted, everything that follows a conversion (axis, marks, ranges, fits)
  goes through the factor and the offset; a negative factor reverses the
  order of the values, which the range and the axis must cope with, or the
  formula is refused.
- **Script**: one line per converted column, with the formula as typed and a
  comment, in the same place as today's conversion; an equivalence case.
- **The whole chain** of rule 5, the panel (a "Formula" entry next to
  "another factor", with a tooltip and examples), the assistant's
  `set_field`, `everything.py`, the edge-data matrix and a decision.

**Done** (2026-11-03; decision 0047; no schema bump, a file without
`formula` is drawn as before): `Conversion.formula` beside `factor`, which is
ignored with a formula. The model refuses a formula unless it is `a·x + b`
with `a > 0`, found from the syntax tree (`fit.expression.affine`) so that
`x * x / x` or `abs(x)` are refused outright. The Allan deviation takes a
formula that scales τ but does not shift it (an offset could move τ to zero on
its log axis), so cycles of 2.88 s shown in hours are `x * 2.88 / 3600`.
`convert.py`
evaluates the text itself and keeps slope and offset (`linear`) for the
errors and for `units._mapping`, which now remaps through an offset as well;
the script writes the formula, in Python's spacing and number forms
(`x*1e3` becomes `t * 1000.0`), with `x` replaced by the column
(`T - 273.15`, `(t - np.nanmin(t)) / 7.5`), the errors as `dT / 7.5` when
the slope is one over a short decimal. The panel has "a formula" beside
"another factor", starting as what the plot does now. Tests: the analysis
(accepted and refused formulas), the arithmetic bit for bit against the
script, the axis, marks, ranges and fits following, three equivalence cases
(x and y with a band, a fit and a range; a histogram; two formulas on one
column), the panel, the assistant, the roundtrip and an old file; the
`everything.py` scatter plot has a formula on y so that the sweeps and the
undo stress reach it; a case in the edge-data matrix, a formula that takes
values below zero on a log axis. No image baseline: the drawing is that of
0041 (`converted`) and only the numbers change, held to the script bit for
bit. *Learned:* the problem list for values at or below zero on a log axis
read the raw column, so a formula with an offset lost points without a word;
it judges the values as shown now (also a factor with *Start at 0*, whose
smallest value becomes 0); a change to the formula alone on an Allan
deviation gets past the plot's own check, so the problem list says that a
shifting formula is not used (the user's point: not a blanket refusal, only
the offset); the second sweep failure was the texts it
types ("2" is a constant, refused), so `TYPED` gets a formula that rises;
and a formula conversion must never be taken for a unit of the list because
its slope is 1/60. *Follow-ups, only if asked:* 1/T and other non-linear
conversions (a decision of their own); a formula in the plot dialog; a
formula for a color mesh's positions.

### F14 Fit an Allan deviation — M

**Built (2026-11-05, decision 0064, proposed):** the error bars as weights, the
fit range in τ, a curve sampled in log τ, residuals, the script, and a
*Power law* model; named noise-type models are not built. What follows is the
plan it was built from.

Found by the user (2026-11-03), a gap rather than a regression: an Allan
deviation cannot be fitted. *Fit…* does not offer it, and `add_fit` says "a
allan plot cannot be fitted" (`FITTABLE` holds line, points and error bars).
Wanted: fit 1/√τ, the slope of white frequency noise, and the other noise
types that make up a stability plot (σ² = a/τ + b + c·τ …).

What is needed, in the way of decision 0045 (reduction):
- **One place for the points.** The points to fit are the points drawn: τ as
  the plot shows it (after its conversion or formula), σ_y, and the error
  bars σ/√(N − 2m) when they are on. They are computed in `figscribe/allan.py`
  and reached through `plot_data` as a `PlotData` (x = τ, y = σ, yerr), so that
  the renderer, `refit`, `residuals`, the fit dialog and the code generator
  all use the same ones. The script has them as variables already (the
  τ and σ it draws); the fit section names those.
- **Which plots**: `FITTABLE` gains the Allan deviation. Leaving rows out and
  finding outliers stay off for it (they would cut the series, F4.9), as for a
  reduced plot (a B8.4 rule with the reason); the fit range, in τ as shown,
  stays, since the longest τ rest on few samples and are rightly left out.
- **The curve** is sampled evenly in log τ when the axis is logarithmic, or the
  kinks of a model that is not a straight line there would show.
- **Expressions already work** for `a / sqrt(x)`, `sqrt(a**2 / x + b**2 + c**2
  * x)` and so on (the fit language has `sqrt`); the dialog's model list has
  none for this.
- `[decide]` **Weights**: the error bars as absolute sigma (they are an estimate,
  so χ²ᵣ means little, but the weights are about right: about the same
  relative error each), or a fit in log σ against log τ (every decade counts
  alike, the usual way to fit a power law), or unweighted. Proposed: the error
  bars, as for any plot, and the fit range to leave out the long τ.
- `[decide]` **Predefined models**: *power law* a·τ^b (also F1.6) and
  perhaps a few of the standard noise terms, so that nobody has to type them.
- The whole chain of rule 5: a fit of an Allan deviation in the script (an
  equivalence case, with a range and a conversion), residuals, the panel, the
  assistant's `fit` tool and the problem list.

### F15 Draw a function — M

Suggested by the user (2026-11-03), with F14: draw a function without data.
On an Allan plot a line of slope −1/2 is the usual guide for white noise; in
any figure it is a theory curve to compare with the data. A fit curve is
already such a curve, but it needs data and a fit.

Proposed (to be agreed before building):
- A new artist `FunctionPlot`: an expression in x with the fit language of
  `fit/expression.py` (so `1e-11 / sqrt(x)` or `a * exp(-x / tau)`), its own
  constants given as numbers (named, as the parameters of a fit are, or typed
  in the formula), a color, line width and style, a label for the legend.
- Drawn over the panel's range, or over a range of its own; evenly in log x on
  a logarithmic axis. The axis limits are not changed by it.
- The script defines `x` with `np.linspace` or `np.geomspace` and evaluates the
  same expression, as the fit curve does; an equivalence case and a baseline.
- Reached from *Insert > Add Reference* (beside reference lines and
  shaded ranges, F4.1) and the context menu of a panel.
- `[decide]` whether parameters are named values the panel edits (a slider
  would be nice, a field is enough), and whether the function can also be
  fitted to a plot (which is what *Fit…* does), or stays a drawing.

**Done** (2026-11-27, decision 0078): `FunctionPlot`, with the answers of the
user. *Learned:* `plot(..., scaley=False)` leaves the limits alone only until
the next plot; the line is added with `add_artist` instead. *Follow-ups, only
if asked:* a slider for a value; a function over a typed range that extends the
axes; arithmetic of numbers alone in a formula, such as 1/0 or 9**9**9, stops
or stalls the script (as in own fit formulas).

---

## Phase 3 — Speed and working faster

### E1 The preview with large data (verified) — M

*Measured* (render plus draw, one panel, 150 dpi): line 1e6 points 86 ms,
points 1e6 389 ms, **error bars 1e5 616 ms, 1e6 5.8 s**. The preview renders
synchronously in the GUI thread on every change (`gui/preview.py`, `refresh`),
so each click in the property panel waits that long. The brief asks for fluid
interaction up to about 1e6 points, with downsampling in the preview only.

*Do:*
1. **Coalesce redraws**: changes within ~50 ms render once. *Done for zoom
   and pan* (2026-10-24, decision 0017): steps reuse the drawn figure, are
   drawn once per event loop pass and rendered again 300 ms after the last;
   150 → 49 ms per step on the example, 2.6 → 1.0 s with 1e5 error bars.
   Changes from the property panel still render at once.
2. **Render off the GUI thread**: show the previous image until the new one is
   ready; drop outdated renders.
3. **Downsample in the preview only**: per pixel column keep min and max for
   lines (looks identical), thin out points and error bars beyond what the
   pixels can show; export and script always use all data. Mark the preview
   while it is downsampled. Record the decision: it relaxes "the preview is the
   export" for large data only.
4. **A performance test** with budgets (marker `perf`, run in CI on Linux):
   1e6-point line and 1e5-point error bars stay under a stated time.

### E2 Never lose work — S

**Done** (decision 0054): the project is written to a temporary file and
replaced atomically, the version before stays as `<name>.figscribe.bak`, and a
read-only file is still refused. **Autosave and recovery: done** (decision 0063): a recovery file
every minute while there are unsaved changes, offered on the next open after a
crash.

### E3 Start from your own figure — S

*Save as template*: a figure's size, fonts, ticks, colors and layout without
the data, offered on the start page next to the built-in layouts. Applying a
template to an existing figure is one undo step.

**A default file of one's own** (the user, 2026-11-04): a `figscribe` JSON in
the user's settings folder, in which one's own settings are kept and which new
figures and projects start from, instead of the program's. Fits here: it is a
template that is used without choosing. Proposed: *File > Save Look as
Default* writes the shown figure's settings (size, fonts, ticks, frame, grid
and unit format, the panel's grid and legend look; no data, no plots) to
`defaults.figscribe` in the settings folder; the start page, *New* and *Add
Figure* take it; *Reset to the program's defaults* removes it. `[decide]`
which settings count (the figure only, or a panel's grid and axis look too),
and whether a project with another look is left alone when it is opened (it
is: the file has what it has). The program's own defaults stay as decision
0048 has them.

### E4 Fewer steps for the common path — S each

- The import dialog's proposed plot can be accepted with Enter, and *Fit…*
  is offered right after for error bar data.
- After *Add fit*, offer *Show result in figure* and *Add residuals*.
- Remember per file type the last import options and column choice.
- **Export remembers its format and folder** (done): *Export Figure…* and
  *Export All Figures…* open in the last folder used (the project's, when it
  has gone or there is none yet) with the last format chosen, kept in
  `QSettings` between runs; the file name is the figure's, as the script
  export suggests it, and a name typed without a suffix gets the one of the
  chosen format. A suffix typed decides the format that is remembered.
- **A source's file changed after all.** The same lab user "wanted to change
  the name of the .csv in the template and did not manage".
  **Done** (2026-11-27, decision 0075; the user chose "another file for the
  same figure"): *Use another file…*, fits run again, left-out rows taken back
  in. Confirmed 2026-11-27: they had made a figure and wanted it for other
  data; so columns under other names are now asked for in a dialog.
  *Follow-ups, only if asked:* choosing the reading options in the same step.
- ~~**Bug: fits after a new version of a file**~~ **fixed** (2026-11-27,
  decision 0076; in 0.3.0 too). It was wider than found first: any change of
  what a fit is run on left the old result unless its command fitted again.
  Now one rule where changes are applied. What the reviews left is B10.
- Keyboard shortcuts for every menu action and for switching panels.
- **The plot dialog** (asked for by the user, 2026-10-26: "looks unloved").
  **Done**: in the import dialog's look. The kinds are tiles with icons,
  and a kind without data is disabled and says what it needs. The columns
  read as a sentence ("Plot U against t ± dU"), by name when there is one
  file. Only the fields of the chosen kind are shown. A column named as the
  error of y is taken, and starts error bars. A preview draws the plot with
  the data through the renderer. "to Panel A ▾" says where it goes, with "A
  new panel to the right" in the same undo step. An empty panel gets its
  axes named after the columns, as after the import. Enter adds the plot.
  *Learned:* a focused QPushButton in a dialog becomes the default button
  unless `autoDefault` is off, so Enter on a tile chose the tile; and a
  button box built from Cancel alone plus a custom Accept button made
  Cancel the default. *Follow-up:* the import dialog's "Choose columns
  myself…" opens this dialog after the import, a second step; it could be
  part of the import dialog instead.

### E5 Versions that are tested, and a lighter CI — S

Asked for by the user (2026-10-29): the checks take long for small changes,
and `pyproject.toml`'s floors had never been installed.

**Done** (2026-10-29, decision 0044): floors `matplotlib>=3.10`,
`numpy>=2.0`, `scipy>=1.13`, `PySide6>=6.7`; a CI job `minimum-versions`
(lowest allowed versions, the fast tests without the image baselines, not a
required check); pip cache; older runs of a pull request cancelled; a
pull request that only changes `plan/`, `docs/` or Markdown skips the
install and the tests (the required jobs still report).

**Found on the way** (2026-10-30): the GUI tests failed on PySide6 6.7 to
6.11 and passed on 6.12. Not the tests alone: before 6.12 the Python wrapper
of a menu goes invalid once the wrapper of the action that holds it is gone,
and running an entry of a submenu from the command palette (Ctrl+K) raised
"Internal C++ object already deleted". Fixed in `gui/palette.menu_entries`
(it keeps every menu and action it visits) and in the tests that took a
submenu from a temporary action; `minimum-versions` now runs the GUI tests
too, and they pass on 6.7.0 (also the slow ones) and 6.11.0. *Open:* NumPy
1.26 could be supported again by reading decimal-comma files without
`converters` bytes; not wanted for now.

---

## Phase 4 — M7: polish and release

### R1 Style templates for journals — M

Bundled `.mplstyle` files plus the figure settings that go with them (width,
fonts, tick direction, unit format, line widths): single and double column for
APS/AIP, Nature, Elsevier, ACS, IEEE, an A4 thesis page, and a 16:9 slide.
Include font choice: sans, serif, and math in Computer Modern or STIX
(`mathtext.fontset`), so figures match a LaTeX document; `[decide]` whether
to support full `text.usetex` (needs a LaTeX installation, breaks
"runs anywhere"). Colorblind-safe palettes (Okabe–Ito, Tol) as color cycles.
Applying a template is one undo step and shows what it changed.

### R2 Snapping and alignment guides — M

While dragging legends, notes and insets: snap to panel edges, centres and to
other objects, with guide lines; Alt disables snapping.

### R3 Export for every journal — S

TIFF (often required, with LZW compression) and EPS in addition to PDF, SVG
and PNG; transparent background option; a dpi override at export time
instead of a model field (see U2). *Export all figures* is done (F8).
**TIFF, EPS and the transparent background are built** (decision 0065);
the dpi override waits for the answer on U2.

### R4 Release 0.1.0 — M

1. Merge `develop` into `main`, tag `v0.1.0`, publish to PyPI through the
   existing Trusted Publishing workflow (check it still builds with the new
   extras).
2. Installers: `[decide]` PyInstaller or Briefcase; one for each platform,
   built in CI; on macOS signing and notarisation need an Apple developer
   account — ask.
3. README: status "alpha", installation from PyPI, screenshots.
4. A small gallery in `examples/`: fit with residuals, 2-D map with color
   bar, histogram, multi-panel, series of spectra; each with its generated
   script, each in the codegen equivalence test.

*Pulled forward* (2026-10-26, asked for by the user): 0.1.0 goes out as an
alpha from the state of `develop`, before phases 1 to 3 are finished, so
that others can install it with `pipx install figscribe`. Items 1 and 3 are
done for it, without screenshots; 2 and 4 stay open for a later release.
The version is 0.1.0, the classifier "Alpha", the release notes are in
`CHANGELOG.md`, which each later release extends. A wheel built from this
state installs into a fresh environment, and `figscribe script` writes a
script from the bundled example that runs there. From now on, project files
of a release must open in later ones (rule 9 above).
**Released** the same day: PR #78 brought `develop` into `main`, the GitHub
release `v0.1.0` ran `release.yml`, and `pip install "figscribe[chat]"` from
PyPI into a fresh environment starts the window and writes a working script
from the example.

**0.2.0 released** (2026-10-29, PR #93 and #94): several figures, units and a
range per plot, the Allan deviation, error bands, a search and a command
palette for settings, editing where it is drawn, and the everyday actions.
Still open from R4: item 2 (installers) and the screenshots of item 3.

**0.3.0 released** (2026-11-05, PR #133, #136; the release made the installers
of R4.2, decision 0066): installers for macOS (Apple silicon), Windows and Linux
with the licenses of what is in them, the settings of every kind of object
arranged by what they are for (0060–0062), recovery after a crash (0063), a fit on
an Allan deviation (0064), TIFF and EPS export and a transparent background
(0065), and the Insert menu and toolbar with pictures. Open from R4.2 (0066):
Intel Macs, ARM Linux, `.deb` and Flatpak, signing and notarising (needs an Apple
developer account), and the manual checklist (B7.5), which this release went out
without. The double click on a `.figscribe` file on macOS did not open the file
(found by the user after the release); fixed after 0.3.0.

**R4.4 done** (decision 0053): `examples/` holds twelve projects of synthetic,
fixed-seed data, made by `examples/make.py`, each with a thumbnail, listed in
`examples/index.json` and offered as tiles on the start page, which copies the
chosen one into a folder. Every one is in the equivalence test. The series of
spectra waits for the waterfall of F4.6.

### R5 The assistant: measure models (carried over from the brief) — M

Run `figscribe bench` against local models (7–8 B to 20–30 B, `--repeat 3`,
`--no-vision` where needed) and against ChatGPT and Claude Haiku 5.5, Sonnet 5.5,
Opus 5.5 as the reference; keep the `--json` files; improve tool descriptions
where local models fail; write down in the README which model size is good
enough for which request, and pick the default. New features from phases 1–3
get bench cases.

### R6 An application icon — S

One drawing as SVG, from which every size is made: the window and Dock icon
at run time, and `.icns` (macOS) and `.ico` (Windows) for the installers of
R4.2. It should take up the accent color and the start page's mark, and stay
legible at 16 px.

**Done** (2026-10-25, decision 0030): `gui/icons/figscribe.svg` and
`figscribe-small.svg` (up to 48 px); `theme.apply` sets the window icon;
`packaging/make_icons.py` writes `packaging/icons/figscribe.icns`, `.ico` and
a 1024 px PNG, which R4.2 can use as they are.

### R7 The assistant without paying per request — S

Asked for by the user (2026-10-26): can a subscription (Claude Pro/Max,
ChatGPT Plus) or a free model be used? A subscription cannot sign in to the
API from another application, but it can drive figscribe through MCP.
Offer Google Gemini, whose API has a free tier, as a server by name, and say
in the README which ways cost nothing or use a subscription.

**Done** (2026-10-26, decision 0032): "Google Gemini" in the assistant's
servers, with its key from `GEMINI_API_KEY` (an OpenAI key is no longer sent
to it); Gemini 3's thought signatures go back with its tool calls; a rate
limit says how long to wait; README "Without paying per request". Decision
0030 was taken twice by parallel branches; the later one, points left out,
is now 0031.

Learned against the real API (2026-10-26): the free tier allows 5 requests
a minute and 20 a day per model (one change takes two to four);
`gemini-2.5-flash` is "no longer available to new users";
`gemini-3.8-flash` and `gemini-flash-latest` did not answer within a minute;
`gemini-3.5-flash` worked and passed the one bench case run before the daily
limit was reached.

Follow-up: **wait out a rate limit** in the chat when the server says how
long (up to a minute), with the countdown shown, instead of stopping the
request halfway. `figscribe bench` could then run on a free tier too.

### R8 Hear of a new version — S

Asked for by the user (2026-11-25): an updater inside figscribe. Three stages:
a notice, downloading the installer, replacing the program by itself.

**Stage 1 done** (2026-11-25, decision 0069): *Help > Check for Updates…* and
`figscribe check-update`, only on request; the installers' smoke test asks once
from the frozen program, since its certificates are the risk. A version without
this cannot hear of a later one, so it matters that 0.4 has it. *Follow-ups,
only if asked:* a check at start that is off until switched on; downloading the
installer and opening it (stage 2); replacing the program (stage 3), which
needs signed releases first.

---

### R9 Release 0.4 — S

Waits for the user's word (2026-11-27). It carries everything under
"Unreleased" in the changelog.

1. Add what is new to the manual checklist (`docs/testing.md`): a broken axis,
   number format and decimal comma, minor grid lines, a curve beyond the data,
   *Use another file…* with other column names, a changed file with a fit,
   *Check for Updates…*, a sheet from a real Excel and LibreOffice, an HDF5
   file from a real instrument. Then go
   through the checklist (B7.5), on macOS at least. *Done* (2026-11-29): the
   steps are in the checklist; the AppImage's system libraries are named and
   GNU readline, under the GPL, is left out (0084, proposed). *Open:* the pass
   itself; the AppImage of 0.3.0 still carries readline; the AppImage project's
   runtime in front of the AppImage is not named.
2. Version 0.4.0; date the changelog's section, and say first that a project
   saved with 0.3.0 after a change of a fit's data may hold an old curve:
   *Fit again with the current data*. *Done* (2026-11-29) but for the date,
   which is added to the `## 0.4.0` heading on the day of the release.
3. `develop` into `main`, tag `v0.4.0`, the GitHub release (PyPI and the
   installers); install one and open an example.
4. Tell the lab user: their requests of 2026-11-04 are in it.

---

## Phase 5 — Later, optional

- Live data: watch a file and redraw when it grows (from the brief).
- Origin `.opj` import via liborigin (from the brief).
- `[decide]` A German user interface (Qt translations); number formats
  follow the figure setting from F5 regardless.
- Global fits sharing parameters across several data sets.

---

## Open decisions for the user

Collected from the tasks above, so they can be answered in one go. Record each
answer in `docs/decisions.md` when the task is started.

| Task | Question |
|---|---|
| U6 | Gaps between panels in mm: new model fields in mm (schema bump), converted by the renderer and the code generator? |
| F1.8 | Fit with x errors via `scipy.odr`, or document that x errors are ignored? |
| F5.5 | answered 2026-11-28: date and time axes, ISO, spreadsheets, NumPy and HDF5 (0082) |
| F5.6 | answered 2026-11-26: x and y, several breaks; the rest decided and built (0072) |
| F5.10 | answered 2026-11-26: half as thick when both are shown (0073) |
| F11 | A conversion without a unit: empty the axis's unit text, or keep it? |
| B10.3 | A panel with two datasets or none keeps its breaks and range across units: store the unit typed numbers are in, or leave it? |
| F15 | answered 2026-11-27: named values and numbers; not fitted; no limits moved (0078) |
| F1.9 | answered 2026-11-26: a typed range, and "to the axis limits" where they are typed; dashed beyond the data (0074) |
| E4 | answered 2026-11-26: another file for the same figure (0075) |
| F5.7 | Axis side: left/right/both enough? An independent x axis on top as well as the converting one? Refuse a second y axis while the y axis is on the right, or move it back? |
| F7.1 | answered 2026-11-28: `h5py` built in, not an extra (0081) |
| F7.3 | answered 2026-11-27: Excel and Calc with `python-calamine` (0079) |
| F10 | answered 2026-11-28: all four, as proposed (0083) |
| R1 | Support `text.usetex` in addition to mathtext with Computer Modern? |
| R4.2 | answered 2026-11-05: PyInstaller, no signing for now, dmg (arm64) + Windows installer + AppImage (0066) |
| Phase 5 | German user interface? |
