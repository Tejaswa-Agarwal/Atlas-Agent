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
    parser.add_argument("--coverage", type=Path, help="Write screen comparison inventory as Markdown")
    parser.add_argument("--upload", type=Path, help="Interrupted check_hybrid_upload captures")
    parser.add_argument("--recovery", type=Path, help="Interrupted check_hybrid_recovery captures")
    parser.add_argument("--drawer", type=Path, help="DRAWER_IMAGES from check_hybrid_drawer")
    parser.add_argument("--denied", type=Path, help="DENIED_IMAGES from check_hybrid_denied")
    parser.add_argument("--pickers", type=Path, help="PICKER_IMAGES from check_hybrid_pickers")
    parser.add_argument("--pending", type=Path, help="Populated check_stitch_approvals screenshots")
    args = parser.parse_args()
    manifest = json.loads((args.references / "manifest.json").read_text())
    pairs = []
    compared = {}
    sources = [(route, name, args.library if args.library and route in ("files", "projects")
                else args.pending if args.pending and route == "tools" else args.captures) for route, name in SCREENS.items()]
    if args.editors:
        sources.extend([("options", "Other options", args.captures), ("invite-code", "Invitation code", args.captures),
                        ("token-access", "Token access", args.captures), ("invitation", "Invite teammate", args.captures),
                        ("schedule", "Create schedule", args.captures)])
    if args.pickers:
        sources.extend((route, name, args.pickers) for route, name in (
            ("conversation-settings", "Conversation settings"), ("delete-conversation", "Delete conversation"),
            ("tool-preferences", "Tool preferences"), ("attachments", "Attachments"),
            ("choose-model", "Choose model"), ("custom-model", "Custom model"), ("choose-skill", "Choose skill")))
    if args.denied:
        sources.append(("denied", "Access denied", args.denied))
    if args.drawer:
        for route in ("projects", "files", "automations", "account", "administration", "providers", "chat"):
            label = {"account": "Settings", "chat": "New chat"}.get(route, route.title())
            sources.append(("drawer-" + route, "Drawer active / " + label, args.drawer))
        sources.append(("drawer-profile", "Drawer / Account", args.drawer))
        sources.append(("drawer-member", "Drawer / Member", args.drawer))
    if args.upload:
        sources.extend([("upload-failed", "Upload failed", args.upload), ("upload-files", "Upload files", args.upload),
                        ("upload-progress", "Upload progress", args.upload), ("empty-files", "Empty files", args.upload),
                        ("loading-files", "Loading files", args.upload)])
    if args.recovery:
        sources.extend([("streaming", "Streaming", args.recovery), ("stopped", "Stopped", args.recovery),
                        ("response-error", "Response error", args.recovery)])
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
            if width == 1440 and (route in ("drawer", "quick-search") or route.startswith("drawer-")):
                continue
            for theme in ["Light", "Dark"]:
                frame, = [f for f in manifest.values() if f.get("name") == name
                          and f.get("theme") == theme and f["width"] == width]
                compared.setdefault(frame["id"], []).append(route)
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
    if args.coverage:
        frames = [f for f in manifest.values() if (f["width"], f["height"]) in {(1440, 920), (390, 844)}]
        lines = [
            "# Offline Hybrid comparison inventory", "",
            f"{len(pairs)} pairs include {len(compared)} distinct screen IDs out of {len(frames)}. "
            f"{len(frames)-len(compared)} have no capture in this run. "
            f"{len(manifest)-len(frames)} component exports are outside this screen inventory.", "",
            "A capture means the viewer checked image dimensions and paired it with the listed reference. "
            "Visual acceptance requires separate review. Some references cover more than one fixture. "
            "See [PARITY.md](PARITY.md) for reproduction, role coverage and deviations.", "",
            "| Frame in offline ZIP | Theme | Width | Reference | Capture |", "|---|---|---|---|---|",
        ]
        for frame in sorted(frames, key=lambda f: (f["name"], -f["width"], f["theme"])):
            identifier = frame["id"]
            captures = ", ".join(compared.get(identifier, [])) or "Pending"
            lines.append(f'| {frame["name"]} | {frame["theme"]} | {frame["width"]} | {identifier} | {captures} |')
        args.coverage.write_text("\n".join(lines)+"\n")


if __name__ == "__main__":
    main()
