"""Desktop/mobile smoke check. Invoke with a Python that has Playwright and a system Chromium."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def serve(fd):
    import httpx
    import uvicorn
    from pydantic import SecretStr
    from app.config import ProviderConfig, Settings
    from app.main import create_app

    class Tokens(httpx.AsyncByteStream):
        def __init__(self, prompt):
            self.prompt = prompt

        async def __aiter__(self):
            for text, finish in [("**Received** ", None), (self.prompt, "stop")]:
                frame = {"choices":[{"delta":{"content":text},"finish_reason":finish}]}
                yield ("data: "+json.dumps(frame)+"\n\n").encode()
                if finish is None:
                    await asyncio.sleep(25 if self.prompt=="Stop this run" else .25)
            yield b"data: [DONE]\n\n"

    def transport(request):
        if request.url.host == "api.groq.com":
            assert request.headers["authorization"] == "Bearer groq-fixture-key"
            if request.method == "GET":
                return httpx.Response(200, json={"data": [{"id": "llama-3.1-8b-instant"}]})
            body = json.loads(request.content)
            assert body["model"] == "llama-3.1-8b-instant" and "max_completion_tokens" in body
            assert isinstance(body["messages"][-1]["content"], str)
            if body["stream"]:
                return httpx.Response(200, stream=Tokens("Groq fixture reply"))
            return httpx.Response(200, json={"choices": [{"message": {"content": "Ready"}}]})
        if request.url.host == "generativelanguage.googleapis.com":
            assert request.headers["x-goog-api-key"] == "gemini-fixture-key"
            assert "authorization" not in request.headers
            if request.method == "GET":
                return httpx.Response(200, json={
                    "name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"],
                })
            assert request.url.path.endswith("/gemini-2.5-flash-lite:streamGenerateContent")
            frame = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "Gemini fixture reply"}]}}]}
            return httpx.Response(200, text="data: " + json.dumps(frame) + "\n\n")
        if request.url.host == "127.0.0.1":
            assert "authorization" not in request.headers
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "local-fixture:latest"}]})
            assert request.url.path == "/api/chat"
            assert json.loads(request.content)["model"] == "local-fixture:latest"
            return httpx.Response(200, content=b'{"message":{"content":"Ollama fixture reply"},"done":true}\n')
        if request.url.host == "custom.fixture.invalid":
            assert request.headers["authorization"] == "Bearer dedicated-fixture"
            body = json.loads(request.content)
            assert body["model"] == "sandbox"
            if body["stream"]:
                return httpx.Response(200, stream=Tokens("Custom route verified"))
            return httpx.Response(200, json={"choices": [{"message": {"content": "Ready"}}]})
        if request.url.path == "/api/v1/key":
            assert request.url.host == "openrouter.ai"
            assert request.headers["authorization"] == "Bearer fixture"
            return httpx.Response(200, json={"data": {
                "free_model_daily_requests": {"limit": 50, "used": 12, "remaining": 38},
            }})
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [
                {"id": "openrouter/free"},
                {"id": "example/vision:free", "architecture": {"input_modalities": ["text", "image"]},
                 "supported_parameters": ["tools"]},
                {"id": "example/paid"},
            ]})
        body = json.loads(request.content)
        assert body["stream"]
        if body["messages"][-1]["content"] == "Trigger fixture rate limit":
            return httpx.Response(429, headers={"Retry-After": "45"})
        content = body["messages"][-1]["content"]
        if isinstance(content, list):
            assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
            content = "Image route verified"
        return httpx.Response(200, stream=Tokens(content))

    from contextlib import asynccontextmanager
    from app.core import discord_connection

    class FixtureDiscord:
        ready = False

        async def login(self, token):
            assert token == "discord-fixture-token"

        async def connect(self, *, reconnect):
            assert reconnect
            self.ready = True
            await asyncio.Event().wait()

        def is_ready(self):
            return self.ready

    @asynccontextmanager
    async def fixture_discord(_):
        yield FixtureDiscord()

    discord_connection.open_bot = fixture_discord

    with tempfile.TemporaryDirectory() as directory:
        settings = Settings(SecretStr(os.environ["ATLAS_BROWSER_TEST_TOKEN"]), Path(directory)/"atlas.sqlite3",
                            (ProviderConfig("openrouter","https://offline.invalid","openrouter/free",SecretStr("fixture")),),
                            custom_free_routes={"custom-lab": ("https://custom.fixture.invalid/v1", "sandbox")},
                            ollama_route=("http://127.0.0.1:11434", "local-fixture:latest"),
                            gemini_free_tier=True, groq_free_plan=True)
        uvicorn.run(create_app(settings,httpx.MockTransport(transport)),fd=fd,log_level="warning")


def exercise(browser, url, token, width):
    from playwright.sync_api import expect
    page = browser.new_page(viewport={"width":width,"height":850})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url+"/dashboard/legacy/")
    page.locator("#access-mode").select_option("token")
    page.locator("#token").fill(token)
    page.locator("#access-submit").click()
    menu = page.locator("#menu")
    def navigate(name):
        expect(page.locator("#shell")).to_be_visible()
        if not page.locator("#navigation").is_visible():
            menu.click()
        page.get_by_role("button",name=name,exact=True).click()

    expect(page.get_by_role("heading",name="Private conversation")).to_be_visible()
    expect(page.get_by_role("status",name="").filter(has_text="Controller online")).to_be_visible()
    if width <= 720:
        menu.click()
        expect(page.get_by_role("button",name="Chat",exact=True)).to_be_focused()
        groups=page.locator("#navigation .nav-group")
        workspace=groups.nth(0).bounding_box()
        administration=groups.nth(1).bounding_box()
        assert administration["y"] >= workspace["y"]+workspace["height"]
        assert page.locator("#navigation nav").evaluate("n => n.scrollWidth <= n.clientWidth")
        assert page.locator("#navigation").evaluate("n => n.scrollWidth <= n.clientWidth")
        for action in page.locator("#session-toolbar .thread-actions > button").all():
            assert action.bounding_box()["width"] >= 44
        page.keyboard.press("Escape")
        expect(menu).to_be_focused()
    page.keyboard.press("Control+k")
    page.get_by_label("Search pages").fill("Overview")
    page.get_by_label("Search pages").press("Enter")
    expect(page.get_by_text("Enabled routes",exact=True)).to_be_visible()
    if width <= 720:
        expect(page.locator("#navigation")).to_be_hidden()
    navigate("Providers")
    expect(page.get_by_role("heading",name="Routing policy")).to_be_visible()
    timeout = page.get_by_label("Attempt timeout (seconds)")
    timeout_value = str(45 + width % 7)
    timeout.fill(timeout_value)
    page.get_by_role("button",name="Review routing changes").click()
    page.get_by_role("button",name="Confirm routing").click()
    expect(timeout).to_have_value(timeout_value)
    page.reload()
    navigate("Providers")
    expect(timeout).to_have_value(timeout_value)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    navigate("Memory")
    expect(page.get_by_role("heading",name="Saved memories")).to_be_visible()
    for note in page.get_by_role("button",name="Delete",exact=True).all():
        note.click()
        page.get_by_role("button",name="Delete memory",exact=True).click()
        expect(page.get_by_text("No memories in this scope.")).to_be_visible()
    page.get_by_role("button",name="New memory").click()
    page.get_by_label("Memory text").fill("Browser memory")
    page.get_by_role("button",name="Save memory").click()
    expect(page.get_by_text("Browser memory",exact=True)).to_be_visible()
    page.get_by_role("button",name="Edit",exact=True).click()
    page.get_by_label("Memory text").fill("Edited memory")
    page.get_by_role("button",name="Save memory").click()
    expect(page.get_by_text("Edited memory",exact=True)).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("link",name="Export",exact=True).click()
    archive=Path(download.value.path()).read_bytes()
    page.get_by_role("button",name="Delete",exact=True).click()
    page.get_by_role("button",name="Delete memory",exact=True).click()
    expect(page.get_by_text("No memories in this scope.")).to_be_visible()
    page.get_by_role("button",name="Import",exact=True).click()
    page.get_by_label("Atlas memory archive").set_input_files(
        {"name":"memory.json","mimeType":"application/json","buffer":archive})
    page.get_by_role("button",name="Import into Personal").click()
    expect(page.get_by_text("Edited memory",exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    navigate("Files")
    page.get_by_role("button",name="Upload",exact=True).click()
    page.get_by_label("Text file (up to 16 KiB)").set_input_files(
        {"name":f"upload-{width}.txt","mimeType":"text/plain","buffer":b"Uploaded file"})
    page.get_by_role("button",name="Upload file",exact=True).click()
    expect(page.get_by_role("button",name=f"upload-{width}.txt",exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button",name="New file").click()
    filename="browser-"+str(width)+".txt"
    page.get_by_label("Filename").fill(filename)
    page.get_by_label("File contents").fill("Text file")
    page.get_by_role("button",name="Save file").click()
    page.get_by_role("button",name=filename,exact=True).click()
    expect(page.get_by_label("File contents")).to_have_value("Text file")
    page.get_by_label("File contents").fill("Edited file")
    page.get_by_role("button",name="Save file").click()
    with page.expect_download() as download:
        page.get_by_role("link",name="Download "+filename).click()
    assert Path(download.value.path()).read_text()=="Edited file"
    page.get_by_role("button",name=filename,exact=True).click()
    page.get_by_role("button",name="Delete file").click()
    page.get_by_role("button",name="Delete permanently").click()
    expect(page.get_by_role("button",name=filename,exact=True)).to_have_count(0)
    navigate("Chat")
    page.get_by_role("button", name="New conversation").click()
    name = "Design "+str(width)
    page.get_by_label("Conversation name").fill(name)
    page.get_by_text("Save conversation",exact=True).click()
    expect(page.get_by_role("heading",name=name)).to_be_visible()
    inspector=page.locator(".chat-inspector")
    page.get_by_role("button",name="Plan a task").click()
    expect(page.get_by_label("Message",exact=True)).to_have_value("Help me plan the following task: ")
    expect(inspector).not_to_have_attribute("open","")
    inspector.locator("summary").first.click()
    expect(page.get_by_label("Scope",exact=True)).to_be_visible()
    message = page.get_by_label("Message",exact=True)
    message.fill("first draft")
    message.press("Enter")
    expect(page.locator(".markdown b")).to_have_text("Received")
    page.get_by_text("Edit and resend",exact=True).click()
    message.fill("updated draft")
    message.press("Enter")
    expect(page.locator(".markdown b")).to_have_count(2)
    page.get_by_text("Regenerate",exact=True).last.click()
    expect(page.locator(".markdown b")).to_have_count(3)
    message.fill("Stop this run")
    message.press("Enter")
    expect(page.locator(".live p")).to_contain_text("Received")
    page.reload()
    navigate("Chat")
    expect(page.locator(".live p")).to_contain_text("Received")
    page.get_by_role("button",name="Stop generation").click()
    expect(page.get_by_text("Generation cancelled",exact=True)).to_be_visible()
    if inspector.get_attribute("open") is None:
        inspector.locator("summary").first.click()
    expect(page.get_by_text("Last generation · cancelled")).to_be_visible()
    expect(page.locator(".markdown b")).to_have_count(3)
    page.get_by_text("Attachments and model",exact=True).click()
    page.get_by_label("Inference route").select_option(label="openrouter / openrouter/free")
    page.get_by_label("Attach to conversation").set_input_files(
        {"name":"notes.txt","mimeType":"text/plain","buffer":b"reference"})
    expect(page.get_by_role("link",name="notes.txt")).to_be_visible()
    expect(page.get_by_label("Inference route")).to_have_value('["openrouter","openrouter/free"]')
    page.get_by_role("button",name="Browse conversations").click()
    page.get_by_label("Search names and messages").fill("updated draft")
    page.get_by_role("button",name="Search",exact=True).click()
    page.get_by_role("dialog").get_by_role("button",name=name,exact=True).click()
    if inspector.get_attribute("open") is None:
        inspector.locator("summary").first.click()
    page.get_by_role("button",name="Conversation settings").click()
    page.get_by_label("Conversation name").fill(name+" archive")
    page.get_by_label("Status").select_option("archived")
    page.get_by_role("button",name="Save conversation").click()
    expect(page.locator(".thread-title").get_by_text("Archived",exact=True)).to_be_visible()
    if inspector.get_attribute("open") is None:
        inspector.locator("summary").first.click()
    page.get_by_role("button",name="Conversation settings").click()
    page.get_by_role("button",name="Delete conversation").click()
    page.get_by_role("button",name="Delete permanently").click()
    expect(page.get_by_role("heading",name="Private conversation")).to_be_visible()
    if width<=720:
        menu.click()
    page.locator("#theme").click()
    if page.locator("#navigation").is_visible():
        (page.locator("#drawer-close") if width<=720 else menu).click()
    expect(page.locator("#navigation")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.close()
    print(f"{width}px dashboard, routing, memory, workspace files, chat, replay, stop, attachments, search, model and appearance passed")


def browser_check():
    from playwright.sync_api import sync_playwright
    token = secrets.token_urlsafe(32)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        listener.listen()
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        process = subprocess.Popen([ROOT/".venv/bin/python",__file__,"--serve",str(listener.fileno())],
            pass_fds=(listener.fileno(),), cwd=ROOT, env={**os.environ,"PYTHONPATH":str(ROOT),"ATLAS_BROWSER_TEST_TOKEN":token})
        try:
            for _ in range(50):
                try:
                    with urlopen(url+"/health",timeout=.25) as response:
                        assert json.load(response)["status"]=="ok"
                    break
                except OSError:
                    if process.poll() is not None:
                        raise RuntimeError("Controller exited")
                    time.sleep(.1)
            else:
                raise RuntimeError("Controller did not become healthy")
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=shutil.which("chromium"))
                for width in (1280,390):
                    exercise(browser,url,token,width)
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=15)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve",type=int,help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.serve is None:
        browser_check()
    else:
        serve(args.serve)
