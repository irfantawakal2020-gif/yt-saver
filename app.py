import os
import shutil
import tempfile
from urllib.parse import urlparse

from flask import Flask, request, send_file, render_template_string
import yt_dlp

app = Flask(__name__)
TEMP_ROOT = os.path.join(os.path.expanduser("~"), "yt-temp")
ALLOWED_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}

PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Video Saver</title>
<style>
  body { font-family: sans-serif; background:#111; color:#eee; padding:20px; }
  input[type=url], button { width:100%; box-sizing:border-box; padding:14px;
    margin-top:12px; font-size:16px; border-radius:8px; border:0; }
  button { background:#2e7d32; color:white; }
  .error { color:#ff8a80; word-break:break-word; }
</style>
</head>
<body>
  <h2>Video Saver</h2>
  <form method="post" action="/download">
    <input type="url" name="url" placeholder="Paste link here" required>
    <p><label><input type="checkbox" required>
      I own this video or have permission</label></p>
    <button type="submit">Download</button>
  </form>
  <p>Tap the button once and wait. Long videos may take several minutes.</p>
  <p class="error">{{ error }}</p>
</body>
</html>
"""


@app.route("/")
def home():
    return render_template_string(PAGE, error="")


@app.route("/download", methods=["POST"])
def download():
    url = request.form.get("url", "").strip()
    if urlparse(url).hostname not in ALLOWED_HOSTS:
        return render_template_string(PAGE, error="Please paste a YouTube link only")

    # delete old temporary files to save space
    shutil.rmtree(TEMP_ROOT, ignore_errors=True)
    os.makedirs(TEMP_ROOT, exist_ok=True)
    folder = tempfile.mkdtemp(dir=TEMP_ROOT)

    options = {
        "format": "bv*+ba/b",
        "format_sort": ["res:1080", "vcodec:h264", "acodec:m4a"],
        "merge_output_format": "mp4",
        "outtmpl": os.path.join(folder, "%(title).50s-%(id)s.%(ext)s"),
        "noplaylist": True,
        "js_runtimes": {"node": {}},
    }

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])
        name = os.listdir(folder)[0]
    except Exception as e:
        return render_template_string(PAGE, error=str(e))

    return send_file(os.path.join(folder, name), as_attachment=True,
                     download_name=name)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
