import os
import logging
from pathlib import Path
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTabWidget,
    QLabel, QLineEdit, QPushButton, QFormLayout, QGroupBox,
    QSpinBox, QComboBox, QDateEdit, QStackedWidget, QCheckBox,
    QProgressBar, QTextEdit, QStatusBar, QFileDialog, QListWidget,
    QListWidgetItem, QSplitter, QMessageBox, QButtonGroup, QRadioButton
)
from PyQt6.QtCore import Qt, QDate, pyqtSlot
from PyQt6.QtGui import QFont, QPixmap

from views.components.pdf_viewer import PDFViewerWidget
from views.components.captcha_dialog import CaptchaDialog
from viewmodels.scraper_viewmodel import ScraperViewModel
from viewmodels.audio_viewmodel import AudioViewModel
from viewmodels.rag_viewmodel import RAGViewModel

logger = logging.getLogger(__name__)

class MainWindow(QMainWindow):
    def __init__(self, scraper_vm: ScraperViewModel, audio_vm: AudioViewModel, rag_vm: RAGViewModel, config_service):
        super().__init__()
        self.scraper_vm = scraper_vm
        self.audio_vm = audio_vm
        self.rag_vm = rag_vm
        self.config_service = config_service

        self.setWindowTitle("Supreme Court Judgement Downloader")
        self.resize(1100, 800)

        self._setup_ui()
        self._load_settings()
        self._connect_signals()

    @pyqtSlot(str)
    def _on_manual_captcha_required(self, captcha_path: str):
        dialog = CaptchaDialog(captcha_path, self)
        if dialog.exec() == CaptchaDialog.DialogCode.Accepted:
            solution = dialog.get_solution()
            self.scraper_vm.submit_captcha(solution)
        else:
            self.scraper_vm.submit_captcha("") # Cancel/Empty solution

    def _setup_ui(self):
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.central_widget.setStyleSheet("background-color: #222; color: #EEE;")
        
        self.main_layout = QVBoxLayout(self.central_widget)
        
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #444; }
            QTabBar::tab { background: #333; color: #AAA; padding: 8px 12px; border-top-left-radius: 4px; border-top-right-radius: 4px; margin-right: 2px; }
            QTabBar::tab:selected { background: #444; color: white; font-weight: bold; border-bottom: 2px solid #007ACC; }
        """)

        # Tab Instances
        self.downloader_tab = QWidget()
        self.viewer_tab = QWidget()
        self.research_tab = QWidget()
        self.notebooklm_tab = QWidget()
        self.telegram_tab = QWidget()
        self.batch_tab = QWidget()

        self._setup_downloader_tab()
        self._setup_viewer_tab()
        self._setup_research_tab()
        self._setup_notebooklm_tab()
        self._setup_telegram_tab()
        self._setup_batch_tab()

        self.tabs.addTab(self.downloader_tab, "⬇ Downloader")
        self.tabs.addTab(self.viewer_tab, "📄 Viewer")
        self.tabs.addTab(self.research_tab, "🤖 Legal Research")
        self.tabs.addTab(self.notebooklm_tab, "📓 NotebookLM")
        self.tabs.addTab(self.telegram_tab, "✈ Telegram")
        self.tabs.addTab(self.batch_tab, "📦 Batch Tools")

        self.main_layout.addWidget(self.tabs)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")

    def _setup_downloader_tab(self):
        layout = QVBoxLayout(self.downloader_tab)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        title = QLabel("⚖️ Supreme Court Judgement Downloader")
        title.setFont(QFont("Arial", 16, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        # Config Group
        config_group = QGroupBox("Configuration")
        config_group.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #444; border-radius: 6px; margin-top: 6px; padding-top: 10px; }")
        form = QFormLayout(config_group)

        # Download Path
        path_layout = QHBoxLayout()
        self.edit_download_path = QLineEdit()
        self.btn_browse = QPushButton("Browse...")
        path_layout.addWidget(self.edit_download_path)
        path_layout.addWidget(self.btn_browse)
        form.addRow("Download Folder:", path_layout)

        # API Key
        self.edit_api_key = QLineEdit()
        self.edit_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Gemini API Key:", self.edit_api_key)

        # Mode Selection
        mode_layout = QHBoxLayout()
        self.mode_group = QButtonGroup(self)
        self.radio_year = QRadioButton("By Year")
        self.radio_range = QRadioButton("By Date Range")
        self.mode_group.addButton(self.radio_year)
        self.mode_group.addButton(self.radio_range)
        mode_layout.addWidget(self.radio_year)
        mode_layout.addWidget(self.radio_range)
        mode_layout.addStretch()
        form.addRow("Mode:", mode_layout)

        # Dynamic Inputs
        self.input_stack = QStackedWidget()
        
        # Year Page
        year_widget = QWidget()
        year_layout = QHBoxLayout(year_widget)
        self.spin_year = QSpinBox()
        self.spin_year.setRange(1950, datetime.now().year)
        self.spin_year.setValue(datetime.now().year)
        year_layout.addWidget(QLabel("Year:"))
        year_layout.addWidget(self.spin_year)
        year_layout.addStretch()
        
        # Range Page
        range_widget = QWidget()
        range_layout = QHBoxLayout(range_widget)
        self.date_start = QDateEdit(QDate.currentDate())
        self.date_end = QDateEdit(QDate.currentDate())
        range_layout.addWidget(QLabel("Start:"))
        range_layout.addWidget(self.date_start)
        range_layout.addWidget(QLabel("End:"))
        range_layout.addWidget(self.date_end)
        range_layout.addStretch()

        self.input_stack.addWidget(year_widget)
        self.input_stack.addWidget(range_widget)
        form.addRow("Period:", self.input_stack)

        layout.addWidget(config_group)

        # Buttons
        btn_layout = QHBoxLayout()
        self.btn_start = QPushButton("▶ Start Downloading")
        self.btn_stop = QPushButton("⏹ Stop")
        self.btn_stop.setEnabled(False)
        btn_layout.addWidget(self.btn_start, 3)
        btn_layout.addWidget(self.btn_stop, 1)
        layout.addLayout(btn_layout)

        # Progress & Logs
        self.progress_bar = QProgressBar()
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        self.log_viewer = QTextEdit()
        self.log_viewer.setReadOnly(True)
        self.log_viewer.setStyleSheet("background-color: #1E1E1E; color: #D4D4D4; font-family: monospace;")
        layout.addWidget(self.log_viewer)

    def _setup_viewer_tab(self):
        layout = QVBoxLayout(self.viewer_tab)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: File List
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        
        filter_group = QGroupBox("Filter")
        f_layout = QVBoxLayout(filter_group)
        self.combo_view_year = QComboBox()
        self.combo_view_month = QComboBox()
        f_layout.addWidget(QLabel("Year:"))
        f_layout.addWidget(self.combo_view_year)
        f_layout.addWidget(QLabel("Month:"))
        f_layout.addWidget(self.combo_view_month)
        
        self.file_list = QListWidget()
        left_layout.addWidget(filter_group)
        left_layout.addWidget(self.file_list)

        # Right: PDF Viewer
        self.pdf_viewer = PDFViewerWidget()

        splitter.addWidget(left_widget)
        splitter.addWidget(self.pdf_viewer)
        splitter.setStretchFactor(1, 3)
        layout.addWidget(splitter)

    def _setup_research_tab(self):
        layout = QVBoxLayout(self.research_tab)
        layout.addWidget(QLabel("Local RAG Search & Legal Analysis"))
        
        self.edit_rag_query = QLineEdit()
        self.edit_rag_query.setPlaceholderText("Enter legal question or keywords...")
        layout.addWidget(self.edit_rag_query)
        
        self.btn_rag_search = QPushButton("🔍 Search Local Database")
        layout.addWidget(self.btn_rag_search)
        
        self.rag_results = QTextEdit()
        self.rag_results.setReadOnly(True)
        layout.addWidget(self.rag_results)

    def _setup_notebooklm_tab(self):
        layout = QVBoxLayout(self.notebooklm_tab)
        layout.addWidget(QLabel("NotebookLM Integration"))
        
        # This would eventually contain notebook selection, etc.
        self.btn_nlm_login = QPushButton("🔑 Login to NotebookLM")
        layout.addWidget(self.btn_nlm_login)
        
        self.nlm_status = QLabel("Not Logged In")
        layout.addWidget(self.nlm_status)

    def _setup_telegram_tab(self):
        layout = QVBoxLayout(self.telegram_tab)
        form = QFormLayout()
        self.edit_tele_token = QLineEdit()
        self.edit_tele_chatid = QLineEdit()
        form.addRow("Bot Token:", self.edit_tele_token)
        form.addRow("Chat ID:", self.edit_tele_chatid)
        layout.addLayout(form)
        
        self.btn_save_tele = QPushButton("Save Telegram Settings")
        layout.addWidget(self.btn_save_tele)
        layout.addStretch()

    def _setup_batch_tab(self):
        layout = QVBoxLayout(self.batch_tab)
        layout.addWidget(QLabel("Batch Summarization & Processing"))
        self.btn_batch_sum = QPushButton("▶ Start Batch Summarization")
        layout.addWidget(self.btn_batch_sum)
        layout.addStretch()

    def _load_settings(self):
        config = self.config_service.config
        self.edit_download_path.setText(config.get("download_path", str(Path.cwd() / "judgements")))
        self.edit_api_key.setText(config.get("api_key", ""))
        self.edit_tele_token.setText(config.get("tele_token", ""))
        self.edit_tele_chatid.setText(config.get("tele_chatid", ""))
        
        if config.get("mode") == "range":
            self.radio_range.setChecked(True)
            self.input_stack.setCurrentIndex(1)
        else:
            self.radio_year.setChecked(True)
            self.input_stack.setCurrentIndex(0)

    def _save_settings(self):
        settings = {
            "download_path": self.edit_download_path.text(),
            "api_key": self.edit_api_key.text(),
            "tele_token": self.edit_tele_token.text(),
            "tele_chatid": self.edit_tele_chatid.text(),
            "mode": "range" if self.radio_range.isChecked() else "year"
        }
        self.config_service.save_config(settings)

    def _connect_signals(self):
        # Downloader
        self.btn_browse.clicked.connect(self._on_browse)
        self.btn_start.clicked.connect(self._on_start_scraping)
        self.btn_stop.clicked.connect(self._on_stop_scraping)
        self.radio_year.toggled.connect(lambda: self.input_stack.setCurrentIndex(0))
        self.radio_range.toggled.connect(lambda: self.input_stack.setCurrentIndex(1))

        # ViewModel Signals
        self.scraper_vm.progress_updated.connect(self._update_log)
        self.scraper_vm.scraping_finished.connect(self._on_scraping_finished)
        self.scraper_vm.error_occurred.connect(self._on_error)
        self.scraper_vm.manual_captcha_required.connect(self._on_manual_captcha_required)

        # Viewer
        self.file_list.itemDoubleClicked.connect(self._on_file_selected)
        self.pdf_viewer.btn_summarize.clicked.connect(self._on_summarize_request)
        self.combo_view_year.currentTextChanged.connect(self._on_viewer_year_changed)
        self.combo_view_month.currentTextChanged.connect(self._on_viewer_month_changed)
        self.tabs.currentChanged.connect(self._on_tab_changed)

        # Audio VM Signals
        self.audio_vm.summary_ready.connect(self._on_summary_ready)
        self.audio_vm.error_occurred.connect(self._on_error)

        # RAG
        self.btn_rag_search.clicked.connect(self._on_rag_search)
        self.rag_vm.answer_ready.connect(self.rag_results.setPlainText)

    def _on_tab_changed(self, index):
        if self.tabs.widget(index) == self.viewer_tab:
            self._refresh_viewer_years()

    def _get_download_path(self):
        return Path(self.edit_download_path.text())

    def _refresh_viewer_years(self):
        current_year = self.combo_view_year.currentText()
        self.combo_view_year.blockSignals(True)
        self.combo_view_year.clear()
        
        base_dir = self._get_download_path()
        if base_dir.exists() and base_dir.is_dir():
            years = sorted([d.name for d in base_dir.iterdir() if d.is_dir()], reverse=True)
            self.combo_view_year.addItems(years)
            
            if current_year in years:
                self.combo_view_year.setCurrentText(current_year)
            elif years:
                self.combo_view_year.setCurrentIndex(0)
                
        self.combo_view_year.blockSignals(False)
        self._on_viewer_year_changed(self.combo_view_year.currentText())

    def _on_viewer_year_changed(self, year):
        current_month = self.combo_view_month.currentText()
        self.combo_view_month.blockSignals(True)
        self.combo_view_month.clear()
        
        if year:
            year_dir = self._get_download_path() / year
            if year_dir.exists() and year_dir.is_dir():
                months = sorted([d.name for d in year_dir.iterdir() if d.is_dir()])
                self.combo_view_month.addItems(months)
                
                if current_month in months:
                    self.combo_view_month.setCurrentText(current_month)
                elif months:
                    self.combo_view_month.setCurrentIndex(0)
                    
        self.combo_view_month.blockSignals(False)
        self._on_viewer_month_changed(self.combo_view_month.currentText())

    def _on_viewer_month_changed(self, month):
        self.file_list.clear()
        year = self.combo_view_year.currentText()
        if year and month:
            month_dir = self._get_download_path() / year / month
            if month_dir.exists() and month_dir.is_dir():
                files = sorted([f for f in month_dir.rglob('*') if f.is_file() and f.suffix.lower() == '.pdf'])
                for f in files:
                    item = QListWidgetItem(f.name)
                    item.setData(Qt.ItemDataRole.UserRole, str(f))
                    self.file_list.addItem(item)

    def _on_browse(self):
        path = QFileDialog.getExistingDirectory(self, "Select Download Directory", self.edit_download_path.text())
        if path:
            self.edit_download_path.setText(path)

    def _on_start_scraping(self):
        self._save_settings()
        self.log_viewer.clear()
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress_bar.show()
        self.progress_bar.setRange(0, 0)
        
        if self.radio_year.isChecked():
            year = str(self.spin_year.value())
            # For simplicity, assuming scraping whole year if month not selected
            # Note: ScraperViewModel might need adjustment for year vs range
            self.scraper_vm.start_scraping(f"01-01-{year}", f"31-12-{year}")
        else:
            start = self.date_start.date().toString("dd-MM-yyyy")
            end = self.date_end.date().toString("dd-MM-yyyy")
            self.scraper_vm.start_scraping(start, end)

    def _on_stop_scraping(self):
        self.scraper_vm.cancel_scraping()
        self.btn_stop.setEnabled(False)

    def _on_scraping_finished(self, judgments):
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress_bar.hide()
        self._update_log(f"✅ Scraping completed. Found {len(judgments)} judgments.")

    def _update_log(self, msg):
        self.log_viewer.append(msg)
        self.status_bar.showMessage(msg)

    def _on_error(self, error_msg):
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress_bar.hide()
        QMessageBox.critical(self, "Error", error_msg)

    def _on_file_selected(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.pdf_viewer.load_document(path)

    def _on_summarize_request(self):
        if self.pdf_viewer.current_path:
            lang = self.pdf_viewer.lang_combo.currentText()
            self.audio_vm.generate_summary(Path(self.pdf_viewer.current_path), lang)

    def _on_summary_ready(self, summary):
        QMessageBox.information(self, "Summary", summary)

    def _on_rag_search(self):
        query = self.edit_rag_query.text()
        if query:
            self.rag_vm.ask_local(query)
