from openai import OpenAI
from dotenv import load_dotenv
from typing import Optional
import os

# Cargar las variables de entorno desde el archivo .env
load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")
client = OpenAI()

import base64
from openai import OpenAI

client = OpenAI()

# Function to encode the image
def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")



#ESTO ES SOLAMENTE PARA LOCAL
def analyze_image(image_path: str, question: str = Optional) -> str:
    base64_image = encode_image(image_path)

    response = client.responses.create(
        model="gpt-4.1",
        input=[
            {
                "role": "user",
                "content": [
                    { "type": "input_text", "text": question},
                    {
                        "type": "input_image",
                        "image_url": f"data:image/jpeg;base64,{base64_image}",
                    },
                ],
            }
        ],
    )
    return response.output[0].content[0].text