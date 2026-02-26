# -*- coding: utf-8 -*-
"""
Obdelava meritev moči po RTP-jih
- 1-file rešitev z "instant" splash (logo.png) brez progress bara
- splash se pokaže TAKOJ (pred težkimi importi)
- aplikacija se inicializira "v ozadju" (heavy imports), nato se splash zapre in UI se pokaže

ZAHTEVE:
- v istem folderju kot moci.py mora biti logo.png (in pri PyInstallerju dodan z --add-data "logo.png;.")
"""

from __future__ import annotations

import os
import sys
import threading
import traceback
import tkinter as tk
from PIL import Image, ImageTk

# =========================
#  SPLASH (LIGHTWEIGHT)
# =========================
SPLASH_W, SPLASH_H = 700, 420


def resource_path(rel_path: str) -> str:
    """
    Radi ispravno za:
    - running from .py (uzima folder gdje je moci.py)
    - PyInstaller --onefile (sys._MEIPASS)
    - PyInstaller --onedir (folder gdje je .exe)
    """
    # onefile
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, rel_path)  # type: ignore[attr-defined]

    # frozen onedir
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        return os.path.join(base, rel_path)

    # normal .py
    base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, rel_path)


class _Splash(tk.Toplevel):
    def __init__(self, master: tk.Tk, logo_path: str, size=(SPLASH_W, SPLASH_H)):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)

        w, h = size
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

        try:
            img = Image.open(logo_path)
            img = img.resize((w, h), Image.LANCZOS)
            self._photo = ImageTk.PhotoImage(img)
            tk.Label(self, image=self._photo, borderwidth=0).pack(fill="both", expand=True)
        except Exception:
            tk.Label(self, text="Loading...", font=("Segoe UI", 18, "bold")).pack(padx=40, pady=40)


def _run_with_splash(heavy_prepare_fn, start_app_fn):
    """
    1) Pokaže splash takoj (main thread)
    2) V background threadu izvede heavy_prepare_fn (samo importi/priprava)
    3) Ko je ready: zapre splash in zažene start_app_fn (main thread)
    """
    root = tk.Tk()
    root.withdraw()

    splash = _Splash(root, resource_path("logo.png"), size=(SPLASH_W, SPLASH_H))

    result = {"ok": False, "err": None}

    def worker():
        try:
            heavy_prepare_fn()
            result["ok"] = True
        except Exception as e:
            result["err"] = (e, traceback.format_exc())

    threading.Thread(target=worker, daemon=True).start()

    def poll():
        if result["err"] is not None:
            e, tb = result["err"]
            try:
                splash.destroy()
            except Exception:
                pass
            try:
                root.destroy()
            except Exception:
                pass
            # brez messagebox (da ne vlečemo heavy tkinter module prej)
            print("STARTUP ERROR:", e)
            print(tb)
            return

        if result["ok"]:
            try:
                splash.destroy()
            except Exception:
                pass
            try:
                root.destroy()
            except Exception:
                pass
            start_app_fn()
            return

        splash.after(60, poll)

    poll()
    splash.mainloop()


# =========================
#  HEAVY APP (LAZY LOADED)
# =========================
# Vse spodaj se definira šele po "heavy" importih v heavy_prepare().


def build_app_classes():
    """
    V tej funkciji naredimo heavy importe in definiramo vse razrede (DataModel, App, ...).
    Funkcija vrne App razred (customtkinter CTk).
    """
    # --- heavy imports ---
    import re
    import tempfile
    import queue
    from dataclasses import dataclass
    from typing import Dict, List, Optional, Tuple, Union

    import numpy as np
    import pandas as pd
    import customtkinter as ctk
    from tkinter import filedialog, messagebox

    import matplotlib
    matplotlib.use("TkAgg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

    # Optional clipboard (pywin32)
    try:
        import win32clipboard, win32con  # type: ignore
        HAVE_WIN32 = True
    except Exception:
        HAVE_WIN32 = False

    # ---- RTP meta ----
    rtp_info = {
        "PDV": {"ime": "RTP-01 PODVELKA 110/20 KV", "kapaciteta": 24.0},
        "RUS": {"ime": "RTP-03 RUŠE 110/20 KV", "kapaciteta": 37.8},
        "KRV": {"ime": "RTP-04 KOROŠKA VRATA 110/10(20) KV", "kapaciteta": 37.8},
        "MEL": {"ime": "RTP-06 MELJE 110/35/10 KV", "kapaciteta": 48.0},
        "LEN": {"ime": "RTP-08 LENART 110/20 KV", "kapaciteta": 24.0},
        "SLV": {"ime": "RTP-09 SLADKI VRH 110/20 KV", "kapaciteta": 37.8},
        "RDC": {"ime": "RTP-10 RADENCI 110/20 KV", "kapaciteta": 37.8},
        "MSB": {"ime": "RTP-11 MURSKA SOBOTA 110/20 KV", "kapaciteta": 48.0},
        "LDV": {"ime": "RTP-12 LENDAVA 110/20 KV", "kapaciteta": 37.8},
        "LJU": {"ime": "RTP-13 LJUTOMER 110/20/35 KV", "kapaciteta": 37.8},
        "SLK": {"ime": "RTP-14 SLOVENSKE KONJICE 110/20 KV", "kapaciteta": 48.0},
        "SLB": {"ime": "RTP-15 SLOVENSKA BISTRICA 110/20 KV", "kapaciteta": {"default": 48.0, "TR3": 37.8}},
        "RAC": {"ime": "RTP-16 RAČE 110/20 KV", "kapaciteta": 48.0},
        "RDV": {"ime": "RTP-18 RADVANJE 110/10 KV", "kapaciteta": 37.8},
        "TEZ": {"ime": "RTP-19 TEZNO 110/10 KV", "kapaciteta": 37.8},
        "DBR": {"ime": "RTP-20 DOBRAVA 110/20/10 KV", "kapaciteta": 37.8},
        "PTU": {"ime": "RTP-21 PTUJ 110/20 KV", "kapaciteta": 48.0},
        "ORM": {"ime": "RTP-22 ORMOŽ 110/20 KV", "kapaciteta": 24.0},
        "PTB": {"ime": "RTP-23 BREG 110/20 KV", "kapaciteta": 37.8},
        "MAC": {"ime": "RTP-33 MAČKOVCI 110/20 KV", "kapaciteta": 18.9},
        "TDS": {"ime": "SODO", "kapaciteta": None},
    }

    # ---- helpers ----
    def extract_trs_from_columns(columns: List[str]) -> List[str]:
        cols = " ".join(columns)
        trs = sorted(set(re.findall(r"TR\d+", cols)), key=lambda t: int(re.findall(r"\d+", t)[0]))
        return trs

    def filter_rtp_columns(df: pd.DataFrame, kratica: str) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame()
        first = df.columns[0]
        # POPRAVEK: Uporabimo "in" namesto "startswith", da najde stolpce tudi, če niso čisto na začetku
        cols = [c for c in df.columns if kratica in str(c)]
        
        # Če slučajno filter ne najde nič, poskusimo še s preprostim startswith (kot fallback)
        if not cols:
             cols = [c for c in df.columns if str(c).startswith(kratica)]

        if not cols:
            return df[[first]].copy()
        return df[[first] + cols].copy()

    def add_p_q_from_15min_energy(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return df
        df = df.copy()
        data_cols = df.columns[1:]
        trs = extract_trs_from_columns([str(c) for c in data_cols])

        for tr in trs:
            do = next((c for c in data_cols if (tr in str(c) and "_DO_" in str(c))), None)
            dp = next((c for c in data_cols if (tr in str(c) and "_DP_" in str(c))), None)
            jo = next((c for c in data_cols if (tr in str(c) and "_JO_" in str(c))), None)
            jp = next((c for c in data_cols if (tr in str(c) and "_JP_" in str(c))), None)

            if do is not None:
                df[f"P_{tr}_odjem"] = (pd.to_numeric(df[do], errors="coerce") / 0.25) / 1000.0
            if dp is not None:
                df[f"P_{tr}_proiz"] = (pd.to_numeric(df[dp], errors="coerce") / 0.25) / 1000.0
            if jo is not None:
                df[f"Q_{tr}_odjem"] = (pd.to_numeric(df[jo], errors="coerce") / 0.25) / 1000.0
            if jp is not None:
                df[f"Q_{tr}_proiz"] = (pd.to_numeric(df[jp], errors="coerce") / 0.25) / 1000.0

        return df

    def add_s_apparent_power(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return df

        df = df.copy()
        trs = extract_trs_from_columns([str(c) for c in df.columns])

        s_odjem_cols: List[str] = []
        s_proiz_cols: List[str] = []

        for tr in trs:
            p_odj = f"P_{tr}_odjem"
            q_odj = f"Q_{tr}_odjem"
            p_prz = f"P_{tr}_proiz"
            q_prz = f"Q_{tr}_proiz"

            if p_odj in df.columns and q_odj in df.columns:
                df[f"S_{tr}_odjem"] = np.sqrt(df[p_odj] ** 2 + df[q_odj] ** 2)
            elif p_odj in df.columns:
                df[f"S_{tr}_odjem"] = np.abs(df[p_odj])

            if f"S_{tr}_odjem" in df.columns:
                s_odjem_cols.append(f"S_{tr}_odjem")

            if p_prz in df.columns and q_prz in df.columns:
                df[f"S_{tr}_proiz"] = -np.sqrt(df[p_prz] ** 2 + df[q_prz] ** 2)
            elif p_prz in df.columns:
                df[f"S_{tr}_proiz"] = -np.abs(df[p_prz])

            if f"S_{tr}_proiz" in df.columns:
                s_proiz_cols.append(f"S_{tr}_proiz")

        if s_odjem_cols:
            df["S_RTP_odjem"] = df[s_odjem_cols].sum(axis=1)
        if s_proiz_cols:
            df["S_RTP_proiz"] = df[s_proiz_cols].sum(axis=1)

        return df

    def measurement_options(df_rtp: pd.DataFrame) -> List[str]:
        if df_rtp is None or df_rtp.empty:
            return []
        trs = extract_trs_from_columns([str(c) for c in df_rtp.columns])
        opts: List[str] = []

        for tr in trs:
            if f"P_{tr}_odjem" in df_rtp.columns:
                opts.append(f"DELOVNA MOČ {tr} odjem")
            if f"P_{tr}_proiz" in df_rtp.columns:
                opts.append(f"DELOVNA MOČ {tr} proizvodnja")

        for tr in trs:
            if f"S_{tr}_odjem" in df_rtp.columns or f"S_{tr}_proiz" in df_rtp.columns:
                opts.append(f"OBREMENITEV {tr}")

        if "S_RTP_odjem" in df_rtp.columns or "S_RTP_proiz" in df_rtp.columns:
            opts.append("OBREMENITEV RTP")

        return opts

    def peaks_mva(df_rtp: pd.DataFrame) -> Tuple[List[str], Dict[str, Dict[str, Optional[float]]]]:
        if df_rtp is None or df_rtp.empty:
            return (["RTP"], {"RTP": {"odjem": None, "proiz": None}})

        trs = extract_trs_from_columns([str(c) for c in df_rtp.columns])
        cols = trs[:] + ["RTP"]
        out: Dict[str, Dict[str, Optional[float]]] = {}

        for tr in trs:
            odj_col = f"S_{tr}_odjem"
            prz_col = f"S_{tr}_proiz"
            out[tr] = {
                "odjem": float(df_rtp[odj_col].max()) if odj_col in df_rtp.columns else None,
                "proiz": float(df_rtp[prz_col].min()) if prz_col in df_rtp.columns else None,
            }

        out["RTP"] = {
            "odjem": float(df_rtp["S_RTP_odjem"].max()) if "S_RTP_odjem" in df_rtp.columns else None,
            "proiz": float(df_rtp["S_RTP_proiz"].min()) if "S_RTP_proiz" in df_rtp.columns else None,
        }

        return cols, out

    # ---- model ----
    @dataclass
    class RtpSelection:
        kratica: Optional[str] = None
        ime: Optional[str] = None
        # POPRAVEK: Dovolimo object (float ali dict)
        kapaciteta_mva: Optional[object] = None

    class DataModel:
        def __init__(self) -> None:
            self.df_full: Optional[pd.DataFrame] = None
            self.df_rtp: Optional[pd.DataFrame] = None
            self.selection = RtpSelection()

        def load_excel(self, path: str) -> pd.DataFrame:
            if not path or not os.path.exists(path):
                raise FileNotFoundError("Excel datoteka ne obstaja.")

            df = pd.read_excel(path, skiprows=[1], engine="openpyxl")
            if df is None or df.empty:
                raise ValueError("Excel je prazen ali neberljiv.")

            self.df_full = df
            self.df_rtp = None
            self.selection = RtpSelection()
            return df

        def set_rtp_by_name(self, rtp_name: str) -> None:
            if self.df_full is None or self.df_full.empty:
                raise ValueError("Najprej naloži Excel.")

            rtp_name = (rtp_name or "").strip()
            if not rtp_name:
                raise ValueError("Izberi RTP.")

            kratica = next((k for k, v in rtp_info.items() if v["ime"] == rtp_name), None)
            if kratica is None:
                raise ValueError("Ne najdem kratice za izbran RTP.")

            cap = rtp_info.get(kratica, {}).get("kapaciteta")
            self.selection = RtpSelection(kratica=kratica, ime=rtp_name, kapaciteta_mva=cap)

            df = filter_rtp_columns(self.df_full, kratica)
            df = add_p_q_from_15min_energy(df)
            df = add_s_apparent_power(df)

            if df.shape[1] > 1:
                data_cols = df.columns[1:]
                mask = df[data_cols].notna().any(axis=1)
                df = df.loc[mask].copy()

            self.df_rtp = df.reset_index(drop=True)

    # ---- GUI ----
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")

    class App(ctk.CTk):
        def __init__(self):
            super().__init__()
            self.title("Obdelava meritev moči po RTP-jih")
            self.geometry("1320x850")

            self.model = DataModel()

            self.fig, self.ax = plt.subplots(figsize=(8.8, 5.8), dpi=100)
            self._annots: Dict[Tuple[int, int], any] = {}

            self.show_cap = ctk.BooleanVar(value=True)
            self.show_labels = ctk.BooleanVar(value=True)

            self.rtp_var = ctk.StringVar(value="")
            self.meritve_var = ctk.StringVar(value="")

            self._q: "queue.Queue[tuple]" = queue.Queue()
            self._loading_anim_after_id: Optional[str] = None
            self._fake_progress_value = 0.0

            # HEADER
            header = ctk.CTkFrame(self, fg_color="transparent")
            header.pack(fill="x", padx=16, pady=(12, 4))

            ctk.CTkLabel(
                header,
                text="Obdelava meritev moči po RTP-jih",
                font=ctk.CTkFont(size=26, weight="bold"),
            ).pack(side="left")

            ctk.CTkButton(
                header,
                text="Pomoč",
                width=90,
                text_color="black",
                command=self.open_about,
            ).pack(side="right")

            # MAIN
            main = ctk.CTkFrame(self)
            main.pack(fill="both", expand=True, padx=16, pady=(0, 12))

            self.left = ctk.CTkFrame(main, width=360, corner_radius=12)
            self.left.pack(side="left", fill="both", expand=False, padx=(0, 12), pady=12)
            self.left.pack_propagate(False)

            self.right = ctk.CTkFrame(main, corner_radius=12)
            self.right.pack(side="right", fill="both", expand=True, padx=(12, 0), pady=12)

            # PODOKNO 1
            upload_frame = ctk.CTkFrame(self.left, fg_color="#e8e8e8", corner_radius=10)
            upload_frame.pack(fill="x", padx=10, pady=10)

            ctk.CTkLabel(upload_frame, text="NALOŽI EXCEL", font=ctk.CTkFont(size=15, weight="bold")).pack(pady=(10, 6))

            ctk.CTkButton(upload_frame, text="Izberi Excel (.xlsx)", text_color="black", command=self.select_excel_file).pack(pady=(0, 6))

            self.excel_label = ctk.CTkLabel(upload_frame, text="(ni izbrane datoteke)")
            self.excel_label.pack()

            progress_container = ctk.CTkFrame(upload_frame, fg_color="transparent")
            progress_container.pack(fill="x", padx=12, pady=(10, 4))

            self.excel_progress = ctk.CTkProgressBar(
                progress_container,
                height=22,
                fg_color="#d9d9d9",
                progress_color="#1f6aa5",
                corner_radius=12,
            )
            self.excel_progress.set(0)
            self.excel_progress.pack(fill="x")

            status_row = ctk.CTkFrame(upload_frame, fg_color="transparent")
            status_row.pack(fill="x", pady=(6, 8))

            self.info_label = ctk.CTkLabel(status_row, text="Status: ", anchor="w")
            self.info_label.pack(side="left")

            self.progress_label = ctk.CTkLabel(status_row, text="0 %", text_color="black", font=ctk.CTkFont(size=13, weight="bold"))
            self.progress_label.pack(side="right")

            # PODOKNO 2
            rtp_frame = ctk.CTkFrame(self.left, fg_color="#e8e8e8", corner_radius=10)
            rtp_frame.pack(fill="x", padx=10, pady=10)

            ctk.CTkLabel(rtp_frame, text="IZBERI RTP", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(10, 6))

            self.cmb_rtp = ctk.CTkComboBox(
                rtp_frame,
                width=300,
                variable=self.rtp_var,
                values=[v["ime"] for v in rtp_info.values()],
                command=lambda _: self.on_rtp_change(),
            )
            self.cmb_rtp.pack(pady=(0, 10))

            ctk.CTkButton(rtp_frame, text="Izvozi meritve v Excel", text_color="black", command=self.export_excel).pack(pady=(0, 16))

            ctk.CTkLabel(rtp_frame, text="IZBERI MERITVE", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(0, 6))

            self.cmb_meritve = ctk.CTkComboBox(
                rtp_frame,
                width=300,
                variable=self.meritve_var,
                values=[],
                state="disabled",
                command=lambda _: self.redraw_plot(),
            )
            self.cmb_meritve.pack(pady=(0, 16))

            btn_row = ctk.CTkFrame(rtp_frame, fg_color="transparent")
            btn_row.pack(pady=(0, 12))

            ctk.CTkButton(btn_row, text="Shrani PNG", width=145, text_color="black", command=self.save_png).pack(side="left", padx=(0, 6))
            ctk.CTkButton(btn_row, text="Shrani v Odložišče", width=145, text_color="black", command=self.copy_to_clipboard).pack(side="left", padx=(6, 0))

            sw_row = ctk.CTkFrame(rtp_frame, fg_color="transparent")
            sw_row.pack(pady=(10, 16), fill="x")

            ctk.CTkSwitch(sw_row, text="Pokaži kapaciteto", variable=self.show_cap, command=self.redraw_plot).pack(side="left", padx=10)
            ctk.CTkSwitch(sw_row, text="Pokaži oznake", variable=self.show_labels, command=self._on_toggle_labels).pack(side="right", padx=10)

            # PODOKNO 3: KONICE
            self.konice_frame = ctk.CTkFrame(self.left, fg_color="#e8e8e8", corner_radius=10)
            self.konice_frame.pack(fill="x", padx=10, pady=10)

            ctk.CTkLabel(self.konice_frame, text="KONICE [MVA]", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(10, 6))

            self.konice_grid = ctk.CTkFrame(self.konice_frame, fg_color="transparent")
            self.konice_grid.pack(fill="x", padx=8, pady=(0, 10))

            self._konice_value_labels: Dict[Tuple[int, int], ctk.CTkLabel] = {}
            self._build_konice_table(["RTP"])

            # GRAF
            self.canvas = FigureCanvasTkAgg(self.fig, master=self.right)
            self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=(10, 0))

            self.canvas.mpl_connect("scroll_event", self.on_scroll)

            NavigationToolbar2Tk(self.canvas, self.right)
            self.canvas.mpl_connect("pick_event", self.on_pick_marker)

            self.set_status("Pripravljeno.")

        # ---------- progress ----------
        def _start_fake_progress(self):
            self._fake_progress_value = 0.0
            self.excel_progress.set(0.0)
            self.progress_label.configure(text="0 %")

            def tick():
                self._fake_progress_value = min(0.90, self._fake_progress_value + 0.02)
                self.excel_progress.set(self._fake_progress_value)
                self.progress_label.configure(text=f"{int(self._fake_progress_value * 100)} %")
                self._loading_anim_after_id = self.after(80, tick)

            tick()

        def _stop_fake_progress(self, success: bool):
            if self._loading_anim_after_id:
                try:
                    self.after_cancel(self._loading_anim_after_id)
                except Exception:
                    pass
                self._loading_anim_after_id = None

            if success:
                self.excel_progress.set(1.0)
                self.progress_label.configure(text="100 %")
            else:
                self.excel_progress.set(0.0)
                self.progress_label.configure(text="0 %")

        def _poll_queue(self):
            try:
                while True:
                    msg = self._q.get_nowait()
                    kind = msg[0]
                    if kind == "STATUS":
                        self.set_status(msg[1])
                    elif kind == "DONE":
                        filename = msg[1]
                        self._stop_fake_progress(True)
                        self.excel_label.configure(text=filename)
                        self.set_status("Excel naložen ✔")
                        self._unlock_controls_after_load()
                    elif kind == "ERR":
                        err = msg[1]
                        self._stop_fake_progress(False)
                        self.set_status("Napaka pri nalaganju.")
                        messagebox.showerror("Napaka", str(err))
                        self._unlock_controls_after_load()
            except queue.Empty:
                pass

            if self._loading_anim_after_id is not None:
                self.after(100, self._poll_queue)

        def _lock_controls_during_load(self):
            self.cmb_rtp.configure(state="disabled")
            self.cmb_meritve.configure(state="disabled")
            self.rtp_var.set("")
            self.meritve_var.set("")
            self._clear_plot()
            self._build_konice_table(["RTP"])

        def _unlock_controls_after_load(self):
            self.cmb_rtp.configure(state="normal")
            self.cmb_meritve.configure(values=[], state="disabled")
            self.rtp_var.set("")
            self.meritve_var.set("")

        # ---------- load excel ----------
        def select_excel_file(self):
            path = filedialog.askopenfilename(title="Izberi Excel tabelo", filetypes=[("Excel files", "*.xlsx;*.xls")])
            if not path:
                return

            self._lock_controls_during_load()
            self.set_status("Nalaganje Excela ...")
            self._start_fake_progress()
            self.after(100, self._poll_queue)

            t = threading.Thread(target=self._load_worker, args=(path,), daemon=True)
            t.start()

        def _load_worker(self, path: str):
            try:
                self._q.put(("STATUS", "Branje Excela ..."))
                self.model.load_excel(path)
                self._q.put(("DONE", os.path.basename(path)))
            except Exception as e:
                self._q.put(("ERR", e))

        # ---------- RTP change ----------
        def on_rtp_change(self):
            try:
                if self.model.df_full is None:
                    messagebox.showinfo("Info", "Najprej naložite Excel tabelo.")
                    return

                ime = (self.rtp_var.get() or "").strip()
                if not ime:
                    return

                self.model.set_rtp_by_name(ime)
                df_rtp = self.model.df_rtp
                if df_rtp is None or df_rtp.empty:
                    self.cmb_meritve.configure(values=[], state="disabled")
                    self.meritve_var.set("")
                    self._clear_plot()
                    self.set_status("Ni podatkov za izbran RTP.")
                    self._build_konice_table(["RTP"])
                    return

                opts = measurement_options(df_rtp)
                self.cmb_meritve.configure(values=opts, state=("readonly" if opts else "disabled"))
                self.meritve_var.set(opts[0] if opts else "")

                cols, data = peaks_mva(df_rtp)
                self._build_konice_table(cols)
                self._fill_konice_values(data, cols)

                self.redraw_plot()
                self.set_status("RTP pripravljen.")
            except Exception as e:
                messagebox.showerror("Napaka", str(e))
                self.set_status("Napaka.")

        # ---------- konice ----------
        def _build_konice_table(self, cols: List[str]):
            for w in self.konice_grid.winfo_children():
                w.destroy()
            self._konice_value_labels.clear()

            ncols = 1 + len(cols)
            for j in range(ncols):
                self.konice_grid.grid_columnconfigure(j, weight=1)

            headers = [""] + cols
            for j, h in enumerate(headers):
                ctk.CTkLabel(self.konice_grid, text=h, font=ctk.CTkFont(weight="bold")).grid(row=0, column=j, padx=6, pady=4)

            row_labels = ["Odjem (max)", "Proizvodnja (max)"]
            for i, rl in enumerate(row_labels, start=1):
                ctk.CTkLabel(self.konice_grid, text=rl).grid(row=i, column=0, padx=6, pady=4)
                for j in range(1, len(cols) + 1):
                    lbl = ctk.CTkLabel(self.konice_grid, text="—")
                    lbl.grid(row=i, column=j, padx=6, pady=4)
                    self._konice_value_labels[(i, j)] = lbl

        def _fill_konice_values(self, data: Dict[str, Dict[str, Optional[float]]], cols: List[str]):
            row_map = {"odjem": 1, "proiz": 2}
            for col_index, col_name in enumerate(cols, start=1):
                odj = data.get(col_name, {}).get("odjem")
                prz = data.get(col_name, {}).get("proiz")

                lbl_odj = self._konice_value_labels.get((row_map["odjem"], col_index))
                if lbl_odj:
                    lbl_odj.configure(text=("—" if odj is None or np.isnan(odj) else f"{odj:.2f}"))

                lbl_prz = self._konice_value_labels.get((row_map["proiz"], col_index))
                if lbl_prz:
                    lbl_prz.configure(text=("—" if prz is None or np.isnan(prz) else f"{prz:.2f}"))

        # ---------- plot ----------
        def _clear_plot(self):
            self.ax.clear()
            self.canvas.draw_idle()
            self._clear_annotations()

        def _clear_annotations(self):
            for a in list(self._annots.values()):
                try:
                    a.remove()
                except Exception:
                    pass
            self._annots.clear()

        def _on_toggle_labels(self):
            if not self.show_labels.get():
                self._clear_annotations()
                self.canvas.draw_idle()

        def _series_for_plot(self):
            df = self.model.df_rtp
            if df is None or df.empty:
                return []
            izbor = (self.meritve_var.get() or "").strip()
            if not izbor:
                return []
            x = df.iloc[:, 0].to_numpy()
            out = []

            m = re.match(r"DELOVNA MOČ (TR\d+) (odjem|proizvodnja)$", izbor)
            if m:
                tr, smer = m.group(1), m.group(2)
                col = f"P_{tr}_odjem" if smer == "odjem" else f"P_{tr}_proiz"
                if col in df.columns:
                    out.append((x, df[col].to_numpy(), f"{col}", "MW"))
                return out

            m2 = re.match(r"OBREMENITEV (TR\d+)$", izbor)
            if m2:
                tr = m2.group(1)
                odj_col = f"S_{tr}_odjem"
                prz_col = f"S_{tr}_proiz"
                if odj_col in df.columns:
                    out.append((x, df[odj_col].to_numpy(), odj_col, "MVA"))
                if prz_col in df.columns:
                    out.append((x, df[prz_col].to_numpy(), prz_col, "MVA"))
                return out

            if izbor == "OBREMENITEV RTP":
                if "S_RTP_odjem" in df.columns:
                    out.append((x, df["S_RTP_odjem"].to_numpy(), "S_RTP_odjem", "MVA"))
                if "S_RTP_proiz" in df.columns:
                    out.append((x, df["S_RTP_proiz"].to_numpy(), "S_RTP_proiz", "MVA"))
                return out

            return out

        def redraw_plot(self):
            self.ax.clear()
            self._clear_annotations()

            series = self._series_for_plot()
            if not series:
                self.canvas.draw_idle()
                self.set_status("Ni podatkov.")
                return

            for x, y, lbl, unit in series:
                self.ax.plot(x, y, linestyle="-", linewidth=0.9, label=f"{lbl} [{unit}]")
                if self.show_labels.get():
                    # POPRAVEK: picker=15 omogoča lakši odabir bez velikog zooma
                    # s=15 je malo veća točka da se bolje vidi
                    self.ax.scatter(x, y, s=15, picker=15)

            izbor = (self.meritve_var.get() or "")
            self.ax.set_xlabel(str(self.model.df_rtp.columns[0]) if self.model.df_rtp is not None else "Čas")
            self.ax.set_title(f"{izbor} — {self.rtp_var.get()}", pad=8)

            if "OBREMENITEV" in izbor:
                self.ax.set_ylabel("S [MVA]")
            elif "DELOVNA MOČ" in izbor:
                self.ax.set_ylabel("P [MW]")
            else:
                self.ax.set_ylabel("Vrednost")

            if len(series) > 1:
                self.ax.legend(loc="best")

            # --- KAPACITETA LOGIKA ---
            cap_data = self.model.selection.kapaciteta_mva
            
            # Ugotovimo, kateri TR je izbran v dropdown meniju (npr. "OBREMENITEV TR3")
            tr_match = re.search(r"(TR\d+)", izbor)
            selected_tr = tr_match.group(1) if tr_match else None

            limit: Optional[float] = None

            if cap_data is not None:
                # 1. Primer: Kapaciteta je določena kot slovar (npr. SLB)
                if isinstance(cap_data, dict):
                    # Če gledamo specifičen TR in je zanj določena posebna kapaciteta
                    if selected_tr and selected_tr in cap_data:
                        limit = cap_data[selected_tr]
                    else:
                        limit = cap_data.get("default")
                # 2. Primer: Kapaciteta je navadna številka
                elif isinstance(cap_data, (int, float)):
                    limit = float(cap_data)

            if self.show_cap.get() and limit and "OBREMENITEV" in izbor:
                x_left = self.ax.get_xlim()[0]
                self.ax.axhline(limit, linestyle="--", color="tab:green")
                self.ax.text(x_left, limit, f"  +{limit} MVA", va="bottom", ha="left", color="tab:green", fontsize=9)
                self.ax.axhline(-limit, linestyle="--", color="tab:green")
                self.ax.text(x_left, -limit, f"  -{limit} MVA", va="top", ha="left", color="tab:green", fontsize=9)

            self.ax.grid(True, alpha=0.35)
            self.canvas.draw_idle()
            self.set_status("Graf osvežen.")

        def on_pick_marker(self, event):
            if not self.show_labels.get():
                return
            try:
                artist = event.artist
                if not hasattr(event, "ind") or not event.ind:
                    return
                
                # Uzimamo indeks prve točke koju je picker uhvatio
                i = int(event.ind[0])
                
                # Dohvati koordinate za poziciju oblačića
                xdata = artist.get_offsets()[i, 0]
                ydata = artist.get_offsets()[i, 1]

                # POPRAVEK: Dohvati datum direktno iz Dataframe-a radi točnosti
                raw_date = self.model.df_rtp.iloc[i, 0]
                
                # Formatiranje datuma (ako je timestamp) ili string
                if isinstance(raw_date, (pd.Timestamp, pd.DatetimeIndex)):
                     date_str = raw_date.strftime("%d.%m.%Y %H:%M")
                else:
                     date_str = str(raw_date)

                key = (id(artist), i)
                if key in self._annots:
                    try:
                        self._annots[key].remove()
                    except Exception:
                        pass
                    del self._annots[key]
                    self.canvas.draw_idle()
                    return

                # POPRAVEK: Oblačić sada sadrži i datum i manji je font (fontsize=8)
                ann = self.ax.annotate(
                    f"{date_str}\n{float(ydata):.3f}",
                    xy=(xdata, ydata),
                    xytext=(10, 12),
                    textcoords="offset points",
                    # Kompaktniji stil oblačića
                    bbox=dict(boxstyle="round,pad=0.3", fc="#f0f0f0", ec="0.6", alpha=0.9),
                    arrowprops=dict(arrowstyle="->", color="black"),
                    fontsize=8 
                )
                self._annots[key] = ann
                self.canvas.draw_idle()
            except Exception:
                return

        # ---------- export ----------
        def export_excel(self):
            df = self.model.df_rtp
            if df is None or df.empty:
                messagebox.showinfo("Info", "Ni podatkov.")
                return

            f = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")])
            if not f:
                return

            try:
                df.to_excel(f, index=False)
                self.set_status(f"Izvezeno: {os.path.basename(f)}")
            except Exception as e:
                messagebox.showerror("Napaka", str(e))

        def save_png(self):
            f = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")])
            if not f:
                return
            try:
                self.fig.savefig(f, dpi=150)
                self.set_status(f"PNG shranjen: {os.path.basename(f)}")
            except Exception as e:
                messagebox.showerror("Napaka", str(e))

        def copy_to_clipboard(self):
            try:
                tmp = os.path.join(tempfile.gettempdir(), "rtp_plot_clip.png")
                self.fig.savefig(tmp, dpi=150)

                if HAVE_WIN32:
                    from io import BytesIO
                    from PIL import Image
                    im = Image.open(tmp).convert("RGB")
                    with BytesIO() as output:
                        im.save(output, "BMP")
                        data = output.getvalue()[14:]

                    win32clipboard.OpenClipboard()
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32con.CF_DIB, data)
                    win32clipboard.CloseClipboard()
                    self.set_status("Slika kopirana v Odložošče ✔")
                else:
                    self.clipboard_clear()
                    self.clipboard_append(tmp)
                    self.set_status("Pot do PNG kopirana (fallback).")
            except Exception as e:
                messagebox.showerror("Napaka", str(e))

        # ---------- status/help ----------
        def set_status(self, text: str):
            self.info_label.configure(text=f"Status: {text}")

        def open_about(self):
            text = (
                "Obdelava meritev moči po RTP-jih\n"
                "---------------------------------\n"
                "Namen:\n"
                "- Pregled, obdelava in vizualizacija meritev moči po RTP-jih.\n\n"
                "Izračuni:\n"
                "- Pretvorba 15-min energij v moč P/Q.\n"
                "- S = √(P² + Q²) za TR.\n"
                "- Skupna obremenitev S_RTP.\n"
                "- Izračun konic (odjem / proizvodnja) po TR in RTP.\n\n"
                "Izvoz:\n"
                "- Excel izvoz.\n"
                "- PNG.\n"
                "- Odložišče.\n"
                "---------------------------------\n"
                "Avtor: Darijan Stipanović\n"
            )
            win = ctk.CTkToplevel(self)
            win.title("Pomoč")
            win.geometry("700x560")
            win.transient(self)
            win.grab_set()

            ctk.CTkLabel(win, text="Pomoč", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(12, 6))
            txt = ctk.CTkTextbox(win, width=660, height=460, wrap="word")
            txt.pack(padx=16, pady=(0, 12), fill="both", expand=True)
            txt.insert("1.0", text)
            txt.configure(state="disabled")
    
            ctk.CTkButton(win, text="Zapri", command=win.destroy).pack(pady=(0, 12))

        def on_scroll(self, event):
            """
            Omogoča približevanje/oddaljevanje (Zoom) na X-osi s kolescem miške.
            Fokusira se na točko, kjer je trenutno miška.
            """
            # Če miška ni nad grafom (osmi), ne naredi ničesar
            if event.inaxes != self.ax:
                return

            # Trenutne meje X osi
            cur_xlim = self.ax.get_xlim()
            cur_range = cur_xlim[1] - cur_xlim[0]
            
            # Trenutna pozicija miške na X osi
            xdata = event.xdata

            # Faktor zooma (1.2 pomeni 20% spremembo)
            base_scale = 1.2

            if event.button == 'up':
                # Zoom IN (pomanjšaj razpon)
                scale_factor = 1 / base_scale
            elif event.button == 'down':
                # Zoom OUT (povečaj razpon)
                scale_factor = base_scale
            else:
                scale_factor = 1

            # Izračun nove širine
            new_range = cur_range * scale_factor

            # Izračunamo razdaljo od levega roba do miške (relativno)
            # Tako da bo točka pod miško ostala na istem mestu
            distance_left = xdata - cur_xlim[0]
            rel_pos = distance_left / cur_range

            # Nove meje
            new_min = xdata - (new_range * rel_pos)
            new_max = new_min + new_range

            # Nastavi nove meje in osveži
            self.ax.set_xlim([new_min, new_max])
            self.canvas.draw_idle()


    return App


# =========================
#  STARTUP
# =========================
_APP_CLASS = None


def heavy_prepare():
    """Ustvari App razred (heavy importi + definicije)."""
    global _APP_CLASS
    _APP_CLASS = build_app_classes()


def start_app():
    """Zažene UI (mora teči v main threadu)."""
    global _APP_CLASS
    if _APP_CLASS is None:
        _APP_CLASS = build_app_classes()
    app = _APP_CLASS()
    app.mainloop()


if __name__ == "__main__":
    _run_with_splash(heavy_prepare, start_app)