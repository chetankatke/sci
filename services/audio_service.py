import logging
import asyncio
import wave
from pathlib import Path
from typing import Tuple, Optional
import fitz  # PyMuPDF
from google.genai import Client, types

logger = logging.getLogger(__name__)

class AudioService:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = Client(api_key=api_key)

    def extract_text_from_pdf(self, pdf_path: Path, max_pages: Optional[int] = None) -> str:
        """Extracts text from a PDF file."""
        try:
            doc = fitz.open(pdf_path)
            text = ""
            for i, page in enumerate(doc):
                if max_pages and i >= max_pages:
                    break
                text += page.get_text()
            return text
        except Exception as e:
            logger.error(f"Error extracting text from {pdf_path}: {e}")
            return ""

    async def generate_summary(self, text: str, language: str = "English") -> str:
        """Generates a summary of the judgment."""
        prompt = f"Please provide a concise summary of the following legal judgment in {language}. Capture the key facts, issues, and the final verdict:\n\n{text[:30000]}"
        
        try:
            def do_gen():
                return self.client.models.generate_content(
                    model='gemini-2.0-flash',
                    contents=prompt
                )
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(None, do_gen)
            return response.text.strip()
        except Exception as e:
            logger.error(f"Error creating summary: {e}")
            return f"Error creating summary: {e}"

    def _get_speaker_names(self, language: str) -> Tuple[str, str]:
        """Returns (HostName, ExpertName) based on language."""
        lang_lower = language.lower()
        if "marathi" in lang_lower:
            return "Anjali", "Suresh"
        elif "hindi" in lang_lower:
            return "Priya", "Ramesh"
        else:
            return "Host", "Expert"

    async def generate_podcast_script(self, text: str, language: str = "English") -> str:
        """Generates a conversational podcast script from the text."""
        host_name, expert_name = self._get_speaker_names(language)
        
        prompt = (
            f"You are a professional legal podcast producer. Create a detailed, engaging, 2-PERSON DIALOGUE script ({host_name} and {expert_name}) discussing this legal judgment.\n"
            f"LANGUAGE REQUIREMENT: The script must be STRICTLY in '{language}'. Do NOT switch to English unless '{language}' is English.\n\n"
            f"FORMAT:\n"
            f"- Structure it as a conversation.\n"
            f"- {host_name} asks questions, {expert_name} answers with deep insights.\n"
            f"- Cover the Key Facts, Legal Issues, Arguments, and Verdict in depth.\n"
            f"- USE THE NAMES '{host_name}' AND '{expert_name}' AS LABELS for each turn.\n"
            f"- Ensure the tone is natural and conversational in {language}.\n"
            f"- Length: Around 5-8 minutes of spoken text.\n\n"
            f"Input Text:\n{text}" 
        )
        
        try:
            def do_gen():
                return self.client.models.generate_content(
                    model='gemini-2.0-flash',
                    contents=prompt
                )
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(None, do_gen)
            return response.text.strip()
        except Exception as e:
            logger.error(f"Error creating script: {e}")
            return f"Error creating script: {e}"

    async def generate_audio_tts(self, text: str, output_path: Path, language: str = "English") -> Tuple[bool, str]:
        """Generates audio from text using Gemini TTS."""
        host_name, expert_name = self._get_speaker_names(language)
        
        try:
            def do_tts():
                return self.client.models.generate_content(
                    contents=text,
                    model="gemini-2.0-flash-preview-tts",
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(
                            multi_speaker_voice_config=types.MultiSpeakerVoiceConfig(
                                speaker_voice_configs=[
                                    types.SpeakerVoiceConfig(
                                        speaker=host_name,
                                        voice_config=types.VoiceConfig(
                                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                                voice_name='Kore',
                                            )
                                        )
                                    ),
                                    types.SpeakerVoiceConfig(
                                        speaker=expert_name,
                                        voice_config=types.VoiceConfig(
                                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                                voice_name='Fenrir',
                                            )
                                        )
                                    ),
                                ]
                            )
                        ),
                    ),
                )
            
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(None, do_tts)
            
            # Save to file
            audio_data = response.candidates[0].content.parts[0].inline_data.data
            
            with wave.open(str(output_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(24000)
                wf.writeframes(audio_data)
                
            return True, ""
        except Exception as e:
            logger.error(f"Error generating audio TTS: {e}")
            return False, str(e)
