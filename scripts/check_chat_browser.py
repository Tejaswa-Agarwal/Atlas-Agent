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
        body = json.loads(request.content)
        assert body["stream"]
        return httpx.Response(200, stream=Tokens(body["messages"][-1]["content"]))

    with tempfile.TemporaryDirectory() as directory:
        settings = Settings(SecretStr(os.environ["ATLAS_BROWSER_TEST_TOKEN"]), Path(directory)/"atlas.sqlite3",
                            (ProviderConfig("test","https://offline.invalid","test",SecretStr("fixture")),))
        uvicorn.run(create_app(settings,httpx.MockTransport(transport)),fd=fd,log_level="warning")


def exercise(browser, url, token, width):
    from playwright.sync_api import expect
    page = browser.new_page(viewport={"width":width,"height":850})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url+"/dashboard/")
    page.locator("#access-mode").select_option("token")
    page.locator("#token").fill(token)
    page.locator("#access-submit").click()
    chat = page.get_by_role("button", name="Chat", exact=True)
    chat.click()
    page.get_by_role("button", name="New conversation").click()
    name = "Design "+str(width)
    page.get_by_label("Conversation name").fill(name)
    page.get_by_text("Save conversation",exact=True).click()
    expect(page.get_by_role("heading",name=name)).to_be_visible()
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
    chat.click()
    expect(page.locator(".live p")).to_contain_text("Received")
    page.get_by_role("button",name="Stop generation").click()
    expect(page.get_by_text("Last generation · cancelled")).to_be_visible()
    expect(page.locator(".markdown b")).to_have_count(3)
    page.get_by_text("Attachments and model",exact=True).click()
    page.get_by_label("Inference route").select_option(label="test / test")
    page.get_by_label("Attach to conversation").set_input_files(
        {"name":"notes.txt","mimeType":"text/plain","buffer":b"reference"})
    expect(page.get_by_role("link",name="notes.txt")).to_be_visible()
    expect(page.get_by_label("Inference route")).to_have_value('["test","test"]')
    page.get_by_role("button",name="Browse conversations").click()
    page.get_by_label("Search names and messages").fill("updated draft")
    page.get_by_role("button",name="Search",exact=True).click()
    page.get_by_role("dialog").get_by_role("button",name=name,exact=True).click()
    page.get_by_role("button",name="Conversation settings").click()
    page.get_by_label("Conversation name").fill(name+" archive")
    page.get_by_label("Status").select_option("archived")
    page.get_by_role("button",name="Save conversation").click()
    expect(page.get_by_text("Archived conversation",exact=True)).to_be_visible()
    page.get_by_role("button",name="Conversation settings").click()
    page.get_by_role("button",name="Delete conversation").click()
    page.get_by_role("button",name="Delete permanently").click()
    expect(page.get_by_role("heading",name="Private conversation")).to_be_visible()
    page.locator("#theme").click()
    page.locator("#menu").click()
    expect(page.locator("#navigation")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.close()
    print(f"{width}px chat, replay, stop, attachments, search, model and appearance passed")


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
