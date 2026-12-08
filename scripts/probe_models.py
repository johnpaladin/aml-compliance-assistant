"""測試幾個 Gemini 模型在哪些 region 能用（測完可刪，不用 commit）。

用法（環境變數 GOOGLE_CLOUD_PROJECT 要先設好）：
    python probe_models.py
"""
import os

from google import genai

MODELS = ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
LOCATIONS = ["asia-east1", "asia-northeast1", "asia-south1", "global"]

project = os.environ["GOOGLE_CLOUD_PROJECT"]
print(f"project={project}\n")

for location in LOCATIONS:
    client = genai.Client(vertexai=True, project=project, location=location)
    for model in MODELS:
        try:
            resp = client.models.generate_content(model=model, contents="Reply with OK.")
            result = "OK   " + resp.text.strip()[:10]
        except Exception as e:
            result = "FAIL " + str(e).split(".")[0][:45]
        print(f"{location:17} {model:18} {result}")
    print()
