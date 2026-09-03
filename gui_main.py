# -*- coding: utf-8 -*-
"""QQ Music Toolkit - Windows Tkinter GUI entry point."""
import logging
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from func.config import ENCRYPTED_EXTENSIONS, OperationResult
from func.decrypt import run_decrypt_files


ORIGINAL_FORMAT_LABEL = "保持原始格式"
OUTPUT_FORMAT_OPTIONS = {
    "MP3 (.mp3)": "mp3",
    "FLAC 无损 (.flac)": "flac",
    "M4A / AAC (.m4a)": "m4a",
    "WAV 无压缩 (.wav)": "wav",
    "AAC (.aac)": "aac",
    "Opus (.opus)": "opus",
    "OGG Vorbis (.ogg)": "ogg",
    "WMA (.wma)": "wma",
    ORIGINAL_FORMAT_LABEL: None,
}
DEFAULT_OUTPUT_FORMAT_LABEL = "MP3 (.mp3)"


class _QueueLogHandler(logging.Handler):
    """Send worker-thread log messages to the Tk main thread."""

    def __init__(self, event_queue: queue.Queue):
        super().__init__()
        self.event_queue = event_queue
        self.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.event_queue.put(("log", self.format(record)))
        except Exception:
            self.handleError(record)


class DecryptApp:
    """Small GUI for selecting encrypted files and an output directory."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("QQ Music Toolkit - 文件解密")
        self.root.geometry("780x570")
        self.root.minsize(660, 470)

        self.files: list[str] = []
        self.output_dir = ""
        self.running = False
        self.event_queue: queue.Queue = queue.Queue()

        self.file_count_var = tk.StringVar(value="已选择 0 个文件")
        self.output_var = tk.StringVar(value="")
        self.output_format_var = tk.StringVar(value=DEFAULT_OUTPUT_FORMAT_LABEL)
        self.status_var = tk.StringVar(value="请先选择加密文件和保存目录")

        self._build_ui()

        self.log_handler = _QueueLogHandler(self.event_queue)
        self.decrypt_logger = logging.getLogger("func.decrypt")
        self.decrypt_logger.setLevel(logging.INFO)
        self.decrypt_logger.addHandler(self.log_handler)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll_events)

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=16)
        container.pack(fill=tk.BOTH, expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(2, weight=1)
        container.rowconfigure(7, weight=1)

        ttk.Label(
            container,
            text="QQ 音乐加密文件解密",
            font=("Microsoft YaHei UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            container,
            text="支持 .mflac 和 .mgg；解密前请启动并登录 QQ 音乐 Windows 客户端。",
        ).grid(row=1, column=0, sticky="w", pady=(3, 10))

        files_frame = ttk.LabelFrame(container, text="1. 选择要解密的文件", padding=10)
        files_frame.grid(row=2, column=0, sticky="nsew")
        files_frame.columnconfigure(0, weight=1)
        files_frame.rowconfigure(1, weight=1)

        file_toolbar = ttk.Frame(files_frame)
        file_toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.select_button = ttk.Button(
            file_toolbar, text="选择文件…", command=self._choose_files
        )
        self.select_button.pack(side=tk.LEFT)
        self.remove_button = ttk.Button(
            file_toolbar, text="移除选中", command=self._remove_selected
        )
        self.remove_button.pack(side=tk.LEFT, padx=(8, 0))
        self.clear_button = ttk.Button(
            file_toolbar, text="清空", command=self._clear_files
        )
        self.clear_button.pack(side=tk.LEFT, padx=(8, 0))
        ttk.Label(file_toolbar, textvariable=self.file_count_var).pack(side=tk.RIGHT)

        self.file_list = tk.Listbox(files_frame, selectmode=tk.EXTENDED)
        self.file_list.grid(row=1, column=0, sticky="nsew")
        file_scroll = ttk.Scrollbar(
            files_frame, orient=tk.VERTICAL, command=self.file_list.yview
        )
        file_scroll.grid(row=1, column=1, sticky="ns")
        self.file_list.configure(yscrollcommand=file_scroll.set)

        output_frame = ttk.LabelFrame(container, text="2. 选择保存目录", padding=10)
        output_frame.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        output_frame.columnconfigure(0, weight=1)
        ttk.Entry(output_frame, textvariable=self.output_var, state="readonly").grid(
            row=0, column=0, sticky="ew", padx=(0, 8)
        )
        self.output_button = ttk.Button(
            output_frame, text="选择目录…", command=self._choose_output_dir
        )
        self.output_button.grid(row=0, column=1)
        ttk.Label(
            output_frame,
            text="遇到已存在或同名的目标文件时会安全跳过，不会覆盖。",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))

        format_frame = ttk.LabelFrame(container, text="3. 选择输出格式", padding=10)
        format_frame.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        ttk.Label(format_frame, text="输出格式：").pack(side=tk.LEFT)
        self.format_combo = ttk.Combobox(
            format_frame,
            textvariable=self.output_format_var,
            values=tuple(OUTPUT_FORMAT_OPTIONS),
            state="readonly",
            width=22,
        )
        self.format_combo.pack(side=tk.LEFT)
        ttk.Label(
            format_frame,
            text="选择 MP3 或其他转换格式时需要 ffmpeg。",
        ).pack(side=tk.LEFT, padx=(12, 0))

        action_frame = ttk.Frame(container)
        action_frame.grid(row=5, column=0, sticky="ew", pady=12)
        action_frame.columnconfigure(0, weight=1)
        ttk.Label(action_frame, textvariable=self.status_var).grid(row=0, column=0, sticky="w")
        self.start_button = ttk.Button(
            action_frame, text="开始解密", command=self._start_decrypt
        )
        self.start_button.grid(row=0, column=1, padx=(12, 0))

        ttk.Label(container, text="运行记录").grid(row=6, column=0, sticky="w")
        log_frame = ttk.Frame(container)
        log_frame.grid(row=7, column=0, sticky="nsew", pady=(5, 0))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(log_frame, height=8, wrap=tk.WORD, state=tk.DISABLED)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        log_scroll = ttk.Scrollbar(
            log_frame, orient=tk.VERTICAL, command=self.log_text.yview
        )
        log_scroll.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=log_scroll.set)

    def _choose_files(self) -> None:
        selected = filedialog.askopenfilenames(
            parent=self.root,
            title="选择 QQ 音乐加密文件",
            filetypes=(
                ("QQ 音乐加密文件", "*.mflac *.mgg"),
                ("MFLAC 文件", "*.mflac"),
                ("MGG 文件", "*.mgg"),
            ),
        )
        if not selected:
            self.status_var.set("已取消文件选择")
            return

        known_paths = {os.path.normcase(path) for path in self.files}
        added = 0
        for selected_path in selected:
            path = os.path.abspath(selected_path)
            if os.path.splitext(path)[1].lower() not in ENCRYPTED_EXTENSIONS:
                continue
            key = os.path.normcase(path)
            if key not in known_paths:
                self.files.append(path)
                known_paths.add(key)
                added += 1

        self._refresh_file_list()
        self.status_var.set(f"新增 {added} 个文件")

    def _remove_selected(self) -> None:
        selected_indices = list(self.file_list.curselection())
        for index in reversed(selected_indices):
            del self.files[index]
        self._refresh_file_list()
        if selected_indices:
            self.status_var.set(f"已移除 {len(selected_indices)} 个文件")

    def _clear_files(self) -> None:
        self.files.clear()
        self._refresh_file_list()
        self.status_var.set("已清空文件列表")

    def _refresh_file_list(self) -> None:
        self.file_list.delete(0, tk.END)
        for path in self.files:
            self.file_list.insert(tk.END, path)
        self.file_count_var.set(f"已选择 {len(self.files)} 个文件")

    def _choose_output_dir(self) -> None:
        selected = filedialog.askdirectory(
            parent=self.root,
            title="选择解密文件的保存目录",
            mustexist=True,
        )
        if not selected:
            self.status_var.set("已取消目录选择")
            return
        self.output_dir = os.path.abspath(selected)
        self.output_var.set(self.output_dir)
        self.status_var.set("已选择保存目录")

    def _start_decrypt(self) -> None:
        if self.running:
            return
        if not self.files:
            messagebox.showwarning("缺少文件", "请先选择至少一个 .mflac 或 .mgg 文件。")
            return
        if not self.output_dir:
            messagebox.showwarning("缺少保存目录", "请先选择解密文件的保存目录。")
            return
        if not os.path.isdir(self.output_dir):
            messagebox.showerror("保存目录无效", "所选保存目录已不存在，请重新选择。")
            return

        missing = [path for path in self.files if not os.path.isfile(path)]
        if missing:
            messagebox.showerror(
                "源文件无效",
                f"有 {len(missing)} 个文件已不存在，请移除后重试。\n\n{missing[0]}",
            )
            return

        self.running = True
        self._set_controls_enabled(False)
        self.status_var.set("正在解密，请勿关闭窗口…")
        selected_format = self.output_format_var.get()
        output_format = OUTPUT_FORMAT_OPTIONS[selected_format]
        format_description = output_format.upper() if output_format else ORIGINAL_FORMAT_LABEL
        self._append_log(f"开始处理所选文件，输出格式：{format_description}。")
        worker = threading.Thread(
            target=self._decrypt_worker,
            args=(tuple(self.files), self.output_dir, output_format),
            daemon=True,
        )
        worker.start()

    def _decrypt_worker(
        self,
        files: tuple[str, ...],
        output_dir: str,
        output_format: str | None,
    ) -> None:
        try:
            result = run_decrypt_files(
                files,
                output_dir=output_dir,
                output_format=output_format,
            )
        except Exception as exc:
            result = OperationResult(fail_count=1, details=[f"未预期错误: {exc}"])
            self.event_queue.put(("log", f"未预期错误: {exc}"))
        self.event_queue.put(("done", result))

    def _poll_events(self) -> None:
        try:
            while True:
                event_type, payload = self.event_queue.get_nowait()
                if event_type == "log":
                    self._append_log(payload)
                elif event_type == "done":
                    self._finish_decrypt(payload)
        except queue.Empty:
            pass
        if self.root.winfo_exists():
            self.root.after(100, self._poll_events)

    def _finish_decrypt(self, result: OperationResult) -> None:
        self.running = False
        self._set_controls_enabled(True)
        summary = result.summary()
        self.status_var.set(f"处理完成：{summary}")

        message = f"处理完成：{summary}"
        if result.details:
            message += "\n\n" + "\n".join(result.details[-5:])

        if result.fail_count:
            messagebox.showwarning("解密完成（有失败）", message)
        elif result.skip_count:
            messagebox.showwarning("解密完成（有跳过）", message)
        else:
            messagebox.showinfo("解密完成", message)

    def _set_controls_enabled(self, enabled: bool) -> None:
        state = tk.NORMAL if enabled else tk.DISABLED
        for button in (
            self.select_button,
            self.remove_button,
            self.clear_button,
            self.output_button,
            self.start_button,
        ):
            button.configure(state=state)
        self.format_combo.configure(state="readonly" if enabled else tk.DISABLED)

    def _append_log(self, message: str) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _on_close(self) -> None:
        if self.running:
            messagebox.showwarning("正在解密", "解密任务完成前请勿关闭窗口。")
            return
        self.decrypt_logger.removeHandler(self.log_handler)
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    DecryptApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
