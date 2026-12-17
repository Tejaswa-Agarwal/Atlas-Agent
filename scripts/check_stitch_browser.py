"""Check the staged Stitch console against a disposable Atlas controller."""
import argparse
from io import BytesIO
import re
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright
import check_chat_browser as fixture

WIDTHS = (360, 390, 430, 768, 1024, 1440, 1920)


def exercise(browser, url, token, _):
    for width in WIDTHS:
        page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme="dark", reduced_motion="reduce")
        page.set_default_timeout(8000)
        errors = []
        network_errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        def console_message(message):
            if message.type == "error" and not message.text.startswith("Failed to load resource"):
                errors.append(message.text)

        def check_response(response):
            if response.status < 400:
                return
            path = response.url.removeprefix(url)
            if response.status == 422 and path == "/v1/runs" and width == 390:
                return  # Sending an image with the pinned text model is an intentional denial.
            network_errors.append((response.status, path))

        page.on("console", console_message)
        page.on("response", check_response)
        page.goto(url + "/dashboard/")
        expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
        def capture(screen):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (screen, width)
            if screenshots:
                page.screenshot(path=screenshots / f"{screen}-{width}.png", animations="disabled")
        capture("access")
        page.get_by_role("button", name="Other sign-in options").click()
        page.get_by_role("button", name="Use a bearer token").click()
        page.get_by_label("Bearer token", exact=True).fill(token)
        page.get_by_role("button", name="Sign in", exact=True).click()
        expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
        version = page.request.get(url + "/v1/browser/state").json()["version"]
        if width <= 1100:
            page.get_by_role("button", name="Open navigation").click()
        assert version
        expect(page.get_by_role("button", name="New chat", exact=True)).to_be_visible()
        if width <= 1100:
            page.get_by_role("button", name="Close navigation").click()
        elif width == 1440:
            page.get_by_role("button", name="Collapse sidebar").click()
            expect(page.locator(".shell--nav-collapsed")).to_be_visible()
            page.get_by_role("button", name="Expand sidebar").click()
        capture("chat-empty")
        page.get_by_role("button", name="Browse models").click()
        model_catalog = page.get_by_role("dialog", name="Choose model")
        expect(model_catalog.get_by_role("button", name="example/vision:free", exact=False)).to_be_visible()
        expect(model_catalog.get_by_role("button", name="example/paid", exact=False)).to_have_count(0)
        assert model_catalog.evaluate("node => node.scrollWidth <= node.clientWidth")
        capture("chat-model-catalog")
        page.get_by_role("button", name="Close", exact=True).click()
        if width in (390, 1440):
            page.get_by_role("button", name="Attachments", exact=True).click()
            page.get_by_label("Attach file").set_input_files({
                "name": "numbers.csv", "mimeType": "text/csv", "buffer": b"item,value\ncount,17",
            })
            page.get_by_label("Message", exact=True).fill(f"Review these numbers {width}")
            page.get_by_role("button", name="Send message").click()
            expect(page.locator(".session-name")).to_have_text(f"Review these numbers {width}")
            expect(page.get_by_role("link", name="Download attachment")).to_be_visible()
            expect(page.get_by_text("count,17", exact=False).last).to_be_visible()
            page.get_by_label("Message", exact=True).fill("Create the fixture Word document")
            page.get_by_role("button", name="Send message").click()
            link = page.get_by_role("link", name="Download report.docx")
            expect(link).to_be_visible()
            page.reload()
            with page.expect_download() as saved:
                link.click()
            assert saved.value.suggested_filename == "report.docx"
            with ZipFile(saved.value.path()) as document:
                assert b"Fixture report contents." in document.read("word/document.xml")
            capture("generated-document")
            if width == 390:
                image = b"\x89PNG\r\n\x1a\n" + b"fixture" * 160000
                paperclip = page.get_by_role("button", name="Attachments", exact=True)
                paperclip.click()
                expect(page.get_by_text("Upload a document, ZIP archive, PNG or JPEG up to 50 MB.", exact=False)).to_be_visible()
                page.get_by_label("Attach file").set_input_files({
                    "name": "large-image.png", "mimeType": "image/png", "buffer": image,
                })
                resize = page.request.get(url + "/v1/conversations/attachment-capabilities").json()["image_resize"]
                guidance = ("Atlas prepares a smaller image for the model and keeps the original."
                            if resize else "Model analysis accepts images up to 1 MiB.")
                expect(page.get_by_text(guidance, exact=False)).to_be_visible()
                page.get_by_role("button", name="Save to chat").click()
                expect(page.get_by_text("large-image.png saved to this conversation.")).to_be_visible()
                paperclip.click()
                if not resize:
                    expect(page.get_by_text("Download only", exact=True)).to_be_visible()
                with page.expect_download() as saved:
                    page.get_by_role("link", name="large-image.png", exact=True).click()
                assert saved.value.path().read_bytes() == image
                capture("large-upload")
                page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
                bundle = BytesIO()
                with ZipFile(bundle, "w") as archive:
                    archive.writestr("appendix.md", "# Results\nBrowser artifact status")
                paperclip.click()
                page.get_by_label("Attach file").set_input_files({
                    "name": "browser-documents.zip", "mimeType": "application/zip", "buffer": bundle.getvalue(),
                })
                expect(page.get_by_text("The original is retained.", exact=False)).to_be_visible()
                page.get_by_label("Message", exact=True).fill("Index the browser archive")
                page.get_by_role("button", name="Send message").click()
                expect(page.get_by_text("Archive text indexed.", exact=False)).to_be_visible()
                paperclip.click()
                expect(page.get_by_text("supported text indexed", exact=True)).to_be_visible()
                capture("indexed-document")
                page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
        if width in (390, 1440):
            headers = {"Authorization": "Bearer " + token}
            title = f"Long-history summary {width}"
            created = page.request.post(url + "/v1/conversations", headers=headers, data={"name": title})
            assert created.ok
            thread = created.json()["id"]
            prompts = ["We decided to stage the blue release.", *(f"Summary fixture turn {i}" for i in range(16))]
            for prompt in prompts:
                response = page.request.post(url + "/v1/session", headers=headers,
                                             data={"conversation_id": thread, "prompt": prompt})
                assert response.ok
            page.evaluate("(id) => location.hash = 'chat?thread=' + id", thread)
            expect(page.locator(".session-name")).to_have_text(title)
            page.get_by_label("Message", exact=True).fill("Recall the old release decision")
            page.get_by_role("button", name="Send message").click()
            expect(page.get_by_text("The old decision was to stage the blue release.", exact=False)).to_be_visible()
            page.reload()
            expect(page.get_by_text("The old decision was to stage the blue release.", exact=False)).to_be_visible()
            page.get_by_role("button", name="Load earlier messages").click()
            expect(page.get_by_text("We decided to stage the blue release.", exact=True)).to_be_visible()
            capture("conversation-summary")
        page.evaluate("location.hash = 'chat'")
        expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
        formatted_prompt = ("Confirm the preview works.\n\n```python\ndef check():\n    return True\n```"
                            "\n\n| Check | Result |\n| --- | --- |\n| Atlas | Ready |"
                            "\n\n<script>throw new Error('unsafe markup')</script>")
        page.get_by_label("Message", exact=True).fill(formatted_prompt)
        page.get_by_role("button", name="Send message").click()
        expect(page.locator(".markdown strong")).to_have_text("Received")
        expect(page.get_by_role("button", name="Stop generation")).to_have_count(0)
        page.reload()
        expect(page.locator(".session-name")).to_have_text("Confirm the preview works.")
        expect(page.locator(".markdown .hljs-keyword").first).to_have_text("def")
        expect(page.get_by_role("button", name="Copy", exact=True)).to_be_visible()
        if width == 390:
            page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=url)
            page.get_by_role("button", name="Copy", exact=True).click()
            expect(page.get_by_role("button", name="Copied", exact=True)).to_be_visible()
            assert page.evaluate("navigator.clipboard.readText()") == "def check():\n    return True"
            expect(page.locator(".markdown table").get_by_role("cell", name="Ready")).to_be_visible()
            expect(page.locator(".markdown script")).to_have_count(0)
            response_actions = page.locator(".assistant-message .message-actions").last
            response_actions.get_by_role("button", name="Copy response").click()
            expect(response_actions.get_by_role("button", name="Copied")).to_be_visible()
            assert page.evaluate("navigator.clipboard.readText()") == "**Received** " + formatted_prompt
        capture("chat-active")
        if width == 390:
            page.get_by_label("Inference route").select_option(label="openrouter/free")
            expect(page.get_by_label("Inference route")).to_have_value('["openrouter","openrouter/free"]')
            page.get_by_label("Message", exact=True).fill("Stop this run")
            page.get_by_role("button", name="Send message").click()
            page.get_by_role("button", name="Stop generation").click()
            expect(page.get_by_text("Generation cancelled")).to_be_visible()
            page.get_by_label("Inference route").select_option(value="custom")
            page.get_by_label("Model identifier").fill("example/test:free")
            page.get_by_role("button", name="Use model").click()
            expect(page.get_by_label("Inference route")).to_have_value('["openrouter","example/test:free"]')
            page.get_by_role("button", name="Attachments", exact=True).click()
            page.get_by_label("Attach file", exact=True).set_input_files({
                "name":"stitch-notes.txt","mimeType":"text/plain","buffer":b"Attachment verification.",
            })
            page.get_by_role("textbox", name="Message", exact=True).fill("Review the attachment.")
            page.get_by_role("button", name="Send message").click()
            expect(page.get_by_role("link", name="Download attachment")).to_have_count(1)
            page.get_by_role("button", name="Attachments", exact=True).click()
            page.get_by_role("button", name="Use stitch-notes.txt").click()
            page.get_by_role("textbox", name="Message", exact=True).fill("Reuse the attachment.")
            page.get_by_role("button", name="Send message").click()
            expect(page.get_by_role("link", name="Download attachment")).to_have_count(2)
            links = page.get_by_role("link", name="Download attachment")
            assert links.nth(0).get_attribute("href") == links.nth(1).get_attribute("href")
            job = page.request.post(url + "/v1/jobs", headers={"Authorization":"Bearer "+token},
                                    data={"prompt":"Future queue activity", "run_at":int(time.time())+3600})
            assert job.ok
            page.get_by_role("button", name="Execution inspector").click()
            page.get_by_text("My job activity", exact=True).click()
            expect(page.get_by_text(job.json()["id"][:8], exact=False)).to_be_visible()
            page.get_by_role("button", name="Close", exact=True).click()
        page.get_by_role("button", name="Conversation settings").click()
        page.get_by_role("dialog").get_by_label("Conversation name").fill(f"Verification {width} updated")
        page.get_by_role("button", name="Save conversation").click()
        expect(page.locator(".session-name")).to_have_text(f"Verification {width} updated")
        page.get_by_role("button", name="Execution inspector").click()
        expect(page.get_by_role("heading", name="Execution inspector")).to_be_visible()
        capture("execution")
        page.get_by_role("button", name="Close", exact=True).click()
        if width <= 1100:
            page.get_by_role("button", name="Open navigation").click()
        history = page.get_by_role("region", name="Chat history")
        history.get_by_role("button",name="Search chats").click()
        if width >= 1200:
            history = page.get_by_role("region", name="Conversation browser")
        search = history.get_by_role("searchbox", name="Search chats")
        search.fill(f"Verification {width}")
        expect(history.get_by_role("link", name=f"Verification {width} updated")).to_be_visible()
        capture("conversation-history")
        if width == 1440:
            for number in range(51):
                created = page.request.post(url + "/v1/conversations", headers={"Authorization": "Bearer " + token},
                                            data={"name": f"Paging fixture {number:02}"})
                assert created.ok
            search.fill("Paging fixture")
            history.get_by_role("button", name="Next", exact=True).click()
            expect(history.get_by_role("link", name="Paging fixture 00")).to_be_visible()
            search.fill("Paging fixture 50")
            expect(history.get_by_role("link", name="Paging fixture 50")).to_be_visible()
        page.get_by_role("button", name="Account settings").click()
        if width in (390, 1440):
            fixture.personal_section(page, "Connected accounts")
            link = page.get_by_role("region", name="Discord account")
            link.get_by_label("Your Discord user ID").fill("123456789")
            link.get_by_role("button", name="Generate Discord link code").click()
            expect(link.get_by_label("Discord link code")).to_be_visible()
            expect(link.get_by_role("button", name="Cancel link code")).to_be_visible()
            page.reload()
            expect(link.get_by_role("button", name="Cancel link code")).to_be_visible()
            expect(link.get_by_label("Discord link code")).to_have_count(0)
            link.get_by_role("button", name="Cancel link code").click()
            page.get_by_role("dialog").get_by_role("button", name="Remove Discord access").click()
            expect(link.get_by_role("button", name="Generate Discord link code")).to_be_visible()
        fixture.personal_section(page, "Preferences")
        page.get_by_role("button", name="light", exact=True).click()
        expect(page.locator("html")).to_have_attribute("data-theme", "light")
        capture("account")
        page.get_by_role("button", name="dark", exact=True).click()
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
        if width <= 1100:
            page.get_by_role("button", name="Open navigation").click()
            expect(page.get_by_role("button", name="Settings", exact=True)).to_be_visible()
            expect(page.get_by_role("link", name="Approvals", exact=True)).to_have_count(0)
            capture("navigation")
        page.get_by_role("button", name="Administration", exact=True).click()
        page.get_by_role("link", name="Providers", exact=True).click()
        expect(page.get_by_role("heading", name="Providers")).to_be_visible()
        expect(page.get_by_role("button", name="Configure").first).to_be_visible()
        page.locator(".provider-row").filter(has_text="OpenRouter").get_by_role("button", name="Configure").click()
        model = page.get_by_role("combobox", name="Model", exact=True)
        expect(model).to_be_visible()
        capabilities = page.get_by_role("heading", name="Model capabilities").locator("..")
        expect(capabilities.get_by_text("Varies by model", exact=True)).to_have_count(4)
        expect(capabilities.get_by_text("1,024 tokens", exact=True)).to_be_visible()
        expect(page.get_by_role("status").filter(has_text="Discovered 2 available models.")).to_be_visible()
        model.select_option("example/vision:free")
        expect(capabilities.get_by_text("Listed", exact=True)).to_have_count(2)
        expect(capabilities.get_by_text("Unknown", exact=True)).to_have_count(1)
        expect(capabilities.get_by_text("32,768 tokens", exact=True)).to_be_visible()
        expect(capabilities.get_by_text("4,096 tokens", exact=True)).to_be_visible()
        expect(capabilities.get_by_text("Atlas output cap")).to_have_count(0)
        expect(model.get_by_role("option", name="example/paid", exact=True)).to_have_count(0)
        if width == 390:
            page.get_by_role("button", name="Enter model ID").click()
            expect(page.get_by_role("textbox", name="Model", exact=True)).to_have_value("example/vision:free")
            page.get_by_role("button", name="Choose from catalog").click()
            expect(model).to_have_value("example/vision:free")
        assert page.get_by_role("dialog").evaluate("node => node.scrollWidth <= node.clientWidth")
        capture("provider-capabilities")
        page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
        expect(page.get_by_text("No rate limit observed").first).to_be_visible()
        quota = page.get_by_role("region", name="OpenRouter free request quota")
        quota.get_by_role("button", name="Check OpenRouter quota").click()
        expect(quota.locator("dd")).to_have_text(["50", "12", "38"])
        if width == 390:
            with page.expect_response("**/v1/provider-setup/openrouter/free-quota") as refresh:
                quota.get_by_role("button", name="Refresh OpenRouter quota").click()
            assert refresh.value.ok
            capture("provider-quota")
        capture("providers")
        if width == 390:
            custom = page.locator(".provider-row").filter(has_text="custom-lab")
            custom.get_by_role("button", name="Configure").click()
            editor = page.get_by_role("dialog", name="Configure custom-lab")
            expect(editor.get_by_role("combobox", name="Model", exact=True)).to_have_value("sandbox")
            editor.get_by_label("Replace API key").fill("dedicated-fixture")
            editor.get_by_label("Enabled", exact=True).check()
            editor.get_by_role("button", name="Save provider").click()
            expect(editor).to_have_count(0)
            custom.get_by_role("button", name="Configure").click()
            editor.get_by_role("button", name="Test connection").click()
            expect(editor.get_by_text("Provider responded using sandbox")).to_be_visible()
            capture("custom-provider")
            editor.get_by_role("button", name="Close", exact=True).click()
            page.evaluate("location.hash = 'chat'")
            expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
            page.get_by_label("Inference route").select_option(label="sandbox")
            page.get_by_label("Message", exact=True).fill("Confirm selected route")
            page.get_by_role("button", name="Send message").click()
            expect(page.locator(".markdown")).to_contain_text("Custom route verified")
            page.evaluate("location.hash = 'providers'")
            custom.get_by_role("button", name="Configure").click()
            editor.get_by_role("button", name="Remove saved provider").click()
            page.get_by_role("dialog", name="Remove saved provider").get_by_role("button", name="Remove provider").click()
            expect(custom.get_by_text("Disabled", exact=True)).to_be_visible()
            local = page.locator(".provider-row").filter(has_text="Ollama")
            local.get_by_role("button", name="Configure").click()
            editor = page.get_by_role("dialog", name="Configure Ollama")
            expect(editor.get_by_label("Replace API key")).to_have_count(0)
            expect(editor.get_by_text("Discovered 1 available models.")).to_be_visible()
            editor.get_by_role("button", name="Test connection").click()
            expect(editor.get_by_text("Provider responded using local-fixture:latest")).to_be_visible()
            capture("ollama-provider")
            editor.get_by_role("button", name="Close", exact=True).click()
            page.evaluate("location.hash = 'chat'")
            expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
            page.get_by_label("Inference route").select_option(label="local-fixture:latest")
            page.get_by_label("Message", exact=True).fill("Confirm native route")
            page.get_by_role("button", name="Send message").click()
            expect(page.locator(".markdown")).to_contain_text("Ollama fixture reply")
            page.evaluate("location.hash = 'providers'")
            local.get_by_role("button", name="Configure").click()
            editor.get_by_label("Enabled", exact=True).uncheck()
            editor.get_by_role("button", name="Save provider").click()
            expect(local.get_by_text("Disabled", exact=True)).to_be_visible()
            for name, model in (("Gemini", "gemini-2.5-flash-lite"), ("Groq", "llama-3.1-8b-instant")):
                provider = page.locator(".provider-row").filter(has_text=name)
                provider.get_by_role("button", name="Configure").click()
                editor = page.get_by_role("dialog", name=f"Configure {name}")
                expect(editor.get_by_role("combobox", name="Model", exact=True)).to_have_value(model)
                details = editor.get_by_role("region", name="Model capabilities")
                published = ["1,048,576 tokens", "65,536 tokens"] if name == "Gemini" else ["131,072 tokens"] * 2
                expect(details.locator("dd")).to_have_text([
                    *published, "Supported" if name == "Gemini" else "Unsupported", "Supported", "Supported",
                ])
                editor.get_by_label("Replace API key").fill(f"{name.lower()}-fixture-key")
                editor.get_by_label("Enabled", exact=True).check()
                editor.get_by_role("button", name="Save provider").click()
                expect(editor).to_have_count(0)
                provider.get_by_role("button", name="Configure").click()
                expect(editor.get_by_text("Discovered 1 available models.")).to_be_visible()
                expect(editor.get_by_role("region", name="Model capabilities").get_by_text("1,024 tokens")).to_be_visible()
                editor.get_by_role("button", name="Test connection").click()
                expect(editor.get_by_text(f"Provider responded using {model}")).to_be_visible()
                capture(f"{name.lower()}-provider")
                editor.get_by_role("button", name="Close", exact=True).click()
                if not page.get_by_role("button", name=f"Tune {name}").is_visible():
                    page.get_by_text("Routing and sampling", exact=True).click()
                page.get_by_role("button", name=f"Tune {name}").click()
                tuning = page.get_by_role("dialog", name=f"Tune {name}")
                tuning.get_by_label("Temperature").fill("0.6")
                tuning.get_by_label("Top-p").fill("0.85")
                tuning.get_by_role("button", name="Save sampling").click()
                expect(tuning).to_have_count(0)
                page.reload()
                if not page.get_by_role("button", name=f"Tune {name}").is_visible():
                    page.get_by_text("Routing and sampling", exact=True).click()
                page.get_by_role("button", name=f"Tune {name}").click()
                expect(tuning.get_by_label("Temperature")).to_have_value("0.6")
                expect(tuning.get_by_label("Top-p")).to_have_value("0.85")
                tuning.get_by_role("button", name="Close", exact=True).click()
                page.evaluate("location.hash = 'chat'")
                expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
                page.get_by_label("Inference route").select_option(label=model)
                page.get_by_label("Message", exact=True).fill(f"Confirm {name} route")
                page.get_by_role("button", name="Send message").click()
                expect(page.locator(".markdown")).to_contain_text(f"{name} fixture reply")
                if name == "Groq":
                    from base64 import b64decode
                    page.get_by_role("button", name="Attachments", exact=True).click()
                    page.get_by_label("Attach file", exact=True).set_input_files({
                        "name": "image.png", "mimeType": "image/png",
                        "buffer": b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl6jS8AAAAASUVORK5CYII="),
                    })
                    expect(page.get_by_role("status").filter(has_text="The selected model cannot accept images.")).to_be_visible()
                    page.get_by_label("Message", exact=True).fill("Describe the image")
                    page.get_by_role("button", name="Send message").click()
                    expect(page.get_by_role("alert").filter(has_text="Choose another model or remove the image")).to_be_visible()
                    expect(page.get_by_label("Message", exact=True)).to_have_value("Describe the image")
                    capture("chat-image-routing")
                    page.get_by_label("Inference route").select_option(label="Auto")
                    page.get_by_role("button", name="Send message").click()
                    expect(page.locator(".markdown").last).to_contain_text("Image route verified")
                page.evaluate("location.hash = 'providers'")
                provider.get_by_role("button", name="Configure").click()
                editor.get_by_role("button", name="Remove saved provider").click()
                page.get_by_role("dialog", name="Remove saved provider").get_by_role("button", name="Remove provider").click()
                expect(provider.get_by_text("Disabled", exact=True)).to_be_visible()
            horde = page.locator(".provider-row").filter(has_text="AI Horde")
            horde.get_by_role("button", name="Configure").click()
            editor = page.get_by_role("dialog", name="Configure AI Horde")
            expect(editor.get_by_text("Discovered 2 available models.")).to_be_visible()
            horde_model = editor.get_by_role("combobox", name="Model", exact=True)
            expect(horde_model).to_have_value("")
            expect(horde_model.get_by_role("option", name="koboldcpp/Offline-Chat", exact=True)).to_have_count(0)
            horde_model.select_option("koboldcpp/Another-Available-Chat")
            expect(editor.get_by_text("2 workers · Queue: 4 jobs · Queue ETA: 1m 35s", exact=True)).to_be_visible()
            with page.expect_response("**/v1/provider-setup/aihorde/models?include_capabilities=true"):
                editor.get_by_role("button", name="Refresh models").click()
            expect(horde_model).to_have_value("koboldcpp/Another-Available-Chat")
            horde_model.select_option("koboldcpp/Fixture-Chat")
            editor.get_by_label("AI Horde API key").fill("horde-fixture-key")
            editor.get_by_label("Enabled", exact=True).check()
            editor.get_by_role("button", name="Save provider").click()
            expect(editor).to_have_count(0)
            horde.get_by_role("button", name="Configure").click()
            expect(horde_model).to_have_value("koboldcpp/Fixture-Chat")
            horde_model.select_option("koboldcpp/Another-Available-Chat")
            expect(editor.get_by_label("Replace API key")).to_have_value("")
            editor.get_by_role("button", name="Save provider").click()
            expect(editor).to_have_count(0)
            expect(horde.locator("span", has_text="koboldcpp/Another-Available-Chat")).to_be_visible()
            horde.get_by_role("button", name="Configure").click()
            editor.get_by_role("button", name="Test connection").click()
            expect(editor.get_by_text("Provider responded using koboldcpp/Another-Available-Chat")).to_be_visible()
            capture("ai-horde-provider")
            editor.get_by_role("button", name="Close", exact=True).click()
            page.evaluate("location.hash = 'chat'")
            expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
            page.get_by_role("button", name="Browse models").click()
            browser_catalog = page.get_by_role("dialog", name="Choose model")
            browser_catalog.get_by_label("Search models").fill("AI Horde")
            expect(browser_catalog.get_by_role("button", name="koboldcpp/Another-Available-Chat", exact=False)).to_contain_text(
                "2 workers · Queue: 4 jobs · Queue ETA: 1m 35s")
            expect(browser_catalog.get_by_role("button", name="koboldcpp/Offline-Chat", exact=False)).to_have_count(0)
            page.get_by_role("button", name="Close", exact=True).click()
            page.get_by_label("Inference route").select_option(label="koboldcpp/Another-Available-Chat")
            page.get_by_label("Message", exact=True).fill("Confirm queued chat")
            page.get_by_role("button", name="Send message").click()
            expect(page.locator(".markdown")).to_contain_text("AI Horde queued reply")
            page.get_by_label("Message", exact=True).fill("Horde worker unavailable")
            page.get_by_role("button", name="Send message").click()
            expect(page.locator(".interrupted-response [role=status]").first).to_contain_text("AI Horde has no eligible worker")
            page.evaluate("location.hash = 'providers'")
            horde.get_by_role("button", name="Configure").click()
            editor.get_by_role("button", name="Remove saved provider").click()
            page.get_by_role("dialog", name="Remove saved provider").get_by_role("button", name="Remove provider").click()
            expect(horde.get_by_text("Disabled", exact=True)).to_be_visible()
        page.evaluate("location.hash = 'projects'")
        page.get_by_role("button", name="New project").click()
        page.get_by_label("Project name").fill(f"Project {width}")
        page.get_by_role("button", name="Create project").click()
        expect(page.get_by_role("heading", name=f"Project {width}")).to_be_visible()
        capture("projects")
        page.get_by_role("link", name="Project files").click()
        expect(page.get_by_role("combobox", name="Workspace scope")).to_have_value(re.compile(r".+"))
        expect(page.get_by_role("combobox",name="Workspace scope").locator("option:checked")).to_have_text(f"Project {width}")
        page.go_back()
        page.locator(".project-workspace").get_by_role("button",name=f"Project {width}", exact=True).click()
        page.locator(".project-workspace").get_by_role("button", name="New chat").click()
        expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
        page.evaluate("location.hash = 'files'")
        page.get_by_role("button", name="New file").click()
        page.get_by_label("Filename").fill(f"test-{width}.txt")
        page.get_by_label("File contents").fill("Verified Atlas workspace file.")
        page.get_by_role("button", name="Save file").click()
        expect(page.locator(".file-content")).to_have_text("Verified Atlas workspace file.")
        capture("files")
        page.evaluate("location.hash = 'memory'")
        page.get_by_role("button", name="Add memory").click()
        page.get_by_label("Memory text").fill(f"Memory at {width} pixels")
        page.get_by_role("button", name="Save memory").click()
        expect(page.get_by_text(f"Memory at {width} pixels", exact=True)).to_be_visible()
        capture("memory")
        if width == 390:
            page.get_by_role("button", name="Memory settings", exact=True).click()
            page.get_by_label("Capture durable statements automatically").check()
            page.get_by_label("Maximum recalled memories").fill("3")
            page.get_by_role("button", name="Save memory settings").click()
            expect(page.get_by_role("dialog")).to_have_count(0)
            page.reload()
            page.get_by_role("button", name="Memory settings", exact=True).click()
            expect(page.get_by_label("Capture durable statements automatically")).to_be_checked()
            expect(page.get_by_label("Maximum recalled memories")).to_have_value("3")
            page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
            page.evaluate("location.hash = 'chat'")
            expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
            page.get_by_label("Message", exact=True).fill("My preferred editor is Helix.")
            page.get_by_role("button", name="Send message").click()
            expect(page.get_by_role("button", name="Copy response")).to_be_visible()
            page.evaluate("location.hash = 'memory'")
            note = page.locator(".note-row").filter(has_text="My preferred editor is Helix.")
            expect(note.get_by_text("user · automatic")).to_be_visible()
            note.get_by_role("button", name="Edit").click()
            page.get_by_role("button", name="Pause recall").click()
            expect(note.get_by_text("Paused", exact=False)).to_be_visible()
            capture("automatic-memory")
        page.evaluate("location.hash = 'automations'")
        page.locator(".management").get_by_role("button", name="New schedule").click()
        page.get_by_label("Task", exact=True).fill("Check a scheduled task.")
        page.get_by_label("Interval in seconds").fill("90")
        page.get_by_label("First run (optional)").fill("2090-01-01T12:00")
        page.get_by_role("button", name="Save schedule").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(page.get_by_text("Every 90 seconds").first).to_be_visible()
        capture("automations")
        if width in (390, 1440):
            page.evaluate("location.hash = 'agent-documents'")
            expect(page.get_by_role("heading", name="Agent Documents")).to_be_visible()
            page.get_by_role("button", name="Open AGENTS.md").click()
            expect(page.get_by_role("dialog").get_by_role("button", name="Delete file")).to_have_count(0)
            expect(page.get_by_label("Markdown content")).to_have_value(re.compile(r"^# AGENTS.md"))
            page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
            page.get_by_role("button", name="Add Markdown file").click()
            page.get_by_label("Markdown filename").fill(f"guide-{width}.md")
            page.get_by_label("Load Markdown file").set_input_files({
                "name": f"guide-{width}.md", "mimeType": "text/markdown", "buffer": b"# First draft",
            })
            expect(page.get_by_label("Markdown content")).to_have_value("# First draft")
            page.get_by_role("button", name="Save document").click()
            item = page.get_by_role("button", name=f"Open guide-{width}.md")
            item.click()
            page.get_by_label("Markdown content").fill("# Revised guide")
            page.get_by_label("Include in agent context").check()
            page.get_by_role("button", name="Save document").click()
            item.click()
            expect(page.get_by_label("Markdown content")).to_have_value("# Revised guide")
            expect(page.get_by_label("Include in agent context")).to_be_checked()
            page.get_by_role("button", name="Delete file").click()
            page.get_by_role("button", name="Delete document").click()
            expect(item).to_have_count(0)
            capture("agent-documents")
        for route, title, evidence in (
            ("agents", "Assistant Settings", "Effective settings"),
            ("tools", "Approvals", "No pending approvals."),
            ("integrations", "Integrations", "Discord, GitHub and SearXNG"),
            ("infrastructure", "System", "Diagnostics"),
        ):
            page.evaluate("(route) => location.hash = route", route)
            expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
            expect(page.get_by_text(evidence, exact=True).first).to_be_visible()
            if route == "integrations":
                page.get_by_role("link", name=evidence).click()
                expect(page.get_by_role("heading", name="Discord")).to_be_visible()
            if route == "agents":
                if width in (390, 1440):
                    page.get_by_label("Assistant name").fill(f"Compass {width}")
                    page.get_by_role("textbox", name="Assistant purpose", exact=True).fill("Help review draft documents.")
                page.get_by_label("Reply style").select_option("concise")
                directive = f"Use examples for viewport {width}."
                page.get_by_text("Advanced instructions",exact=True).click()
                page.get_by_text("Effective settings",exact=True).click()
                page.get_by_label("System directives").fill(directive)
                page.get_by_role("button", name="Save preferences").click()
                expect(page.locator("aside .agent-values")).to_contain_text(directive)
                page.reload()
                page.get_by_text("Advanced instructions",exact=True).click()
                page.get_by_text("Effective settings",exact=True).click()
                expect(page.get_by_label("System directives")).to_have_value(directive)
                expect(page.locator("aside .agent-values")).to_contain_text("Personal")
                if width in (390, 1440):
                    expect(page.get_by_label("Assistant name")).to_have_value(f"Compass {width}")
                    expect(page.locator("aside .agent-values")).to_contain_text("Help review draft documents.")
                    for name, content in (("IDENTITY.md", f"- **Name:** Compass {width}"), ("SOUL.md", directive)):
                        with page.expect_download() as saved:
                            page.get_by_role("link", name=f"Download {name}", exact=True).click()
                        assert saved.value.suggested_filename == name
                        assert content in saved.value.path().read_text()
                    page.evaluate("location.hash = 'chat'")
                    message = page.get_by_label("Message", exact=True)
                    expect(message).to_have_attribute("placeholder", f"Message Compass {width}…")
                    expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
                    message.fill("Who are you?")
                    page.get_by_role("button", name="Send message").click()
                    intro = page.get_by_text(f"I’m Compass {width}, your Atlas assistant.", exact=True)
                    expect(intro).to_be_visible()
                    page.reload()
                    expect(intro).to_be_visible()
                    capture("assistant-identity")
                    page.evaluate("location.hash = 'agents'")
                    expect(page.get_by_label("Assistant name")).to_have_value(f"Compass {width}")
                page.get_by_role("button", name="Tools & limits", exact=True).click()
                expect(page.get_by_role("button", name="Tools & limits", exact=True)).to_have_attribute("aria-pressed", "true")
                page.get_by_label("Tool calls", exact=True).fill("0")
                page.get_by_role("button", name="Save limits").click()
                expect(page.get_by_text("Chat 0 (Personal)", exact=False)).to_be_visible()
                page.reload()
                page.get_by_role("button", name="Tools & limits", exact=True).click()
                expect(page.get_by_label("Tool calls", exact=True)).to_have_value("0")
                page.get_by_label("Tool calls", exact=True).fill("")
                page.get_by_role("button", name="Save limits").click()
                expect(page.get_by_text("Chat 10 (Controller)", exact=False)).to_be_visible()
                restriction = page.get_by_role("checkbox", name="Restrict Current time")
                restriction.check()
                expect(page.get_by_text("Blocked by personal", exact=True)).to_be_visible()
                page.reload()
                page.get_by_role("button", name="Tools & limits", exact=True).click()
                expect(restriction).to_be_checked()
                restriction.uncheck()
                expect(restriction).to_be_enabled()
                expect(restriction).not_to_be_checked()
                capture("assistant-tools")
                page.get_by_role("button", name="Behavior", exact=True).click()
            if route == "integrations" and width in (390, 1440):
                for name, success in (("GitHub", "GitHub public metadata lookup succeeded."),
                                      ("SearXNG", "SearXNG search succeeded.")):
                    connector = page.get_by_role("region", name=name)
                    connector.get_by_role("button", name=f"Test {name} connection").click()
                    expect(connector.get_by_text(success)).to_be_visible()
                    connector.get_by_role("button", name=f"Disable {name}").click()
                    expect(connector.get_by_role("button", name=f"Enable {name}")).to_be_visible()
                    page.reload()
                    expect(connector.get_by_role("button", name=f"Test {name} connection")).to_be_disabled()
                    connector.get_by_role("button", name=f"Enable {name}").click()
                    expect(connector.get_by_role("button", name=f"Test {name} connection")).to_be_enabled()
            if route == "integrations" and width == 390:
                connection = page.get_by_role("region", name="Discord")
                connection.get_by_role("button", name="Configure Discord").click()
                dialog = page.get_by_role("dialog", name="Configure Discord")
                dialog.get_by_label("Discord bot token").fill("discord-fixture-token")
                dialog.get_by_label("Message mode").select_option("mentions")
                dialog.get_by_label("Enable Discord").check()
                dialog.get_by_role("button", name="Save Discord settings").click()
                expect(dialog).to_have_count(0)
                page.reload()
                expect(connection.get_by_text("Connected", exact=True)).to_be_visible()
                expect(connection.get_by_text("Direct messages and linked-channel mentions", exact=True)).to_be_visible()
                capture("discord-connected")
                connection.get_by_role("button", name="Reconnect Discord").click()
                expect(connection.get_by_role("button", name="Reconnect Discord")).to_be_enabled()
                connection.get_by_role("button", name="Configure Discord").click()
                expect(dialog.get_by_label("Discord bot token")).to_have_value("")
                expect(dialog.get_by_label("Message mode")).to_have_value("mentions")
                dialog.get_by_label("Enable Discord").uncheck()
                dialog.get_by_role("button", name="Save Discord settings").click()
                expect(connection.get_by_text("Disabled", exact=True)).to_be_visible()
                connection.get_by_role("button", name="Restore deployment settings").click()
                page.get_by_role("dialog").get_by_role("button", name="Restore settings").click()
                expect(connection.get_by_text("No bot token configured.")).to_be_visible()
            if route == "infrastructure":
                page.locator("summary").filter(has_text="Request activity").click()
                page.locator("summary").filter(has_text="Runtime records").click()
                activity = page.get_by_role("heading", name="Request activity").locator("xpath=../..")
                overview = page.request.get(url + "/v1/admin/overview").json()
                expect(activity.locator("dd").first).to_have_text(str(sum(day["requests"] for day in overview["activity"])))
                activity.get_by_text("Daily counts", exact=True).click()
                days = activity.locator("tbody tr")
                expect(days).to_have_count(7)
                for index, day in enumerate(overview["activity"]):
                    expect(days.nth(index).locator("td")).to_have_text([str(day["requests"]), str(day["successful"])])
                records = page.get_by_role("heading", name="Runtime records").locator("xpath=../..")
                expect(records.get_by_text("openrouter/free", exact=True).first).to_be_visible()
                records.get_by_role("button", name="Jobs", exact=True).click()
                if width==360:
                    expect(records.get_by_text("No jobs on this page.", exact=True)).to_be_visible()
                else:
                    expect(records.get_by_text("queued", exact=True).first).to_be_visible()
                records.get_by_role("button", name="Audit trail", exact=True).click()
                expect(records.get_by_text("workspace_write", exact=True).first).to_be_visible()
                records.get_by_role("button", name="Requests", exact=True).click()
                expect(records.get_by_text("openrouter/free", exact=True).first).to_be_visible()
            capture(route)
        page.evaluate("location.hash = 'team'")
        page.get_by_role("button", name="Invite teammate").click()
        page.get_by_label("Name", exact=True).fill(f"Member {width}")
        page.get_by_role("button", name="Create invitation").click()
        expect(page.get_by_label("Invitation link")).to_be_visible()
        if width == 390:
            link = page.get_by_label("Invitation link").input_value()
            guest = browser.new_page(viewport={"width": width, "height": 900})
            guest.goto(link)
            expect(guest.get_by_role("heading", name="Accept invitation")).to_be_visible()
            guest.get_by_label("Username").fill("stitch-guest")
            guest.get_by_label("Password", exact=True).fill("long disposable passphrase")
            guest.get_by_role("button", name="Continue").click()
            guest.get_by_role("button",name="Open navigation").click()
            expect(guest.get_by_role("heading", name="What can I help with?")).to_be_visible()
            expect(guest.get_by_role("button", name="Account settings")).to_be_visible()
        page.get_by_role("button", name="Close", exact=True).click()
        expect(page.get_by_text(f"Member {width}", exact=True)).to_be_visible()
        if width == 390:
            linked = page.request.post(url + "/v1/users", headers={"Authorization": "Bearer " + token},
                                       data={"name": "Discord member", "discord_id": "123456789", "confirm": True})
            assert linked.ok
            page.reload()
            page.get_by_role("button", name="Revoke Discord access for Discord member").click()
            page.get_by_role("dialog").get_by_role("button", name="Revoke Discord access").click()
            expect(page.get_by_role("button", name="Revoke Discord access for Discord member")).to_have_count(0)
        capture("team")
        if width == 390:
            page.get_by_text("Member 390", exact=True).locator("..").locator("summary").click()
            member_id = page.get_by_text("Member 390", exact=True).locator("..").locator("code").inner_text()
            assert not guest.request.get(url + "/v1/projects").json()
            page.evaluate("location.hash = 'projects'")
            page.get_by_role("button", name="Project 390", exact=True).click()
            page.get_by_role("button", name="Manage access").click()
            access = page.get_by_role("dialog")
            access.get_by_label("Member ID").fill(member_id)
            access.get_by_role("button", name="Add member").click()
            expect(access.get_by_text("Member 390", exact=True)).to_be_visible()
            assert [item["name"] for item in guest.request.get(url + "/v1/projects").json()] == ["Project 390"]
            project_id = guest.request.get(url + "/v1/projects").json()[0]["id"]
            shared = page.request.post(url + "/v1/conversations", headers={"Authorization": "Bearer " + token},
                                       data={"name": "Member route check", "project_id": project_id})
            assert shared.ok
            guest.goto(url + "/dashboard/#chat?project=" + project_id + "&thread=" + shared.json()["id"])
            expect(guest.locator(".session-name")).to_have_text("Member route check")
            route_picker = guest.get_by_label("Inference route")
            guest.get_by_role("button", name="Browse models").click()
            catalog = guest.get_by_role("dialog", name="Choose model")
            expect(catalog.get_by_role("button", name="OpenRouter · example/vision:free")).to_be_visible()
            catalog.get_by_label("Search models").fill("vision")
            expect(catalog.get_by_role("button", name="openrouter/free", exact=False)).to_have_count(0)
            catalog.get_by_role("button", name="example/vision:free", exact=False).click()
            expect(catalog).to_have_count(0)
            expect(route_picker).to_have_value('["openrouter","example/vision:free"]')
            guest.get_by_label("Message", exact=True).fill("Use my selected provider")
            with guest.expect_request(lambda request: request.method == "POST" and request.url.endswith("/v1/runs")) as run:
                guest.get_by_role("button", name="Send message").click()
            assert run.value.post_data_json["route"] == {"provider": "openrouter", "model": "example/vision:free"}
            expect(guest.locator(".markdown")).to_contain_text("Use my selected provider")
            guest.goto(url + "/dashboard/#agents")
            guest.get_by_label("Settings scope").select_option(label="Project · Project 390")
            expect(guest.get_by_text("You have read-only access to these preferences.")).to_be_visible()
            expect(guest.get_by_role("button", name="Save preferences")).to_have_count(0)
            guest.get_by_role("button", name="Tools & limits", exact=True).click()
            expect(guest.get_by_role("checkbox", name="Restrict Current time")).to_be_disabled()
            access.get_by_role("button", name="Remove", exact=True).click()
            with page.expect_response(lambda response: response.request.method == "PUT"
                                      and response.url.endswith("/members/" + member_id)) as removed:
                access.get_by_role("button", name="Remove access", exact=True).click()
            assert removed.value.ok
            expect(access.get_by_text("Member 390", exact=True)).to_have_count(0)
            assert not guest.request.get(url + "/v1/projects").json()
            access.get_by_role("button", name="Close", exact=True).click()
            guest.close()
            page.evaluate("location.hash = 'team'")
            page.get_by_label("Team options").click()
            page.get_by_role("button", name="Add bearer member").click()
            page.get_by_label("Name", exact=True).fill("Bearer verification member")
            page.get_by_role("button", name="Create bearer member").click()
            bearer = page.get_by_label("Generated bearer token").input_value()
            identity = page.request.get(url + "/v1/me", headers={"Authorization": "Bearer " + bearer})
            assert identity.ok and identity.json()["role"] == "member"
            page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
        if width in (390, 1440):
            title = f"Browser Scout {width}"
            page.evaluate("location.hash = 'manage-agents'")
            expect(page.get_by_role("heading", name="Manage Agents")).to_be_visible()
            page.get_by_role("button", name="New agent").click()
            form = page.get_by_role("dialog")
            form.get_by_label("Agent name").fill(title)
            form.get_by_label("Purpose").fill("Review release changes")
            form.get_by_text("Tools and limits", exact=True).click()
            form.get_by_label("Search the web through SearXNG").check()
            form.get_by_role("button", name="Create agent").click()
            expect(form).to_have_count(0)
            page.get_by_label("Manage agent", exact=True).select_option(label=title)
            page.get_by_role("button", name="Visibility and publishing").click()
            form.get_by_label("Visibility").select_option("public")
            form.get_by_label("Published", exact=True).check()
            form.get_by_role("button", name="Save publication").click()
            expect(form).to_have_count(0)
            expect(page.get_by_text("Published · public")).to_be_visible()
            capture("manage-agents")
            page.evaluate("location.hash = 'agent-directory'")
            expect(page.get_by_role("heading", name="Agent Directory")).to_be_visible()
            profile = page.locator("article").filter(has_text=title)
            expect(profile.get_by_text("Review release changes")).to_be_visible()
            capture("agent-directory")
            profile.get_by_role("button", name="Start chat").click()
            expect(page.locator(".session-name")).to_have_text("Chat with " + title)
            page.get_by_label("Message", exact=True).fill("Who are you?")
            page.get_by_role("button", name="Send message").click()
            expect(page.locator(".assistant-message .markdown")).to_contain_text(title)
            page.get_by_label("Message", exact=True).fill("Search the web for the fixture sundial exhibit")
            page.get_by_role("button", name="Send message").click()
            expect(page.locator(".assistant-message .markdown").last).to_contain_text("Museum sundial exhibit")
            capture("managed-agent-chat")
            if width == 390:
                member = browser.new_page(viewport={"width": width, "height": 900})
                member.goto(url + "/dashboard/#agent-directory")
                member.get_by_role("button", name="Other sign-in options").click()
                member.get_by_role("button", name="Use a bearer token").click()
                member.get_by_label("Bearer token", exact=True).fill(bearer)
                member.get_by_role("button", name="Sign in", exact=True).click()
                member.goto(url + "/dashboard/#agent-directory")
                expect(member.get_by_role("heading", name="Agent Directory")).to_be_visible()
                expect(member.locator("article").filter(has_text=title)).to_be_visible()
                denied = member.request.get(url + "/v1/agents/manage")
                assert denied.status == 403
                member.close()
                page.evaluate("location.hash = 'manage-agents'")
                page.get_by_label("Manage agent", exact=True).select_option(label=title)
                page.get_by_text("Lifecycle and defaults", exact=True).click()
                page.get_by_role("button", name="Set as default").click()
                expect(page.get_by_role("button", name="Set as default")).to_have_count(0)
                page.evaluate("location.hash = 'chat'")
                page.get_by_label("Message", exact=True).fill("Who are you?")
                page.get_by_role("button", name="Send message").click()
                expect(page.locator(".assistant-message .markdown")).to_contain_text(title)
                page.evaluate("location.hash = 'manage-agents'")
                page.get_by_role("button", name="Restore as default").click()
                expect(page.get_by_text("Platform default", exact=True)).to_be_visible()
            page.evaluate("location.hash = 'cognition'")
            expect(page.get_by_role("heading", name="Cognition")).to_be_visible()
            selector = page.get_by_label("Cognitive agent", exact=True)
            selector.select_option(label=title)
            page.get_by_role("button", name="Authorize goal").click()
            dialog = page.get_by_role("dialog")
            dialog.get_by_label("Authorized objective").fill("Review fixture release")
            dialog.get_by_label("Completion criterion").fill("The owner confirms readiness.")
            dialog.get_by_role("button", name="Authorize", exact=True).click()
            expect(dialog).to_have_count(0)
            page.get_by_role("button", name="Enable cognition").click()
            expect(page.get_by_text("Waiting for a fixture release update.", exact=True).first).to_be_visible()
            expect(page.get_by_text("96 input and 15 output", exact=False)).to_be_visible()
            expect(page.get_by_role("heading", name="Cognitive route reliability")).to_be_visible()
            expect(page.get_by_text("1 responses · 1 valid decisions · 0 actions", exact=False)).to_be_visible()
            page.get_by_role("button", name="Edit learned profile").click()
            dialog.get_by_label("Interests").fill("Release verification")
            dialog.get_by_role("button", name="Save learned profile").click()
            expect(page.get_by_text("Interests · Release verification")).to_be_visible()
            page.get_by_role("main").get_by_role("button", name="Settings", exact=True).click()
            dialog.get_by_label("Allow workspace proposals for review").check()
            dialog.get_by_text("Lightweight inference limits", exact=True).click()
            dialog.get_by_label("Lightweight output tokens").fill("768")
            dialog.get_by_label("Lightweight thinking").select_option("on")
            dialog.get_by_label("Lightweight reasoning tokens").fill("256")
            dialog.get_by_label("Lightweight attempt timeout in seconds").fill("12")
            dialog.get_by_label("Lightweight overall deadline in seconds").fill("90")
            dialog.get_by_role("button", name="Save cognitive settings").click()
            expect(dialog).to_have_count(0)
            page.get_by_role("main").get_by_role("button", name="Settings", exact=True).click()
            dialog.get_by_text("Lightweight inference limits", exact=True).click()
            expect(dialog.get_by_label("Lightweight reasoning tokens")).to_have_value("256")
            expect(dialog.get_by_label("Lightweight overall deadline in seconds")).to_have_value("90")
            capture("cognitive-tier-settings")
            dialog.get_by_role("button", name="Close", exact=True).click()
            page.get_by_role("button", name="Authorize goal").click()
            dialog.get_by_label("Authorized objective").fill("Draft fixture release notes")
            dialog.get_by_label("Completion criterion").fill("Owner approves the prepared notes.")
            dialog.get_by_label("Workspace filename (optional)").fill("fixture-release.md")
            dialog.get_by_role("button", name="Authorize", exact=True).click()
            expect(page.get_by_text("No approved documents.", exact=True)).to_be_visible()
            page.get_by_role("button", name="Review fixture-release.md").click(timeout=12000)
            expect(page.get_by_text("2 responses · 2 valid decisions · 1 actions", exact=False)).to_be_visible()
            expect(dialog.get_by_text("New document", exact=True)).to_be_visible()
            expect(dialog.get_by_text("Ready for review.", exact=False)).to_be_visible()
            capture("cognitive-write-review")
            dialog.get_by_role("button", name="Approve proposal").click()
            dialog.get_by_role("button", name="Confirm approval").click()
            expect(page.get_by_text("Workspace change applied.", exact=True)).to_be_visible()
            page.get_by_role("button", name="Open fixture-release.md").click()
            with page.expect_download() as saved:
                dialog.get_by_role("link", name="Download", exact=True).click()
            assert saved.value.path().read_bytes() == b"# Fixture release notes\nReady for review.\n"
            dialog.get_by_role("button", name="Close", exact=True).click()
            capture("cognition")
            page.get_by_role("button", name="Emergency stop", exact=True).click()
            dialog.get_by_role("button", name="Stop autonomous activity").click()
            expect(page.get_by_text("Disabled", exact=True)).to_be_visible()
            if width == 390:
                experimental = page.request.post(url + "/v1/agents/manage", headers={"Authorization": "Bearer " + token},
                    data={"name": "Experimental sundial researcher", "experimental": True, "confirm": True})
                assert experimental.ok
                page.reload()
                selector.select_option(label="Experimental sundial researcher")
                page.get_by_role("main").get_by_role("button", name="Settings", exact=True).click()
                dialog.get_by_label("Generate primary goals from approved topics").check()
                dialog.get_by_label("Read and write private journal and research notes").check()
                dialog.get_by_label("Search approved public topics through SearXNG").check()
                dialog.get_by_label("Carry evidence-linked lessons into future decisions").check()
                dialog.get_by_label("Approved research topics (one per line)").fill("History of sundials")
                dialog.get_by_role("button", name="Save cognitive settings").click()
                expect(dialog).to_have_count(0)
                page.get_by_role("button", name="Enable cognition").click()
                expect(page.get_by_role("heading", name="Research the history of sundials")).to_be_visible(timeout=12000)
                expect(page.get_by_text("Museum sundial exhibit", exact=True)).to_be_visible(timeout=12000)
                capture("cognition-independent")
        if width == max(WIDTHS):
            page.evaluate("location.hash = 'chat'")
            page.get_by_label("Message", exact=True).fill("Trigger fixture rate limit")
            page.get_by_role("button", name="Send message").click()
            expect(page.get_by_text("Provider rate limit reached", exact=True)).to_be_visible()
            page.evaluate("location.hash = 'providers'")
            rate_limits = page.get_by_role("region", name="Provider rate limits")
            expect(rate_limits.get_by_text("Rate limited on openrouter/free", exact=False)).to_be_visible()
            page.set_viewport_size({"width": 390, "height": 900})
            rate_limits.get_by_role("button", name="Refresh rate limits").click()
            expect(rate_limits.get_by_text("Provider retry wait", exact=False)).to_be_visible()
            expect(rate_limits.get_by_text("Atlas cooldown", exact=False)).to_be_visible()
            if screenshots:
                page.screenshot(path=screenshots / "provider-rate-limits-390.png")
        if page.get_by_role("button",name="Open navigation").is_visible():
            page.get_by_role("button",name="Open navigation").click()
        page.get_by_role("button", name="Account settings").click()
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert not errors, errors
        assert not network_errors, network_errors
        page.close()
        print(f"{width}px · access, chat, history, theme, providers, projects, files, logout", flush=True)


def check_initial_setup():
    source = """
from pathlib import Path
import sys
from pydantic import SecretStr
import uvicorn
from app.config import Settings
from app.main import create_app

settings = Settings(SecretStr(""), Path(sys.argv[1]), ())
uvicorn.run(create_app(settings), fd=int(sys.argv[2]), log_level="warning")
"""
    with tempfile.TemporaryDirectory(prefix="atlas-stitch-setup-") as directory, socket.socket() as listener:
        database = Path(directory) / "atlas.sqlite3"
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        fd = listener.fileno()
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        process = subprocess.Popen(
            [sys.executable, "-c", source, str(database), str(fd)],
            cwd=fixture.ROOT, pass_fds=(fd,),
        )
        try:
            for _ in range(80):
                if process.poll() is not None:
                    raise RuntimeError("The disposable setup controller failed to start")
                try:
                    with urlopen(url + "/health", timeout=0.3) as health:
                        if health.status == 200:
                            break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("The disposable setup controller did not become ready")
            code = database.with_suffix(".sqlite3.claim").read_text().strip()
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path="/usr/bin/chromium")
                page = browser.new_page(viewport={"width": 390, "height": 900}, color_scheme="dark", reduced_motion="reduce")
                page.goto(url + "/dashboard/")
                expect(page.get_by_role("heading", name="Set up Atlas")).to_be_visible()
                if screenshots:
                    page.screenshot(path=screenshots / "owner-setup-390.png")
                page.set_viewport_size({"width": 1440, "height": 900})
                if screenshots:
                    page.screenshot(path=screenshots / "owner-setup-1440.png")
                page.get_by_label("Username").fill("stitch-owner")
                page.get_by_label("Password", exact=True).fill("long disposable passphrase")
                page.get_by_label("Owner setup code").fill(code)
                page.get_by_role("button", name="Create workspace").click()
                expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
                assert not database.with_suffix(".sqlite3.claim").exists()
                browser.close()
            print("Owner setup · one-time claim and workspace entry", flush=True)
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    screenshots = args.screenshots
    if screenshots:
        screenshots.mkdir(parents=True, exist_ok=True)

    # The shared smoke runner starts the FastAPI fixture and calls the viewport hook.
    ran = False
    def run_once(*args):
        global ran
        if not ran:
            ran = True
            exercise(*args)
    fixture.exercise = run_once
    fixture.browser_check()
    check_initial_setup()
