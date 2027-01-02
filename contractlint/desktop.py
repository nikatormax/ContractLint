"""Native ContractLint workspace. Start with python -m contractlint.desktop."""
from collections import Counter
from html import escape
from pathlib import Path
import re
import sys

from PySide6.QtCore import Qt, QThread, Signal, QStandardPaths, QSize
from PySide6.QtGui import QColor, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPushButton,
    QSplitter, QTextEdit, QVBoxLayout, QWidget,
)

from .analyzer import PROFILES, SIDES, analyze_contract, detect_type
from .anonymize import anonymize
from .compare import compare_blocks, highlight, protocol, protocol_pdf, protocol_xlsx, summarize_terms
from .en import summary
from .extract import extract_text
from .history import History
from .profiles import load_profile
from .report import report
from .word_comments import annotate_docx

LEVELS = ["Высокий", "Средний", "Низкий"]
COLORS = ["#bc4145", "#a56311", "#2865ab"]
PROFILES_RU = ["Авто", "Общий", *PROFILES]
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/services-v2.txt"
EMPTY = re.compile(r"\[Страница \d+ без текста\]")


class Reader(QThread):
    loaded = Signal(str, str, bytes)
    progress = Signal(int, int)
    failed = Signal(str)

    def __init__(self, path, ocr, parent):
        super().__init__(parent)
        self.path, self.ocr = path, ocr

    def run(self):
        try:
            raw = self.path.read_bytes()
            body = extract_text(self.path.name, raw, self.ocr, progress=self.progress.emit)
            if not EMPTY.sub("", body).strip():
                raise ValueError("Нет текста / No text. PDF: OCR?")
            self.loaded.emit(self.path.name, body, raw)
        except Exception as exc:
            self.failed.emit(str(exc))


def panel(layout, name=""):
    widget = QWidget()
    widget.setObjectName(name)
    widget.setLayout(layout)
    return widget


def plain(value, name=""):
    label = QLabel(value)
    label.setTextFormat(Qt.PlainText)
    label.setObjectName(name)
    return label


def viewer():
    box = QTextEdit()
    box.setReadOnly(True)
    box.setAcceptDrops(False)
    box.document().setDocumentMargin(17)
    return box


class Window(QMainWindow):
    def __init__(self, history=None):
        super().__init__()
        base = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
        self.history = history or History(base / "reviews.sqlite3")
        self.setWindowTitle("ContractLint   /   0.6.2")
        self.resize(1260, 790)
        self.setAcceptDrops(True)
        self.english = False
        self.name = self.body = ""
        self.raw_bytes = b""
        self.rows = []
        self.translations = []
        self.reader = None
        self.current_history_id = None
        self.custom_profile = None
        root = QHBoxLayout()
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(panel(root, "workspace"))
        nav = QVBoxLayout()
        nav.setContentsMargins(18, 25, 18, 20)
        nav.setSpacing(11)
        rail = panel(nav, "rail")
        rail.setFixedWidth(244)
        root.addWidget(rail)
        nav.addWidget(plain("ContractLint", "brand"))
        nav.addWidget(plain("DESKTOP    /    0.6.2", "version"))
        nav.addSpacing(15)
        self.button(nav, "+   Открыть договор", "+   Open contract", lambda: self.pick(False), "primary")
        self.button(nav, "Открыть пример", "Try sample", lambda: self.load(EXAMPLE))
        self.ocr = QCheckBox("OCR  ·  PDF")
        nav.addWidget(self.ocr)
        self.button(nav, "Профиль компании", "Company profile", self.choose_profile)
        self.profile_note = plain("", "muted")
        self.profile_note.setWordWrap(True)
        nav.addWidget(self.profile_note)
        nav.addSpacing(10)
        self.label(nav, "История", "History", "heading")
        self.saved = QListWidget()
        self.saved.itemClicked.connect(self.restore)
        self.saved.itemActivated.connect(self.restore)
        nav.addWidget(self.saved, 1)
        self.encrypt_history = QCheckBox()
        self.translations.append((self.encrypt_history, "Шифровать паролем", "Encrypt with password"))
        nav.addWidget(self.encrypt_history)
        self.store = self.button(nav, "Сохранить проверку", "Save review", self.save)
        self.erase = self.button(nav, "Удалить запись", "Delete entry", self.remove)
        self.label(nav, "Автосохранение отключено", "Autosave is off", "muted")
        self.dark = QCheckBox()
        self.translations.append((self.dark, "Тёмная тема", "Dark theme"))
        self.dark.toggled.connect(self.theme)
        nav.addWidget(self.dark)
        self.language = QComboBox()
        self.language.addItems(["Русский", "English"])
        nav.addWidget(self.language)

        main = QVBoxLayout()
        main.setContentsMargins(26, 24, 26, 18)
        main.setSpacing(15)
        root.addLayout(main, 1)
        top = QHBoxLayout()
        main.addLayout(top)
        self.title = plain("", "title")
        self.title.setMinimumWidth(80)
        self.title.setMaximumWidth(460)
        top.addWidget(self.title, 1)
        self.diff = self.button(top, "Сравнить", "Compare", lambda: self.pick(True))
        self.mask = self.button(top, "Обезличить", "Anonymize", self.show_anonymized)
        self.export = self.button(top, "Экспорт", "Export", self.download, "primary")
        self.button(top, "Закрыть файл", "Close file", self.clear)
        tools = QHBoxLayout()
        main.addLayout(tools)
        self.label(tools, "Договор", "Contract")
        self.profile = QComboBox()
        tools.addWidget(self.profile, 1)
        self.label(tools, "Сторона", "Perspective")
        self.side = QComboBox()
        tools.addWidget(self.side, 1)
        self.filter = QComboBox()
        tools.addWidget(self.filter, 1)
        self.search = QLineEdit()
        self.search.textChanged.connect(self.refresh)
        tools.addWidget(self.search, 1)
        totals = QHBoxLayout()
        main.addLayout(totals)
        self.metrics = []
        for color in ["#128473", *COLORS]:
            item = plain("", "metric")
            item.setAlignment(Qt.AlignCenter)
            item.setStyleSheet(f"border-bottom:3px solid {color};")
            self.metrics.append(item)
            totals.addWidget(item, 1)
        split = QSplitter()
        main.addWidget(split, 1)
        left = QVBoxLayout()
        right = QVBoxLayout()
        for layout in (left, right):
            layout.setContentsMargins(0, 0, 0, 0)
            split.addWidget(panel(layout))
        self.label(left, "Текст договора", "Contract text", "heading")
        self.source = viewer()
        left.addWidget(self.source)
        buttons = QHBoxLayout()
        right.addLayout(buttons)
        self.label(buttons, "Замечания", "Findings", "heading")
        buttons.addStretch()
        self.button(buttons, "↑", "↑", lambda: self.step(-1))
        self.button(buttons, "↓", "↓", lambda: self.step(1))
        self.listing = QListWidget()
        self.details = viewer()
        self.listing.currentRowChanged.connect(self.locate)
        detail_split = QSplitter(Qt.Vertical)
        detail_split.addWidget(self.listing)
        detail_split.addWidget(self.details)
        detail_split.setSizes([290, 190])
        right.addWidget(detail_split)
        split.setSizes([530, 420])
        split.setHandleWidth(14)
        self.note = plain("", "muted")
        self.note.setWordWrap(True)
        main.addWidget(self.note)
        self.profile.currentIndexChanged.connect(self.review)
        self.side.currentIndexChanged.connect(self.review)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.language.currentIndexChanged.connect(self.translate)
        QShortcut(QKeySequence.Open, self, activated=lambda: self.pick(False))
        QShortcut(QKeySequence.Find, self, activated=self.search.setFocus)
        QShortcut(QKeySequence("F4"), self, activated=lambda: self.step(1))
        QShortcut(QKeySequence("Shift+F4"), self, activated=lambda: self.step(-1))
        self.theme()
        self.translate()
        self.reload_history()

    def t(self, ru, en):
        return en if self.english else ru

    def label(self, layout, ru, en, name=""):
        label = plain(ru, name)
        layout.addWidget(label)
        self.translations.append((label, ru, en))

    def button(self, layout, ru, en, action, name=""):
        button = QPushButton(ru)
        button.setObjectName(name)
        button.clicked.connect(action)
        layout.addWidget(button)
        self.translations.append((button, ru, en))
        return button

    def translate(self):
        self.english = self.language.currentIndex() == 1
        for widget, ru, en in self.translations:
            widget.setText(self.t(ru, en))
        for combo, ru, en in (
            (self.profile, PROFILES_RU, ["Auto", "General", "Supply", "Lease", "Works", "Services"]),
            (self.side, SIDES, ["Both parties", "Customer", "Contractor"]),
            (self.filter, ["Все риски", *LEVELS], ["All risks", "High", "Medium", "Low"]),
        ):
            index = max(0, combo.currentIndex())
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(self.t(ru, en))
            combo.setCurrentIndex(index)
            combo.blockSignals(False)
        self.source.setPlaceholderText(self.t("Перетащите сюда PDF, DOCX или TXT\nили откройте пример слева.",
                                              "Drop a PDF, DOCX or TXT here\nor try the sample on the left."))
        self.search.setPlaceholderText(self.t("Поиск по замечаниям…", "Search findings…"))
        self.refresh()

    def theme(self):
        if self.dark.isChecked():
            bg, card, ink, line, muted, selected = "#13212a", "#1e303a", "#ecf3f5", "#394c56", "#a9bdc8", "#284e50"
        else:
            bg, card, ink, line, muted, selected = "#f2f5f8", "#ffffff", "#172e40", "#dce4ea", "#586e7c", "#d9f2eb"
        self.setStyleSheet(f"""
            QWidget {{color:{ink}; font:14px 'Segoe UI';}}
            #workspace, QDialog {{background:{bg};}}
            #rail, QListWidget, QTextEdit, QPushButton, QComboBox, #metric, QComboBox QAbstractItemView {{
                background:{card}; border:1px solid {line};border-radius:9px;}}
            #rail {{border-radius:0;}}
            #brand,#title {{font-size:23px;font-weight:700;}}
            #heading,#metric {{font-size:16px;font-weight:600;}}
            #metric {{padding:14px 0;}}
            #version,#muted {{color:{muted};font-size:12px;}}
            QPushButton,QComboBox {{padding:8px 12px;}}
            QPushButton:hover {{background:{selected};}}
            QPushButton#primary {{background:#087968;color:white;border:0;font-weight:600;}}
            QPushButton#primary:hover {{background:#086152;}}
            QPushButton:disabled, QPushButton#primary:disabled {{background:{bg}; color:{muted};}}
            QListWidget::item {{padding:8px;border-bottom:1px solid {line};}}
            QListWidget::item:selected {{background:{selected};color:{ink};}}
            QTextEdit {{font-size:15px;selection-background-color:#fbd77a;selection-color:#152f42;}}
            QToolTip {{background:{card};color:{ink};}}
        """)
        if self.rows:
            self.refresh()

    def clear(self):
        self.current_history_id = None
        self.raw_bytes = b""
        self.show_review("", "", "Авто", SIDES[0], [])
        self.saved.clearSelection()
        self.saved.setCurrentRow(-1)

    def show_review(self, name, body, profile, side, rows):
        self.name, self.body, self.rows = name, body, rows
        profile_idx = PROFILES_RU.index(profile) if profile in PROFILES_RU else 0
        side_idx = SIDES.index(side) if side in SIDES else 0
        for widget, index in ((self.profile, profile_idx),
                              (self.side, side_idx), (self.filter, 0)):
            widget.blockSignals(True)
            widget.setCurrentIndex(index)
            widget.blockSignals(False)
        self.source.setPlainText(body)
        self.refresh()

    def review(self):
        if self.body:
            self.rows = analyze_contract(self.body, PROFILES_RU[self.profile.currentIndex()],
                                         SIDES[self.side.currentIndex()], self.custom_profile)
            self.refresh()

    def refresh(self):
        self.title.setText(self.name if len(self.name) < 30 else self.name[:25] + "…")
        self.title.setToolTip(self.name)
        if not self.name:
            self.title.setText(self.t("Проверка договора", "Contract review"))
        active = (self.custom_profile.get("name") or "—") if self.custom_profile else ""
        self.profile_note.setText(self.t("Активен профиль: ", "Active profile: ") + active if active else "")
        self.store.setEnabled(bool(self.body))
        self.diff.setEnabled(bool(self.body))
        self.mask.setEnabled(bool(self.body))
        self.export.setEnabled(bool(self.rows))
        counts = Counter(r["severity"] for r in self.rows)
        for i, label in enumerate(self.metrics):
            amount = counts[LEVELS[i-1]] if i else len(self.rows)
            title = self.filter.itemText(i) if i else self.t("Всего", "Total")
            label.setText(f"{amount}   {title}")
        self.listing.clear()
        self.details.clear()
        self.source.setExtraSelections([])
        level = self.filter.currentIndex()
        query = self.search.text().strip().lower()
        self.visible_rows = [
            r for r in self.rows
            if (not level or r["severity"] == LEVELS[level-1])
            and (not query or query in (r["Раздел"] + " " + r["Замечание"] + " " + r["Фрагмент"]).lower())
        ]
        self.visible_rows.sort(key=lambda r: LEVELS.index(r["severity"]) if r["severity"] in LEVELS else len(LEVELS))
        for row in self.visible_rows:
            i = LEVELS.index(row["severity"]) if row["severity"] in LEVELS else 1
            title = summary(row)[0] if self.english else row["Раздел"]
            point = "   ·   § " + row["Пункт"] if row["Пункт"] else ""
            item = QListWidgetItem(f"{title}\n{self.filter.itemText(i+1)}{point}")
            item.setForeground(QColor((["#ffaaaa", "#ffd08a", "#91caff"] if self.dark.isChecked() else COLORS)[i]))
            item.setSizeHint(QSize(0, 62))
            self.listing.addItem(item)
        if self.visible_rows:
            self.listing.setCurrentRow(0)
        elif self.body:
            self.details.setPlainText(self.t("Нет замечаний по выбранному фильтру.", "No findings under this filter."))
        detected = f"   ·   {detect_type(self.body)}" if self.body and self.profile.currentIndex() == 0 else ""
        self.note.setText(self.t("F4 / Shift+F4  ·  Следующее / предыдущее замечание. Проверка требует ручной сверки.",
                                 "F4 / Shift+F4  ·  Next / previous finding. Verify results manually.") + detected)
        if EMPTY.search(self.body):
            self.note.setText(self.t("Есть страницы без текста. Включите OCR и откройте файл снова.",
                                     "Some pages are missing text. Enable OCR and reopen the file."))

    def step(self, direction):
        if self.listing.count():
            self.listing.setCurrentRow((self.listing.currentRow() + direction) % self.listing.count())

    def locate(self, index):
        self.source.setExtraSelections([])
        if index < 0:
            return
        row = self.visible_rows[index]
        lines = [summary(row)[1]] if self.english else [row["Замечание"], row["Рекомендация"]]
        if row["Вариант"]:
            lines.append(row["Вариант"])
        quote = row["Фрагмент"]
        if quote:
            doc = self.source.document()
            cursor = doc.find(quote)
            if row["Пункт"] and not cursor.isNull():
                anchor = doc.find(row["Пункт"])
                if not anchor.isNull():
                    scoped = doc.find(quote, anchor.selectionStart())
                    if not scoped.isNull():
                        cursor = scoped
            if not cursor.isNull():
                sel = QTextEdit.ExtraSelection()
                sel.cursor = cursor
                sel.format.setBackground(QColor("#ffdc87"))
                sel.format.setForeground(QColor("#382913"))
                self.source.setExtraSelections([sel])
                cursor.setPosition(cursor.selectionStart())
                self.source.setTextCursor(cursor)
                self.source.ensureCursorVisible()
            else:
                lines.append(quote)
        else:
            lines.append(self.t("Нет привязки к фрагменту.", "No matching passage."))
        self.details.setPlainText("\n\n".join(lines))

    def pick(self, revision):
        path, _ = QFileDialog.getOpenFileName(self, self.t("Открыть файл", "Open file"), "",
                                              "PDF, DOCX, TXT (*.pdf *.docx *.txt)")
        if path:
            self.load(Path(path), revision)

    def load(self, path, revision=False):
        if self.reader is not None:
            return
        self.centralWidget().setEnabled(False)
        self.note.setText(self.t("Читаю файл…", "Reading file…"))
        self.reader = Reader(path, self.ocr.isChecked(), self)
        self.reader.failed.connect(self.error)
        self.reader.progress.connect(lambda cur, tot: self.note.setText(self.t(f"Страница {cur} из {tot}…", f"Page {cur} of {tot}…")))
        self.reader.loaded.connect(self.comparison_loaded if revision else self.opened)
        self.reader.finished.connect(self.ready)

        self.reader.start()

    def ready(self):
        self.reader.deleteLater()
        self.reader = None
        self.centralWidget().setEnabled(True)
        if self.note.text() in ("Читаю файл…", "Reading file…"):
            self.refresh()

    def closeEvent(self, event):
        if self.reader is not None:
            event.ignore()
        else:
            event.accept()

    def opened(self, name, body, raw=b""):
        self.current_history_id = None
        self.raw_bytes = raw
        profile = PROFILES_RU[self.profile.currentIndex()]
        side = SIDES[self.side.currentIndex()]
        self.show_review(name, body, profile, side, analyze_contract(body, profile, side, self.custom_profile))
        self.saved.setCurrentRow(-1)

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile() and Path(urls[0].toLocalFile()).suffix.lower() in (".pdf", ".docx", ".txt"):
            event.acceptProposedAction()

    def dropEvent(self, event):
        if self.centralWidget().isEnabled():
            self.load(Path(event.mimeData().urls()[0].toLocalFile()))
            event.acceptProposedAction()

    def error(self, text):
        box = QMessageBox(self)
        box.setTextFormat(Qt.PlainText)
        box.setText(str(text))
        box.exec()

    def reload_history(self):
        self.saved.clear()
        try:
            for key, stamp, name in self.history.entries():
                item = QListWidgetItem(f"{name}\n{stamp.replace('T', ' ')}")
                item.setData(Qt.UserRole, key)
                self.saved.addItem(item)
        except Exception as exc:
            self.error(exc)
        self.erase.setEnabled(bool(self.saved.count()))

    def save(self):
        use_enc = self.encrypt_history.isChecked()
        if use_enc:
            if not self.history.passphrase:
                from PySide6.QtWidgets import QInputDialog
                pwd, ok = QInputDialog.getText(
                    self, "ContractLint",
                    self.t("Пароль для шифрования истории (AES-256-GCM):", "Password for history encryption (AES-256-GCM):"),
                    QLineEdit.Password,
                )
                if not ok or not pwd:
                    return
                self.history.passphrase = pwd
            else:
                prompt = self.t("Сохранить зашифрованную запись (AES-256-GCM) на этом компьютере?",
                                "Save encrypted entry (AES-256-GCM) on this computer?")
                if QMessageBox.question(self, "ContractLint", f"{prompt}\n{self.history.path}",
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
        else:
            prompt = self.t("Сохранить текст и замечания без шифрования на этом компьютере?",
                            "Save text and findings unencrypted on this computer?")
            if QMessageBox.question(self, "ContractLint", f"{prompt}\n{self.history.path}",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        try:
            self.current_history_id = self.history.save(
                self.name, self.body, PROFILES_RU[self.profile.currentIndex()],
                SIDES[self.side.currentIndex()], self.rows, encrypt=use_enc)
            self.reload_history()
            self.saved.setCurrentRow(0)
        except Exception as exc:
            self.error(exc)

    def restore(self, item):
        key = item.data(Qt.UserRole)
        try:
            if self.history.is_encrypted(key) and not self.history.passphrase:
                raise ValueError("password_required")
            record = self.history.read(key)
        except ValueError:
            from PySide6.QtWidgets import QInputDialog
            pwd, ok = QInputDialog.getText(
                self, "ContractLint",
                self.t("Введите пароль записи:", "Enter entry password:"),
                QLineEdit.Password,
            )
            if not ok or not pwd:
                return
            try:
                record = self.history.read(key, passphrase=pwd)
                self.history.passphrase = pwd
                self.reload_history()
            except Exception as exc:
                self.error(exc)
                return
        except Exception as exc:
            self.error(exc)
            return
        self.show_review(*record)
        self.current_history_id = key

    def remove(self):
        item = self.saved.currentItem()
        if not item:
            self.note.setText(self.t("Сначала выберите запись.", "Select an entry first."))
            return
        if QMessageBox.question(self, "ContractLint", self.t("Удалить запись из истории?", "Delete this entry?"),
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            try:
                key = item.data(Qt.UserRole)
                self.history.remove(key)
                self.reload_history()
                if key == self.current_history_id:
                    self.clear()
            except Exception as exc:
                self.error(exc)

    def write_file(self, default, generate):
        path, _ = QFileDialog.getSaveFileName(self, self.t("Сохранить", "Save"), default,
                                               f"Files (*{Path(default).suffix})")
        if path:
            try:
                Path(path).write_bytes(generate())
                self.note.setText(self.t("Сохранено   ", "Saved   ") + path)
            except Exception as exc:
                self.error(exc)

    def download(self):
        from PySide6.QtWidgets import QInputDialog
        options = ["DOCX", "PDF", "CSV"]
        if self.raw_bytes and self.name.lower().endswith(".docx"):
            options.append("DOCX (комментарии)")
        fmt, ok = QInputDialog.getItem(self, "ContractLint", self.t("Все замечания", "All findings"),
                                        options, 0, False)
        if ok:
            if fmt == "DOCX (комментарии)":
                self.write_file("ContractLint-comments.docx", lambda: annotate_docx(self.raw_bytes, self.rows))
            else:
                self.write_file("ContractLint." + fmt.lower(), lambda: report(self.rows, self.name, fmt.lower()))

    def choose_profile(self):
        if self.custom_profile:
            name = self.custom_profile.get("name") or "—"
            if QMessageBox.question(self, "ContractLint",
                                    self.t(f"Отключить профиль «{name}»?", f"Disable profile “{name}”?"),
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                self.set_profile(None)
            return
        path, _ = QFileDialog.getOpenFileName(self, self.t("Профиль компании", "Company profile"),
                                              str(EXAMPLE.parent), "JSON (*.json)")
        if path:
            try:
                self.set_profile(load_profile(Path(path).read_text(encoding="utf-8-sig")))
            except Exception as exc:
                self.error(self.t("Не удалось загрузить профиль. ", "Could not load profile. ") + str(exc))

    def set_profile(self, profile):
        self.custom_profile = profile
        self.review()
        self.refresh()

    def show_anonymized(self):
        if not self.body:
            return
        masked, mapping = anonymize(self.body)
        dialog = QDialog(self)
        dialog.setWindowTitle(self.t("Обезличенный текст", "Anonymized text") + f"  ·  {len(mapping)}")
        dialog.resize(780, 520)
        layout = QVBoxLayout(dialog)
        box = viewer()
        box.setPlainText(masked)
        layout.addWidget(box)
        btn = QPushButton(self.t("Сохранить TXT", "Save TXT"))
        btn.clicked.connect(lambda: self.write_file("anonymized.txt", lambda: masked.encode("utf-8")))
        layout.addWidget(btn)
        dialog.exec()

    def comparison_loaded(self, name, body, _raw=b""):
        self.comparison(name, body)

    def comparison(self, name, body):
        if EMPTY.search(self.body + body):
            self.error(self.t("Есть страницы без текста. Включите OCR.", "Missing text. Enable OCR."))
            return
        changes = compare_blocks(self.body, body)
        if not changes:
            QMessageBox.information(self, "ContractLint", self.t("Тексты совпадают.", "Texts match."))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self.t("Сравнение редакций", "Compare versions"))
        dialog.resize(970, 630)
        layout = QVBoxLayout(dialog)
        layout.addWidget(plain(f"{self.name}    →    {name}   ·   {len(changes)}"))
        term_rows = summarize_terms(changes, SIDES[self.side.currentIndex()], self.english)
        if term_rows:
            summary_lines = [f"{c}: {o} → {n} ({impact})" for c, o, n, impact in term_rows]
            layout.addWidget(plain("   |   ".join(summary_lines[:4]), "muted"))
        output = viewer()
        markup = []
        for item in changes:
            old, new = item.old, item.new
            label = item.label(self.english)
            if label:
                markup.append(f'<tr><td colspan="2" bgcolor="#e9eef2"><b>{escape(label)}</b></td></tr>')
            a, b = highlight(old, new)
            markup.append(f'<tr><td width="50%" bgcolor="#ffe9e5">{a or "—"}</td>'
                          f'<td width="50%" bgcolor="#def6ed">{b or "—"}</td></tr>')
        html = "".join(markup).replace("<mark>", '<b style="background-color:#ffdb7d">').replace("</mark>", "</b>")
        output.setHtml('<table width="100%" cellpadding="10" style="color:#192d37">' + html + "</table>")
        layout.addWidget(output)
        export_row = QHBoxLayout()
        button = QPushButton(self.t("Протокол разногласий · DOCX", "Draft comparison · DOCX"))
        button.clicked.connect(lambda: self.write_file("ContractLint-diff.docx", lambda: protocol(changes, self.name, name)))
        export_row.addWidget(button)
        pdf_btn = QPushButton("PDF")
        pdf_btn.clicked.connect(lambda: self.write_file("ContractLint-diff.pdf", lambda: protocol_pdf(changes, self.name, name)))
        export_row.addWidget(pdf_btn)
        xlsx_btn = QPushButton("XLSX")
        xlsx_btn.clicked.connect(lambda: self.write_file("ContractLint-diff.xlsx", lambda: protocol_xlsx(changes, self.name, name)))
        export_row.addWidget(xlsx_btn)
        layout.addLayout(export_row)
        dialog.exec()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("ContractLint")
    app.setStyle("Fusion")
    window = Window()
    screen = app.primaryScreen().availableGeometry()
    if screen.width() < 1300 or screen.height() < 850:
        window.showMaximized()
    else:
        window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
