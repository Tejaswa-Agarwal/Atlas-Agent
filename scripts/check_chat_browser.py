"""Desktop/mobile smoke check. Invoke with a Python that has Playwright and a system Chromium."""
import argparse
import re
import asyncio
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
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
    from app.tools import web_fetch
    from app.core import account_mail

    class Tokens(httpx.AsyncByteStream):
        def __init__(self, prompt, delay=None):
            self.prompt = prompt
            self.delay = delay

        async def __aiter__(self):
            frames = [("**Received** ", None), (self.prompt, "stop")]
            if self.prompt == "Follow the live transcript":
                frames = [("First live paragraph.",None),("\n\nNew streaming paragraph.",None),("\n\nFinal live paragraph.","stop")]
            for text, finish in frames:
                frame = {"choices":[{"delta":{"content":text},"finish_reason":finish}]}
                yield ("data: "+json.dumps(frame)+"\n\n").encode()
                if finish is None:
                    await asyncio.sleep(self.delay if self.delay is not None else 25 if self.prompt=="Stop this run" else .25)
            yield b"data: [DONE]\n\n"

    if mail_fixture := os.environ.get("ATLAS_BROWSER_MAIL_FIXTURE"):
        def capture_mail(relay,password,recipient,title,content):
            assert relay[0]=="smtp.gmail.com" and password=="disposable email relay password"
            with Path(mail_fixture).open("a") as log:
                log.write(json.dumps([recipient,title,content])+"\n")
        account_mail.send = capture_mail

    horde_model = "koboldcpp/Fixture-Chat"
    horde_job = "00000000-0000-4000-8000-000000000001"
    background_attempts = set()
    search_failover = os.environ.get("ATLAS_BROWSER_SEARCH_FALLBACK") == "1"
    fixture_fetch_hosts = ("guide.example",) if os.environ.get("ATLAS_BROWSER_WEB_FETCH") == "1" else ()

    async def fixture_page(hosts, url, authorize):
        assert hosts == fixture_fetch_hosts and url == "https://guide.example/atlas"
        await authorize()
        await asyncio.sleep(.35)
        await authorize()
        return 'Untrusted webpage content. The fixture guide covers Atlas.'

    if fixture_fetch_hosts:
        web_fetch.fetch = fixture_page

    def transport(request):
        if request.url.host in {"searxng.fixture.invalid","searxng-backup.fixture.invalid"}:
            assert request.url.path == "/search"
            if search_failover and request.url.host == "searxng.fixture.invalid":
                return httpx.Response(429)
            if request.url.params["q"] in {"History of sundials", "sundial exhibit"}:
                return httpx.Response(200, json={"results": [{"title": "Museum sundial exhibit",
                    "url": "https://museum.example/sundials", "content": "Exhibit catalog."}]})
            assert request.url.params["q"] == "weather"
            return httpx.Response(200, json={"results": [{"url": "https://example.org/weather"}]})
        if request.url.host == "api.github.com":
            assert request.url.path == "/repos/github/docs"
            assert "authorization" not in request.headers
            return httpx.Response(200, json={"full_name": "github/docs", "description": "Documentation",
                                            "html_url": "https://github.com/github/docs", "default_branch": "main",
                                            "open_issues_count": 0, "archived": False})
        if request.url.host == "aihorde.net":
            if request.url.path == "/api/v2/status/models":
                assert "apikey" not in request.headers and request.url.params["chat"] == "true"
                return httpx.Response(200, json=[
                    {"name": "koboldcpp/Another-Available-Chat", "jobs": 4.0, "eta": 95, "chat": {"workers": 2}},
                    {"name": horde_model, "chat": {"workers": 1, "features": ["tools"]}},
                    {"name": "koboldcpp/Offline-Chat", "chat": {"workers": 0}},
                ])
            if request.method == "POST":
                assert request.url.path == "/api/v2/generate/chat/async"
                assert request.headers["apikey"] == "horde-fixture-key"
                body = json.loads(request.content)
                assert body["model"] in {horde_model, "koboldcpp/Another-Available-Chat"}
                if body["messages"][-1]["content"] == "Horde worker unavailable":
                    return httpx.Response(403, json={"rc": "NoEligibleWorker"})
                return httpx.Response(202, json={"id": horde_job})
            assert request.method == "GET" and request.url.path == "/api/v2/generate/chat/status/" + horde_job
            assert "apikey" not in request.headers
            return httpx.Response(200, json={"done": True, "generations": [{
                "finish_reason": "stop", "message": {"role": "assistant", "content": "AI Horde queued reply"},
            }]})
        if request.url.host == "api.groq.com":
            assert request.headers["authorization"] == "Bearer groq-fixture-key"
            if request.method == "GET":
                return httpx.Response(200, json={"data": [{"id": "llama-3.1-8b-instant"}]})
            body = json.loads(request.content)
            assert body["model"] == "llama-3.1-8b-instant" and "max_completion_tokens" in body
            assert isinstance(body["messages"][-1]["content"], str)
            if body["stream"]:
                assert body["temperature"] == 0.6 and body["top_p"] == 0.85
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
            body = json.loads(request.content)
            if body["contents"][-1]["parts"][0].get("text") != "Reply with OK.":
                assert body["generationConfig"]["temperature"] == 0.6
                assert body["generationConfig"]["topP"] == 0.85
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
            if request.url.path.endswith("/models"):
                return httpx.Response(200, json={"data": [{"id": "sandbox"}]})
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
                 "supported_parameters": ["tools"], "context_length": 32768,
                 "top_provider": {"max_completion_tokens": 4096}},
                {"id": "example/paid"},
            ]})
        body = json.loads(request.content)
        content = body["messages"][-1]["content"]
        if not body["stream"] and content.startswith('{"objective":'):
            context = json.loads(content)
            assert not body.get("tools")
            if "select_goal" in context["actions"]:
                decision = json.dumps({"action": "select_goal", "summary": "Select the approved topic.",
                    "topic": "History of sundials", "subgoal": "Research the history of sundials",
                    "criterion": "Gather one museum source."})
            elif context["objective"] == "Research the history of sundials":
                decision = json.dumps({"action": "research", "summary": "Search the approved topic."}
                    if "research" in context["actions"] else {"action": "finish", "summary": "Found a museum source."})
            elif context["objective"] == "Draft fixture release notes" and not context["evidence"]:
                assert context["workspace"]["name"] == "fixture-release.md"
                assert body["max_tokens"] == 768 and "reasoning_budget" not in body
                decision = json.dumps({"action": "propose_file", "summary": "Prepare notes for approval.",
                                       "draft": {"content": "# Fixture release notes\nReady for review.\n"}})
            else:
                assert context["objective"] in ("Review fixture release", "Draft fixture release notes")
                decision = json.dumps({"action": "wait", "summary": "Waiting for a fixture release update."})
            return httpx.Response(200, json={"choices": [{"message": {"content": decision}}],
                                            "usage": {"prompt_tokens": 96, "completion_tokens": 15}})
        if not body["stream"] and content.startswith(("We decided to stage the blue release.", "Summary fixture turn ")):
            return httpx.Response(200, json={"choices": [{"message": {"content": "Seeded."}}]})
        assert body["stream"]
        if content == "Recall the old release decision":
            assert any(message["content"].startswith("Earlier conversation summary") and
                       "stage the blue release" in message["content"] for message in body["messages"])
            assert not any(message["content"] == "We decided to stage the blue release." for message in body["messages"])
            return httpx.Response(200, stream=Tokens("The old decision was to stage the blue release."))
        if content == "Trigger fixture rate limit":
            return httpx.Response(429, headers={"Retry-After": "45"})
        if isinstance(content, str) and content.startswith("Background browser task"):
            first = content not in background_attempts
            background_attempts.add(content)
            return httpx.Response(200, stream=Tokens("Background work completed", 30 if first else .25))
        if content == "Search the web for the fixture sundial exhibit":
            assert "web_search" in [tool["function"]["name"] for tool in body["tools"]]
            call = {"index": 0, "id": "search", "function": {"name": "web_search",
                    "arguments": json.dumps({"query": "sundial exhibit"})}}
            frame = {"choices": [{"delta": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]}
            return httpx.Response(200, content=f"data: {json.dumps(frame)}\n\n")
        if body["messages"][-1]["role"] == "tool" and "Museum sundial exhibit" in content:
            return httpx.Response(200, stream=Tokens("Found the Museum sundial exhibit."))
        content = body["messages"][-1]["content"]
        if isinstance(content, str) and content.startswith("Index the browser archive"):
            assert "index_chat_document" in [tool["function"]["name"] for tool in body["tools"]]
            call = {"index": 0, "id": "index", "function": {"name": "index_chat_document", "arguments": "{}"}}
            frame = {"choices": [{"delta": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]}
            return httpx.Response(200, content=f"data: {json.dumps(frame)}\n\n")
        if body["messages"][-1]["role"] == "tool" and any(
            message.get("role") == "user" and isinstance(message.get("content"), str)
            and message["content"].startswith("Index the browser archive") for message in body["messages"]
        ):
            assert json.loads(json.loads(content)["result"])["state"] == "supported text indexed"
            return httpx.Response(200, stream=Tokens("Archive text indexed."))
        if content == "Create the fixture Word document":
            assert "create_chat_file" in [tool["function"]["name"] for tool in body["tools"]]
            call = {"index": 0, "id": "document", "function": {"name": "create_chat_file",
                "arguments": json.dumps({"name": "report.docx", "content": "Fixture report contents."})}}
            frame = {"choices": [{"delta": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]}
            return httpx.Response(200, content=f"data: {json.dumps(frame)}\n\n")
        if body["messages"][-1]["role"] == "tool" and "Staged report.docx" in content:
            return httpx.Response(200, stream=Tokens("Your Word document is ready."))
        if isinstance(content, str) and content.startswith(("Generate a PDF for ", "Save a protected file for ")):
            pdf = content.startswith("Generate a PDF for ")
            name = "create_chat_file" if pdf else "file_write"
            assert name in [tool["function"]["name"] for tool in body["tools"]]
            call = {"index": 0, "id": "ux-tool", "function": {"name": name, "arguments": json.dumps({
                "name": "summary.pdf" if pdf else "protected-" + content.rsplit(" ", 1)[-1] + ".md",
                "content": "Approved workflow content.",
                **({"replace_existing": True} if not pdf else {}),
            })}}
            calls = [call]
            if pdf:
                calls.append({"index":1,"id":"source","function":{"name":"create_chat_file",
                    "arguments":json.dumps({"name":"summary.txt","content":"<b>Untrusted preview</b>"})}})
            frame = {"choices": [{"delta": {"tool_calls": calls}, "finish_reason": "tool_calls"}]}
            return httpx.Response(200, content=f"data: {json.dumps(frame)}\n\n")
        if body["messages"][-1]["role"] == "tool" and "The user approved the change" in content:
            return httpx.Response(200, stream=Tokens("Continued after approval."))
        if body["messages"][-1]["role"] == "tool" and "Staged summary.txt" in content:
            return httpx.Response(200, stream=Tokens("Your PDF is ready."))
        if content == "Read the browser fixture page":
            if not any(item["function"]["name"]=="web_fetch" for item in body.get("tools",[])):
                return httpx.Response(200, stream=Tokens("Webpage access is disabled."))
            call = {"index":0,"id":"fixture-webpage","function":{"name":"web_fetch",
                    "arguments":json.dumps({"url":"https://guide.example/atlas"})}}
            frame = {"choices":[{"delta":{"tool_calls":[call]},"finish_reason":"tool_calls"}]}
            return httpx.Response(200,content=f"data: {json.dumps(frame)}\n\n")
        if body["messages"][-1]["role"] == "tool" and "fixture guide covers Atlas" in content:
            return httpx.Response(200, stream=Tokens("The public guide was read."))
        if isinstance(content, list):
            assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
            content = "Image route verified"
        return httpx.Response(200, stream=Tokens(content,delay=1.8 if content=="Follow the live transcript" else None))

    from contextlib import asynccontextmanager
    from app.core import discord_connection

    class FixtureDiscord:
        ready = False

        async def login(self, token):
            assert token == "discord-fixture-token"

        async def connect(self, *, reconnect):
            assert not reconnect
            self.ready = True
            await asyncio.Event().wait()

        async def wait_until_ready(self):
            while not self.ready:
                await asyncio.sleep(.01)

        def is_ready(self):
            return self.ready

    @asynccontextmanager
    async def fixture_discord(_):
        yield FixtureDiscord()

    discord_connection.open_bot = fixture_discord

    with tempfile.TemporaryDirectory() as directory:
        settings = Settings(SecretStr(os.environ["ATLAS_BROWSER_TEST_TOKEN"]), Path(directory)/"atlas.sqlite3",
                            (ProviderConfig("openrouter","https://openrouter.ai/api/v1","openrouter/free",SecretStr("fixture")),),
                            office_root=os.getenv("ATLAS_TEST_OFFICE_ROOT",""),
                            search_url="https://searxng.fixture.invalid/search",
                            web_fetch_hosts=fixture_fetch_hosts,
                            search_fallback_url="https://searxng-backup.fixture.invalid/search" if search_failover else None,
                            custom_free_routes={"custom-lab": ("https://custom.fixture.invalid/v1", "sandbox")},
                            ollama_route=("http://127.0.0.1:11434", "local-fixture:latest"),
                            gemini_free_tier=True, groq_free_plan=True)
        controller = create_app(settings, httpx.MockTransport(transport))
        interrupted = set()

        async def fixture_app(scope, receive, send):
            path = scope.get("path", "")
            cookie = dict(scope.get("headers", [])).get(b"cookie", b"")
            if not (path.endswith("/stream") and b"atlas_fixture_disconnect=1" in cookie):
                await controller(scope, receive, send)
                return

            async def disconnect_after_text(message):
                if message["type"] == "http.response.body" and path not in interrupted:
                    if b'"kind": "text"' in message.get("body", b""):
                        interrupted.add(path)
                        message = {**message, "more_body": False}
                await send(message)

            await controller(scope, receive, disconnect_after_text)

        uvicorn.run(fixture_app, fd=fd, log_level="warning")


def personal_section(page, name):
    if page.viewport_size["width"] <= 760:
        page.get_by_role("combobox", name="Personal settings").select_option(label=name)
    else:
        page.get_by_role("navigation", name="Personal settings").get_by_role("link", name=name, exact=True).click()


def exercise(browser, url, token, width):
    from playwright.sync_api import expect

    destination = os.getenv("ATLAS_CHAT_SCREENSHOTS")
    height = (920 if width >= 1200 else 844) if destination else 850
    page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")

    def capture(name, element):
        if not destination:
            return
        element.scroll_into_view_if_needed()
        page.evaluate("document.fonts.ready")
        original = page.locator("html").get_attribute("data-theme-mode")
        try:
            for theme in ("light", "dark"):
                page.emulate_media(color_scheme=theme)
                expect(page.locator("html")).to_have_attribute("data-theme", theme)
                expect(page.locator("html")).to_have_attribute("data-theme-mode", theme)
                page.wait_for_timeout(250)
                folder = Path(destination) / theme
                folder.mkdir(exist_ok=True, parents=True)
                page.screenshot(path=folder / f"{name}-{width}.png")
                assert element.evaluate("el => el.scrollWidth <= el.clientWidth+1")
        finally:
            page.emulate_media(color_scheme=original)

    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url + "/dashboard/legacy/")
    assert page.url.endswith("/dashboard/")
    page.get_by_role("button", name="Other sign-in options").click()
    page.get_by_role("button", name="Use a bearer token").click()
    page.get_by_label("Bearer token", exact=True).fill(token)
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
    options = page.get_by_role("button", name="Chat options")
    options.click()
    mode = page.get_by_role("group", name="Tool selection")
    automatic = mode.get_by_role("button", name="Automatic")
    disabled = mode.get_by_role("button", name="Disable tools for this chat")
    expect(automatic).to_have_attribute("aria-pressed", "true")
    disabled.click()
    page.get_by_role("button", name="Done").click()
    options.click()
    expect(disabled).to_have_attribute("aria-pressed", "true")
    automatic.click()
    page.get_by_role("button", name="Done").click()

    if width <= 1100:
        menu = page.get_by_role("button", name="Open navigation")
        expect(page.locator(".shell-nav-backdrop")).to_be_hidden()
        menu.click()
        expect(page.locator(".shell-nav-backdrop")).to_be_visible()
        nav = page.get_by_role("dialog", name="Navigation")
        expect(nav.get_by_role("button", name="Close navigation")).to_be_focused()
        assert nav.evaluate("element => element.scrollWidth <= element.clientWidth")
        page.keyboard.press("Escape")
        expect(menu).to_be_focused()
        expect(page.locator(".shell-nav-backdrop")).to_be_hidden()
    else:
        page.get_by_role("button", name="Collapse sidebar").click()
        expect(page.locator(".shell--nav-collapsed")).to_be_visible()
        page.reload()
        expect(page.get_by_role("button", name="Expand sidebar")).to_be_visible()
        page.get_by_role("button", name="Expand sidebar").click()

    page.keyboard.press("Control+k")
    search = page.get_by_label("Find a page")
    search.fill("Account")
    expect(page.get_by_role("option", name="Settings", exact=False)).to_be_visible()
    search.press("Enter")
    expect(page.get_by_role("heading", name="Account Settings")).to_be_visible()
    personal_section(page, "Preferences")
    page.get_by_role("button", name="Slate", exact=True).click()
    page.get_by_role("button", name="light", exact=True).click()
    expect(page.locator("html")).to_have_attribute("data-theme", "slate-light")
    page.reload()
    expect(page.get_by_role("heading", name="Appearance")).to_be_visible()
    expect(page.locator("html")).to_have_attribute("data-theme", "slate-light")

    if destination:
        page.get_by_role("button", name="Ember", exact=True).click()
        page.get_by_role("button", name="system", exact=True).click()
    if width == 390:
        shortcuts = page.get_by_role("navigation", name="Settings shortcuts")
        expect(shortcuts).to_be_visible()
        expect(page.get_by_role("link", name="Behavior and instructions")).to_have_count(0)
        shortcuts.locator("summary").click()
        shortcuts.get_by_role("link", name="Memory").click()
        expect(page.locator('[data-screen="memory"]')).to_be_visible()
        page.evaluate("location.hash = 'agents?scope=installation'")
        page.get_by_role("button", name="Tools & limits").click()
        page.get_by_text("Controller execution limits", exact=True).click()
        limit = page.get_by_label("Concurrent chat executions")
        limit.fill("4")
        page.get_by_role("button", name="Save controller limits").click()
        expect(page.get_by_text("Controller limits saved.", exact=True)).to_be_visible()
        page.reload()
        page.get_by_role("button", name="Tools & limits").click()
        page.get_by_text("Controller execution limits", exact=True).click()
        expect(limit).to_have_value("4")

    page.keyboard.press("Control+k")
    search.fill("Chat")
    search.press("Enter")
    name = f"Conversation recovery {width}"
    message = page.get_by_label("Message", exact=True)
    message.fill(name)
    message.press("Enter")
    expect(page.locator(".session-name")).to_have_text(name)
    expect(page.locator(".markdown strong")).to_have_count(1)
    page.get_by_role("button", name="Edit and resend").click()
    message.fill("Revised draft")
    message.press("Enter")
    expect(page.get_by_role("button", name="Regenerate")).to_have_count(2)
    page.get_by_role("button", name="Regenerate").last.click()
    expect(page.get_by_role("button", name="Regenerate")).to_have_count(3)

    message.fill(f"Generate a PDF for {width}")
    message.press("Enter")
    pdf = page.get_by_role("link", name="Download summary.pdf")
    card = page.locator(".chat-artifact").filter(has=pdf)
    expect(card).to_contain_text("PDF · ")
    capture("artifact", card)
    with page.expect_download() as saved:
        pdf.click()
    assert saved.value.path().read_bytes().startswith(b"%PDF")
    card.get_by_role("button",name="Preview summary.pdf").click()
    projection = page.get_by_role("dialog",name="summary.pdf")
    expect(projection).to_contain_text("Approved workflow content.")
    projection.get_by_role("button",name="Close").click()
    page.get_by_role("button",name="Preview",exact=True).click()
    preview = page.get_by_role("dialog",name="summary.txt")
    expect(preview).to_contain_text("<b>Untrusted preview</b>")
    expect(preview.locator("b")).to_have_count(0)
    preview.get_by_role("button",name="Close").click()
    card.get_by_role("button",name="File actions for summary.pdf").click()
    actions = page.get_by_role("dialog",name="summary.pdf")
    actions.get_by_role("button",name="Save to personal files").click()
    expect(actions.get_by_text("Saved to Files")).to_be_visible()
    actions.get_by_role("button",name="Revise in chat").click()
    expect(page.locator(".attachment-name")).to_contain_text("summary.pdf")
    page.get_by_role("button",name="Remove attachment").click()
    page.get_by_role("button",name="Attachments",exact=True).click()
    payload = b"atlas data\n"*60000
    page.get_by_label("Attach file",exact=True).set_input_files({
        "name":"transfer.txt","mimeType":"text/plain","buffer":payload})
    network = page.context.new_cdp_session(page)
    network.send("Network.enable")
    network.send("Network.emulateNetworkConditions",{"offline":False,"latency":0,
        "downloadThroughput":-1,"uploadThroughput":65536})
    page.get_by_role("button",name="Save to chat").click()
    expect(page.get_by_text(re.compile(r"Uploading attachment · [1-9][0-9]?%"))).to_be_visible()
    page.get_by_role("button",name="Cancel upload").click()
    expect(page.get_by_text("Upload cancelled.",exact=True)).to_be_visible()
    network.send("Network.disable")
    network.detach()
    page.get_by_role("button",name="Save to chat").click()
    expect(page.get_by_text("transfer.txt saved to this conversation.")).to_be_visible(timeout=15000)
    page.get_by_role("button",name="Attachments",exact=True).click()
    uploaded = page.get_by_role("link",name="transfer.txt",exact=True)
    expect(uploaded).to_have_count(1)
    with page.expect_download() as transfer:
        uploaded.click()
    assert transfer.value.path().read_bytes()==payload
    page.get_by_role("button",name="Close",exact=True).click()
    library = browser.new_page(storage_state=page.context.storage_state())
    try:
        library.on("pageerror", lambda error: errors.append(str(error)))
        library.on("response", lambda result: errors.append(f"library HTTP {result.status}") if result.status>=400 else None)
        library.set_viewport_size({"width":width,"height":850})
        library.goto(url+"/dashboard/#files")
        with library.expect_download() as copy:
            library.get_by_role("link",name="Download summary.pdf").click()
        assert copy.value.path().read_bytes()==saved.value.path().read_bytes()
        expect(library.get_by_label("Select summary.pdf",exact=True)).to_have_count(0)
        library.get_by_role("button", name="Select files", exact=True).click()
        library.get_by_label("Select summary.pdf",exact=True).check()
        library.get_by_role("button",name="Assemble PDF").click()
        assembly = library.get_by_role("dialog",name="Selected files")
        assembly.get_by_label("Pages from summary.pdf").fill("1")
        assembly.get_by_role("button",name="Assemble PDF").click()
        with library.expect_download() as assembled:
            library.get_by_role("link",name="Download Selected.pdf").click()
        assert assembled.value.path().read_bytes().startswith(b"%PDF-")
        library.get_by_label("Manage Selected.pdf",exact=True).click()
        library.get_by_role("button",name="Delete Selected.pdf").click()
        library.get_by_role("button",name="Delete permanently").click()
        expect(library.get_by_role("link",name="Download Selected.pdf")).to_have_count(0)
        library.get_by_label("Manage summary.pdf",exact=True).click()
        library.get_by_role("button",name="Delete summary.pdf").click()
        library.get_by_role("button",name="Delete permanently").click()
        expect(library.get_by_role("link",name="Download summary.pdf")).to_have_count(0)
        library.get_by_role("button",name="Upload to library").click()
        dialog=library.get_by_role("dialog",name="Upload to library")
        from io import BytesIO
        from openpyxl import Workbook, load_workbook
        book = Workbook()
        book.active["A1"] = "Before"
        buffer = BytesIO()
        book.save(buffer)
        dialog.get_by_label("Choose files").set_input_files({
            "name":"book.xlsx","mimeType":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "buffer":buffer.getvalue()})
        dialog.get_by_role("button",name="Upload",exact=True).click()
        library.get_by_label("Select book.xlsx",exact=True).check()
        library.get_by_role("button",name="Edit a copy").click()
        editor = library.get_by_role("dialog",name="Selected files")
        editor.get_by_label("Worksheet").fill("Sheet")
        editor.get_by_label("Existing cell").fill("A1")
        editor.get_by_label("Replacement text").fill("After")
        editor.get_by_role("button",name="Save edited copy").click()
        with library.expect_download() as revised:
            library.get_by_role("link",name="Download Edited.xlsx").click()
        assert load_workbook(BytesIO(revised.value.path().read_bytes())).active["A1"].value == "After"
        library.get_by_role("button",name="Preview Edited.xlsx").click()
        projection = library.get_by_role("dialog",name="Edited.xlsx")
        expect(projection).to_contain_text("A1: After")
        projection.get_by_role("button",name="Close").click()
        cleanup = ["Edited.xlsx","book.xlsx"]
        if os.getenv("ATLAS_TEST_OFFICE_ROOT"):
            library.get_by_label("Select Edited.xlsx",exact=True).check()
            library.get_by_role("button",name="Convert to PDF").click()
            library.get_by_role("dialog",name="Selected files").get_by_role("button",name="Convert to PDF").click()
            with library.expect_download() as converted:
                library.get_by_role("link",name="Download Converted.pdf").click()
            from pypdf import PdfReader
            assert "A1: After" in PdfReader(converted.value.path()).pages[0].extract_text()
            cleanup.append("Converted.pdf")
            from PIL import Image
            from pptx import Presentation
            deck=Presentation()
            deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text="Heading"
            prepared=BytesIO()
            deck.save(prepared)
            photo = BytesIO()
            Image.new("RGB",(100,60),"green").save(photo,format="PNG")
            library.get_by_role("button",name="Upload to library").click()
            dialog.get_by_label("Choose files").set_input_files([
                {"name":"cover.png","mimeType":"image/png","buffer":photo.getvalue()},
                {"name":"deck.pptx","mimeType":"application/vnd.openxmlformats-officedocument.presentationml.presentation",
                 "buffer":prepared.getvalue()}])
            dialog.get_by_role("button",name="Upload",exact=True).click()
            for filename in ("deck.pptx","cover.png"):
                library.get_by_label("Select "+filename,exact=True).check()
            library.get_by_role("button",name="Append image").click()
            selection = library.get_by_role("dialog",name="Selected files")
            selection.get_by_role("button",name="Append image").click()
            library.get_by_label("Select Illustrated.pptx",exact=True).check()
            library.get_by_role("button",name="Render slide").click()
            selection.get_by_label("Slide number").fill("2")
            selection.get_by_role("button",name="Render slide").click()
            library.get_by_role("button",name="Cancel file task").click()
            library.get_by_role("button",name="Retry file task").click()
            expect(library.get_by_role("button",name="Cancel file task")).to_be_visible()
            library.reload()
            library.get_by_role("button",name="Preview Slide.png").click()
            image = library.get_by_role("img",name="Preview of Slide.png")
            expect(image).to_be_visible()
            assert image.evaluate("async img => {await img.decode(); return img.naturalWidth > 0}")
            library.get_by_role("dialog",name="Slide.png").get_by_role("button",name="Close").click()
            library.get_by_role("button", name="Select files", exact=True).click()
            library.get_by_label("Select Slide.png",exact=True).check()
            library.get_by_role("button",name="Resize image").click()
            selection.get_by_label("Maximum edge in pixels").fill("250")
            selection.get_by_role("button",name="Save image copy").click()
            with library.expect_download() as derivative:
                library.get_by_role("link",name="Download Resized.jpg").click()
            with Image.open(derivative.value.path()) as resized:
                assert max(resized.size)==250 and resized.format=="JPEG"
            cleanup.extend(["cover.png","deck.pptx","Illustrated.pptx","Slide.png","Resized.jpg"])
        for filename in cleanup:
            library.get_by_label("Manage "+filename,exact=True).click()
            library.get_by_role("button",name="Delete "+filename).click()
            library.get_by_role("button",name="Delete permanently").click()
            expect(library.get_by_role("link",name="Download "+filename)).to_have_count(0)
        library.get_by_role("button",name="Upload to library").click()
        names=[f"notes-{width}.md",f"data-{width}.tsv"]
        dialog.get_by_label("Choose files").set_input_files([
            {"name":name,"mimeType":"text/plain","buffer":b"sample"} for name in names])
        dialog.get_by_role("button",name="Upload",exact=True).click()
        for filename in names:
            expect(library.get_by_role("link",name="Download "+filename)).to_be_visible()
        if width == 390:
            library.get_by_role("button", name="Search files", exact=True).click()
        library.get_by_label("Filter files").fill(names[1])
        expect(library.get_by_role("link",name="Download "+names[0])).to_have_count(0)
        library.get_by_label("File library").select_option("size")
        library.get_by_label("Manage "+names[1],exact=True).click()
        library.get_by_role("button",name="Rename "+names[1]).click()
        library.get_by_label("New filename").fill(f"changed-{width}.tsv")
        library.get_by_role("button",name="Rename file",exact=True).click()
        expect(library.get_by_role("dialog",name="Rename saved file")).to_have_count(0)
        expect(library.get_by_label("Filter files")).to_have_value("")
        expect(library.get_by_role("link",name=f"Download changed-{width}.tsv")).to_be_visible()
        library.get_by_role("button",name="New folder").click()
        folder_name=f"Reports {width}"
        library.get_by_label("Folder name").fill(folder_name)
        library.get_by_role("button",name="Create folder").click()
        picker=library.get_by_role("combobox",name="Folder",exact=True)
        expect(picker).to_have_value(re.compile(r"^[0-9a-f]{32}$"))
        library.get_by_label("Folder actions",exact=True).click()
        library.get_by_role("button",name="Rename folder").click()
        folder_name=f"Reviewed {width}"
        library.get_by_label("Folder name").fill(folder_name)
        library.get_by_role("button",name="Save folder name").click()
        expect(picker.get_by_role("option",name=folder_name)).to_have_count(1)
        picker.select_option("all")
        for filename in (names[0], f"changed-{width}.tsv"):
            library.get_by_label("Select "+filename,exact=True).check()
        library.get_by_role("button",name="Copy",exact=True).click()
        library.get_by_label("Destination").select_option(label=folder_name)
        library.get_by_role("button",name="Copy files").click()
        expect(picker).to_have_value(re.compile(r"^[0-9a-f]{32}$"))
        expect(library.get_by_role("checkbox",name="Select ",exact=False)).to_have_count(2)
        library.get_by_label("Select "+names[0],exact=True).check()
        library.get_by_role("button",name="Delete selected").click()
        library.get_by_role("button",name="Delete permanently").click()
        expect(library.get_by_role("checkbox",name="Select ",exact=False)).to_have_count(1)
        library.get_by_label(f"Select changed-{width}.tsv").check()
        library.get_by_role("button",name="Move",exact=True).click()
        library.get_by_role("button",name="Move files").click()
        expect(picker).to_have_value("")
        picker.select_option(label=folder_name)
        library.get_by_label("Folder actions",exact=True).click()
        library.get_by_role("button",name="Delete folder").click()
        library.get_by_role("button",name="Confirm deletion").click()
        if width >= 1200:
            expect(library.get_by_role("navigation",name="Locations").get_by_role("button",name="All files")).to_have_attribute("aria-pressed","true")
        else:
            expect(picker).to_have_value("all")
        library.get_by_label("Select "+names[0],exact=True).check()
        library.get_by_role("button",name="Create ZIP").click()
        dialog=library.get_by_role("dialog",name="Selected files")
        dialog.get_by_label("Archive name").fill(f"sample-{width}.zip")
        dialog.get_by_role("button",name="Create ZIP").click()
        library.get_by_label(f"Select sample-{width}.zip").check()
        library.get_by_role("button",name="Extract ZIP").click()
        dialog.get_by_role("button",name="Extract ZIP").click()
        expect(library.get_by_label("Select "+names[0],exact=True)).to_have_count(2)
        assert library.evaluate("document.documentElement.scrollWidth <= innerWidth")
    finally:
        library.close()
    expect(page.get_by_role("region", name="Task approval")).to_have_count(0)
    headers = {"Authorization": "Bearer " + token}
    assert page.request.put(url + f"/v1/workspace/protected-{width}.md", headers=headers,
                            data={"content": "Workspace original.", "confirm": True}).ok
    message.fill(f"Save a protected file for {width}")
    message.press("Enter")
    request = page.get_by_role("region", name="Task approval")
    expect(request).to_be_visible()
    page.reload()
    expect(request.get_by_role("button", name="Deny")).to_be_visible()
    capture("approval", request)
    request.get_by_role("button", name="Review & approve").click()
    expect(request.get_by_text("Workspace original.", exact=True)).to_be_visible()
    expect(request.get_by_text("Approved workflow content.", exact=True)).to_be_visible()
    capture("details", request)
    request.get_by_role("button", name="Approve once").click()
    expect(page.locator(".assistant-message .markdown").last).to_contain_text("Continued after approval.")
    expect(page.get_by_role("button", name="Stop generation")).to_have_count(0)
    assert page.url.split("#")[-1].startswith("chat?thread=")

    page.context.add_cookies([{"name": "atlas_fixture_disconnect", "value": "1", "url": url}])
    message.fill("Stop this run")
    partial = page.locator(".chat-bubble.streaming .markdown")
    with page.expect_request(
        lambda request: request.url.endswith("/stream") and "last-event-id" in request.all_headers(),
        timeout=12000,
    ) as request:
        message.press("Enter")
        expect(partial).to_have_text("Received", use_inner_text=True)
    assert int(request.value.all_headers().get("last-event-id", "0")) > 0
    expect(partial).to_have_text("Received", use_inner_text=True)
    page.reload()
    expect(page.locator(".session-name")).to_have_text(name)
    expect(partial).to_have_text("Received", use_inner_text=True)
    page.get_by_role("button", name="Stop generation").click()
    expect(page.get_by_text("Generation cancelled", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Regenerate")).to_have_count(5)

    page.get_by_role("button", name="Conversation settings").click()
    page.get_by_role("checkbox", name="Archive conversation").check()
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("Archived", exact=True)).to_be_visible()
    expect(message).to_have_count(0)
    if width <= 1100:
        page.get_by_role("button", name="Open navigation").click()
    history = page.get_by_role("region", name="Chat history")
    history.get_by_role("button", name="Archived chats").click()
    page.get_by_role("region", name="Conversation browser").get_by_role("link", name=name).click()
    expect(page.locator(".session-name")).to_have_text(name)
    page.get_by_role("button", name="Conversation settings").click()
    page.get_by_role("button", name="Clear or delete").click()
    page.get_by_role("button", name="Clear messages only").click()
    page.get_by_role("button", name="Clear permanently").click()
    expect(page.get_by_role("button", name="Regenerate")).to_have_count(0)
    page.get_by_role("button", name="Conversation settings").click()
    page.get_by_role("button", name="Clear or delete").click()
    page.get_by_role("button", name="Delete chat").click()
    expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
    options.click()
    page.get_by_label("Run in background").check()
    page.get_by_role("button", name="Done").click()
    message.fill(f"Background browser task {width}")
    message.press("Enter")
    expect(page.locator(".chat-bubble.streaming .markdown")).to_have_text("Received", use_inner_text=True)
    progress = page.get_by_role("region", name="Background task")
    progress.get_by_role("button", name="Pause task").click()
    expect(progress.get_by_role("button", name="Resume task")).to_be_visible()
    page.reload()
    progress.get_by_role("button", name="Resume task").click()
    expect(page.locator(".assistant-message .markdown").last).to_contain_text("Background work completed")
    if width == 390:
        assert page.request.post(url + "/v1/session", headers=headers, data={"prompt": "Who are you?"}).ok
        page.reload()
        page.get_by_role("button", name="Open navigation").click()
        history.get_by_role("link", name="Earlier chats").click()
        expect(page.get_by_text("Who are you?", exact=True)).to_be_visible()
        page.get_by_role("button", name="Clear history").click()
        page.get_by_role("dialog").get_by_role("button", name="Clear permanently").click()
        expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
        registration = page.request.post(url + "/v1/users", headers=headers, data={"name": "Browser member", "confirm": True})
        assert registration.ok
        member = browser.new_page(viewport={"width": width, "height": 850})
        try:
            member.goto(url + "/dashboard/")
            member.get_by_role("button", name="Other sign-in options").click()
            member.get_by_role("button", name="Use a bearer token").click()
            member.get_by_label("Bearer token", exact=True).fill(registration.json()["token"])
            member.get_by_role("button", name="Sign in", exact=True).click()
            member.get_by_role("button", name="Open navigation").click()
            navigation = member.get_by_role("dialog", name="Navigation")
            expect(navigation.get_by_role("button", name="New chat")).to_be_visible()
            expect(navigation.get_by_role("button", name="Administration")).to_have_count(0)
            member.keyboard.press("Escape")
            member.evaluate("location.hash = 'providers'")
            expect(member.get_by_role("heading", name="Access denied")).to_be_visible()
        finally:
            member.close()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.close()
    print(f"{width}px · chat, PDF, inline approval, task pause/resume, SSE reconnect and history controls")


def browser_check(widths=(1280,390), *, measure=False):
    from playwright.sync_api import sync_playwright
    token = secrets.token_urlsafe(32)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        listener.listen()
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        python_path = os.pathsep.join(filter(None, [str(ROOT), os.environ.get("PYTHONPATH")]))
        process = subprocess.Popen([sys.executable,__file__,"--serve",str(listener.fileno())],
            pass_fds=(listener.fileno(),), cwd=ROOT, env={**os.environ,"PYTHONPATH":python_path,"ATLAS_BROWSER_TEST_TOKEN":token})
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
            status = Path(f"/proc/{process.pid}/status")
            def memory(key):
                if measure and status.exists():
                    print(next(line for line in status.read_text().splitlines() if line.startswith(key)))
            memory("VmRSS:")
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=shutil.which("chromium"))
                for width in widths:
                    exercise(browser,url,token,width)
                memory("VmHWM:")
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=15)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve",type=int,help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.serve is None:
        browser_check((1440,390) if os.getenv("ATLAS_CHAT_SCREENSHOTS") else (1280,390))
    else:
        serve(args.serve)
