import os
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, 
    QComboBox, QScrollArea, QProgressBar, QDialog, QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal, QUrl
from PyQt6.QtGui import QPixmap, QImage
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
import fitz  # PyMuPDF

class PDFViewerWidget(QWidget):
    """
    A reusable PDF viewer component.
    Handles rendering and basic navigation.
    Signals are used to communicate with the ViewModel for heavy tasks.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc = None
        self.current_page = 0
        self.current_path = None
        self.zoom_level = 1.0
        
        # Audio Player
        self.player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.player.setAudioOutput(self.audio_output)
        
        self._setup_ui()
        self._connect_internal_signals()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        # Toolbar
        self.toolbar = QWidget()
        self.toolbar.setStyleSheet("background-color: #333; border-bottom: 1px solid #444;")
        tb_layout = QHBoxLayout(self.toolbar)
        tb_layout.setContentsMargins(5, 5, 5, 5)

        self.btn_prev = QPushButton("◀")
        self.btn_next = QPushButton("▶")
        self.btn_zoom_in = QPushButton("➕")
        self.btn_zoom_out = QPushButton("➖")
        
        for btn in [self.btn_prev, self.btn_next, self.btn_zoom_in, self.btn_zoom_out]:
            btn.setFixedSize(30, 30)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #007ACC; color: white; border-radius: 4px; font-weight: bold;
                }
                QPushButton:hover { background-color: #0098FF; }
                QPushButton:disabled { background-color: #555; color: #AAA; }
            """)

        self.lbl_page = QLabel("Page: 0/0")
        self.lbl_page.setStyleSheet("color: white; font-weight: bold;")
        
        # Summary Controls
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["English", "Hindi", "Tamil", "Telugu", "Malayalam", "Kannada", "Bengali", "Marathi", "Gujarati", "Punjabi", "Urdu"])
        self.lang_combo.setStyleSheet("padding: 5px; background-color: #333; color: white; border: 1px solid #555;")
        
        self.btn_summarize = QPushButton("✨ Summarize")
        self.btn_summarize.setStyleSheet("background-color: #007ACC; color: white; padding: 5px 10px; border-radius: 4px;")

        tb_layout.addWidget(self.btn_prev)
        tb_layout.addWidget(self.lbl_page)
        tb_layout.addWidget(self.btn_next)
        tb_layout.addStretch()
        tb_layout.addWidget(self.lang_combo)
        tb_layout.addWidget(self.btn_summarize)
        
        # Audio Controls
        self.btn_play_audio = QPushButton("🎙️ Podcast")
        self.btn_play_audio.setStyleSheet("QPushButton { background-color: #8E44AD; color: white; padding: 5px 10px; border-radius: 4px; font-weight: bold; } QPushButton:hover { background-color: #9B59B6; }")
        tb_layout.addWidget(self.btn_play_audio)
        
        self.btn_delete_podcast = QPushButton("🗑️")
        self.btn_delete_podcast.setFixedSize(30, 30)
        self.btn_delete_podcast.setStyleSheet("background-color: #E74C3C; color: white; border-radius: 4px;")
        self.btn_delete_podcast.setToolTip("Delete Podcast Audio")
        tb_layout.addWidget(self.btn_delete_podcast)
        
        tb_layout.addWidget(self.btn_zoom_out)
        tb_layout.addWidget(self.btn_zoom_in)

        layout.addWidget(self.toolbar)

        # Scroll Area for Image
        self.scroll_area = QScrollArea()
        self.scroll_area.setStyleSheet("background-color: #222; border: none;")
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setWidget(self.image_label)
        self.scroll_area.setWidgetResizable(True)
        
        layout.addWidget(self.scroll_area)

    def _connect_internal_signals(self):
        self.btn_prev.clicked.connect(self.prev_page)
        self.btn_next.clicked.connect(self.next_page)
        self.btn_zoom_in.clicked.connect(self.zoom_in)
        self.btn_zoom_out.clicked.connect(self.zoom_out)
        self.player.playbackStateChanged.connect(self._on_media_state_changed)

    def load_document(self, path):
        if not path or not os.path.exists(path):
            return
        
        try:
            if self.doc:
                self.doc.close()
            
            self.doc = fitz.open(path)
            self.current_path = path
            self.current_page = 0
            self.zoom_level = 1.0
            self._update_ui_state()
            self._show_page()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not load PDF: {e}")
            self.doc = None

    def close_document(self):
        if self.doc:
            self.doc.close()
            self.doc = None
        self.image_label.clear()
        self.lbl_page.setText("Page: 0/0")
        self._update_ui_state()

    def _show_page(self):
        if not self.doc:
            return
        
        try:
            page = self.doc.load_page(self.current_page)
            mat = fitz.Matrix(self.zoom_level, self.zoom_level)
            pix = page.get_pixmap(matrix=mat)
            
            img_format = QImage.Format.Format_RGBA8888 if pix.alpha else QImage.Format.Format_RGB888
            qimg = QImage(pix.samples, pix.width, pix.height, pix.stride, img_format)
            
            self.image_label.setPixmap(QPixmap.fromImage(qimg))
            self.lbl_page.setText(f"Page: {self.current_page + 1}/{len(self.doc)}")
        except Exception as e:
            self.image_label.setText(f"Error rendering page: {e}")

    def next_page(self):
        if self.doc and self.current_page < len(self.doc) - 1:
            self.current_page += 1
            self._show_page()
            self._update_ui_state()

    def prev_page(self):
        if self.doc and self.current_page > 0:
            self.current_page -= 1
            self._show_page()
            self._update_ui_state()

    def zoom_in(self):
        self.zoom_level += 0.2
        self._show_page()

    def zoom_out(self):
        if self.zoom_level > 0.4:
            self.zoom_level -= 0.2
            self._show_page()

    def _update_ui_state(self):
        has_doc = self.doc is not None
        self.btn_zoom_in.setEnabled(has_doc)
        self.btn_zoom_out.setEnabled(has_doc)
        self.btn_summarize.setEnabled(has_doc)
        self.btn_play_audio.setEnabled(has_doc)
        
        if has_doc:
            self.btn_prev.setEnabled(self.current_page > 0)
            self.btn_next.setEnabled(self.current_page < len(self.doc) - 1)
        else:
            self.btn_prev.setEnabled(False)
            self.btn_next.setEnabled(False)

    def _on_media_state_changed(self, state):
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.btn_play_audio.setText("⏸ Pause")
        else:
            self.btn_play_audio.setText("🎙️ Podcast")

    def play_audio(self, audio_path):
        if not os.path.exists(audio_path):
            return
        
        if self.player.source().toLocalFile() != audio_path:
            self.player.setSource(QUrl.fromLocalFile(audio_path))
        
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def stop_audio(self):
        self.player.stop()
        self.player.setSource(QUrl())
