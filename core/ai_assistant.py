from typing import Dict, Any, List, Optional


class AIAssistantEngine:
    """
    Motor inteligente de analise de executaveis e engines de jogos.
    Recomenda offsets provaveis, estruturas de dados tipicas e padroes AOB
    de acordo com a engine detectada.
    """

    ENGINE_KNOWLEDGE_BASE = {
        "Unity": {
            "aliases": ("unity", "mono", "il2cpp"),
            "description": "Jogos desenvolvidos em Unity utilizam Mono ou IL2CPP. As variaveis de player costumam ficar em GameAssembly.dll ou UnityPlayer.dll.",
            "recommended_base_module": "GameAssembly.dll",
            "common_patterns": [
                {"name": "Health Component Offset", "hint": "Geralmente alocado em classes como PlayerHealth, offset tipico entre 0x20 e 0x58."},
                {"name": "TimeScale Offset", "hint": "UnityPlayer.dll Time.timeScale (Float entre 0.0 e 100.0)."},
            ],
            "recommended_types": ["Float (Health)", "4 Bytes (Coins/XP)", "Double (High Precision Money)"],
        },
        "Unreal Engine": {
            "aliases": ("unreal", "ue4", "ue5"),
            "description": "Jogos em Unreal Engine 4/5 usam UWorld -> PersistentLevel -> OwningGameInstance -> LocalPlayers.",
            "recommended_base_module": "<process_name>",
            "common_patterns": [
                {"name": "GWorld / UWorld Pointer", "hint": "Ponteiro principal RIP-relative de acesso as entidades e atores do mapa."},
                {"name": "APawn / ACharacter", "hint": "Contem a instancia do jogador, movimento e HealthComponent nativo."},
            ],
            "recommended_types": ["Float (Vida, Stamina)", "4 Bytes (Municao)", "Float (Velocidade)"],
        },
        "RE Engine": {
            "aliases": ("re engine", "re_engine"),
            "description": "A RE Engine (Capcom) armazena entidades e recursos via objetos gerenciados com instrucoes RIP-relative estaveis para AOB.",
            "recommended_base_module": "<process_name>",
            "common_patterns": [
                {"name": "Ammo / Item Decrement", "hint": "Procure por sub [reg+offset], reg na rotina de consumo de municao/itens."},
                {"name": "Player Health Struct", "hint": "Tipicamente int32 (ex: 1200/1200) acessado ao receber dano."},
            ],
            "recommended_types": ["4 Bytes (HP/Municao/Dinheiro)", "AoB Patch (NOP Decrement)"],
        },
        "FromSoftware": {
            "aliases": ("fromsoftware", "fromsoft", "souls"),
            "description": "Titulos FromSoftware (Elden Ring, Sekiro, DS3) concentram dados em WorldChrMan e GameDataMan resolvidos por AOB.",
            "recommended_base_module": "<process_name>",
            "common_patterns": [
                {"name": "WorldChrMan Pointer", "hint": "Ponteiro global para o personagem local (HP, FP, Stamina)."},
                {"name": "GameDataMan / Runas", "hint": "Estrutura separada para moeda/XP (Runas, Almas, Sen)."},
            ],
            "recommended_types": ["4 Bytes (HP/FP/Stamina/Runas)", "AoB Patch (Postura/Dano)"],
        },
        "RAGE": {
            "aliases": ("rage",),
            "description": "A RAGE Engine (GTA V, RDR2) usa CPedFactory / WorldPtr para jogador, veiculo/cavalo e inventario.",
            "recommended_base_module": "<process_name>",
            "common_patterns": [
                {"name": "WorldPtr -> CPed", "hint": "Acesso ao HP, colete, nivel de procurado e coordenadas."},
                {"name": "Weapon / Ammo Manager", "hint": "Ponteiro de municao e flags de recarga instantanea."},
            ],
            "recommended_types": ["Float (Vida/Stamina/Dead Eye)", "4 Bytes (Dinheiro/Municao/Wanted)"],
        },
        "Creation Engine": {
            "aliases": ("creation", "bethesda", "gamebryo"),
            "description": "Creation Engine (Skyrim, Fallout 4, Starfield) expoe Actor Values (Health, Magicka, Stamina, AP, O2) como Float.",
            "recommended_base_module": "<process_name>",
            "common_patterns": [
                {"name": "Player ActorValue", "hint": "Valores de atributos sao quase sempre Float positivos."},
                {"name": "Inventory Count", "hint": "Ouro, Tampas e Creditos costumam ser 4 Bytes no container do player."},
            ],
            "recommended_types": ["Float (HP/Stamina/AP/O2)", "4 Bytes (Ouro/Creditos/Municao)"],
        },
        "REDengine": {
            "aliases": ("redengine", "red engine"),
            "description": "REDengine (The Witcher 3, Cyberpunk 2077) armazena status de combate e economia em estruturas dinamicas com AOB.",
            "recommended_base_module": "<process_name>",
            "common_patterns": [
                {"name": "Vitality / Stamina Pool", "hint": "Pools continuos em Float com regeneracao constante."},
                {"name": "Currency / Inventory", "hint": "Ouro / Eddies armazenados em 4 Bytes."},
            ],
            "recommended_types": ["Float (Vida/Vigor/Stamina)", "4 Bytes (Ouro/Eddies/Municao)"],
        },
        "GoldSrc / Source": {
            "aliases": ("goldsrc", "source"),
            "description": "Engines GoldSrc (CS 1.6) e Source (32-bit/64-bit) guardam dados do player em modulos como client.dll, mp.dll ou hw.dll.",
            "recommended_base_module": "client.dll",
            "common_patterns": [
                {"name": "LocalPlayer Struct", "hint": "Cadeia curta (1-2 niveis) a partir de client.dll/mp.dll."},
                {"name": "Money / Ammo", "hint": "Inteiros 4 Bytes faceis de isolar via First/Next Scan."},
            ],
            "recommended_types": ["4 Bytes (HP/Armor/Money/Ammo)", "Float (Posicao/Velocidade)"],
        },
        "Frostbite": {
            "aliases": ("frostbite",),
            "description": "Frostbite (Dead Space Remake) separa logica de dano e recursos em componentes com ponteiros multinivel.",
            "recommended_base_module": "<process_name>",
            "common_patterns": [
                {"name": "Health / Stasis Float", "hint": "Vida e estase geralmente em Float com valor maximo normalizado."},
                {"name": "Ammo / Credits", "hint": "Municao e creditos em 4 Bytes."},
            ],
            "recommended_types": ["Float (Vida/Estase)", "4 Bytes (Municao/Creditos)"],
        },
        "Nativo / Custom": {
            "aliases": ("nativo", "custom"),
            "description": "Jogo compilado diretamente em C/C++ x86/x64. Utiliza estruturas estaticas ou alocacoes em heap.",
            "recommended_base_module": "<process_name>",
            "common_patterns": [
                {"name": "Array of Bytes (AOB)", "hint": "Ideal buscar instrucoes como 'sub [rax+offset], ecx' para isolar a rotina de dano/consumo."},
                {"name": "Pointer Chain Scan", "hint": "Cadeias multinivel a partir do modulo base .exe."},
            ],
            "recommended_types": ["4 Bytes", "Float", "AoB Patch (NOP Decrement)"],
        },
    }

    @classmethod
    def _resolve_engine_profile(cls, engine_type: str) -> Dict[str, Any]:
        key_l = (engine_type or "").strip().lower()
        for profile_name, profile in cls.ENGINE_KNOWLEDGE_BASE.items():
            if profile_name.lower() == key_l:
                return profile
            if any(alias in key_l for alias in profile.get("aliases", ())):
                return profile
        return cls.ENGINE_KNOWLEDGE_BASE["Nativo / Custom"]

    @classmethod
    def analyze_game(
        cls,
        game_name: str,
        engine_type: str,
        process_name: str,
        aob_library: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Gera recomendacoes sob medida para o jogo selecionado."""
        profile = cls._resolve_engine_profile(engine_type)

        aob_matches: List[Dict[str, Any]] = []
        if aob_library is not None:
            try:
                seen_ids = set()
                by_proc = aob_library.find_signatures(process_name=process_name) if process_name else []
                for sig in by_proc:
                    if sig["id"] not in seen_ids:
                        seen_ids.add(sig["id"])
                        aob_matches.append(sig)
                eng_key = (engine_type or "").split("/")[0].split()[0] if engine_type else ""
                if eng_key:
                    for sig in aob_library.find_signatures(engine=eng_key):
                        if sig["id"] not in seen_ids:
                            seen_ids.add(sig["id"])
                            aob_matches.append(sig)
            except Exception:
                pass

        return {
            "game_name": game_name,
            "engine_type": engine_type,
            "process_name": process_name,
            "analysis": profile["description"],
            "base_module": profile["recommended_base_module"].replace("<process_name>", process_name or "game.exe"),
            "patterns": profile["common_patterns"],
            "recommended_types": profile["recommended_types"],
            "aob_matches": aob_matches,
        }
