import os
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton
from PyQt6.QtGui import QPixmap
from PyQt6.QtCore import Qt

class CaptchaDialog(QDialog):
    def __init__(self, captcha_path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Solve CAPTCHA")
        self.setFixedSize(300, 200)
        self.setStyleSheet("background-color: #222; color: #EEE;")

        self.layout = QVBoxLayout(self)

        self.img_label = QLabel()
        self.img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(captcha_path)
        self.img_label.setPixmap(pixmap)
        self.layout.addWidget(self.img_label)

        self.instructions = QLabel("Enter the number in the image:")
        self.layout.addWidget(self.instructions)

        self.input_field = QLineEdit()
        self.input_field.setStyleSheet("background-color: #333; border: 1px solid #555; padding: 5px;")
        self.layout.addWidget(self.input_field)

        self.btn_submit = QPushButton("Submit")
        self.btn_submit.setStyleSheet("background-color: #007ACC; color: white; font-weight: bold; padding: 8px;")
        self.btn_submit.clicked.connect(self.accept)
        self.layout.addWidget(self.btn_submit)

        self.input_field.setFocus()

    def get_solution(self):
        return self.input_field.text().strip()
