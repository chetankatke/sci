import logging
import httpx
from pathlib import Path
from typing import Tuple, Optional

logger = logging.getLogger(__name__)

class TelegramService:
    def __init__(self, token: str, chat_id: str):
        self.token = token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{token}"

    async def send_message(self, text: str, parse_mode: str = "Markdown") -> Tuple[bool, str]:
        """Sends a text message to the Telegram chat."""
        url = f"{self.base_url}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": parse_mode
        }
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(url, json=payload, timeout=20)
                data = response.json()
                if response.status_code == 200 and data.get("ok"):
                    return True, "Message sent successfully!"
                else:
                    error_desc = data.get('description', 'Unknown error')
                    logger.error(f"Telegram Error: {error_desc}")
                    return False, f"Telegram Error: {error_desc}"
        except Exception as e:
            logger.error(f"Network Error sending Telegram message: {e}")
            return False, f"Network Error: {str(e)}"

    async def send_document(self, file_path: Path, caption: str = "") -> Tuple[bool, str]:
        """Sends a document (PDF/Image) to the Telegram chat."""
        url = f"{self.base_url}/sendDocument"
        try:
            async with httpx.AsyncClient() as client:
                with open(file_path, 'rb') as f:
                    files = {'document': (file_path.name, f)}
                    data = {'chat_id': self.chat_id, 'caption': caption[:1024]} # Telegram limit
                    response = await client.post(url, data=data, files=files, timeout=120)
                    
                    resp_data = response.json()
                    if response.status_code == 200 and resp_data.get("ok"):
                        return True, "Document sent successfully!"
                    else:
                        error_desc = resp_data.get('description', 'Unknown error')
                        logger.error(f"Telegram Error: {error_desc}")
                        return False, f"Telegram Error: {error_desc}"
        except Exception as e:
            logger.error(f"Upload Error sending Telegram document: {e}")
            return False, f"Upload Error: {str(e)}"

    async def get_me(self) -> Tuple[bool, str]:
        """Tests the bot token by calling getMe."""
        url = f"{self.base_url}/getMe"
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url, timeout=10)
                data = response.json()
                if response.status_code == 200 and data.get("ok"):
                    bot_name = data["result"].get("username", "Unknown Bot")
                    return True, f"Connected as @{bot_name}"
                else:
                    return False, f"Invalid Token: {data.get('description', 'Unknown error')}"
        except Exception as e:
            return False, f"Connection Error: {str(e)}"
