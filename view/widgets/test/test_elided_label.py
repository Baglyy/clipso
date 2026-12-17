from PyQt6.QtCore import Qt

from view.widgets.elided_label import ElidedLabel

LONG = "Vacances à Biarritz - la plage au coucher du soleil.mp4"


def test_shortened_in_the_middle_by_default(qtbot):
    label = ElidedLabel(LONG)
    qtbot.addWidget(label)
    label.show()
    label.resize(100, 20)
    assert label.text().startswith("Vac") and label.text().endswith(".mp4") and "…" in label.text()
    assert label.minimumSizeHint().width() == 0
    label.resize(1000, 20)
    assert label.text() == LONG


def test_shortened_at_the_end(qtbot):
    label = ElidedLabel(LONG, Qt.TextElideMode.ElideRight)
    qtbot.addWidget(label)
    label.show()
    label.resize(100, 20)
    assert label.text().startswith("Vac") and label.text().endswith("…")
