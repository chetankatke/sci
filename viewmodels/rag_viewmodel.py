import asyncio
import logging
from typing import List, Optional, Dict, Any, Set
from PyQt6.QtCore import QObject, pyqtSignal, QThread, pyqtSlot

from src.services.rag_service import RAGService
from src.services.notebooklm_service import NotebookLMService
from src.models.judgement import SearchResult
from src.models.ai import AIResponse

logger = logging.getLogger(__name__)

class RAGWorker(QObject):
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
            result = loop.run_until_complete(self.task_fn(*self.args, **self.kwargs))
            self.finished.emit(result)
        except Exception as e:
            logger.exception("Error in RAGWorker")
            self.error.emit(str(e))
        finally:
            loop.close()

class RAGViewModel(QObject):
    # Signals for UI
    operation_started = pyqtSignal(str)
    operation_finished = pyqtSignal(str, object)
    error_occurred = pyqtSignal(str)
    
    # Specific signals
    search_results_ready = pyqtSignal(list)
    answer_ready = pyqtSignal(str)
    notebook_answer_ready = pyqtSignal(object)
    upload_finished = pyqtSignal(bool, str)

    def __init__(self, rag_service: RAGService, notebook_service: NotebookLMService):
        super().__init__()
        self.rag_service = rag_service
        self.notebook_service = notebook_service
        self._threads: List[QThread] = []

    def _run_async(self, task_fn, on_finished_callback, *args, **kwargs):
        thread = QThread()
        worker = RAGWorker(task_fn, *args, **kwargs)
        worker.moveToThread(thread)
        
        thread.started.connect(worker.run)
        worker.finished.connect(on_finished_callback)
        worker.error.connect(self.error_occurred.emit)
        
        worker.finished.connect(thread.quit)
        worker.error.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.error.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        
        # Keep track of threads to prevent garbage collection
        thread.finished.connect(lambda: self._threads.remove(thread) if thread in self._threads else None)
        self._threads.append(thread)
        
        thread.start()
        return thread

    def search_local(self, query: str, n_results: int = 5):
        self.operation_started.emit("Searching local database...")
        self._run_async(
            self.rag_service.search,
            lambda results: self.search_results_ready.emit(results),
            query, n_results
        )

    def ask_local(self, question: str):
        self.operation_started.emit("Asking local RAG...")
        self._run_async(
            self.rag_service.ask_question,
            lambda answer: self.answer_ready.emit(answer),
            question
        )

    def upload_to_notebook(self, file_path: str, store_name: str):
        self.operation_started.emit(f"Uploading {file_path} to {store_name}...")
        self._run_async(
            self.notebook_service.upload_file,
            lambda res: self.upload_finished.emit(res[0], res[1]),
            file_path, store_name
        )

    def ask_notebook(self, question: str, store_names: List[str]):
        self.operation_started.emit("Asking NotebookLM...")
        self._run_async(
            self.notebook_service.ask_question,
            lambda response: self.notebook_answer_ready.emit(response),
            question, store_names
        )

    def add_to_rag(self, doc_id: str, text: str, metadata: Dict[str, Any]):
        self.operation_started.emit(f"Adding {doc_id} to local RAG...")
        self._run_async(
            self.rag_service.add_judgment,
            lambda success: self.operation_finished.emit("add_to_rag", success),
            doc_id, text, metadata
        )
