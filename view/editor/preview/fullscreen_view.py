"""Aperçu en plein écran : la même image que le panneau Aperçu, sur fond noir."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from view.editor.preview.video_view import VideoView


class FullscreenView(QWidget):
    play_toggled = pyqtSignal()
    closed = pyqtSignal()

    def __init__(self, aspect: float, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Aperçu — Clipso")
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, Qt.GlobalColor.black)
        self.setPalette(palette)
        self.setAutoFillBackground(True)
        self.setCursor(Qt.CursorShape.BlankCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.videoView = VideoView()
        self.videoView.rounded = False
        # sinon l'aperçu garde les clics, et le double-clic ne ferme plus
        self.videoView.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.videoView.set_aspect(aspect)
        layout.addWidget(self.videoView)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif event.key() == Qt.Key.Key_Space:
            self.play_toggled.emit()
        else:
            super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.close()

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)
