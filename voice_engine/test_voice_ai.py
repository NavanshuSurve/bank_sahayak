
import os
import sys
import django

from pathlib import Path

# Hindi transcripts cannot be printed through the default cp1252 console.
sys.stdout.reconfigure(encoding="utf-8")

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings",
)

django.setup()

from banking.models import Customers
from voice_engine.voice_ai_service import process_voice_message


audio_path = (
    Path(__file__).parent
    / "recordings"
    / "hindi_test.m4a"
)

# Select an existing customer for local testing.
customer = Customers.objects.first()

if customer is None:
    raise Exception("No customer found in database.")

print("Testing customer:", customer.full_name)

result = process_voice_message(
    audio_path=audio_path,
    customer=customer,
)

print("\n========== VOICE AI RESULT ==========")
print("Transcript:", result["transcript"])
print("Language:", result["language"])
print("AI Response:", result["ai_response"])
print("Tool Results:", result["tool_results"])
