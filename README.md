# Minecraft Mod Auto-Translator

![Release](https://img.shields.io/badge/Release-v1.0.0-10B981?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20(x64)-0F1115?style=flat-square)
![Engines](https://img.shields.io/badge/Engines-Ollama%20AI%20%2B%20Argos%20Offline-059669?style=flat-square)
![Output](https://img.shields.io/badge/Output-Non--Destructive%20Resource%20Pack-171A21?style=flat-square)

**Minecraft Mod Auto-Translator** is a Windows desktop localization tool that automatically scans `.minecraft/mods/*.jar` for missing language entries, infers in-game item/block context, translates strings using **Local AI (Ollama)** or **Offline Argos Translate**, and outputs a ready-to-use Minecraft resource pack without modifying your mod files.

---

## Key Features

- **Dual Translation Engines**
  - **Local AI (Ollama):** Runs lightweight local LLMs (`qwen3.5:2b`, `llama3.2:3b`, `translategemma:4b`, etc.). If Ollama is not installed on your system, the app automatically downloads, silently installs, and starts the background service before pulling your selected model.
  - **Argos Translate (Offline):** Pure offline neural translation engine requiring zero GPU or Ollama setup.
- **Game Context Disambiguation**
  - Parses localization key prefixes (`block.`, `item.`, `entity.`, `enchantment.`, `tooltip.`, `advancement.`, `gui.`) so ambiguous terms translate accurately based on usage (e.g., `block.* Chest` → `儲物箱` vs. `armor.* Chest` → `胸甲`).
- **Strict Color Code & Placeholder Preservation**
  - Validates Minecraft formatting codes (`§a`–`§r`) and format specifiers (`%s`, `%1$s`, `%d`, `\n`) via regular expressions, automatically triggering a single-entry retry if an LLM alters any token.
- **Built-in Chinese Variant Fast Path (`zh_cn` ↔ `zh_tw`)**
  - Detects existing Chinese localization files inside mods and converts them instantaneously via **OpenCC** (`s2twp`, `s2t`, `s2hk`) paired with official Minecraft terminology mappings (e.g., *Netherite → 獄髓*, *Spawner → 生怪磚*).
- **Multi-Threaded Pipelining & String Deduplication**
  - Configurable **1–4 concurrent worker pipelines** with `HTTP Keep-Alive` connection pooling and automatic duplicate string merging for fast modpack throughput.
- **Persistent Incremental Disk Cache**
  - Streams every translated entry to `~/.mc_mod_translator/translation_cache.json`. Safely cancel mid-run or update modpacks later with instant cache hits.
- **100% Non-Destructive Output**
  - Opens `.jar` archives strictly read-only and generates a standalone resource pack under `.minecraft/resourcepacks/autotranslate_pack`.

---

## Quick Start

### 1. Download & Install
Download **`MCModTranslator_Setup_v1.0.0.exe`** (~260 MB) from the [Releases](https://github.com/Simonxd5740/Mcmodtranslate/releases) page and run the installer. No administrator privileges or Python environment setup required.

### 2. Scan & Translate
1. Launch **Minecraft Mod Auto-Translator**.
2. Click **Select Folder** and choose your `.minecraft` instance directory (supports CurseForge, Modrinth App, Prism Launcher, and vanilla launchers).
3. Click **⚙ Settings** (optional) to choose your target language (`zh_tw`, `zh_cn`, `ja_jp`, `ko_kr`, etc.), translation engine, AI model, and worker count.
4. Click **▶ Start**.

### 3. Enable in Minecraft
Open Minecraft and navigate to **Options → Resource Packs**, then move **`autotranslate_pack`** to the **Selected** column.

---

## Supported Local AI Models

The app includes 8 curated Ollama presets with automatic batch-size tuning:

| Model | Parameters | Recommended RAM / VRAM | Best Use Case |
| :--- | :---: | :---: | :--- |
| **`qwen3.5:2b`** *(Default)* | 2B | ≥ 4 GB VRAM / RAM | Best overall balance of speed, accuracy, and resource usage |
| **`llama3.2:3b`** | 3B | ≥ 4 GB VRAM | Natural phrasing for quest books and advancement descriptions |
| **`qwen2.5:3b`** | 3B | ≥ 4 GB VRAM | High batch throughput and reliable JSON output structure |
| **`granite3.3:2b`** | 2B | ≥ 3 GB VRAM / RAM | IBM lightweight model with low memory overhead |
| **`qwen3.5:0.8b`** | 0.8B | ≥ 2 GB RAM (CPU-friendly) | Ultra-lightweight, fastest inference for large modpacks |
| **`gemma3:1b`** | 1B | ≥ 2 GB RAM (CPU-friendly) | Google low-latency lightweight translation |
| **`qwen3:1.7b`** | 1.7B | ≥ 3 GB RAM (CPU-friendly) | Balanced accuracy on CPU-only systems |
| **`translategemma:4b`** | 4B | ≥ 6 GB VRAM | Dedicated translation-tuned 4B model |

---

## Generated Resource Pack Structure

All localized files are written cleanly to your instance's `resourcepacks` folder with broad version compatibility (`pack_format: 15`, `supported_formats: [4, 64]`):

```text
.minecraft/
└── resourcepacks/
    └── autotranslate_pack/
        ├── pack.mcmeta
        └── assets/
            ├── mekanism/
            │   └── lang/
            │       └── zh_tw.json
            ├── create/
            │   └── lang/
            │       └── zh_tw.json
            └── ...
```

---

## FAQ

- **Can I run this without a dedicated NVIDIA GPU?**
  Yes. Switch the translation engine to **Argos Translate (Offline)** in **⚙ Settings**, or select CPU-friendly models such as `qwen3.5:0.8b` or `gemma3:1b` under Local AI mode.
- **Does this modify my `.jar` files or break server compatibility?**
  No. Mod `.jar` files are never modified. Because output is packaged as a standard client-side resource pack, you can toggle it on or off anytime without affecting multiplayer server checks.
- **Where are settings and translation caches stored?**
  All configuration files and disk caches are saved in `C:\Users\<YourUsername>\.mc_mod_translator\`. You can clear the cache anytime inside **⚙ Settings**.
