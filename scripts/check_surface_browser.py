"""Capture only disposable Atlas pages and check layout and accessible names."""
import argparse
from pathlib import Path

from playwright.sync_api import expect

import check_chat_browser as fixture


ROUTES = (
    "chat projects files memory agent-directory agents manage-agents agent-documents "
    "automations tools administration providers integrations team infrastructure account"
).split() + [
    "account?section=" + section for section in ("account", "security", "sessions", "preferences", "privacy", "connected")
] + [
    "integrations?section=" + section for section in ("mcp", "skills", "http", "sandbox", "capabilities")
]


def check_palette(page):
    """Check base text pairs in the rendered theme, excluding overlays and images."""
    colors = page.evaluate("""() => {
        const node = document.body.appendChild(document.createElement('span'));
        try {
            return Object.fromEntries(['text','ink','muted','canvas','accent','on-accent'].map(key => {
                node.style.color = 'var(--' + key + ')';
                return [key, getComputedStyle(node).color.match(/[0-9]+/g).map(Number)];
            }));
        } finally { node.remove(); }
    }""")

    def luminance(key):
        def linear(channel):
            value = channel / 255
            return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4

        red, green, blue = map(linear, colors[key])
        return .2126 * red + .7152 * green + .0722 * blue

    ratios = {}
    for key in ("text", "ink", "muted", "on-accent"):
        low, high = sorted((luminance(key), luminance("accent" if key == "on-accent" else "canvas")))
        ratio = (high + .05) / (low + .05)
        assert ratio >= 4.5, (key, ratio, colors)
        ratios[key] = round(ratio, 2)
    print("Theme contrast", ratios, flush=True)


def exercise(browser, url, token, width):
    if hybrid:
        for theme in ("light", "dark"):
            check_view(browser, url, token, width, 920 if width == 1440 else 844, theme)
    else:
        check_view(browser, url, token, width, 850, "light" if width > 800 else "dark")


def check_view(browser, url, token, width, height, theme):
    page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce",
                            color_scheme=theme)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def capture(name):
        page.evaluate("document.fonts.ready")
        expect(page.locator(".loading-line").first).not_to_be_visible()
        # Allow the drawer transition and nested lazy panels to settle.
        page.wait_for_timeout(350)
        if hybrid and name in ("memory","automations","invitation","schedule","team","infrastructure","integrations"):
            heading = page.locator(".management h1:visible,.hy-editor h2:visible").bounding_box()
            x, y = (418, 107) if width==1440 else (18, 90)
            if not heading or abs(heading["x"]-x)>4 or abs(heading["y"]-y)>4:
                errors.append((name, "heading anchor", heading))
        if destination:
            folder = destination / theme if hybrid else destination
            folder.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=folder / f"{name}-{width}.png")
        overflow = page.evaluate("""() => Array.from(document.querySelectorAll('html,.management,.view,.login-gate,.modal[open],.chat-center,.chat-compose'))
            .filter(el => el.clientWidth && el.scrollWidth > el.clientWidth + 1).map(el=>el.className || el.tagName)""")
        if overflow:
            errors.append((name, "overflow", overflow))
        unnamed = page.get_by_role("button", name="", exact=True).count()
        if unnamed:
            errors.append((name, "unnamed buttons", unnamed))

    for mode in ("register", "reset", "invite", ""):
        page.goto("about:blank")
        page.goto(url + "/dashboard/" + ("#" + mode + "=fixture" if mode else ""))
        page.locator("form").first.wait_for()
        capture(mode or "login")
    page.get_by_text("Forgot password?", exact=True).click()
    capture("forgot")
    page.reload()
    page.get_by_role("button", name="Other sign-in options").click()
    if hybrid:
        capture("options")
        page.get_by_role("button", name="Enter invitation code").click()
        expect(page.get_by_label("Invitation code")).to_have_attribute("type", "password")
        capture("invite-code")
        page.get_by_role("button",name="Back to sign in").click()
        password = page.get_by_label("Password", exact=True)
        expect(password).to_have_attribute("type","password")
        password.fill("sample text")
        password.evaluate("n=>n.setSelectionRange(2,5)")
        page.get_by_role("button",name="Show password").click()
        expect(password).to_be_focused()
        expect(password).to_have_attribute("type","text")
        assert password.evaluate("n=>[n.selectionStart,n.selectionEnd]")==[2,5]
        page.get_by_role("button",name="Other sign-in options").click()
        page.get_by_role("button",name="Back to sign in").click()
        expect(password).to_have_value("")
        expect(password).to_have_attribute("type","password")
        page.get_by_role("button",name="Other sign-in options").click()
    page.get_by_role("button", name="Use a bearer token").click()
    if hybrid:
        capture("token-access")
    page.get_by_label("Bearer token", exact=True).fill(token)
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
    check_palette(page)
    for route in ROUTES:
        page.evaluate("route => location.hash = route", route)
        page.locator('[data-screen="' + route.split("?")[0] + '"] ' + (".appearance-layout" if route == "account?section=preferences" else "h1")).first.wait_for()
        capture(route.replace("?section=", "-"))
        if hybrid and route in ("team", "automations"):
            trigger, title, filename = ("Invite teammate", "Invite teammate", "invitation") if route=="team" else (
                "New schedule", "Create schedule", "schedule")
            button = page.locator(".management").get_by_role("button",name=trigger,exact=True)
            button.click()
            dialog = page.get_by_role("dialog", name=title)
            expect(dialog).to_be_visible()
            expect(dialog.get_by_text("24 hours" if route=="team" else "Protected actions pause for approval.")).to_be_visible()
            capture(filename)
            if route=="team":
                page.get_by_role("button", name="Close", exact=True).click()
            else:
                page.keyboard.press("Escape")
            expect(button).to_be_focused()
    page.close()
    print(width, theme, errors or "surface checks passed", flush=True)
    failures.extend(errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--hybrid", action="store_true", help="Capture both themes at the Hybrid reference sizes")
    args = parser.parse_args()
    hybrid = args.hybrid
    destination = args.screenshots
    if destination:
        destination.mkdir(exist_ok=True, parents=True)
    failures = []
    fixture.exercise = exercise
    fixture.browser_check((1440, 390) if hybrid else (1360, 390))
    assert not failures, failures
