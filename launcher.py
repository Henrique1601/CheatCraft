import os
import sys
import json
import subprocess
import threading
import time
import keyboard
import customtkinter as ctk
from tkinter import filedialog, messagebox

from core.ct_generator import CheatTableGenerator
from core.ct_importer import CheatTableImporter
from core.game_scanner import GameScanner
from core.memory_scanner import MemoryScanner
from core.hud_overlay import InGameHUDOverlay
from core.cloud_hub import CloudHub
from core.emulator_manager import EmulatorManager
from core.sound_feedback import SoundFeedback
from core.speedhack_controller import SpeedhackController
from core.ai_assistant import AIAssistantEngine
from core.save_vault import SaveGameVault
from core.pattern_scanner import PatternScanner
from core.aob_library import AOBLibrary
from core.patch_engine import EventLog, PatchEngine
from core.pointer_scanner import PointerScanner
from core.trainer_builder import TrainerBuilder
from memory_engine import MemoryEngine

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class CheatCraftApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self._closing = False
        self.title("⚡ CheatCraft Studio v5.5 // Universal Game Trainer & Mod Studio")
        self.geometry("1220x800")
        self.minsize(1060, 700)
        icon_path = os.path.join(os.path.dirname(__file__), "assets", "cheatcraft.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        # Layered Studio Design Tokens
        self.themes = {
            "Obsidian Cyan": {
                "bg_sidebar": "#0B0F17",
                "bg_main": "#0E131D",
                "bg_surface": "#141B29",
                "bg_card": "#172033",
                "bg_card_active": "#1A2740",
                "border": "#223047",
                "accent": "#00D4FF",
                "accent_hover": "#00A8CC",
                "text_primary": "#F8FAFC",
                "text_secondary": "#94A3B8",
                "text_muted": "#64748B",
            },
            "Emerald Matrix": {
                "bg_sidebar": "#08120D",
                "bg_main": "#0B1811",
                "bg_surface": "#102218",
                "bg_card": "#13291D",
                "bg_card_active": "#173424",
                "border": "#1E422F",
                "accent": "#10B981",
                "accent_hover": "#059669",
                "text_primary": "#F0FDF4",
                "text_secondary": "#86EFAC",
                "text_muted": "#4B7F62",
            },
            "Crimson Forge": {
                "bg_sidebar": "#130A0D",
                "bg_main": "#1A0E12",
                "bg_surface": "#231419",
                "bg_card": "#29171E",
                "bg_card_active": "#341C25",
                "border": "#4A2330",
                "accent": "#F43F5E",
                "accent_hover": "#E11D48",
                "text_primary": "#FFF1F2",
                "text_secondary": "#FDA4AF",
                "text_muted": "#8C5462",
            },
            "Amethyst Pro": {
                "bg_sidebar": "#0E0A17",
                "bg_main": "#130E20",
                "bg_surface": "#1A132B",
                "bg_card": "#1F1733",
                "bg_card_active": "#281D42",
                "border": "#3A2A5E",
                "accent": "#A855F7",
                "accent_hover": "#9333EA",
                "text_primary": "#FAF5FF",
                "text_secondary": "#D8B4FE",
                "text_muted": "#7C6499",
            },
        }
        self.current_theme_name = "Obsidian Cyan"

        # State & Data
        self.presets = self._load_presets()
        self.search_filter = ""
        self.category_filter = "Todos"
        self.selected_game = self.presets[0] if self.presets else None
        self.detected_games = []
        self.active_cheats = {}
        self.active_cheat_objects = {}
        self.cheat_switches = {}
        self.cheat_cards = {}
        self.filter_buttons = {}
        self._registered_hotkeys = []
        self.was_connected = False

        # Core Modules v5.5
        self.mem = MemoryEngine(process_name=self.selected_game["process_name"] if self.selected_game else "")
        self.scanner = MemoryScanner()
        self.aob_lib = AOBLibrary()
        self.event_log = EventLog()
        self.patch_engine = PatchEngine(self.mem, self.event_log, self.aob_lib)
        self.hud = InGameHUDOverlay(register_hotkey=False)
        self.speedhack = SpeedhackController(self.mem)
        self.auto_detect_enabled = True

        self._build_layout()
        self.event_log.on_event = self._on_event_logged
        self.event_log.log("INFO", f"CheatCraft Studio v5.5 inicializado ({len(self.presets)} jogos no catálogo)")

        self._setup_game_hotkeys()
        self._start_cheat_enforcement_thread()
        self._start_steam_scan_async()
        self._start_process_monitor_async()

        self._insert_hotkey = None
        try:
            self._insert_hotkey = keyboard.add_hotkey(
                "insert",
                lambda: self.after(0, self._launch_hud) if not self._closing else None,
                suppress=False,
            )
        except Exception:
            pass

    def _theme(self):
        return self.themes[self.current_theme_name]

    def _on_event_logged(self, entry):
        if self._closing:
            return
        text = f"[{entry['time']}] [{entry['level']}] {entry['message']}"
        level_colors = {
            "OK": "#10B981",
            "WARN": "#F59E0B",
            "ERROR": "#EF4444",
            "INFO": self._theme()["text_secondary"],
        }
        color = level_colors.get(entry.get("level", "INFO"), self._theme()["text_secondary"])
        try:
            self.after(0, lambda t=text, c=color: self._update_footer_log(t, c))
        except Exception:
            pass

    def _update_footer_log(self, text, color):
        if self._closing or not hasattr(self, "footer_log_lbl"):
            return
        try:
            self.footer_log_lbl.configure(text=text, text_color=color)
        except Exception:
            pass

    def _load_presets(self):
        presets_path = os.path.join(os.path.dirname(__file__), "templates", "presets.json")
        if os.path.exists(presets_path):
            try:
                with open(presets_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("presets", [])
            except Exception as e:
                print(f"Erro ao carregar presets: {e}")
        return []

    def _save_presets(self):
        presets_path = os.path.join(os.path.dirname(__file__), "templates", "presets.json")
        try:
            with open(presets_path, "w", encoding="utf-8") as f:
                json.dump({"presets": self.presets}, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Erro ao salvar presets: {e}")

    def _build_layout(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        t = self._theme()

        # ------------------- SIDEBAR ESQUERDA -------------------
        self.sidebar_frame = ctk.CTkFrame(
            self, width=300, corner_radius=0, fg_color=t["bg_sidebar"], border_width=0
        )
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_propagate(False)
        sidebar = self.sidebar_frame

        # Brand Header
        brand_row = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand_row.pack(fill="x", padx=18, pady=(18, 2))

        self.logo_lbl = ctk.CTkLabel(
            brand_row,
            text="⚡ CHEATCRAFT",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=t["accent"],
        )
        self.logo_lbl.pack(side="left")

        self.version_pill = ctk.CTkLabel(
            brand_row,
            text="v5.5",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=t["accent"],
            fg_color=t["bg_surface"],
            corner_radius=6,
            padx=7,
            pady=2,
        )
        self.version_pill.pack(side="right")

        self.catalog_count_lbl = ctk.CTkLabel(
            sidebar,
            text=f"{len(self.presets)} jogos • Studio Universal & AoB",
            font=ctk.CTkFont(size=11),
            text_color=t["text_muted"],
        )
        self.catalog_count_lbl.pack(padx=18, pady=(0, 10), anchor="w")

        # Search Input
        self.search_entry = ctk.CTkEntry(
            sidebar,
            placeholder_text="🔍 Buscar jogo, processo ou engine...",
            height=32,
            corner_radius=8,
            fg_color=t["bg_surface"],
            border_color=t["border"],
            font=ctk.CTkFont(size=11),
        )
        self.search_entry.pack(padx=14, pady=(0, 8), fill="x")
        self.search_entry.bind("<KeyRelease>", self._on_search_changed)

        # Category Filter Pills
        filter_row = ctk.CTkFrame(sidebar, fg_color="transparent")
        filter_row.pack(fill="x", padx=14, pady=(0, 8))
        for cat in ("Todos", "Emuladores", "Com AoB"):
            btn = ctk.CTkButton(
                filter_row,
                text=cat,
                height=24,
                corner_radius=12,
                font=ctk.CTkFont(size=10, weight="bold"),
                command=lambda c=cat: self._set_category_filter(c),
            )
            btn.pack(side="left", expand=True, fill="x", padx=2)
            self.filter_buttons[cat] = btn
        self._refresh_filter_pills()

        # Games Scrollable List
        self.games_scroll = ctk.CTkScrollableFrame(sidebar, fg_color="transparent")
        self.games_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self._render_game_list()

        # Bottom Utility Dock (2x2)
        dock = ctk.CTkFrame(
            sidebar, fg_color=t["bg_surface"], corner_radius=10, border_width=1, border_color=t["border"]
        )
        dock.pack(fill="x", padx=12, pady=(4, 8))
        dock.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            dock,
            text="📥 Importar .CT",
            height=30,
            corner_radius=7,
            fg_color=t["bg_card"],
            hover_color=t["border"],
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._import_external_ct,
        ).grid(row=0, column=0, padx=(6, 3), pady=(6, 3), sticky="ew")

        ctk.CTkButton(
            dock,
            text="➕ Novo Jogo",
            height=30,
            corner_radius=7,
            fg_color=t["bg_card"],
            hover_color=t["border"],
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._open_new_game_modal,
        ).grid(row=0, column=1, padx=(3, 6), pady=(6, 3), sticky="ew")

        ctk.CTkButton(
            dock,
            text="🌐 Cloud Hub",
            height=28,
            corner_radius=7,
            fg_color=t["bg_card"],
            hover_color=t["border"],
            font=ctk.CTkFont(size=11),
            command=self._sync_cloud,
        ).grid(row=1, column=0, padx=(6, 3), pady=(3, 6), sticky="ew")

        ctk.CTkButton(
            dock,
            text="🔄 Steam Scan",
            height=28,
            corner_radius=7,
            fg_color=t["bg_card"],
            hover_color=t["border"],
            font=ctk.CTkFont(size=11),
            command=self._manual_steam_scan,
        ).grid(row=1, column=1, padx=(3, 6), pady=(3, 6), sticky="ew")

        # Theme Selector Row
        theme_bar = ctk.CTkFrame(sidebar, fg_color="transparent")
        theme_bar.pack(fill="x", padx=14, pady=(0, 14))

        ctk.CTkLabel(
            theme_bar, text="🎨 Skin:", font=ctk.CTkFont(size=11, weight="bold"), text_color=t["text_muted"]
        ).pack(side="left")

        self.theme_combo = ctk.CTkComboBox(
            theme_bar,
            values=list(self.themes.keys()),
            width=185,
            height=26,
            font=ctk.CTkFont(size=11),
            fg_color=t["bg_surface"],
            border_color=t["border"],
            command=self._on_theme_changed,
        )
        self.theme_combo.set(self.current_theme_name)
        self.theme_combo.pack(side="right")

        # ------------------- MAIN WORKSPACE (DIREITA) -------------------
        self.main_content_frame = ctk.CTkFrame(self, fg_color=t["bg_main"], corner_radius=0)
        self.main_content_frame.grid(row=0, column=1, sticky="nsew")
        self.main_content_frame.grid_columnconfigure(0, weight=1)
        self.main_content_frame.grid_rowconfigure(2, weight=1)
        main_content = self.main_content_frame

        # 1. Hero Game Header Card
        self.hero_card = ctk.CTkFrame(
            main_content,
            fg_color=t["bg_surface"],
            corner_radius=14,
            border_width=1,
            border_color=t["border"],
        )
        self.hero_card.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))

        hero_left = ctk.CTkFrame(self.hero_card, fg_color="transparent")
        hero_left.pack(side="left", fill="both", expand=True, padx=18, pady=14)

        self.game_header_title = ctk.CTkLabel(
            hero_left,
            text=self.selected_game["game_name"] if self.selected_game else "Selecione um Jogo",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=t["text_primary"],
            anchor="w",
        )
        self.game_header_title.pack(fill="x")

        self.game_meta_lbl = ctk.CTkLabel(
            hero_left,
            text=self._format_game_meta(self.selected_game),
            font=ctk.CTkFont(size=11),
            text_color=t["text_secondary"],
            anchor="w",
        )
        self.game_meta_lbl.pack(fill="x", pady=(2, 0))

        hero_right = ctk.CTkFrame(self.hero_card, fg_color="transparent")
        hero_right.pack(side="right", padx=18, pady=14)

        self.build_trainer_btn = ctk.CTkButton(
            hero_right,
            text="🏭 Criar Trainer",
            height=34,
            corner_radius=9,
            fg_color=t["accent"],
            hover_color=t["accent_hover"],
            text_color="#051018",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._open_trainer_builder_modal,
        )
        self.build_trainer_btn.pack(side="top", anchor="e", pady=(0, 6))

        self.status_badge = ctk.CTkLabel(
            hero_right,
            text="● Desconectado",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#EF4444",
            fg_color=t["bg_main"],
            corner_radius=8,
            padx=10,
            pady=3,
        )
        self.status_badge.pack(side="top", anchor="e")

        # 2. Compact Unified Speedhack & Tools Bar
        self.toolbar_card = ctk.CTkFrame(
            main_content,
            fg_color=t["bg_surface"],
            corner_radius=10,
            border_width=1,
            border_color=t["border"],
        )
        self.toolbar_card.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))

        tools_row = ctk.CTkFrame(self.toolbar_card, fg_color="transparent")
        tools_row.pack(fill="x", padx=12, pady=(8, 4))

        tool_specs = [
            ("🔍 Scanner", "#059669", "#047857", self._open_scanner_modal),
            ("➕ Cheat", t["bg_card"], t["border"], self._open_add_cheat_modal),
            ("📄 .CT", "#0284C7", "#0369A1", self._export_cheat_table),
            ("💾 Saves", "#5B21B6", "#6D28D9", self._open_save_vault_modal),
            ("🤖 AI", "#4C1D95", "#5B21B6", self._open_ai_assistant_modal),
            ("🪟 HUD", "#334155", "#475569", self._launch_hud),
            ("📋 Log", "#1E293B", "#334155", self._open_event_log_modal),
        ]
        for label, fg, hov, cmd in tool_specs:
            ctk.CTkButton(
                tools_row,
                text=label,
                height=30,
                corner_radius=7,
                fg_color=fg,
                hover_color=hov,
                font=ctk.CTkFont(size=11, weight="bold"),
                command=cmd,
            ).pack(side="left", padx=(0, 6), expand=True, fill="x")

        speed_row = ctk.CTkFrame(self.toolbar_card, fg_color="transparent")
        speed_row.pack(fill="x", padx=12, pady=(2, 8))

        ctk.CTkLabel(
            speed_row,
            text="⏱️ Speedhack:",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=t["text_secondary"],
        ).pack(side="left", padx=(0, 8))

        self.speed_slider = ctk.CTkSlider(
            speed_row,
            from_=0.25,
            to=5.0,
            number_of_steps=19,
            button_color=t["accent"],
            progress_color=t["accent"],
            command=self._on_speed_changed,
        )
        self.speed_slider.set(1.0)
        self.speed_slider.pack(side="left", fill="x", expand=True, padx=6)

        self.speed_val_lbl = ctk.CTkLabel(
            speed_row, text="1.00x", width=62, font=ctk.CTkFont(family="Consolas", size=11, weight="bold")
        )
        self.speed_val_lbl.pack(side="left", padx=4)

        ctk.CTkButton(
            speed_row,
            text="Reset 1x",
            width=68,
            height=24,
            corner_radius=6,
            fg_color=t["bg_card"],
            hover_color=t["border"],
            font=ctk.CTkFont(size=10),
            command=self._reset_speed,
        ).pack(side="right")

        # 3. Cheats List Container
        self.cheats_container = ctk.CTkScrollableFrame(
            main_content,
            label_text="MODIFICADORES DE MEMÓRIA & CHEATS",
            label_text_color=t["text_muted"],
            fg_color=t["bg_surface"],
            corner_radius=12,
        )
        self.cheats_container.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 8))
        self._render_cheats_list()

        # 4. Live Diagnostic Footer Bar
        self.footer_bar = ctk.CTkFrame(
            main_content,
            fg_color=t["bg_surface"],
            corner_radius=8,
            height=30,
            border_width=1,
            border_color=t["border"],
        )
        self.footer_bar.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 12))
        self.footer_bar.grid_propagate(False)

        self.footer_log_lbl = ctk.CTkLabel(
            self.footer_bar,
            text="Inicializando logs...",
            font=ctk.CTkFont(family="Consolas", size=10),
            text_color=t["text_secondary"],
            anchor="w",
        )
        self.footer_log_lbl.pack(side="left", fill="x", expand=True, padx=12)

        ctk.CTkButton(
            self.footer_bar,
            text="Ver Log →",
            width=74,
            height=20,
            corner_radius=5,
            fg_color=t["bg_card"],
            hover_color=t["border"],
            font=ctk.CTkFont(size=10, weight="bold"),
            command=self._open_event_log_modal,
        ).pack(side="right", padx=8, pady=4)

    def _format_game_meta(self, game_dict):
        if not game_dict:
            return "Nenhum jogo selecionado"
        eng = game_dict.get("engine_type", "Nativo / Custom")
        proc = game_dict.get("process_name", "—")
        count = len(game_dict.get("cheats", []))
        return f"⚙️ {eng}   •   📄 {proc}   •   🎯 {count} cheat(s)"

    def _update_catalog_count(self):
        if hasattr(self, "catalog_count_lbl"):
            self.catalog_count_lbl.configure(text=f"{len(self.presets)} jogos • Studio Universal & AoB")

    def _set_category_filter(self, category):
        self.category_filter = category
        self._refresh_filter_pills()
        self._render_game_list()

    def _refresh_filter_pills(self):
        t = self._theme()
        for cat, btn in self.filter_buttons.items():
            active = (cat == self.category_filter)
            btn.configure(
                fg_color=t["accent"] if active else t["bg_surface"],
                hover_color=t["accent_hover"] if active else t["bg_card"],
                text_color="#051018" if active else t["text_secondary"],
            )

    def _game_has_aob(self, game_dict):
        proc = game_dict.get("process_name", "")
        if any(c.get("aob_id") or c.get("aob_pattern") or c.get("aob") for c in game_dict.get("cheats", [])):
            return True
        if proc and self.aob_lib.find_signatures(process_name=proc):
            return True
        return False

    def _on_theme_changed(self, new_theme):
        if new_theme not in self.themes:
            return
        self.current_theme_name = new_theme
        t = self._theme()

        self.sidebar_frame.configure(fg_color=t["bg_sidebar"])
        self.main_content_frame.configure(fg_color=t["bg_main"])
        self.logo_lbl.configure(text_color=t["accent"])
        self.version_pill.configure(text_color=t["accent"], fg_color=t["bg_surface"])
        self.hero_card.configure(fg_color=t["bg_surface"], border_color=t["border"])
        self.toolbar_card.configure(fg_color=t["bg_surface"], border_color=t["border"])
        self.cheats_container.configure(fg_color=t["bg_surface"])
        self.footer_bar.configure(fg_color=t["bg_surface"], border_color=t["border"])
        self.build_trainer_btn.configure(fg_color=t["accent"], hover_color=t["accent_hover"])
        self.speed_slider.configure(button_color=t["accent"], progress_color=t["accent"])

        if self.hud:
            self.hud.crosshair_color = t["accent"]

        self._refresh_filter_pills()
        self._render_game_list()
        self._render_cheats_list()

    def _on_search_changed(self, event=None):
        self.search_filter = self.search_entry.get().strip().lower()
        self._render_game_list()

    def _render_game_list(self):
        for widget in self.games_scroll.winfo_children():
            widget.destroy()

        t = self._theme()
        filtered_presets = []
        for g in self.presets:
            if self.category_filter == "Emuladores" and not EmulatorManager.is_emulator(g.get("process_name", "")):
                continue
            if self.category_filter == "Com AoB" and not self._game_has_aob(g):
                continue
            if self.search_filter:
                hay = f"{g.get('game_name', '')} {g.get('engine_type', '')} {g.get('process_name', '')}".lower()
                if self.search_filter not in hay:
                    continue
            filtered_presets.append(g)

        if not filtered_presets:
            ctk.CTkLabel(
                self.games_scroll,
                text="Nenhum jogo encontrado",
                text_color=t["text_muted"],
                font=ctk.CTkFont(size=11),
            ).pack(pady=16)
            return

        for g in filtered_presets:
            is_active = self.selected_game and self.selected_game.get("id") == g.get("id")
            is_emu = EmulatorManager.is_emulator(g.get("process_name", ""))
            icon = "🕹️" if is_emu else "🎮"
            count = len(g.get("cheats", []))

            btn = ctk.CTkButton(
                self.games_scroll,
                text=f"{icon}  {g['game_name']}  ({count})",
                anchor="w",
                height=34,
                corner_radius=8,
                fg_color=t["bg_card_active"] if is_active else "transparent",
                hover_color=t["bg_card"] if not is_active else t["bg_card_active"],
                border_width=1 if is_active else 0,
                border_color=t["accent"] if is_active else t["border"],
                text_color=t["accent"] if is_active else t["text_primary"],
                font=ctk.CTkFont(size=12, weight="bold" if is_active else "normal"),
                command=lambda item=g: self._select_game(item),
            )
            btn.pack(fill="x", pady=2, padx=2)

    def _select_game(self, game_dict):
        self.selected_game = game_dict
        self.mem.process_name = game_dict.get("process_name", "")
        self.game_header_title.configure(text=game_dict["game_name"])
        self.game_meta_lbl.configure(text=self._format_game_meta(game_dict))
        self.status_badge.configure(text=f"● Verificando ({self.mem.process_name})...", text_color="#F59E0B")
        self.event_log.log("INFO", f"Jogo selecionado: {game_dict['game_name']} ({self.mem.process_name})")
        self._setup_game_hotkeys()
        self._render_game_list()
        self._render_cheats_list()

        if self.hud and self.hud.root and self.selected_game:
            hud_dict = {c["description"]: self.active_cheats.get(c["id"], False) for c in self.selected_game.get("cheats", [])}
            self.hud.update_cheats(hud_dict)

    def _setup_game_hotkeys(self):
        for hk in self._registered_hotkeys:
            try:
                keyboard.remove_hotkey(hk)
            except Exception:
                pass
        self._registered_hotkeys.clear()

        if not self.selected_game or not self.selected_game.get("cheats"):
            return

        for cheat in self.selected_game["cheats"]:
            hk_raw = str(cheat.get("hotkey", "")).strip()
            if hk_raw and hk_raw.lower() not in ("none", "nenhum", ""):
                norm_key = hk_raw.lower().replace("numpad ", "num ").replace("numpad", "num ")
                try:
                    hk = keyboard.add_hotkey(
                        norm_key,
                        lambda c=cheat: self.after(
                            0,
                            lambda: self._toggle_live_cheat(
                                c["id"], c, force_val=not self.active_cheats.get(c["id"], False)
                            ),
                        ) if not self._closing else None,
                        suppress=False,
                    )
                    self._registered_hotkeys.append(hk)
                except Exception:
                    pass

    def _render_cheats_list(self):
        for widget in self.cheats_container.winfo_children():
            widget.destroy()

        self.cheat_switches.clear()
        self.cheat_cards.clear()
        t = self._theme()

        if not self.selected_game or not self.selected_game.get("cheats"):
            ctk.CTkLabel(
                self.cheats_container,
                text="Nenhum cheat configurado para este jogo ainda.\nUse '🔍 Scanner' ou '➕ Cheat' para criar o seu.",
                text_color=t["text_muted"],
                font=ctk.CTkFont(size=12),
            ).pack(pady=48)
            return

        for cheat in self.selected_game["cheats"]:
            cid = cheat["id"]
            is_active = self.active_cheats.get(cid, False)

            card = ctk.CTkFrame(
                self.cheats_container,
                corner_radius=10,
                fg_color=t["bg_card_active"] if is_active else t["bg_card"],
                border_width=1,
                border_color=t["accent"] if is_active else t["border"],
            )
            card.pack(fill="x", pady=5, padx=6)
            self.cheat_cards[cid] = card

            info_box = ctk.CTkFrame(card, fg_color="transparent")
            info_box.pack(side="left", fill="both", expand=True, padx=14, pady=10)

            top_line = ctk.CTkFrame(info_box, fg_color="transparent")
            top_line.pack(fill="x")

            ctk.CTkLabel(
                top_line,
                text=cheat.get("description", cid),
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color=t["text_primary"],
                anchor="w",
            ).pack(side="left")

            ctype = str(cheat.get("type", "4 Bytes")).upper()
            badge_color = "#7C3AED" if "PATCH" in ctype or "SCRIPT" in ctype else "#0F766E" if "FLOAT" in ctype else "#1D4ED8"
            ctk.CTkLabel(
                top_line,
                text=ctype,
                font=ctk.CTkFont(size=9, weight="bold"),
                text_color="#FFFFFF",
                fg_color=badge_color,
                corner_radius=5,
                padx=6,
                pady=1,
            ).pack(side="left", padx=(8, 4))

            hk = str(cheat.get("hotkey", "")).strip()
            if hk and hk.lower() not in ("none", "nenhum", ""):
                ctk.CTkLabel(
                    top_line,
                    text=hk.upper(),
                    font=ctk.CTkFont(family="Consolas", size=9, weight="bold"),
                    text_color=t["accent"],
                    fg_color=t["bg_surface"],
                    corner_radius=5,
                    padx=6,
                    pady=1,
                ).pack(side="left", padx=(2, 0))

            offsets_str = ", ".join(hex(o) for o in cheat.get("offsets", []))
            aob_txt = cheat.get("aob_pattern") or cheat.get("aob") or cheat.get("aob_id")
            if aob_txt:
                sub_text = f"AoB: {aob_txt}"
                if cheat.get("patch_bytes"):
                    sub_text += f"  •  Patch: {cheat['patch_bytes']}"
            else:
                val_txt = cheat.get("default_value", cheat.get("value", ""))
                sub_text = f"{cheat.get('address', '—')}  •  Offsets: [{offsets_str}]"
                if val_txt != "":
                    sub_text += f"  •  Alvo: {val_txt}"

            ctk.CTkLabel(
                info_box,
                text=sub_text,
                font=ctk.CTkFont(family="Consolas", size=10),
                text_color=t["text_muted"],
                anchor="w",
            ).pack(fill="x", pady=(3, 0))

            actions_box = ctk.CTkFrame(card, fg_color="transparent")
            actions_box.pack(side="right", padx=(0, 12))

            ctk.CTkButton(
                actions_box,
                text="🗑️",
                width=30,
                height=28,
                corner_radius=6,
                fg_color="#3A1D24",
                hover_color="#592632",
                command=lambda c=cheat: self._delete_cheat(c),
            ).pack(side="right", padx=(4, 0))

            ctk.CTkButton(
                actions_box,
                text="✏️",
                width=30,
                height=28,
                corner_radius=6,
                fg_color=t["bg_surface"],
                hover_color=t["border"],
                command=lambda c=cheat: self._open_edit_cheat_modal(c),
            ).pack(side="right", padx=(4, 0))

            switch = ctk.CTkSwitch(
                actions_box,
                text="",
                width=42,
                progress_color=t["accent"],
                command=lambda c_id=cid, c=cheat: self._toggle_live_cheat(c_id, c),
            )
            if is_active:
                switch.select()
            else:
                switch.deselect()
            switch.pack(side="right", padx=(0, 6))
            self.cheat_switches[cid] = switch

        if hasattr(self, "game_meta_lbl"):
            self.game_meta_lbl.configure(text=self._format_game_meta(self.selected_game))

    def _toggle_live_cheat(self, cheat_id, cheat, force_val=None):
        if force_val is not None:
            new_val = force_val
        else:
            curr = self.active_cheats.get(cheat_id, False)
            new_val = not curr

        cheat_type = str(cheat.get("type", "")).lower()
        is_patch = cheat_type in ("aob patch", "byte patch")

        if is_patch:
            if new_val:
                cheat["_process_name"] = self.selected_game.get("process_name", "") if self.selected_game else ""
                ok, _ = self.patch_engine.apply_patch(cheat_id, cheat)
                if not ok:
                    self.active_cheats[cheat_id] = False
                    self.active_cheat_objects.pop(cheat_id, None)
                    sw = self.cheat_switches.get(cheat_id)
                    if sw:
                        try:
                            sw.deselect()
                        except Exception:
                            pass
                    return
                self.active_cheats[cheat_id] = True
                self.active_cheat_objects[cheat_id] = cheat
            else:
                self.patch_engine.revert_patch(cheat_id)
                self.active_cheats[cheat_id] = False
                self.active_cheat_objects.pop(cheat_id, None)
        else:
            self.active_cheats[cheat_id] = new_val
            if new_val:
                cheat["_process_name"] = self.selected_game.get("process_name", "") if self.selected_game else ""
                self.active_cheat_objects[cheat_id] = cheat
            else:
                self.active_cheat_objects.pop(cheat_id, None)
            self.event_log.log(
                "INFO",
                f"Cheat '{cheat.get('description', cheat_id)}' {'ATIVADO' if new_val else 'DESATIVADO'}",
            )

        sw = self.cheat_switches.get(cheat_id)
        if sw:
            try:
                if new_val and sw.get() != 1:
                    sw.select()
                elif not new_val and sw.get() != 0:
                    sw.deselect()
            except Exception:
                pass

        card = self.cheat_cards.get(cheat_id)
        if card:
            t = self._theme()
            try:
                card.configure(
                    fg_color=t["bg_card_active"] if new_val else t["bg_card"],
                    border_color=t["accent"] if new_val else t["border"],
                )
            except Exception:
                pass

        if new_val:
            SoundFeedback.play_cheat_on()
        else:
            SoundFeedback.play_cheat_off()

        if self.hud and self.hud.root and self.selected_game:
            hud_dict = {c["description"]: self.active_cheats.get(c["id"], False) for c in self.selected_game.get("cheats", [])}
            self.hud.update_cheats(hud_dict)

    def _start_cheat_enforcement_thread(self):
        def _enforce_loop():
            while not self._closing:
                try:
                    if self.mem.is_connected and self.mem.pm:
                        active_items = list(self.active_cheat_objects.items())
                        connected_proc = getattr(self.mem, "_connected_process_name", "").lower()

                        for cid, cheat in active_items:
                            if not self.active_cheats.get(cid, False):
                                continue

                            cheat_proc = cheat.get("_process_name", "").lower()
                            if cheat_proc and connected_proc and cheat_proc != connected_proc:
                                continue

                            cheat_type = str(cheat.get("type", "4 Bytes")).lower()
                            if cheat_type in ("aob patch", "byte patch"):
                                continue

                            offsets = cheat.get("offsets", [])
                            resolved_aob = cheat.get("_resolved_aob_addr")
                            if resolved_aob and not offsets:
                                resolved_addr = resolved_aob
                            else:
                                addr_spec = cheat.get("address", cheat.get("base_offset"))
                                if addr_spec is None:
                                    continue
                                resolved_addr = self.mem.resolve_pointer(addr_spec, offsets)

                            if not resolved_addr or resolved_addr <= 0:
                                continue

                            raw_val = cheat.get("default_value", cheat.get("value"))

                            if "float" in cheat_type:
                                val = float(raw_val) if raw_val is not None else 100.0
                                self.mem.write_float(resolved_addr, val)
                            elif "double" in cheat_type:
                                val = float(raw_val) if raw_val is not None else 100.0
                                self.mem.write_double(resolved_addr, val)
                            elif any(tp in cheat_type for tp in ("byte", "int", "binary")):
                                val = int(raw_val) if raw_val is not None else 999
                                self.mem.write_int(resolved_addr, val)
                except Exception:
                    pass
                time.sleep(0.05)

        threading.Thread(target=_enforce_loop, daemon=True).start()

    def _delete_cheat(self, cheat):
        if not self.selected_game:
            return
        desc = cheat.get("description", "Cheat")
        if messagebox.askyesno("Excluir Cheat", f"Tem certeza que deseja remover o cheat:\n'{desc}'?"):
            cid = cheat["id"]
            if self.active_cheats.get(cid):
                self._toggle_live_cheat(cid, cheat, force_val=False)

            self.selected_game["cheats"] = [c for c in self.selected_game.get("cheats", []) if c["id"] != cid]
            self._save_presets()
            self._setup_game_hotkeys()
            self._render_game_list()
            self._render_cheats_list()

    def _open_edit_cheat_modal(self, cheat):
        """Permite editar todos os campos de um cheat existente."""
        if not self.selected_game or not cheat:
            return

        modal = ctk.CTkToplevel(self)
        modal.title(f"✏️ Editar Cheat — {cheat.get('description', '')}")
        modal.geometry("480x580")
        modal.resizable(False, False)

        ctk.CTkLabel(modal, text="Nome / Descrição:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(14, 2))
        desc_entry = ctk.CTkEntry(modal)
        desc_entry.insert(0, str(cheat.get("description", "")))
        desc_entry.pack(fill="x", padx=20)

        row_tv = ctk.CTkFrame(modal, fg_color="transparent")
        row_tv.pack(fill="x", padx=20, pady=(10, 0))
        left_tv = ctk.CTkFrame(row_tv, fg_color="transparent")
        left_tv.pack(side="left", fill="x", expand=True, padx=(0, 6))
        right_tv = ctk.CTkFrame(row_tv, fg_color="transparent")
        right_tv.pack(side="right", fill="x", expand=True, padx=(6, 0))

        ctk.CTkLabel(left_tv, text="Tipo:", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        type_combo = ctk.CTkComboBox(left_tv, values=["4 Bytes", "Float", "Double", "Binary", "AoB Patch", "Auto Assembler Script"])
        type_combo.set(str(cheat.get("type", "4 Bytes")))
        type_combo.pack(fill="x")

        ctk.CTkLabel(right_tv, text="Valor Padrão:", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        val_entry = ctk.CTkEntry(right_tv)
        val_entry.insert(0, str(cheat.get("default_value", cheat.get("value", ""))))
        val_entry.pack(fill="x")

        ctk.CTkLabel(modal, text="Hotkey (ex: NUMPAD 1):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        hk_entry = ctk.CTkEntry(modal)
        hk_entry.insert(0, str(cheat.get("hotkey", "None")))
        hk_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Endereço / Módulo Base:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        addr_entry = ctk.CTkEntry(modal)
        addr_entry.insert(0, str(cheat.get("address", "")))
        addr_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Offsets (separados por vírgula):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        offs_entry = ctk.CTkEntry(modal)
        offs_entry.insert(0, ", ".join(hex(o) for o in cheat.get("offsets", [])))
        offs_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Assinatura AoB (opcional):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        aob_entry = ctk.CTkEntry(modal)
        aob_entry.insert(0, str(cheat.get("aob_pattern") or cheat.get("aob") or ""))
        aob_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Bytes do Patch em Hex (para AoB Patch):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        patch_entry = ctk.CTkEntry(modal)
        patch_entry.insert(0, str(cheat.get("patch_bytes", "")))
        patch_entry.pack(fill="x", padx=20)

        def _save_edit():
            desc = desc_entry.get().strip()
            if not desc:
                return
            cheat["description"] = desc
            ctype = type_combo.get()
            cheat["type"] = ctype
            cheat["hotkey"] = hk_entry.get().strip() or "None"
            cheat["address"] = addr_entry.get().strip() or f'"{self.selected_game["process_name"]}"+0'

            raw_val = val_entry.get().strip()
            if raw_val != "":
                try:
                    cheat["default_value"] = float(raw_val) if ("float" in ctype.lower() or "double" in ctype.lower()) else int(raw_val)
                except ValueError:
                    pass

            parsed_offsets = []
            for off in offs_entry.get().strip().split(","):
                off_c = off.strip()
                if not off_c:
                    continue
                try:
                    parsed_offsets.append(int(off_c, 16) if "0x" in off_c.lower() else int(off_c))
                except ValueError:
                    pass
            cheat["offsets"] = parsed_offsets

            aob_val = aob_entry.get().strip()
            if aob_val:
                cheat["aob_pattern"] = aob_val
            else:
                cheat.pop("aob_pattern", None)

            patch_val = patch_entry.get().strip()
            if patch_val:
                cheat["patch_bytes"] = patch_val
            else:
                cheat.pop("patch_bytes", None)

            self._save_presets()
            self._setup_game_hotkeys()
            self._render_cheats_list()
            self.event_log.log("INFO", f"Cheat '{desc}' atualizado")
            modal.destroy()

        ctk.CTkButton(
            modal, text="💾 Salvar Alterações", fg_color="#059669", hover_color="#047857", command=_save_edit
        ).pack(fill="x", padx=20, pady=20)
        return modal

    def _open_trainer_builder_modal(self):
        """Gera um trainer standalone exclusivo para o jogo selecionado."""
        if not self.selected_game:
            messagebox.showwarning("Criar Trainer", "Selecione um jogo primeiro.")
            return

        game = self.selected_game
        suggestion = TrainerBuilder.suggest_config(game, aob_library=self.aob_lib)
        t = self._theme()

        modal = ctk.CTkToplevel(self)
        modal.title(f"🏭 Criar Trainer Standalone — {game['game_name']}")
        modal.geometry("560x660")
        modal.resizable(False, False)

        ctk.CTkLabel(
            modal,
            text=f"Fábrica de Trainer: {game['game_name']}",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=t["accent"],
        ).pack(anchor="w", padx=20, pady=(16, 2))

        ctk.CTkLabel(
            modal,
            text=f"Gera uma pasta portátil com trainer próprio, manifest JSON, AoBs embutidos ({len(suggestion['aob_signatures'])}), .bat e .spec PyInstaller.",
            font=ctk.CTkFont(size=11),
            text_color=t["text_secondary"],
            wraplength=520,
            justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 12))

        form = ctk.CTkFrame(modal, fg_color=t["bg_surface"], corner_radius=10, border_width=1, border_color=t["border"])
        form.pack(fill="x", padx=20, pady=(0, 10))

        ctk.CTkLabel(form, text="Título do Trainer:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=14, pady=(10, 2))
        title_entry = ctk.CTkEntry(form)
        title_entry.insert(0, suggestion["trainer_title"])
        title_entry.pack(fill="x", padx=14)

        row_meta = ctk.CTkFrame(form, fg_color="transparent")
        row_meta.pack(fill="x", padx=14, pady=(8, 12))

        col_v = ctk.CTkFrame(row_meta, fg_color="transparent")
        col_v.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkLabel(col_v, text="Versão:", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        ver_entry = ctk.CTkEntry(col_v)
        ver_entry.insert(0, suggestion["version"])
        ver_entry.pack(fill="x")

        col_a = ctk.CTkFrame(row_meta, fg_color="transparent")
        col_a.pack(side="left", fill="x", expand=True, padx=6)
        ctk.CTkLabel(col_a, text="Autor:", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        author_entry = ctk.CTkEntry(col_a)
        author_entry.insert(0, suggestion["author"])
        author_entry.pack(fill="x")

        col_c = ctk.CTkFrame(row_meta, fg_color="transparent")
        col_c.pack(side="right", fill="x", expand=True, padx=(6, 0))
        ctk.CTkLabel(col_c, text="Cor Accent:", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        color_entry = ctk.CTkEntry(col_c)
        color_entry.insert(0, suggestion["accent_color"])
        color_entry.pack(fill="x")

        # Cheat selection checkboxes
        cheats_box = ctk.CTkScrollableFrame(modal, label_text="CHEATS INCLUÍDOS NO TRAINER", height=180)
        cheats_box.pack(fill="both", expand=True, padx=20, pady=(0, 8))

        cheat_vars = {}
        for cheat in game.get("cheats", []):
            var = ctk.BooleanVar(value=True)
            cb = ctk.CTkCheckBox(
                cheats_box,
                text=f"{cheat.get('description', cheat['id'])}  [{cheat.get('type', '4 Bytes')}]",
                variable=var,
            )
            cb.pack(anchor="w", padx=10, pady=4)
            cheat_vars[cheat["id"]] = var

        include_aob_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            modal,
            text=f"Embutir {len(suggestion['aob_signatures'])} assinatura(s) AoB desta engine/jogo",
            variable=include_aob_var,
        ).pack(anchor="w", padx=20, pady=(0, 8))

        status_lbl = ctk.CTkLabel(modal, text="", font=ctk.CTkFont(size=11), text_color=t["text_secondary"], wraplength=520)
        status_lbl.pack(anchor="w", padx=20, pady=(0, 6))

        last_result = {"output_dir": None, "runner_path": None}

        def _generate():
            selected_ids = [cid for cid, v in cheat_vars.items() if v.get()]
            out_root = os.path.join(os.path.dirname(__file__), "exports", "trainers")
            res = TrainerBuilder.build_trainer(
                game_dict=game,
                output_root=out_root,
                options={
                    "trainer_title": title_entry.get().strip(),
                    "version": ver_entry.get().strip() or "1.0.0",
                    "author": author_entry.get().strip() or "CheatCraft Studio",
                    "accent_color": color_entry.get().strip() or suggestion["accent_color"],
                    "selected_cheat_ids": selected_ids,
                    "include_aob_signatures": include_aob_var.get(),
                },
                aob_library=self.aob_lib,
            )
            if res.get("success"):
                last_result["output_dir"] = res["output_dir"]
                last_result["runner_path"] = res["runner_path"]
                status_lbl.configure(
                    text=f"✅ Gerado em: {res['output_dir']} ({res['cheat_count']} cheats, {res['aob_count']} AoBs)",
                    text_color="#10B981",
                )
                self.event_log.log("OK", f"Trainer standalone criado para {game['game_name']}: {res['output_dir']}")
                run_btn.configure(state="normal")
                open_btn.configure(state="normal")
                exe_btn.configure(state="normal")
            else:
                status_lbl.configure(text=f"❌ {res.get('message', 'Erro ao gerar')}", text_color="#EF4444")

        def _run_generated():
            if last_result["runner_path"] and os.path.exists(last_result["runner_path"]):
                subprocess.Popen([sys.executable, last_result["runner_path"]], cwd=last_result["output_dir"])

        def _open_folder():
            if last_result["output_dir"] and os.path.exists(last_result["output_dir"]):
                try:
                    os.startfile(last_result["output_dir"])
                except Exception:
                    pass

        def _compile_exe():
            if not last_result["output_dir"]:
                return
            status_lbl.configure(text="Compilando .EXE com PyInstaller...", text_color="#F59E0B")
            exe_btn.configure(state="disabled")

            def _worker():
                ok, info = TrainerBuilder.compile_exe(last_result["output_dir"], python_exe=sys.executable)
                if not self._closing and modal.winfo_exists():
                    modal.after(0, lambda: (
                        status_lbl.configure(
                            text=f"✅ EXE gerado: {info}" if ok else f"⚠️ {info}",
                            text_color="#10B981" if ok else "#F59E0B",
                        ),
                        exe_btn.configure(state="normal"),
                    ))

            threading.Thread(target=_worker, daemon=True).start()

        ctk.CTkButton(
            modal,
            text="🚀 Gerar Trainer Standalone",
            height=36,
            fg_color=t["accent"],
            hover_color=t["accent_hover"],
            text_color="#051018",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=_generate,
        ).pack(fill="x", padx=20, pady=(0, 8))

        post_row = ctk.CTkFrame(modal, fg_color="transparent")
        post_row.pack(fill="x", padx=20, pady=(0, 16))

        run_btn = ctk.CTkButton(post_row, text="▶ Testar Trainer", state="disabled", fg_color="#059669", hover_color="#047857", command=_run_generated)
        run_btn.pack(side="left", expand=True, fill="x", padx=(0, 4))

        open_btn = ctk.CTkButton(post_row, text="📂 Abrir Pasta", state="disabled", fg_color="#334155", hover_color="#475569", command=_open_folder)
        open_btn.pack(side="left", expand=True, fill="x", padx=4)

        exe_btn = ctk.CTkButton(post_row, text="📦 Compilar .EXE", state="disabled", fg_color="#7C3AED", hover_color="#6D28D9", command=_compile_exe)
        exe_btn.pack(side="right", expand=True, fill="x", padx=(4, 0))

        return modal

    def _open_save_vault_modal(self):
        if not self.selected_game:
            return

        game_id = self.selected_game.get("id", "")
        game_name = self.selected_game.get("game_name", "")

        modal = ctk.CTkToplevel(self)
        modal.title(f"💾 Save Game Vault - {game_name}")
        modal.geometry("540x440")
        modal.resizable(False, False)

        ctk.CTkLabel(
            modal,
            text=f"Gerenciador de Saves: {game_name}",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=self._theme()["accent"],
        ).pack(pady=(15, 4), padx=20, anchor="w")

        save_loc = SaveGameVault.find_save_folder(game_id)
        loc_str = save_loc if save_loc else "Pasta de Save não detectada automaticamente"
        ctk.CTkLabel(
            modal,
            text=f"Local do Save: {loc_str}",
            font=ctk.CTkFont(size=10),
            text_color="#94A3B8",
            wraplength=500,
            justify="left",
        ).pack(padx=20, pady=(0, 10), anchor="w")

        btn_frame = ctk.CTkFrame(modal, fg_color="transparent")
        btn_frame.pack(fill="x", padx=20, pady=5)

        backups_box = ctk.CTkScrollableFrame(modal, label_text="BACKUPS DISPONÍVEIS", height=200)
        backups_box.pack(fill="both", expand=True, padx=20, pady=10)

        def refresh_backups_list():
            for widget in backups_box.winfo_children():
                widget.destroy()

            b_list = SaveGameVault.list_backups(game_id)
            if not b_list:
                ctk.CTkLabel(backups_box, text="Nenhum backup criado ainda.", text_color="#64748B").pack(pady=20)
                return

            for b in b_list:
                row = ctk.CTkFrame(backups_box, corner_radius=6, fg_color="#172033")
                row.pack(fill="x", pady=3, padx=2)
                ctk.CTkLabel(row, text=f"{b['name']} ({b['date']})", font=ctk.CTkFont(size=11), anchor="w").pack(side="left", padx=10, pady=6)
                ctk.CTkButton(
                    row,
                    text="Restaurar",
                    width=70,
                    height=24,
                    fg_color="#059669",
                    hover_color="#047857",
                    font=ctk.CTkFont(size=10, weight="bold"),
                    command=lambda p=b["path"]: do_restore(p),
                ).pack(side="right", padx=6, pady=6)

        def do_backup():
            res = SaveGameVault.create_backup(game_id, custom_save_dir=save_loc)
            if res["success"]:
                messagebox.showinfo("Backup Criado!", res["message"])
                refresh_backups_list()
            else:
                messagebox.showerror("Erro de Backup", res["message"])

        def do_restore(b_path):
            if messagebox.askyesno("Restaurar SaveGame", "Tem certeza que deseja sobrescrever o save atual com este backup?"):
                res = SaveGameVault.restore_backup(game_id, b_path, custom_save_dir=save_loc)
                if res["success"]:
                    messagebox.showinfo("Sucesso!", res["message"])
                else:
                    messagebox.showerror("Erro", res["message"])

        ctk.CTkButton(
            btn_frame,
            text="💾 Criar Ponto de Restauração Agora",
            fg_color="#5B21B6",
            hover_color="#6D28D9",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=do_backup,
        ).pack(fill="x")

        refresh_backups_list()

    def _import_external_ct(self):
        file_path = filedialog.askopenfilename(
            title="Selecionar Tabela do Cheat Engine (.CT)",
            filetypes=[("Cheat Engine Table", "*.ct"), ("Todos os Arquivos", "*.*")],
        )
        if not file_path:
            return

        parsed_game = CheatTableImporter.parse_ct_file(file_path)
        if not parsed_game or not parsed_game.get("cheats"):
            messagebox.showwarning("Importador .CT", "Nenhum cheat válido foi encontrado dentro desta tabela .CT.")
            return

        ts = int(time.time())
        for idx, c in enumerate(parsed_game["cheats"]):
            c["id"] = f"imported_{ts}_{idx}"

        existing = next((p for p in self.presets if p["id"] == parsed_game["id"]), None)
        if existing:
            existing["cheats"].extend(parsed_game["cheats"])
            target_game = existing
        else:
            self.presets.append(parsed_game)
            target_game = parsed_game

        self._save_presets()
        self._update_catalog_count()
        self._select_game(target_game)
        self.event_log.log("OK", f"Tabela .CT importada: '{target_game['game_name']}' ({len(parsed_game['cheats'])} cheats)")
        messagebox.showinfo(
            "Tabela .CT Importada!",
            f"O jogo '{target_game['game_name']}' foi importado com {len(parsed_game['cheats'])} cheats com sucesso!",
        )

    def _on_speed_changed(self, val):
        val_rounded = round(val, 2)
        self.speed_val_lbl.configure(text=f"{val_rounded:.2f}x")
        self.speedhack.set_speed(val_rounded)

    def _reset_speed(self):
        self.speed_slider.set(1.0)
        self.speed_val_lbl.configure(text="1.00x")
        self.speedhack.reset_speed()

    def _launch_hud(self):
        if not self.hud.root:
            self.hud.create_window(master=self)
            hud_dict = {c["description"]: True for c in self.active_cheat_objects.values()}
            self.hud.update_cheats(hud_dict)
        else:
            self.hud.toggle_visibility()

    def _sync_cloud(self):
        presets_path = os.path.join(os.path.dirname(__file__), "templates", "presets.json")
        added = CloudHub.sync_local_with_cloud(presets_path)
        self.presets = self._load_presets()
        self._update_catalog_count()
        self._render_game_list()
        self.event_log.log("INFO", f"Cloud Hub sincronizado (+{added} novo(s) preset(s))")
        messagebox.showinfo("Cloud Hub", f"Sincronização concluída!\nNovos presets adicionados: {added}")

    def _open_ai_assistant_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("🤖 AI Cheat Assistant - Análise Estratégica")
        modal.geometry("580x500")
        modal.resizable(False, False)

        game_name = self.selected_game.get("game_name", "Jogo") if self.selected_game else "Jogo"
        engine_type = self.selected_game.get("engine_type", "Nativo / Custom") if self.selected_game else "Nativo"
        proc = self.selected_game.get("process_name", "") if self.selected_game else ""

        report = AIAssistantEngine.analyze_game(game_name, engine_type, proc, aob_library=self.aob_lib)

        ctk.CTkLabel(
            modal,
            text=f"Análise de Engine: {game_name}",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=self._theme()["accent"],
        ).pack(pady=(16, 8), padx=20, anchor="w")

        box = ctk.CTkTextbox(modal, height=380, font=ctk.CTkFont(family="Consolas", size=11))
        box.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        content = (
            f"🎮 Jogo: {report['game_name']}\n"
            f"⚙️ Engine Identificada: {report['engine_type']}\n"
            f"📍 Módulo Base Recomendado: {report['base_module']}\n\n"
            f"--- DIAGNÓSTICO E ESTRATÉGIA ---\n"
            f"{report['analysis']}\n\n"
            f"--- PADRÕES DE MEMÓRIA SUGERIDOS ---\n"
        )
        for p in report["patterns"]:
            content += f"• {p['name']}: {p['hint']}\n"

        content += "\n--- TIPOS DE DADOS MAIS EFICAZES ---\n"
        for tp in report["recommended_types"]:
            content += f"✓ {tp}\n"

        aob_matches = report.get("aob_matches", [])
        if aob_matches:
            content += f"\n--- ASSINATURAS AoB DISPONÍVEIS ({len(aob_matches)}) ---\n"
            for sig in aob_matches[:10]:
                content += f"• [{sig['id']}] {sig.get('name', '')} ({sig.get('module', 'main')})\n"

        box.insert("end", content)
        box.configure(state="disabled")
        return modal

    def _open_scanner_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("🔍 CheatCraft Universal Memory & Pointer Scanner")
        modal.geometry("680x580")
        modal.resizable(False, False)

        ctk.CTkLabel(
            modal,
            text="Scanner Universal + Pointer Scan + Criar Cheat na Hora",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=self._theme()["accent"],
        ).pack(pady=(12, 4))

        input_frame = ctk.CTkFrame(modal, fg_color="transparent")
        input_frame.pack(fill="x", padx=20, pady=4)

        val_entry = ctk.CTkEntry(input_frame, placeholder_text="Valor atual no jogo (ex: 100, 16000)")
        val_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        type_combo = ctk.CTkComboBox(input_frame, values=["4 Bytes", "Float", "Double"], width=120)
        type_combo.pack(side="right")

        btn_frame = ctk.CTkFrame(modal, fg_color="transparent")
        btn_frame.pack(fill="x", padx=20, pady=6)

        status_lbl = ctk.CTkLabel(
            modal,
            text="Digite o valor atual no jogo e clique em 'First Scan'.",
            font=ctk.CTkFont(size=11),
            text_color="#94A3B8",
            anchor="w",
        )
        status_lbl.pack(fill="x", padx=20, pady=(2, 4))

        results_scroll = ctk.CTkScrollableFrame(modal, label_text="ENDEREÇOS ENCONTRADOS (CLIQUE PARA SELECIONAR)", height=230)
        results_scroll.pack(fill="both", expand=True, padx=20, pady=4)

        pointer_scroll = ctk.CTkScrollableFrame(modal, label_text="CADEIAS DE PONTEIROS ESTÁTICOS", height=110)
        pointer_scroll.pack(fill="x", padx=20, pady=4)

        scanner_state = {"addresses": [], "selected_addr": None, "selected_pointer": None, "val_type": "4 Bytes"}

        def _render_address_rows(addrs):
            for w in results_scroll.winfo_children():
                w.destroy()
            val_type = type_combo.get()
            for addr in addrs[:50]:
                cur_val = PointerScanner.read_current_value(self.mem, addr, val_type)
                val_txt = f"{cur_val}" if cur_val is not None else "?"
                is_sel = (scanner_state["selected_addr"] == addr)
                ctk.CTkButton(
                    results_scroll,
                    text=f"0x{addr:08X}   |   Valor Atual: {val_txt}",
                    anchor="w",
                    height=26,
                    fg_color="#0066CC" if is_sel else "#172033",
                    hover_color="#2D3D5C",
                    font=ctk.CTkFont(family="Consolas", size=12),
                    command=lambda a=addr: _select_address(a),
                ).pack(fill="x", pady=2)
            if len(addrs) > 50:
                ctk.CTkLabel(
                    results_scroll,
                    text=f"... e mais {len(addrs) - 50} endereços. Faça 'Next Scan' para filtrar.",
                    text_color="#64748B",
                    font=ctk.CTkFont(size=11),
                ).pack(pady=4)

        def _select_address(addr):
            scanner_state["selected_addr"] = addr
            scanner_state["selected_pointer"] = None
            status_lbl.configure(text=f"Selecionado: 0x{addr:08X} — Pronto para Pointer Scan ou Vincular!", text_color="#10B981")
            _render_address_rows(scanner_state["addresses"])

        def _render_pointer_rows(chains):
            for w in pointer_scroll.winfo_children():
                w.destroy()
            if not chains:
                ctk.CTkLabel(pointer_scroll, text="Nenhum ponteiro estático 1-nível encontrado.", text_color="#64748B", font=ctk.CTkFont(size=11)).pack(pady=6)
                return
            for ch in chains:
                offs_txt = ", ".join(hex(o) for o in ch["offsets"])
                is_sel = (scanner_state["selected_pointer"] == ch)
                ctk.CTkButton(
                    pointer_scroll,
                    text=f"{ch['address']}  ->  [{offs_txt}]",
                    anchor="w",
                    height=24,
                    fg_color="#059669" if is_sel else "#172033",
                    hover_color="#2D4D44",
                    font=ctk.CTkFont(family="Consolas", size=11),
                    command=lambda c=ch: _select_pointer(c),
                ).pack(fill="x", pady=2)

        def _select_pointer(chain):
            scanner_state["selected_pointer"] = chain
            status_lbl.configure(text=f"Ponteiro selecionado: {chain['address']} {chain['offsets']}", text_color="#00D4FF")
            _render_pointer_rows([chain])

        def _set_scan_buttons(state):
            for b in (fs_btn, ns_btn, refresh_btn, ptr_btn, bind_btn):
                try:
                    b.configure(state=state)
                except Exception:
                    pass

        def _run_scan(mode):
            v = val_entry.get().strip()
            if not v:
                return
            val_type = type_combo.get()
            scanner_state["val_type"] = val_type
            _set_scan_buttons("disabled")
            status_lbl.configure(text=f"Executando {mode} para '{v}' ({val_type})...", text_color="#F59E0B")

            def _worker():
                try:
                    if not self.mem.pm or not self.mem.is_connected:
                        if modal.winfo_exists():
                            modal.after(0, lambda: status_lbl.configure(text="Erro: Processo do jogo não está conectado!", text_color="#EF4444"))
                        return
                    if mode == "First Scan":
                        self.scanner.set_process(self.mem.pm)
                        res = self.scanner.first_scan(v, val_type=val_type)
                    else:
                        res = self.scanner.next_scan(v, val_type=val_type)
                    scanner_state["addresses"] = res
                    if res and scanner_state["selected_addr"] not in res:
                        scanner_state["selected_addr"] = res[0] if len(res) <= 50 else None
                    if modal.winfo_exists():
                        modal.after(0, lambda: (
                            status_lbl.configure(text=f"{mode} concluído: {len(res)} endereços.", text_color="#10B981" if res else "#F59E0B"),
                            _render_address_rows(res),
                        ))
                except Exception as ex:
                    if modal.winfo_exists():
                        modal.after(0, lambda e=ex: status_lbl.configure(text=f"Erro no {mode}: {e}", text_color="#EF4444"))
                finally:
                    if modal.winfo_exists():
                        modal.after(0, lambda: _set_scan_buttons("normal"))

            threading.Thread(target=_worker, daemon=True).start()

        def do_refresh_values():
            if scanner_state["addresses"]:
                _render_address_rows(scanner_state["addresses"])

        def do_pointer_scan():
            target = scanner_state["selected_addr"]
            if not target:
                messagebox.showwarning("Pointer Scan", "Selecione um endereço encontrado primeiro.")
                return
            _set_scan_buttons("disabled")
            status_lbl.configure(text=f"Buscando ponteiros estáticos para 0x{target:08X}...", text_color="#F59E0B")

            def _ptr_worker():
                try:
                    chains = PointerScanner.find_pointer_chains(self.mem, target)
                    if modal.winfo_exists():
                        modal.after(0, lambda: (
                            status_lbl.configure(text=f"Pointer Scan: {len(chains)} ponteiro(s) estático(s).", text_color="#10B981" if chains else "#F59E0B"),
                            _render_pointer_rows(chains),
                        ))
                except Exception as ex:
                    if modal.winfo_exists():
                        modal.after(0, lambda e=ex: status_lbl.configure(text=f"Erro no Pointer Scan: {e}", text_color="#EF4444"))
                finally:
                    if modal.winfo_exists():
                        modal.after(0, lambda: _set_scan_buttons("normal"))

            threading.Thread(target=_ptr_worker, daemon=True).start()

        def do_bind_cheat():
            if not self.selected_game:
                messagebox.showwarning("Vincular Cheat", "Selecione ou crie um perfil de jogo primeiro.")
                return
            ptr = scanner_state["selected_pointer"]
            addr = scanner_state["selected_addr"]
            if not ptr and not addr:
                messagebox.showwarning("Vincular Cheat", "Selecione um endereço ou ponteiro encontrado primeiro.")
                return
            addr_str = ptr["address"] if ptr else f"0x{addr:X}"
            offsets = ptr["offsets"] if ptr else []
            self._open_bind_cheat_dialog(addr_str, offsets, type_combo.get(), parent=modal)

        fs_btn = ctk.CTkButton(btn_frame, text="First Scan", width=95, fg_color="#0284C7", hover_color="#0369A1", command=lambda: _run_scan("First Scan"))
        fs_btn.pack(side="left", padx=(0, 6))

        ns_btn = ctk.CTkButton(btn_frame, text="Next Scan", width=95, fg_color="#059669", hover_color="#047857", command=lambda: _run_scan("Next Scan"))
        ns_btn.pack(side="left", padx=(0, 6))

        refresh_btn = ctk.CTkButton(btn_frame, text="🔄 Valores", width=85, fg_color="#1E293B", hover_color="#334155", command=do_refresh_values)
        refresh_btn.pack(side="left", padx=(0, 6))

        ptr_btn = ctk.CTkButton(btn_frame, text="🔎 Pointer Scan", width=115, fg_color="#5B21B6", hover_color="#6D28D9", command=do_pointer_scan)
        ptr_btn.pack(side="left", padx=(0, 6))

        bind_btn = ctk.CTkButton(btn_frame, text="⚡ Criar / Calibrar Cheat", fg_color="#D97706", hover_color="#B45309", font=ctk.CTkFont(weight="bold"), command=do_bind_cheat)
        bind_btn.pack(side="right", fill="x", expand=True)

    def _open_bind_cheat_dialog(self, addr_str, offsets, val_type, parent=None):
        dlg = ctk.CTkToplevel(parent or self)
        dlg.title("⚡ Criar ou Calibrar Cheat")
        dlg.geometry("460x440")
        dlg.resizable(False, False)

        ctk.CTkLabel(dlg, text=f"Endereço: {addr_str} | Offsets: {[hex(o) for o in offsets]}", font=ctk.CTkFont(family="Consolas", size=11), text_color="#00D4FF").pack(anchor="w", padx=20, pady=(14, 8))

        existing_cheats = self.selected_game.get("cheats", []) if self.selected_game else []
        calib_options = ["➕ Criar novo cheat"] + [f"Calibrar: {c['description']}" for c in existing_cheats]

        ctk.CTkLabel(dlg, text="Ação:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(4, 2))
        mode_combo = ctk.CTkComboBox(dlg, values=calib_options)
        mode_combo.set(calib_options[0])
        mode_combo.pack(fill="x", padx=20)

        ctk.CTkLabel(dlg, text="Descrição (para novo cheat):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        desc_entry = ctk.CTkEntry(dlg, placeholder_text="Ex: Dinheiro Infinito")
        desc_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(dlg, text="Valor para travar:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        val_entry = ctk.CTkEntry(dlg, placeholder_text="Ex: 99999")
        val_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(dlg, text="Hotkey:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        hk_entry = ctk.CTkEntry(dlg, placeholder_text="Ex: NUMPAD 5")
        hk_entry.insert(0, "NUMPAD 5")
        hk_entry.pack(fill="x", padx=20)

        def _apply_bind():
            choice = mode_combo.get()
            raw_v = val_entry.get().strip() or "999"
            try:
                parsed_val = float(raw_v) if val_type in ("Float", "Double") else int(raw_v)
            except ValueError:
                parsed_val = 999

            if choice == calib_options[0]:
                desc = desc_entry.get().strip() or f"Cheat ({addr_str})"
                self.selected_game["cheats"].append({
                    "id": f"custom_{int(time.time())}",
                    "description": desc,
                    "type": val_type,
                    "default_value": parsed_val,
                    "address": addr_str,
                    "offsets": list(offsets),
                    "hotkey": hk_entry.get().strip() or "None",
                })
            else:
                idx = calib_options.index(choice) - 1
                if 0 <= idx < len(existing_cheats):
                    target = existing_cheats[idx]
                    target["address"] = addr_str
                    target["offsets"] = list(offsets)
                    target["type"] = val_type
                    target["default_value"] = parsed_val

            self._save_presets()
            self._setup_game_hotkeys()
            self._render_game_list()
            self._render_cheats_list()
            dlg.destroy()
            messagebox.showinfo("CheatCraft", "Cheat salvo e calibrado com sucesso!")

        ctk.CTkButton(dlg, text="💾 Salvar & Aplicar no Jogo", fg_color="#059669", hover_color="#047857", command=_apply_bind).pack(fill="x", padx=20, pady=20)

    def _open_new_game_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("➕ Novo Perfil de Jogo (Qualquer .EXE)")
        modal.geometry("500x460")
        modal.resizable(False, False)

        ctk.CTkLabel(modal, text="Processos em Execução (clique para preencher):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(14, 4))

        proc_names = []
        try:
            import pymem.process
            seen = set()
            ignored = {"svchost.exe", "conhost.exe", "csrss.exe", "lsass.exe", "services.exe", "wininit.exe", "dwm.exe", "explorer.exe", "system", "registry"}
            for p in pymem.process.list_processes():
                nm = p.szExeFile.decode("utf-8", errors="ignore") if isinstance(p.szExeFile, bytes) else str(p.szExeFile)
                if nm.lower().endswith(".exe") and nm.lower() not in ignored and nm.lower() not in seen:
                    seen.add(nm.lower())
                    proc_names.append(nm)
            proc_names.sort(key=str.lower)
        except Exception:
            proc_names = []

        proc_combo = ctk.CTkComboBox(modal, values=proc_names or ["game.exe"])
        proc_combo.pack(fill="x", padx=20, pady=(0, 8))

        ctk.CTkLabel(modal, text="Nome do Executável (.exe):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(6, 2))
        exe_entry = ctk.CTkEntry(modal, placeholder_text="Ex: hl.exe ou Palworld-Win64-Shipping.exe")
        exe_entry.pack(fill="x", padx=20)

        def _on_proc_pick(choice):
            exe_entry.delete(0, "end")
            exe_entry.insert(0, choice)
            if not name_entry.get().strip():
                name_entry.insert(0, choice.replace(".exe", "").replace("_", " ").title())

        proc_combo.configure(command=_on_proc_pick)

        ctk.CTkLabel(modal, text="Nome do Jogo:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        name_entry = ctk.CTkEntry(modal, placeholder_text="Ex: Counter-Strike 1.6 (Offline)")
        name_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Engine:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        engine_combo = ctk.CTkComboBox(
            modal,
            values=["Nativo / Custom", "Unreal Engine 5", "Unity", "RE Engine", "FromSoftware", "RAGE", "Creation Engine", "GoldSrc (32-bit)"],
        )
        engine_combo.pack(fill="x", padx=20)

        def _create_profile():
            exe = exe_entry.get().strip() or proc_combo.get().strip()
            gname = name_entry.get().strip() or exe.replace(".exe", "")
            if not exe:
                return
            gid = TrainerBuilder.sanitize_slug(gname)
            existing = next((p for p in self.presets if p["process_name"].lower() == exe.lower()), None)
            if existing:
                self._select_game(existing)
                modal.destroy()
                return

            new_game = {"id": gid, "game_name": gname, "engine_type": engine_combo.get(), "process_name": exe, "cheats": []}
            self.presets.insert(0, new_game)
            self._save_presets()
            self._update_catalog_count()
            self._select_game(new_game)
            modal.destroy()
            messagebox.showinfo("Perfil Criado", f"Perfil '{gname}' ({exe}) criado!\nUse o Scanner para encontrar e vincular cheats.")

        ctk.CTkButton(modal, text="✅ Criar Perfil & Abrir", fg_color="#0284C7", hover_color="#0369A1", command=_create_profile).pack(fill="x", padx=20, pady=22)

    def _resolve_game_aobs_async(self, game_dict):
        if not game_dict or not self.mem.is_connected:
            return

        def _worker():
            for cheat in game_dict.get("cheats", []):
                if self._closing:
                    return
                aob_id = cheat.get("aob_id")
                aob_pat = cheat.get("aob") or cheat.get("aob_pattern")
                desc = cheat.get("description", cheat.get("id", "cheat"))
                try:
                    if aob_id and self.aob_lib.get_signature(aob_id):
                        resolved = self.aob_lib.scan_signature(self.mem, aob_id, resolve_rip=True)
                        if resolved:
                            cheat["_resolved_aob_addr"] = resolved
                            self.event_log.log("OK", f"AoB '{aob_id}' ({desc}) encontrado em 0x{resolved:X}")
                        else:
                            self.event_log.log("WARN", f"AoB '{aob_id}' ({desc}) não encontrado")
                    elif aob_pat:
                        resolved = self.aob_lib.scan_aob(self.mem, aob_pat)
                        if resolved:
                            cheat["_resolved_aob_addr"] = resolved
                            self.event_log.log("OK", f"AoB pattern ({desc}) encontrado em 0x{resolved:X}")
                        else:
                            self.event_log.log("WARN", f"AoB pattern ({desc}) não encontrado")
                except Exception as ex:
                    self.event_log.log("ERROR", f"Erro ao resolver AoB ({desc}): {ex}")

        threading.Thread(target=_worker, daemon=True).start()

    def _export_cheat_table(self):
        if not self.selected_game:
            return

        default_filename = f"{self.selected_game.get('id', 'game')}_table.ct"
        initial_dir = os.path.join(os.path.dirname(__file__), "exports")
        file_path = filedialog.asksaveasfilename(
            initialdir=initial_dir,
            initialfile=default_filename,
            defaultextension=".ct",
            filetypes=[("Cheat Engine Table", "*.ct"), ("Todos os Arquivos", "*.*")],
        )
        if file_path:
            try:
                CheatTableGenerator.generate_ct(
                    game_title=self.selected_game["game_name"],
                    process_name=self.selected_game["process_name"],
                    entries=self.selected_game["cheats"],
                    output_path=file_path,
                )
                self.event_log.log("OK", f"Tabela .CT exportada: {file_path}")
                messagebox.showinfo("Tabela .CT Gerada!", f"Criada com sucesso em:\n\n{file_path}")
            except Exception as e:
                messagebox.showerror("Erro ao Gerar Tabela", f"Falha: {e}")

    def _open_event_log_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("📋 CheatCraft Event Log")
        modal.geometry("680x440")
        modal.minsize(520, 320)

        ctk.CTkLabel(
            modal,
            text="Log de Diagnóstico (Attach, AoB Scans & Patches Reversíveis)",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=self._theme()["accent"],
        ).pack(anchor="w", padx=16, pady=(14, 6))

        log_box = ctk.CTkTextbox(modal, font=ctk.CTkFont(family="Consolas", size=11))
        log_box.pack(fill="both", expand=True, padx=16, pady=6)

        def refresh_log():
            log_box.configure(state="normal")
            log_box.delete("1.0", "end")
            log_box.insert("end", self.event_log.format_all())
            log_box.configure(state="disabled")

        def clear_log():
            self.event_log.clear()
            refresh_log()

        def export_log():
            path = filedialog.asksaveasfilename(
                defaultextension=".log",
                initialfile="cheatcraft_events.log",
                filetypes=[("Log File", "*.log"), ("Text File", "*.txt"), ("Todos", "*.*")],
            )
            if path:
                if self.event_log.export_to_file(path):
                    messagebox.showinfo("Event Log", f"Log exportado com sucesso:\n{path}")
                else:
                    messagebox.showerror("Event Log", "Falha ao exportar arquivo de log.")

        btn_bar = ctk.CTkFrame(modal, fg_color="transparent")
        btn_bar.pack(fill="x", padx=16, pady=(4, 14))

        ctk.CTkButton(btn_bar, text="🔄 Atualizar", width=110, command=refresh_log).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btn_bar, text="🧹 Limpar", width=100, fg_color="#4A2C33", hover_color="#663842", command=clear_log).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btn_bar, text="💾 Exportar .log", width=120, fg_color="#0284C7", hover_color="#0369A1", command=export_log).pack(side="right")

        refresh_log()
        return modal

    def _open_add_cheat_modal(self):
        if not self.selected_game:
            messagebox.showwarning("Adicionar Cheat", "Selecione ou crie um perfil de jogo primeiro.")
            return

        modal = ctk.CTkToplevel(self)
        modal.title("Adicionar Novo Cheat / Modificador")
        modal.geometry("480x580")
        modal.resizable(False, False)

        ctk.CTkLabel(modal, text="Nome / Descrição:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(14, 2))
        desc_entry = ctk.CTkEntry(modal, placeholder_text="Ex: Munição Infinita")
        desc_entry.pack(fill="x", padx=20)

        row_tv = ctk.CTkFrame(modal, fg_color="transparent")
        row_tv.pack(fill="x", padx=20, pady=(10, 0))
        left_tv = ctk.CTkFrame(row_tv, fg_color="transparent")
        left_tv.pack(side="left", fill="x", expand=True, padx=(0, 6))
        right_tv = ctk.CTkFrame(row_tv, fg_color="transparent")
        right_tv.pack(side="right", fill="x", expand=True, padx=(6, 0))

        ctk.CTkLabel(left_tv, text="Tipo de Dado:", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        type_combo = ctk.CTkComboBox(left_tv, values=["4 Bytes", "Float", "Double", "Binary", "AoB Patch", "Auto Assembler Script"])
        type_combo.pack(fill="x")

        ctk.CTkLabel(right_tv, text="Valor Padrão:", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        val_entry = ctk.CTkEntry(right_tv, placeholder_text="Ex: 999")
        val_entry.pack(fill="x")

        ctk.CTkLabel(modal, text="Hotkey (opcional):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        hk_entry = ctk.CTkEntry(modal, placeholder_text="Ex: NUMPAD 5")
        hk_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Endereço / Módulo Base:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        addr_entry = ctk.CTkEntry(modal, placeholder_text='Ex: "game.exe"+01A2B3C0')
        addr_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Offsets (separados por vírgula):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        offsets_entry = ctk.CTkEntry(modal, placeholder_text="Ex: 0x48, 0x10, 0x0")
        offsets_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Assinatura AoB (opcional):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        aob_entry = ctk.CTkEntry(modal, placeholder_text="Ex: 48 89 5C 24 ?? 57")
        aob_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Bytes do Patch em Hex (para AoB Patch):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        patch_entry = ctk.CTkEntry(modal, placeholder_text="Ex: 90 90 90 90 90")
        patch_entry.pack(fill="x", padx=20)

        def save_cheat():
            desc = desc_entry.get().strip()
            if not desc:
                return

            parsed_offsets = []
            for off in offsets_entry.get().strip().split(","):
                off_clean = off.strip()
                if not off_clean:
                    continue
                try:
                    parsed_offsets.append(int(off_clean, 16) if "0x" in off_clean.lower() else int(off_clean))
                except ValueError:
                    pass

            ctype = type_combo.get()
            new_c = {
                "id": f"custom_{int(time.time())}",
                "description": desc,
                "type": ctype,
                "address": addr_entry.get().strip() or f'"{self.selected_game["process_name"]}"+0',
                "offsets": parsed_offsets,
                "hotkey": hk_entry.get().strip() or "None",
            }

            raw_val = val_entry.get().strip()
            if raw_val != "":
                try:
                    new_c["default_value"] = float(raw_val) if ("float" in ctype.lower() or "double" in ctype.lower()) else int(raw_val)
                except ValueError:
                    pass

            aob_val = aob_entry.get().strip()
            if aob_val:
                new_c["aob_pattern"] = aob_val
            patch_val = patch_entry.get().strip()
            if patch_val:
                new_c["patch_bytes"] = patch_val

            self.selected_game["cheats"].append(new_c)
            self._save_presets()
            self._setup_game_hotkeys()
            self._render_game_list()
            self._render_cheats_list()
            self.event_log.log("INFO", f"Cheat adicionado: '{desc}'")
            modal.destroy()

        ctk.CTkButton(
            modal, text="💾 Salvar Cheat", fg_color="#059669", hover_color="#047857", command=save_cheat
        ).pack(pady=18, padx=20, fill="x")

    def _manual_steam_scan(self):
        threading.Thread(target=self._run_steam_scan, daemon=True).start()

    def _start_steam_scan_async(self):
        threading.Thread(target=self._run_steam_scan, daemon=True).start()

    def _run_steam_scan(self):
        detected = GameScanner.scan_installed_games()
        if detected and not self._closing:
            added = False
            for d in detected:
                if not any(p["process_name"].lower() == d["executable"].lower() for p in self.presets):
                    self.presets.append({
                        "id": TrainerBuilder.sanitize_slug(d["name"]),
                        "game_name": f"{d['name']} ({d['engine_type']})",
                        "engine_type": d["engine_type"],
                        "process_name": d["executable"],
                        "cheats": [
                            {
                                "id": f"god_mode_{TrainerBuilder.sanitize_slug(d['name'])}",
                                "description": "God Mode (Auto-Generated)",
                                "type": "Float",
                                "address": f'"{d["executable"]}"+0',
                                "offsets": [0],
                                "hotkey": "NUMPAD 1",
                            }
                        ],
                    })
                    added = True
            if added and not self._closing:
                try:
                    self.after(0, lambda: (self._update_catalog_count(), self._render_game_list()))
                except Exception:
                    pass

    def _find_running_preset(self):
        try:
            import pymem.process
            running = set()
            for p in pymem.process.list_processes():
                nm = p.szExeFile.decode("utf-8", errors="ignore") if isinstance(p.szExeFile, bytes) else str(p.szExeFile)
                running.add(nm.lower())
            for preset in self.presets:
                proc = preset.get("process_name", "").lower()
                if proc and proc in running:
                    return preset
        except Exception:
            pass
        return None

    def _start_process_monitor_async(self):
        def monitor():
            while not self._closing:
                if self.selected_game and self.selected_game.get("process_name"):
                    proc_name = self.selected_game["process_name"]
                    self.mem.process_name = proc_name
                    connected = self.mem.connect()
                    if connected:
                        if not self.was_connected:
                            SoundFeedback.play_connected()
                            self.was_connected = True
                            pid = self.mem.pm.process_id if self.mem.pm else "?"
                            self.event_log.log(
                                "OK",
                                f"Conectado a {proc_name} (PID: {pid}, Base: 0x{self.mem.base_address:X})",
                            )
                            self._resolve_game_aobs_async(self.selected_game)
                        if not self._closing:
                            try:
                                self.after(0, lambda p=proc_name: self.status_badge.configure(
                                    text=f"● Conectado ({p})", text_color="#10B981"
                                ))
                            except Exception:
                                pass
                    else:
                        if self.was_connected:
                            SoundFeedback.play_disconnected()
                            self.was_connected = False
                            self.patch_engine.active_patches.clear()
                            self.event_log.log("WARN", f"Processo desconectado: {proc_name}")

                        if self.auto_detect_enabled:
                            matched = self._find_running_preset()
                            if matched and matched.get("id") != self.selected_game.get("id") and not self._closing:
                                try:
                                    self.after(0, lambda g=matched: self._select_game(g))
                                except Exception:
                                    pass
                                time.sleep(0.5)
                                continue

                        if not self._closing:
                            try:
                                self.after(0, lambda p=proc_name: self.status_badge.configure(
                                    text=f"● Desconectado ({p})", text_color="#EF4444"
                                ))
                            except Exception:
                                pass
                time.sleep(1.5)

        threading.Thread(target=monitor, daemon=True).start()

    def destroy(self):
        self._closing = True
        for hk in self._registered_hotkeys:
            try:
                keyboard.remove_hotkey(hk)
            except Exception:
                pass
        self._registered_hotkeys.clear()

        if hasattr(self, "_insert_hotkey") and self._insert_hotkey:
            try:
                keyboard.remove_hotkey(self._insert_hotkey)
            except Exception:
                pass
            self._insert_hotkey = None

        if hasattr(self, "hud") and self.hud:
            try:
                self.hud.destroy()
            except Exception:
                pass

        if hasattr(self, "patch_engine") and self.patch_engine:
            try:
                self.patch_engine.revert_all()
            except Exception:
                pass

        if hasattr(self, "mem") and self.mem:
            try:
                self.mem.disconnect()
            except Exception:
                pass

        super().destroy()


if __name__ == "__main__":
    app = CheatCraftApp()
    app.mainloop()
