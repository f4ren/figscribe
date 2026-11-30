# Architecture decisions

Short records of decisions that are not obvious from the code: context, the
decision, and the alternatives that were weighed.

---

## 0001 — Pydantic v2 for the plot model

**Date:** 2026-10-12
**Status:** accepted

### Context

The plot model is the single source of truth: the renderer, the code generator
and the project file all read it, and the GUI mutates it exclusively through
commands. Three requirements from the project brief drive the choice of how to
express it:

- `Artist` is a union type (line, scatter, errorbar, histogram, image, mesh,
  fit, annotation) that must deserialize back to the correct concrete class.
- Model to JSON to model must be lossless and compare equal (test 1).
- The project file carries a schema version so that older files can be migrated.

Two non-arguments were ruled out first. **Performance is irrelevant**: the model
holds column references, not measurements, so it amounts to a few hundred small
objects regardless of how many data points a figure draws. **Dependency weight
is nearly irrelevant**: the application already ships PySide6, Matplotlib, SciPy
and h5py.

What remains is how much serialization code we write and maintain ourselves.

### Decision

Use **pydantic v2** for all model classes, with a shared `StrictModel` base:

```python
model_config = ConfigDict(
    strict=True,              # no silent coercion, e.g. "300" -> 300.0
    extra="forbid",           # unknown keys in a project file fail loudly
    validate_assignment=True, # commands that set fields are validated
    validate_default=True,
)
```

Unions are expressed as discriminated unions on a `kind` literal, which makes
deserialization a declaration rather than a hand-written registry:

```python
Artist = Annotated[LinePlot | ScatterPlot | ErrorbarPlot | ...,
                   Field(discriminator="kind")]
```

Two constraints come with this decision:

1. **The model stays dumb.** Validators check values; they do not compute
   anything and do not call into other subsystems. The renderer and the code
   generator read plain attributes and must not know that pydantic is involved,
   so that replacing it later stays possible.
2. **Load only via `model_validate_json()`**, never `json.loads()` followed by
   `model_validate()`. In strict mode a JSON array arrives as a `list` and is
   rejected by a `tuple` field, so the dict path breaks roundtripping. Reading
   the raw JSON to peek at `schema_version` before migration is fine.

### Consequences

- The roundtrip test is one line per example project.
- Field constraints (`alpha` in [0, 1], `dpi > 0`, figure size in mm positive)
  live on the field and can drive the widget ranges of the generic property
  panel, instead of being defined a second time in the GUI.
- `model_json_schema()` yields a machine-readable specification of the project
  file format, useful for documenting migrations.
- `extra="forbid"` means a file written by a newer figscribe fails with a clear
  error instead of silently losing fields.
- One new runtime dependency: `pydantic>=2.9`.

### Follow-on decisions made during review

**Cross-object checks live outside the model.** Pydantic validates one object at
a time, so it cannot know whether a `ColumnRef` names a source that exists or
whether an `Axes` fits in its grid. `validate_references(project)` returns a
list of issues instead of raising, so the GUI can show all of them at once and
a project file with a dangling reference can still be opened and repaired.
Deliberately not pydantic validators: that would break "the model stays dumb".
A conflict between two fields of one source, such as a CSV decimal separator
that equals the delimiter, is reported there as well, so the file still loads.

**A residual panel is an artist, not a flag.** The brief sketched
`FitCurve.show_residuals`, but a panel is an `Axes` in the grid. A flag would
make the renderer invent an axes, and the code generator would have to reproduce
that invention — the model would no longer be the single source of truth. There
is a `ResidualPlot` artist referring to a `FitCurve` by id instead, placed in an
explicit `Axes`. Turning residuals on is then a command that adds both, and
undo removes them again.

**Commands replace lists, they do not mutate them.** `validate_assignment` only
fires on assignment: `axes.artists.append(x)` bypasses validation entirely, and a
bad value surfaces only when the file is next loaded. Commands therefore assign a
new list (`axes.artists = [*axes.artists, x]`), which also gives undo the old
list to restore.

**Non-finite floats are written as `Infinity` and `NaN`.** Pydantic's default
writes them as `null`, which the strict loader then rejects, so a saved project
could not be reopened. They are realistic, not exotic: `curve_fit` reports `inf`
uncertainties when the covariance cannot be estimated. The cost is that project
files are not strict RFC 8259 JSON when they contain such values; Python's
`json` module and pydantic both read them. Only fit results may hold them
(`AnyFloat`, since 2026-10-24); every other float refuses them
(`allow_inf_nan=False`), so an infinite width or range cannot get in.

### Alternatives considered

**Stdlib dataclasses.** Zero dependencies, no coercion, and the file format
would be fully visible in our own code — a real argument for a format meant to
be readable in ten years. Rejected because the union dispatch, the recursive
`to_dict`/`from_dict` layer and validation all have to be written by hand. That
layer grows to roughly the size of the model itself and is exactly where a newly
added artist type gets silently forgotten. For a project whose testability rests
on exact roundtrips, that is the wrong place to carry maintenance load.

**attrs + cattrs.** Technically the cleanest option: the model stays plain and
serialization is separated from structure, with discriminated unions supported.
Rejected because it costs two dependencies instead of one, has a smaller
community, and provides no JSON Schema generator — and the separation it buys is
not worth more to us than tooling support.

---

## 0002 — Renderer conventions

**Date:** 2026-10-12
**Status:** accepted

### Context

The renderer serves both the GUI preview and the export, and the code generator
must later reproduce its output exactly. A few choices are not dictated by the
model and have to be the same in both places.

### Decision

- **Data arrives through a `DataProvider`**, a callable from `ColumnRef` to a
  NumPy array. The renderer does not open files; `io/` will supply the provider.
  This keeps the renderer testable with in-memory arrays.
- **No pyplot.** The renderer builds a `matplotlib.figure.Figure` directly, so
  it holds no global state and needs no GUI backend.
- **Every Matplotlib artist carries its model id as `gid`**, so the GUI can map a
  click back to the model. For an errorbar, every part carries it.
- **Axis labels join the unit per `Figure.unit_format`**, default `"U (V)"`; the
  alternatives are `"U / V"` (ISO 80000) and `"U [V]"`. Per figure because
  journals disagree, and a style template will set it. The unit stays plain
  text so it renders upright next to an italic symbol; a compound unit after a
  slash is parenthesised (`v / (m/s)`). `axis_label()` is shared with the code
  generator, which writes the resulting string into the script.
- **Sharing follows `plt.subplots`**: `"col"` joins axes that start in the same
  column, `"row"` those starting in the same row. An axes hides its shared tick
  labels only when a partner below (x) or to its left (y) has exactly the same
  columns (x) or rows (y) and shows them instead; unlike `plt.subplots`, a grid
  with gaps or spans keeps its labels. The code generator writes the resulting
  `tick_params(labelbottom=False)` per axes instead of relying on
  `plt.subplots(sharex=...)`.
- **Exports are byte-stable**: no timestamps in PDF/SVG/PNG metadata, a fixed
  SVG hash salt. Never `bbox_inches="tight"`, which would change the size.

### Consequences

- PDF and SVG have the exact size in mm. PNG is truncated to whole pixels by
  Matplotlib: 85 mm at 300 dpi is 1003 px, not 1003.94. Accepted; the error is
  under one pixel.
- `unit_format` was added to the model with a default, so it needed no schema
  version bump: no project file of version 1 predates it in the wild.
- New runtime dependencies: `matplotlib>=3.8` and `numpy>=1.26`, both named in
  the brief's stack. Pillow, used by the export tests, comes with Matplotlib.

---

## 0003 — Commands and undo/redo

**Date:** 2026-10-16
**Status:** accepted

### Context

The GUI changes the model only through commands, and every change must be
exactly reversible (test 4). Three things make that harder than a list of
closures: undo restores removed objects, so a command recorded earlier may meet
a different Python object with the same id; pydantic validates only on
assignment; and some user actions consist of several changes that must undo as
one.

### Decision

- **Commands address objects by id and a field path**, never by reference. The
  project itself is `None`. `SetField(axes_id, ("x", "label"), "t")`.
- **Four primitives** do all the work: `SetField`, `InsertItem`, `RemoveItem`,
  `MoveItem`. The lists of identified objects (`sources`, `figures`, `axes`,
  `artists`) change only through the last three, which keep ids unique;
  `SetField` refuses them, and `id` itself cannot be set.
- **Assign, never mutate**, as already decided for the model: every primitive
  assigns a new value or a new list, so `validate_assignment` checks it and a
  refused value leaves the model untouched. Values and items are deep-copied on
  the way in, so the model never shares an object with its caller.
- **`Macro` is all or nothing**: if a step fails, the steps already applied are
  reverted before the error propagates. A failed command is not recorded.
- **The history refuses a command that puts a panel outside its grid**
  (since 2026-10-25): `History.push` compares the panels beyond their grid
  before and after the whole command and reverts it if one was added, so a
  macro may grow the grid before moving a panel there, and a panel already
  outside in a project file blocks nothing else. Matplotlib cannot draw such a
  figure at all. Ratios that do not match the grid are only reported: changing
  the number of rows with ratios set has no order of single edits without a
  mismatch in between.
- **One exception type**, `CommandError`, also for pydantic's validation
  errors, so the GUI has one thing to catch and show.
- **User-level actions are functions building a `Macro`**, e.g.
  `remove_artist()`. Removing a data artist removes its fits and their
  residuals in the same undo step. An axes left empty stays, and removing an
  axes leaves the grid as it is: changing the layout as a side effect would be
  hard to predict.
- **`History` is plain Python, not `QUndoStack`**, so it is testable without Qt
  and usable by a later non-GUI front end. It tracks the saved state for an
  "unsaved changes" marker.
- **No merging of consecutive commands.** A drag moves the Matplotlib artist
  only temporarily and pushes one `SetField` on release.

### Alternatives considered

**Snapshots** (store `dumps(project)` before every change, undo restores it).
Trivially correct, but memory grows with the project times the history depth,
undo texts need a separate mechanism, and restoring replaces every object, so a
GUI selection held by reference would go stale on every undo.

**`QUndoStack`.** Would give menu integration for free, but ties the model layer
to Qt and makes command tests need a QApplication.

---

## 0004 — Fit models as expressions

**Date:** 2026-10-18
**Status:** accepted

### Context

Fits come in two kinds: predefined models (linear, polynomial, Gaussian,
Lorentzian, exponential) and a user's own expression. Both have to be evaluated
for the fit and the drawn curve, shown in the GUI, and written into the
generated script as readable code without figscribe helpers. A user expression
is untrusted text that ends up being executed.

### Decision

- **Every model is an expression** in one small language, the predefined ones
  included: `gaussian` is `a * exp(-(x - mu)**2 / (2 * sigma**2)) + c`. One
  evaluator serves both kinds, and `numpy_source()` turns any model into the
  NumPy expression the code generator writes into a plain `def`.
- **The language is an allow-list over `ast`**, never `eval`: the operators
  `+ - * / **`, numbers, `x`, the declared parameters, `pi`, and the NumPy
  functions `exp log log10 sqrt sin cos tan arcsin arccos arctan sinh cosh tanh
  abs`, each with exactly one argument. Anything else is refused with its
  position in the text. Numbers are floats, so `9**9**9` overflows to `inf`
  instead of computing a huge integer. Every declared parameter must appear:
  an absent one has no defined uncertainty.
- **Peaks and the exponential carry a constant background `c`**, as real
  measurements almost always do. The Gaussian's width is `sigma`, the
  Lorentzian's `gamma` is its half width at half maximum, and the exponential
  `a * exp(-x / tau) + c` decays for `tau > 0` and grows for `tau < 0`.
- **Start values are stored with the result.** `refit()` guesses them from the
  data for predefined models (1.0 for expressions), lets stored values for the
  model's parameters win, and writes the values actually used into
  `FitCurve.initial_values`. The generated script can then call `curve_fit`
  with the same input and reach the same result, without a guessing routine.
- **Statistics follow `curve_fit`.** With y errors, they weight the points as
  absolute 1-sigma (`absolute_sigma=True`) and the reduced chi-square is
  reported; without, the uncertainties are scaled by the residual scatter and
  there is no chi-square. x errors are ignored: `curve_fit` cannot use them
  (orthogonal distance regression would be a later addition). Non-finite points
  are dropped.
- **Failure is data, misuse is an error.** A fit that does not converge is
  stored with `converged=False` and the start values, and an inestimable
  covariance gives `inf` uncertainties, so the GUI can show both. Too few
  points, non-positive errors, a model not finite at the start values or
  start values that do not match the model raise `FitError`.
- New runtime dependency: `scipy>=1.11`, named in the brief's stack.

### Alternatives considered

**Python functions for the predefined models.** Natural to write, but the code
generator would need a second, textual copy of each, and the two could drift.

**A math parser library** (e.g. `sympy.sympify`). Far more than needed, and
`sympify` itself uses `eval`, which is the risk this decision avoids.

---

## 0005 — GUI structure and the preview

**Date:** 2026-10-18
**Status:** accepted

### Context

The brief requires that the GUI changes the model only through commands and
that the preview is exactly what gets exported. Matplotlib's Qt canvas
(`FigureCanvasQTAgg`) resizes the figure to its widget on every resize, which
changes the figure size and with it the layout: the preview would no longer be
the export.

### Decision

- **A `Document` is the GUI's only path to the model.** It holds the project,
  its file, the `History`, the data provider and the selection. Views push
  commands to it and redraw on its `changed` signal; none of them mutates the
  model. The data provider is rebuilt when the project's sources change.
- **The preview is an image rendered by Agg, not a Qt canvas.** The figure
  keeps its size in millimetres; only the resolution is chosen so that it fits
  the widget, and Agg draws it inside the figure's style context exactly as
  `export` writes a PNG. A test checks that at the export's resolution the
  preview image equals the exported PNG pixel for pixel.
- **Clicks are hit-tested by Matplotlib** (`Artist.contains`) on the rendered
  figure and mapped to the model through the `gid` the renderer sets. Artists
  win over their axes; nothing in the renderer had to change.
- **Errors while drawing are shown in the preview**, never raised: a missing or
  changed data file must not take the window down.
- **Every error the GUI shows goes through `gui/errors.explain`** (since
  2026-10-24): figscribe's own errors are written for the user and pass
  unchanged, a file error gives its reason and path, a damaged project file
  where it is damaged; anything else is called a bug, with its type and
  message for a report. Problems figscribe can foresee are caught before
  Matplotlib sees them, such as columns of unequal length, which the renderer
  refuses with both names and lengths and `validate_references` reports when
  given the data.
- **PySide6 is a regular dependency**, not an extra: figscribe is a desktop
  application, and `pip install figscribe` gives the `figscribe` command.
- **GUI tests run offscreen** with pytest-qt. Keyboard shortcuts are checked by
  their bindings, not by key presses: the offscreen platform does not reliably
  activate windows, and shortcuts only fire in an active one.

### Alternatives considered

**`FigureCanvasQTAgg` with a fixed widget size.** Rounding the figure to whole
pixels at every zoom level still changes its size in inches slightly, and the
canvas also rescales for the screen's pixel ratio on its own. Fighting the
canvas costs more code than drawing an image.

---

## 0006 — The property panel is generated from the model

**Date:** 2026-10-18
**Status:** accepted

### Context

The brief asks for a property panel "generated generically from the model
fields, with specialized editors where it makes sense". Hand-written forms per
class would have to be kept in step with every field added to the model.

### Decision

- **Editors come from the field annotations** at run time: `bool` is a check
  box, a `Literal` a choice, `int` and `float` a line of text parsed on
  `editingFinished`, `X | None` the same editor where empty text means None,
  pairs and lists of numbers comma-separated text, a nested model a group box,
  a `ColumnRef` a choice of the sources' columns, and the fields `color` and
  `edgecolor` text plus a color picker. Text, not spin boxes, for numbers:
  scientific values such as `1e-9` and exact decimals edit without rounding.
- **Numbers are read as people type them** (`gui/numbers.py`, since
  2026-10-24, also in the axis form and the fit dialog): a comma is a decimal
  mark, the minus sign − from text copied out of a PDF is a minus, and spaces
  group thousands, but only before three digits, so that "0.5 1" is refused
  instead of read as 0.51. A comma never groups thousands: "1,500" would mean
  1.5 or 1500 depending on the reader. Lists are separated by ";" when one is
  typed, so their numbers can have decimal commas, else by ",". Infinite
  values are refused; no field the GUI edits means them. Messages quote what
  was typed.
- **The panel speaks the plot's terms, the model keeps Matplotlib's**
  (since 2026-10-24, roadmap U2). `SHOWN` lists fields shown in other numbers
  than stored: rows, columns and header lines count from 1 on screen; a
  scatter plot's marker area (pt², as `scatter` takes it) is shown as its
  size in pt like a line's, so the model and the script need no change.
  Numbers that belong together get a field each (`FieldsEditor`: an image's
  extent as left, right, bottom, top; one ratio per grid column or row). The
  style sheet is chosen from Matplotlib's styles or an `.mplstyle` file;
  colors offer the figure's whole color cycle under its style sheet, the
  colors set lately, and *Same as…* another plot's drawn color. The
  resolution sits in an *Export* section, since only PNG uses it.
- **Each edit is one `SetField`.** Constraints live on the model only; a
  refused value shows pydantic's message above the form and the editor shows
  the model's value again. An unchanged value pushes nothing. The exception
  are style strings (colors, markers, line styles, color maps, legend
  locations, since 2026-10-24; style sheets, since 2026-10-25, where a name
  must be one Matplotlib has and a file must end in `.mplstyle`): the model keeps them as text because
  Matplotlib accepts many forms, and the commands ask Matplotlib whether it
  can draw them (`model/styles.py`), so the property panel, the dialogs and
  the assistant all refuse "blu" with the same plain message. A model
  validator would have made a project file with such a value impossible to
  open and repair, and the model would depend on Matplotlib; a file's own bad
  values are reported by `validate_references` instead.
- **Some fields are deliberately left out**: ids, kinds, item lists (edited in
  the outline), `y_right` (not rendered yet), and fit models, start values,
  results and histogram bins, which get dedicated editors with their features.
  `path`, `sha256` and a fit's `target` are shown read-only. Each of these
  lists says why per field (`SKIPPED`, `READ_ONLY`, `SHOWN_WHEN_SET`), and
  `EDITED_ELSEWHERE` names the classes edited in a place of their own (the
  axis form, the fit dialog, the column choices).
- **No field is forgotten** (since 2026-10-24, `tests/test_field_coverage.py`):
  every field of every model class has a plain name, a docstring the
  assistant reads in the JSON schema (`use_attribute_docstrings`; a constant
  such as a plot's kind is explained by its value), and either an editor
  with a tooltip and, if it can be empty, a text for empty, or one of the
  reasons above. A new field fails the test until it is wired up everywhere.
  Tooltips are looked up by `"Class.field"` before the field name, because a
  name can mean different things (a plot's `label` is its legend entry, a
  color bar's the text beside it), and nested fields get them too.
- **Editors are bound to their object.** An editor torn down by a selection
  change can still report its last input; it is ignored instead of being
  applied to the newly selected object. Undo and redo refresh the values in
  place, so editing does not lose focus.

---

## 0007 — Importing data in the GUI

**Date:** 2026-10-18
**Status:** accepted

### Decision

- **The import dialog proposes how to read a file** and previews the result
  live: the delimiter is the candidate found in the most lines (tab, then
  semicolon, then comma on a tie), a decimal comma is assumed next to a
  semicolon or tab when digits are split by commas, the header is the first
  line after the comment block, and lines between it and the first line of
  numbers (typically units) are skipped. `csv.Sniffer` was tried and dropped:
  it gives up as soon as the header and the data differ in width. A header
  wider than the data, or options that do not parse, disable OK.
- **Files of an unsaved project are stored with their absolute path.** A
  relative path needs the project's directory, which does not exist before
  the first save. Once saved, newly imported files below the project's
  directory are stored relative to it.
- **A data file that changed or moved is fixed from a bar above the preview**
  (added 2026-10-24), one row per file: *Use the new version* hashes it again
  and reads its columns and rows the way it is read now; *Locate file…* does
  the same from where a missing file went, stored relative to the project
  when below it; *Show what changed* compares rows and columns. Each is one
  undo step. A version that does not parse is refused before anything
  changes. The document hashes a file again only when its size or time stamp
  changed, so the check runs after every edit and when the window comes to
  the front. Plots of columns the new version lacks are listed in the bar and
  in the problem list (`validate_references` checks named columns against
  `columns`); the change is made anyway, since it can be undone and the plots
  can be pointed at other columns. The number of data rows is recorded on
  import (`row_count`) so that a change can be told in rows; projects from
  before have none. The assistant gets *Use the new version* as a tool, not
  *Locate*: it must not point a source at other files on the machine.
- **Changing how a file is read reads it at once** (added 2026-10-25): a new
  separator, decimal mark, header line, number of skipped lines, comment mark,
  encoding or array, from the property panel or the assistant, is one undo
  step that also takes the columns and rows the file then has, or is refused
  with the reader's reason if the file cannot be read that way. A file that
  changed since import is refused too: reading it again would take the new
  version without the bar's question.
- **Adding the first plot to a figure without axes adds the axes too**, in the
  same undo step. Later plots go into the selected axes, the axes of the
  selected plot, or the figure's first axes.
- **Columns without names are offered by number**; the file is read once to
  count them.
- **The text encoding is part of the source** (`CsvSource.encoding`, added
  2026-10-24): UTF-8 (with or without Excel's byte order mark), cp1252 or
  Latin-1. The dialog takes the first that decodes the whole file, in that
  order, and offers the others. The two differ only in bytes 0x80–0x9F,
  where cp1252 has €, quotes and dashes and Latin-1 control characters;
  cp1252 comes first because Windows lab software writes it. A guesser such
  as `chardet` was not added: a dependency for three candidates. The script
  passes `encoding=` to `np.loadtxt` for anything but UTF-8. A file that does
  not decode gives a `DataError` naming the file and the option. No schema
  version bump: the field has a default, and no released file predates it.

---

## 0008 — Assistant tools, served over MCP

**Date:** 2026-10-19
**Status:** accepted

### Context

The brief lists natural-language input as optional after the MVP: an LLM
that produces commands against the model, not code, so that everything stays
traceable and undoable. Which model to use is the user's choice, and figscribe
should not need an API key or carry the cost of one.

### Decision

- **One tool layer, `figscribe.tools`, independent of Qt and of any LLM
  provider.** It reads the project (`get_project`, `get_schema`, whose fields
  carry their docstrings as descriptions,
  `list_columns`, `render_preview`) and changes it only through commands
  (`set_field`, `insert`, `remove`, `move`, `fit`, `undo`), each one undo step;
  `apply_changes` runs several operations as one step, all or nothing.
- **Inputs are validated strictly from JSON** against the model's field types,
  as a project file is loaded: `"300"` is not a number, lists become tuples,
  unknown fields are refused. A refusal returns the model's message, so the
  assistant can correct itself; nothing is changed.
- **No data leaves through the tools by default.** `get_project` drops file
  locations (only file names remain) and hashes; the project holds no
  measurements. `render_preview` shows the data, so it works only when the
  user allows it in the workspace.
- **Data files are not imported by tools.** That would let an assistant open
  any path on the machine; importing stays a user action. For the same reason
  a source's `path`, `sha256` and `columns` cannot be set by a tool; how the
  file is read (delimiter, header, comment) can.
- **Tool arguments are validated by the tool's signature** before anything
  runs, in single calls and in each operation of `apply_changes` alike: a
  path given as a string or an index as text is refused with a message, not
  half-interpreted. A missing or changed data file is a refusal too, never an
  internal error.
- **MCP is the first front end** (the next change): any MCP client and model
  can drive figscribe, with no key or cost inside the application. A built-in
  chat may follow, using the same tool definitions (`figscribe.tools.TOOLS`).

### Alternatives considered

**A built-in chat on one provider's API first.** Ties figscribe to that
provider, its key handling and its cost; MCP leaves the choice to the user.

---

## 0009 — How MCP clients reach the running application

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **`figscribe mcp` is a small MCP server on stdio**, started by the client:
  every MCP client supports stdio, and setting it up is one line naming the
  command. It holds no project state and imports no Qt; it lists the tools
  from `figscribe.tools.TOOLS` and forwards each call to the application.
- **The application listens on 127.0.0.1 at a free port** and writes the port
  and a random token to `mcp-endpoint.json` in the user's state directory,
  readable by the user only. Requests without the token are refused. TCP on
  localhost behaves the same on every platform; a `QLocalServer` would be a
  named pipe on Windows, which a Qt-free process reaches only with
  platform-specific code.
- **Requests run on the GUI thread**, through the Toolbox of the open
  Document: changes are commands on its history, appear at once and are
  undone like any other. A failing tool or a bug returns an error to the
  client and never takes the window down.
- **Off by default.** "Assistant > Allow MCP access" starts listening, and so
  does "Let it see the figure" for `render_preview`; both are remembered.
  Closing the window or switching access off removes the endpoint file.
- **One line of JSON per request and per answer.** Binary data (the preview)
  travels as base64 and leaves `figscribe mcp` as MCP image content.
- **`figscribe mcp` never fails a call by raising.** No endpoint file, a stale
  one, a refused or dropped connection, a malformed answer, or no answer
  within 120 s all become an error result the client shows to the model.
- **`figscribe mcp` starts light.** It needs only the tool list, so
  `figscribe.tools` loads the parts that pull in matplotlib and SciPy on first
  use; a test keeps it that way.

## 0010 — The look of the workspace

**Date:** 2026-10-19
**Status:** accepted

### Context

The first GUI used Qt's default widgets: docks with title bars, a plain tree,
a long form of model field names. It worked, but looked dated and asked the
user to know the model ("zorder", "elinewidth", "Axes (row 0, col 0)").

### Decision

- **Qt Widgets with one style sheet, not QML.** Everything visual lives in
  `gui/theme.py`: a light ground, white panels, one blue accent, line icons as
  inline SVG. The views keep their structure and tests.
- **IBM Plex Sans and Mono are bundled** (SIL Open Font License, the licence
  next to the files) as TrueType, so the application looks the same on every
  platform; WOFF2 is not loaded by every Qt build.
- **Plain words on screen.** `gui/names.py` maps fields and kinds to names
  ("Marker size (pt)", "Error bar plot", "Panel A · top"); the model keeps its
  names. Values with an error are rounded to the error's two significant digits.
- **The contents panel reads like the figure**: panels with their plots, each
  plot in the color it is drawn in, an eye to hide it, χ²ᵣ next to fits, and
  the data files with their columns.
- **The property panel groups fields** into Data, Look, Legend and the like,
  with "More" folded. Colors get swatches of the color cycle, markers get
  buttons, line styles and legend locations get named choices; text entry
  stays for anything else.
- **The preview is a sheet of paper** on the ground, captioned with its size
  and resolution, and it says what to do when the figure is empty.
- **Panels are fixed**, without title bars; the problem list appears only
  when there are problems. Files dropped on the window are opened or added.

## 0011 — The start page

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **figscribe starts on a start page when no file is given**: drop a data
  file (or a project), pick a layout, open the example, or go back to a
  recent project. "File > Start Page" and the mark in the toolbar return to
  it; the open project stays until something replaces it.
- **Layouts are templates in `figscribe.templates`**, independent of the GUI:
  each builds a Figure with its size in millimetres and empty panels (single
  and double column, data with residuals, side by side, a 16:9 slide).
- **The example opens as a copy** in "Documents/figscribe examples", so it
  can be changed and saved; the wheel carries it inside the package.
- **Recent projects** are those opened or saved in the window, kept in the
  user's settings, at most six; files that are gone are not shown.

## 0012 — Adding data proposes a first plot

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **The import dialog says what it detected** as a row of chips (separator,
  decimal mark, line of names, line of units, comments); a click on one opens
  the settings. Lines are counted from 1 on screen, from 0 in the model.
- **Guesses live in `figscribe.suggest`**, without Qt: a column named "dU",
  "U_err", "sigma_U" or "ΔU" next to "U" is U's error; a non-numeric line
  right below the header is a line of units; the first column that is nobody's
  error is x, the next one y.
- **"Add and plot" is the default**: the data, the chosen plot (error bars
  first when y has an error column) and, for an empty panel, axis labels and
  units from the columns, all as one undo step. "Only add the data" and
  "Choose columns myself…" remain.
- Units are read only to name the axes; the model keeps them on the axes, not
  on the data source.

## 0013 — Fits in the figure and the fit dialog

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **The renderer draws fits and residuals.** A fit is its model evaluated at
  400 points across the range of its data's x, drawn only once it has a
  result; residuals are data minus fit at every data point, with the data's
  y errors, around a dashed zero line. Both find the plots they refer to
  anywhere in the figure; a missing one is an error, not a silent gap.
- **The fit dialog fits at once** on every change of model or start value,
  without touching the project, and shows the result the way the property
  panel does. Own formulas take their parameters from the names in them
  (`free_names`): everything but x, the functions and pi.
- **`add_fit` adds the fit and, if asked, its residuals in one step.** The
  residuals use an empty panel right below the data if there is one;
  otherwise a row is added, the figure grows by 20 mm and shares x by
  column. The x label moves to the residual panel, which now shows the x
  tick labels.
- **"Fit again with the current data"** in the property panel reruns a fit
  with its stored start values, e.g. after the data file changed.

## 0014 — The code generator

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **One script per figure, written with pyplot**, as a person would: a
  docstring with size, versions and the data's SHA-256; imports; data; fit
  models; fits; the figure with one block per panel (`ax_a`, `ax_b` like the
  GUI's "Panel A", "Panel B"); saving. No figscribe helpers, no figscribe
  import.
- **The same Matplotlib calls as the renderer.** Arguments that only repeat
  Matplotlib's default are left out; those the renderer sets explicitly and a
  style sheet could change (line widths, marker sizes, legend location) are
  kept. Decisions both need, such as axis labels with units and which shared
  axes hide their tick labels, live in shared functions
  (`render.labels`, `render.layout`) and are computed at generation time.
- **Data paths are relative to the script** (`HERE / "scan.csv"`), and the
  script refuses a data file whose hash changed, with a comment saying how to
  drop the check. Only the columns the figure uses are loaded
  (`np.loadtxt(..., usecols=..., unpack=True)`).
- **Fits are recomputed** with `curve_fit` from the stored start values, with
  the same weighting, and their parameters are printed; non-finite points are
  filtered only where the data has them.
- **The equivalence test is the contract**: the renderer's PNG and the PNG of
  the script, run in a separate process, must be identical pixel for pixel,
  for the examples and for projects that exercise every supported setting.
  Every new model feature needs its code here and a case there.
- Available from *File > Export Python Script…*, `figscribe script`, and the
  `get_python_script` tool for assistants.

## 0015 — Adding panels, insets and the context menu

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **`add_panel(project, axes_id, side)`** puts an empty panel to the right,
  left, above or below a panel: into free cells of the grid if there are,
  otherwise a column or row is inserted there, the panels behind it move along
  and those spanning across it grow; width or height ratios get the
  neighbour's value. The figure keeps its size: a journal's column width is
  fixed, and the user decides about the height.
- **An inset is an Axes with `inset = {parent, bounds}`**: placed inside its
  parent panel at (left, bottom, width, height) in the parent's fractions,
  outside the grid, never sharing axes. The renderer and the generated script
  make grid panels first and insets after (`parent.inset_axes(bounds)`).
  Removing a panel removes its insets.
- **The contents panel has a context menu**: panels get "Add panel to the
  right / left / above / below", "Add inset" and "Delete panel"; plots "Hide"
  or "Show" and "Delete"; an empty figure "Add a panel". The same choices are
  under Insert > Add Panel and the toolbar's "Panel" button, acting on the
  selected panel or that of the selected plot.
- **The position is visible**: a "Position" section (row, column, spans) for
  grid panels, an "Inset" section (inside which panel, bounds) for insets.
- Assistants get an `add_panel` tool with the same rules.

## 0016 — Font sizes, tick spacing and grid options

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **One base font size per figure** (`Figure.font_size`, pt), applied like a
  style sheet while the figure is drawn; journals ask for one size, and
  Matplotlib's relative sizes (a larger title) follow it. The script sets
  `plt.rcParams["font.size"]`.
- **Overrides where people actually change them**: `Axes.title_size`,
  `AxisSpec.label_size` and `AxisSpec.tick_size`. Unset sizes are not passed
  to Matplotlib at all: `fontsize=None` would reset a title to the base size.
- **Ticks by spacing**: `AxisSpec.major_step` (a MultipleLocator; explicit
  `ticks` win) and `AxisSpec.minor_divisions` (AutoMinorLocator, at least 2).
- **Grid options**: `Axes.grid_axis` (both, x, y) and `Axes.grid_which`
  (major, minor, both), used when `grid` is on; `grid` stays a switch so old
  files load unchanged.

## 0017 — Zoom, pan and dragging the legend

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **The wheel zooms the panel under the cursor** (Shift: x only, Ctrl or Alt:
  y only), keeping the point under the cursor in place; **dragging a panel's
  background pans it**. Both work in display coordinates through the axes'
  own transform, so log and symlog axes zoom in their own scale.
- **That view is the preview's, not the model's.** The export keeps the set
  ranges; a bar over the preview says so and offers "Use as axis range"
  (writes x and y limits of every zoomed panel as one undo step) and "Reset"
  (also Escape). The caption changes while zoomed, so the promise "exactly as
  exported" is never silently broken.
- **Dragging a legend moves it**: on release its lower-left corner gets a
  fixed place in the panel (`Legend.position`, Matplotlib's
  `bbox_to_anchor` with `loc="lower left"`, minus `borderaxespad`), one undo
  step. The legend carries its panel's id, so a click on it selects the panel
  whose legend settings it has.
- A press selects only on release without movement, so a drag never changes
  the selection.
- **Zooming and panning reuse the drawn figure** (since 2026-10-24): each
  step sets the new range on it at once and draws it with the panels where
  they are, merged with the steps queued behind it into one draw; 300 ms
  after the last step the view is rendered again from the model. Measured on
  the example: 150 ms per step before, 49 ms now. Rendering at rest is needed
  because Matplotlib's layout moves a figure with a color bar by a few pixels
  when it lays it out a second time, so only a new render matches the export;
  a test checks that. A tick step that no longer fits the new range, or fits
  again, renders at once. `render()` takes the view, so ticks are fitted to
  the range shown, not the model's.

## 0018 — The Python code drawer

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **View > Python Code** (and the toolbar's "Python code") opens a drawer
  under the preview with the script *Export Python Script…* would write,
  highlighted, with "Copy" and "Save as .py…". It follows every change after
  a short pause and costs nothing while closed. A project the generator
  cannot handle yet shows the reason as a comment instead of code.
- Whether the drawer is open is remembered, like the assistant switches.

## 0019 — The built-in assistant

**Date:** 2026-10-19
**Status:** accepted

### Decision

- **The same tools as for MCP clients** (`figscribe.tools`), run through the
  open Document's Toolbox: every change is a command, shown at once and
  undoable. `figscribe.assistant.chat` holds the conversation and the tool
  loop without Qt; the GUI runs model requests in a worker thread and the
  tools on its own thread, one request round at a time.
- **Claude through the official Anthropic SDK** (optional extra
  `figscribe[chat]`), model `claude-opus-5-5` with effort `medium`, streamed,
  tool inputs streamed eagerly and validated by the Toolbox; the stable system
  prompt and tool list are cached. A safety decline is answered by a fallback
  model (`fallbacks: "default"`), so the user gets an answer instead of
  nothing. Thinking blocks and every other block of a response go back
  unchanged on the next request.
- **Credentials are the SDK's**: `ANTHROPIC_API_KEY` or an `ant auth login`
  profile. When neither works, the chat asks for a key and keeps it for the
  session only; it is never written to the settings.
- **Bounded**: at most 25 tool rounds per request; a refusal, a cut-off answer
  or an API error ends the request with a message, never an exception in the
  window. The model sees column names, not data, unless the user lets tools
  return the preview image.
- Tests drive the loop with a scripted model, and the real SDK path against a
  local server, so they need neither network nor key.

## 0020 — Histograms and notes

**Date:** 2026-10-20
**Status:** accepted

### Decision

- **Histograms** draw the finite values of their column (NaN and inf are
  left out, as in a fit; the script filters only where the data has them),
  with a bin count or explicit edges, density and style. A file with a single
  column suggests a histogram on import, with "Count" on the y axis; the plot
  dialog offers "Histogram"; the property panel takes "20" or "0, 1, 2.5" as
  bins.
- **Notes** are `Annotation`s drawn with `ax.annotate`: text at a position in
  data or axes coordinates, and with `arrow_to` an arrow from the text to
  that point. Unset font size and colour are not passed, like other text.
  *Insert > Add Note…* and the panel's context menu put a note in the middle
  of the panel; dragging it in the preview moves its text (the arrow keeps
  its tip), one undo step, in the coordinates it is placed in.
- The script sets z-orders only where they differ from Matplotlib's own per
  kind (1 for scatter and histogram patches, 3 for text, 2 otherwise).

## 0021 — The right y axis

**Date:** 2026-10-20
**Status:** accepted

### Decision

- **`Axes.y_right` is drawn with `ax.twinx()`**, with all the settings of an
  axis; plots with `axis="right"` are drawn against it, the others against
  the left one. Without a right axis, a plot meant for it is drawn against
  the left one and validate_references reports it.
- **One legend for both axes**: the panel's legend lists the plots of both,
  left first; the script collects the handles the same way.
- **Each axis has its own colour cycle**, as in Matplotlib: the first plot on
  the right is blue again. The contents panel shows it that way.
- **In the GUI**, a panel's "Right y axis" switch adds the axis or removes it
  (its plots go back to the left, one undo step); choosing "right" for a plot
  creates the axis if the panel has none. A fit is drawn against the axis of
  its data.

## 0022 — 2-D data: NumPy files, images, color meshes, color bars

**Date:** 2026-10-20
**Status:** accepted

### Decision

- **NumPy files** (`.npy`, `.npz`) are sources like CSV files: hashed on
  import and checked before every read. They are read with
  `np.load(..., allow_pickle=False)`, so a data file can never run code, and
  converted to floats; arrays with more than two dimensions are refused. An
  `.npz` source names one array; an `ArrayRef.key` may pick another from the
  same file. A 1-D array is one column, a 2-D array's columns are columns, so
  every plot kind can use them.
- **An `ArrayRef` is the whole 2-D data**: a NumPy array, or a CSV file's
  whole table. Images use `ax.imshow` (`origin` and `aspect` settable,
  `extent` optional), color meshes `ax.pcolormesh(shading="auto")` with
  optional cell coordinates from columns. Both scale linearly (with optional
  `vmin`/`vmax`) or logarithmically with `LogNorm`.
- **A color bar** is an optional part of the plot, drawn with
  `fig.colorbar(mappable, ax=ax)`. Its Matplotlib axes carries the plot's id,
  so clicking it selects the plot; zoom and pan never act on it.
- **In the GUI**, importing a file with a 2-D array (in an `.npz` file the
  first 2-D one) draws it at once as an image with a color bar, one undo
  step; a 1-D file is only added. The plot dialog offers "Image" and "Color
  mesh" once there is 2-D data. The property panel picks the data from a
  list, switches the color bar on and off like the right y axis, and offers
  common color maps while keeping any other Matplotlib name.
- The script loads NumPy data with `np.load(path)[key].astype(float)`
  (without the key for `.npy`), names its variables after the arrays, and
  mirrors `imshow`/`pcolormesh`/`colorbar`; the equivalence test covers
  images, meshes, log scaling and color bars.

## 0023 — The chat talks to Claude, ChatGPT or a local model

**Date:** 2026-10-20
**Status:** accepted

### Context

The built-in chat was tied to Claude. Its task is narrow (calling ~13 tools
whose every input figscribe validates), so smaller and local models may do,
and a local model keeps even file and column names on the computer.

### Decision

- **The conversation is provider-neutral**: user text, `Reply` (text, tool
  calls, a stop reason, the provider's own record) and lists of `ToolResult`.
  Each `Model` translates it to its API; the tool loop, limits and error
  handling are shared.
- **Two kinds of provider**: Claude through the Anthropic SDK (as before:
  streaming, eager tool input, the server-side refusal fallback where the
  model takes it), and **everything else through the OpenAI-compatible chat
  completions API** with the `openai` SDK: ChatGPT, LM Studio, Ollama, vLLM,
  llama.cpp. One adapter covers them all; the Responses API and provider
  specifics (reasoning effort, token limits) are left out because local
  servers do not share them.
- **Robust to weaker models**: tool arguments that are not a JSON object are
  answered with an error result instead of failing the request; streamed tool
  calls are assembled from their pieces, with ids made up where a server sends
  none. A model marked as not reading images is not offered `render_preview`;
  one that does gets the picture as a user message after the tool result,
  since tool messages carry text only.
- **Settings**: *Assistant > Choose Model…* (or the model button in the chat)
  picks provider, server (presets for ChatGPT, LM Studio, Ollama, or any URL)
  and model, which can be listed from the server. The window remembers them;
  API keys are never stored. Claude stays the default with Claude Opus 5.5;
  Sonnet and Haiku are offered.
- The `chat` extra installs both SDKs.

### Alternatives

- LiteLLM or a similar abstraction: one more large dependency for two
  adapters.
- Only MCP: LM Studio and others can already use `figscribe mcp`, but a chat
  inside the window needs no second application.

## 0024 — Measuring models: `figscribe bench`

**Date:** 2026-10-20
**Status:** accepted

### Context

Whether a local model is good enough for the chat cannot be argued, only
measured, and only on figscribe's own tasks.

### Decision

- **21 cases** in `assistant/bench.py`, from easy (one field: a label, a
  range, a colour) through medium (two changes, a new plot, a fit, a note, a
  right axis, a histogram panel) to hard (a shared-x panel below, a journal
  layout, an inset zoomed in, a fit with residuals). One request is German.
- Each case starts from the bundled example project in a `ProjectWorkspace`
  (no window, files only read), runs the chat's own tool loop, and is judged
  by a **check of the resulting project** that tolerates equivalent answers
  (any red colour, a dragged or a named legend corner, either kind of
  Gaussian model). A chat error counts as a failure.
- **Every check is tested**: it must fail on the untouched project and pass
  after the case's reference solution, a function that calls the tools.
- The table shows passes per level, time, tool rounds and refused tool calls;
  `--json` keeps the results for comparing models.
- **Help for smaller models** where it costs nothing: the system prompt lists
  the common field paths (a test keeps them valid), and the `fit` tool takes
  `residuals: true` to add the residual panel as the GUI does, instead of
  four separate steps.

## 0025 — Tick style, log minor ticks and SI prefixes

**Date:** 2026-10-20
**Status:** accepted

### Context

A spectrum as journals print it could not be made: ticks inward on all four
sides were missing, minor ticks vanished on log axes, and a frequency axis in
Hz could not be shown in kHz.

### Decision

- **Tick style per figure** (`tick_direction`: in, out, inout or the style's
  default; `ticks_all_sides`), because it is a house style rather than a
  property of one panel. It goes into the rcParams while the figure is
  built, so insets and right axes follow; the script sets the same rcParams
  at its top.
- **Log axes with a fixed major step** get their minor ticks from
  `MultipleLocator(step / divisions)`, since AutoMinorLocator refuses log
  scales, and plain numbers (`1350`, not `1.35×10³`); minor tick labels are
  switched off there.
- **`AxisSpec.prefix`** (p … T) divides the shown numbers by the power of
  ten and puts the prefix before the unit (`Hz` → `kHz`; without a unit the
  label gets `×10³`). Data, limits, ticks and steps stay in the data's unit,
  so fits and files are untouched. The script uses a `FuncFormatter` with
  the same arithmetic, written as `v / 1e3` or `v * 1e3`.
- The decisions live in `render/ticks.py`, used by renderer and generator
  alike; the equivalence test covers them.

### Alternatives

- `EngFormatter` (a prefix at every tick, "50 kHz"): for data sheets more
  than for journals; may come later as an option.
- Scaling the data instead: would change fit parameters and residuals.

## 0026 — An axis has its own form

**Date:** 2026-10-20
**Status:** accepted

### Context

A panel's form listed every field of the panel and of both axes, named as in
the model (`major_step`, `minor_divisions`, `limits` as one pair). Setting up
an axis meant knowing the model: four minor ticks had to be entered as five
divisions, and a range in kHz in Hz.

### Decision

- **An axis is selectable** with the id `<panel id>/x`, `/y` or `/y_right`:
  by clicking its numbers, its label or the strip along its edge in the
  preview, or from the panel's form, which now shows one line per axis
  ("t (s) · linear · automatic range ›") instead of their fields. The outline
  shows the panel's row; Delete does nothing for an axis.
- **The axis form** (`gui/axisform.py`) is written by hand, not generated:
  Label (text, unit, *show values in* with the resulting units), Range (scale,
  from … to with the current range in grey, the symlog threshold only for
  symlog), Major ticks (automatically / every … / at these values, with
  labels), Minor ticks (none / automatically / *n* between majors, stored as
  n + 1 divisions), Text size. Each change is one undo step, "Change the x
  axis".
- **Numbers are typed in the shown unit**: with values shown in kHz, ranges,
  steps and tick values are entered in kHz and stored in Hz. An empty end of a
  range keeps the one drawn now.
- Fields in the generated forms get explanations as tooltips, and LaTeX in
  summaries is shown as plain text (`$\Delta t$` as Δ t).

### Alternatives

- Better names in the generated form only: would keep pairs like `limits`
  and the divisions-versus-ticks confusion, which need a different input.

---

## 0027 — A limit on tick counts

**Date:** 2026-10-24
**Status:** accepted

### Context

A tick step that is small for the range, such as every 1 from 0 to 10 000,
makes Matplotlib place every one of those ticks: it only warns about counts
above `Locator.MAXTICKS`. Each tick costs about 3 ms per redraw (minor ticks
about 1.4 ms), and the automatic minor ticks multiply the count by five, so
that example took minutes. The preview redraws on every change, so the window
froze, and a project file with such a step could not be opened usefully.

### Decision

- **At most 50 major and 250 minor ticks per axis**, counted within the range
  the axis shows (`render/ticks.py`, `too_many_ticks`). 50 ticks on a 175 mm
  double-column axis are 3.5 mm apart, closer than tick numbers fit; 250 minor
  ticks are 0.7 mm apart, beyond which they merge into a grey band. Together
  they cost about half a second per axis. Only the step and the divisions set
  in the model are counted: Matplotlib's own choices stay few, and explicit
  tick values are taken as given.
- **The renderer falls back to automatic ticks** for whatever exceeds the
  limit: first the step, then the divisions (`ticks_that_fit`). This needs the
  range, and an automatic range is only known once the data are drawn, so the
  step and minor ticks are now set after all panels are drawn. With a style
  that rounds automatic ranges to the ticks (`axes.autolimit_mode:
  round_numbers`, e.g. `classic`), the range is worked out again afterwards,
  as the script does when it draws.
- **The code generator leaves out the same settings.** For an automatic range
  it draws the figure to learn the range (`tick_ranges`), only when an axis
  has a step or divisions and no fixed range, and only when it has the data.
  `figscribe script` and the assistant's script tool now pass the data; when
  the data cannot be read, the command line writes the script without them,
  steps included as set.
- **Where the change is made, it is refused**: the axis form shows the reason
  and keeps what was typed; the assistant tools refuse a change that would add
  such a problem, with the reason, and change nothing. A problem already in
  the project does not block other changes.
- **`validate_references` reports it** for a fixed range. It has no data, so
  an automatic range is not checked there; the renderer falls back anyway.

### Consequences

- A project file with a too small step opens and draws at normal speed; the
  problem list says why its ticks are automatic.
- The script and the preview agree, except at the edge of the limit under a
  `round_numbers` style, where the range the code generator reads after
  drawing can be one step wider than the one the renderer counted over.

### Alternatives

- **Limit the model fields** (e.g. `minor_divisions <= 20`): cannot express a
  limit that depends on the range, and would refuse to load older files.
- **Only refuse in the GUI**: a loaded file or an assistant edit would still
  freeze the window.
- **Count major ticks only**, as first planned: the default minor ticks alone
  made the repro five times slower than the major ones.

---

## 0028 — Tests run in parallel with pytest-xdist

**Date:** 2026-10-25
**Status:** accepted

### Context

The tests that operate every field and action of the GUI (roadmap task B8)
draw the whole figure after each change: about two and a half minutes on a
laptop, nine on a CI runner, against half a minute for everything else. Run
on one job only, they still made every pull request wait about ten minutes.

### Decision

- **`pytest-xdist` is a dev dependency**, and CI runs the tests with
  `-n auto --dist worksteal`: idle workers take tests from busy ones, which
  matters because a few tests take far longer than the rest. Locally the
  whole suite drops from about 2.5 minutes to under one.
- **The slow tests are split so they can spread**: one test per object for
  the fields, per menu for the actions, per panel for the outline's menus.
  A list is tried for at most six other entries, as a person would.
- **The slow tests still run on one CI job** (Ubuntu, Python 3.13); they test
  figscribe's logic, which does not differ by platform, while crashes such as
  that of B8.1 have their own fast tests that run everywhere.

### Alternatives considered

**Rendering less in the tests**, such as without the layout engine: saves
about a third, and the layout settings could then no longer be tested.
**Fewer objects in the test project**: the point of the project is to have
every kind. **Running the slow tests nightly** instead of per pull request:
a problem would then reach `develop` before anyone sees it.

---

## 0029 — Fit parameters held fixed or kept within bounds

**Date:** 2026-10-25
**Status:** accepted

### Context

A fit could only vary every parameter of its model. Scientists hold some at
a known value (a background, a line width from the instrument) and keep
others physical (a width above zero), and the generated script has to give
the same result.

### Decision

- **`FitCurve.fixed`** lists parameters held at their start value, and
  **`FitCurve.parameter_bounds`** gives others a (lower, upper) range with
  None for an open end. Not `bounds`: the property panel lists fields by name,
  and an inset already has `bounds`.
- **A held parameter is not fitted at all**: curve_fit sees a function of
  the free parameters only. Its uncertainty is 0, it is shown as "held", and
  it does not count as a degree of freedom in χ²ᵣ. The script defines that
  function by name (`gaussian_held`), with a comment saying what is held.
- **Bounds go to `curve_fit(bounds=...)`**, which then uses its bounded
  method ("trf") instead of Levenberg–Marquardt; without bounds nothing
  changes, so existing fits give the same numbers.
- **A fit range** (`fit_range`, added 2026-10-26) fits only the points with
  x within it; the curve is drawn over the range where there is data, or
  across all the data with `extend_curve`, and the residuals show the
  fitted points only. A range is a property of the fit, not of the plot:
  another fit of the same data may need another range.
- **A start value outside its bounds is refused** if the user gave it, and
  moved in if it was guessed from the data: the user never saw that guess.
  So are every parameter held, a lower bound not below the upper, and names
  the model does not have; `validate_references` reports such names in a
  project file.

### Alternatives considered

**Equal lower and upper bounds for a held parameter**: curve_fit refuses
them, and nearly equal ones distort the covariance. **A held parameter as a
literal in the model's expression**: the script would no longer show the
model as it is named, and freeing the parameter again would need a new
expression.

---

## 0030 — The application icon

**Date:** 2026-10-25
**Status:** accepted

### Context

figscribe had no icon: the window showed the platform's default and the macOS
Dock Python's rocket. The installers of roadmap task R4.2 will need `.icns`
for macOS and `.ico` for Windows.

### Decision

- **A pen writing a figure**: a gold nib drawing the Gaussian of the start
  page's mark in white, on the accent blue, with faint axes. The name is
  figure and scribe, and the icon shows both without letters: figscribe
  writes the figure down, as a script.
- **Two SVG drawings in `gui/icons`, every size made from them.** The full one
  follows the macOS grid (824 of 1024 px with a margin). Up to 48 px
  `figscribe-small.svg` is used instead: the whole square, no axes, a bolder
  curve and a larger pen, which stays recognisable down to 32 px.
- **`theme.apply` sets the window icon**, rendered once per size from 16 to
  1024 px, so the Dock and taskbar show it also when figscribe runs from a
  Python environment rather than an installer.
- **`packaging/make_icons.py` writes `.icns`, `.ico` and a 1024 px PNG** to
  `packaging/icons`, with Qt's SVG renderer and Pillow, which Matplotlib
  already depends on; no new dependency. The files are committed so R4.2 can
  use them as they are; the script is rerun after a change to the drawing.
  The `.icns` uses the full drawing at every size, as macOS icons keep their
  margin even in lists; the `.ico` uses the small one up to 48 px, as the
  window icon does. Pillow writes no 16 and 32 px entries without Retina
  scale into `.icns`; macOS scales them from 32 and 64 px.

### Alternatives considered

**Data points with the fit through them** (the first draft): a scientific
figure, but nothing of the "scribe". **A speech bubble** at the plot: reads
as a chat application and puts the assistant first, which is an extra; the
toolbar already uses it for the chat. **A plot over lines of code**: says
exactly what figscribe does, but looks like a document and is hard to read
at 16 px. **Letters ("fs")**: need a font in the drawing and say less.
**One drawing for every size**: at 16 px the margin leaves a blue speck. **Making the platform files at
release time only**: the installers would then depend on Qt being able to
render in CI before anyone has seen the result.

---

## 0031 — Points left out of a plot

**Date:** 2026-10-26
**Status:** accepted

### Context

Outliers and detector glitches must stay out of a fit, but a paper must not
hide that they were there, and the data file must stay as measured.

### Decision

- **Rows left out are stored on the plot** (`left_out`, counted from 0), so
  every fit of it skips them; a fit range stays a property of the fit.
- **They are drawn apart, in light grey by default**, with their error bars
  and without a legend entry; color and marker can be set
  (`left_out_color`, `left_out_marker`: "same" as the plot by default, None
  for no marker). An explicit color leaves the color cycle alone, so the
  other plots keep their colors.
- **A line runs on through them** (asked for by the user): the kept rows are
  drawn with NaN at the left-out ones, so the line breaks there, and the
  steps to and from each left-out row are drawn in its color and
  `left_out_linestyle` ("same" as the plot, "none" for a gap). Joining the
  kept points across them, as at first, hid where the line was measured.
- **Leaving out or taking back fits the plot's fits again** in the same undo
  step, and is refused if a fit would have too few points; a row the data
  lacks is reported by `validate_references`.
- **The script keeps the file as it is** and names a mask, `kept`, with a
  comment listing the rows as they are counted on screen.
- **Outliers found automatically are proposed, not applied** (decided with
  the user): points beyond k·σ of the fit without them, σ being the error
  bar or 1.4826 × the median absolute deviation, fitted again until the set
  settles. Once confirmed they join the same list, and `left_out_note` says
  how they were found; the note is the user's to edit.

---

## 0032 — Gemini as a server by name, and its own key

**Date:** 2026-10-26
**Status:** accepted

### Context

The user asked whether the assistant works with a subscription or a free
model. A Claude or ChatGPT subscription gives no API access, and Anthropic's
terms limit its sign-in to Claude.ai and Claude Code. Free models were
already possible locally (LM Studio, Ollama); of the hosted APIs, Google's
Gemini API has a free tier and an OpenAI-compatible endpoint
(`https://generativelanguage.googleapis.com/v1beta/openai/`, still marked
beta by Google), with tools, streaming, images and a model list.

### Decision

- **"Google Gemini" is offered by name** next to ChatGPT, through the
  existing OpenAI-compatible path; no new dependency. Its models see
  images, so choosing it ticks that box as ChatGPT does.
- **Its key comes from `GEMINI_API_KEY`** when none is typed in, the name
  Google's documentation uses. An `OPENAI_API_KEY` from the environment is
  no longer sent to Google; any other server still takes it, as before.
- **Model names lose Google's `models/` prefix** when listed, since the
  chat endpoint is asked for the bare name.
- **A tool call keeps what the server attached to it** (`extra_content`) and
  sends it back unchanged. Gemini 3 signs the first call of a turn
  (`extra_content.google.thought_signature`) and refuses the next round
  without the signature; other servers attach nothing.
- **A rate limit says how long to wait**, when the server tells
  ("Please retry in 30.9s" in Gemini's text; it sends no `Retry-After`
  header; "retry in 21h21m28s" for a daily limit), and that a free tier is
  the reason; for a daily limit it suggests another model, whose limit is
  separate. The free tier allowed 5 requests a minute and 20 a day per
  model when tried (2026-10-26): enough to try the assistant, not to work
  with it all day.
- **A subscription is pointed to MCP**, not built in: Claude Desktop, Claude
  Code or Gemini CLI drive figscribe through `figscribe mcp` with the user's
  own plan. The README says which ways cost nothing.
- **Each user brings their own key.** Google allows only paid services in
  applications made available to users in the EU, EEA, Switzerland and the
  UK; figscribe calls the API with no key of its own, on the user's behalf
  and with the user's project. For those regions Google applies its
  paid-service data terms also to free use; elsewhere free-tier requests may
  be used to improve its products. The README says so.

### Alternatives considered

**Signing in with a Claude subscription** (OAuth): against Anthropic's
terms for third-party applications. **A separate Gemini client** with
Google's SDK: a new dependency for what the OpenAI-compatible endpoint
already does. **OpenRouter, Groq or Mistral by name**: they work through
"Other server" already; naming them adds entries to keep current, for
providers nobody has asked for yet.

---

## 0033 — Panel labels

**Date:** 2026-10-26
**Status:** accepted

### Context

Journals ask for a letter on each panel of a multi-panel figure, in a style
of their own: "(a)" in physics journals, a bold "a" in Nature, a bold "A" in
Science (roadmap F3).

### Decision

- **One setting per figure**, `Figure.panel_labels` (`PanelLabels`, None for
  none), switched on with a box in the figure's *Style* section like a color
  bar: the letters' style (`(a)`, `a)`, `a`, `A`), bold, placement, font size,
  and whether insets get a letter. No letter of its own per panel: a figure
  follows one journal's rule.
- **Reading order by the cell a panel starts in**, row by row, left to right
  (`render.labels.panel_labels`, shared by the renderer and the code
  generator); a panel spanning two rows comes before those beside it. Insets
  get none unless asked for, then each right after the panel it sits in.
  After z the letters go on with aa, ab, as spreadsheet columns do.
- **Drawn with `ax.annotate` at the panel's top left corner**, offset by half
  the label's font size (`textcoords="offset fontsize"`, Matplotlib 3.8, the
  version figscribe needs anyway): outside, above and left of the corner;
  inside, just within it. The offset in font sizes keeps the look when the
  size changes, and the constrained layout makes room for an outside label,
  as it does for a title. The script writes them in one loop over the panels
  and their letters.
- **A label carries no gid**: it is not a model object, and the preview takes
  any text with a gid for a note to drag. Clicking it selects nothing, or
  the panel when it lies inside.
- No schema bump: the field has a default and no released file predates it.

### Alternatives considered

**`ax.set_title(loc="left")`**, the other way Matplotlib's gallery shows:
the layout handles it as well, but it only works outside, takes the title's
size and weight from the style sheet, and would need another call inside.
**`fig.text` at a computed position**: the position would be worked out
before the layout places the panels, and the script would carry numbers
nobody could read. **The letter left of the y label**, as some journals
print it: it needs the width of the tick labels, known only after drawing;
the placement can get a third choice if asked for.

---

## 0034 — Reference lines and shaded ranges

**Date:** 2026-10-26
**Status:** accepted

### Context

Measured data is often read against a value that is not in the data: a
threshold, a literature value, the time a field was switched on, a region
of interest (roadmap F4.1). Matplotlib has `axvline`/`axhline` and
`axvspan`/`axhspan` for it, which span the whole panel whatever its range.

### Decision

- **Two artist kinds**, `ReferenceLine` (`"refline"`, at one value) and
  `ShadedSpan` (`"span"`, between `start` and `end`), each with
  `orientation` "vertical" (an x value or range) or "horizontal" (a y
  value or range). Two kinds rather than one with an optional second end:
  each has only the fields that mean something for it, and the assistant
  writes `{"kind": "refline", "at": 5}` without guessing.
- **Grey by default, not from the color cycle**: a reference is not data and
  should not take the next data color. The line is dashed and 1 pt; the
  range has an opacity of 0.2 and a drawing order of 0.5, below the grid
  lines (1.5) and every plot, so that it stays behind the data whatever
  order things were added in. Its edge is not drawn (`linewidth=0`): in the
  band's own color it would show as a darker outline.
- **Against the left or right y axis** like any plot (`axis`); a horizontal
  line or range then uses that axis' values.
- **Added from three places**: *Insert > Add Line or Range* and a panel's
  context menu in the outline put one in the middle of what the panel shows
  (a range over a fifth of it); a right-click in a panel of the preview
  offers one at the clicked spot ("Vertical line at x = 4.2"). Values are
  rounded to a hundredth of the shown range, or to two significant digits on
  a log axis, where the middle and the width are taken in decades
  (`gui/markings.py`). The exact value is then typed in the property panel.
- **A value a log axis cannot show** (at or below zero) is a problem in the
  list, as data at or below zero is (B7.1); it needs no data to tell.

### Alternatives considered

**`ax.plot` over the current range**: the line would end where the data
ends, and a later change of range would leave it short. **Asking for the
value in a dialog** when adding: the preview's right-click already knows
where the user means, and the menu's middle is a start that the panel
corrects in one field. **Dragging in the preview** is left for later, like
the notes' dragging was added after notes.

## 0035 — Error bands

**Date:** 2026-10-26
**Status:** accepted

### Context

Dense data with y errors, a spectrum or a long time series, turns into a
wall of error bars. Papers draw the errors as a shaded band around the line
instead (roadmap F4.2); Matplotlib has `fill_between` for it.

### Decision

- **A way of drawing an error bar plot's y errors, not a plot of its own**:
  `ErrorbarPlot.band`, an optional `ErrorBand` with `color` (None takes the
  plot's) and `alpha` (0.25, times the plot's own). The data, the left-out
  rows and the fits stay as they are, a fit is still weighted by the y
  errors, and bars and band are one check box apart. A separate kind would
  have needed its own columns, its own left-out rows and its own place among
  the plots a fit can target.
- **Only the y errors**: x errors stay bars, drawn by `errorbar` as before.
  Without x errors the points and their line are drawn by `plot`, which is
  what a person would write; capsize and error bar width then do nothing.
- **Just behind the plot**: the band is drawn after the line, since a
  color from the color cycle is known only then (`line, = ax.plot(...)`,
  `color=line.get_color()` in the script), with a drawing order 0.1 below
  the plot's, so that the line stays on top. Without an edge, as a shaded
  range has none (0034).
- **Left-out rows leave a gap** in the band (`where=` the shown rows), as
  they break the line; their points are drawn apart, without an error, since
  a band of one point has no width.
- **No legend entry of its own**: the plot's entry stands for both.
- **A band without y errors** is a problem in the list rather than refused,
  so that the band can be switched on before the column is chosen.
- An added field with a default: files of 0.1.0 read unchanged, so no schema
  version and no migration.

### Alternatives considered

**`errors_as: "bars" | "band"` with the band's settings beside it**: they
would show, and do nothing, while bars are drawn; the optional part shows
them only when there is a band. **Drawing the band first**: it would need
the color before the line takes one from the cycle, which only Matplotlib's
private API gives. **A band in the legend** (a patch behind the line, as
`(line, patch)` handles): left for later.

## 0036 — Analysis as derived plots, not a statistics suite

**Date:** 2026-10-26
**Status:** accepted

### Context

The brief rules out a statistics suite, and roadmap F10 asks for every
analysis tool to be decided on its own. The first one asked for is the
Allan deviation, the standard figure for the stability of clocks, lasers,
gyroscopes and other sensors. figscribe already computes two plots from
the data: a histogram counts a column into bins, and a fit runs
`curve_fit` in the renderer and in the script alike.

### Decision

An analysis belongs in figscribe when all three hold:

1. It is a **standard figure** of some field, not a number or a test result.
2. It is computed from a few columns in **a few lines of NumPy or SciPy**,
   which the generated script writes out as a readable function, so the
   script stays standalone and needs no new dependency.
3. It is described as **a plot with a few settings**. The model stores what
   is computed (columns, rates, the variant), never the result; the
   renderer and the script compute it alike, and the pixel equivalence test
   holds them together.

The Allan deviation meets all three and becomes a plot type (roadmap
F4.9). Hypothesis tests, ANOVA, regression tables and the like do not:
they produce numbers rather than figures, and stay out. Smoothing, peak
finding and scale/offset per column (F10) are judged by the same three
points when they come up.

### Alternatives considered

**`allantools` as a dependency**: complete, but the script would need it
too, and overlapping ADEV is about ten lines with `cumsum`; the tests can
check against published reference values instead. **A general transform
step** (any column through any function before plotting): that is the
column-formula language the brief excludes. **Computing outside**: works
today (import τ, σ and its error as a CSV and draw error bars on log axes),
but the figure then no longer says how it came from the measurement.

## 0037 — Several figures in one project

**Date:** 2026-10-26
**Status:** accepted

### Context

The model held a list of figures from the start, but the GUI and `figscribe
script` used only the first, and there was no way to add one (roadmap F8).
A scientist's project typically has several plots of the same data: the
measurement, a detail, the fit's residuals for the supplement.

### Decision

- **Tabs above the preview, and the outline**, as the user chose: the tabs
  show only while there is more than one figure, so that a project of one
  looks as before. Choosing a tab, or anything of a figure in the outline,
  shows that figure; `Document.figure_changed` tells the preview and the code
  drawer, which until then redrew only when the model changed.
- **A new figure takes the look of the shown one**, size, fonts, ticks and
  panel letters, since a project's figures go into the same paper; it gets
  one empty panel and the name "Figure N" after its place. *Figure* sits in
  the toolbar after *Data*, in the order a figure is built, as the user
  proposed.
- **A duplicate has ids of its own**: its fits, residuals and insets point at
  its own plots and panels, its plots at the same data files.
- **One menu for a figure**, in the tabs and the outline: rename, duplicate,
  move, delete. Dragging a tab moves the figure once the button is released,
  as one undo step, not one per tab passed.
- **A project keeps at least one figure**: deleting the last is refused with
  a message, in the GUI and in the assistant's remove.
- **Export all** writes every figure, as PDF, SVG, PNG or its script, into a
  folder, named after the figures; `figscribe script --all` does the same for
  scripts, `--figure NAME` picks one. Two figures whose names give the same
  file name get a number (`scan`, `scan-2`), so no file overwrites another.

### Alternatives considered

**Tabs only, or the outline only**: the outline already listed the figures,
but which one is shown could then be seen only from the selection; tabs
alone would hide the other figures' contents. **A new figure from the
defaults**: every journal setting would have to be made again. **Moving a
figure with each tab passed while dragging**: one undo step per tab, for one
intended move.

## 0038 — Finding a setting: a search and a command palette

**Date:** 2026-10-26
**Status:** accepted

### Context

The property panel shows every field of the model, which is the point of
it, and a plot has some thirty; a figure as many again. Finding "the one
for the tick length" means knowing which section it is in (roadmap U3).

### Decision

- **A search field above the property panel** (Ctrl+F), fixed while the
  form scrolls. Every typed word must occur in a field's caption, in its
  tooltip, or in its section's title; the rest of the rows and the sections
  left empty are hidden, and a folded section with a match opens. The
  field's value is not searched: "tick" should not find a label that says
  "ticks". The search stays when another object is selected, so that the
  same setting can be found on the next plot, and Esc clears it. A section
  the search opened is not remembered as opened by the user.
- **The form is built anew for each search**, 150 ms after the last key,
  and the rows are hidden after building. Showing them again would have to
  know which rows the forms hide themselves (the axis form shows the step
  only with "every"), and building takes a few milliseconds.
- **A command palette** (Ctrl+K): every enabled menu action, with the menus
  it is in, and every field of the selection, as "Setting · section".
  Words are matched as in the search; entries starting with the first word
  come first. Up and Down move, Enter chooses. A setting is shown: the
  search cleared, its section opened, scrolled to and focused. The chosen
  action runs after the palette closed, so that a dialog it opens (Add
  Plot…) is not inside the palette's.

### Alternatives considered

**Fuzzy matching** (letters in order, "lnw" for line width): unexpected
results for short queries, and the words people type are the ones in the
captions and tooltips. **The palette also listing the objects of the
project** ("go to the residuals"): the outline already does that.

## 0039 — Basic settings first, and several plots at once

**Date:** 2026-10-26
**Status:** accepted

### Context

The rest of roadmap U3: a plot's "Look" had thirteen fields, a figure's
"Style" eleven, most of them rarely changed; and a change meant for every
plot of a panel had to be made once per plot.

### Decision

- **Per kind of object, the basic settings stay in their sections, the rest
  goes to the folded "More"** (`BASIC` in `gui/properties.py`). They were
  chosen from the assistant's benchmark, which holds the requests users
  make most (color, marker, error bar caps, legend, size, font size, title,
  grid), and by judgement where it has none: a plot's color, marker, line
  and legend entry; a figure's name, size, font size and panel letters; a
  panel's title, grid and right axis. Mostly five, as the roadmap asked,
  fewer where there are not five worth it. Sections that say what is
  plotted and where (data, position, the axes, the file and how it is read)
  stay whole, and so does the PNG resolution, kept apart from the size
  (0006). The search and the palette (0038) find what is folded away.
- **Several plots are chosen together** in the outline with Ctrl or Shift
  and a click; with a panel or a figure among them, only the row clicked
  last is chosen. `Document.selection` holds them, `selected` stays the
  last, so that everything that acts on one object goes on working.
- **The panel shows the settings they share** (`SHARED`: color, marker,
  marker size, edge color, line, width, caps, opacity, visible), where each
  of the chosen plots has the field with an editor of the same kind. A value
  they agree on is shown; otherwise the field says "several" (a partly
  checked box, an empty line). A change sets it on all of them as one undo
  step, "Change 2 plots". Delete removes them all, each with its fits and
  residuals, once.
- Check boxes in the panel commit on `clicked`, not `toggled`: a partly
  checked box becomes checked on a click without toggling.

### Alternatives considered

**"More" by usage counts gathered from the user's own work**: nothing is
recorded, and a panel that rearranges itself is harder to learn. **Several
objects of any kind together**: what a figure and a plot share is a name at
most. **Several selected in the preview**: a click there picks one thing;
the outline lists everything, so it is the place to pick many.

## 0040 — Changing things where they are drawn

**Date:** 2026-10-26
**Status:** accepted

### Context

Roadmap U4: a label, a title, the size of an inset or of a column were
changed in the property panel, away from where they are seen; the plot
under the mouse had no menu of its own.

### Decision

- **A double-click edits a text in place**: an axis label, a panel's title,
  a legend entry or a note. A field opens over it, holding what the model
  holds, all selected: an axis label without the unit it is drawn with, a
  note with its lines (Ctrl+Enter ends it, as in the panel). Enter or
  leaving the field sets it as one undo step, Esc leaves it. An emptied
  legend entry takes the plot out of the legend; an emptied note stays as it
  was, since a note without text would vanish, and Delete does that.
  A legend entry is mapped to its plot through the handles the legend was
  built from, not by its text, which two plots may share.
- **Dragging resizes**, one undo step on release like the legend and notes:
  an inset's corner (the opposite one stays; at least a twentieth of the
  panel each way), and the gap between two columns or rows, which shares
  their room differently: the two keep the sum of their ratios, each at
  least a tenth of it, rounded to two digits. The cursor shows what a drag
  would resize; a click there still selects. The grab zone of a gap is a
  few pixels around its middle, so that dragging the numbers of an axis
  next to it still pans.
- **A right-click on a plot** offers *Style like* (each other plot of the
  figure that looks different; what both have and the target can take:
  "no marker" of a line is not a marker for error bars), *Bring to front*,
  *Send to back*, *Fit…* and *Hide*, before what the point under the mouse
  and the panel offer.

### Alternatives considered

**Dragging an inset to move it**: a drag inside it pans it, which is used
more. **Ratios from exact panel widths**: constrained layout puts the labels
into the gaps, so what a column gets from a ratio is not proportional to
it; the release shows the result at once, and a second drag corrects it.

## 0041 — Unit conversion and a range per plot

**Date:** 2026-10-26
**Status:** accepted

### Context

Times are measured in s but shown in min, h or days, and often counted from
the start of the measurement rather than from a timestamp. "Show values in"
(decision 0025) only relabels the ticks with a power of ten: the ticks are
still placed in the data's unit, so a factor of 3600 would put them at 0,
5000, 10 000 s and label them 1.39, 2.78 h, and limits and steps would still
have to be typed in s. Separately, a plot sometimes should use only part of
its data, e.g. the stable hours of a measurement. Axis limits do not do
that: they crop the view, while histogram bins, an Allan deviation, fits and
autoscaling still see every row. Roadmap F10 asked whether scale and offset
per column are in scope; F2 left a range per plot open.

### Decision

Asked and answered by the user: the conversion acts on the data, not on the
labels; it can start the values at zero; the range is given in x values.

- **A conversion per plot and axis**, `x_conversion` and `y_conversion`, of
  a factor, an optional start at zero and the unit the result is in:
  shown = (value − start) × factor, where the start is the smallest value of
  the column (`np.nanmin`), so "hours since the start of the measurement"
  works with timestamps and with unsorted data. Errors and error bands are
  scaled with their axis, never shifted. The axis knows nothing of it: it
  is an axis in h, and everything typed on it is in h, so limits, ticks,
  steps, reference lines, notes, fit ranges and the plot's range need no
  second unit. This fits the judgement of decision 0036: one line of NumPy
  in the script, a setting of a plot, no formula language.
- **Fits fit the converted data**, so their parameters are in the shown
  units (a decay time in h), as a person who converted first would get.
  Changing a conversion fits the plot's fits again in the same undo step,
  as leaving a point out does, and converts the plot's range and its fits'
  ranges along, so the same rows stay selected.
- **A range per plot**, `x_range`, in shown x values, both ends included:
  only those rows are drawn, fitted and counted. Rows outside are not
  drawn at all, unlike left-out rows, which stay visible; a fit range lies
  within it. For a histogram it is the range of the values, and the bins
  of a bin count span it; for an Allan deviation it is the time since the
  first sample (the time column, or i·τ0), and the part within must be
  unbroken.
- **The script** converts once and names the result after the column and
  the unit: `t_h = (t - np.nanmin(t)) / 3600  # h since the start`, and
  folds the range into the plot's mask: `kept = (t_h >= 2) & (t_h <= 10)`.
  A factor whose inverse is a whole number is written as a division, as
  the prefix formatter does, and renderer and script share that choice.

### Alternatives considered

**A factor on the axis**, like the SI prefix: every coordinate typed on the
axis (limits, steps, lines, notes, ranges, fits) would need converting in
the renderer, the script and the problem list, and the ticks would not be
round. **On the column reference**, as F10 first suggested: x errors and y
errors would each need the same factor set again, which is easy to forget.
**A derived column on the data source** (`t_h = t / 3600`, used by any
plot): shares a conversion between plots, but is the first step towards
column formulas, which the brief excludes. **A row range** ("rows 100 to
2000"): exact, but not how a figure is read; it can follow if asked for.
**Keeping fits in the file's units** and only drawing them converted: the
parameters would not match the axis they are read against.

### Settled while building it

- `figscribe/convert.py` holds the arithmetic and `figscribe/units.py` the
  commands; the panel and the assistant both call `set_conversion` and
  `set_range`, so neither can change a conversion without its axis and fits.
- **Start values** of a fit that are not held are dropped on a conversion:
  in the old units they would mislead the fit. Held values stay as typed.
- **Panels sharing the axis follow too** (added 2026-11-26), unless they show
  other data against it: each panel's typed numbers are in the unit of its own
  data. So a residual panel follows its fit's plot, while two panels with data
  of their own each follow their own plot, and converting one back undoes just
  that. A panel without data follows only if no panel of the axis shows other
  data. Breaks are one between the panels, so they follow only then. Before,
  only the plot's own panel followed, and residuals below kept the old unit.
  Rejected: all panels or none (two data panels would block each other for
  good), and converting once every plot has the same conversion (the numbers'
  unit cannot be told then: A to h and back would multiply them by 3600).
- **The y axis of a fit's residuals** follows a change of the plot's y unit
  the same way. Residuals are differences, so what is typed there is scaled
  and never shifted.
- **An SI prefix** on the axis (0025) is dropped when the unit's text changes
  (added 2026-11-26): it was chosen for the old unit, and "m" beside a new
  "mV" reads "mmV". It stays when the text does. Panels sharing an axis have
  one formatter, so it goes from all of them or from none, and only once each
  that has one shows the new unit; with two data panels, the first one
  converted reads "mmV", with right numbers, until the second follows.
- **The unit text** follows when the axis showed the old conversion's unit,
  or the axis's own unit when the old setting gave none; taking a
  conversion with a unit back empties the axis's unit, since figscribe does
  not know the file's unit.
- A symlog axis's linear range is scaled with its step, like a width.
- **"Start at 0" is not offered for an Allan deviation** rather than greyed
  out: τ starts at τ0 whatever, so no state of the plot would make the box
  count, and a greying rule needs one (`tests/gui/test_without_effect.py`).
- The script keeps the range as its own mask, `used = (t_h >= 2) & (t_h
  <= 10)`, instead of folding it into `kept`: `kept` also says which rows
  are drawn apart as left out, and those outside the range are not drawn
  at all. The two are joined where the plot is drawn and fitted.

## 0042 — Everyday actions: duplicate, paste a style, one range, copy, show

**Date:** 2026-10-29
**Status:** accepted

### Context

Roadmap U5: five small actions that a scientist reaches for all the time and
that took many clicks or a trip to the file manager. No model field changes,
so the project file stays as it is (no schema bump).

### Decision

- **Duplicate (Ctrl+D) is one action that acts on the selection.** A figure
  is copied as before (F8); a panel is copied with its plots, its fits and
  its insets into the cell to its right, making a column if none is free
  (`add_panel`'s rule, now `_make_room`); plots are copied right after their
  originals, so they are drawn above them. Several chosen plots are one
  undo step. The copy is selected.
  - Every copy gets new ids, and what refers to a copied object follows it:
    an inset its panel, a fit its data, residuals their fit. A reference to
    something that was not copied stays: a fit copied alone fits the same
    data, a panel's fit residuals (in another panel) stay with the original.
  - A copied plot with a label is labelled "… (copy)", or the legend would
    show two entries alike.
  - **Not duplicated:** residuals (add them again from the fit, which keeps
    them tied to one fit), an inset alone (a copy at the same bounds would
    lie exactly on the original and show nothing; the panel's copy takes its
    insets along), a data file, an axis.
- **Copy Style / Paste Style (Ctrl+Alt+C, Ctrl+Alt+V)** keep a *snapshot* of
  the plot, not its id: the source may be changed or deleted before the
  paste, and what was copied is what is pasted. Paste goes to every chosen
  plot as one step, takes what each plot can have (as *Style like* does,
  which is the same code), and does not make an undo step when nothing
  would change. The system clipboard is not used; it has no format for this.
  Plain Ctrl+C and Ctrl+V are left alone: they belong to text fields.
- **Same range in all panels** (the panel's menu in the outline and in the
  preview, x or y) writes the range the panel *shows* into every panel of
  the grid, as fixed limits, also into the panel itself, so that they stay
  equal when the data changes. The range is read from the drawn axis, so an
  automatic or zoomed range works, and a turned axis (first end the higher)
  stays turned. Left out, and named in the status bar: insets, which have a
  range of their own, and panels whose axis has another scale or another
  unit text, where the same numbers would mean something else (since F11,
  panels may show the same column in h and s).
- **Copy Figure (Ctrl+Shift+C)** puts the shown figure on the clipboard as
  PNG and SVG, and as a bitmap for programs that read neither (Office on
  Windows). Both are the bytes *Export* writes: `render.export_bytes`, one
  code path with `export`, so size, resolution and metadata are the same and
  the clipboard cannot show another picture than the file. PDF is not put
  there; no common program reads it from the clipboard on Windows or Linux.
  Which of the formats another program takes depends on the system and the
  program; the tests only read them back from Qt's own clipboard, so
  step 12 of the manual checklist is what shows it.
  **At the end of the program** the clipboard keeps only the bitmap: a
  `QMimeData` made in Python is deleted by Qt after Python has shut down,
  which crashed every process on exit (found when Python crash reports piled
  up during the test runs). `gui/clipboard.release` swaps it for Qt's own
  image data on `aboutToQuit`; the tests do the same after each test. The
  SVG therefore does not outlive the program.
- **Show in Finder / Explorer / file manager** on a data file in the outline
  selects the file where the system can: `open -R` on macOS, `explorer
  /select,` on Windows, with the standard library's `subprocess`; elsewhere
  the folder is opened through Qt. A file that is not there says so and
  points to *Locate file…* in the data bar. No new dependency.

### Alternatives considered

**A separate Duplicate for each kind of object**: three menu entries and
three shortcuts for one idea. **Storing the copied style's plot id**: breaks
when the plot is deleted, and pastes a later style than the one copied.
**The same range taken from the model's limits**: an automatic range is
only known after drawing, and a zoom that was not adopted is what the user
sees. **Copying the range into panels of another unit as well**: silently
wrong numbers. **A PDF on the clipboard**: right for Keynote and Pages, but
not for the rest; PNG and SVG cover slides and documents everywhere.


## 0043 — Axis labels in line across panels, and their distance

**Date:** 2026-10-29
**Status:** accepted

### Context

Roadmap F5.9, asked for by the user. In a column of panels the y labels
stagger: each stands as far left as the numbers of its own panel are wide.
Matplotlib has `fig.align_labels()` for it, and `labelpad` for the distance
of a label from the axis.

### Decision

- **`Figure.align_labels`, on by default, also for files saved before.** No
  schema bump and no migration: a saved figure with several panels looks
  different once it is opened (the labels line up), and the CHANGELOG says
  so. The user chose this over "on for new figures only" (2026-10-29); the
  figure's setting turns it off. A figure with one panel is drawn the same
  either way, so its script has no call.
- **Which axes are lined up** is the same set in the renderer and the script
  (`render.figure.aligned_axes`): the panels in the grid, and their right y
  axes with them, so right labels of several rows line up too. Never an
  inset, which is no part of the grid, and never a colour bar's own axes. And,
  without the constrained layout, not a panel that draws a colour bar:
  Matplotlib then splits the panel's grid cell for the bar, the alignment
  counts its rows and columns from zero again and takes the panel for one in
  the first row or column, which pulled its label out of the figure (found by
  a test, with the bar in the second column). With the constrained layout the
  panel keeps its place and is lined up. The renderer always passes the
  list; the script writes plain `fig.align_labels()` when `fig.axes` are
  exactly these (no inset, no colour bar, no panel left out), as a person
  would, and names them otherwise. The plain call itself also ran without
  error with insets, twin axes and colour bars on Matplotlib 3.8.4 and
  3.11; the list is for what gets grouped, not for old versions.
- **`AxisSpec.labelpad`** in pt, at least 0, empty follows the style; on the
  right y axis too. A panel's own distance moves its label alone, also where
  labels are lined up: Matplotlib puts a label at the group's edge minus its
  own distance. The axis form's *Label* section has *Distance (pt)*; it
  cannot be greyed without a label, as the form has no such mechanism, so
  its tooltip says it needs a label, and the script writes the distance only
  with a label.
- The switch is greyed while there are fewer than two panels to line up (a
  rule in `gui/effect.py`, checked against the renderer).

### Alternatives considered

**On only for new figures, off for saved ones** through a schema bump: files
keep their look, but most figures figscribe has made would stay staggered
until someone found the switch. **Dragging a label in the preview**: not
wanted for now. **Aligning insets and colour bars too**: a colour bar's
label would be lined up with a panel's, which is wrong. **Always the
explicit list in the script**: correct, but `fig.align_labels()` is what a
person writes.


## 0044 — Minimum versions that are tested, and a lighter CI

**Date:** 2026-10-29
**Status:** accepted

### Context

`pyproject.toml` said `matplotlib>=3.8`, `numpy>=1.26`, `scipy>=1.11`, but the
CI always installed the newest versions, so no floor had ever been run. Trying
them (a scratch environment with Python 3.11 and `uv pip install
--resolution lowest-direct`, then each version on its own) showed:

- **Matplotlib 3.8** does not run: the renderer calls `axis.minorticks_on()`,
  which exists from 3.9. 3.9.4 runs, but five tests of shared tick labels
  fail there. 3.10.0 has no functional failure; only the pixels of the image
  baselines differ, as they are made with the newest version.
- **NumPy 1.26** fails two tests that read decimal-comma and Windows-encoded
  text files (the `converters` of `np.loadtxt` get bytes there); the same
  call is in the generated script. 2.0 passes.
- **SciPy 1.13** is the first with NumPy 2 support. **PySide6 6.6** is built
  against NumPy 1 and warns that it may crash with NumPy 2; 6.7 does not.

### Decision

- **Floors: `matplotlib>=3.10`, `numpy>=2.0`, `scipy>=1.13`,
  `PySide6>=6.7`.** The first three are what the tests passed at, apart from
  the image baselines. pydantic stays at 2.9, which passed.
- **A CI job `minimum-versions`** installs the lowest allowed version of each
  direct dependency (`uv pip install --resolution lowest-direct`) on Linux
  with Python 3.11 and runs the fast tests, including the GUI tests, without
  the image baselines and the slow sweeps. It is not among the checks the
  branch protection requires, so a new release of a dependency cannot block a
  merge.
- **PySide6 before 6.12 invalidates menus that outlive the action holding
  them.** The GUI tests first failed on 6.7 to 6.11 (four tests and one error,
  "Internal C++ object (QMenu) already deleted"). The C++ menus are not
  deleted: the Python wrapper of a menu goes invalid once the wrapper of the
  action that holds it is gone (`next(a.menu() for a in actions)` does it), and
  the wrappers of that menu's actions with it. Two of the places were tests
  that took a submenu from a temporary action; one was the program: **running
  an entry of a submenu from the command palette (Ctrl+K) raised that error**,
  so "Add Panel", "Add Line or Range" and the like did nothing there.
  `menu_entries` now keeps every menu and action it visits, and each entry
  holds that list; the tests keep the actions they take menus from. With that,
  all 449 fast and all 124 slow GUI tests pass on PySide6 6.7.0 and the fast
  ones on 6.11.0, with the other floors at their lowest. Matplotlib, NumPy,
  SciPy and pydantic had nothing to do with it.
- **The CI is lighter for small changes:** a newer push to a pull request
  cancels the older run (not on develop and main); `setup-python` caches pip;
  a pull request that only changes `plan/`, `docs/` or Markdown files runs the
  required jobs without installing or testing. The jobs still start, because
  the branch protection requires them by name and a workflow skipped as a
  whole would leave them pending.

### Alternatives considered

**`paths-ignore` on the workflow**: simplest, but a pull request that only
changes the plan could then not be merged without bypassing the protection.
**Fixing NumPy 1.26 in the reader and the script** to keep the old floor: more
code, and the script would carry a workaround for a version two years old.
**Floor PySide6 at 6.12**: where the GUI tests first passed, which is also the
newest; the cause turned out to be the wrappers of menus (above), which are
kept now, so there is no reason to make users upgrade.
**A second Python version in the minimum job**: 3.11 is the floor of
`requires-python`; 3.13 runs in the main matrix.

## 0045 — Fewer points drawn: averaged or thinned

**Date:** 2026-11-01
**Status:** accepted

### Context

Roadmap F12, asked for by the user (2026-10-29): show a long measurement with
fewer points. This is not E1.3, which thins the preview alone for speed: here
the figure, the export and the script show the reduced data, and the data
file stays as it is. It is an analysis in the sense of decision 0036 and
computes with the numbers, so it gets rules before code.

### Decision

- **`reduction: Reduction | None`** on line, points and error bar plots,
  like `band` on the error bars. No schema bump: a file without it is
  unreduced. `Reduction.method` is one of four:
  - `mean`: the mean of every `count` rows (at least 2);
  - `median`: the median of every `count` rows;
  - `every`: every `count`-th row, the first of each group, as is;
  - `interval`: the mean over x intervals of `width`, in the x the plot shows,
    for unevenly sampled data.
  `keep_last` (default true) keeps or drops the incomplete last group of the
  first three; `replace_left_out` (default false) is below.
- **The order of the steps**, in the module `figscribe/reduce.py` beside
  `convert.py`, which `plot_data` calls so that the renderer, the fits, the
  code generator and the dialogs all get the same numbers: conversion, x range,
  left-out rows (removed, or replaced), non-finite values, then the reduction.
  A row with a non-finite x, y or error in a column the plot uses is removed.
- **Groups are fixed to rows of the file**: rows 1 to 10, 11 to 20, …
  (`row // count`), also when rows are left out or outside the range, so
  that the groups after a left-out row do not shift. Intervals count from the
  smallest x of the rows in the range (left-out rows included, so that they do
  not move the edges) and are `(x − start) // width`. The incomplete last group
  is the one of the last row of the file, when the number of rows is no
  multiple of `count`.
- **The point of a group** is at the mean x of its rows and the mean (or
  median) of their y. For `every` it is the row itself.
- **Errors.** A mean (`mean`, `interval`) gets the **standard error** if the
  plot has no error column: the standard deviation of the group's measured
  rows (ddof = 1) over √their number, so SciPy's `std` (ddof = 0) over
  √(number − 1). With an error column the errors are **propagated**: √Σσ² over
  the number of rows. x errors are propagated the same; there is no derived x
  error. The **median gets no error bar** (1.2533 · std / √n is a poor
  estimate just where the median is chosen, for data with outliers); `every`
  keeps the row's own errors. A group with one row and no error column, or
  whose rows are all alike, would get an error of 0; it gets none (NaN)
  instead, so that a fit never sees a zero or a NaN as a weight. A line or
  points plot has no error bars to draw, but its fit still uses the derived
  errors.
- **A left-out row** (F2) means a row of the file and is removed before the
  reduction. With `replace_left_out` it is instead replaced by the mean of the
  nearest kept rows before and after it (one of them at the start or end of
  the data), so that its group keeps its number of values. The mean is over
  all of them, the **error counts only the measured rows**: the invented value
  must not make the point look more certain. A row replaced under `every`
  has no error.
- **Fits and residuals use the reduced points**; a plot with derived or propagated errors
  is fitted with `sigma` and `absolute_sigma=True`, as one with an error column
  already is: the errors are uncertainties estimated from the data, so the
  parameters' uncertainties follow from them and χ²ᵣ keeps its meaning. A point
  without an error is **not fitted** (the user, 2026-11-01), and
  "Points fitted" says so; the fit is not made unweighted and no error is
  invented.
- **Clicking a reduced plot.** A drawn point is a group, not a row (the user,
  2026-11-01): "Leave out row …" in the preview and "Find outliers" in the fit
  dialog are disabled while a plot is reduced, with the reason. Rows already
  left out still count, but are not drawn grey, and the points outside a fit
  range are not drawn like left-out ones either. The settings that only style
  them are greyed (rules in `gui/effect.py`, checked against the renderer).
- **Points plots** are reduced like line plots (the user, 2026-11-01).
- **The script** has a section "Fewer points" that reads as written by hand:
  `group = rows // 10`, `scipy.stats.binned_statistic` for the mean, median,
  count and sum of each group (SciPy is already a dependency), `[::10]`-style
  picking for `every`; the reduced columns are named `t_red`, `U_red`,
  `U_err`, and the plots, the fits and the residuals use them. The renderer
  makes the very same calls, so the equivalence test holds them to it.

### Settled while building it

- **Where `plot_data` returns the reduced points**, `PlotData.reduced` says so
  and `rows_kept(left_out)` says which points a fit may use: all of them when
  reduced, else the rows in the range that are not left out. Every user that
  indexed the arrays by row of the file calls it, or a left-out row would
  have raised "row N is left out, but the data has M rows" for a group.
- **A zero standard error is none** (also a propagated error of 0): the
  point is drawn without a bar and not fitted. A fit refuses an error of 0,
  and a NaN is dropped, which is what "not fitted" asks.
- **Rows with a value that is not finite** in a column the plot uses (x, y,
  and the error columns it has) are removed before the groups are made. A
  left-out row is replaced only if its x is finite.
- **Residuals and "Points fitted"** leave out the points without an error,
  as the fit does; the script masks them with `np.isfinite`.
- **A band** still shades the plot's own y error column; a plot with
  derived errors draws bars. An error band follows the reduced points.
- **Intervals** start at the smallest x of the rows in the range, also those
  left out, and are `(x − start) // width`; the script writes the same
  expression, not edges made with `np.arange`, so that no point falls on the
  other side of an edge by a rounding.

### Alternatives considered

**Reducing in the data source** (a derived column): the data file and the
columns it offers would then depend on the plot, and a second plot of the same
column would need a copy. **Groups counted after the left-out rows are
removed**: simpler, but one left-out row would shift every group after it and
make the picture jump. **Weighting a group's mean by its errors**: a different
estimate than "the mean of n rows", and not asked for. **Fitting without
weights when an error is missing**, or **giving such a point the median of the
other errors**: the first loses the meaning of χ²ᵣ for all points, the second
invents an uncertainty. **`pandas.groupby` in the script**: no new dependency
for a few lines.

## 0046 — `hypothesis` for the tests of undo and redo

**Date:** 2026-11-03
**Status:** accepted

### Context

Roadmap B7.2: random sequences of commands, undone and redone, must give
back the project as it was. Written by hand, that is a loop over a seeded
random number generator. When it fails it hands over a sequence of thirty
steps, and finding the two that matter is left to the person. The user
decided (2026-11-03) to add `hypothesis`, after being told this and the
alternative.

### Decision

- **`hypothesis` is a development dependency**: under `[dev]` in
  `pyproject.toml`, with the version it was run at (6.170) as floor, as
  decision 0044 asks. Nothing of it reaches a user: figscribe does not import
  it.
- **One state machine, `tests/commands/test_undo_stress.py`**, drives
  `History` without Qt on the project of `tests/gui/everything.py`. Its rules
  are the commands and the operations of the program, and the fields to set
  are found from the model, so a new field is in the test without anyone
  adding it. After every step the project must save and load to the same
  text, ids stay unique, no panel lies outside its grid and fits and residuals
  still have what they refer to; a refused step changes nothing; every undo
  and redo leads to the state that was recorded when the step was made;
  undoing everything gives the start, redoing everything the end. The same
  test covers the second half of B7.2, "model roundtrips with generated
  projects".
- **Random at the desk, fixed on CI.** With the `CI` variable set (GitHub
  sets it) the sequences are the same each time (`derandomize`), so that a
  pull request is not stopped by a bug found by chance that it did not
  bring. "The same" holds for one version of Hypothesis, of Python and of the
  test: a new release of Hypothesis, or the other Python of the matrix, draws
  other sequences, and a find may then show on any pull request. That is
  accepted: a find is a bug of the program, with its shortest sequence
  attached. Elsewhere the sequences are random and `.hypothesis/` (ignored by
  git) remembers a failure. `FIGSCRIBE_STRESS_EXAMPLES` raises the number of
  sequences (40 by default, a few seconds) for the run before a release, as
  B7 asks.
- **A bug it finds becomes an ordinary test** in `tests/commands/`, written
  from the shrunk sequence, before the fix: the bug then stays covered even
  when the fixed sequences of CI no longer reach it.
- The CI job `minimum-versions` installs `hypothesis` with the other test
  tools, and the test module skips without it (`importorskip`), as B6 does for
  the optional parts.

### Alternatives considered

**Seeded random sequences of our own**: no new dependency, but no shrinking,
no memory of failures, and a smaller range of sequences for the same time.
**Not testing undo at random**: every command has an undo test, but the bugs
that matter come from the order of commands (a redo after a new step, a
macro that fails halfway) and are not found by testing each one alone.

## 0047 — A linear formula for a plot's units

**Date:** 2026-11-03
**Status:** accepted

### Context

Roadmap F13, asked for by the user (2026-11-03). Decision 0041 lets a plot
show a column as `(value − start) × factor`; dividing is a factor, but adding
and subtracting (K to °C) cannot be said, and "another factor" is a
multiplier only. The user asked whether a formula field would break the
concept, and decided the two open points: the start is subtracted first, and
the text is stored.

### Decision

- **`Conversion.formula: str | None`** beside `factor`, on every conversion
  (line, points, error bars, histogram). A file without it is drawn as
  before, so no schema bump. `factor` stays, now with a default of 1, for the
  units of the list and "another factor"; **with a formula it is ignored**,
  and the panel does not show it.
- **Linear in x, rising.** The formula is written in `x` and numbers (`pi`
  too), with `+ - * /`, brackets and functions of numbers; it must be
  `a·x + b` with `a > 0`. The model refuses anything else when the formula is
  set, by reading the syntax tree (`fit.expression.affine`) and not by trying
  values, so `x * x / x`, `abs(x)` or `log(x)` are refused outright with
  the reason and no tolerance to tune. A slope of 0 or below is refused
  because the values would lose or reverse their order, which the plot's
  range, a fit range and an axis would all have to cope with. This is what
  keeps the concept of 0041: errors are only scaled (by the slope), and the
  axis, its marks, the notes, the plot's range and its fits' ranges are
  remapped by an affine map, as they are for a factor. A formula such as
  `log(x)` or `1/x` would need the derivative for the error bars and the
  inverse for the axis: a column formula, which the brief excludes (0036).
  1/T for an Arrhenius plot would be a decision of its own.
- **Order**: the start is subtracted first (`from_start`), the formula is
  applied to what is left, as the factor is.
- **The text is stored**, so the script reads as the person wrote it, in
  Python's spacing and number forms (`x*1e3` becomes `t * 1000.0`). The renderer
  evaluates the text itself (`compile_expression`), and the script writes the
  same operations with `x` replaced by the column, or by `(t - np.nanmin(t))`
  with a start: `T_C = T - 273.15`. The slope and the offset (`convert.linear`)
  are only used where an affine map is needed: the errors, and the remapping
  of axis, marks and ranges (`units._mapping`).
- **Errors** are scaled by the slope and not shifted; the script writes it as a
  division when the slope's inverse is a whole number or a short decimal, so
  `x / 7.5 - 273.15` scales its errors with `dT / 7.5`. The short decimal is
  only for a formula: factors are written as before.
- **An Allan deviation takes a formula that scales τ, not one that shifts
  it.** τ is a duration on a logarithmic axis, and an added or subtracted
  number could move it to zero or below. So the model refuses a conversion there
  whose formula has an offset (`a·x` is fine, `a·x + b` is not), and the
  panel says why. This covers the common case of a series counted in cycles
  (93, 94, 95, … of 2.88 s each) shown in hours: `x * 2.88 / 3600`. The
  renderer and the script scale τ and the range by the slope only, written as
  a division when the slope is one over a short decimal. A change to the
  formula alone (a nested `SetField`) only checks the formula, so the problem
  list says that a shifting formula is not used.
- **The panel** has "a formula" beside "another factor": it starts as what the
  plot does now (`x * 1000` for ms), has rows for the formula and the unit,
  and going back to "another factor" keeps the slope. A conversion with a
  formula is never one of the units of the list, whatever its slope.

- **The problem list judges values as the plot shows them**: the zeros and
  values below zero on a log axis are counted after the conversion, since a
  formula such as `x - 10` can move positive values below zero, and one that
  moves zeros up hides none. This also holds for a factor with *Start at 0*,
  whose smallest value becomes 0. No new image baseline: the drawing is that of
  0041, covered by `converted`, and the formula only changes numbers, which
  `tests/test_convert.py` and the equivalence cases hold to the script.

### Alternatives considered

**Any formula in x** (log, 1/x, powers): the error bars would need the
derivative, the axis the inverse, the order may reverse and values at or
below zero need rules; and it is the first step towards column formulas.
**Storing a factor and an offset** instead of the text: simpler to read back,
but the script would show `* 0.13333333333333333` for `/ 7.5`. **An offset
field beside the factor** ("subtract …"): enough for K to °C, but two fields
to say what one line of text says, and nothing for `(x − 32) / 1.8`.
**Filling `factor` from the formula's slope** when the conversion is made:
the file would hold two values that must agree, and a change to one of them
alone would break that.

## 0048 — The figure's settings by what they are for, and new figures with inward ticks

**Date:** 2026-11-04
**Status:** accepted

### Context

Roadmap U11, the first element: the figure. The user went through its panel
(2026-11-04): *Tick marks point* and *Ticks on all sides* are set for every
figure and were behind *More*, the check box for the panel letters was
separated from its settings by *Export*, and the same two tick settings should
simply be the default. "Line up axis labels", which the proposal had under the
grid, is in *Text* with the labels, and the frame width and the tick widths
and lengths are in a folded section of their own under *Ticks and frame*.

### Decision

- **New figures start with inward ticks on all sides** (`Figure.tick_direction`
  "in", `Figure.ticks_all_sides` True), as most physics journals have them. A
  saved project has both written out (`dumps` writes every field), so it is
  drawn as it was; no schema bump and no migration. A project file that lacks
  them, such as the example, now takes the new defaults. Style sheets and
  `None` still mean "as the style has it". Eleven image baselines changed,
  each looked at.
- **The figure's panel**, top to bottom: *Format* (name, width, height, PNG
  resolution, style sheet), *Text* (font size, units in labels, line up axis labels, panel
  labels with their letters, bold, placement, size and insets right under the
  box, the size captioned "Letter size (pt)"), *Ticks and frame* (the two tick
  settings, open), *Widths and lengths* (frame width and the tick widths and
  lengths, folded), and *Panel layout* (the grid, folded; it was "Layout").
  There is no *More* for the figure: one field is not worth a fold, so the
  style sheet is in *Format*, which sets the base look of the whole figure.
  The names are the user's (*Format*, *Panel layout*, *Ticks and frame*) and
  follow rules the advisor gave for every element: a section says what is in it
  without repeating the header, no section for one or two fields and no *More*
  unless several rare settings are in it, short nouns, the same word with the
  same meaning in every element, a folded section's name says whether to open it,
  a caption makes sense without its section (the search shows rows alone), and
  the groups in the same order everywhere: what it is, what it shows, how it
  looks, the rare. The figure's settings follow the order of `BASIC` instead of the
  model's (`IN_THE_ORDER_OF_BASIC`), and an optional part can show its settings
  in the section of its check box (`INLINE`) instead of a section of its own.
- **The sections stay a column; tabs may come back.** The user asked whether
  tabs would save scrolling and decided on pictures and an independent opinion
  (the advisor): a prototype with four tabs fits the 380 px of the panel with
  each group on one page, but the column is about 800 px tall with the folded
  parts closed, and tabs hide three quarters of the settings, make a hit of
  the search in another tab need special handling, and make the panel change
  shape if they are used for some elements only. The user chose the column for
  every element, to be looked at again after some days of use; tabs can be added
  later without touching the model or a saved file. What would change it: a
  short panel (a laptop) and much switching between groups of one object.

### Alternatives considered

**New defaults only in the start-page layouts and *Add Figure***: smaller, but
a figure made by the assistant, the tests or a script would differ from one
made by hand. **Tabs for the sections**: see above. **All tick and frame
settings in view**: the user asked for two.

### Settled while building it

- **A line under each section.** `theme.py` had always asked for one
  (`QWidget#section { border-bottom }`), but a plain `QWidget` paints no border
  of its stylesheet without `WA_StyledBackground`, so no section was ever
  separated. With the folded *Widths and lengths* and *Panel layout* right under
  *Ticks and frame*, they read as part of it (the user's remark); they are
  separate now, in every panel. The user then asked for every section to fold
  (not only the rare ones): each title has an arrow and folds with a click, the
  rare ones start folded (`COLLAPSED`: *Widths and lengths*, *Panel layout*,
  *More*). What the user folds or opens is kept by kind of object and title,
  so folding *Data* of the error bars does not hide a histogram's, and stays
  so while another object is selected and in the search; it is kept while the
  program runs, not between two runs (nothing is written to `QSettings`). The
  titles are 14 px: 13 was too small and 16 too large, and the user asked for
  the size of the figure's name in the outline (13 px, semi-bold, which looks
  as large as 14 px in a button); the object's own title is 17 px, so that the
  order of weight stays.
- The sweep over every field relied on a single pixel (a grey stretch of a line
  in a small inset at 72 dpi, which the new ticks hid); the test project's
  plot has a wider line. The rule tests judge on plain ticks, as they were
  written: a line on the second layer and a tick mark at the frame differ by one
  pixel.

## 0049 — The panel's settings by what they are for

**Date:** 2026-11-05
**Status:** accepted

### Context

Roadmap U11, the second element, after the figure (0048). A panel had *Panel*
(title, a box for a right y axis, a box for the grid lines), *Axes* (a card for
each axis), *Position* (its cell), *Legend* and *More*, which held the six
settings of the grid and the title size. The grid's box was far from its
settings, the right y axis had a box in one section and a card in another, and
"Position" meant the cell in one place and the dragged legend in another. The
advisor reviewed a first proposal; the user chose the order and the names.

### Decision

Top to bottom, for the rules of 0048:
- **Title and axes**, open: the *Title* and *Title size* first (the user's
  choice; the advisor would have had the axes first), then the cards of the X
  and Y axes, the box *Right y axis* and, once it is on, the card of that axis
  right after it. A box and a card in one place, not two.
- **Grid**, open and before the legend (the user's choice): the box *Grid
  lines* and under it its five settings; the rules that grey them out while the
  grid is off were there already. The minor grid lines of F5.10 will go under
  it.
- **Legend**, open: visible, location, *Position (dragged)* (the user's
  name), frame, *Columns of entries* (the figure's *Panel layout* has columns
  of a grid), font size.
- **Place in layout**, folded: the cell of the panel in the figure's grid;
  for an inset **Place in panel**, folded: the panel it is in and its bounds.
- No *More*. The sections of a panel are open or folded like those of every
  other element, and what the user folds is remembered per kind of object.

The code: the nested sections of a panel (*Legend*, *Place in panel*) are placed
by `ORDER` like the others, `BASIC["Axes"]` holds the grid and the title size so
that they are not sent to *More*, `_axis_links` can build the cards in two
turns, and two captions are set for the legend (`CAPTIONS`).

### Alternatives considered

**The axes before the title** (the advisor): people open a panel for its axes,
and the title is often empty in a paper. **The grid's details folded under the
box**: a shorter column, but the box would then be out of reach without
unfolding. **The legend's rare settings folded**: not asked for; the legend
stays whole.

## 0050 — The axis form by what its settings are for

**Date:** 2026-11-05
**Status:** accepted

### Context

Roadmap U11, the third element: the form that opens when a panel's axis is
chosen (x, y, right y). It had five sections: *Label* (label, unit, distance,
show values in), *Range* (scale, from … to, linear within ±), *Major ticks*,
*Minor ticks* (one row) and *Text size* (two rows, one for the label and one
for the numbers). The advisor gave an opinion, and the user chose the names.

### Decision

Three sections, all open, no *More*:
- **Label**: label, unit, *Show values in* (the user's choice, since it changes
  the unit text, kHz), *Label size (pt)* and *Label distance (pt)* ("Distance
  (pt)" alone did not say from what).
- **Scale** (the user's choice; it was *Range*): *Type* (linear, logarithmic,
  symmetric log; the row was called *Scale* and would have shared its name with
  its section), *From … to*, *Linear within ±* for a symmetric log axis, and
  *Number size (pt)*. The user's point: the numbers along an axis are what one
  takes for its scale, so their size belongs here and not among the ticks.
- **Ticks**: *Major ticks* with a row below it that says what it takes,
  *Distance* for "every …" and *Values* for "at these values" (it had no
  caption, so the search could not find it), *Tick labels*, and *Minor ticks*
  with its count. One section for both kinds, so the captions carry the
  difference (before: *Placed* twice).

*Text size* is gone, as a section of two rows: *Label size* is in *Label* and
*Number size* in *Scale*.

Also fixed, a bug of 0048's fold memory: the axis form was built under the
kind of the object selected before it, so a section folded on an axis came
back open after another selection. An axis and a selection of several plots
now have their own kinds.

### Alternatives considered

**The numbers' size among the ticks** (the advisor's first order, and the
proposal): the user expected it with the scale. **Two sections for the ticks**:
*Minor ticks* was a section of one row. **Names** *Numbers and range* (clear,
but hides linear or log) and *Scale and numbers*. **The row *Scale* inside the
section *Scale***: renamed *Type*, as the user chose, though *Label* has the
same doubling. **Show values in under *Scale*** (it divides the numbers by a
power of ten): kept with the unit, which it also changes.

The older decisions (0006, 0025) name the old sections; they are not rewritten.

## 0051 — The settings of a line, points and error bar plot by what they are for

**Date:** 2026-11-05
**Status:** accepted

### Context

Roadmap U11, the fourth element, for the three plots that draw data against x
and y. They had *Data* (the columns, the unit of each axis, the range and the
box for fewer points, up to 20 rows), *Look*, *Legend* (one field), a section
of its own for each switched-on box, and *More*, which held the marker size,
the line widths, the box for an error band, the look of the left-out points,
*Visible* and the drawing order. The advisor reviewed it; the user chose the
rest.

### Decision

Top to bottom:
- **Label and data**, open: *Legend entry* (it was *Label*, which in the axis
  form means the axis label), the y axis, x, y, and for error bars the x and y
  errors.
- **Units and rows**, open (the user's choice): *x in* and *y in* with their
  rows, *Use only x* and the box *Fewer points* with its settings right under
  it. The rows of the two conversions say *x:* and *y:* (the user's choice),
  as both can be on.
- **Look**, open: color, marker, *Marker size*, line style, *Line width* (for
  points: color, edge color, marker, marker size), so that a pair is together.
- **Error bars** (only for them), open: cap size, *Error bar width* and the box
  *Error band* with its color and opacity under it (*Band color*, *Band
  opacity*).
- **Left-out points**, folded: the look of the rows left out, which only counts
  once rows are.
- **More**, folded, three rarely used settings: opacity, *Visible* (the outline
  has the eye) and the drawing order (the context menu has *Bring to front*).

The names are the user's. The panel opens longer than it did, about 1000
instead of 770 pixels, since the marker size and the line widths are in view.

The code: the sections of a plot are kept per kind (`PLOT_SECTIONS`), because
`SECTIONS` is by field name for every kind and would have moved histograms, the
Allan deviation, fits and notes before their turn; `BASIC` lists every shown
field of the three kinds in order (`IN_THE_ORDER_OF_BASIC`), and the boxes
`band` and `reduction` show their settings under them (`INLINE`). A test holds
the sections of the other kinds as they are.

### Alternatives considered

**Keeping *Legend* for the label**: a section of one field. **A section of its
own for *Fewer points* settings**: far from its box. **Units and rows folded**:
the user uses them often. **Left-out points in *More***: five fields that only
count once rows are left out.

## 0052 — Data paths that follow the project file

**Date:** 2026-11-05
**Status:** accepted

### Context

Roadmap B9, raised by a lab user (2026-11-04: "the absolute path is used; one
relative to the figscribe file would be better") and checked the same day.
Decision 0007 stored a data file's path relative to the project's folder only
where the file lies below it. Three things followed: a file in a neighbouring or
parent folder was stored by its whole path, a file imported before the first save
had no folder to be relative to and kept its whole path after saving, and *Save
As* into another folder left the relative paths as they were, so every data file
was "missing" from the new place.

### Decision

- **A path is relative to the project's folder, with `..` where the file is not
  below it** (`io/files.stored_path`, by `os.path.relpath`, forward slashes). It
  is absolute where a relative path would run through the root of the file
  system: another drive on Windows (`commonpath` raises `ValueError`, as the
  script does already, `codegen/script._relative`) or another volume such as
  `/Volumes/USB`, which `../../../../Volumes/USB` would not survive a move of
  the project to, where the whole path would. A project and its data can
  otherwise be moved or shared together, wherever they lie in the tree.
- **Saving re-bases the paths.** `Document.save` writes each source's path as
  it must be for the folder it is saved to (`io/files.rebase_path`): at *Save
  As* into another folder and at the first save, so the data is found from the
  new place and a path that was whole can now be relative. The model changes only
  once the file is written, so a failed save leaves it as it was. Saving in the
  same folder changes nothing.
- **Not a command, so not an undo step** (the plan proposed commands; the user
  agreed to this instead, 2026-11-04). A path says where a file lies seen from
  where the project is; it is not an edit of the figure. As a command, undo after
  a save would point the data back at the old folder. The cost: undoing the
  removal of a data file after a *Save As* elsewhere restores that file's old
  path, which then shows as missing, and *Locate file…* repairs it.
- A project that has an absolute path still opens, and is made relative when it
  is saved elsewhere. A folder copied by hand keeps working, as before.

### Alternatives considered

**Absolute paths for files outside the folder** (decision 0007): they survive no
move or sharing. **A command that sets the paths before saving**: see above.
**Paths relative to the file's own folder or the user's home**: neither says
anything a relative path from the project does not.

Decision 0007 is not rewritten; this changes its rule "relative when below".

## 0053 — A gallery of examples made by one script

### Context

`examples/` held one project, the Gaussian scan, which the start page offered
as "Open the example". A tool for figures is understood by looking at figures:
the user asked for a broad selection, not tied to their own field, with
generated data only (real data are not to be shipped), set up to play with the
settings (the raw readings as a thin grey line and the means on top, say), on
the start page, so that one sees what can be made. Opus' list of twelve was
taken as it came.

### Decision

- **Twelve examples** (fourteen since 2026-11-26: *Up to the zinc point* for
  broken axes and *An infrared spectrum* for a reversed axis, an open frame and
  a decimal comma), each a folder in `examples/` with its data, its
  `.figscribe` project and a `thumbnail.png`: the Gaussian scan, a noisy sensor
  (reduced points over the raw line), an RC discharge, a freezing plateau
  (a formula for °C, a second axis), a resonance, a diode's current (symmetric
  log), a growth curve, a calibration, a distribution, clock stability (Allan
  deviation), a beam profile (color mesh, `.npz`) and a paper figure (two
  figures of one project). Each has an own point to make and uses settings a
  user would otherwise not find.
- **Data are synthetic with a fixed seed.** `examples/make.py` writes every
  data file, project and thumbnail except the hand-made Gaussian scan's
  project, whose thumbnail it makes too. It patches `uuid.uuid4` while it runs,
  so a rerun gives the same bytes; CSV files are written with `\n` on every
  platform. A test (`slow`) runs it into a temporary folder and compares with
  what is committed, fit results only approximately (a library may differ in
  the last digits).
- **`examples/index.json`** lists folder, project file, title and one
  sentence each, in the order of the start page. The gallery
  (`figscribe.examples`) reads it; nothing else is searched for.
- **Thumbnails** are PNGs of exactly 520 × 340 pixels (the figure's export
  fitted and padded with white), under 80 KB each; all twelve folders together
  stay under 1 MB. A test holds both limits.
- **Pillow** pads the thumbnails in `examples/make.py`, and so does its test; it
  is not a new dependency: Matplotlib requires it, and the program itself does
  not import it.
- **Packaging:** the wheel carries `examples/` as `figscribe/examples`
  (`force-include`), so an installed figscribe has the gallery too.
- **The start page** shows a tile for each, thumbnail, title and sentence. A
  click asks for a folder and opens a *copy* in it (`<folder>/<name>`), so the
  bundled files, which may be read-only inside a package, stay as they are and
  the user's changes land where they can find them. A copy that is there
  already is opened, not overwritten. Declining the folder opens nothing.
- **Every example is held by tests:** it loads with no missing reference, draws,
  its fits have converged, its data paths are relative, and its script
  reproduces the drawing (`tests/codegen/test_equivalence.py`).

### Alternatives considered

**Real measurements**: the user does not want to ship them, and they are not
needed to show what the program does. **Generating the data when the tile is
clicked**: the user could not look at the CSV that the script reads, which is
half of the point. **Opening the bundled project in place**: it fails in a
read-only installation and lets *Save* write into the package. **Thumbnails
drawn at start**: twelve figures of a few hundred points each take seconds the
start page should not wait for. **A series of spectra**: waits for the waterfall
of task F4.6.

## 0054 — Saving writes a temporary file and keeps the last version

### Context

`Document.save` used `Path.write_text`, which truncates the file before it
writes. A failure partway (a full disk, a network share that went away) left a
half-written project, and the saved one was gone. Roadmap E2 asked for an
atomic write and a `.bak`; B7.4 found that a plain `os.replace` would also
overwrite a file the user had made read-only, which saving has always refused.

### Decision

`figscribe.io.files.write_atomically(path, text)`:
- the text goes to a hidden temporary file next to the target (same drive, so
  that `os.replace` is atomic), is flushed and `fsync`ed, and then replaces the
  target; on any failure the temporary file is removed and the target is as it
  was;
- the version being replaced is first copied to `<name>.figscribe.bak`, one
  generation only; a first save has none;
- a target that exists and may not be written is refused with the
  `PermissionError` that `write_text` gave, before anything is written;
- the mode of the existing file is kept; a new file gets the mode of any new
  file (the umask applies, which `tempfile.mkstemp` would not do);
- a folder that takes no new file but a project that may be written (B7.4 ran
  the window on one) still saves, in place as before and without a backup;
  a backup that cannot be written does not stop the save;
- a link to the project stays a link: the real file is replaced;
- the text is written as UTF-8 with LF on every platform (it was the platform's
  line end before), so a project reads the same where it is sent.

`*.figscribe.bak` is in `.gitignore`. Autosave and the recovery file of E2 are
not part of this decision.

### Alternatives considered

**`.bak` kept only after a successful write**: the copy comes before the
replace on purpose, so that a failed replace leaves both. **Several
generations of backups**: more files in the user's folder, and the undo history
and version control are for that. **A backup folder in the user's settings**:
the user would not find it next to the project.

## 0055 — The toolbar's adding buttons show what they make and give way to icons

### Context

*Data*, *Figure*, *Panel*, *Plot* and *Note* in the toolbar all carried the
same plus, *Fit* the curve that is also the mark of the start page, and a
reference line or a shaded range could not be added from the toolbar at all.
The user asked (2026-11-04, U12) for one scheme, with room for the *Function*
of F15. Measured: the bar already pushed buttons into the » menu below about
808 px, and two more flat buttons made it 918 px, so a flat row of eight hides
the very things U12 wants found.

### Decision

- Each adding button carries the glyph of what it makes (the one the outline
  uses): *Data* the file, *Figure* the frame, *Panel* two frames, *Plot* the
  line, *Fit* the curve, *Note* the arrow, *Reference* a band beside a dashed
  line. No plus. The start page's button shows the application's icon, not the
  curve, so that *Fit* has it for itself.
- Grouped by level, as the figure is built: *Data*, *Figure*, *Panel* (what
  holds), a separator, then *Plot*, *Fit*, *Note*, *Reference* (what goes into
  a panel).
- *Plot*, *Panel* and *Reference* are alike: a click opens a menu, with the
  arrow in the same place (a split button, tried first, draws its arrow apart
  from the others). *Plot*'s menu has *Add Plot…* first (Ctrl+Shift+P as
  before), then the kinds, which are also *Insert > Add Plot As*; a kind opens
  the dialog on it when the data can make it, on the usual one when not. The
  entries of the three menus have pictures too: the side of a new panel, a
  vertical or horizontal line or range, the kind of plot.
- *Reference* opens *Insert > Add Reference*: vertical and horizontal line,
  shaded x and y range, and later F15's *Function…*. The menu used to be
  called *Add Line or Range*; a name that also covers a theory curve is
  *Reference*.
- The words stay beside the icons as long as all of them fit and go, for the
  buttons that add and for *Assistant* and *Python code*, when the window is
  too narrow (`AdaptiveToolBar`); every button has a tip. Nothing falls into
  the » menu at the smallest window.

### Alternatives considered

**One *Add ▾* button**: the discoverability problem again, one click deeper.
**A flat row of eight with words**: 918 px, and hidden below that. **Icons
only, always**: the words are what a new user reads.

### Changed (2026-11-05, at the user's request)

- *Reference* comes before *Note* in the toolbar: a reference is set up with
  the plot, a note is the last thing put on. (The decision above names the old
  order.)
- The note's picture is a T, the way text is marked in other editors, in the
  toolbar and in the outline; the arrow was a line with nothing to say what it
  was. A *duplicate* picture (two sheets) is new.
- *Insert* lists its entries in the order of the toolbar: *Import Data*, *Add
  Figure* (with *Duplicate Figure* beside it), *Add Panel*, a separator, *Add
  Plot…*, *Add Plot As*, *Add Fit*, *Add Reference*, *Add Note*.
- Every entry of *Insert* has a picture, the submenus (*Add Plot As*, *Add
  Reference*, *Add Panel*) and *Duplicate Figure* too.
- *Add Plot…* stays an entry of its own with Ctrl+Shift+P. Tried and dropped
  (the user, 2026-11-05): leaving it out and putting the key on the *Add Plot
  As* submenu. A native macOS menu draws no key behind a submenu, so the key
  had to be written into the entry's name, which the user did not like.

## 0056 — The command palette also finds what a thing is known as

### Context

Measured on the examples (U12): *shade* found the shaded range, but *band*,
*region*, *highlight*, *interval*, *threshold* and *arrow* found nothing, nor
did *histogram*, *allan*, *heatmap* or *residuals*: the palette matched only the
name an entry has in the menu. A new user looks for what they want to draw, not
for what figscribe calls it.

### Decision

- An `Entry` has `keywords`, other words for it that are searched but not
  shown. `palette.KEYWORDS` holds them by the entry's text, for the menu actions
  (kinds of plot, fit, note, lines and ranges, panels, data, figure) and for
  settings that go by other names (*Fewer points*: downsample, average;
  *Error band*: ribbon; *Arrow to*: pointer …).
- The order is: the text starts with the first word, then the words are in the
  name or where it is found, then only a keyword matches. So *band* gives
  *Error band* before *Shaded x range*.
- `tests/gui/test_find_words.py` has, for every kind of element, words to try and the
  entry that must come up, and fails when an example uses a kind that has no
  words, so a new element has to be made findable. The window's
  `palette_entries()` is what the palette and the test both read.
- The empty property panel says, under what to select, that Ctrl+K (⌘K on a
  Mac) finds an action or a setting by what it is called or does.

### Alternatives considered

**Renaming the menu entries to the commonest word**: there is no single one
(*band*, *region* and *range* are all used). **A thesaurus or fuzzy matching**:
a dependency or a guess for what a short list does. **Only the property
panel's search**: it knows only the selection, and nothing is selected when
a person looks for something to add.

## 0057 — A note's arrow is set by right-clicking the figure

### Context

`Annotation.arrow_to` was a pair of numbers typed in the property panel, in
the note's own coordinates; *Add Note…* did not offer an arrow and the tip
could not be dragged. The user could not find how to make the arrow that the
*freezing plateau* example has (U12).

### Decision

In the preview's context menu:
- **on a note** without an arrow: *Add an arrow*, which points a short way
  toward the middle of the panel (down, for a note in the middle) and selects
  the note; **with** an arrow: *Remove the note's arrow*;
- **elsewhere in the panel of the selected note**: *Point the note's arrow
  here*, as one undo step, in the note's coordinates (data or panel fractions)
  rounded to five digits. Not offered in another panel, where the coordinates
  would not mean the same.

The typed field stays, and its tip says how to do it by clicking. Dragging the
tip, or a handle on it, is not done: a right-click needs no new kind of
dragging in the preview and works the same as the lines and ranges.

### Alternatives considered

**A drag handle on the tip**: the most direct, but a new interaction in the
preview, with its own hit test, cursor and undo; kept for later if the
right-click is not enough. **A check box in *Add Note…***: asks before the note
is placed, when the place is not yet known.

## 0058 — The settings of a panel's axes are found without opening the axis

### Context

The last gap of U12: the examples use log and symlog axes, limits and ticks,
but Ctrl+K found none of them. The axis form's rows are short ("Type",
"From"), so *log*, *limits* and *ticks* matched nothing, and the form exists
only while an axis is selected; with the panel or a plot selected, the axes are
cards (buttons), not rows, so the palette had nothing to list.

### Decision

- `axisform.axis_settings(spec)` lists the (section, caption) of the rows the form
  shows for an axis, in order, leaving out those that wait for another
  setting (*Linear within ±* for a symmetric log axis only; *Distance*, *Values*
  and *Tick labels* for the matching way of setting the ticks).
  `tests/gui/test_axis_search.py` compares it with the real form for four kinds
  of axis, so the list cannot drift from the form.
- With a panel, one of its plots or one of its axes selected,
  `MainWindow.palette_entries()` adds those settings for each axis of the panel
  (x, y and, if there, the right y), as "Setting · x axis · Scale"; running
  one selects the axis and goes to the setting. With an axis selected, its own are
  the form's rows as before, and only the other axes are added.
- `palette.AXIS_KEYWORDS` has the other words by (section, caption): *log*,
  *symlog*, *limits*, *xlim*, *range*, *ticks*, *spacing*, *prefix*, *labelpad* and so on.
- `PropertyPanel.settings()` no longer lists a row of the axis form that waits for
  another setting (`AxisForm.waiting`), which `reveal` could not have focused.
  Rows hidden by the search stay listed: the palette must find a setting the
  search has hidden.

### Alternatives considered

**Switching to the axis form on a click in the panel's cards only**: leaves
the palette blind. **Building the axis form off-screen to read its rows**:
more code to keep a hidden widget tree for a list of nine names. **Offering the
hidden rows**: they would take the person to a form where the field is not.

## 0059 — A fit with no point left is not drawn, and the script says so

### Context

Fit a plot, then narrow its x range (or the fit's own range) to one that keeps
no row. The renderer drew no curve, and the residuals' empty `errorbar` still
moved the residual panel's limits; the script ran `curve_fit` again on nothing
and stopped ("`ydata` must not be empty"). It was the same gap that decision 0045's
follow-up closed for the statistics of a reduced plot (B7.1), found by the
equivalence test and kept as a strict `xfail` until now.

### Decision

- `fit.fitted_points(shown, left_out, fit_range)` is the one rule for the points
  a fit runs on: in the plot's range and the fit's range, not left out, with a
  finite x, y and error. `refit`, `residuals`, the renderer's curve and
  residuals and the script all use it; before, each had its own copy, and they
  differed (the curve looked only at the plot's range, so a fit range that
  kept no row still drew it when the curve was to go beyond it).
- With none left, the renderer draws no curve and no residual points, and the
  script (`Script._points_to_fit`, when the data is at hand) has no model
  function, no `curve_fit`, no curve and no residuals, and says in a comment
  "has no point left to run on". Without the data nothing changes, but every
  caller of `generate` passes it (the code drawer, the export, the CLI when the
  files are there, the assistant's tool).
- The problem list says it too, at the fit: "no point is left to fit, because of
  the ranges, the rows left out or values that are not finite, so the fit is
  not drawn" (`validate._nothing_to_fit`, with the data; not for a fit that was
  not run yet, nor when the data cannot be read or a left-out row is not there,
  which are said elsewhere).
- The residual panel then holds only its zero line, on limits Matplotlib
  chooses for an empty panel (0 to 1), so the line lies on the frame: a state
  to leave, not one to look good. A residual panel that drew an empty
  `errorbar` had other limits, which a script cannot say without drawing it.
- `tests/codegen/test_equivalence.py` runs three ways to reach it, through the
  pixel equivalence test: the plot's range narrowed (plain and reduced), the
  fit range narrowed with the curve over it and beyond it, and every row left
  out.

### Alternatives considered

**A check at run time in the script** (`if x_fit.size:` around the fit, the
curve and the residuals): indents three places of a script that should read
as a person wrote it, for a case the generator already knows. **Refusing the
range**: the user may narrow it on the way to another one; the figure shows
nothing meanwhile, as for a plot without rows.

## 0060 — The settings of a note, a reference line and a shaded range

**Date:** 2026-11-05
**Status:** accepted (2026-11-05, after the user had looked at it). Built while
the user was away (they asked for something to look at, to change afterwards).
The layouts are the advisor's (Opus) proposal; the advisor did not see the built
result.

### Context

Roadmap U11, the next elements. A note had *Data* (only the y axis), *Look*
(text, colors, position, arrow, size) and a *More* with the coordinate system,
which its position depends on. A reference line and a shaded range had *Data*,
*Look*, *Legend* (one field) and *More*. The rules of 0048 and 0051 say: no
section of one field, a name that says what is in it, what it is before how it
looks.

### Decision

- **Note**: *Text* (text, font size, color, background), *Place* (position,
  *Position in*, *Arrow to*, y axis), and the folded *More* (label, opacity,
  *Visible*, drawing order). *Position in* is no longer in *More*: the position
  is read in it.
- **Reference line**: *Label and data* (*Legend entry*, direction, at, y axis),
  *Look* (color, line style, line width), *More* (opacity, *Visible*, order).
- **Shaded range**: *Label and data* (*Legend entry*, direction, from, to, y
  axis), *Look* (color, opacity), *More* with only *Visible* and the order: two
  fields, kept so that *More* is the same everywhere.
- The label of a note stays in *More*: no legend shows a note, but the outline
  names it after the label.
- The code: `ELEMENT_SECTIONS` by kind, beside `PLOT_SECTIONS`; `BASIC` lists the
  fields in order. `tests/gui/test_element_sections.py` holds the layouts.

### Alternatives considered

**Keeping *Legend* for the label**: a section of one field (0051).
**Hiding a note's label**: it names the note in the outline.

## 0061 — The settings of a fit and its residuals

**Date:** 2026-11-05
**Status:** accepted (2026-11-05, after the user had looked at it). Built while
the user was away. The layout is the advisor's (Opus) proposal; the advisor did
not see the built result.

### Context

Roadmap U11. A fit had *Data* (the y axis and what it is fitted to, with the
result card under it), *Look*, *Legend* (one field) and *More*, where the
setting that draws the points outside the fit range like left-out ones was
hidden with the opacity. Residuals had *Data*, *Look* and a *More* with the
whole zero line (a box and three settings) next to *Visible* and the order.

### Decision

- **Fit**: *Label and data* (*Legend entry*, *Fitted to*, y axis), with the
  result card right under it, *Look* (color, line style, line width, *Curve
  over all the data*, *Points outside the range like left out*: both say how
  the fit is drawn), *More* (opacity, *Visible*, order).
- **Residuals**: *Label and data* (*Fitted to*, y axis), *Look* (color, marker,
  size, line style, line width), *Zero line* (the box and, right under it, its
  color, width and style), *More* (label, opacity, *Visible*, order).

### Alternatives considered

**The zero line in *Look***: four fields of another thing. **A section for the
result card**: the card is not a form. **Moving the model and start values into
the panel**: the fit dialog ("Change the fit…") is where they are edited.

## 0062 — The settings of a histogram, an Allan deviation, an image and a color mesh

**Date:** 2026-11-05
**Status:** accepted (2026-11-05, after the user had looked at it; the two boxes
stay for now, to be looked at in the application). Built while the user was away.
The layout is the advisor's (Opus) proposal, which I changed in one place: the
color bar's *Visible* stays (the coverage test needs every field in the panel),
so an image shows two boxes, *Color bar* and *Color bar shown*.

### Context

Roadmap U11, the last kinds of plot. They had *Data* (up to eight fields, the
units and the range among them), *Look* with a few settings, *Legend* (one
field) and *More*, which held the marker size and line width of the Allan
deviation, and for an image the extent, the first row and the pixel shape. An
image and a mesh had the box *Color bar* in *Look* **and** a section *Color bar*
with *Visible* and *Label*.

### Decision

- **Histogram**: *Label and data* (*Legend entry*, y axis, the values, the bins,
  *Normalize to density*: they say what is counted), *Units and rows* (*x in*,
  *Use only values*), *Look* (color, style), *More*.
- **Allan deviation**: *Label and data* (entry, y axis, values, what they are,
  sample interval, times, which τ), *Units and rows*, *Look* (color, marker,
  *Marker size*, line style, *Line width*, error bars: pairs together, as in
  0051), *More*.
- **Image and color mesh**: *Label and data* (y axis, the data; for the mesh also
  x and y), *Look* (color map, scale, lowest and highest value, and the box
  *Color bar* with its settings right under it, as for *Grid* and *Error band*;
  the label is called *Color bar label*, the check box *Color bar shown*, since
  neither is the legend's), and for an image the folded *Pixel grid* (extent,
  first row at, pixel shape); *More* (label, opacity, *Visible*, order).
- The two kinds of *Color bar* section are one. *Visible* of the color bar stays
  (it hides the bar and keeps the label); the coverage test (U1) needs every
  field to be in the panel.

### Alternatives considered

**Leaving the extent and the pixel shape in *More***: three settings that
change what the picture is, with the opacity. **Dropping the color bar's
*Visible***: a field of the model would have no place.

## 0063 — Unsaved work is written to a recovery file and offered after a crash

**Date:** 2026-11-05
**Status:** accepted (2026-11-05, after the user had looked at it). Built while
the user was away; the roadmap's E2 asked for it and named no choices, so these
were mine.

### Context

Saving is atomic since 0054, so a crash during a save loses nothing. A crash
between two saves still loses everything done since the last one (E2).

### Decision

- Every minute, if the project has unsaved changes, the window writes it to
  `<project>.figscribe.autosave` next to the project file (a temporary file
  replaced atomically, so the recovery file is whole too). An untitled project
  goes to `recovery/untitled.figscribe.autosave` in the program's data folder,
  its data paths made absolute so it can be opened from anywhere.
- A save (the window sees the project clean), a close, and a *yes* to "Discard
the unsaved changes?" (New, Open) remove the file; the user who discards the
  changes on purpose does not want them back. A folder that
  takes no file is no error: the work goes on, without the safety net.
- A file left behind means a session ended without either. Opening that project
  asks "figscribe found unsaved changes to *name* from *time* … Recover them?":
  yes opens the recovered work as a project with unsaved changes (undo starts
  empty), no removes the file. A recovery file older than the project file was
  left by a session that saved after it and is removed without asking. At the
  start with no file named, the work of an untitled project is offered.
- The interval, the suffix and the folder are in `gui/recovery.py` (the folder of an untitled
  project is asked of the system when needed, not when the module is imported,
  since the application has no name yet then); the
  timer is `MainWindow._autosave_timer`, so a test can drive `autosave()`.

### Alternatives considered

**A hidden file (`.name.autosave`)**: it would be found by nobody; a visible one
tells a person who looks in the folder what happened. **The data folder for every
project**: the work of a project on a USB stick would be on another computer.
**A shorter interval or after every change**: the project is a text file of a few
hundred kB at most, but a write on every drag would be noticed; a minute loses
little. **Keeping the undo stack**: not in any file format the program has.

## 0064 — An Allan deviation can be fitted

**Date:** 2026-11-05
**Status:** accepted (2026-11-05, after the user had looked at it). Built while
the user was away. The two `[decide]` points of F14 were taken as the roadmap
proposed them; the advisor (Opus) agreed with using the proposed defaults.

### Context

Roadmap F14 (found by the user, 2026-11-03): *Fit…* did not offer an Allan
deviation, and `add_fit` said "a allan plot cannot be fitted". White frequency
noise is a straight line of slope −1/2 on the log-log plot, and the noise types
of a stability plot add up (σ² = a/τ + b + c·τ).

### Decision

- **One place for the points** (as 0045 did for a reduced plot):
  `allan.allan_points` gives τ (in the shown unit), σ_y(τ) and the error
  σ/√(N − 2m), and the renderer, `plot_data`, the fit dialog, `refit`, the
  residuals and the script all use them. `plot_data` of an Allan deviation is a
  `PlotData` with `reduced=True`, so no row is left out or out of range (the
  plot's range is applied to the series before τ is computed); a series with
  gaps, which is not drawn, has no points and nothing to fit.
- **`FIT_TARGETS`** (the plots of points and the Allan deviation) is what a fit
  may target; `FITTABLE` stays what has rows to leave out. The dialog says why
  no row can be left out ("each point is computed from the whole series").
- **The fit range** is in τ as shown and stays, so the long τ, which rest on
  few samples, can be left out.
- **The curve** is sampled evenly in log τ when the panel's x axis is
  logarithmic (renderer and script: `np.geomspace`), or the kinks of a model
  that is not a straight line there would show.
- **Weights (as in the roadmap):** the error bars as absolute sigma,
  as for any plot; no error bars, unweighted. A fit in log σ against log τ is
  not offered.
- **Models:** the *Power law* `a * x**b` is predefined (it is F1.6 too), with a
  start value from a straight line on log-log paper; the noise terms are typed
  as an expression (`sqrt(a**2 / x + b**2 + c**2 * x)` works, the fit language
  has `sqrt`).
- **The script** defines τ (`tau`) and the error (`adev_err`) as variables in
  the Allan deviation section when a fit reads them, and that section now comes
  before the fits.

- **Known gaps:** *Points outside the range like left out* does nothing for an
  Allan target; the fit dialog greys it out, the property panel does not (a rule
  of `effect.py` that never lifts would not pass `test_without_effect`, which
  wants the change to show once its condition is met). Named noise-type models
  are not built. The points are computed in the renderer, in the problem list and
  for each fit in the script generator; the code drawer regenerates on every
  change, so a very long series with every τ is slow (E1).

### Alternatives considered

**Fitting in log σ against log τ** (every decade counts alike): a second
weighting to explain; the error bars already give about equal relative errors.
**Named noise-type models** (white, flicker, random walk): easy to add to
`PREDEFINED` once the user says which ones they mean.

## 0065 — TIFF and EPS export, and a transparent background

**Date:** 2026-11-05
**Status:** accepted (2026-11-05, after the user had looked at it). Built while
the user was away.

### Context

Roadmap R3: journals ask for TIFF with LZW compression and often for EPS, and a
figure on a slide wants no white box. The *dpi override at export* of R3 needs a
decision about U2 (a model field or not) and is not built.

### Decision

- `export` writes `.tif`/`.tiff` (Pillow, LZW, at the figure's dpi) and `.eps` as
  well as PDF, SVG and PNG; each is byte-stable (no timestamps). Matplotlib puts
  the time of the export, to the second, and the file's name into an EPS header
  and has no setting for either, so the EPS is written to memory, its
  `%%CreationDate` line is dropped (the DSC allows that) and its title goes with
  the file name; the file is then the same wherever and whenever it is saved. The
  first version of this test passed on a machine where both exports fell in one
  second and failed on Windows CI, where they did not.
  *Export Figure…* and *Export All Figures…* offer them; `.tiff` typed is taken
  as TIFF.
- A TIFF is RGB, without an alpha channel (journals' checkers reject one), unless
  the background is transparent; it is written through Pillow from the rendered PNG.
- `export(..., transparent=True)` leaves out the figure's and the panels'
  backgrounds (PNG, TIFF, SVG; PDF and EPS have none). The window has it as a
  checked item in *File* (*Export with a Transparent Background*), remembered
  between runs, for the dialog and *Export All*. It is not a model field, so
  the generated script is not changed by it (it says nothing about the
  background); the clipboard is not either.

### Alternatives considered

**A check box in the export dialog**: the native file dialog takes none without
giving up the native look. **A field `transparent` on the figure**: it would
travel with the project and the script could say it; worth doing if the user
wants the script to match.


## 0066 — Installers: PyInstaller, one folder, a native wrapper for each system

**Date:** 2026-11-05
**Status:** accepted (the user chose the tool, no signing and the formats).

### Context

Roadmap R4.2. figscribe is installed with `pip` or `pipx` so far, which needs a
Python. The user asked (2026-11-05) for installers for macOS, Windows and Linux
and chose: PyInstaller with a native wrapper, no Apple developer account for
now, no signing on Windows, a `.dmg` for Apple silicon only, a Windows installer
and an AppImage.

### Decision

- **PyInstaller freezes the program into one folder** (not one file: it starts
  faster, and Qt stays a set of libraries that can be replaced, which the LGPL
  of Qt for Python makes worth keeping; this is a consideration, not legal
  advice). `packaging/figscribe.spec`; the start file is
  `packaging/launcher.py`, which calls what the command `figscribe` calls, so
  the frozen program takes the same arguments (`script`, `mcp`, `bench`). It
  is a build tool only: no runtime dependency, listed in
  `packaging/requirements-build.txt` with its version.
- **A wrapper for each system**, made by `packaging/make_installer.py` on that
  system: macOS `figscribe-VERSION-macos-arm64.dmg` (`hdiutil`, the app and a
  link to Applications), Windows `figscribe-VERSION-windows-x64-setup.exe`
  (Inno Setup, per user unless the person chooses otherwise, `.figscribe` opens
  in figscribe), Linux `figscribe-VERSION-linux-x86_64.AppImage` (appimagetool
  1.9.1, its checksum pinned). On Windows a second program, `figscribe-cli.exe`,
  has a console for `script` and `mcp`; the window program has none.
- **Built from the wheel**, in CI, on each system, with Python 3.13, with the
  `chat` and `mcp` extras, so that the assistant works in the installer. The
  Linux build runs on Ubuntu 22.04: a program built on a newer glibc does not
  start on an older one.
- **Tried before it is offered** (`packaging/smoke.py`): the frozen program says
  its version, writes a script from a bundled example that a normal Python
  runs and that draws the figure, and its window starts (without a screen) and
  stays up. Starting alone would not have shown that the examples and the
  fonts were left out.
- **Its own workflow** `installers.yml`: on a pull request that touches the
  packaging (the files stay with the run for a week), on a published release
  (attached to it), and by hand. `release.yml` keeps its name and its rights:
  the PyPI publisher is bound to it and has no write right to the release.
- **Not signed.** The app is ad-hoc signed by PyInstaller, which macOS on Apple
  silicon requires to run it at all; Gatekeeper still asks the person to
  confirm the first start (right-click, *Open*), and Windows shows a SmartScreen
  warning. The README says so. Signing and notarising come with an Apple
  developer account (secrets in the repository); a Windows certificate costs
  money and is not planned.
- **Linux needs the system's `libxcb-cursor0`** (and the usual X libraries) for
  Qt's X11 plugin; an AppImage cannot carry them for every system. The README
  says so.

### Not done yet

Intel Macs (a second build; they use `pip`), Linux on ARM, `.deb` and Flatpak,
a first start's Matplotlib font cache (it takes several seconds the first time
and is written into the person's cache folder), *How to Connect…* naming the
frozen program's path for MCP instead of `figscribe`.

### Changed (2026-11-05, after 0.3.0): a double click on macOS opens the project

The first installer opened figscribe on a double click on a `.figscribe` file
but not the file (found by the user). macOS does not put the name on the command
line: it sends the running program a *file open* event, also when it starts it.
`gui/app.py` has a filter on the application (`FileOpenFilter`, a child of the
window, installed in `main`) that hands the file to `open_dropped`, the
function that opens a dropped project, which asks before discarding unsaved
work and shows an error for a file that is no project. And the app says it
opens `.figscribe` files: `CFBundleDocumentTypes` in its `Info.plist` (the
spec), checked by `smoke.py`, since Finder hands a file only to an app that does.
Windows (a registry entry of the installer) and Linux (the command line, `%f`)
needed neither.

### Changed (2026-11-05, before the release)

- **The installers carry the licenses of what is in them.** They hand on
  binaries of other people's software, and BSD, MIT and Apache ask for their
  notice, the LGPL of Qt for its text, the source and the right to replace the
  library. `packaging/notices.py` writes `THIRD-PARTY-NOTICES.txt` when the
  installer is built, from the packages `figscribe[chat,mcp]` needs in that
  environment (the markers of the system and the extras each requirement asks
  for) and PyInstaller itself (its bootloader is in every installer), so the
  list is the one of that installer on that system and is never committed. It
  reads every license file of a package's metadata, NOTICE files included, and
  **stops the build** when a package has none. Qt for Python (PySide6,
  shiboken6) is one entry: its wheels carry no license text, so the LGPL-3.0
  and the GPL-3.0 it refers to are committed in `packaging/licenses` (from
  gnu.org), with the version, where the source is, and the note that the
  libraries are files that may be replaced; Python's `LICENSE.txt` is taken from
  the interpreter the program is frozen from. The list is not narrowed to what
  PyInstaller took: it names every package that is required and installed, which
  may be a few more than are inside.
- **Where:** in the program's folder as `licenses/` (through the spec, so
  that the macOS app is signed with it: nothing may be added to a signed app),
  and visible beside what the person installs: in the disk image next to the
  app, in the install folder on Windows with the license page of the
  installer (`LICENSE.txt`, ASCII, since Inno Setup reads a text file without a
  mark as ANSI), in `usr/share/doc/figscribe` in the AppImage.
  `smoke.py` fails when they are missing.
- **Not done:** a menu entry or a line in *About* that points to the notices
  (the LGPL asks for a notice that Qt is used; the notices file and the README
  give it, a line in the window would make it prominent). The fonts' license
  (`OFL.txt`) was already next to them, in the wheel and the installers.

### Alternatives considered

**Briefcase**: native formats and signing in one tool, but a stricter layout
and less trodden with scipy and Matplotlib. **One file** (`--onefile`): a single
download, but it unpacks to a temporary folder at each start. **Putting the
installers into `release.yml`**: the publish job would need write rights and a
failing installer would hold back PyPI.


## 0067 — An axis can be drawn backwards, by a flag or by its range

**Date:** 2026-11-20
**Status:** accepted (roadmap F5.2, which asks for no answer; the box sits in
the *Scale* section that decision 0050 arranged, which the user has not seen
with it yet).

### Context

Wavenumbers and binding energies are drawn with the highest value first. A
range typed highest end first already turned an axis around (`limits` says so),
but an automatic range cannot be given ends, so there was no way to reverse it.

### Decision

- `AxisSpec.inverted: bool = False`. An axis runs backwards when the flag is
  set **or** its range is typed highest end first (`render.ticks.reversed_axis`,
  which the renderer, the script and the panel's box all ask). The flag does not
  undo a backwards range.
- The panel's box *Direction › Highest value first* shows `reversed_axis`, so it
  never says "forwards" over a backwards axis. Checking it sets the flag;
  clearing it is one undo step that sets the flag to False and, if the range is
  typed highest end first, writes it lowest end first.
- The renderer calls `axis.set_inverted(True)`, which keeps an automatic range
  automatic and is not a toggle. Not `invert_xaxis()`: panels that share an axis
  would each flip it, and two flagged panels would turn it forward again. The
  script writes the same: a given range with the flag as `set_xlim(high, low)`,
  as a person would, an automatic one as `ax.xaxis.set_inverted(True)`.
- Panels that share an axis share its direction; a later panel's range typed
  lowest end first turns it forward again, in the renderer and in the script
  alike, since both work in the same order.
- No schema bump: the default draws what was drawn, and no released file has the
  field.

### Alternatives considered

**A flag that is the only truth** (clearing it turns a backwards range forward
by itself): the model would have to rewrite ranges at load. **A box bound to the
flag alone**: it lies for an axis reversed by its range, and clearing it does
nothing, a dead control of the kind B8.4 removed. **`invert_xaxis()` in the
script**: reads naturally, but breaks with shared axes.


## 0068 — An open frame: only the left and bottom axis

**Date:** 2026-11-20
**Status:** accepted (roadmap F5.4; the user saw pictures of the open frame and
of the half-done variant on 2026-11-20 and chose it per figure, with the
default as it is).

### Context

Some journals and theses draw only the left and bottom axis. Hiding the top and
right lines alone leaves the tick marks there standing in the empty, since a new
figure has ticks on all sides (decision 0048).

### Decision

- `Figure.open_frame: bool = False`, one choice per figure so that every panel
  matches, as the tick direction and the line widths are. In the *Ticks and
  frame* section, a check box *Open frame*, before *Ticks on all sides*.
- It is four rcParams, set in the one `plt.rcParams.update` the script already
  writes: `axes.spines.top` and `axes.spines.right` off, and `xtick.top` and
  `ytick.right` off, written out so that a style sheet that turns them on
  (`classic`) does not win. Minor ticks follow.
- While the frame is open, *Ticks on all sides* does nothing and is greyed out
  (a rule in `gui/effect.py`, checked against the renderer).
- A panel with a right y axis keeps that axis's line and ticks: the twin's right
  spine is shown again, in the renderer and in the script. Only for an open
  frame; a style sheet that hides the right spine keeps doing so, as before.
- Insets and the panels of residuals are open too, like every panel. The outline
  of a colour bar is its own and stays.
- No schema bump: the default draws what was drawn and no released file has the
  field.
- Not done: offsetting the spines (the other half of roadmap F5.4), a frame per
  panel.

### Alternatives considered

**Hiding the spines alone:** leaves tick marks floating, as the pictures showed.
**A choice per panel:** panels of one figure would differ, which journals do not
want, and a style template sets one look per figure. **Writing
`ax.spines[["top", "right"]].set_visible(False)` in the script:** what a person
often writes, but it needs a loop over the panels and the twin axes; the
rcParams are one line and the script already uses them for the ticks.


## 0069 — Updates: asked for on request, nothing downloaded

**Date:** 2026-11-25
**Status:** accepted (the user chose stage 1 of three: a notice).

### Context

The user asked how hard an updater would be. The installers are not signed
(decision 0066), and the three systems and `pip` replace a program differently.

### Decision

- *Help > Check for Updates…* and `figscribe check-update` ask GitHub for the
  latest release (`/repos/f4ren/figscribe/releases/latest`, which leaves out
  drafts and pre-releases). **Only when the person asks**: figscribe does not go
  online by itself.
- The request carries the program's version in the `User-Agent` and nothing
  about the person or the project. An unauthenticated request is limited to 60 an
  hour per address.
- **Nothing is downloaded or run.** The installed program offers to open the
  release page; with `pip` it names the upgrade command. Only a page of the
  repository is ever opened, whatever the answer says.
- **No new dependency.** The standard library asks. Certificates are checked
  through `truststore` where it is installed, which it is with the `chat` extra
  and so in the installers: Python's own default looks for certificate files a
  frozen program does not have. It is not injected into `ssl`, which the
  assistant's connections use too. Without it, Python's default.
- The installers' smoke test runs `check-update` in the frozen program and fails
  on a certificate that cannot be checked or on a crash, not on a runner being
  refused for asking too often.
- The window waits for the answer, at most about eight seconds, with a wait
  cursor, as *Load models* does in the assistant's settings.

### Alternatives considered

**Downloading and replacing by itself:** the program would fetch and run code
from an unsigned release; a checksum from the same release does not protect
against a taken-over account. It needs signing first. **A check at every start:**
goes online unasked; may come later as a setting that is off. **Qt's network
module:** uses the system's certificates and is already in the installers, but
the command line would then need Qt. **PyPI instead of GitHub:** knows the
versions, not the installers' page.


## 0070 — CI: the slow tests in two jobs of their own

**Date:** 2026-11-25
**Status:** accepted (changes where decision 0028 runs the slow tests).

### Context

The user found CI very slow. A measured run took 14 minutes: the job on Ubuntu
with Python 3.13, which alone ran the slow tests, took 12, every other job 2 to
5; one macOS job also waited 10 minutes for a runner.

### Decision

- Every job of the test matrix runs the fast tests only. The slow tests run in a
  job `slow`, on Ubuntu with Python 3.13 as before, in two parts of about the
  same length, measured on 2026-11-25: `test_every_action.py` (half of the
  time) and all other slow tests. The second part is named by what it leaves
  out, so a new slow test runs without being listed.
- The branch protection is unchanged. It requires `ruff` and the three jobs with
  Python 3.11; the job that ran the slow tests was not among them, and its name
  stays.
- When one part grows much longer than the other, move a file between them.

### Alternatives considered

**A sharding plugin** (`pytest-split`): balances by recorded times, but is a
dependency and a file of times to keep current. **Splitting by test number in a
conftest:** code to maintain for what two paths do. **Fewer macOS jobs on pull
requests:** shortens the wait for a runner, but a failure of one version would
show only after the merge; not done.

## 0071 — Number format per axis, decimal comma per figure

**Date:** 2026-11-26
**Status:** accepted (roadmap F5.1; the user saw pictures of the formats and
chose them on 2026-11-20, the point staying the default). Where the settings
sit, *Number format* and *Decimals* in the axis form's *Scale* (arranged by
decision 0050) and *Decimal comma* in the figure's *Text*, the user has not
seen yet.

### Context

Matplotlib chooses how tick numbers look, and has no setting for a decimal
comma, which German theses and journals ask for.

### Decision

- `AxisSpec.number_format`: `"auto"`, `"fixed"` or `"scientific"`, with
  `AxisSpec.decimals` (0 to 10, default 1). A format applies to the value as
  shown, so with a prefix to the prefixed one. Typed `tick_labels` win.
- `Figure.decimal_comma: bool = False`: every axis and color bar of the figure.
  Not legends, notes, fit results or typed labels, which are text.
- Where figscribe writes a number itself (`render.ticks.tick_text`), the comma
  replaces the point in that text. Where Matplotlib writes it, a subclass of
  `ScalarFormatter` or `LogFormatterSciNotation` replaces it in Matplotlib's
  text, also in the offset at the end of an axis. Inside mathtext the comma is
  written `{,}`, or TeX puts a space after it ("2, 5").
- The script defines `decimal_comma`, `power_of_ten` and these classes, only
  those it uses; renderer and script have the same text, and the equivalence
  test compares them.
- On a log axis spanning less than a decade Matplotlib numbers minor ticks.
  Where figscribe writes the numbers and the user set no major ticks,
  `MinorLogNumbers` writes those same ticks our way; before, they were silenced
  and such an axis could be left without a number, also with a prefix.
- "Fixed" rounds and adds 0 before formatting, so that -0.001 reads 0.0, not
  -0.0. Not Python's `z` format: it needs 3.11, and a script runs without
  figscribe, on 3.10 too.
- Panels that share an axis share its ticks and numbers. A panel without a
  format of its own sets no comma formatter over another's format or typed
  labels. Where a shared axis is not linear, the script writes its ticks after
  every panel has set the scale, because setting it again resets them; the
  renderer places ticks last anyway.
- No schema bump: the defaults draw what was drawn, and no released file has
  the fields.

### Alternatives considered

**`axes.formatter.use_locale` with `locale.setlocale`**: locale names differ
between systems, a machine may lack them, and the script would draw differently
on its reader's computer. **A figure-wide number format, overridable per axis**
(the roadmap's first idea): axes of one figure rarely share a format; the
comma is what a whole document shares. **×10ⁿ once at the axis end** as a
format: *Show values in* already puts the factor into the unit, which physics
journals prefer; not built. **A comma setting per axis**: a figure with both
marks would be a mistake.

## 0072 — A broken axis: one axis with a squeezed scale

**Date:** 2026-11-26
**Status:** accepted in part (roadmap F5.6). The user chose a broken axis, on x
and y, with several breaks, for a measurement far from the rest. Everything
else below was decided at their request and they have not seen it.

### Context

A lab user adds a measurement at the zinc point (419.5 °C) to points near room
temperature. Matplotlib has no broken axis.

### Decision

- `AxisSpec.breaks`: a list of (start, end) in data units, rising and apart;
  those stretches are cut out. No schema bump.
- **One Matplotlib axis** with a "function" scale: linear, except that each
  break takes 2.5 % of the axis; the stretches are to one scale. Plots, the
  right y axis, shared panels, the legend, notes, insets and the preview's
  zoom work as on any axis. What falls into a gap is clipped away, grid lines
  and frame too, and slanted marks stand at the ends. Markers and scatter
  points within a break are taken out, since a clipped marker would still
  reach out of the gap; this happens last, so that they count for the range.
- **No line or band is drawn across a break**: a NaN goes between the points on
  either side. A straight line through a squeezed stretch would show values
  the data do not have. A fit's curve is sampled on each stretch. This holds
  for an Allan deviation too. A break that a typed range does not show, because
  it lies outside the range or around all of it, cuts nothing.
- **What the renderer breaks is the one answer.** Breaks that leave nothing of
  an axis's range, typed or filled by its data, are not drawn, and nothing is
  then cut, hidden or left out of the tick count. The renderer finds this out
  by plotting, and plots a second time where it had guessed otherwise; the
  script takes its answer. The problem list and the axis form do not plot and
  work it out from the typed range or the points, which is approximate.
- **Ticks** are placed one by one: Matplotlib's step over what is shown, each
  stretch getting at least one, none within a break, and automatic ones clear
  of the marks. Typed ticks within a break are left out.
- An **automatic range** is worked out for the squeezed scale and fixed to six
  digits. The gap's width follows from the model's range or the data, not from
  the preview's zoom.
- **Linear x and left y axes only**, no images (a color mesh is fine). The
  history refuses a command that would make a broken axis logarithmic; the
  problem list names it in a file, and the axis is drawn whole.
- **Panels sharing an axis share its breaks**; the panel sets them together.
- **A change of units takes the breaks along**, on every panel sharing the
  axis, while none of them shows other data against it.
- **Ticks are counted over what is shown**, so a step that fits the stretches
  is not refused for the ones cut out.
- The **script** defines `squeezed`, `across_breaks` and `cut_out`. It finds
  the cuts from its own data, but the gap's width, the ticks, an automatic
  range and the stretches of a fit are numbers as drawn for this data, which a
  comment says. Without data it can read, the script draws the axes whole
  and says so.
- Points, reference lines and ranges within a break are not shown, and the
  problem list says how many points. A note placed there is drawn.
- In the GUI: *Scale* has a row per break and *Add a break*, which cuts the
  widest empty stretch of the data; a right click in a panel, or on a panel or
  axis in the outline, offers the same; the search finds it by "break", "gap",
  "skip".

### Alternatives considered

**Separate Matplotlib axes side by side**, as the roadmap expected and as
Matplotlib's examples do: with x and y and several breaks that is a grid of
axes in every panel, each drawing every plot again, and legends, notes, insets,
the right axis, shared panels, label alignment and the preview's picking all
take one panel to be one axes. **A white patch over the gap**: in a
transparent export it is a white bar. **Lines left to cross the gap**: what a
side-by-side drawing does, but here the straight segment on screen is not the
data's. **Each stretch with its own scale** (to magnify the far point): not
asked; the axis would no longer read as one.


## 0073 — Minor grid lines of their own

2026-11-26. Roadmap F5.10.

### Context

A lab user asked for minor grid lines thinner than the major ones, set apart
(2026-11-04). One width, style and color served both.

### Decision

Per panel, beside the grid's settings: `grid_minor_color`,
`grid_minor_linewidth` and `grid_minor_linestyle`, each empty meaning as the
major lines, with one exception the user chose (2026-11-26, from a picture of
both): where *Grid lines at* is "both" and no minor width is given, the minor
lines are **half as thick**, as half of `grid_linewidth` or else of the
style's `grid.linewidth`. Where only minor lines are shown, there is nothing
to set them apart from, and they keep the grid's width.

- Saved figures that show both kinds look different once opened. No schema
  bump: the fields have defaults.
- With "both", the renderer and the script make two `grid()` calls; the script
  writes the half as a number where `grid_linewidth` is given, else as
  `plt.rcParams["grid.linewidth"] / 2`, so it follows the style sheet.
- The fields are greyed while the grid is off or shows only major lines.
- A style sheet that sets `grid.minor.linewidth` of its own (Matplotlib 3.11)
  is overridden by the half; a width typed in the panel is the way to another.

### Alternatives considered

**Equal widths unless set**: saved files unchanged, but the wish would need a
setting in every figure. **A lighter color instead of a thinner line**: was
not asked, and in print a thin line reads better than a pale one.

## 0074 — The fitted curve beyond the data

2026-11-26. Roadmap F1.9.

### Context

A lab user wants the fit drawn over a larger range than the points, to
extrapolate (2026-11-04). `extend_curve` reaches across the data, never
beyond. The user decided, after pictures of the variants: **a fit holds only
for the measured data**. Going beyond them has to be stated, so that one
thinks about it instead of taking it for granted, and the figure should show
which part no points back.

### Decision

- `FitCurve.curve_range`: the curve is drawn from one x to another, in the
  units the plot shows. Typed in the fit dialog (*Draw curve from … to …*) and
  in the panel (*Curve from, to*). A unit conversion moves it with the fit
  range.
- `FitCurve.curve_to_limits` (*To the axis limits*): the curve is drawn across
  the range **typed** on the x axis, of this panel or one sharing it. Ticking
  it is a deliberate step. With an automatic range it does nothing; the box is
  greyed then, and a file that has it ticked is told in the problem list.
- Where the curve leaves the data it is drawn differently, **dashed** by
  default in the curve's color and width. The user wants to switch that off
  and to set that part themselves (2026-11-26): `mark_extrapolated` (*Mark the
  part beyond the data*, on) with `extrapolated_linestyle` (*Line beyond the
  data*), `extrapolated_color` and `extrapolated_linewidth`, the last two
  empty for the curve's. One box switches it off, as for the grid, rather than
  three fields to be set back; the three are greyed while it is off.
- "The data" are the x values the plot shows, fitted or not: between them the
  reader sees the points, so a stretch outside the fit range is not marked,
  and figures with `extend_curve` are drawn as before. The part beyond has no
  legend entry. If it would look like the rest in style, color and width while
  the box is on, the problem list says so.
- Order of the ends: typed axis limits where asked for, else `curve_range`,
  else as before. Given ends win over `extend_curve`. The fit itself, its
  residuals and its range are not touched.
- The curve is sampled at the data's ends too, so the two lines meet; the
  script draws them as two `plot` calls with the same color.
- On a log x axis a curve with given ends is sampled evenly in log x
  (`np.geomspace`). Without given ends it is sampled as before, so saved
  figures are drawn unchanged.
- An automatic axis range follows the curve, and its samples count among the
  axis's values (breaks, the break dialog). The problem list reports a typed
  range that misses the data altogether, and a curve from zero or below on a
  log axis.
- No schema bump: the fields have defaults, and those that are not "off", the
  box and the dashed style, count only where ends are given.

### Alternatives considered

**To the edge of an automatic axis**: decided against (the user, 2026-11-26).
The curve would extrapolate without anyone having asked for how far, and by
as much as whatever else moves the axis. **Only typed numbers, no *To the axis
limits***: the box follows limits that may be widened for other reasons; kept
because the dashed part then shows it. **One open end** (from the data to a
typed x): a third meaning of an empty field; both numbers are typed, as for
the fit range.

## 0075 — Use another file for a data file

2026-11-27. Roadmap E4.

### Context

A lab user "wanted to change the name of the .csv in the template and did not
manage" (2026-11-04). A source's file could only be taken again when it had
changed or gone missing. The user chose the reading "draw the same figure with
a different file" (2026-11-26).

### Decision

*Use another file…* on a data file: in its context menu in *Contents*, in its
panel and in the search (Ctrl+K). One undo step.

- The file is read **the way the old one was**; one that cannot be is refused
  with the settings that were tried. Every source read from the old file goes
  over together (the arrays of an `.npz`), and an array must be there under its
  name.
- **Fits are run again**: a different file under an old fit curve would be a
  wrong figure. A predefined model guesses its start values anew, and where
  that fails tries the ones it had; an own formula starts from those only,
  since nothing can be guessed for it. They change only where the fit
  succeeds; held values and bounds stay. A fit that fails or does not converge is left **not
  fitted**, so it draws nothing, and is named.
- **Left-out rows are taken back in**, with a message: their numbers meant the
  old file.
- Ranges, axis limits, breaks and curve ends are in the data's units and the
  user's; they stay, and the problem list says where they no longer fit.
- **Columns under other names are asked for** (added 2026-11-27: the lab user
  wanted a figure of theirs for other data, whose columns need not be called
  the same). Where plots use a column the new file has under no such name, a
  dialog asks for each which column takes its place, and proposes the one at
  the same position; every plot using it follows, in the same step. A column of
  the same name is never asked about, and without a missing one there is no
  dialog. Cancel cancels the whole change. Columns go by name: a file without a
  header line, and arrays of NumPy files, have none to choose.
- A column given no place (*(not in the new file)*) is listed, as after a new
  version; the change is made anyway.
- **No assistant tool**, as for *Locate file…* (0007): the assistant must not
  point a source at other files on the machine.

### Alternatives considered

**Keep the old fit results** until *Fit again* is pressed, as *Use the new
version* does: for a different file the curve would belong to other data.
**Refuse the swap when a fit fails or a column is missing**: the user could not
then point the plots at the new columns. **Choose the reading options in the
same step**, through the import dialog: not built; a follow-up if files differ
in their separator or header.

## 0076 — A fit follows what it was fitted to

2026-11-27.

### Context

A fit's result is stored. The window and its export draw it, while the
generated script runs `curve_fit` again. Only some changes fitted again: the
units, the x range, left-out rows, the Allan settings and the fit dialog.
After *Use the new version* or *Locate file…*, another column, a reduction,
the y errors switched off, a file read differently, or a fit's range or model
set by the assistant, the window kept the old curve over the new data and the
script drew another one. All of these were so in 0.3.0.

### Decision

One rule, where changes are applied (`Document.push` and the assistant's
workspace), not in each command: **whatever changes what a fit is run on runs
it again in the same undo step** (`refits.fits_follow`).

- What a fit is run on: its model, start values, held values, bounds and
  range; the fields of its plot that decide the points; and the files they are
  in, by their hash and reading options, not their path. Every field of a plot
  and of a fit is listed as one or the other, which a test holds.
- A fit whose result the command sets is left alone, unless a later change in
  the same command alters its inputs again. This is told by what the command
  contains, not by whether the value changed.
- A fit is run again from the start values it has, which may have been typed;
  a predefined model is guessed only where that fails. Where the model is
  another, the guess goes first. Start values set by the same command are the
  only ones tried. An own formula starts from its values only. They change only
  where a fit succeeds. (A unit change drops the start values of a fit with a
  result, as before, since they are in the old units: 0041. For an own formula
  that means ones; a follow-up.)
- A fit that cannot be run or does not converge is left **not fitted**: it
  draws nothing, and the problem list says so. The change itself is kept. The
  commands that refused before (units, x range) still do, but not for a fit
  that has no result and could not be fitted before the edit either.
- Where a fit's inputs change while its files cannot be read, it is left not
  fitted too: no result is better than one of other inputs.
- A fit without a result is tried again whenever its inputs or the path of its
  file change, so it fills in once what was wrong is put right. That includes
  one added without a result, when its plot's data changes. A file put back at
  the same place outside figscribe changes nothing it is told of; the problem
  list still names the fit.
- A project saved with an old result stays as it is until something its fit
  uses changes, or *Fit again with the current data* is pressed.

### Alternatives considered

**Fit again in each command that needs it**: what was there, and each new
setting or way in could forget it. **Only say that a fit is old**: the window
and the script would still disagree. **Check every fit when a project is
opened**: changes a file without being asked.

## 0077 — A fit that did not converge is drawn nowhere; own formulas keep their start values

2026-11-27. Roadmap B10, items 1 to 4.

### Context

Where `curve_fit` gives up, the stored parameters are the start values. The
window drew a curve from them, while the script, which runs the same
`curve_fit`, stopped with an error. A unit change dropped an own formula's
start values, so it started from ones.

### Decision

- A result that did not converge is **drawn nowhere**: not the curve, not its
  residuals, in the window and in the script alike (`FitCurve.drawn_result`).
  This covers every way it gets there, saved projects included. The result card
  keeps its warning and the problem list says that no curve is drawn.
- **One rule for every fit run again on its own** (an edit, the rule of 0076,
  *Use another file…*; `fit.keeps`): the result is kept only if it converged.
  An own formula must also have its parameters decided by the data as much as
  before, since from start values of before the change curve_fit may stop where
  it started. A predefined model need not: strongly dependent parameters, such
  as a polynomial's in kelvin, have no uncertainties though the curve fits.
  Otherwise the fit is left not fitted. *Fit again* and the fit dialog keep
  what they get, with the card's warning: the user asked.
- **A unit change keeps an own formula's start values** (the user, 2026-11-27,
  taking the recommendation): nothing can be guessed for it. Where it may not
  be kept after the change, it is left not fitted; the unit change is never
  refused for it. A predefined model drops the start values it can guess anew,
  as before (0041), with a result or without, and also where it then cannot be
  fitted: they are in the old units. Held ones stay; undo brings all back.
- Breaks are converted **panel by panel**, like the range typed on an axis,
  also beside data in other units; so where each panel of a shared axis holds
  one dataset, converting them all converts every break (0072 kept them while
  any panel showed other data). **Not solved:** a panel that holds two
  datasets itself, or none, keeps its range and breaks, and where it is the
  first of the panels sharing the axis its breaks are drawn. Which unit the
  typed numbers are in cannot be told from the model.
- The fit dialog keeps every stored number it shows rounded, unless its text
  is changed.

### Alternatives considered

**Draw a fit that gave up, marked as such**: the script cannot draw it without
code that no person would write. **Convert a formula's start values**: not
possible for a formula in general.

## 0078 — Draw a function

2026-11-27. Roadmap F15.

### Context

Suggested by the user (2026-11-03): a theory curve beside the data, or on an
Allan plot the line of slope −1/2 for white noise. A fit curve is such a curve,
but needs data and a fit.

### Decision

Agreed with the user (2026-11-27, as recommended):
- **A new artist `FunctionPlot`**: a formula in x in the safe language of own
  fit formulas, a value for every other name (a field each in the panel;
  numbers may stand in the formula too), a color, line style and width, a
  legend entry. *Insert > Add Reference > Function…*, a panel's context menus,
  the search, and the assistant.
- **It is not fitted.** *Fit…* with an own formula does that.
- **Where:** its own range if typed, else the x range typed on the axis, else
  that of the data on it; worked out from the model, never from what is on the
  axes so far. Without any, the problem list asks for one.
- **It moves no limits of a panel that shows data**, whatever it reaches and
  wherever it stands in the order of drawing: the line is added as it is
  (`add_artist`; `plot(scaley=False)` does not hold, as the next plot scales to
  it after all). A panel of functions alone is scaled by them. An axis with no
  data of its own beside data on the other is scaled by the function alone: y
  for a right axis or a panel below sharing x, x for a panel that shares only y.
- It has **a color of its own** (black), taking none of the color cycle, so
  adding one recolors no plot.
- Sampled as a fit curve: evenly in log x on a log axis, on each stretch of a
  broken one, no line across a break.
- **The formula is in the numbers the axes show.** A unit change cannot
  rewrite it; a range typed for the function moves with the axis.
- A formula that cannot be read opens with the file, draws nothing and is
  listed. Changing it keeps the values of names that remain, in one step.
- "The data" are the points the plots use ("Use only values"), a color mesh's
  or image's x, and for residuals their data's.
- The script defines a function per formula from the checked tree, never from
  the text, named after its legend entry and ending in `_function`, so that it
  takes no name the script needs, and calls it with the numbers. Where the
  formula divides or takes powers, the numbers are made NumPy's, so that 1 / 0
  is inf as drawn and no error.
- A new kind with defaults: no schema bump.

### Alternatives considered

**Named constants only** or **numbers in the formula only**: both are allowed.
**Extending the axes to a typed range**: not done, the user agreed that a
function moves no limits; the axis limits can be typed.

---

## 0079 — Excel and LibreOffice Calc files (F7.3)

2026-11-27. Accepted (the user: more formats now, Excel and Calc, "build it" to
the proposal).

### Context

Lab data often lives in spreadsheets, some columns computed from raw ones.
Saving each as CSV first is a step that is forgotten, and the copy goes stale.

### Decision

- `.xlsx` (and `.xlsm`), `.ods` and the old `.xls` are read as they are.
- **A new dependency, `python-calamine` (>= 0.5.4, MIT)**, a binding of the Rust
  library calamine: one compiled package without dependencies of its own that
  reads all three, with wheels for every Python and system figscribe supports,
  and its license in it for the installers' notices. A fixed dependency, so that
  a spreadsheet opens wherever figscribe is installed. 0.5.4 is the first with
  wheels for Python 3.14.
- Hidden sheets are listed after the others and chart sheets not at all; a
  name used twice gets its column letter; a plotted column with text is listed
  among the problems.
- **A source is one sheet**, with the row of the column names and rows skipped
  below it, as for CSV; rows are numbered as the spreadsheet numbers them. The
  table starts at the first column with something in it. A column without a
  name is called after its letter. Wholly empty rows are left out.
- **A column is made into numbers when it is used**, so that notes and dates in
  other columns do no harm. An empty cell is a gap. Text that reads as a number
  with the file's decimal mark is that number. Any other text, TRUE and FALSE,
  and a date or time are refused, naming the cell; date axes are not decided
  (F5.5).
- **A formula's stored result is read**, as saved by the program that wrote the
  file; nothing is calculated again. A formula error (`#DIV/0!`) and a formula
  without a stored result read as empty cells, which the library does not tell
  apart; the import dialog says how many empty cells a column has.
- **The script reads the file itself** with `python-calamine` and two short
  functions of its own, and says that it needs the package.
- The hash is of the whole file, so saving the workbook again, with a change on
  another sheet too, is a changed file.
- A new kind of source with defaults: no schema bump.

### Alternatives considered

**pandas** `read_excel`: better known, but large, and it needs a reader package
per format besides. **openpyxl and odfpy**: two packages, no `.xls`, and odfpy
is slow. **An optional extra** or **"save as CSV"**: the user wants the files
to open. **Converting to CSV on import**: the script and the figure would no
longer follow the file that is edited.

---

## 0080 — Licenses of Rust code in the installers

2026-11-27. Accepted (the user: do what needs no question before 0.4).

### Context

Wheels with compiled Rust code (python-calamine; since 0.3.0 pydantic-core,
rpds-py, jiter and cryptography through the extras) carry the license of the
Python package alone. The libraries compiled in, 168 of them, ask for theirs to
go along. The wheels list them in a CycloneDX file with their licenses and
authors, but without their license files or copyright lines.

### Decision

`packaging/notices.py` reads those lists when an installer is built: each crate
with its version, authors, address of its source and the license taken (the
most permissive offered, MIT first), followed by the standard texts from the
SPDX license list, kept in `packaging/licenses/spdx`. A crate without a license,
or with one that has no text there, stops the build.

The lists also name C libraries. Those are decided one by one
(`notices.PARTS`), since a list may name what is not shipped: Pillow's names
libimagequant (GPL) and FriBiDi (LGPL), neither of which is in its wheels, and
the installer test fails if either is collected. PyInstaller did collect
FriBiDi from the Linux build machine; the spec now leaves it out. OpenSSL (in
cryptography) and
libXau (in Pillow's wheels) were named by no file and are added. A part not
decided yet stops the build.

### Alternatives considered

**Downloading every crate while building** to copy its own license file with
the copyright lines: the build would depend on a second package index; the
source address is given instead. If more is ever asked for, this is the next
step. **cargo-about or similar**: needs the sources and a Rust toolchain.

---

## 0081 — HDF5 files (F7.1)

2026-11-28. Accepted (the user: HDF5 next; `h5py` built in, "as recommended").

### Context

HDF5 is in the brief's first version and what many instruments and lab programs
write. The model had a source kind for it without a reader. An HDF5 file is not
a table but a tree of groups and datasets, so what a data source is had to be
settled.

### Decision

- **A new dependency, `h5py` (>= 3.15.0, BSD-3-Clause)**, which needs only
  NumPy and brings the HDF5 library, with wheels for every Python and system
  figscribe supports. A fixed dependency, as for spreadsheets (0079), not the
  optional extra the roadmap proposed. 3.15.0 is the first with wheels for
  Python 3.14.
- **A source is one entry of the file**: a group, whose one-dimensional
  datasets of numbers are its columns; a table of records (compound dataset),
  whose number fields are; a one-dimensional dataset, which is one column; or a
  two-dimensional dataset, read by column number.
- **The datasets of a group need not be of one length**: a spectrum often sits
  beside a time series. Plotting two columns of different length says so, as
  for any plot; such a group cannot be taken as one table for an image.
- **Numbers are integers and floating-point values.** Text, true and false,
  named values (enumerations), complex numbers and dates are no columns, and
  the import says what was left out and why.
- **Only what the file holds is read.** Refused: external links, virtual
  datasets and external storage. The hash does not cover their values, and read
  from the hashed bytes in memory HDF5 resolves an external link within the
  same bytes and fills a virtual dataset with zeros, silently.
- **The bytes hashed are the bytes read**, as for the other formats, so the
  whole file is held in memory; only the plotted datasets are decompressed.
  Very large files are left to E1.
- Units come from a dataset's `units` or `unit` attribute. Scale and offset
  attributes, as netCDF writes them, are not applied.
- The script reads the same datasets with `h5py`, from the bytes it has hashed:
  opened by its path, a file that a measuring program still holds open is
  refused for its lock, though figscribe reads it.
- Whether a dataset can be read is told from its filters, without reading it,
  so that a large file lists quickly.

### Alternatives considered

**An optional extra `figscribe[hdf5]`**: a file that opens on one computer and
not on the next. **Choosing single datasets one by one**, each a source: a run
with ten channels would be ten imports. **Opening the file by its path** after
hashing it: saves memory, but figure and hash could come from different
versions of a file that a measurement is still writing.

## 0082 — Date and time axes (F5.5)

2026-11-28. Accepted for what the user chose: a date and time axis, switched
per plot to the time since the start; ISO text, date cells of spreadsheets and
the timestamps of NumPy and HDF5 files; time zones not converted. The rest is
the proposal this is built with.

### Context

Logged data carries timestamps. Until now a date cell of a spreadsheet was
refused, a CSV file with dates could not be read at all, and a NumPy array of
`datetime64` was silently read as large integers.

### Decision

- **A source records which columns are times** (`time_columns`, by index),
  found on import, so that the model alone says what an axis shows and a script
  can be written without the file. No schema bump: without the field nothing
  changes.
- **What counts as a time:** ISO text, `YYYY-MM-DD` with an optional time of
  day after `T` or a blank; date and date-time cells of a spreadsheet;
  `datetime64` in NumPy and HDF5 files. A column is a time column when every
  filled cell is a time. Empty cells are missing values.
- **Time zones are cut off, not converted** (`+01:00`, `Z`): a time is read as
  written. NumPy alone would convert to UTC without a word. A series across a
  change to summer time then repeats or skips an hour.
- **A time of day without a date, and a duration cell**, stay refused: a
  column of numbers, such as the seconds since the start, says what is meant.
- **Times stay `datetime64[us]`** from the reader to the plot, and the script
  reads and plots them as a person would.
- **A converted time column counts from its start**: the existing choices s,
  min, h and days then always start at the earliest time, and the result is a
  column of numbers for which everything works as before.
- **An unconverted time column makes its axis a date axis.** Limits and ranges
  are stored as days since 1970-01-01, as Matplotlib counts them, and typed as
  dates. Tick labels are numbers only (`2026-11-01`, `12:00`): month names
  would follow the system's language in the window but not in the script.
- **On a date axis:** lines, points, error bars, reference lines, ranges and
  notes. Listed as a problem, pointing to the time since the start: fits and
  residuals, functions, histograms of times, reduced points, broken axes,
  logarithmic scale, errors of a time, images and color meshes, and times and
  numbers on one axis.
- **The times of an Allan deviation** may be a time column.

### Alternatives considered

**Seconds since 1970 as plain numbers** all the way: no code would see a new
type, but the script would convert there and back, and a column of times would
look like any other. **Fits on a date axis**, in days since 1970: the
parameters would mean nothing and the fit would be badly conditioned; a fit in
the time since the start of the plot can follow if asked for.

## 0083 — Baseline, smoothing, normalising and peaks (F10)

2026-11-28. Accepted for what the user chose: all four, as proposed to them
(a baseline fitted in x ranges they give, a moving average or Savitzky–Golay,
normalising to a maximum or an area, peaks marked with their x; a fixed order;
fits on the processed values). The rest is the proposal this is built with.
Two steps: smoothing and normalising first, then the baseline and the peaks.

### Context

Roadmap F10: light analysis when plotting measurements, judged by decision
0036 — standard figures of many fields, a few lines of NumPy and SciPy in the
script, settings on a plot with nothing computed stored.

### Decision

- **Settings of a line, points or error bar plot**; the data file stays
  untouched. One module, `figscribe/process.py`, which `plot_data` calls, so
  that the renderer, the fits, the dialogs and the script compute the same.
- **Order:** unit conversion, x range, rows left out and not finite, then
  baseline, smoothing, normalising, and then fewer points (0045).
- **Rows.** Smoothing and normalising use the rows that are measured: in the
  range, not left out, x and y finite. Smoothing runs over these in the order
  of the file; the other rows keep their values. A window and Savitzky–Golay
  count points, so they assume evenly spaced data.
- **Smoothing:** `scipy.signal.savgol_filter` (its default ends), or
  `scipy.ndimage.uniform_filter1d` with the ends continued. The window is odd,
  at least 3 and at most the number of rows used.
- **Errors** stay as they are when smoothed, and are scaled with the values
  when normalised. Neighbours of a smoothed series are no longer independent,
  so a fit to it is listed as a problem: its uncertainties and χ²ᵣ say nothing.
- **Normalising** divides by the maximum, or by the area under the points
  (trapezoids, x sorted). It is a setting of its own, shown beside *y in*, since
  it comes after the baseline. The unit leaves the y axis's label, and typed
  limits and marks on the axis are converted along, as for a unit (0041).
- **On date axes** smoothing and the maximum work; an area over dates, like the
  baseline and the peaks, needs the time since the start.
- **Baseline:** a constant, a straight line or a polynomial of degree 2 to 9,
  fitted by least squares (`numpy.polynomial.Polynomial.fit`, which scales x)
  to the measured points in the x ranges given, all of them without ranges, and
  subtracted from every value. y errors stay: the uncertainty of the curve is
  not added. The ranges follow the x unit; a change of the y unit moves the axis
  by its factor only, since an offset is subtracted with the curve.
- **Peaks** change no value. `scipy.signal.find_peaks` runs over the points the
  plot draws; the prominence is in the y unit shown (a tenth of the span unless
  given, and it follows the unit), the distance counts points, as that function
  does. Each peak gets its x above it with a short line, or a triangle; the
  automatic y range gets room for the labels. No peaks on date axes.
- **A change that cannot be computed** (a window longer than the data, nothing
  above zero to normalise to) is refused with the reason; taking a setting off
  never is. A plot that can no longer be computed, as after a new version of
  its file, is not drawn, nor are its fits, and is listed; the preview and the
  script leave out the same.
- **Where a change of units moves normalised values** (the x unit under an
  area, a unit with an offset) the y axis follows. A unit typed on the y axis
  does not come back when normalising ends, as with a unit conversion.

### Alternatives considered

**Normalising as a choice of the unit conversion:** it would run before the
baseline, against the wrong maximum. **Smoothed curves as plots of their own**
that refer to another plot: one more kind of plot, while a second plot of the
same columns shows raw and smoothed data already. **Propagating errors through
the filter:** the points stay correlated, which a fit cannot be told.

---

## 0084 — The AppImage: no GNU readline, and its system libraries named

2026-11-29. Accepted (found while preparing 0.4, roadmap R9; confirmed by the
user 2026-11-30).

### Context

PyInstaller takes into the AppImage not only Python and the wheels but also
libraries of the Linux build machine, 81 of them (Qt's, GTK's for its GTK
theme, and those they load). No notice named them (0080 covers Rust code only).
One is GNU readline, under the GPL-3.0, collected for Python's `readline`
module, which figscribe does not use. The AppImage of 0.3.0 contains it; the
disk image for macOS, where that module uses the system's libedit, does not.

### Decision

The `readline` module and library are left out of every installer, and the
installer test fails if they are collected. `packaging/notices.py` appends to
the AppImage's notices each Ubuntu package that provides a library, with the
license figscribe takes it under, the address of its source, its copyright
file and the license texts that file refers to. The packages are listed one by
one (`SYSTEM_PACKAGES`); a library of a package not listed stops the build.

The source is pointed to (Ubuntu's, on Launchpad), not shipped with the
release. The LGPL-3.0 and the MPL-1.1 allow another server; the older LGPL asks
for the source from the same place or a written offer. So the libraries that
are "LGPL 2 or later" are taken under version 3, and cairo, which is "LGPL-2.1
or MPL-1.1", under the MPL. Whoever distributes stays responsible for the source
being available. This is a reading of the licenses, not legal advice.

### Alternatives considered

**Leaving the system libraries out** of the AppImage and taking the host's: it
would ask users to install them, and what is missing on which distribution
cannot be tried here. **Dropping Qt's GTK theme**, which brings about twenty of
them: it changes how the window looks on GNOME, for no license reason. **The
license names from the copyright files alone:** many have no machine-readable
form.

Not covered: the small program in front of the AppImage (the AppImage project's
runtime), which no list here names.

## 0085 — The installed program keeps Matplotlib's list of fonts

2026-11-30. Accepted (the user asked for a faster start before 0.4 is
released).

### Context

The macOS app took eleven seconds from opening to its window, at every start.
Almost nine of them were `system_profiler SPFontsDataType`, which Matplotlib
runs to list the system's fonts when it has no list yet. PyInstaller gives
Matplotlib an empty temporary folder at every start, because a program unpacked
anew each time (PyInstaller's single file) would find paths in the list that no
longer exist.

### Decision

The installed program (`packaging/launcher.py`) points Matplotlib at a folder
of its own in the user's cache, one for each version. figscribe is a folder, not
a single file, and the list names Matplotlib's own fonts relative to
Matplotlib, so it survives a moved app and an AppImage, which is mounted
somewhere else at every start. Matplotlib makes the list again when a font file
in it is gone. If the folder cannot be made, the temporary one stays.

Not Matplotlib's usual folder: a `matplotlibrc` there would change what
figscribe draws.

A font installed meanwhile is found after the next update of figscribe, or
after the folder is deleted. figscribe has no setting for the font; this
matters only to a style sheet that names one.

The first start after installing or updating still takes as long as before,
without a window to show for it.
