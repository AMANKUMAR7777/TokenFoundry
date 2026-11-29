from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTextBrowser,
    QVBoxLayout,
)

from .engine import CATALOG, local_tag
from .storage import PROFILES
from .widgets import Select, button, label, mono_font


class ModelLibrary(QDialog):
    def __init__(self, engine, installed, parent):
        super().__init__(parent)
        self.engine = engine
        self.installed = {model["name"] for model in installed}
        self.selected = ""
        self.request = None
        self.downloaded = False
        self.row_buttons = {}
        self.setWindowTitle("Model library")
        self.resize(665, 540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 20)
        layout.setSpacing(12)
        layout.addWidget(label("Model library", "heading"))
        layout.addWidget(label("Lower-memory model downloads for local generation.", "muted"))
        for entry in CATALOG:
            tile = QFrame(objectName="tile")
            row = QHBoxLayout(tile)
            row.setContentsMargins(12, 8, 12, 8)
            names = QVBoxLayout()
            names.setSpacing(2)
            names.addWidget(label(entry.title))
            names.addWidget(label(entry.description, "hint"))
            row.addLayout(names, 1)
            row.addWidget(label(entry.size, "mono"))
            action = button(self.action_text(entry.tag), lambda _, tag=entry.tag: self.use(tag))
            action.setAccessibleName(f"{self.action_text(entry.tag)} {entry.title}")
            action.setMinimumWidth(91)
            self.row_buttons[entry.tag] = action
            row.addWidget(action)
            layout.addWidget(tile)
        custom = QHBoxLayout()
        self.tag = QLineEdit()
        self.tag.setAccessibleName("Ollama model tag")
        self.tag.setPlaceholderText("Ollama model tag, e.g. qwen2.5-coder:7b")
        self.tag.returnPressed.connect(self.use_custom)
        custom.addWidget(self.tag, 1)
        self.custom_button = button("Use tag", self.use_custom)
        custom.addWidget(self.custom_button)
        layout.addLayout(custom)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = label("Downloads are stored by Ollama.", "muted", wrap=True)
        layout.addWidget(self.status)
        layout.addStretch()
        self.close_button = button("Close", self.reject)
        layout.addWidget(self.close_button, alignment=Qt.AlignmentFlag.AlignRight)

    def action_text(self, tag):
        return "Select" if tag in self.installed else "Download"

    def use_custom(self):
        self.use(self.tag.text().strip())

    def use(self, tag):
        if self.request is not None:
            return
        if not local_tag(tag):
            self.status.setText("Enter a valid local Ollama model tag.")
            return
        canonical = tag if ":" in tag else f"{tag}:latest"
        if canonical in self.installed:
            self.selected = canonical
            self.accept()
            return
        self.set_downloading(True)
        self.largest_blob = 0
        self.success = False
        self.status.setText(f"Connecting to the model registry for {tag}…")
        self.request = self.engine.request("pull", {"model": tag, "stream": True}, stream=True)
        self.request.event.connect(self.pull_event)
        self.request.completed.connect(lambda: self.pull_finished(tag))
        self.request.failed.connect(self.pull_failed)

    def set_downloading(self, active):
        for widget in [*self.row_buttons.values(), self.tag, self.custom_button]:
            widget.setEnabled(not active)
        self.progress.setVisible(active)
        self.progress.setRange(0, 0)
        self.close_button.setText("Cancel download" if active else "Close")

    def pull_event(self, event):
        status = event.get("status", "")
        total = event.get("total", 0)
        if total and total >= self.largest_blob:
            self.largest_blob = total
            complete = event.get("completed", 0)
            self.progress.setRange(0, 1000)
            self.progress.setValue(round(1000 * complete / total))
            self.status.setText(
                f"Downloading model weights  {complete / 1e9:.2f} / {total / 1e9:.2f} GB"
            )
        elif not total and status:
            self.status.setText(status.capitalize() + "…")
        self.success |= status == "success"

    def pull_finished(self, tag):
        if not self.success:
            self.pull_failed("Ollama ended the download before reporting success.")
            return
        self.request = None
        self.downloaded = True
        self.selected = tag if ":" in tag else f"{tag}:latest"
        self.accept()

    def pull_failed(self, error):
        self.request = None
        self.set_downloading(False)
        self.status.setText(f"Download failed. {error}")

    def reject(self):
        if self.request:
            self.request.abort()
            self.request = None
        super().reject()


class SettingsDialog(QDialog):
    def __init__(self, settings, parent):
        super().__init__(parent)
        self.setWindowTitle("Generation settings")
        self.resize(460, 345)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(14)
        layout.addWidget(label("Generation settings", "heading"))
        layout.addWidget(
            label("A smaller context leaves more memory for model weights.", "muted", wrap=True)
        )
        form = QFormLayout()
        form.setVerticalSpacing(9)
        self.profile = Select()
        self.profile.addItems([*PROFILES, "Custom"])
        self.context = QSpinBox()
        self.context.setRange(512, 32768)
        self.context.setSingleStep(512)
        self.context.setValue(settings["context"])
        self.output = QSpinBox()
        self.output.setRange(32, self.context.value() // 2)
        self.output.setSingleStep(128)
        self.output.setValue(settings["output"])
        self.temperature = QDoubleSpinBox()
        self.temperature.setRange(0, 2)
        self.temperature.setSingleStep(0.1)
        self.temperature.setValue(settings["temperature"])
        self.keep_alive = Select()
        self.keep_alive.addItems(["0", "1m", "5m", "15m", "30m"])
        self.keep_alive.setCurrentText(settings["keep_alive"])
        for name, field in (
            ("&Profile", self.profile),
            ("&Context tokens", self.context),
            ("&Output tokens", self.output),
            ("&Temperature", self.temperature),
            ("Keep model &loaded", self.keep_alive),
        ):
            caption = QLabel(name)
            caption.setBuddy(field)
            form.addRow(caption, field)
        layout.addLayout(form)
        self.context.valueChanged.connect(lambda value: self.output.setMaximum(value // 2))
        self.context.valueChanged.connect(self.match_profile)
        self.output.valueChanged.connect(self.match_profile)
        self.match_profile()
        self.profile.activated.connect(self.apply_profile)
        layout.addStretch()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def match_profile(self):
        pair = self.context.value(), self.output.value()
        self.profile.setCurrentText(
            next((name for name, values in PROFILES.items() if values == pair), "Custom")
        )

    def apply_profile(self, index):
        preset = self.profile.itemText(index)
        if preset in PROFILES:
            context, output = PROFILES[preset]
            self.context.setValue(context)
            self.output.setValue(output)

    def values(self):
        return {
            "context": self.context.value(),
            "output": self.output.value(),
            "temperature": self.temperature.value(),
            "keep_alive": self.keep_alive.currentText(),
        }


class ReviewDialog(QDialog):
    def __init__(self, file, replacement, parent):
        super().__init__(parent)
        self.file = file
        self.replacement = replacement
        self.setWindowTitle("Review proposed edit")
        self.resize(780, 540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.addWidget(label("Review proposed edit", "heading"))
        layout.addWidget(label(file.name, "mono", wrap=True))
        diff = QTextBrowser()
        diff.setAccessibleName("Proposed changes")
        diff.setFont(mono_font())
        diff.setLineWrapMode(QTextBrowser.LineWrapMode.NoWrap)
        changes = file.diff(replacement)
        lines = []
        for change in changes:
            if change.endswith("\n"):
                rendered = escape(change.rstrip("\r\n"))
            else:
                rendered = escape(change) + "\n\\ No newline at end of file"
            color = "#edf2fc"
            if change.startswith("+"):
                color = "#8bdac7"
            elif change.startswith("-"):
                color = "#ffaeb0"
            elif change.startswith("@@"):
                color = "#aabaff"
            lines.append(f'<span style="color:{color}">{rendered}</span>')
        diff.setHtml(
            "<pre>" + "\n".join(lines or ["The proposed file matches the original."]) + "</pre>"
        )
        layout.addWidget(diff, 1)
        self.status = label("", "muted", wrap=True)
        layout.addWidget(self.status)
        actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        apply = QPushButton("Apply to file", objectName="primary")
        apply.setEnabled(bool(changes))
        apply.setAutoDefault(False)
        apply.clicked.connect(self.apply)
        actions.addButton(apply, QDialogButtonBox.ButtonRole.ActionRole)
        actions.rejected.connect(self.reject)
        layout.addWidget(actions)

    def apply(self):
        try:
            self.file.apply(self.replacement)
        except (OSError, ValueError) as error:
            self.status.setText(str(error))
        else:
            self.accept()
