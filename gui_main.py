# -*- coding: utf-8 -*-
"""QQ Music Toolkit - Windows Tkinter GUI entry point."""
import logging
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from func.config import (
    CONVERT_INPUT_EXTENSIONS,
    DEFAULT_DOWNLOAD_DIR,
    ENCRYPTED_EXTENSIONS,
    OperationResult,
)
from func.convert import run_convert_files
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
GUI_INPUT_EXTENSIONS = ENCRYPTED_EXTENSIONS | CONVERT_INPUT_EXTENSIONS


def get_auto_search_roots() -> list[str]:
    """Return likely QQ Music download locations without scanning whole drives."""
    home_dir = os.path.expanduser("~")
    music_dir = os.path.join(home_dir, "Music")
    downloads_dir = os.path.join(home_dir, "Downloads")
    roots = [
        DEFAULT_DOWNLOAD_DIR,
        music_dir,
        downloads_dir,
        os.path.join(home_dir, "Documents", "QQMusic"),
    ]

    # Check a few conventional folders on the user's and application's drives.
    drives = {
        os.path.splitdrive(home_dir)[0],
        os.path.splitdrive(os.path.abspath(__file__))[0],
    }
    for drive in drives:
        if not drive:
            continue
        roots.extend(
            [
                os.path.join(drive + os.sep, "VipSongsDownload"),
                os.path.join(drive + os.sep, "Music", "VipSongsDownload"),
                os.path.join(drive + os.sep, "QQMusic", "VipSongsDownload"),
            ]
        )

    unique_roots = []
    seen = set()
    for root_path in roots:
        absolute_path = os.path.abspath(root_path)
        key = os.path.normcase(absolute_path)
        if key not in seen and os.path.isdir(absolute_path):
            seen.add(key)
            unique_roots.append(absolute_path)
    return unique_roots


def discover_supported_files(search_roots: list[str] | None = None) -> list[str]:
    """Find supported QQ Music downloads beneath safe, targeted search roots."""
    roots = search_roots if search_roots is not None else get_auto_search_roots()
    found_files = []
    seen_files = set()
    for root_path in roots:
        if not os.path.isdir(root_path):
            continue
        for current_dir, _, file_names in os.walk(root_path):
            for file_name in file_names:
                if os.path.splitext(file_name)[1].lower() not in GUI_INPUT_EXTENSIONS:
                    continue
                file_path = os.path.abspath(os.path.join(current_dir, file_name))
                key = os.path.normcase(file_path)
                if key not in seen_files:
                    seen_files.add(key)
                    found_files.append(file_path)
    return sorted(found_files, key=os.path.normcase)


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
    """GUI for decrypting encrypted downloads and converting regular audio."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("QQ Music Toolkit - 解密与格式转换")
        self.root.geometry("780x570")
        self.root.minsize(660, 470)

        self.files: list[str] = []
        self.output_dir = ""
        self.running = False
        self.busy_action = ""
        self.event_queue: queue.Queue = queue.Queue()

        self.file_count_var = tk.StringVar(value="已选择 0 个文件")
        self.output_var = tk.StringVar(value="")
        self.output_format_var = tk.StringVar(value=DEFAULT_OUTPUT_FORMAT_LABEL)
        self.status_var = tk.StringVar(value="请先选择音频文件和保存目录")

        self._build_ui()

        self.log_handler = _QueueLogHandler(self.event_queue)
        self.operation_loggers = [
            logging.getLogger("func.decrypt"),
            logging.getLogger("func.convert"),
        ]
        for operation_logger in self.operation_loggers:
            operation_logger.setLevel(logging.INFO)
            operation_logger.addHandler(self.log_handler)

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
            text="QQ 音乐文件解密与格式转换",
            font=("Microsoft YaHei UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            container,
            text="加密文件可解密转换；普通 FLAC 等音频可直接转换。",
        ).grid(row=1, column=0, sticky="w", pady=(3, 10))

        files_frame = ttk.LabelFrame(container, text="1. 选择要处理的文件", padding=10)
        files_frame.grid(row=2, column=0, sticky="nsew")
        files_frame.columnconfigure(0, weight=1)
        files_frame.rowconfigure(1, weight=1)

        file_toolbar = ttk.Frame(files_frame)
        file_toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.select_button = ttk.Button(
            file_toolbar, text="选择文件…", command=self._choose_files
        )
        self.select_button.pack(side=tk.LEFT)
        self.auto_find_button = ttk.Button(
            file_toolbar, text="自动查找", command=self._start_auto_search
        )
        self.auto_find_button.pack(side=tk.LEFT, padx=(8, 0))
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
            action_frame, text="开始处理", command=self._start_decrypt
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
            title="选择 QQ 音乐下载文件",
            filetypes=(
                (
                    "支持的音频文件",
                    "*.mflac *.mgg *.flac *.ogg *.mp3 *.wav *.m4a *.aac *.opus *.wma",
                ),
                ("QQ 音乐加密文件", "*.mflac *.mgg"),
                ("MFLAC 文件", "*.mflac"),
                ("MGG 文件", "*.mgg"),
                ("FLAC 文件", "*.flac"),
                ("常用音频文件", "*.ogg *.mp3 *.wav *.m4a *.aac *.opus *.wma"),
            ),
        )
        if not selected:
            self.status_var.set("已取消文件选择")
            return

        known_paths = {os.path.normcase(path) for path in self.files}
        added = 0
        for selected_path in selected:
            path = os.path.abspath(selected_path)
            if os.path.splitext(path)[1].lower() not in GUI_INPUT_EXTENSIONS:
                continue
            key = os.path.normcase(path)
            if key not in known_paths:
                self.files.append(path)
                known_paths.add(key)
                added += 1

        self._refresh_file_list()
        self.status_var.set(f"新增 {added} 个文件")

    def _start_auto_search(self) -> None:
        if self.running:
            return
        self.running = True
        self.busy_action = "search"
        self._set_controls_enabled(False)
        self.status_var.set("正在查找 QQ 音乐下载文件…")
        self._append_log("开始扫描 QQ 音乐常见下载目录。")
        threading.Thread(target=self._auto_search_worker, daemon=True).start()

    def _auto_search_worker(self) -> None:
        try:
            files = discover_supported_files()
            self.event_queue.put(("search_done", (files, None)))
        except Exception as exc:
            self.event_queue.put(("search_done", ([], str(exc))))

    def _finish_auto_search(self, files: list[str], error: str | None) -> None:
        self.running = False
        self.busy_action = ""
        self._set_controls_enabled(True)
        if error:
            self.status_var.set("自动查找失败，可改用手动选择")
            messagebox.showwarning("自动查找失败", f"{error}\n\n请改用“选择文件…”按钮。")
            return

        known_paths = {os.path.normcase(path) for path in self.files}
        added = 0
        for path in files:
            key = os.path.normcase(path)
            if key not in known_paths:
                self.files.append(path)
                known_paths.add(key)
                added += 1
        self._refresh_file_list()

        if files:
            self.status_var.set(f"自动找到 {len(files)} 个文件，新增 {added} 个")
            self._append_log(f"自动查找完成：找到 {len(files)} 个，新增 {added} 个。")
            messagebox.showinfo(
                "自动查找完成",
                f"找到 {len(files)} 个支持的音频文件，已新增 {added} 个到列表。",
            )
        else:
            self.status_var.set("常见目录中未找到文件，请手动选择")
            self._append_log("常见下载目录中未找到支持的音频文件。")
            messagebox.showinfo(
                "未找到文件",
                "QQ 音乐常见下载目录中未找到支持的音频文件。\n\n"
                "如果你修改过下载位置，请点击“选择文件…”手动选择。",
            )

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
            title="选择处理后文件的保存目录",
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
            messagebox.showwarning("缺少文件", "请先选择至少一个支持的音频文件。")
            return
        if not self.output_dir:
            messagebox.showwarning("缺少保存目录", "请先选择处理后文件的保存目录。")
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
        self.busy_action = "decrypt"
        self._set_controls_enabled(False)
        self.status_var.set("正在处理，请勿关闭窗口…")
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
            encrypted_files = tuple(
                path
                for path in files
                if os.path.splitext(path)[1].lower() in ENCRYPTED_EXTENSIONS
            )
            regular_files = tuple(path for path in files if path not in encrypted_files)
            result = OperationResult()

            if encrypted_files:
                encrypted_result = run_decrypt_files(
                    encrypted_files,
                    output_dir=output_dir,
                    output_format=output_format,
                )
                self._merge_results(result, encrypted_result)

            if regular_files:
                if output_format is None:
                    for path in regular_files:
                        result.skip_count += 1
                        result.details.append(
                            f"普通音频无需解密，保持原格式时已跳过: {path}"
                        )
                else:
                    conversion_result = run_convert_files(
                        regular_files,
                        output_dir=output_dir,
                        output_format=output_format,
                    )
                    self._merge_results(result, conversion_result)
        except Exception as exc:
            result = OperationResult(fail_count=1, details=[f"未预期错误: {exc}"])
            self.event_queue.put(("log", f"未预期错误: {exc}"))
        self.event_queue.put(("done", result))

    @staticmethod
    def _merge_results(target: OperationResult, source: OperationResult) -> None:
        target.success_count += source.success_count
        target.fail_count += source.fail_count
        target.skip_count += source.skip_count
        target.deleted_count += source.deleted_count
        target.error_count += source.error_count
        target.details.extend(source.details)

    def _poll_events(self) -> None:
        try:
            while True:
                event_type, payload = self.event_queue.get_nowait()
                if event_type == "log":
                    self._append_log(payload)
                elif event_type == "search_done":
                    files, error = payload
                    self._finish_auto_search(files, error)
                elif event_type == "done":
                    self._finish_decrypt(payload)
        except queue.Empty:
            pass
        if self.root.winfo_exists():
            self.root.after(100, self._poll_events)

    def _finish_decrypt(self, result: OperationResult) -> None:
        self.running = False
        self.busy_action = ""
        self._set_controls_enabled(True)
        summary = result.summary()
        self.status_var.set(f"处理完成：{summary}")

        message = f"处理完成：{summary}"
        if result.details:
            message += "\n\n" + "\n".join(result.details[-5:])

        if result.fail_count:
            messagebox.showwarning("处理完成（有失败）", message)
        elif result.skip_count:
            messagebox.showwarning("处理完成（有跳过）", message)
        else:
            messagebox.showinfo("处理完成", message)

    def _set_controls_enabled(self, enabled: bool) -> None:
        state = tk.NORMAL if enabled else tk.DISABLED
        for button in (
            self.select_button,
            self.auto_find_button,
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
            action_name = "自动查找" if self.busy_action == "search" else "处理"
            messagebox.showwarning("任务正在进行", f"{action_name}完成前请勿关闭窗口。")
            return
        for operation_logger in self.operation_loggers:
            operation_logger.removeHandler(self.log_handler)
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    DecryptApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
