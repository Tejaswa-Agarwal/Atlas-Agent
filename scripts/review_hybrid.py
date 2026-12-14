"""Build a local comparison from trusted offline exports and disposable browser captures."""

import argparse
import base64
import html
import json
import struct
from pathlib import Path

SCREENS = {
    "administration": "Administration",
    "login": "Sign in closed", "chat": "New chat", "files": "Files",
    "projects": "Projects", "account-preferences": "Settings", "providers": "Providers",
    "memory": "Memory", "agents": "Assistant preferences", "agent-documents": "Identity documents",
    "manage-agents": "Assistants", "account": "Profile", "account-account": "Account",
    "account-security": "Security", "account-sessions": "Devices", "account-privacy": "Privacy and data",
    "account-connected": "Connections", "integrations": "Integrations", "integrations-mcp": "MCP servers",
    "integrations-http": "HTTP tools", "integrations-skills": "Skills", "integrations-sandbox": "Sandbox",
    "integrations-capabilities": "Capability access", "tools": "Pending actions", "team": "Team",
    "infrastructure": "System", "automations": "Automations", "invite": "Invitation",
    "register": "Register", "forgot": "Forgot password", "reset": "Reset password",
    "agent-directory": "Choose assistant",
}


def image(path, width, height):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", data[16:24]) != (width, height):
        raise ValueError(path)
    return "data:image/png;base64," + base64.b64encode(data).decode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["references", "captures", "output"]:
        parser.add_argument(arg, type=Path)
    parser.add_argument("--library", type=Path, help="Populated check_hybrid_library captures")
    parser.add_argument("--chat", type=Path, help="ATLAS_CHAT_SCREENSHOTS captures")
    parser.add_argument("--history", type=Path, help="Populated check_hybrid_history captures")
    parser.add_argument("--editors", action="store_true", help="Include schedule and invitation dialogs")
    parser.add_argument("--memory", type=Path, help="Populated check_hybrid_editors captures")
    args = parser.parse_args()
    manifest = json.loads((args.references / "manifest.json").read_text())
    pairs = []
    sources = [(route, name, args.library if args.library and route in ("files", "projects")
                else args.captures) for route, name in SCREENS.items()]
    if args.editors:
        sources.extend([("invitation", "Invite teammate", args.captures),
                        ("schedule", "Create schedule", args.captures)])
    if args.memory:
        sources.extend([("edit-memory", "Edit memory", args.memory),
                        ("delete-memory", "Delete memory", args.memory)])
    if args.chat:
        sources.extend([("artifact", "Chat", args.chat), ("approval", "Chat", args.chat),
                        ("details", "Prototype / Review write", args.chat)])
    if args.history:
        sources.extend([("history", "Conversation history", args.history), ("archive", "Archive", args.history),
                        ("drawer", "Prototype / Menu", args.history), ("quick-search", "Drawer / Search chats", args.history)])
    for route, name, folder in sources:
        for width, height in [(1440, 920), (390, 844)]:
            if width == 1440 and route in ("drawer", "quick-search"):
                continue
            for theme in ["Light", "Dark"]:
                frame, = [f for f in manifest.values() if f.get("name") == name
                          and f.get("theme") == theme and f["width"] == width]
                pairs.append([
                    f'{name} ({route}) · {theme} · {width} · {frame["id"]}',
                    image(args.references / frame["png"], width, height),
                    image(folder / theme.lower() / f"{route}-{width}.png", width, height),
                ])
    options = "".join(f"<option>{html.escape(p[0])}</option>" for p in pairs)
    args.output.write_text("""<!doctype html><meta charset=utf-8>
<title>Atlas Hybrid review</title><style>body{font:16px system-ui;background:#eee;color:#202327}
main{display:flex;gap:10px}section{width:49%;text-align:center}img{max-width:100%;max-height:85vh}
main.overlay{display:grid}main.overlay section{grid-area:1/1;width:100%}
button,select{padding:8px;max-width:100%}</style>
<select aria-label="Screen">""" + options + """</select>
<button onclick="show(-1)">Previous</button><button onclick="show(1)">Next</button>
<label><input type=checkbox id=overlay>Overlay</label>
<label>Atlas opacity <input type=range id=alpha min=0 max=100 value=50></label>
<p>Chromium · Guest access and disposable owner. Fixture content and permissions vary. Matching viewport sizes do not establish visual parity.</p>
<main><section>Approved reference<br><img alt="Reference"></section>
<section>Atlas fixture<br><img alt="Implementation"></section></main>
<script>const pairs=""" + json.dumps(pairs).replace("<", "\\u003c") + """;
const menu=document.querySelector('select');
function show(step){menu.selectedIndex=(menu.selectedIndex+step+pairs.length)%pairs.length;
document.querySelectorAll('img').forEach((img,i)=>img.src=pairs[menu.selectedIndex][i+1])}
function compare(){
 const overlay=document.querySelector('#overlay').checked;
 document.querySelector('main').classList.toggle('overlay',overlay);
 document.querySelector('section:last-child').style.opacity=overlay ? document.querySelector('#alpha').value/100 : 1;
}
document.querySelector('#overlay').onchange=compare;
document.querySelector('#alpha').oninput=compare;
menu.onchange=()=>show(0);show(0)</script>""")
    print(f"Validated {len(pairs)} pairs")


if __name__ == "__main__":
    main()
