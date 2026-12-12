"""Offline Marketplace/HACS packaging contract check."""
import json
from pathlib import Path
import re
import struct
root=Path(__file__).parents[1]
dirs=[p for p in (root/"custom_components").iterdir() if p.is_dir() and p.name!="__pycache__"]
assert len(dirs)==1,dirs
folder=dirs[0]
manifest=json.loads((folder/"manifest.json").read_text())
hacs=json.loads((root/"hacs.json").read_text())
assert folder.name==manifest["domain"]=="nova_assistant"
assert re.fullmatch(r"\d+\.\d+\.\d+",manifest["version"])
assert manifest["config_flow"] is True
assert manifest["documentation"].startswith("https://github.com/")
assert manifest["issue_tracker"].endswith("/issues")
assert hacs["name"]==manifest["name"]
assert hacs["homeassistant"]=="2026.8.0"
for filename in ("__init__.py","config_flow.py","conversation.py","panel.js","strings.json","translations/en.json","translations/de.json","brand/icon.png","brand/icon@2x.png"):
    assert (folder/filename).is_file(),filename
for name,size in [("icon.png",256),("icon@2x.png",512)]:
    data=(folder/"brand"/name).read_bytes()
    assert data[:8]==b"\x89PNG\r\n\x1a\n" and struct.unpack(">II",data[16:24])==(size,size)
for filename in ("README.md","LICENSE","CHANGELOG.md"):
    assert (root/filename).is_file(),filename
print("PASS: Marketplace custom repository structure, brand assets and manifest metadata")
