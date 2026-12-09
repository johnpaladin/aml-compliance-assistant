"""測試開放模型（gpt-oss）在哪些 region 能用。文件寫 global，但要實測：12/2 測 Gemini 時，文件跟實際不一致。

用法（repo 根目錄，GOOGLE_CLOUD_PROJECT 要先設好，要先 pip install openai）：
    python scripts/probe_open_models.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.open_models import OpenModelClient  # noqa: E402

MODELS = ["openai/gpt-oss-120b-maas", "openai/gpt-oss-20b-maas"]
LOCATIONS = ["asia-east1", "asia-northeast1", "asia-southeast1", "us-central1", "global"]

print(f"project={os.environ['GOOGLE_CLOUD_PROJECT']}\n")

for location in LOCATIONS:
    client = OpenModelClient(location=location)
    for model in MODELS:
        try:
            answer, _ = client.generate("Reply with OK only.", "Say OK.", model)
            result = "OK   " + answer.strip()[:10]
        except Exception as e:
            result = "FAIL " + str(e)[:60].replace("\n", " ")
        print(f"{location:17} {model:26} {result}")
    print()
