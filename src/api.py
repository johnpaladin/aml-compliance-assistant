"""法遵問答 API：問題 → 檢索相關法條 → Gemini 只根據這些法條回答，並附上引用。

本機啟動：
    export GOOGLE_CLOUD_PROJECT=fde-compliance-rag
    export GOOGLE_CLOUD_LOCATION=asia-east1        # embedding（資料留在台灣）
    export GEMINI_LOCATION=asia-northeast1         # 生成回答（台灣區沒有 Gemini 生成模型）
    uvicorn src.api:app --reload

測試：
    curl -X POST localhost:8000/ask -H "Content-Type: application/json" \
         -d '{"question": "What is the penalty for money laundering?"}'
    或打開 http://localhost:8000/docs 用網頁介面試
"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src import search

GEN_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
# 2026-12 實測：asia-east1 有 embedding、沒有 Gemini 生成模型，
# 所以生成這一步跨區到東京。送出去的是使用者問題 + 檢索到的公開法條。
GEN_LOCATION = os.environ.get("GEMINI_LOCATION", "asia-northeast1")
# 思考等級：minimal / low / medium / high；不設就用模型預設（3.5 Flash 預設 medium）。
# 思考產生的 tokens 也要付費，而且會拉長回應時間，所以做成可調。
# 2026-12-08 eval（60 題，v1.3）：minimal 正確率 0.911、medium 0.893；medium 每題多 836 個思考 tokens，
# 成本約 3.8 倍、p95 延遲 8.5 → 21 秒。所以預設用 minimal。
GEN_THINKING = os.environ.get("GEMINI_THINKING", "minimal") or None

# 系統指示：把「只能根據提供的法條」「每句都要引用」寫死在這裡，
# 這是法遵情境的底線，不讓使用者的問題改掉。
SYSTEM_PROMPT = """You are a compliance Q&A assistant for a Taiwanese bank.
Answer ONLY from the regulation excerpts provided. Rules:
1. Cite every claim with the excerpt label in square brackets, e.g. [1] or [2][3].
2. If the excerpts do not contain the answer, reply with one sentence saying so,
   in the same language as the question, and nothing else:
   - English: "The provided regulations do not answer this question."
   - Chinese: "提供的法規沒有回答這個問題。"
3. Do not use outside knowledge. Do not guess numbers, amounts, or agency names.
4. Always answer in the same language as the question, including refusals."""


# ---- 請求與回應的格式 ----
# 用 pydantic 定義：FastAPI 會自動檢查輸入、產生 /docs 文件。
class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=search.TOP_K, ge=1, le=10)


class Source(BaseModel):
    label: int            # 回答裡的 [1]、[2] 對應到這裡
    id: str
    title: str
    article: str
    score: float
    url: str
    definitions_from: list[str] = []   # 這段有注入哪幾條的定義，例如 ["G0380252-2"]


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    model: str
    model_location: str


# ---- 啟動時只做一次的事 ----
# 法條和 Gemini client 在啟動時載入一次，放在 state 裡；
# 不要每個請求都重讀 105 塊向量、重建連線。
state = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["chunks"] = search.load_chunks()
    state["client"] = search.make_client()                       # embedding：台灣
    state["gen_client"] = search.make_client(GEN_LOCATION)       # 生成：東京
    yield
    state.clear()


app = FastAPI(title="AML Compliance Assistant", lifespan=lifespan)


def build_prompt(question, hits):
    """把檢索到的法條編號成 [1] [2] [3]，接在問題前面。"""
    blocks = []
    for label, (_, c) in enumerate(hits, start=1):
        # context_text = 原文 + 注入的定義（例如「一定金額」= NT$500,000）；舊的 chunks 沒有這欄就用原文
        blocks.append(f"[{label}] {c.get('context_text', c['text'])}")
    excerpts = "\n\n---\n\n".join(blocks)
    return f"Regulation excerpts:\n\n{excerpts}\n\nQuestion: {question}"


# 拒答固定句，要跟 SYSTEM_PROMPT 裡寫的一致
REFUSALS = {
    "en": "The provided regulations do not answer this question.",
    "zh": "提供的法規沒有回答這個問題。",
}


def question_lang(question):
    """問題裡有中文字就當中文題，否則當英文題。"""
    return "zh" if any("\u4e00" <= ch <= "\u9fff" for ch in question) else "en"


def fix_refusal_language(question, answer):
    """模型拒答時，換成題目語言的那一句固定拒答句。

    2026-12-08 eval：思考設 minimal 時，模型常在英文題回中文拒答句。
    拒答句是固定的，語言可以由程式保證，不必靠模型遵守指示。
    """
    if any(r.rstrip("。.") in answer for r in REFUSALS.values()):
        return REFUSALS[question_lang(question)]
    return answer


def usage_of(resp):
    """把這次呼叫用了多少 tokens 記下來，eval 用來算每題成本。thoughts 是思考用掉的 tokens。"""
    u = resp.usage_metadata
    return {
        "input": u.prompt_token_count or 0,
        "output": u.candidates_token_count or 0,
        "thoughts": u.thoughts_token_count or 0,
    }


def generate(client, prompt, model=None, thinking=None):
    """產生回答，回傳 (答案, tokens 用量)。model、thinking 沒給就用環境變數的設定。"""
    from google.genai.types import GenerateContentConfig, ThinkingConfig

    thinking = thinking or GEN_THINKING
    resp = client.models.generate_content(
        model=model or GEN_MODEL,
        contents=prompt,
        config=GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0,          # 法遵問答要穩定，同一題每次回答盡量一樣
            thinking_config=ThinkingConfig(thinking_level=thinking) if thinking else None,
        ),
    )
    return resp.text, usage_of(resp)


def generate_answer(client, prompt):
    return generate(client, prompt)[0]


@app.get("/health")
def health():
    """Cloud Run 用來確認服務活著。"""
    return {"status": "ok", "chunks": len(state.get("chunks", []))}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    client = state["client"]
    try:
        query_vec = search.embed_query(req.question, client=client)
        hits = search.top_k(query_vec, state["chunks"], k=req.top_k)
        answer = generate_answer(state["gen_client"], build_prompt(req.question, hits))
        answer = fix_refusal_language(req.question, answer)
    except Exception as e:
        # 不把內部錯誤細節直接丟給使用者，只回一般訊息；細節看伺服器 log
        print(f"/ask failed: {e!r}")
        if getattr(e, "code", None) == 429:
            # 重試幾次後還是 429：告訴使用者稍後再試，而不是「壞掉了」
            raise HTTPException(status_code=503, detail="Model is busy, please retry in a minute")
        raise HTTPException(status_code=502, detail="Upstream model call failed")

    sources = [
        Source(label=label, id=c["id"], title=c["title"], article=c["article"],
               score=round(score, 3), url=c["source"],
               definitions_from=c.get("injected_from", []))
        for label, (score, c) in enumerate(hits, start=1)
    ]
    return AskResponse(answer=answer, sources=sources, model=GEN_MODEL, model_location=GEN_LOCATION)
