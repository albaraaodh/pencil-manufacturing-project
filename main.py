"""Pencil manufacturing simulation — SRH Advanced Programming project.
Run: python main.py
Uses only Python's standard library for the first milestone.
"""
import csv
import random
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk
from concurrent.futures import ThreadPoolExecutor
from queue import Queue, Empty
from database import save_production

STAGES = ["Graphite core insertion", "Wooden body assembly", "Eraser holder installation", "Eraser installation"]
LOG_FILE = Path(__file__).with_name("production_log.csv")

class PencilFactory:
    def __init__(self, root):
        self.root = root
        self.root.title("Pencil Manufacturing HMI")
        self.root.geometry("750x520")
        self.root.minsize(620, 460)
        self.running = False
        self.writer = ThreadPoolExecutor(max_workers=1)
        self.db_events = Queue()
        self.total = 0
        self.good = 0
        self.defective = 0
        self.stage_index = 0
        self.fail_stage = None
        self.job = None
        self.status = tk.StringVar(value="STOPPED")
        self.stage = tk.StringVar(value="Ready to start")
        self.reason = tk.StringVar(value="No errors")
        self.counts = tk.StringVar(value="Total: 0     Good: 0     Defective: 0")
        self.defect_rate = tk.DoubleVar(value=10)
        self.build_ui()
        self.root.after(200, self.check_db_events)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def build_ui(self):
        outer = ttk.Frame(self.root, padding=22)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="AUTOMATED PENCIL PRODUCTION LINE", font=("Arial", 18, "bold")).pack(anchor="w", pady=(0, 15))
        info = ttk.LabelFrame(outer, text="Machine status", padding=12)
        info.pack(fill="x")
        for name, variable in [("State", self.status), ("Current stage", self.stage), ("Last result / error", self.reason), ("Production", self.counts)]:
            line = ttk.Frame(info)
            line.pack(fill="x", pady=5)
            ttk.Label(line, text=name + ":", width=22).pack(side="left")
            ttk.Label(line, textvariable=variable, wraplength=450).pack(side="left", fill="x", expand=True)
        controls = ttk.LabelFrame(outer, text="Controls", padding=12)
        controls.pack(fill="x", pady=15)
        self.start_button = ttk.Button(controls, text="START", command=self.start)
        self.start_button.pack(side="left", padx=5)
        ttk.Button(controls, text="STOP", command=self.stop).pack(side="left", padx=5)
        ttk.Button(controls, text="RESET", command=self.reset).pack(side="left", padx=5)
        ttk.Label(controls, text="Defect chance (%):").pack(side="left", padx=(18, 5))
        ttk.Spinbox(controls, from_=0, to=100, increment=1, textvariable=self.defect_rate, width=5).pack(side="left")
        log_box = ttk.LabelFrame(outer, text="Production event log", padding=8)
        log_box.pack(fill="both", expand=True)
        self.log = tk.Text(log_box, height=10, state="disabled", wrap="word")
        self.log.pack(fill="both", expand=True)
        self.add_log("System ready. Press START to begin production.")

    def add_log(self, message):
        self.log.configure(state="normal")
        self.log.insert("end", f"{datetime.now():%H:%M:%S}  {message}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def send_to_influx(self, result="", reason=""):
        # The background thread prevents a slow database from freezing Tkinter.
        values = (self.total, self.good, self.defective, self.status.get(), result, reason)
        future = self.writer.submit(save_production, *values)
        future.add_done_callback(lambda f: self.db_events.put(f.exception()))

    def check_db_events(self):
        try:
            while True:
                error = self.db_events.get_nowait()
                if error is not None:
                    self.add_log(f"InfluxDB write failed: {error}")
        except Empty:
            pass
        self.root.after(200, self.check_db_events)

    def start(self):
        if self.running:
            return
        self.running = True
        self.status.set("RUNNING")
        self.add_log("Production started")
        self.send_to_influx()
        self.advance()

    def advance(self):
        if not self.running:
            return
        if self.stage_index == 0:
            try:
                probability = max(0, min(100, float(self.defect_rate.get()))) / 100
            except (ValueError, tk.TclError):
                probability = 0.1
            self.fail_stage = random.randrange(len(STAGES)) if random.random() < probability else None
        current = STAGES[self.stage_index]
        self.stage.set(current)
        self.add_log("Stage: " + current)
        self.stage_index += 1
        if self.stage_index == len(STAGES):
            self.job = self.root.after(650, self.complete_pencil)
        else:
            self.job = self.root.after(650, self.advance)

    def complete_pencil(self):
        if not self.running:
            return
        self.total += 1
        if self.fail_stage is None:
            self.good += 1
            result, reason = "GOOD", "All four assembly stages passed"
        else:
            self.defective += 1
            result = "DEFECTIVE"
            reason = f"Failure at {STAGES[self.fail_stage]}"
        self.reason.set(f"{result}: {reason}")
        self.counts.set(f"Total: {self.total}     Good: {self.good}     Defective: {self.defective}")
        self.add_log(f"Pencil #{self.total}: {result} — {reason}")
        self.save_record(result, reason)
        self.send_to_influx(result, reason)
        self.stage_index = 0
        self.job = self.root.after(900, self.advance)

    def save_record(self, result, reason):
        new_file = not LOG_FILE.exists()
        with LOG_FILE.open("a", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            if new_file:
                writer.writerow(["timestamp", "pencil_number", "result", "reason", "total", "good", "defective"])
            writer.writerow([datetime.now().isoformat(timespec="seconds"), self.total, result, reason, self.total, self.good, self.defective])

    def stop(self):
        self.running = False
        if self.job is not None:
            self.root.after_cancel(self.job)
            self.job = None
        self.status.set("STOPPED")
        self.add_log("Production stopped")
        self.send_to_influx()

    def reset(self):
        self.stop()
        self.total = self.good = self.defective = self.stage_index = 0
        self.fail_stage = None
        self.stage.set("Ready to start")
        self.reason.set("No errors")
        self.counts.set("Total: 0     Good: 0     Defective: 0")
        self.add_log("Counters reset (existing CSV records are retained)")
        self.send_to_influx()

    def close(self):
        self.stop()
        self.writer.shutdown(wait=False)
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    PencilFactory(root)
    root.mainloop()
