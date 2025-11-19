#!/usr/bin/env python3
"""
CondenserExpander - three-pane outliner (PySide6)

Three-pane UI with:
- left: Condensed (editable)
- center: Regular (source of truth)
- right: Expanded (auto-updated)

Behaviors implemented:
- Left edits mark left blue and center/right red (outdated).
- After a short debounce, the app will ask the provider to reconstruct the
  center from the condensed left text (mode `reconstruct`). When the
  reconstruction returns, the center is updated and then an expand call
  updates the right pane.
- Center edits mark center blue and left/right red; normal condense/expand
  transforms are queued from the center.

This file contains a local heuristic provider fallback so the UI runs
without external dependencies. Install `PySide6`, `PyYAML`, and `httpx`
to enable config and HTTP providers.
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from typing import Any, Dict, Optional, List

try:
    import yaml
except Exception:
    yaml = None

import warnings
warnings.filterwarnings("ignore", category=ImportWarning)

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


DEFAULT_CONFIG = {
    "provider": None,
    "lmstudio": {"endpoint": "http://localhost:8080", "model": None, "api_key": None},
    "ollama": {"endpoint": "http://localhost:11434", "model": None},
    "condense_ratio": 0.75,
    "expand_ratio": 1.25,
    "timeout_seconds": 30,
}


def load_config(path: str = "config.yaml") -> Dict[str, Any]:
    if os.path.exists(path) and yaml is not None:
        try:
            with open(path, "r", encoding="utf-8") as f:
                return {**DEFAULT_CONFIG, **(yaml.safe_load(f) or {})}
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()


@dataclass
class TransformRequest:
    text: str
    mode: str  # 'condense', 'expand', or 'reconstruct'
    ratio: float


class Provider:
    """Provider abstraction. Falls back to a local heuristic when no HTTP
    provider is available.
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def transform(self, text: str, mode: str, ratio: float) -> str:
        provider_name = self.config.get("provider")
        if provider_name in ("lmstudio", "ollama"):
            try:
                import httpx

                return self._call_http_provider(text, mode, ratio, httpx)
            except Exception:
                # fall back to local
                pass

        return self._local_stub(text, mode, ratio)

    def _call_http_provider(self, text: str, mode: str, ratio: float, httpx_lib) -> str:
        cfg = self.config.get(self.config.get("provider") or "", {})
        endpoint = cfg.get("endpoint")
        model = cfg.get("model")
        if not endpoint:
            return self._local_stub(text, mode, ratio)

        prompt = self._build_prompt(text, mode, ratio)
        payload = {"model": model, "prompt": prompt, "mode": mode}

        try:
            with httpx_lib.Client(timeout=self.config.get("timeout_seconds", 30)) as client:
                r = client.post(endpoint, json=payload)
                r.raise_for_status()
                data = r.json()
                # Try common fields
                for key in ("text", "output", "result", "completion"):
                    if key in data:
                        return data[key]
                return json.dumps(data)
        except Exception:
            return self._local_stub(text, mode, ratio)

    def _build_prompt(self, text: str, mode: str, ratio: float) -> str:
        pct = int(ratio * 100)
        if mode == "condense":
            return f"Condense this text to about {pct}% of the original length while preserving key points:\n\n{text}"
        if mode == "reconstruct":
            return f"Reconstruct a regular, mid-level version of this condensed outline. Aim for clarity and restore missing details. Target about {pct}% of the condensed length:\n\n{text}"
        # expand
        return f"Expand this text to about {pct}% of the original length by adding clarifying detail and examples:\n\n{text}"

    def _local_stub(self, text: str, mode: str, ratio: float) -> str:
        if not text.strip():
            return ""

        sents = re.split(r"(?<=[.!?])\s+", text.strip())
        if mode == "condense":
            target = max(1, int(len(sents) * ratio))
            return " ".join(sents[:target])

        if mode == "reconstruct":
            # naive reconstruct: repeat sentences and add small clarifications
            target_len = max(len(sents), int(len(sents) * ratio))
            out = list(sents)
            i = 0
            while len(out) < target_len:
                base = sents[i % len(sents)]
                addition = base.rstrip(".?!") + ". (Reconstructed detail.)"
                out.insert(i * 2 + 1, addition)
                i += 1
                if i > 50:
                    break
            return " ".join(out)

        # expand
        target_len = max(len(sents), int(len(sents) * ratio))
        out = list(sents)
        i = 0
        while len(out) < target_len:
            base = sents[i % len(sents)]
            addition = base.rstrip(".?!") + ". (For example, consider the detail: ...)"
            out.insert(i * 2 + 1, addition)
            i += 1
            if i > 50:
                break
        return " ".join(out)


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
            res = self.provider.transform(self.request.text, mode, self.request.ratio)
        except Exception as e:
            res = f"[error] {e}"
        self.signals.finished.emit(mode, res)


class MainWindow(QMainWindow):
    def __init__(self, config: Dict[str, Any]):
        super().__init__()
        self.setWindowTitle("CondenserExpander")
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
        left_label = QLabel("Condensed")
        left_label.setAlignment(Qt.AlignCenter)
        self.left = QPlainTextEdit()
        self.left.setReadOnly(False)
        self.left.setPlaceholderText("Condensed (75%)")
        left_layout.addWidget(left_label)
        left_layout.addWidget(self.left)

        # Center pane: editable source with label
        center_container = QWidget()
        center_layout = QVBoxLayout(center_container)
        center_label = QLabel("Regular")
        center_label.setAlignment(Qt.AlignCenter)
        self.center = QPlainTextEdit()
        self.center.setPlaceholderText("Edit the central outline here (source of truth)")
        center_layout.addWidget(center_label)
        center_layout.addWidget(self.center)

        # Right pane: expanded (read-only) with label
        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        right_label = QLabel("Expanded")
        right_label.setAlignment(Qt.AlignCenter)
        self.right = QPlainTextEdit()
        self.right.setReadOnly(True)
        self.right.setPlaceholderText("Expanded (125%)")
        right_layout.addWidget(right_label)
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
        toolbar.addWidget(btn_condense)
        toolbar.addWidget(btn_expand)
        toolbar.addWidget(btn_sync)

        # Status bar
        self.status = QStatusBar()
        self.setStatusBar(self.status)

        # Thread pool for background transforms
        self.pool = QThreadPool.globalInstance()

        # Debounce timer for auto transforms from center
        self.debounce = QTimer()
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(700)
        self.debounce.timeout.connect(self._queue_transforms)

        # Debounce timer for left-pane (condensed) edits
        self.left_debounce = QTimer()
        self.left_debounce.setSingleShot(True)
        self.left_debounce.setInterval(600)
        self.left_debounce.timeout.connect(self._on_left_debounced)

        # Connect signals
        self.center.textChanged.connect(self._on_center_changed)
        self.left.textChanged.connect(self._on_left_changed)
        btn_condense.clicked.connect(lambda: self._force_transform("condense"))
        btn_expand.clicked.connect(lambda: self._force_transform("expand"))
        btn_sync.clicked.connect(self._queue_transforms)

        # Shortcuts
        QShortcut(QKeySequence("Ctrl+Alt+C"), self, activated=lambda: self._force_transform("condense"))
        QShortcut(QKeySequence("Ctrl+Alt+E"), self, activated=lambda: self._force_transform("expand"))

        # initial border styles
        self._set_border_default(self.left)
        self._set_border_default(self.center)
        self._set_border_default(self.right)

    def _on_center_changed(self) -> None:
        # user edited center: mark and queue transforms
        self.status.showMessage("Edited center — queuing transforms...", 1000)
        self._set_border_user_updated(self.center)
        self._set_border_outdated(self.left)
        self._set_border_outdated(self.right)
        self.debounce.start()

    def _on_left_changed(self) -> None:
        # user edited condensed pane
        self.status.showMessage("Condensed edited — will reconstruct center...", 1000)
        self._set_border_user_updated(self.left)
        self._set_border_outdated(self.center)
        self._set_border_outdated(self.right)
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
        ratio = self.config.get("condense_ratio" if mode == "condense" else "expand_ratio", 0.75 if mode == "condense" else 1.25)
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
        creq = TransformRequest(text=text, mode="condense", ratio=self.config.get("condense_ratio", 0.75))
        cworker = TransformWorker(creq, self.provider)
        cworker.signals.finished.connect(self._on_transform_finished)
        self.pool.start(cworker)

        # Expand
        ereq = TransformRequest(text=text, mode="expand", ratio=self.config.get("expand_ratio", 1.25))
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
            self.status.showMessage("Condense complete", 1500)

        elif mode == "expand":
            self.right.blockSignals(True)
            self.right.setPlainText(result)
            self.right.blockSignals(False)
            self._set_border_default(self.right)
            self.status.showMessage("Expand complete", 1500)

        elif mode == "reconstruct":
            # update center then queue expand
            self.center.blockSignals(True)
            self.center.setPlainText(result)
            self.center.blockSignals(False)
            self._set_border_default(self.center)
            self.status.showMessage("Reconstruction complete — updating expanded pane...", 1500)
            # queue expand from the new center
            self._force_transform("expand")

        else:
            # unknown mode: place into center by default
            self.center.blockSignals(True)
            self.center.setPlainText(result)
            self.center.blockSignals(False)
            self._set_border_default(self.center)
            self.status.showMessage(f"{mode} complete", 1500)

    # Border helpers
    def _set_border_default(self, widget: QWidget) -> None:
        widget.setStyleSheet("QPlainTextEdit { border: 1px solid #ccc; }")

    def _set_border_outdated(self, widget: QWidget) -> None:
        widget.setStyleSheet("QPlainTextEdit { border: 2px solid #e74c3c; }")

    def _set_border_user_updated(self, widget: QWidget) -> None:
        widget.setStyleSheet("QPlainTextEdit { border: 2px solid #2980b9; }")


def main(argv: Optional[List[str]] = None) -> int:
    argv = argv or sys.argv
    app = QApplication(argv)

    cfg = load_config()
    w = MainWindow(cfg)
    w.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
