"""The start page and the layouts it starts from."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QRectF, QSettings
from PySide6.QtWidgets import QLabel

from figscribe.commands import SetField
from figscribe.examples import bundled_example
from figscribe.gui import Document, MainWindow
from figscribe.gui.app import create_window
from figscribe.gui.start import panel_boxes
from figscribe.model import validate_references
from figscribe.render import render
from figscribe.templates import TEMPLATES, template


@pytest.mark.parametrize("key", [t.key for t in TEMPLATES])
def test_every_template_draws(key: str) -> None:
    project = Document().project
    project.figures = [template(key).build()]
    assert validate_references(project) == []
    figure = project.figures[0]
    fig = render(figure, Document(project).data)
    width, height = fig.get_size_inches()
    assert width * 25.4 == pytest.approx(figure.width_mm)
    assert height * 25.4 == pytest.approx(figure.height_mm)
    assert len(fig.axes) == len(figure.axes)


def test_templates_say_their_size() -> None:
    for candidate in TEMPLATES:
        figure = candidate.build()
        assert candidate.detail.startswith(
            f"{figure.width_mm:g} × {figure.height_mm:g} mm"
        )
    with pytest.raises(KeyError):
        template("poster")


def test_thumbnails_follow_the_grid_ratios() -> None:
    top, bottom = panel_boxes(template("residuals").build(), QRectF(0, 0, 100, 106))
    assert top.width() == bottom.width() == 100
    assert top.height() == pytest.approx(3 * bottom.height())
    left, right = panel_boxes(template("side-by-side").build(), QRectF(0, 0, 106, 50))
    assert left.right() < right.left()


def test_the_example_ships_with_figscribe() -> None:
    assert (bundled_example() / "scan.figscribe").is_file()
    assert (bundled_example() / "scan.csv").is_file()


@pytest.fixture
def window(qtbot, tmp_path: Path) -> MainWindow:
    win = create_window([])
    qtbot.addWidget(win)
    win.ask = lambda title, question: True
    win.examples_dir = tmp_path / "examples"
    win.choose_example_folder = lambda: tmp_path / "examples"
    win.errors = []
    win.show_error = lambda title, exc: win.errors.append((title, str(exc)))
    return win


def test_starting_without_a_file_shows_the_start_page(window: MainWindow) -> None:
    assert window.on_start_page
    assert window.toolbar.isHidden()
    assert window.contents_dock.isHidden() and window.properties_dock.isHidden()
    assert window.start.back.isHidden()
    assert window.start.recent_rows == []


def test_a_layout_starts_a_new_project(window: MainWindow) -> None:
    window.start.template_tiles["residuals"].click()
    assert not window.on_start_page
    assert not window.toolbar.isHidden()
    figure = window.document.figure
    assert (figure.width_mm, figure.height_mm) == (85, 80)
    assert len(figure.axes) == 2
    assert window.document.history.is_clean


def test_a_layout_asks_before_replacing_changes(window: MainWindow) -> None:
    window.new_project()
    window.document.push(_rename(window.document, "Changed"))
    window.show_start()
    window.ask = lambda title, question: False
    window.start.template_tiles["single"].click()
    assert window.document.figure.name == "Changed"
    assert window.on_start_page


def test_the_example_is_copied_and_opened(window: MainWindow) -> None:
    window.start.example_tiles["gaussian-scan"].click()
    copy = window.examples_dir / "gaussian-scan" / "scan.figscribe"
    assert window.document.path == copy
    assert window.document.data is not None and window.preview.error is None

    # A second time opens the same copy, with the user's changes.
    window.document.push(_rename(window.document, "Mine"))
    window.save()
    window.show_start()
    window.start.example_tiles["gaussian-scan"].click()
    assert window.document.figure.name == "Mine"


def test_try_an_example_says_how_many_there_are(window: MainWindow) -> None:
    from figscribe.examples import gallery

    said = [w.text() for w in window.start.try_examples.findChildren(QLabel)]
    assert f"{len(gallery())} figures to open and change" in said


def test_every_example_has_a_tile_that_opens_a_copy(window: MainWindow) -> None:
    from figscribe.examples import gallery

    assert set(window.start.example_tiles) == {e.folder for e in gallery()}
    assert len(window.start.example_tiles) >= 14
    for example in gallery():
        window.show_start()
        window.start.example_tiles[example.folder].click()
        copy = window.examples_dir / example.folder / example.project
        assert window.document.path == copy and window.preview.error is None, (
            example.folder
        )
        assert not window.document.data_states()  # its data came with it
    assert window.errors == []


def test_declining_the_folder_opens_nothing(window: MainWindow) -> None:
    window.choose_example_folder = lambda: None
    window.start.example_tiles["noisy-sensor"].click()
    assert window.on_start_page
    assert not (window.examples_dir / "noisy-sensor").exists()


def test_back_returns_to_the_open_project(window: MainWindow, example: Path) -> None:
    window.open_path(example)
    window.home_action.trigger()
    assert window.on_start_page
    assert window.start.back.text() == "Back to scan"
    window.start.back.click()
    assert not window.on_start_page
    assert window.document.path == example


def test_dropped_data_starts_a_project(window: MainWindow, example: Path) -> None:
    window.run_dialog = lambda dialog: False  # cancelled
    window.start.files_dropped.emit([example.parent / "scan.csv"])
    assert window.on_start_page

    window.run_dialog = lambda dialog: True
    window.start.files_dropped.emit([example.parent / "scan.csv"])
    assert not window.on_start_page
    assert len(window.document.project.sources) == 1
    assert len(window.document.figure.axes) == 1


def test_a_dropped_project_opens(window: MainWindow, example: Path) -> None:
    window.start.files_dropped.emit([example])
    assert window.document.path == example
    assert not window.on_start_page


def test_recent_projects_are_remembered(qtbot, tmp_path: Path, example: Path) -> None:
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings=settings)
    qtbot.addWidget(win)
    win.ask = lambda title, question: True
    win.open_path(example)
    saved = tmp_path / "other.figscribe"
    win._save_to(saved)  # what "Save as" does with the chosen file
    assert win.recent == [saved.resolve(), example.resolve()]

    win.show_start()
    assert len(win.start.recent_rows) == 2
    saved.unlink()
    win.show_start()
    assert len(win.start.recent_rows) == 1  # missing files are left out
    win.new_project()
    win.show_start()
    win.start.recent_rows[0].click()
    assert win.document.path == example.resolve()


def _rename(document: Document, name: str) -> SetField:
    return SetField(document.figure.id, ("name",), name)


def test_recent_projects_come_before_the_layouts_and_the_examples(
    qtbot, window: MainWindow, example: Path
) -> None:
    """What a returning user wants first; a new user has none, and the page
    then looks as it did."""
    from PySide6.QtWidgets import QLabel

    window.show()
    start = window.start
    window.resize(1280, 1000)
    start.set_recent([example])
    qtbot.wait(50)  # the layout is made when the events come

    def top(text: str) -> int:
        heading = next(
            w for w in start.findChildren(QLabel) if w.text().startswith(text)
        )
        return heading.mapTo(start.widget(), heading.rect().topLeft()).y()

    assert top("Recent") < top("Start from a layout") < top("Examples")
    start.set_recent([])
    qtbot.waitUntil(
        lambda: not [w for w in start.findChildren(QLabel) if w.text() == "Recent"]
    )


def test_try_an_example_scrolls_to_the_gallery(qtbot, window: MainWindow) -> None:
    window.resize(1280, 700)
    window.show()
    start = window.start
    qtbot.wait(50)
    assert start.verticalScrollBar().value() == 0
    start.try_examples.click()
    qtbot.waitUntil(lambda: start.verticalScrollBar().value() > 0)
    heading = start.examples_heading
    top = heading.mapTo(start.viewport(), heading.rect().topLeft()).y()
    assert 0 <= top < 120  # the heading is at the top, not out of sight
    assert start.example_tiles["gaussian-scan"].isVisible()


def test_how_it_works_opens_the_guide(window: MainWindow, monkeypatch) -> None:
    from PySide6.QtGui import QDesktopServices

    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url))
    window.start.how_it_works.click()
    assert opened[0].toString().endswith("#getting-started")
    window.start.docs_requested.emit()  # the header's link goes to the README
    assert opened[1].toString().endswith("#readme")


def test_the_first_steps_come_in_the_order_try_read_ask(window: MainWindow) -> None:
    start = window.start
    window.show()
    tiles = [start.try_examples, start.how_it_works]
    tops = [t.mapTo(start.widget(), t.rect().topLeft()).y() for t in tiles]
    assert tops == sorted(tops)
    assert (
        start.how_it_works.mapTo(
            start.widget(), start.how_it_works.rect().topLeft()
        ).y()
        < start.drop_zone.mapTo(start.widget(), start.drop_zone.rect().bottomLeft()).y()
    )


def test_a_recent_project_says_when_in_english_whatever_the_locale(
    qtbot, window: MainWindow, example: Path
) -> None:
    import os
    from datetime import datetime

    from PySide6.QtWidgets import QLabel

    stamp = datetime(2026, 10, 4, 12, 0).timestamp()
    os.utime(example, (stamp, stamp))
    window.start.set_recent([example])
    texts = [w.text() for w in window.start.findChildren(QLabel)]
    assert "edited 4 Oct 2026" in texts
