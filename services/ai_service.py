from google import genai
from google.genai import types
from pathlib import Path
import logging
import asyncio

logger = logging.getLogger(__name__)

class AIService:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = None
        if api_key:
            self.client = genai.Client(api_key=api_key)

    def set_api_key(self, api_key: str):
        """Updates the API key and re-initializes the Gemini client."""
        self.api_key = api_key
        if api_key:
            self.client = genai.Client(api_key=api_key)
        else:
            self.client = None

    async def solve_captcha(self, image_path: Path) -> str | None:
        """
        Uses Gemini to solve the math CAPTCHA.
        """
        if not self.client:
            logger.warning("Gemini API client not initialized. Skipping automatic CAPTCHA solve.")
            return None

        try:
            # Using gemini-2.0-flash as it's efficient for this task
            image_data = image_path.read_bytes()
            
            prompt = (
                "Analyze the attached image and provide ONLY the numerical solution to the math problem "
                "(addition or subtraction). Do not include any other text, explanation, or the original equation. "
                "If you cannot solve it, return '0'."
            )
            
            def call_gemini():
                return self.client.models.generate_content(
                    model='gemini-2.0-flash',
                    contents=[
                        prompt,
                        types.Part.from_bytes(data=image_data, mime_type='image/png')
                    ]
                )

            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(None, call_gemini)
            
            text = response.text.strip()
            
            # Clean up the response to get only digits
            cleaned_text = ''.join(filter(str.isdigit, text))
            
            if cleaned_text:
                logger.info(f"Gemini solved CAPTCHA with answer: {cleaned_text}")
                return cleaned_text
            
            logger.warning(f"Gemini returned an invalid answer: '{text}'")
            return None
        except Exception as e:
            logger.error(f"Error solving CAPTCHA with Gemini: {e}")
            return None

    async def get_embedding(self, text: str) -> list[float] | None:
        """Fetches embedding from Gemini API."""
        if not self.client:
            return None
        try:
            # Truncate if too long for embedding model (approx 10k chars)
            clean_text = text[:10000] 
            
            def call_embed():
                return self.client.models.embed_content(
                    model="text-embedding-004",
                    contents=clean_text
                )
            
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(None, call_embed)
            return response.embeddings[0].values
        except Exception as e:
            logger.error(f"Embedding error: {e}")
            return None

    async def generate_content(self, prompt: str, model: str = "gemini-2.0-flash") -> str:
        """Generates text content using Gemini."""
        if not self.client:
            return "AI Service not initialized."
        try:
            def call_gen():
                return self.client.models.generate_content(
                    model=model,
                    contents=prompt
                )
            
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(None, call_gen)
            return response.text.strip()
        except Exception as e:
            logger.error(f"Generation error: {e}")
            return f"Error: {e}"
