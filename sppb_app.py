"""sppb_app.py —— SPPB 评估助手（图形界面）

给治疗师用的版本：三个文件框，一个按钮，出报告图。
不需要命令行，不需要装 Python（打包后双击运行）。

运行：
    .venv\\Scripts\\python sppb_app.py
"""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"


def extract_frame(video, max_h=700):
    """从视频里挑一帧地面最干净的（人在画面里占得最少），用于标线"""
    cap = cv2.VideoCapture(str(video))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    best, best_var = None, 1e9
    step = max(1, total // 30)
    for idx in range(0, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, f = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(f[int(f.shape[0] * 0.5):, :], cv2.COLOR_BGR2GRAY)
        v = float(np.var(g))
        if v < best_var:
            best, best_var = f, v
    cap.release()
    return best


class LineMarker(tk.Toplevel):
    """弹出空景帧，让用户在图上点两下，标出 4 米的起止位置"""

    def __init__(self, master, video, on_done):
        super().__init__(master)
        self.title("标注步速起止线")
        self.on_done = on_done
        self.points = []

        frame = extract_frame(video)
        if frame is None:
            messagebox.showerror("读取失败", "无法从该视频取帧。")
            self.destroy()
            return

        self.h, self.w = frame.shape[:2]
        self.scale = min(1.0, 700 / self.h)
        dw, dh = int(self.w * self.scale), int(self.h * self.scale)
        rgb = cv2.cvtColor(cv2.resize(frame, (dw, dh)), cv2.COLOR_BGR2RGB)
        self.photo = ImageTk.PhotoImage(Image.fromarray(rgb))

        ttk.Label(self, text="先点起点线的中段，再点终点线的中段（各点一下）",
                  font=("Microsoft YaHei", 9)).pack(pady=6)

        self.canvas = tk.Canvas(self, width=dw, height=dh, cursor="cross", bg="#222")
        self.canvas.pack(padx=8)
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.canvas.bind("<Button-1>", self.on_click)

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=8, padx=8)
        self.info = ttk.Label(bar, text="还没点", foreground="#b7791f")
        self.info.pack(side="left")
        ttk.Button(bar, text="重标", command=self.reset).pack(side="right", padx=4)
        self.ok_btn = ttk.Button(bar, text="确定", command=self.confirm, state="disabled")
        self.ok_btn.pack(side="right", padx=4)

        self.transient(master)
        self.grab_set()

    def on_click(self, ev):
        if len(self.points) >= 2:
            return
        x, y = ev.x, ev.y
        self.points.append((x, y))
        color = "#ff3b30" if len(self.points) == 1 else "#0a84ff"
        self.canvas.create_line(x, 0, x, self.canvas.winfo_height(), fill=color, width=3)
        self.canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill=color, outline="")

        if len(self.points) == 1:
            self.info.config(text=f"起点已标 (x={x/self.scale:.0f} 原图)，请点终点", foreground="#c53030")
        else:
            self.info.config(text=f"两点都标好了 (原图 x={self.points[0][0]/self.scale:.0f} → "
                                  f"{self.points[1][0]/self.scale:.0f})", foreground="#2f855a")
            self.ok_btn.config(state="normal")

    def reset(self):
        self.points = []
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.info.config(text="还没点", foreground="#b7791f")
        self.ok_btn.config(state="disabled")

    def confirm(self):
        if len(self.points) == 2:
            x1 = self.points[0][0] / self.scale
            x2 = self.points[1][0] / self.scale
            self.on_done(x1, x2)
        self.destroy()


class App:
    def __init__(self, root):
        self.root = root
        root.title("SPPB 评估助手")
        root.geometry("720x560")
        root.minsize(680, 520)

        self.paths = {"sts": tk.StringVar(), "balance": tk.StringVar(), "walk": tk.StringVar()}
        self.walk_from = tk.StringVar()
        self.walk_to = tk.StringVar()
        self.q = queue.Queue()
        self.report_path = None

        pad = {"padx": 12, "pady": 6}
        title = ttk.Label(root, text="SPPB 评估助手", font=("Microsoft YaHei", 15, "bold"))
        title.pack(anchor="w", **pad)

        hint = ttk.Label(
            root,
            text="按顺序选择三段视频。步速项需要填两条起止线的位置（见下方说明）。",
            wraplength=680, foreground="#555")
        hint.pack(anchor="w", padx=12)

        box = ttk.LabelFrame(root, text="视频", padding=10)
        box.pack(fill="x", **pad)

        rows = [
            ("5 次起坐", "sts", "正面拍摄，全身和椅子都要入镜"),
            ("平衡三姿势", "balance", "斜侧 30 度，脚要拍清楚"),
            ("4 米步速", "walk", "需要先在地面标出起止线"),
        ]
        for i, (name, key, tip) in enumerate(rows):
            ttk.Label(box, text=name, width=12).grid(row=i, column=0, sticky="w", pady=4)
            ttk.Entry(box, textvariable=self.paths[key], width=52).grid(row=i, column=1, padx=6)
            ttk.Button(box, text="选择…", width=8,
                       command=lambda k=key: self.pick(k)).grid(row=i, column=2)
            ttk.Label(box, text=tip, foreground="#777", font=("Microsoft YaHei", 8)).grid(
                row=i, column=3, sticky="w", padx=6)

        line = ttk.LabelFrame(root, text="步速起止线", padding=10)
        line.pack(fill="x", **pad)
        ttk.Label(line, text="起点线 x").grid(row=0, column=0, sticky="w")
        ttk.Entry(line, textvariable=self.walk_from, width=10).grid(row=0, column=1, padx=6)
        ttk.Label(line, text="终点线 x").grid(row=0, column=2, sticky="w", padx=(16, 0))
        ttk.Entry(line, textvariable=self.walk_to, width=10).grid(row=0, column=3, padx=6)
        ttk.Button(line, text="在图上标线…", command=self.mark_lines).grid(
            row=0, column=4, padx=10)
        ttk.Label(line, text="不测步速可留空", foreground="#777",
                  font=("Microsoft YaHei", 8)).grid(row=0, column=5)

        btns = ttk.Frame(root)
        btns.pack(fill="x", **pad)
        self.run_btn = ttk.Button(btns, text="开始分析", command=self.start)
        self.run_btn.pack(side="left")
        ttk.Button(btns, text="打开报告文件夹",
                   command=lambda: self.open_folder(SAMPLES)).pack(side="left", padx=8)
        self.status = ttk.Label(btns, text="准备就绪", foreground="#2f855a")
        self.status.pack(side="left", padx=12)

        self.log = scrolledtext.ScrolledText(root, height=14, font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, **pad)

        root.after(100, self.drain)

    def pick(self, key):
        path = filedialog.askopenfilename(
            title="选择视频",
            filetypes=[("视频文件", "*.mp4 *.mov *.avi *.m4v"), ("所有文件", "*.*")])
        if path:
            self.paths[key].set(path)

    @staticmethod
    def open_folder(path):
        try:
            os.startfile(str(path))
        except Exception:
            pass

    def mark_lines(self):
        video = self.paths["walk"].get()
        if not video:
            messagebox.showinfo("先选视频", "请先在「4 米步速」那一行选择视频。")
            return

        def done(x1, x2):
            self.walk_from.set(f"{x1:.0f}")
            self.walk_to.set(f"{x2:.0f}")
            self.log.insert("end", f"[标线] 起点 x={x1:.0f}，终点 x={x2:.0f}\n")
            self.log.see("end")

        LineMarker(self.root, video, done)

    def start(self):
        if not any(self.paths[k].get() for k in ("sts", "balance", "walk")):
            messagebox.showwarning("缺少视频", "至少要选一段视频。")
            return

        args = [sys.executable, str(ROOT / "sppb_report.py")]
        if self.paths["sts"].get():
            args += ["--sts", self.paths["sts"].get()]
        if self.paths["balance"].get():
            args += ["--balance", self.paths["balance"].get()]
        if self.paths["walk"].get():
            if not (self.walk_from.get().strip() and self.walk_to.get().strip()):
                messagebox.showwarning(
                    "缺少起止线", "测步速必须填起点线和终点线的 x 坐标。\n\n"
                    "不测步速请把步速视频留空，或按下面说明先标线。")
                return
            args += ["--walk", self.paths["walk"].get(),
                     "--walk-from", self.walk_from.get().strip(),
                     "--walk-to", self.walk_to.get().strip()]

        self.run_btn.config(state="disabled")
        self.status.config(text="分析中，请稍候…", foreground="#b7791f")
        self.log.delete("1.0", "end")
        threading.Thread(target=self.work, args=(args,), daemon=True).start()

    def work(self, args):
        try:
            proc = subprocess.Popen(
                args, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1)
            for line in proc.stdout:
                self.q.put(line)
            proc.wait()
            self.q.put(f"\n[完成] 退出码 {proc.returncode}\n")
            self.q.put("__DONE__")
        except Exception as e:
            self.q.put(f"运行出错：{e}\n")
            self.q.put("__DONE__")

    def drain(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item == "__DONE__":
                    self.run_btn.config(state="normal")
                    self.status.config(text="完成", foreground="#2f855a")
                    self.after_done()
                    continue
                self.log.insert("end", item)
                self.log.see("end")
                if "报告图:" in item:
                    self.report_path = item.split("报告图:")[-1].strip()
        except queue.Empty:
            pass
        self.root.after(100, self.drain)

    def after_done(self):
        if self.report_path and Path(self.report_path).exists():
            try:
                os.startfile(str(self.report_path))
            except Exception:
                pass


def main():
    root = tk.Tk()
    try:
        root.iconify()
        root.deiconify()
    except Exception:
        pass
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
