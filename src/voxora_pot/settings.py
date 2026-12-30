"""Standalone model setup. The player bridge never imports Tk or starts downloads."""

import os
import sys
from concurrent.futures import CancelledError
from http.client import HTTPException
from pathlib import Path
from queue import SimpleQueue
from threading import Event, Thread

from voxora_core import models

HOSTS = {"Hugging Face": "huggingface", "ModelScope": "modelscope"}


def _apply(profile, host, events: SimpleQueue, cancel: Event):
    """Run file and network operations off the UI thread."""

    def progress(file, done, total):
        if cancel.is_set():
            raise CancelledError
        events.put(("progress", (file, done, total)))

    try:
        if not profile["installed"]:
            models.install(profile["id"], host=host, progress=progress)
        if cancel.is_set():
            raise CancelledError
        events.put(("verify", None))
        models.select("pot", profile["id"])
    except CancelledError:
        events.put(("cancelled", None))
    except (OSError, HTTPException, ValueError) as exc:
        events.put(("error", str(exc)))
    else:
        events.put(("saved", None))


def _size(count):
    if count >= 1_000_000_000:
        return f"{count / 1_000_000_000:.2f} GB"
    return f"{count / 1_000_000:.1f} MB"


def main():
    import tkinter as tk
    from tkinter import messagebox, ttk

    # Some standalone Mac builds search the empty venv instead of their own Tcl/Tk.
    if sys.platform == "darwin":
        for name, version in (("tcl", tk.TclVersion), ("tk", tk.TkVersion)):
            library = Path(sys.base_prefix) / "lib" / f"{name}{version}"
            if library.is_dir():
                os.environ.setdefault(f"{name.upper()}_LIBRARY", str(library))

    root = tk.Tk()
    root.title("Voxora Pot · 模型设置")
    root.resizable(True, False)
    panel = ttk.Frame(root, padding=20)
    panel.pack(fill="both", expand=True)

    try:
        catalog = models.status("pot")
    except (ValueError, OSError) as exc:
        messagebox.showerror("无法读取本地模型", str(exc), parent=root)
        root.destroy()
        return 1

    ttk.Label(panel, text="语音识别模型", font="TkHeadingFont").pack(anchor="w")
    selected = tk.StringVar(value=catalog["selected"])
    choices = {}
    for item in catalog["profiles"]:
        button = ttk.Radiobutton(panel, variable=selected, value=item["id"])
        button.pack(anchor="w", pady=5)
        choices[item["id"]] = button

    ttk.Separator(panel).pack(fill="x", pady=10)
    ttk.Label(panel, text="共享翻译模型    " + catalog["translation"]).pack(anchor="w")
    folder = ttk.Entry(panel, width=58)
    folder.insert(0, catalog["directory"])
    folder.configure(state="readonly")
    folder.pack(fill="x", pady=(6, 12))
    if os.getenv("VOXORA_ASR") or os.getenv("VOXORA_MT"):
        ttk.Label(
            panel,
            text="已设置模型环境变量，播放器会优先使用相应的路径。",
            foreground="#a56000",
        ).pack(anchor="w", pady=(0, 12))

    row = ttk.Frame(panel)
    row.pack(fill="x")
    ttk.Label(row, text="下载来源").pack(side="left", padx=(0, 10))
    host = ttk.Combobox(row, values=list(HOSTS), state="readonly", width=18)
    host.current(0)
    host.pack(side="left")

    bar = ttk.Progressbar(panel)
    bar.pack(fill="x", pady=(16, 6))
    status = ttk.Label(panel, text="确认后才会下载模型。播放时不会自动联网。")
    status.pack(anchor="w")
    actions = ttk.Frame(panel)
    actions.pack(fill="x", pady=(18, 0))
    save = ttk.Button(actions)
    save.pack(side="right")
    close = ttk.Button(actions, text="关闭")
    close.pack(side="right", padx=8)

    events = SimpleQueue()
    cancel = Event()
    busy = False

    def choice():
        return next(p for p in catalog["profiles"] if p["id"] == selected.get())

    def refresh(*_):
        for profile in catalog["profiles"]:
            state = (
                "已安装"
                if profile["installed"]
                else "待下载 " + _size(profile["missing_bytes"])
            )
            current = " · 当前默认" if profile["id"] == catalog["selected"] else ""
            choices[profile["id"]].configure(
                text=f"{profile['name']}    {state}{current}", state="normal"
            )
        installed = choice()["installed"]
        host.configure(state="disabled" if installed else "readonly")
        save.configure(state="normal", text="校验并启用" if installed else "下载并启用")

    def start():
        nonlocal busy
        busy = True
        cancel.clear()
        for widget in [*choices.values(), host, save]:
            widget.configure(state="disabled")
        bar["value"] = 0
        status.configure(text="正在检查本地文件…")
        Thread(
            target=_apply,
            args=(choice(), HOSTS[host.get()], events, cancel),
        ).start()
        root.after(80, poll)

    def poll():
        nonlocal busy, catalog
        while not events.empty():
            event, data = events.get()
            if event == "progress":
                if not cancel.is_set():
                    file, done, total = data
                    bar["value"] = 100 * done / total
                    status.configure(text=f"{file}    {_size(done)} / {_size(total)}")
            elif event == "verify":
                status.configure(text="正在校验文件并保存设置…")
            else:
                busy = False
                if cancel.is_set():
                    root.destroy()
                    return
                if event == "error":
                    status.configure(text="未更改设置。请检查下载来源和文件后重试。")
                    messagebox.showerror("模型设置失败", data, parent=root)
                else:
                    bar["value"] = 100
                    status.configure(text="已保存。下次生成字幕时使用所选模型。")
                try:
                    catalog = models.status("pot")
                except (ValueError, OSError) as exc:
                    messagebox.showerror("无法刷新本地模型", str(exc), parent=root)
                    root.destroy()
                    return
                refresh()
                return
        root.after(80, poll)

    def request_close():
        if not busy:
            root.destroy()
            return
        cancel.set()
        close.configure(state="disabled")
        status.configure(text="将在当前文件操作结束后关闭…")

    selected.trace_add("write", refresh)
    save.configure(command=start)
    close.configure(command=request_close)
    root.protocol("WM_DELETE_WINDOW", request_close)
    refresh()
    root.mainloop()


if __name__ == "__main__":
    raise SystemExit(main())
