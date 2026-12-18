"""Exercise classroom startup without interfering with the user's port or browser."""
import json
import os
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch


def run():
    import classroom
    import waitress
    from playwright.sync_api import sync_playwright

    os.environ.pop("MYSQL_DATABASE", None)
    os.environ.pop("ATTEND_BASE_URL", None)
    os.environ["ATTEND_MODE"] = "classroom"
    import server
    assert not server.MYSQL
    root = Path(__file__).resolve().parent
    launch = json.loads((root / ".vscode/launch.json").read_text())["configurations"][0]
    assert launch["type"] == "debugpy" and launch["request"] == "launch"
    for key in ("program", "python", "cwd"):
        assert Path(launch[key].replace("${workspaceFolder}", str(root))).exists()
    candidates = classroom.adapters()
    address = classroom.private_address(candidates)
    assert classroom.private_address([("ethernet","10.1.1.5"),("wifi","192.168.2.4")])=="192.168.2.4"
    assert classroom.private_address([("wifi","169.254.2.4"),("ethernet","10.1.1.5")])=="10.1.1.5"
    assert classroom.private_address([("wifi","127.0.0.1"),("ethernet","8.8.8.8")]) is None
    real_listener = classroom.listener
    real_ready = classroom.open_when_ready
    real_create = waitress.create_server
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(ATTEND_DB=str(Path(tmp)/"test.db"), ATTEND_STORAGE=str(Path(tmp)/"private"))
        with server.app.app_context():
            server.init(True)
        for network in [candidates, []]:
            opened = threading.Event()
            lan = bool(classroom.private_address(network))
            def isolated(port, enabled):
                nonlocal test_port
                assert port == 5051 and enabled == lan
                sock = real_listener(0, enabled)
                test_port = sock.getsockname()[1]
                return sock

            def create(*args, **kwargs):
                srv = real_create(*args, **kwargs)
                def exercise():
                    thread = threading.Thread(target=type(srv).run, args=(srv,), daemon=True)
                    thread.start()
                    try:
                        assert opened.wait(12)
                        browser.assert_called_once_with(f"http://127.0.0.1:{test_port}")
                        if not lan:
                            assert not server.app.config.get("PUBLIC_URL")
                            return
                        with sync_playwright() as pw:
                            chrome = pw.chromium.launch(channel="chrome")
                            tab = chrome.new_page()
                            tab.goto(f"http://127.0.0.1:{test_port}/login")
                            tab.fill("[name=username]","mgarcia")
                            tab.fill("[name=password]","SampleOnly42!")
                            tab.click("form button")
                            tab.click('nav a[href="#qr"]')
                            tab.click("[data-op=start]")
                            tab.wait_for_selector("#qr:visible")
                            tab.add_script_tag(url="/assets/jsQR.js")
                            url = tab.locator("#qr").evaluate("""async img => {
                              await img.decode();
                              const c=document.createElement('canvas');
                              c.width=img.naturalWidth; c.height=img.naturalHeight;
                              const ctx=c.getContext('2d'); ctx.drawImage(img,0,0);
                              return jsQR(ctx.getImageData(0,0,c.width,c.height).data,c.width,c.height).data;
                            }""")
                            assert url.startswith(f"http://{address}:5051/check-in/")
                            assert tab.request.get(url.replace(":5051/",f":{test_port}/")).ok
                            print("Decoded QR and verified student page on",address)
                            chrome.close()
                    finally:
                        srv.close()
                srv.run = exercise
                return srv

            test_port = None
            with (patch.object(classroom,"adapters",return_value=network),
                  patch.object(classroom,"listener",side_effect=isolated),
                  patch.object(classroom,"open_when_ready",side_effect=lambda port: real_ready(test_port)),
                  patch.object(classroom.webbrowser,"open",side_effect=lambda url: opened.set() or True) as browser,
                  patch.object(waitress,"create_server",side_effect=create),
                  patch.object(server,"init",side_effect=AssertionError("Unexpected initialization"))):
                server.main([])
                browser.assert_called_once()
    print("Startup checks passed")


if __name__=="__main__":
    run()
