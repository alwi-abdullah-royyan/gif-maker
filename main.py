import os
import sys
import subprocess
import json
import threading
import queue
from tkinter import *
from tkinterdnd2 import TkinterDnD, DND_FILES
from tkinter import ttk

CREATE_NO_WINDOW = 0x08000000
FPS_CAP = 60
SCALE = "-1:-1"

progress_queue = queue.Queue()


def get_video_info(video_path):
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=avg_frame_rate",
        "-show_entries", "format=duration",
        "-of", "json",
        video_path
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=True,
        creationflags=CREATE_NO_WINDOW
    )

    data = json.loads(result.stdout)

    num, den = map(int, data["streams"][0]["avg_frame_rate"].split("/"))
    fps = num / den if den else 0
    duration = float(data["format"]["duration"])

    return min(fps, FPS_CAP), duration


def run_ffmpeg(cmd, duration):
    process = subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        text=True,
        universal_newlines=True,
        creationflags=CREATE_NO_WINDOW
    )

    for line in process.stderr:
        if "time=" in line:
            try:
                time_str = line.split("time=")[1].split(" ")[0]
                h, m, s = time_str.split(":")
                current = int(h) * 3600 + int(m) * 60 + float(s)
                percent = min((current / duration) * 100, 100)
                progress_queue.put(percent)
            except:
                pass

    process.wait()


def make_gif_worker(video_path):
    base, _ = os.path.splitext(video_path)
    gif_path = base + ".gif"
    palette_path = base + "_palette.png"

    fps, duration = get_video_info(video_path)

    progress_queue.put("Generating palette...")

    run_ffmpeg([
        "ffmpeg", "-y", "-i", video_path,
        "-vf", f"fps={fps},scale={SCALE}:flags=lanczos,palettegen",
        palette_path
    ], duration)

    progress_queue.put("Creating GIF...")

    run_ffmpeg([
        "ffmpeg", "-y",
        "-i", video_path,
        "-i", palette_path,
        "-lavfi",
        f"fps={fps},scale={SCALE}:flags=lanczos[x];"
        f"[x][1:v]paletteuse=dither=floyd_steinberg",
        gif_path
    ], duration)

    os.remove(palette_path)
    progress_queue.put("DONE")


def drop_event(event):
    input_path = event.data.strip("{}")
    status.set("Starting...")
    progress.set(0)

    thread = threading.Thread(
        target=make_gif_worker,
        args=(input_path,),
        daemon=True
    )
    thread.start()


def poll_progress():
    try:
        while True:
            msg = progress_queue.get_nowait()

            if msg == "DONE":
                progress.set(100)
                status.set("Done! GIF saved next to original file.")
            elif isinstance(msg, str):
                status.set(msg)
            else:
                progress.set(msg)
                status.set(f"Processing... {msg:.1f}%")

    except queue.Empty:
        pass

    root.after(100, poll_progress)


# ===== UI =====
root = TkinterDnD.Tk()
root.title("GIF Maker")

Label(root, text="Drop Video Here", font=("Arial", 12)).pack(pady=5)

frame = Label(
    root,
    text="\nDROP FILE HERE\n",
    relief="solid",
    borderwidth=2,
    width=40,
    height=8
)
frame.pack(pady=10)

frame.drop_target_register(DND_FILES)
frame.dnd_bind("<<Drop>>", drop_event)

progress = DoubleVar()
ttk.Progressbar(root, variable=progress, maximum=100, length=300).pack(pady=5)

status = StringVar(value="Waiting for file…")
Label(root, textvariable=status, wraplength=350).pack(pady=5)

root.after(100, poll_progress)
root.mainloop()
