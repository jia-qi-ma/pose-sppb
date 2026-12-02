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
try:
    from paths import OUT_DIR as SAMPLES
except Exception:
    SAMPLES = ROOT / "samples"
LOG_PATH = SAMPLES / "app.log"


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
    """弹出视频帧，可逐段翻帧，找到地面清楚的一帧再标线"""

    def __init__(self, master, video, on_done):
        super().__init__(master)
        self.title("标注步速起止线")
        self.on_done = on_done
        self.points = []
        self.photo = None
        self.scale = 1.0

        self.cap = cv2.VideoCapture(str(video))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        total = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.dur = total / self.fps if self.fps else 0.0

        ttk.Label(self, text="翻到地面清楚、没有遮挡的一帧，然后点起点线中段、再点终点线中段",
                  font=("Microsoft YaHei", 9)).pack(pady=(8, 4), padx=8)

        nav = ttk.Frame(self)
        nav.pack(fill="x", padx=8)
        ttk.Button(nav, text="◀ 1 秒", command=lambda: self.shift(-1.0)).pack(side="left")
        ttk.Button(nav, text="◀ 0.2 秒", command=lambda: self.shift(-0.2)).pack(side="left", padx=4)
        self.time_lbl = ttk.Label(nav, text="0.0 s", width=12, anchor="center")
        self.time_lbl.pack(side="left", padx=8)
        ttk.Button(nav, text="0.2 秒 ▶", command=lambda: self.shift(0.2)).pack(side="left", padx=4)
        ttk.Button(nav, text="1 秒 ▶", command=lambda: self.shift(1.0)).pack(side="left")
        ttk.Label(nav, text=f"（视频共 {self.dur:.1f} 秒）",
                  foreground="#777", font=("Microsoft YaHei", 8)).pack(side="left", padx=10)

        self.canvas = tk.Canvas(self, cursor="cross", bg="#222", width=880, height=520)
        self.canvas.pack(padx=8, pady=6)
        self.canvas.bind("<Button-1>", self.on_click)

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=8, padx=8)
        self.info = ttk.Label(bar, text="还没点", foreground="#b7791f")
        self.info.pack(side="left")
        ttk.Button(bar, text="重标", command=self.reset).pack(side="right", padx=4)
        self.ok_btn = ttk.Button(bar, text="确定", command=self.confirm, state="disabled")
        self.ok_btn.pack(side="right", padx=4)

        self.load(0.0)
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.close)

    def load(self, t):
        self.t = max(0.0, min(max(self.dur - 0.06, 0.0), t))
        self.cap.set(cv2.CAP_PROP_POS_MSEC, self.t * 1000)
        ok, frame = self.cap.read()
        if not ok:
            return
        h, w = frame.shape[:2]
        self.scale = min(1.0, 880 / w, 520 / h)
        dw, dh = int(w * self.scale), int(h * self.scale)
        rgb = cv2.cvtColor(cv2.resize(frame, (dw, dh)), cv2.COLOR_BGR2RGB)
        self.photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.canvas.config(width=dw, height=dh)
        self.reset()
        self.time_lbl.config(text=f"{self.t:.1f} s")

    def shift(self, dt):
        self.load(self.t + dt)

    def on_click(self, ev):
        if len(self.points) >= 2:
            return
        x, y = ev.x, ev.y
        self.points.append((x, y))
        color = "#ff3b30" if len(self.points) == 1 else "#0a84ff"
        self.canvas.create_line(x, 0, x, self.canvas.winfo_height(), fill=color, width=3)
        self.canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill=color, outline="")

        if len(self.points) == 1:
            self.info.config(text=f"起点已标（原图 x={x / self.scale:.0f}），请点终点",
                             foreground="#c53030")
        else:
            self.info.config(
                text=f"两点已标（原图 x={self.points[0][0] / self.scale:.0f} → "
                     f"{self.points[1][0] / self.scale:.0f}）", foreground="#2f855a")
            self.ok_btn.config(state="normal")

    def reset(self):
        self.points = []
        self.canvas.delete("all")
        if self.photo is not None:
            self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.info.config(text="还没点", foreground="#b7791f")
        self.ok_btn.config(state="disabled")

    def confirm(self):
        if len(self.points) == 2:
            x1 = self.points[0][0] / self.scale
            x2 = self.points[1][0] / self.scale
            self.on_done(x1, x2)
        self.close()

    def close(self):
        try:
            self.cap.release()
        except Exception:
            pass
        self.grab_release()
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
        self.subject = tk.StringVar()
        self.q = queue.Queue()
        self.report_path = None
        self.pdf_path = None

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
        ttk.Label(btns, text="受试者").pack(side="left")
        ttk.Entry(btns, textvariable=self.subject, width=18).pack(side="left", padx=6)
        ttk.Label(btns, text="（可留空）", foreground="#777",
                  font=("Microsoft YaHei", 8)).pack(side="left", padx=(0, 16))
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

        args = []
        if self.subject.get().strip():
            args += ["--subject", self.subject.get().strip()]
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
        try:
            LOG_PATH.write_text("", encoding="utf-8")
        except Exception:
            pass
        threading.Thread(target=self.work, args=(args,), daemon=True).start()

    def work(self, args):
        """直接在当前进程里跑分析。

        不能用 subprocess：打包成 exe 之后没有独立 Python 解释器，
        sys.executable 指向 exe 自身，再起进程会直接失败。
        """
        import contextlib
        import io
        import traceback

        class QueueWriter(io.TextIOBase):
            def __init__(self, q):
                self.q = q
                self.buf = ""

            def write(self, s):
                if not s:
                    return 0
                self.buf += s
                while "\n" in self.buf:
                    line, self.buf = self.buf.split("\n", 1)
                    self.q.put(line + "\n")
                return len(s)

            def flush(self):
                if self.buf:
                    self.q.put(self.buf)
                    self.buf = ""

        old_argv = sys.argv
        try:
            import sppb_report
            sys.argv = ["sppb_report.py"] + args
            writer = QueueWriter(self.q)
            with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                sppb_report.main()
            writer.flush()
        except SystemExit as e:
            # 不能裸 pass：分析中途 raise SystemExit("原因") 时，
            # 这句提示就是唯一的线索，吞掉就变成"点了没反应"。
            if e.code not in (None, 0):
                self.q.put(f"\n[中止] {e.code}\n")
        except Exception:
            self.q.put(traceback.format_exc())
        finally:
            sys.argv = old_argv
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
                try:
                    with open(LOG_PATH, "a", encoding="utf-8") as fh:
                        fh.write(item)
                except Exception:
                    pass
                if "报告图:" in item:
                    self.report_path = item.split("报告图:")[-1].strip()
                if "报告 PDF:" in item:
                    self.pdf_path = item.split("报告 PDF:")[-1].strip()
        except queue.Empty:
            pass
        self.root.after(100, self.drain)

    def after_done(self):
        target = self.pdf_path or self.report_path
        if target and Path(target).exists():
            try:
                os.startfile(str(target))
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
