import asyncio
import logging
from pathlib import Path
from typing import Optional, Tuple
from PyQt6.QtCore import QObject, pyqtSignal, QThread, pyqtSlot

from src.services.audio_service import AudioService

logger = logging.getLogger(__name__)

class AudioWorker(QObject):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)
    progress = pyqtSignal(str)

    def __init__(self, task_fn, *args, **kwargs):
        super().__init__()
        self.task_fn = task_fn
        self.args = args
        self.kwargs = kwargs

    @pyqtSlot()
    def run(self):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            # Check if task_fn is a coroutine or a normal function
            if asyncio.iscoroutinefunction(self.task_fn):
                result = loop.run_until_complete(self.task_fn(*self.args, **self.kwargs))
            else:
                # If it's a blocking function, we might want to run it in a separate thread 
                # but here it's already in a QThread, so we can just call it.
                # However, for consistency, we'll use run_in_executor if we want it to be "async"
                result = self.task_fn(*self.args, **self.kwargs)
                
            self.finished.emit(result)
        except Exception as e:
            logger.exception("Error in AudioWorker")
            self.error.emit(str(e))
        finally:
            loop.close()

class AudioViewModel(QObject):
    # Signals for UI
    processing_started = pyqtSignal(str)
    processing_finished = pyqtSignal(str, object)
    error_occurred = pyqtSignal(str)
    
    # Specific signals
    summary_ready = pyqtSignal(str)
    script_ready = pyqtSignal(str)
    audio_ready = pyqtSignal(bool, str) # success, error_msg

    def __init__(self, audio_service: AudioService):
        super().__init__()
        self.audio_service = audio_service
        self._threads: list[QThread] = []

    def _run_async(self, task_fn, on_finished_callback, *args, **kwargs):
        thread = QThread()
        worker = AudioWorker(task_fn, *args, **kwargs)
        worker.moveToThread(thread)
        
        thread.started.connect(worker.run)
        worker.finished.connect(on_finished_callback)
        worker.error.connect(self.error_occurred.emit)
        
        worker.finished.connect(thread.quit)
        worker.error.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.error.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        
        thread.finished.connect(lambda: self._threads.remove(thread) if thread in self._threads else None)
        self._threads.append(thread)
        
        thread.start()
        return thread

    def generate_summary(self, pdf_path: Path, language: str = "English"):
        self.processing_started.emit("Extracting text and generating summary...")
        
        async def process():
            text = self.audio_service.extract_text_from_pdf(pdf_path)
            if not text:
                raise Exception("Failed to extract text from PDF")
            return await self.audio_service.generate_summary(text, language)

        self._run_async(process, self.summary_ready.emit)

    def generate_script(self, pdf_path: Path, language: str = "English"):
        self.processing_started.emit("Extracting text and generating podcast script...")
        
        async def process():
            text = self.audio_service.extract_text_from_pdf(pdf_path)
            if not text:
                raise Exception("Failed to extract text from PDF")
            return await self.audio_service.generate_podcast_script(text, language)

        self._run_async(process, self.script_ready.emit)

    def generate_audio(self, script_text: str, output_path: Path, language: str = "English"):
        self.processing_started.emit("Generating audio TTS (this may take a while)...")
        self._run_async(
            self.audio_service.generate_audio_tts,
            lambda res: self.audio_ready.emit(res[0], res[1]),
            script_text, output_path, language
        )
