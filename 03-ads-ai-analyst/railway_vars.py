"""Prints the settings from .env as JSON for the Railway Raw Editor. The output contains secrets.

PowerShell: Set-Clipboard -Value (python railway_vars.py)
"""
import json
from pathlib import Path

from dotenv import dotenv_values

values = {name: value for name, value in dotenv_values(Path(__file__).parent / ".env").items() if value}
if values.get("GOOGLE_KEY", "{")[0] != "{":
    key = json.loads(Path(values["GOOGLE_KEY"]).read_text(encoding="utf-8"))
    values["GOOGLE_KEY"] = json.dumps(key)  # Railway has no access to files on this computer
print(json.dumps(values))
