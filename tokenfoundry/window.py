import json
import os
import shutil
import subprocess
import time
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .dialogs import ModelLibrary, ReviewDialog, SettingsDialog
from .engine import (
    BENCHMARK_PROMPT,
    REPLACEMENT_FORMAT,
    GenerationStats,
    Ollama,
    chat_messages,
    chat_options,
    estimated_tokens,
    installed_models,
)
from .widgets import (
    Composer,
    HistoryGraph,
    Mark,
    Select,
    Transcript,
    button,
    copy_text,
    label,
    refresh_style,
)
from .workspace import WorkspaceFile

STARTERS = {
    "Explain a file": "Explain how the attached code works and point out the important entry points.",
    "Draft tests": "Suggest tests for the attached code. Cover common edge cases and explain each test.",
    "Plan a change": "Help me plan a change to this project. The goal is ",
}


class MainWindow(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.engine = Ollama(self)
        self.models = {}
        self.running = {}
        self.online = False
        self.loaded_tags = False
        self.catalog_request = None
        self.placement_request = None
        self.task = None
        self.task_kind = ""
        self.used_models = set()
        self.unload_requests = set()
        self.shutdown_timer = QTimer(self, singleShot=True)
        self.shutdown_timer.timeout.connect(self.finish_shutdown)
        self.attachments = {}
        self.edit_file = None
        self.drafts = {}
        self.session = store.sessions[0] if store.sessions else store.new_session()
        self.runtime_wanted = True
        self.setWindowTitle("TokenFoundry")
        self.setMinimumSize(790, 590)
        self.resize(1240, 760)
        self.build()
        self.bind_keys()
        self.rebuild_sessions()
        self.update_workspace()
        self.update_view()
        self.refresh_runtime()
        self.report(store.warning or "Connecting to Ollama…")
        self.refresh_models()
        self.poller = QTimer(self, interval=4000)
        self.poller.timeout.connect(self.poll)
        self.poller.start()

    def build(self):
        container = QWidget()
        self.setCentralWidget(container)
        page = QVBoxLayout(container)
        page.setSpacing(0)
        page.setContentsMargins(0, 0, 0, 0)
        page.addWidget(self.build_header())
        body = QHBoxLayout()
        body.setSpacing(0)
        body.addWidget(self.build_rail())
        body.addWidget(self.build_workbench(), 1)
        self.runtime = self.build_runtime()
        body.addWidget(self.runtime)
        page.addLayout(body, 1)
        footer = QFrame(objectName="footer")
        line = QHBoxLayout(footer)
        line.setContentsMargins(16, 4, 16, 5)
        self.status = label("", "hint")
        self.status.setMinimumWidth(40)
        line.addWidget(self.status, 1)
        line.addWidget(label("Ctrl+Enter to send", "hint"))
        page.addWidget(footer)

    def build_header(self):
        header = QFrame(objectName="header")
        row = QHBoxLayout(header)
        row.setContentsMargins(17, 11, 17, 11)
        row.setSpacing(12)
        row.addWidget(Mark())
        row.addWidget(label("TokenFoundry", "brand"))
        row.addStretch()
        self.models_button = button("Model library", self.open_library)
        self.settings_button = button("Settings", self.open_settings)
        self.runtime_button = button("Runtime", self.toggle_runtime)
        self.runtime_button.setCheckable(True)
        self.runtime_button.setChecked(True)
        for action in (self.models_button, self.settings_button, self.runtime_button):
            row.addWidget(action)
        return header

    def build_rail(self):
        rail = QFrame(objectName="rail")
        rail.setFixedWidth(216)
        column = QVBoxLayout(rail)
        column.setContentsMargins(14, 16, 14, 14)
        column.setSpacing(10)
        self.new_button = button("+  New session", self.new_session, "primary")
        column.addWidget(self.new_button)
        column.addSpacing(12)
        column.addWidget(label("Sessions", "section"))
        self.session_list = QListWidget()
        self.session_list.setAccessibleName("Sessions")
        self.session_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.session_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.session_list.currentItemChanged.connect(self.select_session)
        column.addWidget(self.session_list, 1)
        self.remove_button = button("Delete session", self.delete_session, "quiet")
        column.addWidget(self.remove_button)
        column.addWidget(QFrame(objectName="rule"))
        column.addSpacing(3)
        column.addWidget(label("Workspace", "section"))
        self.workspace_name = label("No folder open", "muted", wrap=True)
        column.addWidget(self.workspace_name)
        self.folder_button = button("Open folder…", self.open_folder)
        column.addWidget(self.folder_button)
        column.addSpacing(8)
        self.engine_status = label("●  Connecting", "status")
        column.addWidget(self.engine_status)
        self.start_button = button("Start Ollama", self.start_engine)
        self.start_button.hide()
        column.addWidget(self.start_button)
        return rail

    def build_workbench(self):
        main = QWidget()
        column = QVBoxLayout(main)
        column.setSpacing(0)
        column.setContentsMargins(0, 0, 0, 0)
        strip = QFrame(objectName="modelbar")
        row = QHBoxLayout(strip)
        row.setContentsMargins(20, 10, 20, 10)
        row.addWidget(label("Model", "section"))
        self.model = Select()
        self.model.setAccessibleName("Active model")
        self.model.setPlaceholderText("Connecting to Ollama…")
        self.model.setMinimumWidth(215)
        self.model.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.model.setToolTip("Select a model installed in Ollama.")
        self.model.currentIndexChanged.connect(self.change_model)
        row.addWidget(self.model, 1)
        self.mode_label = label("", "hint")
        self.mode_label.setMinimumWidth(33)
        self.mode_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.mode_label)
        column.addWidget(strip)

        self.center = QStackedWidget()
        self.center.addWidget(self.build_welcome())
        self.transcript = Transcript()
        self.center.addWidget(self.transcript)
        column.addWidget(self.center, 1)

        bottom = QWidget()
        area = QVBoxLayout(bottom)
        area.setContentsMargins(20, 8, 20, 15)
        area.setSpacing(7)
        self.context_box = QWidget()
        context = QHBoxLayout(self.context_box)
        context.setContentsMargins(0, 0, 0, 0)
        self.context_label = label("", "hint", wrap=True)
        context.addWidget(self.context_label, 1)
        context.addWidget(button("Clear files", self.clear_attachments))
        area.addWidget(self.context_box)
        self.context_box.hide()

        self.composer_box = QFrame(objectName="composer")
        compose = QVBoxLayout(self.composer_box)
        compose.setContentsMargins(8, 4, 8, 8)
        compose.setSpacing(4)
        self.composer = Composer(self.submit, self.focus_composer)
        self.composer.textChanged.connect(self.update_actions)
        compose.addWidget(self.composer)
        actions = QHBoxLayout()
        self.attach_button = button("Attach files", self.pick_attachments)
        self.edit_button = button("Edit a file", self.pick_edit)
        actions.addWidget(self.attach_button)
        actions.addWidget(self.edit_button)
        actions.addStretch()
        self.send_button = button("Send", self.send_or_stop, "primary")
        self.send_button.setMinimumWidth(82)
        actions.addWidget(self.send_button)
        compose.addLayout(actions)
        area.addWidget(self.composer_box)
        column.addWidget(bottom)
        return main

    def build_welcome(self):
        panel = QWidget()
        space = QVBoxLayout(panel)
        space.setAlignment(Qt.AlignmentFlag.AlignCenter)
        space.setContentsMargins(24, 12, 24, 12)
        space.setSpacing(13)
        inner = QWidget()
        inner.setMaximumWidth(635)
        welcome = QVBoxLayout(inner)
        welcome.setContentsMargins(0, 0, 0, 0)
        welcome.setSpacing(10)
        welcome.addWidget(Mark(60))
        welcome.addSpacing(6)
        welcome.addWidget(label("What are you building?", "hero", wrap=True))
        welcome.addWidget(
            label(
                "Ask a local model for help with code. Attach project files to "
                "give it the context it needs.",
                "muted",
                wrap=True,
            )
        )
        welcome.addSpacing(9)
        choices = QHBoxLayout()
        choices.setSpacing(7)
        for title, prompt in STARTERS.items():
            choices.addWidget(button(title, lambda _, text=prompt: self.use_starter(text)))
        choices.addStretch()
        welcome.addLayout(choices)
        space.addWidget(inner)
        return panel

    def build_runtime(self):
        pane = QFrame(objectName="runtime")
        pane.setFixedWidth(247)
        column = QVBoxLayout(pane)
        column.setContentsMargins(16, 16, 16, 15)
        column.setSpacing(10)
        column.addWidget(label("Runtime", "heading"))
        column.addSpacing(9)
        column.addWidget(label("Generation speed", "section"))
        self.speed = label("—", "reading")
        column.addWidget(self.speed)
        self.speed_label = label("tokens / sec", "hint")
        column.addWidget(self.speed_label)
        self.history_graph = HistoryGraph()
        column.addWidget(self.history_graph)
        column.addWidget(QFrame(objectName="rule"))
        column.addSpacing(7)
        self.runtime_values = {}
        for name in (
            "Model placement",
            "Quantization",
            "Context window",
            "First text",
            "Model load",
            "Generated tokens",
        ):
            row = QHBoxLayout()
            row.addWidget(label(name, "hint"))
            row.addStretch()
            value = label("—", "mono")
            value.setMinimumWidth(79)
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value.setAccessibleName(name)
            row.addWidget(value)
            self.runtime_values[name] = value
            column.addLayout(row)
        column.addStretch()
        self.bench_button = button("Run benchmark", self.benchmark)
        column.addWidget(self.bench_button)
        self.copy_button = button("Copy last reply", self.copy_reply)
        column.addWidget(self.copy_button)
        return pane

    def bind_keys(self):
        for shortcut, action in (
            ("Ctrl+N", self.new_session),
            ("Ctrl+O", self.open_folder),
            ("Ctrl+Shift+O", self.pick_attachments),
            ("Ctrl+L", self.open_library),
            ("Ctrl+,", self.open_settings),
            ("Esc", self.stop),
        ):
            QShortcut(QKeySequence(shortcut), self, activated=action)
        self.setTabOrder(self.model, self.composer)
        self.setTabOrder(self.composer, self.attach_button)
        self.setTabOrder(self.attach_button, self.edit_button)
        self.setTabOrder(self.edit_button, self.send_button)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "runtime") and event.oldSize().width() != event.size().width():
            if event.oldSize().width() < 990 <= event.size().width():
                self.runtime_wanted = True
            elif event.size().width() < 990 and (
                event.oldSize().width() < 0 or event.oldSize().width() >= 990
            ):
                self.runtime_wanted = False
            self.set_runtime_visible()

    def toggle_runtime(self, checked):
        self.runtime_wanted = checked
        self.set_runtime_visible()

    def set_runtime_visible(self):
        self.runtime.setVisible(self.runtime_wanted)
        self.runtime_button.setChecked(self.runtime_wanted)

    def report(self, text):
        self.status.setText(
            self.status.fontMetrics().elidedText(
                text,
                Qt.TextElideMode.ElideRight,
                max(300, self.width() - 190),
            )
        )
        self.status.setToolTip(text)

    def persist(self):
        try:
            self.store.save()
        except OSError as error:
            self.report(f"Could not save the workspace. {error}")
            return False
        return True

    def rebuild_sessions(self):
        self.session_list.blockSignals(True)
        self.session_list.clear()
        for session in self.store.sessions:
            item = QListWidgetItem(session["title"])
            item.setData(Qt.ItemDataRole.UserRole, session["id"])
            item.setToolTip(session["title"])
            self.session_list.addItem(item)
            if session == self.session:
                self.session_list.setCurrentItem(item)
        self.session_list.blockSignals(False)

    def select_session(self, current, _previous):
        if not current or self.task:
            return
        self.drafts[self.session["id"]] = self.composer.toPlainText()
        session_id = current.data(Qt.ItemDataRole.UserRole)
        self.session = next(s for s in self.store.sessions if s["id"] == session_id)
        self.composer.setPlainText(self.drafts.get(session_id, ""))
        self.clear_attachments()
        self.update_view()

    def new_session(self):
        if self.task:
            return
        self.drafts[self.session["id"]] = self.composer.toPlainText()
        self.session = self.store.new_session()
        self.rebuild_sessions()
        self.composer.clear()
        self.clear_attachments()
        self.update_view()
        self.persist()
        self.composer.setFocus()

    def delete_session(self):
        if self.task:
            return
        if QMessageBox.question(self, "Delete session", f"Delete “{self.session['title']}”?") != (
            QMessageBox.StandardButton.Yes
        ):
            return
        self.store.sessions.remove(self.session)
        self.drafts.pop(self.session["id"], None)
        self.session = self.store.sessions[0] if self.store.sessions else self.store.new_session()
        self.rebuild_sessions()
        self.composer.setPlainText(self.drafts.get(self.session["id"], ""))
        self.clear_attachments()
        self.update_view()
        self.persist()

    def update_view(self):
        messages = self.session["messages"]
        self.center.setCurrentIndex(bool(messages))
        if messages:
            self.transcript.render(messages)
        self.update_actions()

    def update_actions(self):
        if not hasattr(self, "send_button"):
            return
        idle = self.task is None
        ready = self.online and self.model.currentText() in self.models
        for widget in (
            self.new_button,
            self.session_list,
            self.remove_button,
            self.model,
            self.models_button,
            self.settings_button,
            self.folder_button,
            self.attach_button,
            self.edit_button,
            self.context_box,
        ):
            widget.setEnabled(idle)
        self.composer.setReadOnly(not idle)
        self.send_button.setText("Send" if idle else "Stop")
        self.send_button.setEnabled(
            not idle or (ready and bool(self.composer.toPlainText().strip()))
        )
        self.bench_button.setEnabled(idle and ready)
        self.copy_button.setEnabled(
            any(msg["role"] == "assistant" for msg in self.session["messages"])
        )

    def focus_composer(self, active):
        self.composer_box.setProperty("active", active)
        refresh_style(self.composer_box)

    def use_starter(self, text):
        self.composer.setPlainText(text)
        self.composer.moveCursor(QTextCursor.MoveOperation.End)
        self.composer.setFocus()

    def copy_reply(self):
        for message in reversed(self.session["messages"]):
            if message["role"] == "assistant":
                copy_text(message["content"])
                self.report("Copied the last reply.")
                break

    def update_workspace(self):
        root = self.store.settings["workspace"]
        self.workspace_name.setText(Path(root).name or root if root else "No folder open")
        self.workspace_name.setToolTip(root)

    def open_folder(self):
        if self.task:
            return False
        root = QFileDialog.getExistingDirectory(
            self, "Open workspace folder", self.store.settings["workspace"] or str(Path.home())
        )
        if not root:
            return False
        self.store.settings["workspace"] = root
        self.clear_attachments()
        self.update_workspace()
        self.persist()
        self.report("Workspace folder opened.")
        return True

    def choose_files(self, single):
        if self.task or not (self.store.settings["workspace"] or self.open_folder()):
            return []
        root = self.store.settings["workspace"]
        if single:
            chosen, _ = QFileDialog.getOpenFileName(self, "Choose a file to edit", root)
            files = [chosen] if chosen else []
        else:
            files, _ = QFileDialog.getOpenFileNames(self, "Attach workspace files", root)
        try:
            return [WorkspaceFile.read(root, file) for file in files]
        except (OSError, ValueError) as error:
            self.report(str(error))
            return []

    def pick_attachments(self):
        files = self.choose_files(single=False)
        if not files:
            return
        selected = self.attachments | {file.path: file for file in files}
        if len(selected) > 8:
            self.report("Attach up to eight files per prompt.")
            return
        self.edit_file = None
        self.attachments = selected
        self.update_attachments()
        self.composer.setFocus()

    def pick_edit(self):
        files = self.choose_files(single=True)
        if not files:
            return
        self.edit_file = files[0]
        self.attachments.clear()
        self.update_attachments()
        self.composer.setFocus()

    def clear_attachments(self):
        self.attachments.clear()
        self.edit_file = None
        self.update_attachments()

    def update_attachments(self):
        editing = self.edit_file is not None
        files = [self.edit_file] if editing else list(self.attachments.values())
        self.context_box.setVisible(bool(files))
        names = ", ".join(file.name for file in files)
        prefix = "Proposed edit  /  " if editing else "Attached  /  "
        shown = self.context_label.fontMetrics().elidedText(names, Qt.TextElideMode.ElideRight, 325)
        self.context_label.setText(prefix + shown)
        self.context_label.setToolTip(prefix + names)
        self.composer.setPlaceholderText(
            "Describe the edit you want to review…"
            if editing
            else "Ask about your code or describe a change…"
        )

    def open_settings(self):
        if self.task:
            return
        dialog = SettingsDialog(self.store.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.store.settings.update(dialog.values())
            self.refresh_runtime()
            if self.persist():
                self.report("Generation settings saved.")
        dialog.deleteLater()

    def open_library(self):
        if self.task:
            return
        dialog = ModelLibrary(self.engine, self.models.values(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.store.settings["model"] = dialog.selected
            if dialog.downloaded or self.model.findText(dialog.selected) < 0:
                self.refresh_models()
            else:
                self.model.setCurrentText(dialog.selected)
            self.report(f"Selected {dialog.selected}.")
            self.persist()
        dialog.deleteLater()

    def start_engine(self):
        executable = shutil.which("ollama.exe") or shutil.which("ollama")
        if not executable and os.name == "nt":
            standard = Path(os.getenv("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
            if standard.is_file():
                executable = str(standard)
        if not executable:
            executable, _ = QFileDialog.getOpenFileName(
                self,
                "Locate Ollama",
                str(Path.home()),
                "Ollama launcher (ollama.exe ollama.cmd)" if os.name == "nt" else "Ollama (ollama)",
            )
        if not executable:
            self.report("Install Ollama first, then start it or locate its executable.")
            return
        if Path(executable).name.casefold() not in {"ollama.exe", "ollama.cmd", "ollama"}:
            self.report("Select the installed Ollama launcher.")
            return
        try:
            subprocess.Popen(
                [executable, "serve"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except OSError as error:
            self.report(f"Ollama could not start. {error}")
        else:
            self.report("Starting Ollama…")
            QTimer.singleShot(1000, self.refresh_models)

    def poll(self):
        if not self.task:
            self.refresh_models()
        if self.online:
            self.refresh_placement()

    def refresh_models(self):
        if self.catalog_request:
            return
        self.catalog_request = self.engine.request("tags")
        self.catalog_request.event.connect(self.receive_models)
        self.catalog_request.failed.connect(self.connection_error)
        self.catalog_request.completed.connect(self.finish_models)

    def finish_models(self):
        self.catalog_request = None

    def set_online(self, online):
        changed = online != self.online or not self.loaded_tags
        self.online = online
        self.loaded_tags = True
        self.engine_status.setText("●  Ollama connected" if online else "●  Ollama offline")
        self.engine_status.setProperty("online", online)
        refresh_style(self.engine_status)
        self.start_button.setVisible(not online)
        return changed

    def receive_models(self, response):
        available = {item["name"]: item for item in installed_models(response)}
        preferred = self.store.settings["model"] or "qwen3:4b-instruct"
        names = sorted(available)
        if list(self.models) != names or self.model.count() == 0:
            self.model.blockSignals(True)
            self.model.clear()
            self.model.addItems(names)
            self.model.setPlaceholderText("Download a model from the library")
            self.model.setCurrentText(
                preferred if preferred in available else names[0] if names else ""
            )
            self.model.blockSignals(False)
        elif preferred in available and self.model.currentText() != preferred:
            self.model.blockSignals(True)
            self.model.setCurrentText(preferred)
            self.model.blockSignals(False)
        self.models = {name: available[name] for name in names}
        if self.set_online(True):
            self.report(
                "Ready for local generation." if names else "Open Model library to get started."
            )
            self.refresh_placement()
        self.refresh_runtime()
        self.update_actions()

    def connection_error(self, _reason):
        self.finish_models()
        if self.set_online(False):
            self.report("Ollama is offline. Start it to see installed models.")
        self.running.clear()
        self.refresh_runtime()
        self.update_actions()

    def change_model(self):
        self.store.settings["model"] = self.model.currentText()
        self.refresh_runtime()
        self.update_actions()
        self.persist()

    def refresh_placement(self):
        if self.placement_request:
            return
        self.placement_request = self.engine.request("ps")
        self.placement_request.event.connect(self.receive_placement)
        self.placement_request.completed.connect(self.finish_placement)
        self.placement_request.failed.connect(self.finish_placement)

    def receive_placement(self, data):
        if self.online:
            self.running = {item["name"]: item for item in data.get("models", [])}
            self.refresh_runtime()

    def finish_placement(self, *_args):
        self.placement_request = None

    def refresh_runtime(self):
        name = self.model.currentText()
        model = self.models.get(name)
        runtime = self.running.get(name, {})
        size = runtime.get("size", 0)
        vram = runtime.get("size_vram", 0)
        placement = "Not loaded" if model and self.online else "—"
        if size:
            placement = f"{min(100, round(100 * vram / size))}% GPU" if vram else "CPU"
        self.runtime_values["Model placement"].setText(placement)
        options = chat_options(self.store.settings, model) if model else None
        details = model.get("details", {}) if model else {}
        self.runtime_values["Quantization"].setText(details.get("quantization_level") or "—")
        self.runtime_values["Context window"].setText(f"{options['num_ctx']:,}" if options else "—")
        self.mode_label.setText(details.get("parameter_size", ""))
        recent = self.store.metrics.get(name, [])
        last = recent[-1] if recent else {}
        self.speed.setText(f"{last['rate']:.1f}" if last else "—")
        self.speed_label.setText(
            "tokens / sec  ·  benchmark" if last.get("kind") == "benchmark" else "tokens / sec"
        )
        self.history_graph.show_values([item["rate"] for item in recent])
        first = last.get("first_text_seconds")
        self.runtime_values["First text"].setText(f"{first:.2f} s" if first is not None else "—")
        self.runtime_values["Model load"].setText(f"{last['load_seconds']:.2f} s" if last else "—")
        self.runtime_values["Generated tokens"].setText(f"{last['tokens']:,}" if last else "—")

    def send_or_stop(self):
        if self.task:
            self.stop()
        else:
            self.submit()

    def selected_model(self):
        model = self.models.get(self.model.currentText()) if self.online else None
        if not model:
            self.report("Start Ollama and select a local model before generating.")
        return model

    def submit(self):
        if self.task:
            return
        prompt = self.composer.toPlainText().strip()
        if not prompt:
            return
        model = self.selected_model()
        if not model:
            return
        options = chat_options(self.store.settings, model)
        if self.edit_file:
            self.request_edit(model, options, prompt)
            return
        try:
            files = [WorkspaceFile.read(file.root, file.path) for file in self.attachments.values()]
            messages = chat_messages(self.session["messages"], prompt, files, options)
        except (OSError, ValueError) as error:
            self.report(str(error))
            return
        self.add_message("user", prompt)
        self.persist()
        self.composer.clear()
        self.update_view()
        self.transcript.begin_stream()
        self.generate("chat", model, options, messages)

    def request_edit(self, model, options, prompt):
        try:
            file = WorkspaceFile.read(self.edit_file.root, self.edit_file.path)
            if estimated_tokens(file.text) > options["num_predict"]:
                raise ValueError(
                    "The file may exceed the output limit. Increase Output tokens in Settings."
                )
            instruction = (
                f"Edit {file.name} according to this request: {prompt}\n"
                "Return the complete new file, including every unchanged part, in the JSON "
                '"replacement" field. Preserve the final newline convention.'
            )
            messages = chat_messages([], instruction, [file], options)
        except (OSError, ValueError) as error:
            self.report(str(error))
            return
        self.edit_snapshot = file
        self.generate("edit", model, options, messages, format=REPLACEMENT_FORMAT)

    def benchmark(self):
        if self.task:
            return
        model = self.selected_model()
        if not model:
            return
        options = chat_options(self.store.settings, model)
        options.update(num_predict=128, temperature=0, seed=42)
        self.generate("benchmark", model, options, [{"role": "user", "content": BENCHMARK_PROMPT}])

    def generate(self, kind, model, options, messages, **extra):
        self.task_kind = kind
        self.task_name = model["name"]
        self.response = []
        self.first_text = None
        self.final_event = None
        self.output_seen = False
        payload = {
            "model": model["name"],
            "messages": messages,
            "stream": True,
            "options": options,
            "keep_alive": self.store.settings["keep_alive"],
            **extra,
        }
        if "thinking" in model.get("capabilities", []):
            payload["think"] = False
        self.task = self.engine.request("chat", payload, stream=True)
        self.used_models.add(self.task_name)
        self.task.event.connect(self.generation_event)
        self.task.completed.connect(self.generation_finished)
        self.task.failed.connect(self.generation_failed)
        self.update_actions()
        if self.task_name not in self.running:
            self.report("Loading model. The first run can take several minutes.")
        else:
            self.report("Preparing benchmark…" if kind == "benchmark" else "Waiting for the model…")

    def generation_event(self, event):
        if event.get("done"):
            self.final_event = event
        content = event.get("message", {}).get("content") or ""
        if not content:
            return
        if self.first_text is None:
            self.first_text = time.monotonic() - self.task.start
        self.response.append(content)
        if self.task_kind == "chat":
            self.transcript.append_chunk(content)
        if not self.output_seen:
            self.output_seen = True
            instruction = {
                "benchmark": "Running benchmark…",
                "edit": "Generating proposed edit…",
                "chat": "Generating reply…",
            }
            self.report(instruction[self.task_kind])

    def generation_finished(self):
        if self.final_event is None:
            self.generation_failed("The connection closed before Ollama finished.")
            return
        kind = self.task_kind
        content = "".join(self.response)
        stats = GenerationStats.from_event(self.final_event, self.first_text)
        recent = self.store.metrics.setdefault(self.task_name, [])
        if stats.tokens and stats.rate:
            recent.append(dict(asdict(stats), kind=kind))
            del recent[:-12]
        length_limited = self.final_event.get("done_reason") == "length"
        if kind == "chat" and content.strip():
            self.add_message("assistant", content)
        self.reset_generation()
        self.report(
            f"{'Benchmark' if kind == 'benchmark' else 'Finished'}  /  "
            f"{stats.tokens} tokens at {stats.rate:.1f} tok/s"
            + ("  /  Output limit reached" if length_limited and kind != "benchmark" else "")
        )
        self.persist()
        if kind == "edit":
            if length_limited:
                self.report("The proposed edit was cut off. Increase Output tokens and try again.")
            else:
                self.review_edit(content)
        elif kind == "chat" and not content.strip():
            self.report(
                "The model returned no text. Try another model or increase the output limit."
            )

    def review_edit(self, content):
        try:
            replacement = json.loads(content)["replacement"]
            if not isinstance(replacement, str):
                raise TypeError("Expected a file replacement")
            dialog = ReviewDialog(self.edit_snapshot, replacement, self)
        except (ValueError, TypeError, KeyError):
            self.report("The model did not return a usable edit. Try again with a coding model.")
            return
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.report(f"Applied changes to {self.edit_snapshot.name}.")
            self.composer.clear()
            self.clear_attachments()
        else:
            self.report("Edit review closed.")
        dialog.deleteLater()

    def reset_generation(self):
        self.task = None
        self.task_kind = ""
        self.update_view()
        self.refresh_runtime()
        self.refresh_placement()

    def add_message(self, role, content):
        self.session["messages"].append({"role": role, "content": content})
        if role == "user" and len(self.session["messages"]) == 1:
            words = " ".join(content.split())
            self.session["title"] = words[:44] + ("…" if len(words) > 44 else "")
            self.rebuild_sessions()

    def retain_partial(self):
        content = "".join(self.response)
        if self.task_kind == "chat" and content.strip():
            self.add_message("assistant", content)

    def generation_failed(self, message):
        self.retain_partial()
        self.reset_generation()
        self.report(f"Generation failed. {message}")
        self.persist()

    def stop(self):
        if self.task:
            self.task.abort()
            self.retain_partial()
            self.reset_generation()
            self.report("Generation stopped.")
            self.persist()

    def closeEvent(self, event):
        if self.unload_requests:
            event.ignore()
            return
        self.stop()
        self.persist()
        if not self.used_models:
            super().closeEvent(event)
            return

        # Keep Qt's event loop alive until Ollama receives the unload requests.
        event.ignore()
        self.poller.stop()
        self.setEnabled(False)
        self.report("Releasing models…")
        for model in self.used_models:
            request = self.engine.unload_model(model)
            self.unload_requests.add(request)
            request.completed.connect(lambda request=request: self.unload_finished(request))
            request.failed.connect(lambda _error, request=request: self.unload_finished(request))
        self.used_models.clear()
        self.shutdown_timer.start(5500)

    def unload_finished(self, request):
        self.unload_requests.remove(request)
        if not self.unload_requests:
            self.finish_shutdown()

    def finish_shutdown(self):
        self.shutdown_timer.stop()
        for request in self.unload_requests:
            request.abort()
        self.unload_requests.clear()
        self.close()
