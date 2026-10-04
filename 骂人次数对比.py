import sys
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


BASE_DIR = Path(__file__).resolve().parent
BACKGROUND_PATH = BASE_DIR / "assets" / "background.png"
NAMES = ("CZX", "MPY", "CZM")
COLORS = {
    "CZX": "#2563eb",
    "MPY": "#db2777",
    "CZM": "#16a34a",
}


class CountCompareWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("骂人次数对比")
        self.resize(760, 460)
        self.counts = {name: 0 for name in NAMES}
        self.bars = {}
        self.value_labels = {}
        self.build_ui()

    def build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        background_rule = ""
        if BACKGROUND_PATH.exists():
            bg_path = str(BACKGROUND_PATH).replace("\\", "/")
            background_rule = f'border-image: url("{bg_path}") 0 0 0 0 stretch stretch;'
        root.setStyleSheet(
            f"""
            QWidget#root {{
                {background_rule}
                font-family: "SimSun", "宋体";
            }}
            QLabel {{
                color: #17324d;
            }}
            QLabel#title {{
                font-size: 26px;
                font-weight: 700;
            }}
            QLabel#name {{
                font-size: 18px;
                font-weight: 700;
                min-width: 58px;
            }}
            QLabel#value {{
                font-size: 16px;
                font-weight: 700;
                min-width: 56px;
            }}
            QProgressBar {{
                height: 28px;
                border: 1px solid rgba(255,255,255,160);
                border-radius: 8px;
                background: rgba(255,255,255,80);
                text-align: center;
                color: #17324d;
            }}
            QPushButton {{
                min-width: 78px;
                min-height: 30px;
                border: none;
                border-radius: 7px;
                background: rgba(255,255,255,180);
                color: #17324d;
            }}
            QPushButton:hover {{
                background: rgba(255,255,255,235);
            }}
            """
        )

        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 22, 28, 24)
        layout.setSpacing(16)

        title = QLabel("骂人次数对比")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        hint = QLabel("点击对应按钮，进度条会实时更新")
        hint.setAlignment(Qt.AlignCenter)
        layout.addWidget(hint)

        for name in NAMES:
            row = QHBoxLayout()
            name_label = QLabel(name)
            name_label.setObjectName("name")
            name_label.setStyleSheet(f"color: {COLORS[name]};")
            value_label = QLabel("0 次")
            value_label.setObjectName("value")
            value_label.setStyleSheet(f"color: {COLORS[name]};")
            bar = QProgressBar()
            bar.setRange(0, 10)
            bar.setValue(0)
            bar.setFormat("%v 次")
            bar.setStyleSheet(
                f"""
                QProgressBar::chunk {{
                    background-color: {COLORS[name]};
                    border-radius: 7px;
                }}
                """
            )
            add_button = QPushButton(f"{name} +1")
            add_button.clicked.connect(lambda checked=False, n=name: self.add_count(n))
            row.addWidget(name_label)
            row.addWidget(bar, 1)
            row.addWidget(value_label)
            row.addWidget(add_button)
            layout.addLayout(row)
            self.bars[name] = bar
            self.value_labels[name] = value_label

        layout.addStretch(1)
        reset_button = QPushButton("全部清零")
        reset_button.clicked.connect(self.reset_counts)
        layout.addWidget(reset_button, alignment=Qt.AlignCenter)

        self.setCentralWidget(root)

    def add_count(self, name):
        self.counts[name] += 1
        maximum = max(10, max(self.counts.values()))
        for key, bar in self.bars.items():
            bar.setMaximum(maximum)
            bar.setValue(self.counts[key])
            self.value_labels[key].setText(f"{self.counts[key]} 次")

    def reset_counts(self):
        self.counts = {name: 0 for name in NAMES}
        for name, bar in self.bars.items():
            bar.setMaximum(10)
            bar.setValue(0)
            self.value_labels[name].setText("0 次")


def main():
    app = QApplication(sys.argv)
    window = CountCompareWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
