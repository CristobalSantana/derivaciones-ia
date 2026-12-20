import csv
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from componente import procesar

load_dotenv()
with open(sys.argv[1], encoding="utf-8", newline="") as f:
    procesar(list(csv.DictReader(f)), genai.Client(), Path(__file__).parent / "resultados/modelo.jsonl")
