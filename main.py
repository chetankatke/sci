import sys
import os
import logging
from pathlib import Path
from PyQt6.QtWidgets import QApplication

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.services.config_service import ConfigService
from src.services.ai_service import AIService
from src.services.scraper_service import ScraperService
from src.services.audio_service import AudioService
from src.services.rag_service import RAGService
from src.services.notebooklm_service import NotebookLMService
from src.services.telegram_service import TelegramService
from src.viewmodels.scraper_viewmodel import ScraperViewModel
from src.viewmodels.audio_viewmodel import AudioViewModel
from src.viewmodels.rag_viewmodel import RAGViewModel
from src.views.main_window import MainWindow

def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler("app.log"),
            logging.StreamHandler(sys.stdout)
        ]
    )

def main():
    setup_logging()
    logger = logging.getLogger("main")
    logger.info("Starting SupremeCourtDownloader...")

    from dotenv import load_dotenv
    load_dotenv()

    app = QApplication(sys.argv)
    
    # 1. Services
    config_service = ConfigService()
    
    # Priority: 1. Config file, 2. Environment variable
    api_key = config_service.get("gemini_api_key") or os.getenv("GEMINI_API_KEY", "")
    download_path = Path(config_service.get("download_path", os.path.join(os.getcwd(), "judgements")))
    
    ai_service = AIService(api_key)
    scraper_service = ScraperService(download_path, ai_service)
    audio_service = AudioService(api_key)
    rag_service = RAGService(ai_service)
    notebook_service = NotebookLMService(api_key=api_key)
    
    # 2. ViewModels
    scraper_vm = ScraperViewModel(scraper_service)
    audio_vm = AudioViewModel(audio_service)
    rag_vm = RAGViewModel(rag_service, notebook_service)
    
    # 3. View
    window = MainWindow(scraper_vm, audio_vm, rag_vm, config_service)
    window.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
