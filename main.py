from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
import google.generativeai as genai
import time
import redis

# ----------------------------
# REDIS
# ----------------------------
redis_client = redis.Redis(
    host="redis-17321.c44.us-east-1-2.ec2.cloud.redislabs.com",
    port=17321,
    password="uyGMBTX87hLimEYwJc8qho5OMnIofZGO",
    decode_responses=True,
)

DAILY_LIMIT = 20
COOLDOWN_SEGUNDOS = 5


def check_daily_limit(ip: str):
    key = f"daily:{ip}"
    count = redis_client.get(key)

    if count is None:
        redis_client.set(key, 1, ex=86400)
        return

    if int(count) >= DAILY_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Daily limit reached. Try again tomorrow."
        )

    redis_client.incr(key)


def check_cooldown(ip: str):
    key = f"cooldown:{ip}"
    agora = time.time()

    ultima = redis_client.get(key)
    if ultima and agora - float(ultima) < COOLDOWN_SEGUNDOS:
        raise HTTPException(
            status_code=429,
            detail=f"Aguarde {COOLDOWN_SEGUNDOS} segundos entre requisições."
        )

    redis_client.set(key, agora, ex=COOLDOWN_SEGUNDOS)


# ----------------------------
# GEMINI
# ----------------------------
API_KEY = "AIzaSyBK1EEJ9pbTTs5_SnK9QD2UtUCVdW5_mSw"
genai.configure(api_key=API_KEY)

model = genai.GenerativeModel("gemini-2.5-flash")

# ----------------------------
# FASTAPI
# ----------------------------
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TextoEntrada(BaseModel):
    texto: str

    def texto_limpo(self):
        return self.texto.strip()


@app.get("/")
def home():
    return {"status": "ok", "msg": "Backend funcionando"}


@app.post("/explicar")
def explicar_texto(dados: TextoEntrada, request: Request):
    ip = request.client.host

    check_daily_limit(ip)
    check_cooldown(ip)

    texto = dados.texto_limpo()

    if not texto:
        raise HTTPException(status_code=400, detail="Nenhum texto foi enviado.")

    if len(texto) > 3000:
        raise HTTPException(
            status_code=400,
            detail="Texto muito longo (máx. 3000 caracteres)."
        )

    prompt = f"""
Explique o texto abaixo de forma simples e clara.
Não invente informações.
Seja direto.

TEXTO:
{texto}
"""

    try:
        gemini_response = model.generate_content(prompt)

        texto_resposta = None

        if hasattr(gemini_response, "text") and gemini_response.text:
            texto_resposta = gemini_response.text
        elif gemini_response.candidates:
            texto_resposta = gemini_response.candidates[0].content.parts[0].text

        return {
            "ok": True,
            "explicacao": texto_resposta
        }

    except Exception as e:
        print("ERRO GEMINI:", e)
        raise HTTPException(
            status_code=500,
            detail="Erro interno ao processar o texto."
        )
