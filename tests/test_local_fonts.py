from pathlib import Path
import re

from app import app


def test_site_fonts_are_local():
    root = Path(app.root_path)
    for folder in (root / "templates", root / "static"):
        for file in folder.rglob("*"):
            if file.suffix not in {".html", ".css", ".js"}:
                continue
            content = file.read_text()
            assert "fonts.googleapis.com" not in content, file
            assert "fonts.gstatic.com" not in content, file
            assert content.count("/static/fonts/fonts.css") <= 1, file

    client = app.test_client()
    for page in ("/", "/shop/contact", "/shop/terms", "/shop/privacy-policy", "/shop/shipping-returns"):
        response = client.get(page)
        assert response.status_code == 200
        assert b'/static/fonts/fonts.css' in response.data
        assert "font-src 'self';" in response.headers["Content-Security-Policy"]

    css = client.get("/static/fonts/fonts.css").get_data(as_text=True)
    urls = set(re.findall(r"url\(([^)]+)\)", css))
    assert urls
    for url in urls:
        assert re.fullmatch(r"[a-z0-9]+-\d+\.woff2", url)
        font = client.get("/static/fonts/" + url)
        assert font.status_code == 200 and font.data.startswith(b"wOF2")
        assert (root / "static/fonts" / (url.split("-")[0] + "-OFL.txt")).is_file()
