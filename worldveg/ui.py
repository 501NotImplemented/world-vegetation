"""A window for building vegetation: python -m worldveg.ui"""
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import config, countries

STEP = re.compile(r"\[(\d+)/(\d+)\] (\S+)")
CELLS = re.compile(r"\s+(\d+)/(\d+)\s+\d+ s")
PERCENT = re.compile(r"\s+(\d+)% of (\d+) MB")


def find_xplane():
    """X-Plane's installer keeps a list of its folders."""
    listing = Path(os.environ.get("LOCALAPPDATA", "")) / "x-plane_install_12.txt"
    if listing.is_file():
        for line in listing.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip() and (Path(line.strip()) / "Custom Scenery").is_dir():
                return line.strip().rstrip("/\\")
    return ""


def read_settings(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_settings(path, values):
    """Changes only the given keys: the file may hold others that the window does not show."""
    path.write_text(json.dumps({**read_settings(path), **values}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def problems(v):
    """-> what stops a build from starting"""
    out = []
    if not (Path(v["xplane"]) / "Custom Scenery").is_dir() or not v["xplane"]:
        out.append("X-Plane folder: there is no Custom Scenery folder inside.")
    if not Path(v["dsftool"]).is_file():
        out.append("DSFTool: choose DSFTool.exe from the X-Plane Scenery Tools.")
    if not v["data"]:
        out.append("Data folder: choose where to keep downloads and finished packages.")
    if not v["country"]:
        out.append("Country: choose one from the list.")
    return out


def progress(line, state):
    """Updates state (done, total, part, text) from a line of the queue's output."""
    if m := STEP.match(line):
        state.update(done=int(m[1]) - 1, total=int(m[2]), part=0, text=f"Tile {m[1]} of {m[2]}: {m[3]}")
    elif m := CELLS.match(line):
        state["part"] = int(m[1]) / int(m[2])
    elif m := PERCENT.match(line):
        state.update(part=int(m[1]) / 100, text=f"Downloading map data: {m[1]}% of {m[2]} MB")
    return min(100, 100 * (state["done"] + state["part"]) / max(1, state["total"]))


class App(ttk.Frame):
    def __init__(self, root, settings=config.LOCAL):
        super().__init__(root, padding=14)
        self.root, self.path = root, settings
        self.lines, self.process, self.stopped = queue.Queue(), None, False
        self.codes = {}
        saved = read_settings(settings)
        self.vars = {
            "xplane": tk.StringVar(value=saved.get("xplane") or find_xplane()),
            "dsftool": tk.StringVar(value=saved.get("dsftool") or shutil.which("DSFTool") or ""),
            "data": tk.StringVar(value=saved.get("data") or str(Path.home() / "world-vegetation-data")),
            "workers": tk.IntVar(value=saved.get("workers", 4)),
        }
        self.country, self.wanted = tk.StringVar(), saved.get("country", "").upper()
        self.area, self.installing = tk.StringVar(), tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Loading the list of countries...")
        self.build_widgets()
        self.grid(sticky="nsew")
        root.title("World Vegetation for X-Plane 12")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        root.minsize(680, 520)
        root.protocol("WM_DELETE_WINDOW", self.close)
        threading.Thread(target=self.load_countries, daemon=True).start()
        self.after(100, self.poll)

    def build_widgets(self):
        self.columnconfigure(1, weight=1)
        self.inputs = []

        def row(r, label, widget, hint=None, button=None):
            ttk.Label(self, text=label).grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
            widget.grid(row=r, column=1, sticky="ew", pady=4, columnspan=1 if button else 2)
            self.inputs.append(widget)
            if button:
                b = ttk.Button(self, text="Browse...", command=button)
                b.grid(row=r, column=2, padx=(8, 0))
                self.inputs.append(b)
            if hint:
                ttk.Label(self, text=hint, foreground="#666").grid(row=r + 1, column=1, columnspan=2, sticky="w", pady=(0, 6))

        v = self.vars
        row(0, "X-Plane 12 folder", ttk.Entry(self, textvariable=v["xplane"]), button=lambda: self.browse("xplane"))
        row(1, "DSFTool", ttk.Entry(self, textvariable=v["dsftool"]), button=lambda: self.browse("dsftool"))
        row(2, "Data folder", ttk.Entry(self, textvariable=v["data"]), button=lambda: self.browse("data"),
            hint="Downloads and finished packages. A whole country can take tens of gigabytes.")
        self.choice = ttk.Combobox(self, textvariable=self.country, state="disabled", height=20)
        row(4, "Country", self.choice)
        row(5, "Area", ttk.Entry(self, textvariable=self.area),
            hint="Empty for the whole country, or regions and tiles separated by spaces: RO-CJ +46+023")
        row(7, "Parallel processes", ttk.Spinbox(self, from_=1, to=64, width=5, textvariable=v["workers"]))
        check = ttk.Checkbutton(self, text="Install finished tiles into Custom Scenery", variable=self.installing)
        check.grid(row=8, column=1, columnspan=2, sticky="w", pady=4)
        self.inputs.append(check)
        buttons = ttk.Frame(self)
        buttons.grid(row=9, column=0, columnspan=3, sticky="ew", pady=(10, 6))
        self.start_button = ttk.Button(buttons, text="Build", command=self.start, state="disabled")
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(buttons, text="Stop", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=8)
        ttk.Button(buttons, text="Open packages folder", command=self.open_packages).pack(side="right")
        self.bar = ttk.Progressbar(self, maximum=100)
        self.bar.grid(row=10, column=0, columnspan=3, sticky="ew")
        ttk.Label(self, textvariable=self.status).grid(row=11, column=0, columnspan=3, sticky="w", pady=6)
        box = ttk.Frame(self)
        box.grid(row=12, column=0, columnspan=3, sticky="nsew")
        self.rowconfigure(12, weight=1)
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        self.log = tk.Text(box, height=10, wrap="none", state="disabled", font="TkFixedFont")
        scroll = ttk.Scrollbar(box, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

    def browse(self, key):
        start = self.vars[key].get()
        if key == "dsftool":
            path = filedialog.askopenfilename(title="DSFTool", initialdir=str(Path(start).parent) if start else None)
        else:
            path = filedialog.askdirectory(initialdir=start or None)
        if path:
            self.vars[key].set(path)

    def load_countries(self):
        try:
            self.lines.put(("countries", countries.load()))
        except Exception as ex:                          # shown in the window: there is no console
            self.lines.put(("no countries", str(ex)))

    def show_countries(self, known):
        self.codes = {f"{name} ({code})": code for code, (name, *_) in known.items()}
        self.choice.configure(values=sorted(self.codes), state="readonly")
        self.country.set(next((k for k, c in self.codes.items() if c == self.wanted), ""))
        self.start_button.configure(state="normal")
        self.status.set("Ready.")

    def values(self):
        v = {k: x.get().strip() if isinstance(x, tk.StringVar) else x.get() for k, x in self.vars.items()}
        return dict(v, country=self.codes.get(self.country.get(), ""))

    def start(self):
        try:
            v = self.values()
        except tk.TclError:
            messagebox.showerror("World Vegetation", "Parallel processes must be a number.")
            return
        if bad := problems(v):
            messagebox.showerror("World Vegetation", "\n".join(bad))
            return
        save_settings(self.path, v)
        args = [sys.executable.replace("pythonw", "python"), "-m", "worldveg.batch", *self.area.get().upper().split(),
                "--settings", str(self.path)]
        args += [] if self.installing.get() else ["--no-install"]
        self.stopped, self.state = False, dict(done=0, total=1, part=0, text="Starting...")
        self.process = subprocess.Popen(
            args, cwd=config.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"),
            **(dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == "nt" else dict(start_new_session=True)))
        self.running(True)
        threading.Thread(target=self.read, args=(self.process,), daemon=True).start()

    def read(self, process):
        for line in process.stdout:
            self.lines.put(("line", line.rstrip("\n")))
        self.lines.put(("end", process.wait()))

    def running(self, on):
        for w in self.inputs:
            w.configure(state="disabled" if on else "readonly" if w is self.choice else "normal")
        self.start_button.configure(state="disabled" if on else "normal")
        self.stop_button.configure(state="normal" if on else "disabled")

    def poll(self):
        for _ in range(500):
            try:
                kind, value = self.lines.get_nowait()
            except queue.Empty:
                break
            if kind == "line":
                self.write(value)
                self.bar["value"] = progress(value, self.state)
                self.status.set(self.state["text"])
            elif kind == "countries":
                self.show_countries(value)
            elif kind == "no countries":
                self.status.set(f"Could not load the list of countries: {value}")
            else:
                self.finish(value)
        self.after(100, self.poll)

    def finish(self, code):
        self.process = None
        self.running(False)
        if not self.stopped and code == 0:
            self.bar["value"] = 100
        self.status.set("Stopped. Finished tiles are kept: Build continues from here." if self.stopped
                        else "Done." if code == 0 else "Finished with errors: see the log below.")

    def write(self, line):
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        if (extra := int(self.log.index("end").split(".")[0]) - 5000) > 0:
            self.log.delete("1.0", f"{extra}.0")
        self.log.configure(state="disabled")
        self.log.see("end")

    def stop(self):
        """Ends the queue with all the processes it started."""
        if self.process and self.process.poll() is None:
            self.stopped = True
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(self.process.pid), "/T", "/F"], capture_output=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                os.killpg(self.process.pid, signal.SIGTERM)

    def open_packages(self):
        path = Path(self.vars["data"].get()) / "packages"
        if not path.is_dir():
            messagebox.showinfo("World Vegetation", "There are no finished packages yet.")
        elif os.name == "nt":
            os.startfile(path)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])

    def close(self):
        if self.process:
            if not messagebox.askokcancel("World Vegetation", "A build is running. Stop it and close?"):
                return
            self.stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
