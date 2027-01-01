import os
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from docx import Document

from contractlint.desktop import EXAMPLE, Window
from contractlint.history import History


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    w = Window(History(tmp_path / "history.db"))
    w.opened(EXAMPLE.name, EXAMPLE.read_text(encoding="utf8"))
    w.show()
    app.processEvents()
    yield w
    w.close()


def test_navigation(window):
    assert "60 000" in window.source.extraSelections()[0].cursor.selectedText()
    QTest.keyClick(window, Qt.Key_F4)
    assert "10.04.2027" in window.source.extraSelections()[0].cursor.selectedText()
    window.filter.setCurrentIndex(3)
    assert not window.source.extraSelections()
    window.language.setCurrentIndex(1)
    window.dark.setChecked(True)
    window.filter.setCurrentIndex(1)
    assert window.listing.count() == 3
    assert "Amount mismatch" in window.listing.item(0).text()


def test_history_is_opt_in(window):
    with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
        window.save()
    assert not window.history.path.exists()


def test_saved_review(window):
    window.side.setCurrentIndex(2)
    rows = window.rows
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        window.save()
        w = Window(History(window.history.path))
        w.restore(w.saved.item(0))
        assert w.body == window.body and w.rows == rows
        assert w.side.currentIndex() == 2
        w.saved.setCurrentRow(0)
        w.remove()
        assert not w.body and not window.history.entries()
        w.close()


def test_thread_load(window, app):
    window.clear()
    window.load(EXAMPLE)
    for _ in range(250):
        QTest.qWait(20)
        if not window.reader:
            break
    assert window.body and window.store.isEnabled()


def test_desktop_comparison(window, app, tmp_path):
    target = tmp_path / "draft.docx"
    def inspect_dialog():
        from PySide6.QtWidgets import QPushButton
        dialog = app.activeModalWidget()
        dialog.findChild(QPushButton).click()
        dialog.accept()
    with patch("contractlint.desktop.QFileDialog.getSaveFileName", return_value=(str(target), "")):
        QTimer.singleShot(10, inspect_dialog)
        window.comparison("new.txt", window.body.replace("60 000", "50 000"))
    assert "50 000" in Document(target).tables[0].cell(1, 1).text
