from html import escape

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QWidget,
)

INK = "#161c2d"
PANEL = "#1c2437"
FIELD = "#212b40"
LINE = "#34425c"
TEXT = "#edf2fc"
MUTED = "#a2b1ca"
ACCENT = "#aabaff"
MINT = "#8bdac7"

STYLE = f"""
QWidget {{ color: {TEXT}; font-family: 'Segoe UI'; font-size: 13px; }}
QMainWindow, QDialog {{ background: {INK}; }}
QFrame#header, QFrame#rail, QFrame#runtime, QFrame#footer {{ background: {PANEL}; }}
QFrame#header, QFrame#modelbar {{ border-bottom: 1px solid {LINE}; }}
QFrame#rail {{ border-right: 1px solid {LINE}; }}
QFrame#runtime {{ border-left: 1px solid {LINE}; }}
QFrame#footer {{ border-top: 1px solid {LINE}; }}
QFrame#rule {{ background: {LINE}; max-height: 1px; }}
QFrame#composer {{ background: {FIELD}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#composer[active="true"] {{ border: 1px solid {ACCENT}; }}
QFrame#tile {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px; }}
QLabel#brand {{ font-size: 19px; font-weight: 700; }}
QLabel#heading {{ font-size: 19px; font-weight: 650; }}
QLabel#hero {{ font-size: 32px; font-weight: 700; }}
QLabel#muted, QLabel#hint {{ color: {MUTED}; }}
QLabel#hint {{ font-size: 12px; }}
QLabel#section {{ color: {MUTED}; font-size: 12px; font-weight: 650; }}
QLabel#reading, QLabel#mono, QLabel#status {{
    font-family: 'Cascadia Mono', Consolas; font-size: 12px;
}}
QLabel#reading {{ font-size: 37px; font-weight: 650; color: {MINT}; }}
QLabel#status[online="true"] {{ color: {MINT}; }}
QLabel#status[online="false"] {{ color: #efbf99; }}
QPushButton, QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
    border: 1px solid {LINE}; border-radius: 6px; padding: 6px 10px;
    background: {FIELD}; min-height: 20px;
}}
QPushButton:hover, QComboBox:hover {{ background: #303e59; }}
QPushButton:pressed {{ background: #27334a; }}
QPushButton:checked {{ background: #303e59; border-color: #6579a0; }}
QPushButton:disabled, QComboBox:disabled {{ color: #8494ae; background: {PANEL}; }}
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QListWidget:focus {{ border: 1px solid {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: #192442; font-weight: 700; }}
QPushButton#primary:hover {{ background: #c4ceff; }}
QPushButton#primary:focus {{ border: 1px solid white; }}
QPushButton#primary:disabled {{ background: #38445d; color: #a6b1c9; }}
QPushButton#quiet {{ background: transparent; border-color: transparent; text-align: left; }}
QPushButton#quiet:hover {{ background: {FIELD}; }}
QPushButton#quiet:focus {{ border-color: {ACCENT}; }}
QPushButton#quiet:checked {{ background: {FIELD}; }}
QComboBox {{ padding-right: 24px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ selection-background-color: #364b71; background: {FIELD}; }}
QListWidget {{ background: transparent; border: 1px solid transparent; border-radius: 6px;
    outline: 0; padding: 2px; }}
QListWidget::item {{ padding: 9px 8px; border-radius: 5px; }}
QListWidget::item:selected {{ color: {TEXT}; background: #303e5d; }}
QListWidget::item:hover:!selected {{ background: {FIELD}; }}
QTextBrowser, QPlainTextEdit {{ background: transparent; border: 0; }}
QTextBrowser:focus {{ border: 1px solid {LINE}; }}
QPlainTextEdit#diff {{ background: {FIELD}; padding: 6px; border: 1px solid {LINE}; }}
QScrollBar:vertical {{ width: 10px; background: transparent; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #4a5b79; border-radius: 3px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ border: 1px solid {LINE}; background: {INK}; border-radius: 5px;
    min-height: 12px; text-align: center; }}
QProgressBar::chunk {{ background: #477e78; border-radius: 4px; }}
QToolTip {{ color: {TEXT}; background: {FIELD}; border: 1px solid {LINE}; }}
"""


def apply_theme(app):
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, INK),
        (QPalette.ColorRole.Base, INK),
        (QPalette.ColorRole.AlternateBase, PANEL),
        (QPalette.ColorRole.Text, TEXT),
        (QPalette.ColorRole.WindowText, TEXT),
        (QPalette.ColorRole.Button, FIELD),
        (QPalette.ColorRole.ButtonText, TEXT),
        (QPalette.ColorRole.Highlight, ACCENT),
        (QPalette.ColorRole.HighlightedText, INK),
        (QPalette.ColorRole.Link, ACCENT),
        (QPalette.ColorRole.PlaceholderText, MUTED),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)


def label(text="", style=None, *, wrap=False):
    result = QLabel(text)
    result.setTextFormat(Qt.TextFormat.PlainText)
    if style:
        result.setObjectName(style)
    result.setWordWrap(wrap)
    return result


def button(text, action, style=None):
    result = QPushButton(text)
    if style:
        result.setObjectName(style)
    result.clicked.connect(action)
    return result


class Select(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        offset = self.width() - 14
        center = self.height() / 2
        painter.setPen(QPen(QColor(MUTED), 1.5))
        painter.drawPath(
            Mark.path((offset - 4, center - 2), (offset, center + 2), (offset + 4, center - 2))
        )


class Mark(QWidget):
    def __init__(self, scale=36):
        super().__init__()
        self.setFixedSize(scale, scale)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.width() / 36, self.height() / 36)
        painter.setPen(QPen(QColor("#53668c"), 1))
        painter.setBrush(QColor("#2b3956"))
        painter.drawRoundedRect(0.7, 0.7, 34.6, 34.6, 8, 8)
        pen = QPen(QColor(ACCENT), 2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(self.path((10, 20), (14, 14), (18, 23), (23, 12), (27, 17)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(MINT))
        painter.drawEllipse(QPointF(26.8, 17), 2, 2)

    @staticmethod
    def path(*points):
        path = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            path.lineTo(QPointF(*point))
        return path


class HistoryGraph(QWidget):
    def __init__(self):
        super().__init__()
        self.values = []
        self.setMinimumHeight(66)
        self.setMaximumHeight(76)
        self.setAccessibleName("Recent generation throughput")

    def show_values(self, values):
        self.values = values[-12:]
        self.setAccessibleDescription(
            ", ".join(f"{value:.1f}" for value in self.values) + " tokens per second"
        )
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        start, baseline = 3, height - 8
        painter.setPen(QPen(QColor(LINE), 1))
        for fraction in (0, 0.5, 1):
            y = int(8 + fraction * (height - 16))
            painter.drawLine(start, y, width - 3, y)
        if not self.values:
            return
        maximum = max(1, max(self.values)) * 1.12
        step = (width - 10) / 11
        points = [
            (
                start + (index + 12 - len(self.values)) * step,
                baseline - (height - 16) * value / maximum,
            )
            for index, value in enumerate(self.values)
        ]
        painter.setPen(QPen(QColor(MINT), 2))
        painter.drawPath(Mark.path(*points))
        painter.setBrush(QColor(MINT))
        painter.drawEllipse(QPointF(*points[-1]), 2.7, 2.7)


class Composer(QPlainTextEdit):
    def __init__(self, submit, focus_changed):
        super().__init__()
        self.submit = submit
        self.focus_changed = focus_changed
        self.setPlaceholderText("Ask about your code or describe a change…")
        self.setAccessibleName("Message")
        self.setTabChangesFocus(True)
        self.setFixedHeight(74)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.submit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.focus_changed(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.focus_changed(False)


class Transcript(QTextBrowser):
    def __init__(self):
        super().__init__()
        self.setAccessibleName("Conversation")
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.document().setDocumentMargin(22)
        self.setMinimumWidth(240)
        self.document().setDefaultStyleSheet(f"""
            pre {{ background: {FIELD}; color: {TEXT}; padding: 12px; }}
            code {{ font-family: Consolas; color: #c4d2fa; }}
            a {{ color: {ACCENT}; }}
        """)

    def loadResource(self, _kind, _url):
        return None

    def render(self, messages):
        self.clear()
        cursor = QTextCursor(self.document())
        for item in messages:
            self._title(cursor, "You" if item["role"] == "user" else "Assistant")
            if item["role"] == "assistant":
                features = (
                    QTextDocument.MarkdownFeature.MarkdownDialectGitHub
                    | QTextDocument.MarkdownFeature.MarkdownNoHTML
                )
                cursor.insertMarkdown(item["content"], features)
            else:
                cursor.insertText(item["content"])
            cursor.insertBlock()
            cursor.insertBlock()
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def begin_stream(self):
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._title(cursor, "Assistant")

    def append_chunk(self, content):
        scroll = self.verticalScrollBar()
        follow = scroll.value() >= scroll.maximum() - 20
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(content)
        if follow:
            scroll.setValue(scroll.maximum())

    @staticmethod
    def _title(cursor, text):
        cursor.insertHtml(f'<span style="color:{ACCENT};font-weight:700">{escape(text)}</span>')
        cursor.insertBlock()
        default = cursor.document().defaultFont()
        fmt = cursor.charFormat()
        fmt.setForeground(QColor(TEXT))
        fmt.setFont(default)
        cursor.setCharFormat(fmt)


def refresh_style(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def mono_font():
    return QFont("Consolas", 10)


def copy_text(text):
    QApplication.clipboard().setText(text)
