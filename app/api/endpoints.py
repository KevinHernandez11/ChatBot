from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Form, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session
# from app.schemas.ask import AskRequest, AskResponse
from app.db.database import SessionLocal
from app.db import models
from app.integrations.document_handler import DocumentHandler
from app.services.chatbot import get_answer_for_agent
import io  # Import io module for handling byte streams
from fastapi import APIRouter, UploadFile, File, HTTPException
from app.tools.voice import transcribe_and_cleanup 
from app.tools.image import analyze_image, encode_image
from dotenv import load_dotenv
from openai import OpenAI
from requests.auth import HTTPBasicAuth
import requests
import os

key = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=key)

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")

load_dotenv()
router = APIRouter()
document_handler = DocumentHandler()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        

def get_or_create_session(db: Session, phone: str = "anon", service: str = "ALPHA"):
    session = (
        db.query(models.Session)
        .filter_by(phone=phone, service=service)
        .order_by(models.Session.started_at.desc())
        .first()
    )
    if not session:
        session = models.Session(phone=phone, service=service)
        db.add(session)
        db.commit()
        db.refresh(session)
    return session

@router.post("/ask", response_class=PlainTextResponse)
async def ask_question(
    request: Request,
    Body: str = Form(default=None),
    From: str = Form(...),
    NumMedia: str = Form(default="0"),
    MediaUrl0: str = Form(default=None),
    MediaContentType0: str = Form(default=None),
    db: Session = Depends(get_db)
):
    """
    Procesa texto, audio o imágenes usando OpenAI y genera respuesta.
    Flujo continuo sin returns intermedios.
    """
    form_data = await request.form()
    input_text = Body
    user_phone = From
    service = "WhatsApp"
    model = "gpt-4.1-2025-04-14"

    # 1. Procesamiento de multimedia
    if int(NumMedia) > 0:
        media_url = MediaUrl0
        media_type = MediaContentType0

        # Procesar audio con OpenAI
        if media_type and "audio" in media_type:
            try:
                # Descargar audio temporalmente
                response = requests.get(
                    media_url,
                    auth=HTTPBasicAuth(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
                    timeout=10
                )
                response.raise_for_status()

                # Usar API de OpenAI para transcribir
                audio_file = io.BytesIO(response.content)
                audio_file.name = "audio.mp3"  # Necesario para la API
                
                transcription = client.audio.transcriptions.create(
                    file=audio_file,
                    model="whisper-1"
                )
                input_text = transcription.text

            except Exception as e:
                print(f"Error procesando audio: {str(e)}")
                if not input_text:
                    raise HTTPException(400, "Error procesando audio y no hay texto alternativo")

        # Procesar imagen (opcional)
        elif media_type and "image" in media_type:
            try:
                image_type = MediaContentType0
                
                image_file = f"mms_image_{form_data.get('MessageSid')}.{image_type.split('/')[-1]}"
                img_response = requests.get(
                    media_url,
                    auth=HTTPBasicAuth(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
                )
                if img_response.status_code == 200:
                    with open(image_file, "wb") as f:
                        f.write(img_response.content)
                    image_procced = analyze_image(image_file, input_text)
                    
                    
                    input_text = f"{image_procced} {input_text or ''}"
            except Exception as e:
                print(f"Error procesando imagen: {str(e)}")

    # 2. Validación de input
    if not input_text:
        raise HTTPException(400, "No se recibió contenido válido para procesar")

    # 3. Procesamiento con el agente
    try:
        session_obj = get_or_create_session(db, phone=user_phone, service=service)

        # Obtener historial
        history_records = (
            db.query(models.Conversation)
            .filter_by(session_id=session_obj.id)
            .order_by(models.Conversation.created_at.asc())
            .all()
        )
        history = [(conv.question, conv.answer) for conv in history_records]

        # Generar respuesta (puede usar GPT-4 o GPT-4 Vision según el caso)
        result = get_answer_for_agent(
            question=input_text,
            history=history,
            model_used=model,
            phone=user_phone
        )

        # Guardar en DB
        convo = models.Conversation(
            question=input_text,
            answer=result["answer"],
            session_id=session_obj.id,
            service=service,
            model_ai=result["model_used"]
        )
        db.add(convo)
        db.commit()

        return result["answer"]

    except Exception as e:
        db.rollback()
        print(f"Error en procesamiento principal: {str(e)}")
        raise HTTPException(500, "Error generando respuesta")



@router.post("/documents-upload")
async def upload_docoment(file: UploadFile = File(...)):
    file_bytes = await file.read()
    file_name = file.filename

    try:
        metadata = {
            "source": file_name,
            "file_type": file.content_type
        }
        result = document_handler.ingest_file_bytes(file_bytes, file_name, metadata)
        
        return JSONResponse(content={"message": "Documento procesado correctamente.", "result": result}, status_code=200)
    except Exception as e:
        return JSONResponse(content={"message": "Error al procesar el documento.", "error": str(e)}, status_code=500)



@router.get("/health")
def health_check():
    return {"status": "ok", "message": "El servidor y la api funcionan correctamente."}



@router.post("/transcribe/")
async def transcribe(file: UploadFile = File(...)):
    try:
        with open("temp.mp3", "wb") as temp_file:
            content = await file.read()
            temp_file.write(content)

        text = transcribe_and_cleanup("temp.mp3")
        return {"transcription": text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))







