# 🎮 CheatCraft Studio v4.0 Ultimate

> **Universal Single-Player Game Modder, Mega AAA Presets Hub & Cheat Engine (.CT) Studio**

[![GitHub Release](https://img.shields.io/badge/release-v4.0--ultimate-00d2ff.svg)](https://github.com/Henrique1601/CheatCraft)
[![Presets](https://img.shields.io/badge/presets-25%2B%20AAA%20Games-green.svg)](#)
[![Python Version](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://python.org)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-orange.svg)](#)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](#)

**CheatCraft Studio Ultimate** é a suíte definitiva para PC voltada ao modding, engenharia reversa e manipulação de memória para jogos singleplayer offline. 

Ele reúne o maior catálogo nativo de presets para **25+ dos jogos mais jogados do mundo**, além de um **Importador Universal de Tabelas `.CT`**, permitindo carregar qualquer cheat espalhado pela internet (Fearless Revolution, fóruns de Cheat Engine, GitHub) com apenas 1 clique!

---

## 📚 Mega Catálogo Nativo de Jogos (25+ Títulos AAA)

| Jogo | Processo | Engine | Cheats Inclusos |
| :--- | :--- | :--- | :--- |
| **Grand Theft Auto V** | `GTA5.exe` | RAGE | God Mode, Munição Infinita, $999M, Sem Polícia |
| **Red Dead Redemption 2** | `RDR2.exe` | RAGE | Saúde Arthur/Cavalo, Stamina, Dead Eye, Dinheiro |
| **The Witcher 3: Wild Hunt** | `witcher3.exe` | REDengine 3 | God Mode Geralt, Vigor Infinito, Ouro, Peso Zero |
| **The Elder Scrolls V: Skyrim** | `SkyrimSE.exe` | Creation Engine | Vida, Magicka, Stamina, Ouro Infinito |
| **God of War (PC)** | `GoW.exe` | Santa Monica | Vida Kratos, Fúria Espartana, Prata, XP |
| **Sekiro: Shadows Die Twice** | `sekiro.exe` | FromSoftware | Vida, Postura Imbatível, Emblemas, Sen |
| **Elden Ring** | `eldenring.exe` | FromSoftware | HP, FP, Stamina, Runas 99.999.999 |
| **Monster Hunter: World** | `MonsterHunterWorld.exe` | MT Framework | Vida, Stamina, Zenny Ilimitado |
| **Fallout 4** | `Fallout4.exe` | Creation Engine | Vida, AP Infinito, Tampas de Garrafa, Munição |
| **Hogwarts Legacy** | `HogwartsLegacy.exe` | Unreal Engine 4 | Vida, Magia Antiga, Galeões de Ouro |
| **Resident Evil 4 Remake** | `re4.exe` | RE Engine | Leon Invencível, Munição, Pesetas 9.999.999 |
| **Resident Evil 2 Remake** | `re2.exe` | RE Engine | Vida, Munição Infinita, Fitas de Tinta |
| **Cyberpunk 2077** | `Cyberpunk2077.exe` | REDengine 4 | Vida V, Stamina, Munição, Eddies 99.999.999 |
| **Hollow Knight** | `hollow_knight.exe` | Unity | Máscaras Infinitas, Alma, Geo 99.999 |
| **Dark Souls III** | `DarkSoulsIII.exe` | FromSoftware | HP, FP, Stamina, Almas 9.999.999 |
| **Marvel's Spider-Man Remastered**| `spiderman.exe` | Insomniac | God Mode, Foco Infinito, Gadgets, Speedhack |
| **Spider-Man: Miles Morales** | `MilesMorales.exe` | Insomniac | Vida, Poder Venom, Invisibilidade Ilimitada |
| **Batman: Arkham Knight** | `BatmanAK.exe` | Unreal Engine 3 | Vida Batman/Batmóvel, Pontos WayneTech |
| **Doom Eternal** | `DOOMEternalx64vk.exe` | id Tech 7 | Slayer Invencível, Armadura, Munição |
| **Devil May Cry 5** | `DevilMayCry5.exe` | RE Engine | Vida Dante/Nero, Devil Trigger, Orbes |
| **Assassin's Creed Valhalla** | `ACValhalla.exe` | AnvilNext 2.0 | Vida Eivor, Stamina, Prata Ilimitada |
| **Horizon Zero Dawn** | `HorizonZeroDawn.exe` | Decima Engine | Aloy Invencível, Flechas, Estilhaços |
| **Starfield** | `Starfield.exe` | Creation Engine 2 | Vida, Oxigênio (O2), Créditos 99.999.999 |
| **Baldur's Gate 3** | `bg3.exe` | Divinity Engine | Vida do Grupo, Espaços de Magia, Ouro |
| **Dead Space Remake** | `DeadSpace.exe` | Frostbite | Vida Isaac, Estase Infinita, Créditos |

---

## ⚡ Novas Funcionalidades da v4.0 Ultimate

* 📥 **Importador Universal de Tabelas `.CT` da Web**: Baixe qualquer tabela do Cheat Engine de qualquer site da internet, clique em **"Importar Tabela .CT da Web"** e os cheats serão lidos, parseados e adicionados imediatamente à interface do CheatCraft!
* 🪟 **In-Game HUD com Contador de FPS e Mira Gamer**: Overlay semi-transparente sobre o jogo com tecla **`[Insert]`**, medidor de FPS em tempo real e mira virtual customizável.
* ⏱️ **Speedhack Universal de Tempo**: Acelere ou desacelere qualquer jogo de **0.25x** até **5.0x / 10.0x**.
* 🤖 **AI Cheat Assistant**: Diagnóstico arquitetural de engines (*Unity, Unreal, RE Engine, FromSoftware, Creation*) com recomendações de offsets.
* 🔍 **Scanner de Memória & PointerScanner**: First Scan / Next Scan embutidos para encontrar valores e cadeias de ponteiros dinâmicos.
* 🎯 **Biblioteca AOB com Wildcards Reais (`AOBLibrary` + `PatternScanner`)**: Varredura resiliente a patches via regex (`?`/`??`) em módulo ou processo inteiro (`VirtualQueryEx`), com cache de offsets relativo ao módulo.
* 🩹 **Patch Engine Reversível (`PatchEngine`)**: Suporte a cheats `AoB Patch` / `Byte Patch` com checagem opcional de `expected_bytes`, ajuste temporário de proteção (`VirtualProtectEx`) e restauração automática dos bytes originais ao desativar ou fechar o app.
* 📋 **Event Log Diagnóstico**: Histórico de conexão ao processo, resolução de assinaturas AoB e patches aplicados/abortados, com exportação para `.log` e barra ao vivo no rodapé.
* 🏭 **Fábrica de Trainers Standalone por Jogo (`TrainerBuilder`)**: Gere um trainer exclusivo e portátil para qualquer jogo do catálogo (`exports/trainers/<jogo>_trainer/`), com manifest JSON, assinaturas AoB embutidas, `run_trainer.py`, `iniciar_trainer.bat`, `trainer.spec` e `build_exe.bat`.
* 🎨 **CheatCraft Studio v5.5 UI**: Interface dark em camadas (`Obsidian Cyan`, `Emerald Matrix`, `Crimson Forge`, `Amethyst Pro`), filtros por categoria (`Todos`, `Emuladores`, `Com AoB`), edição completa de cheats, badges de tipo/hotkey e rollback seguro de saves no Save Vault.
* 📦 **Build Nativo Standalone (.exe)**: Executável portátil compilado em `dist/CheatCraft_Studio/CheatCraft_Studio.exe`.

---

## 🚀 Como Usar

### Executar pelo Launcher:
```powershell
python launcher.py
```
*(Ou dê um duplo clique no arquivo `iniciar_cheatcraft.bat`)*

### Executar pelo Executável (.exe portátil):
Dê dois cliques em:
```text
dist\CheatCraft_Studio\CheatCraft_Studio.exe
```

---

## ⚖️ Aviso Legal / Disclaimer

O **CheatCraft Studio** foi desenvolvido exclusivamente para fins de estudo, engenharia reversa e uso em jogos **singleplayer offline**. Não utilize em jogos multiplayer ou com anti-cheats online.
