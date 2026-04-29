import asyncio
import logging
from typing import List, Optional
from PyQt6.QtCore import QObject, pyqtSignal, QThread, pyqtSlot

from src.services.scraper_service import ScraperService
from src.models.judgment import Judgment

logger = logging.getLogger(__name__)

class ScraperWorker(QObject):
    finished = pyqtSignal(list)
    error = pyqtSignal(str)
    progress = pyqtSignal(str)
    manual_captcha_requested = pyqtSignal(str) # Path to captcha image

    def __init__(self, service: ScraperService, start_date: str, end_date: str):
        super().__init__()
        self.service = service
        self.start_date = start_date
        self.end_date = end_date
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    @pyqtSlot()
    def run(self):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            def progress_callback(msg: str):
                self.progress.emit(msg)
            
            def captcha_callback(path: str):
                self.manual_captcha_requested.emit(path)

            judgments = loop.run_until_complete(
                self.service.scrape_judgments(
                    self.start_date, 
                    self.end_date, 
                    progress_callback=progress_callback,
                    request_manual_captcha_callback=captcha_callback
                )
            )
            self.finished.emit(judgments)
        except Exception as e:
            logger.exception("Error in ScraperWorker")
            self.error.emit(str(e))
        finally:
            loop.close()

class ScraperViewModel(QObject):
    progress_updated = pyqtSignal(str)
    scraping_finished = pyqtSignal(list)
    error_occurred = pyqtSignal(str)
    manual_captcha_required = pyqtSignal(str)

    def __init__(self, scraper_service: ScraperService):
        super().__init__()
        self.scraper_service = scraper_service
        self._thread: Optional[QThread] = None
        self._worker: Optional[ScraperWorker] = None

    def start_scraping(self, start_date: str, end_date: str):
        if self._thread and self._thread.isRunning():
            return

        self._thread = QThread()
        self._worker = ScraperWorker(self.scraper_service, start_date, end_date)
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)
        self._worker.progress.connect(self.progress_updated.emit)
        self._worker.manual_captcha_requested.connect(self.manual_captcha_required.emit)
        
        self._worker.finished.connect(self._thread.quit)
        self._worker.error.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._worker.error.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)

        self._thread.start()

    def submit_captcha(self, solution: str):
        """Submit the solution provided by the user via the UI."""
        self.scraper_service.set_manual_captcha_result(solution)

    def cancel_scraping(self):
        if self._worker:
            self._worker.cancel()
        if self._thread and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait()

    def _on_finished(self, judgments: List[Judgment]):
        self.scraping_finished.emit(judgments)

    def _on_error(self, error_msg: str):
        self.error_occurred.emit(error_msg)
