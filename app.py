#!/usr/bin/env python3
"""
CondenserExpander - three-pane outliner (PySide6)

Three-pane UI with:
- left: Condensed (editable)
- center: Regular (source of truth)
- right: Expanded (auto-updated)

Behaviors implemented:
- Left edits mark left green and center/right red (locked/outdated).
- After a short debounce, the app will ask the provider to reconstruct the
  center from the condensed left text (mode `reconstruct`). When the
  reconstruction returns, the center is updated and then an expand call
  updates the right pane.
- Center edits mark center green and left/right red (locked/outdated); normal condense/expand
  transforms are queued from the center.
- Other panes are locked (read-only) while one pane is being edited, and unlocked
  when updates complete.

This file contains a local heuristic provider fallback so the UI runs
without external dependencies. Install `PySide6`, `PyYAML`, and `httpx`
to enable config and HTTP providers.
"""

import os
import re
import sys
from dataclasses import dataclass
from typing import Any, Dict, Optional, List
import warnings

import yaml

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStatusBar,
    QToolBar,
    QWidget,
    QVBoxLayout,
)
from PySide6.QtGui import QShortcut, QKeySequence

from provider import Provider

warnings.filterwarnings("ignore", category=ImportWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)


DEFAULT_CONFIG = {
    "provider": "lmstudio",
    "lmstudio": {
        "endpoint": "http://localhost:1234/v1",
        "model": "Qwen3-0.6B-GGUF",
        "api_key": None,
    },
    "ollama": {"endpoint": "http://localhost:11434", "model": None},
    "condense_ratio": 0.75,
    "expand_ratio": 1.25,
    "timeout_seconds": 300,
    # Set to false to disable the local heuristic fallback and force HTTP/model
    # errors to be returned to the UI as error strings.
    "allow_local_fallback": False,
}

# Simple dark and light stylesheets applied to the QApplication.
# Dark mode is the default applied at startup; the MainWindow provides
# a toolbar button to toggle between themes.
DARK_STYLESHEET = """
QWidget { background-color: #121212; color: #e0e0e0; }
QPlainTextEdit { background-color: #1e1e1e; color: #e8e8e8; selection-background-color: #264f78; }
QLabel { color: #e0e0e0; }
QToolBar { background: #1a1a1a; border: none; }
QStatusBar { background: #141414; color: #cfcfcf; }
QPushButton { background-color: #2a2a2a; color: #e0e0e0; border: 1px solid #333; padding: 4px; }
QPushButton:pressed { background-color: #333333; }
QSplitter::handle { background: #222; }
"""

LIGHT_STYLESHEET = """
QWidget { background-color: #f6f6f6; color: #202020; }
QPlainTextEdit { background-color: #ffffff; color: #202020; selection-background-color: #cfe2ff; }
QLabel { color: #202020; }
QToolBar { background: #f0f0f0; border: none; }
QStatusBar { background: #f0f0f0; color: #202020; }
QPushButton { background-color: #ffffff; color: #202020; border: 1px solid #ccc; padding: 4px; }
QPushButton:pressed { background-color: #e6e6e6; }
QSplitter::handle { background: #ddd; }
"""


def load_config(path: str = "config.yaml") -> Dict[str, Any]:
    if os.path.exists(path) and yaml is not None:
        try:
            with open(path, "r", encoding="utf-8") as f:
                return {**DEFAULT_CONFIG, **(yaml.safe_load(f) or {})}
        except Exception:
            print(f"Failed to load config from {path}")
    return DEFAULT_CONFIG.copy()


@dataclass
class TransformRequest:
    text: str
    mode: str  # 'condense', 'expand', or 'reconstruct'
    ratio: float


class WorkerSignals(QObject):
    finished = Signal(str, str)  # mode, result


class TransformWorker(QRunnable):
    def __init__(self, request: TransformRequest, provider: Provider):
        super().__init__()
        self.request = request
        self.provider = provider
        self.signals = WorkerSignals()

    def run(self) -> None:
        mode = self.request.mode
        try:
            res = self.provider.transform(
                self.request.text,
                mode,
                self.request.ratio,
            )
        except Exception as e:
            res = f"[error] {e}"
        self.signals.finished.emit(mode, res)


class MainWindow(QMainWindow):
    def __init__(self, config: Dict[str, Any]):
        super().__init__()
        self.setWindowTitle("Outline CondenserExpander")
        self.resize(1000, 600)

        self.config = config
        self.provider = Provider(config)

        central = QWidget()
        self.setCentralWidget(central)

        layout = QHBoxLayout(central)
        splitter = QSplitter(Qt.Horizontal)

        # Left pane: condensed (editable) with label
        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)
        self.left_label = QLabel("Condensed (0 chars)")
        self.left_label.setAlignment(Qt.AlignCenter)
        self.left = QPlainTextEdit()
        self.left.setReadOnly(False)
        self.left.setPlaceholderText("Condensed (75%)")
        left_layout.addWidget(self.left_label)
        left_layout.addWidget(self.left)

        # Center pane: editable source with label
        center_container = QWidget()
        center_layout = QVBoxLayout(center_container)
        self.center_label = QLabel("Regular (0 chars)")
        self.center_label.setAlignment(Qt.AlignCenter)
        self.center = QPlainTextEdit()
        placeholder = "Edit the central outline here (source of truth)"
        self.center.setPlaceholderText(placeholder)
        center_layout.addWidget(self.center_label)
        center_layout.addWidget(self.center)

        # Right pane: expanded (read-only) with label
        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        self.right_label = QLabel("Expanded (0 chars)")
        self.right_label.setAlignment(Qt.AlignCenter)
        self.right = QPlainTextEdit()
        self.right.setReadOnly(True)
        self.right.setPlaceholderText("Expanded (125%)")
        right_layout.addWidget(self.right_label)
        right_layout.addWidget(self.right)

        splitter.addWidget(left_container)
        splitter.addWidget(center_container)
        splitter.addWidget(right_container)
        splitter.setSizes([250, 500, 250])

        layout.addWidget(splitter)

        # Toolbar
        toolbar = QToolBar("Main")
        self.addToolBar(toolbar)

        btn_condense = QPushButton("Condense")
        btn_expand = QPushButton("Expand")
        btn_sync = QPushButton("Sync Now")
        # Theme toggle button (default to Dark mode)
        self.btn_theme = QPushButton("Light Mode")
        self.btn_theme.setToolTip("Toggle dark/light theme")
        self.btn_theme.clicked.connect(self._toggle_theme)
        toolbar.addWidget(btn_condense)
        toolbar.addWidget(btn_expand)
        toolbar.addWidget(btn_sync)
        toolbar.addWidget(self.btn_theme)

        # Status bar
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        # Add a persistent word-count label for the Regular (center) pane
        self.word_count_label = QLabel("Regular: 0 words")
        self.status.addPermanentWidget(self.word_count_label)

        # Thread pool for background transforms
        self.pool = QThreadPool.globalInstance()

        # Debounce timer for auto transforms from center
        two_seconds = 2000
        self.debounce = QTimer()
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(two_seconds)
        self.debounce.timeout.connect(self._queue_transforms)

        # Debounce timer for left-pane (condensed) edits
        self.left_debounce = QTimer()
        self.left_debounce.setSingleShot(True)
        self.left_debounce.setInterval(two_seconds)
        self.left_debounce.timeout.connect(self._on_left_debounced)

        # Connect signals
        self.center.textChanged.connect(self._on_center_changed)
        self.left.textChanged.connect(self._on_left_changed)
        btn_condense.clicked.connect(lambda: self._force_transform("condense"))
        btn_expand.clicked.connect(lambda: self._force_transform("expand"))
        btn_sync.clicked.connect(self._queue_transforms)

        # Shortcuts
        QShortcut(
            QKeySequence("Ctrl+Alt+C"),
            self,
            activated=lambda: self._force_transform("condense"),
        )
        QShortcut(
            QKeySequence("Ctrl+Alt+E"),
            self,
            activated=lambda: self._force_transform("expand"),
        )

        # initial border styles
        self._set_border_default(self.left)
        self._set_border_default(self.center)
        self._set_border_default(self.right)

        # Theme state: start in dark mode by default
        self._is_dark = True
        self._apply_dark_theme()

        # Attempt to load a starter outline file if present
        try:
            sample_path = os.path.join(
                os.path.dirname(__file__), "sample_outline_ww2.md"
            )
            if os.path.exists(sample_path):
                with open(sample_path, "r", encoding="utf-8") as f:
                    sample_text = f.read()
                if sample_text.strip():
                    # When programmatically loading the starter outline, block
                    # the center textChanged signal so the debounce timer does
                    # not schedule duplicate transforms. We explicitly queue
                    # a single transform run below.
                    self.center.blockSignals(True)
                    self.center.setPlainText(sample_text)
                    self.center.blockSignals(False)
                    # update counts for the loaded center text
                    self._update_center_label(sample_text)
                    self._update_center_word_count(sample_text)
                    # populate condensed/expanded panes from the center
                    QTimer.singleShot(200, self._queue_transforms)
        except Exception:
            # don't crash startup on any I/O issue
            pass

    def _on_center_changed(self) -> None:
        # user edited center: mark and queue transforms
        self.status.showMessage("Edited center - queuing transforms...", 1000)
        self._set_border_user_updated(self.center)
        self._set_border_outdated(self.left)
        self._set_border_outdated(self.right)
        # Lock other panes
        self.left.setReadOnly(True)
        self.right.setReadOnly(True)
        # update word count immediately
        self._update_center_word_count()
        # update center char count label immediately
        self._update_center_label()
        self.debounce.start()

    def _on_left_changed(self) -> None:
        # user edited condensed pane
        self.status.showMessage("Condensed changed - redo center...", 1000)
        self._set_border_user_updated(self.left)
        self._set_border_outdated(self.center)
        self._set_border_outdated(self.right)
        # Lock other panes
        self.center.setReadOnly(True)
        self.right.setReadOnly(True)
        # update condensed char count right away
        self._update_left_label()
        self.left_debounce.start()

    def _on_left_debounced(self) -> None:
        # reconstruct the center from condensed text
        text = self.left.toPlainText()
        if not text.strip():
            return
        # Ask provider to reconstruct: use inverse ratio to expand
        ratio = 1.0 / max(0.01, self.config.get("condense_ratio", 0.75))
        req = TransformRequest(text=text, mode="reconstruct", ratio=ratio)
        worker = TransformWorker(req, self.provider)
        worker.signals.finished.connect(self._on_transform_finished)
        self.pool.start(worker)
        self.status.showMessage("Reconstructing center from condensed...")

    def _force_transform(self, mode: str) -> None:
        text = self.center.toPlainText()
        if mode == "condense":
            ratio_key = "condense_ratio"
            default_ratio = 0.75
        else:
            ratio_key = "expand_ratio"
            default_ratio = 1.25
        ratio = self.config.get(ratio_key, default_ratio)
        req = TransformRequest(text=text, mode=mode, ratio=ratio)
        worker = TransformWorker(req, self.provider)
        worker.signals.finished.connect(self._on_transform_finished)
        self.pool.start(worker)
        self.status.showMessage(f"Running {mode} (forced)...")

    def _queue_transforms(self) -> None:
        text = self.center.toPlainText()
        if not text.strip():
            self.left.setPlainText("")
            self.right.setPlainText("")
            return

        # Condense
        creq = TransformRequest(
            text=text,
            mode="condense",
            ratio=self.config.get("condense_ratio", 0.75),
        )
        cworker = TransformWorker(creq, self.provider)
        cworker.signals.finished.connect(self._on_transform_finished)
        self.pool.start(cworker)

        # Expand
        ereq = TransformRequest(
            text=text,
            mode="expand",
            ratio=self.config.get("expand_ratio", 1.25),
        )
        eworker = TransformWorker(ereq, self.provider)
        eworker.signals.finished.connect(self._on_transform_finished)
        self.pool.start(eworker)

        self.status.showMessage("Transforms queued")

    def _on_transform_finished(self, mode: str, result: str) -> None:
        # When transforms finish, place results into the appropriate pane.
        # Use blockSignals to avoid triggering recursive handlers.
        if mode == "condense":
            self.left.blockSignals(True)
            self.left.setPlainText(result)
            self.left.blockSignals(False)
            self._set_border_default(self.left)
            # Unlock the left pane
            self.left.setReadOnly(False)
            # update condensed char count
            self._update_left_label(result)
            self.status.showMessage("Condense complete", 1500)

        elif mode == "expand":
            self.right.blockSignals(True)
            self.right.setPlainText(result)
            self.right.blockSignals(False)
            self._set_border_default(self.right)
            # Right pane is always read-only, no need to unlock
            # update expanded char count
            self._update_right_label(result)
            self.status.showMessage("Expand complete", 1500)

        elif mode == "reconstruct":
            # update center then queue expand
            self.center.blockSignals(True)
            self.center.setPlainText(result)
            self.center.blockSignals(False)
            self._set_border_default(self.center)
            # Unlock the center pane
            self.center.setReadOnly(False)
            # update center word and char counts
            self._update_center_word_count(result)
            self._update_center_label(result)
            self.status.showMessage(
                "Reconstruction complete - updating expanded pane...",
                1500,
            )
            # queue expand from the new center
            self._force_transform("expand")

        else:
            # unknown mode: place into center by default
            self.center.blockSignals(True)
            self.center.setPlainText(result)
            self.center.blockSignals(False)
            self._set_border_default(self.center)
            self._update_center_word_count(result)
            self._update_center_label(result)
            self.status.showMessage(f"{mode} complete", 1500)

    # Border helpers
    def _set_border_default(self, widget: QWidget) -> None:
        # Use borders that adapt reasonably to the widget's theme
        if getattr(self, "_is_dark", True):
            widget.setStyleSheet("QPlainTextEdit { border: 1px solid #4a4a4a; }")
        else:
            widget.setStyleSheet("QPlainTextEdit { border: 1px solid #ccc; }")

    def _set_border_outdated(self, widget: QWidget) -> None:
        widget.setStyleSheet("QPlainTextEdit { border: 2px solid #e74c3c; }")

    def _set_border_user_updated(self, widget: QWidget) -> None:
        widget.setStyleSheet("QPlainTextEdit { border: 2px solid #27ae60; }")

    # Theme helpers
    def _apply_dark_theme(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(DARK_STYLESHEET)
        self._is_dark = True
        if hasattr(self, "btn_theme"):
            self.btn_theme.setText("Light Mode")

    def _apply_light_theme(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(LIGHT_STYLESHEET)
        self._is_dark = False
        if hasattr(self, "btn_theme"):
            self.btn_theme.setText("Dark Mode")

    def _toggle_theme(self) -> None:
        if getattr(self, "_is_dark", True):
            self._apply_light_theme()
        else:
            self._apply_dark_theme()

    # Counting helpers
    def _count_non_whitespace_chars(self, text: str) -> int:
        return len(re.sub(r"\s+", "", text or ""))

    def _count_words(self, text: str) -> int:
        if not text or not text.strip():
            return 0
        return len(re.findall(r"\b\w+\b", text))

    def _update_left_label(self, text: Optional[str] = None) -> None:
        txt = text if text is not None else self.left.toPlainText()
        n = self._count_non_whitespace_chars(txt)
        plural = "s" if n != 1 else ""
        self.left_label.setText(f"Condensed ({n} char{plural})")

    def _update_right_label(self, text: Optional[str] = None) -> None:
        txt = text if text is not None else self.right.toPlainText()
        n = self._count_non_whitespace_chars(txt)
        plural = "s" if n != 1 else ""
        self.right_label.setText(f"Expanded ({n} char{plural})")

    def _update_center_label(self, text: Optional[str] = None) -> None:
        txt = text if text is not None else self.center.toPlainText()
        n = self._count_non_whitespace_chars(txt)
        plural = "s" if n != 1 else ""
        self.center_label.setText(f"Regular ({n} char{plural})")

    def _update_center_word_count(self, text: Optional[str] = None) -> None:
        txt = text if text is not None else self.center.toPlainText()
        n = self._count_words(txt)
        plural = "s" if n != 1 else ""
        self.word_count_label.setText(f"Regular: {n} word{plural}")


def main(argv: Optional[List[str]] = None) -> int:
    argv = argv or sys.argv
    app = QApplication(argv)

    cfg = load_config()
    w = MainWindow(cfg)
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
