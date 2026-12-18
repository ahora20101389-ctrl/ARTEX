import httpx
import json
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse

app = FastAPI()

# خواندن تنظیمات مستقیماً از فایل پیکربندی محلی
def load_gateway_config():
    try:
        with open("gateway_config.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[X] Critical Error: Could not load gateway_config.json! Details: {e}")
        return None

# بارگذاری تنظیمات هنگام بالا آمدن پروکسی
config = load_gateway_config()

if not config:
    raise RuntimeError("Failed to load gateway_config.json. Make sure the file exists in the same directory.")

REAL_LLM_API_KEY = config.get("real_api_key")
INTERNAL_ARTEX_TOKEN = config.get("internal_token")
REAL_LLM_URL = config.get("target_url")

# پشتیبانی از هر دو مسیر رایج (برای اینکه اگر ARTEX مسیر متفاوتی فرستاد به خطا نخورد)
@app.post("/v1/chat/completions")
@app.post("/v1/query")
async def gateway_listener(request: Request):
    """
    Gateway Listener:
    1. درخواست را از ARTEX می‌گیرد.
    2. توکن داخلی ARTEX را اعتبارسنجی می‌کند.
    3. هویت (API Key) را با کلید اصلی GapGPT جایگزین می‌کند.
    4. درخواست را به LLM می‌فرستد و پاسخ را برمی‌گرداند.
    """
    
    # ۱. بررسی هدر احراز هویت ارسالی از ARTEX
    auth_header = request.headers.get("Authorization")
    expected_auth = f"Bearer {INTERNAL_ARTEX_TOKEN}"

    if auth_header != expected_auth:
        print(f"[!] Unauthorized attempt. Received Header: {auth_header}")
        raise HTTPException(status_code=401, detail="Unauthorized: Invalid ARTEX Token")

    # ۲. خواندن بدنه درخواست (JSON)
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    # ۳. آماده‌سازی هدر جدید برای ارسال به GapGPT (پنهان‌سازی هویت ARTEX)
    headers = {
        "Authorization": f"Bearer {REAL_LLM_API_KEY}",
        "Content-Type": "application/json"
    }

    print(f"[*] Request authenticated from ARTEX. Forwarding to LLM...")

    # ۴. ارسال درخواست به GapGPT
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                REAL_LLM_URL,
                headers=headers,
                json=body,
                timeout=60.0
            )
            
            print(f"[✔] Forwarded successfully. LLM Status Code: {response.status_code}")
            
            # ۵. بازگرداندن پاسخ نهایی به ARTEX
            return JSONResponse(
                status_code=response.status_code, 
                content=response.json()
            )

        except Exception as e:
            print(f"[X] Gateway connection error to LLM: {str(e)}")
            return JSONResponse(
                status_code=500, 
                content={"error": "Gateway Connection Error", "details": str(e)}
            )

if __name__ == "__main__":
    import uvicorn
    # اجرای لیسنر روی پورت ۸۰۰۰
    uvicorn.run(app, host="127.0.0.1", port=8000)
