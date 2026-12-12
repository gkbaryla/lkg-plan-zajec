#!/usr/bin/env python3
"""Wysyła ogłoszenie (grafika + opis) do wybranego tematu grupy LKG ACADEMY."""
import sys, os
from pathlib import Path
import lkg_plan
img, txt, thread = sys.argv[1], sys.argv[2], sys.argv[3]
os.environ["TELEGRAM_THREAD_ID"] = thread
lkg_plan.tg_send(Path(img), Path(txt).read_text(encoding="utf-8").strip())
print("Wysłano:", img, "-> temat", thread)
