# main.py
# Source & GUI GCD-LCM Machine Helper

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import winsound
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import serial
from PIL import Image, ImageOps, UnidentifiedImageError
from serial.tools import list_ports

from app_core import (
    InputSet,
    ResultFrameParser,
    calculate_gcd_lcm,
    encode_input_set,
    format_batch_result_row,
    load_input_sets,
    validate_number,
)


APP_TITLE = "GCD-LCM Machine Helper"
BAUD_RATES = ("9600", "38400", "115200", "921600")
SERIAL_POLL_INTERVAL_MS = 1
ALGORITHMS = ("ASCII", "Binary")
NO_PORTS = "(No COM Ports)"


def asset_path(filename: str) -> Path:
    bundle_root = Path(
        getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)
    )
    return bundle_root / "assets" / filename


# Main Window
class GcdLcmApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.iconbitmap(str(asset_path("app.ico")))
        self.geometry("800x780")
        self.minsize(800, 780)
        self.configure(background="#c8c8c8")

        self.bit_size = 16
        self.port: serial.Serial | None = None
        self.serial_rx_queue: queue.Queue[bytes | Exception] = queue.Queue()
        self.serial_reader_stop: threading.Event | None = None
        self.serial_reader_thread: threading.Thread | None = None
        self.serial_read_lock = threading.Lock()
        self.opened_port_name = ""
        self.busy = False
        self.batch_mode = False
        self.batch_inputs: list[InputSet] = []
        self.batch_index = 0
        self.batch_gcd = 0
        self.expected_gcd = 0
        self.expected_lcm = 0
        self.batch_output = None
        self.batch_output_path = ""
        self.response_algorithm = ""
        self.response_bit_size = 16
        self.response_started_at = 0.0
        self.frame_parser = ResultFrameParser(16)
        self.port_labels: dict[str, str] = {}
        self._splash_source: Image.Image | None = None
        self._splash_photo: tk.PhotoImage | None = None
        self._splash_resize_job: str | None = None
        self._last_splash_size = (0, 0)
        self._config_dir = self._get_config_dir()
        self._settings_path = self._config_dir / "settings.json"
        self._settings = self._read_settings()

        self.status_var = tk.StringVar(value="Idle")
        self._build_menu()
        self._build_ui()
        self._restore_splash()
        self._refresh_ports()
        self.after(SERIAL_POLL_INTERVAL_MS, self._poll_serial)
        self.after(1000, self._periodic_port_refresh)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # Config

    @staticmethod
    def _get_config_dir() -> Path:
        app_data = os.environ.get("APPDATA")
        base = Path(app_data) if app_data else Path.home() / "AppData" / "Roaming"
        return base / APP_TITLE

    def _read_settings(self) -> dict[str, str]:
        try:
            with self._settings_path.open("r", encoding="utf-8") as settings_file:
                settings = json.load(settings_file)
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError) as error:
            self.after_idle(
                lambda error=error: self._log(f"[ERR]: Could not read settings: {error}")
            )
            return {}
        return settings if isinstance(settings, dict) else {}

    def _save_settings(self) -> bool:
        try:
            self._config_dir.mkdir(parents=True, exist_ok=True)
            temporary_path = self._settings_path.with_suffix(".tmp")
            with temporary_path.open("w", encoding="utf-8") as settings_file:
                json.dump(self._settings, settings_file, indent=2)
                settings_file.flush()
                os.fsync(settings_file.fileno())
            temporary_path.replace(self._settings_path)
        except OSError as error:
            self._log(f"[ERR]: Could not save settings: {error}")
            return False
        return True

    # Menu Bar

    def _build_menu(self) -> None:
        menu_bar = tk.Menu(self)
        options = tk.Menu(menu_bar, tearoff=False)
        number_size = tk.Menu(options, tearoff=False)
        self.number_size_var = tk.IntVar(value=16)
        number_size.add_radiobutton(
            label="16-bit", variable=self.number_size_var, value=16,
            command=lambda: self._set_bit_size(16),
        )
        number_size.add_radiobutton(
            label="32-bit", variable=self.number_size_var, value=32,
            command=lambda: self._set_bit_size(32),
        )
        options.add_cascade(label="Number Size", menu=number_size)
        options.add_command(label="Change splash image...", command=self._change_splash)
        menu_bar.add_cascade(label="Options", menu=options)
        about = tk.Menu(menu_bar, tearoff=False)
        about.add_command(
            label="About",
            command=self._show_about,
        )
        menu_bar.add_cascade(label="About", menu=about)
        self.configure(menu=menu_bar)

    # Main UI

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.splash_label = tk.Label(
            self, background="#c8c8c8", relief=tk.RAISED, borderwidth=4
        )
        self.splash_label.grid(row=0, column=0, sticky="ew")
        self.splash_label.bind("<Configure>", self._on_splash_resize)

        body = tk.Frame(self, background="#c8c8c8", relief=tk.RAISED, borderwidth=4)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(3, weight=1)

        # Title

        title_box = tk.Frame(
            body,
            background="#c8c8c8",
            relief=tk.RAISED,
            borderwidth=3,
            cursor="hand2",
        )
        self.title_box = title_box
        title_box.grid(row=0, column=0, pady=(6, 0))
        title_main = tk.Label(
            title_box,
            text=APP_TITLE,
            background="#c8c8c8",
            foreground="#141414",
            font=("Arial", 18, "bold", "italic"),
            cursor="hand2",
        )
        self.title_main = title_main
        title_main.pack(padx=24, pady=(6, 0))
        title_sub = tk.Label(
            title_box,
            text="Kelompok 8",
            background="#c8c8c8",
            foreground="#464646",
            font=("Arial", 11, "italic"),
            cursor="hand2",
        )
        self.title_sub = title_sub
        title_sub.pack(padx=24, pady=(2, 6))
        self._title_pressed = False
        for widget in (title_box, title_main, title_sub):
            widget.bind("<ButtonPress-1>", self._press_title_box)
        self.bind_all("<ButtonRelease-1>", self._release_title_box, add="+")

        # Settings / Konfigurasi

        config_row = tk.Frame(body, background="#c8c8c8")
        config_row.grid(row=1, column=0, sticky="ew", padx=20, pady=(16, 0))
        for column in range(3):
            config_row.columnconfigure(column, weight=1)

        port_column = self._config_column(config_row, "COM Port:", 0)
        port_row = tk.Frame(port_column, background="#c8c8c8")
        port_row.pack(fill="x")
        self.port_var = tk.StringVar()
        self.port_choice = ttk.Combobox(
            port_row, textvariable=self.port_var, state="readonly", width=20
        )
        self.port_choice.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.port_choice.bind("<<ComboboxSelected>>", self._on_port_selected)
        ttk.Button(port_row, text="Refresh", command=self._refresh_ports).pack(
            side="left", padx=(0, 4)
        )
        self.toggle_port_button = ttk.Button(
            port_row, text="Open", command=self._toggle_port
        )
        self.toggle_port_button.pack(side="left")

        baud_column = self._config_column(config_row, "Baud Rate:", 1)
        self.baud_var = tk.StringVar(value="115200")
        baud_choice = ttk.Combobox(
            baud_column, textvariable=self.baud_var, values=BAUD_RATES,
            state="readonly", width=14,
        )
        baud_choice.pack(fill="x")
        baud_choice.bind("<<ComboboxSelected>>", self._on_baud_selected)

        algo_column = self._config_column(config_row, "Algorithm:", 2)
        self.algo_var = tk.StringVar(value="Binary")
        algo_choice = ttk.Combobox(
            algo_column, textvariable=self.algo_var, values=ALGORITHMS,
            state="readonly", width=14,
        )
        algo_choice.pack(fill="x")
        algo_choice.bind(
            "<<ComboboxSelected>>",
            lambda _event: self._log(f"[LOG]: Algorithm set to {self.algo_var.get()}"),
        )

        # Kolom Input

        content = tk.Frame(body, background="#c8c8c8")
        content.grid(row=3, column=0, sticky="nsew", padx=16, pady=(16, 12))
        content.columnconfigure(0, weight=1, uniform="content")
        content.columnconfigure(1, weight=1, uniform="content")
        content.rowconfigure(0, weight=1)
        inputs = tk.Frame(content, background="#c8c8c8")
        inputs.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        inputs.columnconfigure(1, weight=1)
        self.input_vars: dict[str, tk.StringVar] = {}
        self.input_error_labels: dict[str, tk.Label] = {}
        self._input_entries: list[ttk.Entry] = []
        for row, name in enumerate(("A", "B", "C")):
            tk.Label(
                inputs, text=name, background="#c8c8c8", width=2,
                font=("Arial", 11, "bold"),
            ).grid(row=row * 2, column=0, padx=(0, 8), sticky="w")
            value = tk.StringVar()
            self.input_vars[name] = value
            entry = ttk.Entry(inputs, textvariable=value, width=16)
            entry.grid(row=row * 2, column=1, sticky="ew")
            self._input_entries.append(entry)
            error_label = tk.Label(
                inputs, text="", background="#c8c8c8", foreground="#be0000",
                font=("Arial", 8, "italic"), anchor="w", width=25,
            )
            error_label.grid(row=row * 2, column=2, padx=(8, 0), sticky="w")
            self.input_error_labels[name] = error_label
            value.trace_add("write", lambda *_args, key=name: self._validate_entry(key))
            if row < 2:
                tk.Frame(inputs, height=10, background="#c8c8c8").grid(
                    row=row * 2 + 1, column=0
                )

        self.start_error = tk.Label(
            inputs, text="", background="#c8c8c8", foreground="#c80000",
            font=("Arial", 9, "bold"),
        )
        self.start_error.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(6, 4))

        # Tombol start/reset

        buttons = tk.Frame(inputs, background="#c8c8c8")
        buttons.grid(row=7, column=0, columnspan=3, sticky="ew")
        for column in range(2):
            buttons.columnconfigure(column, weight=1)
        button_style = ttk.Style(self)
        button_style.configure("Bold.TButton", font=("Arial", 10, "bold"))
        self.start_button = ttk.Button(
            buttons, text="START", command=self._start, style="Bold.TButton"
        )
        self.start_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(
            buttons, text="RESET", command=self._reset, style="Bold.TButton"
        ).grid(
            row=0, column=1, sticky="ew"
        )

        # Checkbox

        self.use_file_var = tk.BooleanVar(value=False)
        self.tx_delay_var = tk.BooleanVar(value=False)
        input_options = tk.Frame(inputs, background="#c8c8c8")
        input_options.grid(row=8, column=0, columnspan=3, sticky="w", pady=(10, 4))
        tk.Checkbutton(
            input_options,
            text="Use file",
            variable=self.use_file_var,
            command=self._toggle_file_input,
            background="#c8c8c8",
            activebackground="#c8c8c8",
            selectcolor="#c8c8c8",
            borderwidth=0,
            highlightthickness=0,
            anchor="w",
        ).pack(side="left")
        tk.Checkbutton(
            input_options,
            text="[DEBUG] TX delay",
            variable=self.tx_delay_var,
            background="#c8c8c8",
            activebackground="#c8c8c8",
            selectcolor="#c8c8c8",
            borderwidth=0,
            highlightthickness=0,
            anchor="w",
        ).pack(side="right", padx=(124, 0))
        file_row = tk.Frame(inputs, background="#c8c8c8")
        file_row.grid(row=9, column=0, columnspan=3, sticky="ew")
        file_row.columnconfigure(0, weight=1)
        self.file_path_var = tk.StringVar()

        # File Browser

        ttk.Entry(file_row, textvariable=self.file_path_var).grid(
            row=0, column=0, sticky="ew"
        )
        ttk.Button(file_row, text="Browse...", command=self._choose_input_file).grid(
            row=0, column=1, padx=(4, 0)
        )

        # Box Results & Verifikasi

        results = tk.Frame(inputs, background="#c8c8c8")
        results.grid(row=10, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        results.columnconfigure(0, weight=1)
        results.columnconfigure(1, weight=1)
        self.gcd_var = tk.StringVar()
        self.lcm_var = tk.StringVar()
        self.verify_gcd_var = tk.StringVar()
        self.verify_lcm_var = tk.StringVar()
        for column, name, variable, verify_name, verify_variable in (
            (0, "GCD:", self.gcd_var, "Verify GCD:", self.verify_gcd_var),
            (1, "LCM:", self.lcm_var, "Verify LCM:", self.verify_lcm_var),
        ):
            result_column = tk.Frame(results, background="#c8c8c8")
            result_column.grid(row=0, column=column, sticky="ew", padx=(0, 10) if column == 0 else 0)
            tk.Label(
                result_column, text=name, background="#c8c8c8",
                font=("Arial", 9, "bold"),
            ).pack(anchor="w", pady=(0, 3))
            ttk.Entry(result_column, textvariable=variable, state="readonly").pack(fill="x")
            tk.Label(
                result_column, text=verify_name, background="#c8c8c8",
                font=("Arial", 9, "bold"),
            ).pack(anchor="w", pady=(6, 3))
            ttk.Entry(
                result_column, textvariable=verify_variable, state="readonly"
            ).pack(fill="x")

        # Logbox

        logs = tk.Frame(content, background="#c8c8c8")
        logs.grid(row=0, column=1, sticky="nsew")
        logs.rowconfigure(1, weight=1)
        logs.columnconfigure(0, weight=1)
        tk.Label(
            logs, text="Logs:", background="#c8c8c8", font=("Arial", 9, "bold")
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))
        log_frame = tk.Frame(logs)
        log_frame.grid(row=1, column=0, sticky="nsew")
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)
        self.log_text = tk.Text(
            log_frame, state="disabled", wrap="none", font=("Consolas", 9),
            background="#f8f8f8",
        )
        self.log_text.grid(row=0, column=0, sticky="nsew")
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        log_scroll.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=log_scroll.set)

        # Statusbox

        tk.Label(
            self, textvariable=self.status_var, anchor="w",
            background="#e8e8e8", relief=tk.SUNKEN, padx=6,
        ).grid(row=2, column=0, sticky="ew")

    @staticmethod
    def _config_column(parent: tk.Widget, label: str, column: int) -> tk.Frame:
        frame = tk.Frame(parent, background="#c8c8c8")
        frame.grid(row=0, column=column, sticky="ew", padx=(0, 14) if column < 2 else 0)
        tk.Label(
            frame, text=label, background="#c8c8c8", font=("Arial", 9, "bold")
        ).pack(anchor="center", pady=(0, 4))
        return frame

    # Pemanis

    def _show_about(self) -> None:
        audio_path = asset_path("audio.wav")
        try:
            winsound.PlaySound(
                str(audio_path), winsound.SND_FILENAME | winsound.SND_ASYNC
            )
        except (OSError, RuntimeError) as error:
            self._log(f"[ERR]: Could not play About sound: {error}")

        popup = tk.Toplevel(self)
        popup.title("About")
        popup.iconbitmap(str(asset_path("app.ico")))
        popup.transient(self)
        popup.configure(background="#c8c8c8")
        popup.resizable(False, False)

        content = tk.Frame(popup, background="#C8C8C8", padx=18, pady=18)
        content.pack(fill="both", expand=True)
        title_box = tk.Frame(
            content, background="#c8c8c8", relief=tk.RAISED, borderwidth=3
        )
        title_box.pack(padx=10, pady=(4, 14))
        tk.Label(
            title_box,
            text=APP_TITLE,
            background="#c8c8c8",
            foreground="#141414",
            font=("Arial", 10, "bold", "italic"),
        ).pack(padx=24, pady=6)
        tk.Label(
            content,
            text=(
                "Made for EL2002 Final Project\n"
                '"KPK & FPB 3 Angka di FPGA"\n\n'
                "by Kelompok 8\n"
                "13225006 Justin Ignatius Lim\n"
                "13225016 Christo Christantyo Wibowo\n"
                "13225027 Tibyan Kalam Haq\n\n"
                "Last Updated 14 December 2026"
            ),
            background="#C8C8C8",
            foreground="#141414",
            justify="center",
            wraplength=440,
            font=("Arial", 10, "bold"),
        ).pack(padx=10, pady=(4, 14))

        def close_popup() -> None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except (OSError, RuntimeError) as error:
                self._log(f"[ERR]: Could not stop About sound: {error}")
            popup.destroy()

        ttk.Button(content, text="Ok...", command=close_popup).pack()
        popup.protocol("WM_DELETE_WINDOW", close_popup)
        popup.bind("<Escape>", lambda _event: close_popup())
        popup.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - popup.winfo_width()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - popup.winfo_height()) // 2
        popup.geometry(f"+{max(0, x)}+{max(0, y)}")
        popup.grab_set()
        popup.focus_set()
        popup.wait_window()

    def _press_title_box(self, _event: tk.Event) -> None:
        self._title_pressed = True
        self.title_box.configure(relief=tk.SUNKEN)
        self.title_main.pack_configure(padx=(26, 22), pady=(8, 0))
        self.title_sub.pack_configure(padx=(26, 22), pady=(2, 4))

    def _release_title_box(self, event: tk.Event) -> None:
        if not self._title_pressed:
            return
        self._title_pressed = False
        self.title_box.configure(relief=tk.RAISED)
        self.title_main.pack_configure(padx=24, pady=(6, 0))
        self.title_sub.pack_configure(padx=24, pady=(2, 6))

        left = self.title_box.winfo_rootx()
        top = self.title_box.winfo_rooty()
        right = left + self.title_box.winfo_width()
        bottom = top + self.title_box.winfo_height()
        if left <= event.x_root < right and top <= event.y_root < bottom:
            self._show_about()

    def _restore_splash(self) -> None:
        configured_path = self._settings.get("SplashImage")
        if isinstance(configured_path, str) and configured_path:
            try:
                self._splash_source = Image.open(configured_path).convert("RGB")
            except (OSError, UnidentifiedImageError):
                self._log(
                    "[ERR]: The saved splash image could not be loaded; "
                    "the default image will be used."
                )
                self._settings.pop("SplashImage", None)
                self._save_settings()
        if self._splash_source is None:
            default_path = asset_path("HH.png")
            if default_path.is_file():
                try:
                    self._splash_source = Image.open(default_path).convert("RGB")
                except (OSError, UnidentifiedImageError) as error:
                    self._log(f"[ERR]: Could not load default splash image: {error}")
        self._render_splash()

    def _on_splash_resize(self, event: tk.Event) -> None:
        size = (event.width, event.height)
        if size == self._last_splash_size:
            return
        self._last_splash_size = size
        if self._splash_resize_job:
            self.after_cancel(self._splash_resize_job)
        self._splash_resize_job = self.after_idle(self._render_splash)

    def _render_splash(self) -> None:
        self._splash_resize_job = None
        source = self._splash_source
        width = self.splash_label.winfo_width() - 8
        if source is None or width < 1:
            return
        height = max(1, round(width * source.height / source.width))
        image = ImageOps.fit(source, (width, height), method=Image.Resampling.LANCZOS)
        photo = tk.PhotoImage(data=self._pil_png_data(image))
        self._splash_photo = photo
        self.splash_label.configure(image=photo, width=width, height=height)

    @staticmethod
    def _pil_png_data(image: Image.Image) -> str:
        import base64
        import io

        output = io.BytesIO()
        image.save(output, format="PNG")
        return base64.b64encode(output.getvalue()).decode("ascii")

    def _change_splash(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Choose splash image",
            filetypes=[
                ("Image files", "*.png *.jpg *.jpeg *.bmp *.gif"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        try:
            image = Image.open(path).convert("RGB")
        except (OSError, UnidentifiedImageError) as error:
            self._log(f"[ERR]: Could not load splash image: {path} ({error})")
            messagebox.showerror(
                "Invalid splash image",
                "The selected file could not be loaded as an image.",
                parent=self,
            )
            return
        self._splash_source = image
        self._render_splash()
        self._settings["SplashImage"] = path
        if self._save_settings():
            self._log(f"[LOG]: Splash image changed to {path}")

    # Logger

    def _log(self, message: str) -> None:
        if not hasattr(self, "log_text"):
            return
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_bit_size(self, bit_size: int) -> None:
        self.bit_size = bit_size
        self._validate_all_inputs()
        self._log(f"[LOG]: Number size changed to {bit_size} bits")

    def _validate_entry(self, name: str) -> None:
        if not hasattr(self, "input_error_labels"):
            return
        value = self.input_vars[name].get()
        error = validate_number(value, self.bit_size) if value.strip() else None
        self.input_error_labels[name].configure(text=error or "")

    # Cek input

    def _validate_all_inputs(self) -> None:
        for name in self.input_vars:
            self._validate_entry(name)

    # File browse

    def _choose_input_file(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Select input text file",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if path:
            self.file_path_var.set(path)

    # Cek port UART

    def _refresh_ports(self) -> None:
        current_label = self.port_var.get()
        try:
            ports = sorted(
                list_ports.comports(),
                key=lambda port: (
                    0,
                    int(port.device[3:]),
                ) if port.device.upper().startswith("COM")
                and port.device[3:].isdigit() else (1, port.device.casefold()),
            )
        except (OSError, serial.SerialException) as error:
            self._log(f"[ERR]: Could not enumerate serial ports: {error}")
            return

        self.port_labels = {}
        labels: list[str] = []
        for port in ports:
            description = port.description or ""
            label = f"{port.device} ({description})" if description else port.device
            labels.append(label)
            self.port_labels[label] = port.device
        if not labels:
            labels = [NO_PORTS]
        self.port_choice.configure(values=labels)

        if current_label in self.port_labels:
            self.port_var.set(current_label)
        else:
            self.port_var.set(labels[0])

        if self.port is not None and self.opened_port_name not in {
            port.device for port in ports
        }:
            self._log(f"[LOG]: COM port {self.opened_port_name} disconnected")
            self._close_port()

    # Auto refresh

    def _periodic_port_refresh(self) -> None:
        if not self.winfo_exists():
            return
        self._refresh_ports()
        self.after(1000, self._periodic_port_refresh)

    def _on_port_selected(self, _event: tk.Event) -> None:
        port_name = self.port_labels.get(self.port_var.get(), "")
        self._log(f"[LOG]: Selected COM port {port_name}")
        if self.port is not None and port_name.casefold() != self.opened_port_name.casefold():
            self._close_port()

    def _on_baud_selected(self, _event: tk.Event) -> None:
        baud_text = self.baud_var.get()
        self._log(f"[LOG]: Baud rate set to {baud_text}")
        if self.port is None:
            return
        try:
            self.port.baudrate = int(baud_text)
        except (ValueError, serial.SerialException, OSError) as error:
            self._log(f"[ERR]: Could not update baud rate: {error}")
            return
        self._log(f"[LOG]: Baud rate updated to {baud_text}")

    # Buka tutup port

    def _toggle_port(self) -> None:
        if self.port is not None:
            self._close_port()
            return
        port_name = self.port_labels.get(self.port_var.get())
        if not port_name:
            self._log("[ERR]: No COM port selected")
            return
        try:
            baud_rate = int(self.baud_var.get())
            self.port = serial.Serial(
                port=port_name,
                baudrate=baud_rate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=0.05,
                write_timeout=1,
            )
            self.port.dtr = True
            self.port.rts = True
            self._start_serial_reader(self.port)
        except (ValueError, serial.SerialException, OSError) as error:
            self.port = None
            self._log(f"[ERR]: Failed to open {port_name}: {error}")
            self.toggle_port_button.configure(text="Open")
            return
        self.opened_port_name = port_name
        self.toggle_port_button.configure(text="Close")
        self._log(f"[LOG]: Opened {port_name} at {baud_rate} baud")

    def _close_port(self) -> None:
        port = self.port
        if port is None:
            return
        if self.busy:
            self._log("[ERR]: Operation cancelled because the COM port was closed")
            self._stop_current_run("Error - COM port closed")
        if self.serial_reader_stop is not None:
            self.serial_reader_stop.set()
        self.port = None
        try:
            port.close()
        except (serial.SerialException, OSError) as error:
            self._log(f"[ERR]: Could not close {self.opened_port_name}: {error}")
        reader = self.serial_reader_thread
        if reader is not None and reader.is_alive():
            reader.join(timeout=0.2)
        self.serial_reader_stop = None
        self.serial_reader_thread = None
        self._clear_serial_rx_queue()
        self._log(f"[LOG]: Closed COM port {self.opened_port_name}")
        self.opened_port_name = ""
        self.toggle_port_button.configure(text="Open")

# Serial (ntahlah)

    def _start_serial_reader(self, port: serial.Serial) -> None:
        self._clear_serial_rx_queue()
        stop_event = threading.Event()
        reader = threading.Thread(
            target=self._serial_reader,
            args=(port, stop_event),
            name="serial-reader",
            daemon=True,
        )
        self.serial_reader_stop = stop_event
        self.serial_reader_thread = reader
        reader.start()

    def _serial_reader(
        self, port: serial.Serial, stop_event: threading.Event
    ) -> None:
        while not stop_event.is_set():
            try:
                with self.serial_read_lock:
                    data = port.read(1)
                    if data and not stop_event.is_set():
                        self.serial_rx_queue.put(data)
            except (serial.SerialException, OSError) as error:
                if not stop_event.is_set():
                    with self.serial_read_lock:
                        if not stop_event.is_set():
                            self.serial_rx_queue.put(error)
                return

    def _clear_serial_rx_queue(self) -> None:
        while True:
            try:
                self.serial_rx_queue.get_nowait()
            except queue.Empty:
                return

    def _start(self) -> None:
        if self.busy:
            return
        if self.port is None or not self.port.is_open:
            self._log("[ERR]: COM port isn't open")
            self.start_error.configure(text="ERROR: Check logs!")
            return

        use_file = self.use_file_var.get()
        batch_inputs: list[InputSet] = []
        output = None
        output_path = ""
        if use_file:
            path = self.file_path_var.get().strip()
            try:
                batch_inputs = load_input_sets(path, self.bit_size)
            except (OSError, UnicodeError, ValueError) as error:
                self._log(f"[ERR]: {error}")
                self.start_error.configure(text="ERROR: Check logs!")
                return
            output_path = str(Path(path).with_name(Path(path).stem + "_results.txt"))
            if Path(output_path).exists() and not messagebox.askyesno(
                "Confirm overwrite",
                f"Overwrite existing results file?\n{output_path}",
                icon="warning",
                parent=self,
            ):
                self._log(
                    "[INFO]: Batch not started; existing results file was not overwritten"
                )
                self.start_error.configure(text="ERROR: Check logs!")
                return
            try:
                output = open(output_path, "w", encoding="utf-8", newline="")
                output.write(
                    "A\tB\tC\tLCM\tGCD\tElapsed (ms)\t"
                    "Verify_GCD\tVerify_LCM\tCode Elapsed (ms)\n"
                )
                output.flush()
            except OSError as error:
                if output is not None:
                    output.close()
                self._log(f"[ERR]: Could not create/write results file: {error}")
                self.start_error.configure(text="ERROR: Check logs!")
                return
        else:
            values: list[int] = []
            for name in ("A", "B", "C"):
                value = self.input_vars[name].get().strip()
                error = validate_number(value, self.bit_size)
                if error:
                    self._log(f"[ERR]: Number {name} invalid")
                    self.start_error.configure(text="ERROR: Check logs!")
                    return
                values.append(int(value))
            batch_inputs = [InputSet(*values)]

        self.start_error.configure(text="")
        self.busy = True
        self.start_button.configure(state="disabled")
        self.response_bit_size = self.bit_size
        self.response_algorithm = self.algo_var.get()
        self.batch_mode = use_file
        self.batch_inputs = batch_inputs
        self.batch_index = 0
        self.batch_gcd = 0
        self.batch_output = output
        self.batch_output_path = output_path
        self.frame_parser = ResultFrameParser(self.response_bit_size)
        self.gcd_var.set("")
        self.lcm_var.set("")
        self.verify_gcd_var.set("")
        self.verify_lcm_var.set("")
        self._purge_port()
        if self.batch_mode:
            self._log(
                f"[INFO]: Loaded {len(self.batch_inputs)} input sets; results will be saved to "
                f"{self.batch_output_path}"
            )
            self._transmit_next_batch_input()
        elif not self._transmit_input_set(self.batch_inputs[0]):
            self._stop_current_run("Error - Transmission failed")

    def _transmit_next_batch_input(self) -> None:
        if not self.batch_mode or self.batch_index >= len(self.batch_inputs):
            return
        self.frame_parser.reset()
        self.gcd_var.set("")
        self.lcm_var.set("")
        self.verify_gcd_var.set("")
        self.verify_lcm_var.set("")
        self._log(
            f"[INFO]: Starting batch set {self.batch_index + 1} of {len(self.batch_inputs)}"
        )
        if self.batch_index > 0 and self.tx_delay_var.get():
            port = self.port
            if port is not None and port.is_open:
                self._wait_one_bit(port.baudrate)
        if not self._transmit_input_set(self.batch_inputs[self.batch_index]):
            self._stop_current_run("Error - Transmission failed")

    @staticmethod
    # Debug, headway 1bit setiap byte
    def _wait_one_bit(baudrate: int) -> None:
        deadline_ns = time.perf_counter_ns() + round(1_000_000_000 / baudrate)
        while time.perf_counter_ns() < deadline_ns:
            pass

    def _transmit_input_set(self, input_set: InputSet) -> bool:
        algorithm = self.response_algorithm
        self._log(
            f"[INFO]: Transmitting A={input_set.a}, B={input_set.b}, C={input_set.c} "
            f"using {algorithm} ({self.response_bit_size}-bit)"
        )
        self.status_var.set("Busy (transmitting / calculating)...")
        payload = encode_input_set(input_set, self.response_bit_size, algorithm)
        self.expected_gcd, self.expected_lcm = calculate_gcd_lcm(input_set)
        self.verify_gcd_var.set(str(self.expected_gcd))
        self.verify_lcm_var.set(str(self.expected_lcm))
        if self.port is None or not self.port.is_open:
            self._log("[ERR]: COM port isn't open")
            return False

        started = time.perf_counter()
        try:
            port = self.port
            if self.tx_delay_var.get():
                bytes_written = 0
                for index in range(len(payload)):
                    written = port.write(payload[index : index + 1])
                    bytes_written += written
                    if written != 1:
                        self._log(
                            f"[ERR]: UART transmit error "
                            f"(wrote {bytes_written}/{len(payload)} bytes)"
                        )
                        return False
                    port.flush()
                    if index + 1 < len(payload):
                        self._wait_one_bit(port.baudrate)
            else:
                bytes_written = port.write(payload)
                if bytes_written != len(payload):
                    self._log(
                        f"[ERR]: UART transmit error "
                        f"(wrote {bytes_written}/{len(payload)} bytes)"
                    )
                    return False
                port.flush()
        except (serial.SerialException, OSError) as error:
            self._log(f"[ERR]: UART transmit error: {error}")
            return False
        elapsed_ms = (time.perf_counter() - started) * 1000
        self.response_started_at = time.perf_counter()

        if algorithm == "ASCII":
            self._log(
                f'[TX]: Transmitted {len(payload)} bytes in ASCII mode (8N1): '
                f'"{payload.decode("ascii")}"'
            )
        elif algorithm == "Binary":
            hex_bytes = " ".join(f"0x{byte:02X}" for byte in payload)
            self._log(
                f"[TX]: Transmitted {len(payload)} packets ({len(payload)} bytes) "
                f"in Binary mode: {hex_bytes}"
            )
        time_text = f"{elapsed_ms:.3f} ms" if elapsed_ms < 1 else f"{elapsed_ms:.2f} ms"
        self._log(f"[LOG]: Input transmission took {time_text}")
        self.status_var.set(f"Transmission completed in {time_text}")
        return True

    def _poll_serial(self) -> None:
        if not self.winfo_exists():
            return
        received = bytearray()
        receive_error: Exception | None = None
        while True:
            try:
                item = self.serial_rx_queue.get_nowait()
            except queue.Empty:
                break
            if isinstance(item, Exception):
                receive_error = item
                break
            received.extend(item)

        if received and self.busy:
            try:
                for name, value in self.frame_parser.feed(bytes(received)):
                    self._handle_result(name, value)
            except ValueError as error:
                self._log(f"[ERR]: {error}")
                self._stop_current_run("Error - Invalid result response")

        if receive_error is not None:
            self._log(f"[ERR]: UART receive error: {receive_error}")
            self._stop_current_run("Error - Serial receive failed")
            self._close_port()
        self.after(SERIAL_POLL_INTERVAL_MS, self._poll_serial)

    def _handle_result(self, name: str, value: int) -> None:
        if not self.busy:
            return

        elapsed_ms = (time.perf_counter() - self.response_started_at) * 1000
        (self.gcd_var if name == "GCD" else self.lcm_var).set(str(value))
        time_text = f"{elapsed_ms:.3f} ms" if elapsed_ms < 1 else f"{elapsed_ms:.2f} ms"
        self._log(
            f"[RX]: Received ({self.response_algorithm}): {name}={value} in {time_text}"
        )
        if name == "GCD":
            if self.batch_mode:
                self.batch_gcd = value
            self.status_var.set("GCD received - Waiting for LCM...")
            return

        if self.batch_mode:
            self._complete_batch_input(value, elapsed_ms)
        else:
            self.busy = False
            self.start_button.configure(state="normal")
            self.status_var.set("Done - Results received")

    def _complete_batch_input(self, lcm: int, elapsed_ms: float) -> None:
        if not self.batch_mode or self.batch_output is None:
            return
        try:
            input_set = self.batch_inputs[self.batch_index]
            calculation_started = time.perf_counter()
            code_gcd, code_lcm = calculate_gcd_lcm(input_set)
            code_elapsed_ms = (time.perf_counter() - calculation_started) * 1000
            self.batch_output.write(
                format_batch_result_row(
                    input_set,
                    self.batch_gcd,
                    lcm,
                    elapsed_ms,
                    self.batch_gcd == code_gcd,
                    lcm == code_lcm,
                    code_elapsed_ms,
                )
            )
            self.batch_output.flush()
        except OSError as error:
            self._log(f"[ERR]: Could not write results file: {error}")
            self._stop_current_run("Error - Could not write batch results")
            return

        self.batch_index += 1
        if self.batch_index < len(self.batch_inputs):
            self._transmit_next_batch_input()
            return
        self._close_batch_output()
        self.batch_mode = False
        self.batch_inputs.clear()
        self.busy = False
        self.start_button.configure(state="normal")
        self.status_var.set("Batch complete")
        self._log(f"[INFO]: Batch complete; results saved to {self.batch_output_path}")

    def _close_batch_output(self) -> None:
        output = self.batch_output
        self.batch_output = None
        if output is None:
            return
        try:
            output.flush()
            output.close()
        except OSError as error:
            self._log(f"[ERR]: Could not close results file: {error}")

    def _stop_current_run(self, status: str) -> None:
        self.frame_parser.reset()
        self._close_batch_output()
        self.batch_mode = False
        self.batch_inputs.clear()
        self.busy = False
        self.start_button.configure(state="normal")
        self.status_var.set(status)

    def _purge_port(self) -> None:
        if self.port is None or not self.port.is_open:
            return
        try:
            with self.serial_read_lock:
                self.port.reset_input_buffer()
                self.port.reset_output_buffer()
                self._clear_serial_rx_queue()
        except (serial.SerialException, OSError) as error:
            self._log(f"[ERR]: Could not clear serial buffers: {error}")

    def _reset(self) -> None:
        self._stop_current_run("Idle")
        self.gcd_var.set("")
        self.lcm_var.set("")
        self.verify_gcd_var.set("")
        self.verify_lcm_var.set("")
        self.start_error.configure(text="")
        self._purge_port()
        self._log("[INFO]: System reset")

    def _toggle_file_input(self) -> None:
        use_file = self.use_file_var.get()
        for widget in self._input_entries:
            widget.configure(state="disabled" if use_file else "normal")
        if use_file:
            for label in self.input_error_labels.values():
                label.configure(text="")

    def _on_close(self) -> None:
        if self.port is not None:
            self._close_port()
        self._close_batch_output()
        self.destroy()


if __name__ == "__main__":
    GcdLcmApp().mainloop()
