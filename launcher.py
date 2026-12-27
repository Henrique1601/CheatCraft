import os
import json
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
from memory_engine import MemoryEngine

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class CheatCraftApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("⚡ CheatCraft Studio v5.0 // Mega Catálogo AAA, AOB & DX11 Overlay")
        self.geometry("1140x760")
        self.minsize(1020, 680)
        icon_path = os.path.join(os.path.dirname(__file__), "assets", "cheatcraft.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        # Temas Visuais
        self.themes = {
            "Cyberpunk Neon": {"accent": "#00d2ff", "hover": "#0099cc", "sidebar": ("#141422", "#0d0d16"), "main": ("#1b1b28", "#12121c")},
            "Matrix Emerald": {"accent": "#00ff66", "hover": "#00cc52", "sidebar": ("#0f1f14", "#0a140d"), "main": ("#122417", "#0d1a11")},
            "Blood Red": {"accent": "#ff3344", "hover": "#cc2936", "sidebar": ("#221414", "#160d0d"), "main": ("#281b1b", "#1c1212")},
            "Royal Purple": {"accent": "#b84dff", "hover": "#943ecf", "sidebar": ("#1d1429", "#130d1c"), "main": ("#221833", "#171024")},
        }
        self.current_theme_name = "Cyberpunk Neon"

        # Estados e Dados
        self.presets = self._load_presets()
        self.search_filter = ""
        self.selected_game = self.presets[0] if self.presets else None
        self.detected_games = []
        self.active_cheats = {}
        self.active_cheat_objects = {}
        self.cheat_switches = {}
        self._registered_hotkeys = []
        self.was_connected = False

        # Módulos do Core v5.0
        self.mem = MemoryEngine(process_name=self.selected_game["process_name"] if self.selected_game else "")
        self.scanner = MemoryScanner()
        self.aob_lib = AOBLibrary()
        self.event_log = EventLog()
        self.patch_engine = PatchEngine(self.mem, self.event_log, self.aob_lib)
        self.hud = InGameHUDOverlay()
        self.speedhack = SpeedhackController(self.mem)
        self.auto_detect_enabled = True
        self.event_log.log("INFO", f"CheatCraft inicializado ({len(self.presets)} jogos no catálogo)")

        self._build_layout()
        self._setup_game_hotkeys()
        self._start_cheat_enforcement_thread()
        self._start_steam_scan_async()
        self._start_process_monitor_async()

        self._insert_hotkey = None
        try:
            self._insert_hotkey = keyboard.add_hotkey("insert", lambda: self.after(0, self._launch_hud), suppress=False)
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

        theme_data = self.themes[self.current_theme_name]

        # ------------------- SIDEBAR ESQUERDA -------------------
        self.sidebar_frame = ctk.CTkFrame(self, width=310, corner_radius=0, fg_color=theme_data["sidebar"])
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        self.sidebar_frame.grid_propagate(False)
        sidebar = self.sidebar_frame

        self.logo_lbl = ctk.CTkLabel(
            sidebar,
            text="⚡ CHEATCRAFT",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color=theme_data["accent"]
        )
        self.logo_lbl.pack(pady=(18, 2), padx=20, anchor="w")

        sub_logo = ctk.CTkLabel(
            sidebar,
            text=f"Mega Catálogo AAA ({len(self.presets)} Jogos) & .CT Studio",
            font=ctk.CTkFont(size=11),
            text_color="#7b7b99"
        )
        sub_logo.pack(pady=(0, 8), padx=20, anchor="w")

        # Seletor de Tema Visual
        theme_bar = ctk.CTkFrame(sidebar, fg_color="transparent")
        theme_bar.pack(fill="x", padx=20, pady=(0, 8))

        theme_lbl = ctk.CTkLabel(theme_bar, text="🎨 Skin:", font=ctk.CTkFont(size=11, weight="bold"), text_color="#8888aa")
        theme_lbl.pack(side="left")

        self.theme_combo = ctk.CTkComboBox(
            theme_bar,
            values=list(self.themes.keys()),
            width=180,
            height=26,
            font=ctk.CTkFont(size=11),
            command=self._on_theme_changed
        )
        self.theme_combo.set(self.current_theme_name)
        self.theme_combo.pack(side="right")

        # Botão Importar .CT da Internet
        import_btn = ctk.CTkButton(
            sidebar,
            text="📥 Importar Tabela .CT da Web",
            fg_color="#006699",
            hover_color="#0088cc",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._import_external_ct
        )
        import_btn.pack(padx=20, pady=(0, 6), fill="x")

        # Botão Sincronizar Nuvem
        cloud_btn = ctk.CTkButton(
            sidebar,
            text="🌐 Sincronizar Hub Nuvem",
            fg_color="#1d2d44",
            hover_color="#2b4266",
            command=self._sync_cloud
        )
        cloud_btn.pack(padx=20, pady=(0, 8), fill="x")

        # Título da Seção
        sec_title = ctk.CTkLabel(
            sidebar,
            text="CATÁLOGO DE JOGOS & EMULADORES",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#9090b0"
        )
        sec_title.pack(padx=20, pady=(4, 2), anchor="w")

        # Campo de Busca Rápida
        self.search_entry = ctk.CTkEntry(
            sidebar,
            placeholder_text="🔍 Buscar jogo ou engine...",
            height=28,
            font=ctk.CTkFont(size=11)
        )
        self.search_entry.pack(padx=16, pady=(0, 6), fill="x")
        self.search_entry.bind("<KeyRelease>", self._on_search_changed)

        self.games_scroll = ctk.CTkScrollableFrame(sidebar, fg_color="transparent")
        self.games_scroll.pack(fill="both", expand=True, padx=10, pady=4)
        self._render_game_list()

        # Botão AI Assistant
        ai_btn = ctk.CTkButton(
            sidebar,
            text="🤖 AI Cheat Assistant",
            fg_color="#2d1b4e",
            hover_color="#3e256b",
            command=self._open_ai_assistant_modal
        )
        ai_btn.pack(padx=20, pady=(6, 4), fill="x")

        # Botão In-Game HUD
        hud_btn = ctk.CTkButton(
            sidebar,
            text="🪟 In-Game HUD + FPS (Insert)",
            fg_color="#332244",
            hover_color="#4d3366",
            command=self._launch_hud
        )
        hud_btn.pack(padx=20, pady=(4, 4), fill="x")

        # Botão Novo Perfil de Jogo (Qualquer .EXE)
        new_game_btn = ctk.CTkButton(
            sidebar,
            text="➕ Novo Jogo / Processo",
            fg_color="#1f3b4d",
            hover_color="#2a526b",
            command=self._open_new_game_modal
        )
        new_game_btn.pack(padx=20, pady=(4, 4), fill="x")

        # Botão Escanear Steam
        scan_btn = ctk.CTkButton(
            sidebar,
            text="🔄 Detectar Jogos Locais",
            fg_color="#222238",
            hover_color="#31314f",
            command=self._manual_steam_scan
        )
        scan_btn.pack(padx=20, pady=(4, 16), fill="x")

        # ------------------- CONTEÚDO PRINCIPAL (DIREITA) -------------------
        self.main_content_frame = ctk.CTkFrame(self, fg_color=theme_data["main"], corner_radius=0)
        self.main_content_frame.grid(row=0, column=1, sticky="nsew", padx=0, pady=0)
        self.main_content_frame.grid_columnconfigure(0, weight=1)
        self.main_content_frame.grid_rowconfigure(3, weight=1)
        main_content = self.main_content_frame

        # Top Bar: Status do Jogo Selecionado
        top_bar = ctk.CTkFrame(main_content, fg_color=("#222234", "#1a1a27"), corner_radius=12)
        top_bar.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))

        self.game_header_title = ctk.CTkLabel(
            top_bar,
            text=self.selected_game["game_name"] if self.selected_game else "Selecione um Jogo",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#ffffff"
        )
        self.game_header_title.pack(side="left", padx=16, pady=10)

        self.status_badge = ctk.CTkLabel(
            top_bar,
            text="● Desconectado",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#ff5555"
        )
        self.status_badge.pack(side="right", padx=16, pady=10)

        # Barra Speedhack Integrada
        speed_bar = ctk.CTkFrame(main_content, fg_color=("#242438", "#1b1b29"), corner_radius=10)
        speed_bar.grid(row=1, column=0, sticky="ew", padx=20, pady=4)

        speed_title = ctk.CTkLabel(speed_bar, text="⏱️ Speedhack Universal:", font=ctk.CTkFont(weight="bold"))
        speed_title.pack(side="left", padx=(14, 10), pady=8)

        self.speed_slider = ctk.CTkSlider(
            speed_bar,
            from_=0.25,
            to=5.0,
            number_of_steps=19,
            command=self._on_speed_changed
        )
        self.speed_slider.set(1.0)
        self.speed_slider.pack(side="left", fill="x", expand=True, padx=10, pady=8)

        self.speed_val_lbl = ctk.CTkLabel(speed_bar, text="1.0x (Normal)", width=90, font=ctk.CTkFont(weight="bold"))
        self.speed_val_lbl.pack(side="left", padx=5)

        reset_speed_btn = ctk.CTkButton(
            speed_bar,
            text="Reset (1x)",
            width=70,
            height=28,
            fg_color="#3a3a52",
            hover_color="#4d4d6e",
            command=self._reset_speed
        )
        reset_speed_btn.pack(side="right", padx=(5, 14), pady=8)

        # Ações Rápidas (Barra de Ferramentas)
        actions_bar = ctk.CTkFrame(main_content, fg_color="transparent")
        actions_bar.grid(row=2, column=0, sticky="ew", padx=20, pady=6)

        export_ct_btn = ctk.CTkButton(
            actions_bar,
            text="📄 Gerar Tabela .CT",
            fg_color="#0080ff",
            hover_color="#0066cc",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._export_cheat_table
        )
        export_ct_btn.pack(side="left", padx=(0, 6))

        save_vault_btn = ctk.CTkButton(
            actions_bar,
            text="💾 Save Vault",
            fg_color="#443366",
            hover_color="#5a4488",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._open_save_vault_modal
        )
        save_vault_btn.pack(side="left", padx=(0, 6))

        mem_scan_btn = ctk.CTkButton(
            actions_bar,
            text="🔍 Memory Scanner",
            fg_color="#00a86b",
            hover_color="#008f5a",
            font=ctk.CTkFont(size=12),
            command=self._open_scanner_modal
        )
        mem_scan_btn.pack(side="left", padx=(0, 6))

        add_custom_btn = ctk.CTkButton(
            actions_bar,
            text="➕ Adicionar Cheat",
            fg_color="#2c2c40",
            hover_color="#3a3a55",
            font=ctk.CTkFont(size=12),
            command=self._open_add_cheat_modal
        )
        add_custom_btn.pack(side="left", padx=(0, 6))

        event_log_btn = ctk.CTkButton(
            actions_bar,
            text="📋 Event Log",
            fg_color="#24293d",
            hover_color="#323a56",
            font=ctk.CTkFont(size=12),
            command=self._open_event_log_modal
        )
        event_log_btn.pack(side="left")

        # Lista de Cheats do Jogo
        self.cheats_container = ctk.CTkScrollableFrame(
            main_content,
            label_text="MODIFICADORES DE MEMÓRIA & CHEATS ATIVOS",
            fg_color=("#171724", "#101019")
        )
        self.cheats_container.grid(row=3, column=0, sticky="nsew", padx=20, pady=(4, 16))
        self._render_cheats_list()

    def _on_theme_changed(self, new_theme):
        """Altera a paleta visual completa da aplicação dinamicamente."""
        if new_theme not in self.themes:
            return
        self.current_theme_name = new_theme
        theme = self.themes[new_theme]

        self.sidebar_frame.configure(fg_color=theme["sidebar"])
        self.main_content_frame.configure(fg_color=theme["main"])
        self.logo_lbl.configure(text_color=theme["accent"])

        # Atualiza a cor de destaque no HUD se estiver aberto
        if self.hud:
            self.hud.crosshair_color = theme["accent"]

        self._render_game_list()
        self._render_cheats_list()

    def _on_search_changed(self, event=None):
        self.search_filter = self.search_entry.get().strip().lower()
        self._render_game_list()

    def _render_game_list(self):
        for widget in self.games_scroll.winfo_children():
            widget.destroy()

        filtered_presets = [
            g for g in self.presets
            if not self.search_filter or
               self.search_filter in g.get("game_name", "").lower() or
               self.search_filter in g.get("engine_type", "").lower() or
               self.search_filter in g.get("process_name", "").lower()
        ]

        if not filtered_presets:
            empty_lbl = ctk.CTkLabel(
                self.games_scroll,
                text="Nenhum jogo encontrado",
                text_color="#6e6e8a",
                font=ctk.CTkFont(size=11)
            )
            empty_lbl.pack(pady=10)
            return

        for g in filtered_presets:
            is_active = self.selected_game and self.selected_game.get("id") == g.get("id")
            is_emu = EmulatorManager.is_emulator(g.get("process_name", ""))
            icon = "🕹️" if is_emu else "🎮"

            btn = ctk.CTkButton(
                self.games_scroll,
                text=f"{icon} {g['game_name']}",
                anchor="w",
                fg_color="#0066cc" if is_active else "transparent",
                hover_color="#1f2d4d" if not is_active else "#0055aa",
                font=ctk.CTkFont(size=12, weight="bold" if is_active else "normal"),
                command=lambda item=g: self._select_game(item)
            )
            btn.pack(fill="x", pady=2)

    def _select_game(self, game_dict):
        self.selected_game = game_dict
        self.mem.process_name = game_dict.get("process_name", "")
        self.game_header_title.configure(text=game_dict["game_name"])
        self.status_badge.configure(text=f"● Verificando ({self.mem.process_name})...", text_color="#ffcc00")
        self.event_log.log("INFO", f"Jogo selecionado: {game_dict['game_name']} ({self.mem.process_name})")
        self._setup_game_hotkeys()
        self._render_game_list()
        self._render_cheats_list()

        # Atualiza HUD para o jogo selecionado
        if self.hud and self.hud.root and self.selected_game:
            hud_dict = {c["description"]: self.active_cheats.get(c["id"], False) for c in self.selected_game.get("cheats", [])}
            self.hud.update_cheats(hud_dict)

    def _setup_game_hotkeys(self):
        """Desregistra atalhos anteriores e registra hotkeys globais para os cheats do jogo selecionado."""
        for hk in self._registered_hotkeys:
            try:
                keyboard.remove_hotkey(hk)
            except Exception:
                pass
        self._registered_hotkeys.clear()

        if not self.selected_game or not self.selected_game.get("cheats"):
            return

        for cheat in self.selected_game["cheats"]:
            hk_raw = cheat.get("hotkey", "")
            if hk_raw and hk_raw.lower() not in ["none", "nenhum", ""]:
                # Normaliza 'numpad 1' para 'num 1' aceito pelo módulo keyboard do Python
                norm_key = hk_raw.strip().lower().replace("numpad ", "num ").replace("numpad", "num ")
                try:
                    hk = keyboard.add_hotkey(
                        norm_key,
                        lambda c=cheat: self.after(0, lambda: self._toggle_live_cheat(c["id"], c, force_val=not self.active_cheats.get(c["id"], False))),
                        suppress=False
                    )
                    self._registered_hotkeys.append(hk)
                except Exception:
                    pass

    def _render_cheats_list(self):
        for widget in self.cheats_container.winfo_children():
            widget.destroy()

        self.cheat_switches.clear()

        if not self.selected_game or not self.selected_game.get("cheats"):
            empty_lbl = ctk.CTkLabel(
                self.cheats_container,
                text="Nenhum cheat configurado para este jogo ainda.",
                text_color="#6e6e8a"
            )
            empty_lbl.pack(pady=40)
            return

        for cheat in self.selected_game["cheats"]:
            cid = cheat["id"]
            card = ctk.CTkFrame(self.cheats_container, corner_radius=10, fg_color=("#222234", "#181826"))
            card.pack(fill="x", pady=6, padx=4)

            info_box = ctk.CTkFrame(card, fg_color="transparent")
            info_box.pack(side="left", fill="both", expand=True, padx=14, pady=10)

            title = ctk.CTkLabel(
                info_box,
                text=cheat["description"],
                font=ctk.CTkFont(size=14, weight="bold"),
                anchor="w"
            )
            title.pack(fill="x")

            offsets_str = ", ".join([hex(o) for o in cheat.get("offsets", [])])
            details = ctk.CTkLabel(
                info_box,
                text=f"Tipo: {cheat.get('type')}  |  Endereço: {cheat.get('address')}  |  Offsets: [{offsets_str}]  |  Hotkey: [{cheat.get('hotkey', 'Nenhum')}]",
                font=ctk.CTkFont(size=11),
                text_color="#8f8fa8",
                anchor="w"
            )
            details.pack(fill="x")

            is_active = self.active_cheats.get(cid, False)
            # Botões de Ação do Cheat (Excluir e Editar)
            actions_box = ctk.CTkFrame(card, fg_color="transparent")
            actions_box.pack(side="right", padx=(0, 10))

            del_btn = ctk.CTkButton(
                actions_box,
                text="🗑️",
                width=32,
                height=28,
                fg_color="#3a2228",
                hover_color="#552228",
                command=lambda c=cheat: self._delete_cheat(c)
            )
            del_btn.pack(side="right", padx=(4, 0))

            switch = ctk.CTkSwitch(
                actions_box,
                text="",
                progress_color="#00d2ff",
                command=lambda c_id=cid, c=cheat: self._toggle_live_cheat(c_id, c)
            )
            if is_active:
                switch.select()
            else:
                switch.deselect()
            switch.pack(side="right", padx=(0, 4))
            self.cheat_switches[cid] = switch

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
                # Associa com processo do jogo selecionado para isolamento de memória
                cheat["_process_name"] = self.selected_game.get("process_name", "") if self.selected_game else ""
                self.active_cheat_objects[cheat_id] = cheat
            else:
                self.active_cheat_objects.pop(cheat_id, None)
            self.event_log.log(
                "INFO",
                f"Cheat '{cheat.get('description', cheat_id)}' {'ATIVADO' if new_val else 'DESATIVADO'}",
            )

        # Sincroniza visual do switch se necessário
        sw = self.cheat_switches.get(cheat_id)
        if sw:
            try:
                if new_val and sw.get() != 1:
                    sw.select()
                elif not new_val and sw.get() != 0:
                    sw.deselect()
            except Exception:
                pass

        # Feedback sonoro assíncrono
        if new_val:
            SoundFeedback.play_cheat_on()
        else:
            SoundFeedback.play_cheat_off()

        # Atualiza HUD em tempo real exibindo lista completa com estados ATIVO / OFF
        if self.hud and self.hud.root and self.selected_game:
            hud_dict = {c["description"]: self.active_cheats.get(c["id"], False) for c in self.selected_game.get("cheats", [])}
            self.hud.update_cheats(hud_dict)

    def _start_cheat_enforcement_thread(self):
        """Thread daemon em segundo plano que executa freeze/write contínuo de valores na memória."""
        def _enforce_loop():
            while True:
                try:
                    if self.mem.is_connected and self.mem.pm:
                        active_items = list(self.active_cheat_objects.items())
                        connected_proc = getattr(self.mem, "_connected_process_name", "").lower()

                        for cid, cheat in active_items:
                            if not self.active_cheats.get(cid, False):
                                continue

                            # Isolamento de processo: não congelar valores de outro jogo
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
                            elif any(t in cheat_type for t in ["byte", "int", "binary"]):
                                val = int(raw_val) if raw_val is not None else 999
                                self.mem.write_int(resolved_addr, val)
                except Exception:
                    pass
                time.sleep(0.05) # 20 Hz (adequado para freeze sem sobrecarga de CPU)

        threading.Thread(target=_enforce_loop, daemon=True).start()

    def _delete_cheat(self, cheat):
        """Remove o cheat do jogo ativo com confirmação."""
        if not self.selected_game:
            return
        desc = cheat.get("description", "Cheat")
        if messagebox.askyesno("Excluir Cheat", f"Tem certeza que deseja remover o cheat:\n'{desc}'?"):
            cid = cheat["id"]
            if self.active_cheats.get(cid):
                self._toggle_live_cheat(cid, cheat, force_val=False)

            self.selected_game["cheats"] = [c for c in self.selected_game.get("cheats", []) if c["id"] != cid]
            self._save_presets()
            self._render_cheats_list()

    def _open_save_vault_modal(self):
        """Abre janela para backup e restauração rápida de saves do jogo."""
        if not self.selected_game:
            return

        game_id = self.selected_game.get("id", "")
        game_name = self.selected_game.get("game_name", "")

        modal = ctk.CTkToplevel(self)
        modal.title(f"💾 Save Game Vault - {game_name}")
        modal.geometry("540x440")
        modal.resizable(False, False)

        header_lbl = ctk.CTkLabel(
            modal,
            text=f"Gerenciador de Saves: {game_name}",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#00d2ff"
        )
        header_lbl.pack(pady=(15, 4), padx=20, anchor="w")

        save_loc = SaveGameVault.find_save_folder(game_id)
        loc_str = save_loc if save_loc else "Pasta de Save não detectada automaticamente (você pode selecionar)"
        loc_lbl = ctk.CTkLabel(modal, text=f"Local do Save: {loc_str}", font=ctk.CTkFont(size=10), text_color="#8888aa", wraplength=500, justify="left")
        loc_lbl.pack(padx=20, pady=(0, 10), anchor="w")

        # Botão Criar Backup Agora
        btn_frame = ctk.CTkFrame(modal, fg_color="transparent")
        btn_frame.pack(fill="x", padx=20, pady=5)

        backups_box = ctk.CTkScrollableFrame(modal, label_text="BACKUPS DISPONÍVEIS", height=200)
        backups_box.pack(fill="both", expand=True, padx=20, pady=10)

        def refresh_backups_list():
            for widget in backups_box.winfo_children():
                widget.destroy()

            b_list = SaveGameVault.list_backups(game_id)
            if not b_list:
                ctk.CTkLabel(backups_box, text="Nenhum backup criado ainda.", text_color="#666688").pack(pady=20)
                return

            for b in b_list:
                row = ctk.CTkFrame(backups_box, corner_radius=6, fg_color=("#222234", "#191928"))
                row.pack(fill="x", pady=3, padx=2)

                lbl = ctk.CTkLabel(row, text=f"{b['name']} ({b['date']})", font=ctk.CTkFont(size=11), anchor="w")
                lbl.pack(side="left", padx=10, pady=6)

                rst_btn = ctk.CTkButton(
                    row,
                    text="Restaurar",
                    width=70,
                    height=24,
                    fg_color="#008066",
                    hover_color="#00a382",
                    font=ctk.CTkFont(size=10, weight="bold"),
                    command=lambda p=b['path']: do_restore(p)
                )
                rst_btn.pack(side="right", padx=6, pady=6)

        def do_backup():
            res = SaveGameVault.create_backup(game_id, custom_save_dir=save_loc)
            if res["success"]:
                messagebox.showinfo("Backup Criado!", res["message"])
                refresh_backups_list()
            else:
                messagebox.showerror("Erro de Backup", res["message"])

        def do_restore(b_path):
            if messagebox.askyesno("Restaurar SaveGame", "Tem certeza que deseja sobrescrever o save atual do jogo com este backup?"):
                res = SaveGameVault.restore_backup(game_id, b_path, custom_save_dir=save_loc)
                if res["success"]:
                    messagebox.showinfo("Sucesso!", res["message"])
                else:
                    messagebox.showerror("Erro", res["message"])

        create_btn = ctk.CTkButton(
            btn_frame,
            text="💾 Criar Ponto de Restauração Agora",
            fg_color="#553388",
            hover_color="#6e44aa",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=do_backup
        )
        create_btn.pack(fill="x")

        refresh_backups_list()

    def _import_external_ct(self):
        """Permite selecionar qualquer arquivo .CT baixado da internet e importar os cheats para o catálogo."""
        file_path = filedialog.askopenfilename(
            title="Selecionar Tabela do Cheat Engine (.CT)",
            filetypes=[("Cheat Engine Table", "*.ct"), ("Todos os Arquivos", "*.*")]
        )
        if not file_path:
            return

        parsed_game = CheatTableImporter.parse_ct_file(file_path)
        if not parsed_game or not parsed_game.get("cheats"):
            messagebox.showwarning("Importador .CT", "Nenhum cheat válido foi encontrado dentro desta tabela .CT.")
            return

        # Verifica se já existe um jogo com esse ID ou adiciona
        existing = next((p for p in self.presets if p["id"] == parsed_game["id"]), None)
        if existing:
            existing["cheats"].extend(parsed_game["cheats"])
            target_game = existing
        else:
            self.presets.append(parsed_game)
            target_game = parsed_game

        self._save_presets()
        self._select_game(target_game)
        messagebox.showinfo(
            "Tabela .CT Importada!",
            f"O jogo '{target_game['game_name']}' foi importado com {len(parsed_game['cheats'])} cheats com sucesso!"
        )

    def _on_speed_changed(self, val):
        val_rounded = round(val, 2)
        self.speed_val_lbl.configure(text=f"{val_rounded:.2f}x")
        self.speedhack.set_speed(val_rounded)

    def _reset_speed(self):
        self.speed_slider.set(1.0)
        self.speed_val_lbl.configure(text="1.0x (Normal)")
        self.speedhack.reset_speed()

    def _launch_hud(self):
        if not self.hud.root:
            self.hud.create_window()
            hud_dict = {c["description"]: True for c in self.active_cheat_objects.values()}
            self.hud.update_cheats(hud_dict)
        self.hud.toggle_visibility()

    def _sync_cloud(self):
        presets_path = os.path.join(os.path.dirname(__file__), "templates", "presets.json")
        added = CloudHub.sync_local_with_cloud(presets_path)
        self.presets = self._load_presets()
        self._render_game_list()
        messagebox.showinfo("Cloud Hub", f"Sincronização concluída!\nNovos presets adicionados: {added}")

    def _open_ai_assistant_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("🤖 AI Cheat Assistant - Análise Estratégica")
        modal.geometry("560x480")
        modal.resizable(False, False)

        game_name = self.selected_game.get("game_name", "Jogo") if self.selected_game else "Jogo"
        engine_type = self.selected_game.get("engine_type", "Nativo / Custom") if self.selected_game else "Nativo"
        proc = self.selected_game.get("process_name", "") if self.selected_game else ""

        report = AIAssistantEngine.analyze_game(game_name, engine_type, proc)

        title_lbl = ctk.CTkLabel(modal, text=f"Análise de Engine: {game_name}", font=ctk.CTkFont(size=16, weight="bold"), text_color="#00d2ff")
        title_lbl.pack(pady=(16, 8), padx=20, anchor="w")

        box = ctk.CTkTextbox(modal, height=360)
        box.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        content = (
            f"🎮 Jogo: {report['game_name']}\n"
            f"⚙️ Engine Identificada: {report['engine_type']}\n"
            f"📍 Módulo Base Recomendado: {report['base_module']}\n\n"
            f"--- DIAGNÓSTICO E ESTRATÉGIA ---\n"
            f"{report['analysis']}\n\n"
            f"--- PADRÕES DE MEMÓRIA SUGERIDOS ---\n"
            f"{report['patterns']}\n\n"
        )
        for p in report["patterns"]:
            content += f"• {p['name']}: {p['hint']}\n"

        content += f"\n--- TIPOS DE DADOS MAIS EFICAZES ---\n"
        for t in report["recommended_types"]:
            content += f"✓ {t}\n"

        box.insert("end", content)
        box.configure(state="disabled")

    def _open_scanner_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("🔍 CheatCraft Universal Memory & Pointer Scanner")
        modal.geometry("680x580")
        modal.resizable(False, False)

        header_lbl = ctk.CTkLabel(
            modal,
            text="Scanner Universal + Pointer Scan + Criar Cheat na Hora",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#00d2ff"
        )
        header_lbl.pack(pady=(12, 4))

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
            text_color="#9090b0",
            anchor="w"
        )
        status_lbl.pack(fill="x", padx=20, pady=(2, 4))

        results_scroll = ctk.CTkScrollableFrame(modal, label_text="ENDEREÇOS ENCONTRADOS (CLIQUE PARA SELECIONAR)", height=230)
        results_scroll.pack(fill="both", expand=True, padx=20, pady=4)

        pointer_scroll = ctk.CTkScrollableFrame(modal, label_text="CADEIAS DE PONTEIROS ESTÁTICOS (SOBREVIVE AO REINÍCIO)", height=110)
        pointer_scroll.pack(fill="x", padx=20, pady=4)

        scanner_state = {
            "addresses": [],
            "selected_addr": None,
            "selected_pointer": None,
            "val_type": "4 Bytes",
        }

        def _render_address_rows(addrs):
            for w in results_scroll.winfo_children():
                w.destroy()

            val_type = type_combo.get()
            for addr in addrs[:50]:
                cur_val = PointerScanner.read_current_value(self.mem, addr, val_type)
                val_txt = f"{cur_val}" if cur_val is not None else "?"
                is_sel = (scanner_state["selected_addr"] == addr)
                row_btn = ctk.CTkButton(
                    results_scroll,
                    text=f"0x{addr:08X}   |   Valor Atual: {val_txt}",
                    anchor="w",
                    height=26,
                    fg_color="#0066cc" if is_sel else ("#222234", "#181826"),
                    hover_color="#2d3d5c",
                    font=ctk.CTkFont(family="Consolas", size=12),
                    command=lambda a=addr: _select_address(a),
                )
                row_btn.pack(fill="x", pady=2)

            if len(addrs) > 50:
                ctk.CTkLabel(
                    results_scroll,
                    text=f"... e mais {len(addrs) - 50} endereços. Faça 'Next Scan' para filtrar.",
                    text_color="#8888aa",
                    font=ctk.CTkFont(size=11),
                ).pack(pady=4)

        def _select_address(addr):
            scanner_state["selected_addr"] = addr
            scanner_state["selected_pointer"] = None
            status_lbl.configure(text=f"Selecionado: 0x{addr:08X} — Pronto para Pointer Scan ou Vincular Cheat!", text_color="#00ff66")
            _render_address_rows(scanner_state["addresses"])

        def _render_pointer_rows(chains):
            for w in pointer_scroll.winfo_children():
                w.destroy()
            if not chains:
                ctk.CTkLabel(pointer_scroll, text="Nenhum ponteiro estático 1-nível encontrado.", text_color="#8888aa", font=ctk.CTkFont(size=11)).pack(pady=6)
                return
            for ch in chains:
                offs_txt = ", ".join(hex(o) for o in ch["offsets"])
                is_sel = (scanner_state["selected_pointer"] == ch)
                p_btn = ctk.CTkButton(
                    pointer_scroll,
                    text=f"{ch['address']}  ->  [{offs_txt}]",
                    anchor="w",
                    height=24,
                    fg_color="#007755" if is_sel else ("#222234", "#181826"),
                    hover_color="#2d4d44",
                    font=ctk.CTkFont(family="Consolas", size=11),
                    command=lambda c=ch: _select_pointer(c),
                )
                p_btn.pack(fill="x", pady=2)

        def _select_pointer(chain):
            scanner_state["selected_pointer"] = chain
            status_lbl.configure(text=f"Ponteiro selecionado: {chain['address']} {chain['offsets']}", text_color="#00ffcc")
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
            status_lbl.configure(text=f"Executando {mode} para '{v}' ({val_type})...", text_color="#ffcc00")

            def _worker():
                try:
                    if not self.mem.pm or not self.mem.is_connected:
                        if modal.winfo_exists():
                            modal.after(0, lambda: status_lbl.configure(text="Erro: Processo do jogo não está conectado!", text_color="#ff5555"))
                        return

                    if mode == "First Scan":
                        self.scanner.set_process(self.mem.pm)
                        res = self.scanner.first_scan(v, val_type=val_type)
                    else:
                        res = self.scanner.next_scan(v, val_type=val_type)

                    scanner_state["addresses"] = res
                    if res and scanner_state["selected_addr"] not in res:
                        scanner_state["selected_addr"] = res[0] if len(res) <= 50 else None

                    def _update():
                        if modal.winfo_exists():
                            status_lbl.configure(text=f"{mode} concluído: {len(res)} endereços encontrados.", text_color="#00ff66" if res else "#ffaa44")
                            _render_address_rows(res)

                    if modal.winfo_exists():
                        modal.after(0, _update)
                except Exception as ex:
                    if modal.winfo_exists():
                        modal.after(0, lambda e=ex: status_lbl.configure(text=f"Erro no {mode}: {e}", text_color="#ff5555"))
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
            status_lbl.configure(text=f"Buscando ponteiros estáticos para 0x{target:08X}...", text_color="#ffcc00")

            def _ptr_worker():
                try:
                    chains = PointerScanner.find_pointer_chains(self.mem, target)
                    if modal.winfo_exists():
                        modal.after(0, lambda: (
                            status_lbl.configure(text=f"Pointer Scan concluído: {len(chains)} ponteiro(s) estático(s).", text_color="#00ff66" if chains else "#ffaa44"),
                            _render_pointer_rows(chains),
                        ))
                except Exception as ex:
                    if modal.winfo_exists():
                        modal.after(0, lambda e=ex: status_lbl.configure(text=f"Erro no Pointer Scan: {e}", text_color="#ff5555"))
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

        fs_btn = ctk.CTkButton(btn_frame, text="First Scan", width=95, fg_color="#0080ff", hover_color="#0066cc", command=lambda: _run_scan("First Scan"))
        fs_btn.pack(side="left", padx=(0, 6))

        ns_btn = ctk.CTkButton(btn_frame, text="Next Scan", width=95, fg_color="#00a86b", hover_color="#008f5a", command=lambda: _run_scan("Next Scan"))
        ns_btn.pack(side="left", padx=(0, 6))

        refresh_btn = ctk.CTkButton(btn_frame, text="🔄 Valores", width=85, fg_color="#2c2c40", hover_color="#3a3a55", command=do_refresh_values)
        refresh_btn.pack(side="left", padx=(0, 6))

        ptr_btn = ctk.CTkButton(btn_frame, text="🔎 Pointer Scan", width=115, fg_color="#443366", hover_color="#5a4488", command=do_pointer_scan)
        ptr_btn.pack(side="left", padx=(0, 6))

        bind_btn = ctk.CTkButton(btn_frame, text="⚡ Criar / Calibrar Cheat", fg_color="#cc6600", hover_color="#e67300", font=ctk.CTkFont(weight="bold"), command=do_bind_cheat)
        bind_btn.pack(side="right", fill="x", expand=True)

    def _open_bind_cheat_dialog(self, addr_str, offsets, val_type, parent=None):
        """Permite criar um cheat novo na hora ou calibrar um cheat existente com o endereço/ponteiro encontrado."""
        dlg = ctk.CTkToplevel(parent or self)
        dlg.title("⚡ Criar ou Calibrar Cheat")
        dlg.geometry("460x440")
        dlg.resizable(False, False)

        ctk.CTkLabel(dlg, text=f"Endereço / Ponteiro: {addr_str} {offsets}", font=ctk.CTkFont(size=11, weight="bold"), text_color="#00d2ff").pack(padx=20, pady=(14, 6), anchor="w")

        existing_cheats = self.selected_game.get("cheats", []) if self.selected_game else []
        calib_options = ["➕ Criar Novo Cheat"] + [f"Calibrar: {c['description']}" for c in existing_cheats]

        ctk.CTkLabel(dlg, text="Modo:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(4, 2))
        mode_combo = ctk.CTkComboBox(dlg, values=calib_options)
        mode_combo.set(calib_options[0])
        mode_combo.pack(fill="x", padx=20)

        ctk.CTkLabel(dlg, text="Nome do Novo Cheat (se criar novo):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        name_entry = ctk.CTkEntry(dlg, placeholder_text="Ex: Pal Spheres Infinitas / Dinheiro CS 1.6")
        name_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(dlg, text="Valor para Congelar:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        val_entry = ctk.CTkEntry(dlg, placeholder_text="Ex: 999 ou 16000")
        val_entry.insert(0, "999.0" if val_type == "Float" else "999")
        val_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(dlg, text="Hotkey (Opcional):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        hk_entry = ctk.CTkEntry(dlg, placeholder_text="Ex: NUMPAD 5")
        hk_entry.insert(0, f"NUMPAD {min(len(existing_cheats) + 1, 9)}")
        hk_entry.pack(fill="x", padx=20)

        def _apply_bind():
            choice = mode_combo.get()
            raw_val = val_entry.get().strip()
            try:
                parsed_val = float(raw_val) if val_type in ("Float", "Double") else int(float(raw_val))
            except ValueError:
                parsed_val = 999.0 if val_type in ("Float", "Double") else 999

            if choice == "➕ Criar Novo Cheat":
                desc = name_entry.get().strip() or f"Cheat ({addr_str})"
                new_cheat = {
                    "id": f"custom_{int(time.time())}",
                    "description": desc,
                    "type": val_type,
                    "default_value": parsed_val,
                    "address": addr_str,
                    "offsets": list(offsets),
                    "hotkey": hk_entry.get().strip() or "None",
                }
                self.selected_game["cheats"].append(new_cheat)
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
            self._render_cheats_list()
            dlg.destroy()
            messagebox.showinfo("CheatCraft", "Cheat salvo e calibrado com sucesso!")

        ctk.CTkButton(dlg, text="💾 Salvar & Aplicar no Jogo", fg_color="#00a86b", hover_color="#008f5a", command=_apply_bind).pack(fill="x", padx=20, pady=20)

    def _open_new_game_modal(self):
        """Permite criar um perfil de jogo na hora escolhendo qualquer processo ativo no PC ou digitando o .exe."""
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
        engine_combo = ctk.CTkComboBox(modal, values=["Nativo / Custom", "Unreal Engine 5", "Unity", "GoldSrc (32-bit)", "RE Engine", "Creation Engine"])
        engine_combo.pack(fill="x", padx=20)

        def _create_profile():
            exe = exe_entry.get().strip() or proc_combo.get().strip()
            gname = name_entry.get().strip() or exe.replace(".exe", "")
            if not exe:
                return
            gid = gname.lower().replace(" ", "_").replace(":", "")
            existing = next((p for p in self.presets if p["process_name"].lower() == exe.lower()), None)
            if existing:
                self._select_game(existing)
                modal.destroy()
                return

            new_game = {
                "id": gid,
                "game_name": gname,
                "engine_type": engine_combo.get(),
                "process_name": exe,
                "cheats": [],
            }
            self.presets.insert(0, new_game)
            self._save_presets()
            self._select_game(new_game)
            modal.destroy()
            messagebox.showinfo("Perfil Criado", f"Perfil '{gname}' ({exe}) criado!\nUse o Memory Scanner para achar e vincular seus cheats na hora.")

        ctk.CTkButton(modal, text="✅ Criar Perfil & Abrir", fg_color="#0080ff", hover_color="#0066cc", command=_create_profile).pack(fill="x", padx=20, pady=22)

    def _resolve_game_aobs_async(self, game_dict):
        """Resolve assinaturas AOB configuradas nos cheats do jogo conectado em segundo plano."""
        if not game_dict or not self.mem.is_connected:
            return

        def _worker():
            for cheat in game_dict.get("cheats", []):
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
            filetypes=[("Cheat Engine Table", "*.ct"), ("Todos os Arquivos", "*.*")]
        )

        if file_path:
            try:
                CheatTableGenerator.generate_ct(
                    game_title=self.selected_game["game_name"],
                    process_name=self.selected_game["process_name"],
                    entries=self.selected_game["cheats"],
                    output_path=file_path
                )
                messagebox.showinfo(
                    "Tabela .CT Gerada com Sucesso!",
                    f"A tabela do Cheat Engine foi criada com sucesso:\n\n{file_path}\n\nVocê já pode abri-la diretamente no Cheat Engine!"
                )
            except Exception as e:
                messagebox.showerror("Erro ao Gerar Tabela", f"Falha: {e}")

    def _open_event_log_modal(self):
        """Exibe o Event Log diagnóstico com atualização, limpeza e exportação."""
        modal = ctk.CTkToplevel(self)
        modal.title("📋 CheatCraft Event Log")
        modal.geometry("680x440")
        modal.minsize(520, 320)

        header = ctk.CTkLabel(
            modal,
            text="Log de Diagnóstico (Attach, AoB Scans & Patches Reversíveis)",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#00d2ff",
        )
        header.pack(anchor="w", padx=16, pady=(14, 6))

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
        ctk.CTkButton(btn_bar, text="🧹 Limpar", width=100, fg_color="#4a2c33", hover_color="#663842", command=clear_log).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btn_bar, text="💾 Exportar .log", width=120, fg_color="#006699", hover_color="#0088cc", command=export_log).pack(side="right")

        refresh_log()
        return modal

    def _open_add_cheat_modal(self):
        modal = ctk.CTkToplevel(self)
        modal.title("Adicionar Novo Cheat / Modificador")
        modal.geometry("460x540")
        modal.resizable(False, False)

        ctk.CTkLabel(modal, text="Nome / Descrição:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(15, 2))
        desc_entry = ctk.CTkEntry(modal, placeholder_text="Ex: Munição Infinita")
        desc_entry.pack(fill="x", padx=20)

        ctk.CTkLabel(modal, text="Tipo de Dado:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        type_combo = ctk.CTkComboBox(modal, values=["4 Bytes", "Float", "Double", "Binary", "AoB Patch", "Auto Assembler Script"])
        type_combo.pack(fill="x", padx=20)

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

            offsets_raw = offsets_entry.get().strip()
            parsed_offsets = []
            if offsets_raw:
                for off in offsets_raw.split(","):
                    off_clean = off.strip()
                    try:
                        parsed_offsets.append(int(off_clean, 16) if "0x" in off_clean.lower() else int(off_clean))
                    except ValueError:
                        pass

            new_c = {
                "id": f"custom_{int(time.time())}",
                "description": desc,
                "type": type_combo.get(),
                "address": addr_entry.get().strip() or f'"{self.selected_game["process_name"]}"+0',
                "offsets": parsed_offsets,
                "hotkey": "None"
            }

            aob_val = aob_entry.get().strip()
            if aob_val:
                new_c["aob_pattern"] = aob_val
            patch_val = patch_entry.get().strip()
            if patch_val:
                new_c["patch_bytes"] = patch_val

            self.selected_game["cheats"].append(new_c)
            self._save_presets()
            self._render_cheats_list()
            modal.destroy()

        save_btn = ctk.CTkButton(modal, text="💾 Salvar Cheat", fg_color="#00a86b", hover_color="#008f5a", command=save_cheat)
        save_btn.pack(pady=18, padx=20, fill="x")

    def _manual_steam_scan(self):
        threading.Thread(target=self._run_steam_scan, daemon=True).start()

    def _start_steam_scan_async(self):
        threading.Thread(target=self._run_steam_scan, daemon=True).start()

    def _run_steam_scan(self):
        detected = GameScanner.scan_installed_games()
        if detected:
            for d in detected:
                if not any(p["process_name"].lower() == d["executable"].lower() for p in self.presets):
                    self.presets.append({
                        "id": d["name"].lower().replace(" ", "_"),
                        "game_name": f"{d['name']} ({d['engine_type']})",
                        "engine_type": d["engine_type"],
                        "process_name": d["executable"],
                        "cheats": [
                            {
                                "id": "god_mode",
                                "description": "God Mode (Auto-Generated)",
                                "type": "Float",
                                "address": f'"{d["executable"]}"+0',
                                "offsets": [0],
                                "hotkey": "NUMPAD 1"
                            }
                        ]
                    })
            self.after(0, self._render_game_list)

    def _find_running_preset(self):
        """Checks active OS processes and returns the first matching preset in self.presets."""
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
            while True:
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
                        self.after(0, lambda p=proc_name: self.status_badge.configure(
                            text=f"● Conectado ({p})", text_color="#00ff66"
                        ))
                    else:
                        if self.was_connected:
                            SoundFeedback.play_disconnected()
                            self.was_connected = False
                            self.patch_engine.active_patches.clear()
                            self.event_log.log("WARN", f"Processo desconectado: {proc_name}")

                        # Auto-detecta se outro jogo do catálogo foi aberto
                        if self.auto_detect_enabled:
                            matched = self._find_running_preset()
                            if matched and matched.get("id") != self.selected_game.get("id"):
                                self.after(0, lambda g=matched: self._select_game(g))
                                time.sleep(0.5)
                                continue

                        self.after(0, lambda p=proc_name: self.status_badge.configure(
                            text=f"● Desconectado ({p})", text_color="#ff5555"
                        ))
                time.sleep(1.5)

        threading.Thread(target=monitor, daemon=True).start()

    def destroy(self):
        """Limpa hotkeys globais, encerra HUD/mira e desconecta com segurança."""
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
