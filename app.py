import os
import shutil
import tempfile
import threading
from urllib.parse import urlparse

from flask import Flask, request, send_file, jsonify
import yt_dlp

app = Flask(__name__)
TEMP_ROOT = os.path.join(os.path.expanduser("~"), "yt-temp")
ALLOWED_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
job = {"state": "idle", "percent": 0, "text": "", "path": None}
lock = threading.Lock()

PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Video Saver</title>
<style>
  body { font-family: sans-serif; background:#111; color:#eee; padding:20px; }
  input[type=url], select, button { width:100%; box-sizing:border-box;
    padding:14px; margin-top:12px; font-size:16px; border-radius:8px; border:0; }
  button { background:#2e7d32; color:white; }
  progress { width:100%; height:22px; margin-top:16px; }
  #status { word-break:break-word; }
  a { color:#81c784; }
</style>
</head>
<body>
  <h2>Video Saver</h2>
  <form id="form">
    <input type="url" name="url" placeholder="Paste link here" required>
    <select name="quality">
      <option value="360">360p (fastest)</option>
      <option value="720" selected>720p (recommended)</option>
      <option value="1080">1080p (slow, large)</option>
    </select>
    <p><label><input type="checkbox" required>
      I own this video or have permission</label></p>
    <button id="btn">Download</button>
  </form>
  <progress id="bar" value="0" max="100"></progress>
  <p id="status"></p>
  <p id="save" hidden><a href="/file">Tap here if saving did not start</a></p>
<script>
const form = document.getElementById("form");
const bar = document.getElementById("bar");
const statusText = document.getElementById("status");
const btn = document.getElementById("btn");
const save = document.getElementById("save");
let timer = null;

function watch() {
  btn.disabled = true;
  clearInterval(timer);
  timer = setInterval(check, 1000);
}

async function check() {
  try {
    const job = await (await fetch("/progress")).json();
    bar.value = job.percent;
    statusText.textContent = job.text;
    if (job.state === "done" || job.state === "error") {
      clearInterval(timer);
      btn.disabled = false;
      if (job.state === "done") {
        save.hidden = false;
        window.location.href = "/file";
      }
    }
  } catch (e) {
    statusText.textContent = "Cannot reach Termux. Is it still running?";
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  save.hidden = true;
  bar.value = 0;
  statusText.textContent = "Starting...";
  const reply = await (await fetch("/start",
    { method: "POST", body: new FormData(form) })).json();
  if (reply.error) { statusText.textContent = reply.error; return; }
  watch();
});

fetch("/progress").then(r => r.json()).then(j => {
  if (j.state === "working") watch();
});
</script>
</body>
</html>
"""


def hook(d):
    if d["status"] != "downloading":
        return
    done = d.get("downloaded_bytes") or 0
    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
    part = "audio" if d.get("info_dict", {}).get("vcodec") == "none" else "video"
    mb = done / 1024 / 1024
    percent = min(int(done * 100 / total), 100) if total else 0
    job.update(percent=percent,
               text=f"Downloading {part}: {percent}% ({mb:.1f} MB)")


def merge_hook(d):
    if d["status"] == "started":
        job.update(percent=100, text="Processing... please wait")


def work(url, quality):
    try:
        shutil.rmtree(TEMP_ROOT, ignore_errors=True)
        os.makedirs(TEMP_ROOT, exist_ok=True)
        folder = tempfile.mkdtemp(dir=TEMP_ROOT)
        options = {
            "format": "bv*+ba/b",
            "format_sort": [f"res:{quality}", "vcodec:h264", "acodec:m4a"],
            "merge_output_format": "mp4",
            "outtmpl": os.path.join(folder, "%(title).50s-%(id)s.%(ext)s"),
            "noplaylist": True,
            "js_runtimes": {"node": {}},
            "progress_hooks": [hook],
            "postprocessor_hooks": [merge_hook],
            "no_color": True,
        }
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])
        path = os.path.join(folder, os.listdir(folder)[0])
        job.update(state="done", path=path, percent=100,
                   text="Ready! Saving to Chrome Downloads...")
    except Exception as e:
        job.update(state="error", text=str(e))


@app.route("/")
def home():
    return PAGE


@app.route("/start", methods=["POST"])
def start():
    url = request.form.get("url", "").strip()
    quality = request.form.get("quality", "720")
    if urlparse(url).hostname not in ALLOWED_HOSTS:
        return jsonify(error="Please paste a YouTube link only")
    if quality not in {"360", "720", "1080"}:
        quality = "720"
    with lock:
        if job["state"] == "working":
            return jsonify(error="A download is already running")
        job.update(state="working", percent=0, text="Starting...", path=None)
    threading.Thread(target=work, args=(url, quality), daemon=True).start()
    return jsonify(ok=True)


@app.route("/progress")
def progress():
    return jsonify(state=job["state"], percent=job["percent"], text=job["text"])


@app.route("/file")
def get_file():
    path = job["path"]
    if not path or not os.path.exists(path):
        return "No file ready", 404
    return send_file(path, as_attachment=True,
                     download_name=os.path.basename(path))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
