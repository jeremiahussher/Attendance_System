"""Optional end-to-end smoke test. Requires Playwright and installed Chrome."""
import os
import tempfile
import threading
from pathlib import Path

def run():
    from playwright.sync_api import sync_playwright, expect
    from waitress import create_server
    if not os.getenv("ATTEND_BROWSER_MYSQL"):
        os.environ.pop("MYSQL_DATABASE", None)
    import server
    if server.MYSQL:
        assert os.environ["MYSQL_DATABASE"].endswith("_test")
        with server.connect() as db:
            assert db.cursor().execute("SHOW TABLES")==0
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ATTEND_DB"] = str(Path(tmp) / "browser.db")
        with server.app.app_context():
            server.init(True)
        lan = os.environ.get("ATTEND_TEST_LAN")
        http = create_server(server.app, host="0.0.0.0" if lan else "127.0.0.1", port=0)
        origin = "http://127.0.0.1:" + str(http.effective_port)
        public = server.checkins.network_url(
            f"http://{lan}:{http.effective_port}" if lan else "http://192.168.10.2:5050", 5050)
        server.app.config["PUBLIC_URL"] = public
        threading.Thread(target=http.run, daemon=True).start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", headless=True,
                    args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
                teacher = browser.new_page(viewport={"width":1360,"height":850})
                phone = browser.new_page(viewport={"width":375,"height":812},is_mobile=True,has_touch=True)
                errors = []
                for tab in (teacher,phone):
                    tab.set_default_timeout(8000)
                    tab.on("pageerror", lambda error: errors.append(str(error)))
                    tab.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
                    tab.on("console", lambda m: errors.append(m.text) if m.type=="error" else None)
                def check(tab, name):
                    assert "Parañaque City, Philippines" in tab.locator("header").inner_text()
                    assert "Manila" not in tab.locator("body").inner_text()
                    if os.getenv("ATTEND_SCREENSHOTS"):
                        tab.screenshot(path=str(Path(os.environ["ATTEND_SCREENSHOTS"])/(name+".png")),full_page=True)
                    assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth"), name

                teacher.goto(origin)
                check(teacher, "portal")
                phone.goto(origin)
                check(phone, "mobile")
                phone.click('[href="/scan"]')
                phone.click("#scan")
                phone.wait_for_selector("video:visible")
                phone.click("#scan")
                teacher.click('[href="/login"]')
                teacher.fill("[name=username]","mgarcia")
                teacher.fill("[name=password]","SampleOnly42!")
                teacher.click("form button")
                teacher.wait_for_selector("aside")
                check(teacher,"dashboard")
                teacher.click("#theme")
                check(teacher,"dark")
                teacher.click("nav [href='#attendance']")
                teacher.click("[data-op=start]")
                teacher.wait_for_selector("#qr:visible")
                teacher.locator("#qr").evaluate("img => img.decode()")
                check(teacher, "register")
                image = teacher.locator("#qr").screenshot()
                # Exercise the video decoding loop with the actual QR projected on a canvas.
                import base64
                phone.evaluate("""async data => {
                  const img = new Image();
                  const bytes = Uint8Array.from(atob(data), c => c.charCodeAt(0));
                  img.src = URL.createObjectURL(new Blob([bytes], {type:'image/png'}));
                  await img.decode();
                  const canvas = document.createElement('canvas');
                  canvas.width = canvas.height = 436;
                  const ctx = canvas.getContext('2d');
                  navigator.mediaDevices.getUserMedia = async () => {
                    setInterval(() => ctx.drawImage(img,0,0,436,436),100);
                    return canvas.captureStream(10);
                  };
                }""", base64.b64encode(image).decode())
                phone.click("#scan")
                phone.wait_for_selector("#pad")
                if lan:
                    phone.goto(teacher.inner_text("#address"))
                    phone.wait_for_selector("#pad")
                phone.goto((public if lan else origin)+"/scan")
                if lan:
                    assert phone.is_hidden("#scan")
                phone.set_input_files("#upload",{"name":"qr.png","mimeType":"image/png","buffer":image})
                phone.wait_for_selector("#pad")
                check(phone, "sign")
                phone.fill("[name=number]", "2026-0001")
                expect(phone.locator("#verified")).to_contain_text("verified")
                box = phone.locator("#pad").bounding_box()
                phone.mouse.move(box["x"]+22,box["y"]+45)
                phone.mouse.down()
                for x,y in [(35,10),(60,70),(81,34),(120,54),(180,32)]:
                    phone.mouse.move(box["x"]+x,box["y"]+y,steps=6)
                phone.mouse.up()
                duplicate = phone.evaluate("""() => ({number:'2026-0001',
                    signature:document.querySelector('#pad').toDataURL(),
                    csrf:document.querySelector('meta[name=csrf-token]').content})""")
                phone.click("button[type=submit]")
                phone.wait_for_selector("#receipt")
                assert phone.request.post(phone.url,form=duplicate).status == 409
                expect(teacher.locator("#live")).to_contain_text("1 pending review",timeout=8000)
                teacher.click("[data-review=view]")
                expect(teacher.locator("#preview")).to_have_js_property("naturalWidth",640)
                teacher.click("dialog [value=ok]")
                teacher.click("[data-review=approved]")
                teacher.wait_for_selector(".evidence .approved")
                teacher.click("[data-op=close]")
                teacher.wait_for_selector("text=Scanning closed",strict=False)
                teacher.locator(".person").nth(2).get_by_text("Late").click()
                teacher.locator(".person").first.get_by_text("Late",exact=True).click()
                teacher.click("#absent")
                teacher.click("dialog [value=cancel]")
                assert teacher.locator('#register :checked').count()==2
                teacher.set_viewport_size({"width":375,"height":850})
                check(teacher, "review")
                teacher.click("#absent")
                teacher.click("dialog [value=ok]")
                teacher.wait_for_timeout(3200)
                assert teacher.locator('#register input[name=mark_1]:checked').input_value()=="Late"
                teacher.locator(".person").first.get_by_text("Present",exact=True).click()
                assert teacher.locator('#register :checked').count()==3
                teacher.click("#finalize")
                expect(teacher.locator("#detail")).to_contain_text("Unresolved submissions 0")
                teacher.click("dialog [value=ok]")
                teacher.wait_for_selector("#report table")
                assert "33.33%" in teacher.locator("#report").inner_text()
                check(teacher,"reports")
                from openpyxl import load_workbook
                from io import BytesIO
                workbook = load_workbook(BytesIO(teacher.request.get(origin+"/?class_id=1&xlsx=1").body()))
                assert workbook.active["A2"].value == "Parañaque City Campus"
                assert workbook.active.max_row >= 9
                assert "Parañaque City, Philippines" in teacher.request.get(origin+"/?class_id=1&csv=1").text()
                if os.getenv("ATTEND_SCREENSHOTS"):
                    teacher.pdf(path=str(Path(os.environ["ATTEND_SCREENSHOTS"])/"campus.pdf"),format="A4")
                teacher.locator("#report summary").first.click()
                expect(teacher.locator("#report input:checked")).to_have_count(3)
                for i,mark in enumerate(["Present","Absent","Late"],1):
                    assert teacher.locator(f'#report input[name=mark_{i}]:checked').input_value()==mark
                teacher.click("nav [href='#attendance']")
                teacher.click("#present")
                teacher.click("dialog [value=ok]")
                teacher.click("#finalize")
                teacher.click("dialog [value=ok]")
                teacher.wait_for_selector("#report .report-total:has-text('2 sessions')")
                teacher.click(".account button")
                teacher.click('[href="/login"]')
                teacher.fill("[name=username]","areyes")
                teacher.fill("[name=password]","SampleOnly42!")
                teacher.click("form button")
                teacher.click('nav [href="#manage"]')
                teacher.wait_for_selector("#manage details[open]")
                check(teacher, "admin")
                assert not errors, errors
                browser.close()
                print("Chrome desktop + mobile check-in, signature, review, reports and manual workflow passed")
        finally:
            http.close()


if __name__ == "__main__":
    run()
