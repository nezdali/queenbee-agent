"""Isolate unit tests from real provider and vault credentials."""

import os

os.environ["OPENAI_API_KEY"] = "test-only-not-a-real-key"
os.environ["AZURE_KEYVAULT_URL"] = ""
os.environ.pop("AZURE_KEYVAULT_SECRET_NAMES", None)
