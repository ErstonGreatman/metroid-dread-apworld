"""
Metroid Dread Archipelago Launcher
Run: python launcher.py
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
if getattr(sys, "frozen", False):
    # PyInstaller bundle — data files land in _MEIPASS (flat next to exe)
    _BUNDLE = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(sys.executable).parent))
    _HERE   = pathlib.Path(sys.executable).parent   # writable user-data location
else:
    _BUNDLE = pathlib.Path(__file__).parent
    _HERE   = pathlib.Path(__file__).parent

_TOOLS   = _BUNDLE / "tools"
_WORLD   = _BUNDLE / "metroid_dread"
_OUTPUT  = _HERE / "output"
_PLAYERS = _HERE / "players"

_SETTINGS_FILE = _HERE / "settings.local.json"

sys.path.insert(0, str(_TOOLS))
from _common import APWORLD_NAME, build_apworld  # noqa: E402

_GAME = "Metroid Dread"


def _find_python() -> str:
    """Return a usable Python interpreter path for spawning subprocesses."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    for name in ("python3", "python"):
        found = shutil.which(name)
        if found:
            return found
    raise RuntimeError(
        "Python 3 not found on PATH.\n"
        "Install Python 3.10+ from https://python.org to use Generate / Patch / Client."
    )


def _load_launcher_settings() -> dict[str, str]:
    try:
        return json.loads(_SETTINGS_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save_launcher_settings(data: dict[str, str]) -> None:
    _SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")

# ---------------------------------------------------------------------------
# YAML helpers
# ---------------------------------------------------------------------------

def _default_settings() -> dict[str, Any]:
    s: dict[str, Any] = {
        "game": "Metroid Dread",
        "name": "Player",
        "starting_missiles": 15,
        "energy_per_tank": 100,
        "required_dna_count": 0,
        "shuffle_pulse_radar": 1,
        "shuffle_phantom_cloak": 1,
        "shuffle_screw_attack": 1,
        "death_link": 0,
    }
    return s


def _pick_weighted(value: Any) -> Any:
    """AP options may be weight tables ({value: weight}); show the heaviest choice."""
    if isinstance(value, dict) and value:
        return max(value.items(), key=lambda kv: kv[1] or 0)[0]
    return value


def _load_yaml(path: pathlib.Path) -> dict[str, Any]:
    """
    Read a player YAML into the launcher's flat settings dict.

    Accepts the Archipelago format (name/game at the top level, options under
    a "Metroid Dread:" block) and the launcher's old nested format
    ({player_name: {game: ..., options...}}).
    """
    if yaml is None:
        raise RuntimeError("PyYAML is not installed. Run: pip install pyyaml")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return {}

    if isinstance(raw.get(_GAME), dict):
        flat = {k: _pick_weighted(v) for k, v in raw[_GAME].items()}
        flat["name"] = raw.get("name", "Player")
        flat["game"] = _GAME
        return flat

    for val in raw.values():
        if isinstance(val, dict) and "game" in val:
            return val
    return raw


def _save_yaml(settings: dict[str, Any], path: pathlib.Path) -> None:
    """Write settings as an Archipelago player YAML."""
    if yaml is None:
        raise RuntimeError("PyYAML is not installed. Run: pip install pyyaml")
    options = {k: v for k, v in settings.items() if k not in ("name", "game")}
    doc = {
        "name": settings.get("name", "Player"),
        "game": _GAME,
        _GAME: options,
    }
    path.write_text(yaml.safe_dump(doc, default_flow_style=False, allow_unicode=True, sort_keys=False),
                    encoding="utf-8")


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------

class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Metroid Dread — Archipelago Launcher")
        self.resizable(True, True)
        self.minsize(720, 580)

        self._settings = _default_settings()
        self._yaml_path: pathlib.Path | None = None
        self._launcher_cfg = _load_launcher_settings()

        self._build_menu()
        self._build_notebook()
        self._build_log()
        self._build_buttons()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── Menu ─────────────────────────────────────────────────────────────────

    def _build_menu(self) -> None:
        menu = tk.Menu(self)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="Open YAML…",    command=self._open_yaml)
        file_menu.add_command(label="Save YAML",     command=self._save_yaml)
        file_menu.add_command(label="Save YAML As…", command=self._save_yaml_as)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menu.add_cascade(label="File", menu=file_menu)
        self.config(menu=menu)

    # ── Notebook ──────────────────────────────────────────────────────────────

    def _build_notebook(self) -> None:
        self._nb = ttk.Notebook(self)
        self._nb.pack(fill="both", expand=True, padx=8, pady=(8, 0))

        self._build_settings_tab()

    # ── Settings tab ──────────────────────────────────────────────────────────

    def _build_settings_tab(self) -> None:
        frame = ttk.Frame(self._nb, padding=12)
        self._nb.add(frame, text="Game Settings")

        self._sv_player    = tk.StringVar(value=self._settings["name"])
        self._sv_missiles  = tk.IntVar(value=self._settings["starting_missiles"])
        self._sv_energy    = tk.IntVar(value=self._settings["energy_per_tank"])
        self._sv_dna       = tk.IntVar(value=self._settings["required_dna_count"])
        self._sv_radar     = tk.BooleanVar(value=bool(self._settings["shuffle_pulse_radar"]))
        self._sv_cloak     = tk.BooleanVar(value=bool(self._settings["shuffle_phantom_cloak"]))
        self._sv_screw     = tk.BooleanVar(value=bool(self._settings["shuffle_screw_attack"]))
        self._sv_deathlink = tk.BooleanVar(value=bool(self._settings["death_link"]))
        self._sv_romfs = tk.StringVar(value=self._launcher_cfg.get("romfs_path", ""))
        self._sv_mods  = tk.StringVar(value=self._launcher_cfg.get("mods_path", ""))
        self._sv_ap    = tk.StringVar(value=self._launcher_cfg.get("ap_path",
                                          os.environ.get("AP_PATH", "")))

        r = 0

        # ── Game options ──
        ttk.Label(frame, text="Player Name").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Entry(frame, textvariable=self._sv_player, width=28).grid(row=r, column=1, columnspan=2, sticky="ew")
        r += 1

        ttk.Label(frame, text="Starting Missiles").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Spinbox(frame, textvariable=self._sv_missiles, from_=1, to=30, width=8).grid(row=r, column=1, sticky="w")
        r += 1

        ttk.Label(frame, text="Energy Per Tank").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Spinbox(frame, textvariable=self._sv_energy, from_=10, to=999, width=8).grid(row=r, column=1, sticky="w")
        r += 1

        ttk.Label(frame, text="Required DNA Count").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Spinbox(frame, textvariable=self._sv_dna, from_=0, to=12, width=8).grid(row=r, column=1, sticky="w")
        r += 1

        ttk.Label(frame, text="Shuffle Pulse Radar").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Checkbutton(frame, variable=self._sv_radar).grid(row=r, column=1, sticky="w")
        r += 1

        ttk.Label(frame, text="Shuffle Phantom Cloak").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Checkbutton(frame, variable=self._sv_cloak).grid(row=r, column=1, sticky="w")
        r += 1

        ttk.Label(frame, text="Shuffle Screw Attack").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Checkbutton(frame, variable=self._sv_screw).grid(row=r, column=1, sticky="w")
        r += 1

        ttk.Label(frame, text="Death Link").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Checkbutton(frame, variable=self._sv_deathlink).grid(row=r, column=1, sticky="w")
        r += 1

        ttk.Separator(frame, orient="horizontal").grid(row=r, column=0, columnspan=3, sticky="ew", pady=8)
        r += 1

        # ── Paths ──
        ttk.Label(frame, text="romfs Path").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Entry(frame, textvariable=self._sv_romfs).grid(row=r, column=1, sticky="ew", padx=(0, 4))
        ttk.Button(frame, text="Browse…",
                   command=lambda: self._pick_dir(self._sv_romfs, "Select romfs folder")
                   ).grid(row=r, column=2, sticky="w")
        r += 1

        ttk.Label(frame, text="Archipelago Folder").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Entry(frame, textvariable=self._sv_ap).grid(row=r, column=1, sticky="ew", padx=(0, 4))
        ttk.Button(frame, text="Browse…",
                   command=lambda: self._pick_dir(self._sv_ap, "Select Archipelago folder")
                   ).grid(row=r, column=2, sticky="w")
        r += 1

        ttk.Label(frame, text="Mods Output Folder").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))
        ttk.Entry(frame, textvariable=self._sv_mods).grid(row=r, column=1, sticky="ew", padx=(0, 4))
        ttk.Button(frame, text="Browse…",
                   command=lambda: self._pick_dir(self._sv_mods, "Select mods output folder")
                   ).grid(row=r, column=2, sticky="w")

        frame.columnconfigure(1, weight=1)

    @staticmethod
    def _pick_dir(var: tk.StringVar, title: str) -> None:
        current = var.get().strip()
        initial = current if pathlib.Path(current).is_dir() else str(pathlib.Path.home())
        chosen = filedialog.askdirectory(title=title, initialdir=initial)
        if chosen:
            var.set(chosen)

    # ── Log area ──────────────────────────────────────────────────────────────

    def _build_log(self) -> None:
        log_frame = ttk.LabelFrame(self, text="Log", padding=4)
        log_frame.pack(fill="both", expand=False, padx=8, pady=6)
        self._log = scrolledtext.ScrolledText(log_frame, height=8, state="disabled",
                                              font=("Consolas", 9))
        self._log.pack(fill="both", expand=True)

    def _log_write(self, text: str) -> None:
        self._log.configure(state="normal")
        self._log.insert("end", text)
        self._log.see("end")
        self._log.configure(state="disabled")

    def _log_line(self, text: str) -> None:
        self._log_write(text.rstrip("\n") + "\n")

    # ── Action buttons ────────────────────────────────────────────────────────

    def _build_buttons(self) -> None:
        bar = ttk.Frame(self, padding=(8, 0, 8, 8))
        bar.pack(fill="x")

        ttk.Button(bar, text="Save YAML",        command=self._save_yaml).pack(side="left", padx=(0, 4))
        ttk.Button(bar, text="Generate Seed",    command=self._generate_seed).pack(side="left", padx=4)
        ttk.Button(bar, text="Patch Game…",      command=self._patch_game).pack(side="left", padx=4)
        ttk.Button(bar, text="Start Client",     command=self._start_client).pack(side="left", padx=4)
        ttk.Button(bar, text="Package .apworld", command=self._package_apworld).pack(side="left", padx=4)

    # ── Collect / apply settings ──────────────────────────────────────────────

    def _collect_settings(self) -> dict[str, Any]:
        # Keep options the launcher doesn't show (e.g. accessibility), but drop the
        # trick_* options older versions wrote — they no longer exist.
        s = {k: v for k, v in self._settings.items() if not k.startswith("trick_")}
        s["game"]                  = "Metroid Dread"
        s["name"]                  = self._sv_player.get().strip() or "Player"
        s["starting_missiles"]     = int(self._sv_missiles.get())
        s["energy_per_tank"]       = int(self._sv_energy.get())
        s["required_dna_count"]    = int(self._sv_dna.get())
        s["shuffle_pulse_radar"]   = int(self._sv_radar.get())
        s["shuffle_phantom_cloak"] = int(self._sv_cloak.get())
        s["shuffle_screw_attack"]  = int(self._sv_screw.get())
        s["death_link"]            = int(self._sv_deathlink.get())
        return s

    def _apply_settings(self, s: dict[str, Any]) -> None:
        self._settings = s
        self._sv_player.set(s.get("name", "Player"))
        self._sv_missiles.set(s.get("starting_missiles", 15))
        self._sv_energy.set(s.get("energy_per_tank", 100))
        self._sv_dna.set(s.get("required_dna_count", 0))
        self._sv_radar.set(bool(s.get("shuffle_pulse_radar", 0)))
        self._sv_cloak.set(bool(s.get("shuffle_phantom_cloak", 0)))
        self._sv_screw.set(bool(s.get("shuffle_screw_attack", 0)))
        self._sv_deathlink.set(bool(s.get("death_link", 0)))

    # ── Window close ─────────────────────────────────────────────────────────

    def _on_close(self) -> None:
        _save_launcher_settings({
            "ap_path":    self._sv_ap.get().strip(),
            "romfs_path": self._sv_romfs.get().strip(),
            "mods_path":  self._sv_mods.get().strip(),
        })
        self.destroy()

    # ── File I/O ──────────────────────────────────────────────────────────────

    def _open_yaml(self) -> None:
        path = filedialog.askopenfilename(
            title="Open AP YAML",
            filetypes=[("YAML files", "*.yaml *.yml"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            loaded = _load_yaml(pathlib.Path(path))
            self._apply_settings(loaded)
            self._yaml_path = pathlib.Path(path)
            self._log_line(f"Loaded: {path}")
        except Exception as exc:
            messagebox.showerror("Load Error", str(exc))

    def _save_yaml(self) -> None:
        if self._yaml_path is None:
            self._save_yaml_as()
            return
        try:
            _save_yaml(self._collect_settings(), self._yaml_path)
            self._log_line(f"Saved: {self._yaml_path}")
        except Exception as exc:
            messagebox.showerror("Save Error", str(exc))

    def _save_yaml_as(self) -> None:
        name = self._sv_player.get().strip() or "Player"
        path = filedialog.asksaveasfilename(
            title="Save AP YAML",
            initialfile=f"{name}.yaml",
            defaultextension=".yaml",
            filetypes=[("YAML files", "*.yaml"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            self._yaml_path = pathlib.Path(path)
            _save_yaml(self._collect_settings(), self._yaml_path)
            self._log_line(f"Saved: {path}")
        except Exception as exc:
            messagebox.showerror("Save Error", str(exc))

    # ── Subprocess runner ─────────────────────────────────────────────────────

    def _run_subprocess(self, cmd: list[str], *, label: str) -> None:
        self._log_line(f"── {label} ──")
        self._log_line("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd) + "\n")

        def _worker() -> None:
            try:
                # Piped output defaults to the ANSI code page on Windows; force
                # UTF-8 so the child's output matches how we decode it.
                env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                )
                for line in proc.stdout:  # type: ignore[union-attr]
                    self.after(0, self._log_write, line)
                proc.wait()
                self.after(0, self._log_line,
                           f"\n[Process exited with code {proc.returncode}]\n")
            except Exception as exc:
                self.after(0, self._log_line, f"[Error] {exc}\n")

        threading.Thread(target=_worker, daemon=True).start()

    # ── Actions ───────────────────────────────────────────────────────────────

    def _generate_seed(self) -> None:
        if yaml is None:
            messagebox.showwarning("PyYAML missing",
                                   "Install PyYAML to save YAMLs.\npip install pyyaml")
            return

        name = self._sv_player.get().strip() or "Player"
        _PLAYERS.mkdir(parents=True, exist_ok=True)
        path = filedialog.asksaveasfilename(
            title="Save player YAML",
            initialdir=str(_PLAYERS),
            initialfile=f"{name}.yaml",
            defaultextension=".yaml",
            filetypes=[("YAML files", "*.yaml"), ("All files", "*.*")],
        )
        if not path:
            return
        yaml_path = pathlib.Path(path)
        try:
            _save_yaml(self._collect_settings(), yaml_path)
            self._yaml_path = yaml_path
            self._log_line(f"Saved YAML: {yaml_path}")
        except Exception as exc:
            messagebox.showerror("YAML Error", str(exc))
            return

        generate_script = _TOOLS / "generate.py"
        if not generate_script.exists():
            messagebox.showerror("Missing Script",
                                 f"generate.py not found at:\n{generate_script}")
            return

        try:
            python = _find_python()
        except RuntimeError as exc:
            messagebox.showerror("Python Not Found", str(exc))
            return

        cmd = [python, str(generate_script), str(yaml_path)]
        ap = self._sv_ap.get().strip()
        if ap:
            cmd += ["--archipelago", ap]
        self._run_subprocess(cmd, label="Generate Seed")

    def _patch_game(self) -> None:
        apdr = filedialog.askopenfilename(
            title="Select .apdr patch file",
            initialdir=str(_OUTPUT) if _OUTPUT.exists() else str(_HERE),
            filetypes=[("Dread patch", "*.apdr"), ("All files", "*.*")],
        )
        if not apdr:
            return

        romfs = self._sv_romfs.get().strip()
        if not romfs or not pathlib.Path(romfs).is_dir():
            messagebox.showerror("Bad Path",
                                 f"romfs path does not exist:\n{romfs}\n\nCheck the path in Game Settings.")
            return

        mods_base = self._sv_mods.get().strip()
        if not mods_base:
            messagebox.showerror("Bad Path", "Mods output folder is not set.")
            return

        try:
            patch_data = json.loads(pathlib.Path(apdr).read_text(encoding="utf-8"))
            player = patch_data["player_name"]
            seed   = patch_data["seed"]
        except Exception as exc:
            messagebox.showerror("Bad Patch File", f"Could not read .apdr:\n{exc}")
            return

        # open-dread-rando creates the mod as <mods folder>/DreadRandovania,
        # replacing any previous Dread seed.
        mod_path = pathlib.Path(mods_base) / "DreadRandovania"

        confirmed = messagebox.askokcancel(
            "Patch Game",
            f"Patch {player}'s seed {seed} into:\n{mod_path}\n\n"
            "This replaces any Dread seed already installed there. Continue?",
        )
        if not confirmed:
            return

        try:
            python = _find_python()
        except RuntimeError as exc:
            messagebox.showerror("Python Not Found", str(exc))
            return

        self._run_subprocess(
            [python, str(_TOOLS / "MetroidDreadPatcher.py"),
             apdr, "--romfs", romfs, "--output", mods_base],
            label="Patch Game",
        )

    def _start_client(self) -> None:
        server = simpledialog.askstring(
            "Connect to Server",
            "Enter AP server address (host:port):",
            initialvalue="localhost:38281",
        )
        if not server:
            return
        try:
            python = _find_python()
        except RuntimeError as exc:
            messagebox.showerror("Python Not Found", str(exc))
            return

        cmd = [python, str(_TOOLS / "MetroidDreadClient.py"), "--game-ip", "127.0.0.1"]
        ap = self._sv_ap.get().strip()
        if ap:
            cmd += ["--archipelago", ap]
        self._run_subprocess(cmd + [server], label="Start Client")

    def _package_apworld(self) -> None:
        if not _WORLD.is_dir():
            messagebox.showerror("Error", f"World directory not found:\n{_WORLD}")
            return

        _OUTPUT.mkdir(parents=True, exist_ok=True)
        folder = filedialog.askdirectory(
            title=f"Choose where to save {APWORLD_NAME}",
            initialdir=str(_OUTPUT),
        )
        if not folder:
            return

        # The file name is fixed: Archipelago imports the world by it.
        out = pathlib.Path(folder) / APWORLD_NAME
        try:
            included = build_apworld(out)
            self._log_line(f"Packaged {len(included)} files → {out}")
            for name in included:
                self._log_line(f"  {name}")
        except Exception as exc:
            messagebox.showerror("Package Error", str(exc))


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app = App()
    app.mainloop()
