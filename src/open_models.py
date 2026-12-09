"""用 Vertex AI 的 OpenAI 相容介面呼叫開放權重模型（例如 gpt-oss-120b），給 eval 比較用。

gpt-oss-120b 在 Vertex 上是託管 API（MaaS）：位置是 global，實際在美國多區域處理。
所以目前只用來比較回答品質；正式服務若要用，資料會送到美國，要另外評估
（或自己部署到台灣區域的 GPU／地端，資料就不用出境）。

需要另外安裝（只有 eval 用到，不放進容器的 requirements.txt）：
    pip install openai
"""
import os

# 文件：https://docs.cloud.google.com/vertex-ai/generative-ai/docs/maas/call-open-model-apis
# 開放模型的位置：預設 global（文件寫實際在美國處理）；實測其他區域可用時，用 OPEN_MODEL_LOCATION 換
OPEN_MODEL_LOCATION = os.environ.get("OPEN_MODEL_LOCATION", "global")


def base_url(project, location):
    """global 的網址沒有區域前綴；區域的網址是 <區域>-aiplatform.googleapis.com。"""
    host = "aiplatform.googleapis.com" if location == "global" else f"{location}-aiplatform.googleapis.com"
    return f"https://{host}/v1/projects/{project}/locations/{location}/endpoints/openapi"


def is_open_model(model):
    """開放模型的名稱帶發行者前綴，例如 openai/gpt-oss-120b-maas；Gemini 的名稱沒有。"""
    return "/" in model


class OpenModelClient:
    """用 ADC 拿 access token 當 api_key；token 約 1 小時過期，過期就自動換一張。"""

    def __init__(self, project=None, location=None):
        import google.auth
        from google.auth.transport.requests import Request

        self._creds, default_project = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"])
        self._request = Request()
        project = project or os.environ.get("GOOGLE_CLOUD_PROJECT") or default_project
        self.location = location or OPEN_MODEL_LOCATION
        self._base_url = base_url(project, self.location)
        self._client = None

    def _fresh(self):
        from openai import OpenAI

        if self._client is None or not self._creds.valid:
            self._creds.refresh(self._request)
            self._client = OpenAI(base_url=self._base_url, api_key=self._creds.token)
        return self._client

    def generate(self, system_prompt, prompt, model, effort=None):
        """回傳 (答案, tokens 用量)，格式跟 src.api.generate 一樣，eval 才能放在同一張表比較。

        effort：gpt-oss 的推理強度 low / medium / high（不給就用模型預設）。
        """
        kwargs = {"reasoning_effort": effort} if effort else {}
        resp = self._fresh().chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system_prompt},
                      {"role": "user", "content": prompt}],
            temperature=0,
            **kwargs,
        )
        u = resp.usage
        details = getattr(u, "completion_tokens_details", None)
        thoughts = (getattr(details, "reasoning_tokens", None) or 0) if details else 0
        # OpenAI 格式的 completion_tokens 包含推理 tokens；Gemini 的 output 不含思考，
        # 所以這裡扣掉，兩邊的 output / thoughts 才是同一個意思
        usage = {"input": u.prompt_tokens or 0,
                 "output": (u.completion_tokens or 0) - thoughts,
                 "thoughts": thoughts}
        return resp.choices[0].message.content or "", usage
