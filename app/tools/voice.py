from dotenv import load_dotenv
from openai import OpenAI
from langchain_core.tools import tool
import os

# Cargar las variables de entorno desde el archivo .env
load_dotenv()
key = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=key)


@tool
def transcribe_and_cleanup(file_path: str) -> str:
    """
    Transcribe un audio a texto para contextualizar la respuesta del agente.
    """
    with open(file_path, "rb") as audio_file:
        transcription = client.audio.transcriptions.create(
            model="gpt-4o-transcribe", 
            file=audio_file
        )

    # Eliminar el archivo después de la transcripción
    os.remove(file_path)
    return transcription.text
