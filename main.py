from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from pathlib import Path
from tkinter import filedialog
import ctypes
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
import zipfile

# =========================================================================
# 1. Frozen Environment Handling & Windows Taskbar AppID
# =========================================================================
IS_FROZEN = getattr(sys, "frozen", False)
if IS_FROZEN and hasattr(os, "add_dll_directory"):
    _meipass = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    if _meipass.is_dir():
        os.add_dll_directory(str(_meipass))
    for _lib_dir in _meipass.glob("*.libs"):
        if _lib_dir.is_dir():
            os.add_dll_directory(str(_lib_dir))

# Prevent print() crashes when running in --windowed / --noconsole mode
if IS_FROZEN and sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if IS_FROZEN and sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def set_windows_app_id(app_id: str = "MCModTranslator.Desktop.1.0") -> None:
    """Register a custom AppUserModelID on Windows so the taskbar uses the app icon instead of python.exe."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:
            pass


def get_resource_path(relative_path: str) -> Path:
    """Resolve resource path for both dev mode and PyInstaller bundle."""
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base_dir / relative_path


if not IS_FROZEN:
    import importlib.util

    REQUIRED_PACKAGES = {
        "argostranslate": "argostranslate",
        "opencc": "opencc-python-reimplemented",
        "customtkinter": "customtkinter",
    }

    for _module, _pip_name in REQUIRED_PACKAGES.items():
        if importlib.util.find_spec(_module) is None:
            subprocess.check_call([sys.executable, "-m", "pip", "install", _pip_name])

import argostranslate.package
import argostranslate.translate
from opencc import OpenCC
import customtkinter as ctk


# =========================================================================
# 2. Constants, Localization Strings & Persistent Config
# =========================================================================
APP_DATA_DIR = Path.home() / ".mc_mod_translator"
CONFIG_FILE = APP_DATA_DIR / "config.json"
CACHE_FILE = APP_DATA_DIR / "translation_cache.json"
CACHE_SCHEMA_VERSION = "v3"

UI_LANGUAGES = {
    "en": "English",
    "zh_tw": "繁體中文",
    "zh_cn": "简体中文",
}

TARGET_LANGUAGES = {
    "zh_tw": {"label": "繁體中文 (zh_tw)", "en_name": "Traditional Chinese", "argos": "zh"},
    "zh_cn": {"label": "简体中文 (zh_cn)", "en_name": "Simplified Chinese", "argos": "zh"},
    "en_us": {"label": "English (en_us)", "en_name": "English", "argos": "en"},
    "ja_jp": {"label": "日本語 (ja_jp)", "en_name": "Japanese", "argos": "ja"},
    "ko_kr": {"label": "한국어 (ko_kr)", "en_name": "Korean", "argos": "ko"},
    "es_es": {"label": "Español (es_es)", "en_name": "Spanish", "argos": "es"},
    "fr_fr": {"label": "Français (fr_fr)", "en_name": "French", "argos": "fr"},
    "de_de": {"label": "Deutsch (de_de)", "en_name": "German", "argos": "de"},
    "ru_ru": {"label": "Русский (ru_ru)", "en_name": "Russian", "argos": "ru"},
    "pt_br": {"label": "Português (pt_br)", "en_name": "Portuguese", "argos": "pt"},
}

LOCAL_AI_MODELS = {
    "qwen3.5:2b (2B · Recommended · Balanced)": "qwen3.5:2b",
    "llama3.2:3b (3B · Meta · Stable Sentences)": "llama3.2:3b",
    "qwen2.5:3b (3B · Fast Text · Reliable JSON)": "qwen2.5:3b",
    "granite3.3:2b (2B · IBM · Low RAM)": "granite3.3:2b",
    "qwen3.5:0.8b (0.8B · Ultra-Light · Fastest)": "qwen3.5:0.8b",
    "gemma3:1b (1B · Google · Low Latency)": "gemma3:1b",
    "qwen3:1.7b (1.7B · CPU Friendly)": "qwen3:1.7b",
    "translategemma:4b (4B · Translation Specialist)": "translategemma:4b",
}

OPENCC_MODES = {
    "Taiwan Standard (s2twp)": "s2twp",
    "General Traditional (s2t)": "s2t",
    "Hong Kong Standard (s2hk)": "s2hk",
}

SOURCE_CANDIDATES = [
    "en_us.json", "zh_cn.json", "zh_tw.json", "ja_jp.json", "ko_kr.json",
    "ru_ru.json", "de_de.json", "fr_fr.json", "es_es.json", "pt_br.json",
]

UI_STRINGS = {
    "en": {
        "app_title": "Minecraft Mod Auto-Translator",
        "current_path": "Selected Path",
        "no_path": "No folder selected (Click 'Select Folder' below)",
        "select_folder": "Select Folder",
        "start_btn": "▶  Start",
        "running_btn": "Translating...",
        "cancel_btn": "⏹  Cancel",
        "cancelling_btn": "Cancelling...",
        "open_pack_btn": "Resource Packs",
        "settings_btn": "⚙  Settings",
        "status_title": "Status",
        "status_idle": "Idle — Please select your .minecraft folder",
        "status_valid": "Valid .minecraft directory",
        "status_invalid": "Error: Invalid folder, please select a .minecraft directory",
        "status_scanning": "Scanning mods folder and language files...",
        "status_done": "Completed — Resource pack is ready",
        "status_no_mods": "Check complete — No new mods require translation",
        "status_cancelling": "Cancelling translation (waiting for active batch)...",
        "status_cancelled": "Cancelled — Progress saved to disk cache",
        "status_error": "Error: {err}",
        "clear_log": "Clear Log",
        "metric_progress": "Overall Progress",
        "metric_current": "Current Mod",
        "metric_entries": "Translated Entries",
        "metric_time": "Elapsed / ETA",
        "none_pending": "Nothing to translate",
        "all_done": "All Completed",
        "aborted": "Aborted",
        "dialog_select_mc": "Select .minecraft Folder",
        "settings_title": "Preferences",
        "lbl_ui_lang": "Interface Language",
        "lbl_target_lang": "Target Translation Language",
        "lbl_engine": "Translation Engine",
        "engine_ai": "Local AI (Ollama · Auto-install if missing)",
        "engine_argos": "Argos Translate (Offline · No Ollama required)",
        "lbl_model": "Local AI Model (2B-3B Balanced / Ultra-Light)",
        "btn_check": "Check",
        "ollama_hint": "Click 'Check' to verify local Ollama & model status",
        "ollama_checking": "Checking local Ollama service...",
        "ollama_not_started": "● Ollama installed but stopped (auto-starts on run)",
        "ollama_not_installed": "● Ollama not installed (auto-installs on run)",
        "ollama_ready": "● Ollama running · {model} ready",
        "ollama_need_pull": "● Ollama running · {model} will auto-download on run",
        "ollama_disabled": "Using offline Argos Translate (Ollama not required)",
        "chk_builtin_zh": "Fast-convert built-in Chinese variants (zh_cn ↔ zh_tw)",
        "lbl_workers": "AI Parallel Pipelines (1-2 for low VRAM, 3-4 for high GPU)",
        "worker_1": "1 Worker (Lowest RAM usage)",
        "worker_2": "2 Workers (Pipelined · Recommended)",
        "worker_3": "3 Workers (Mid/High GPU)",
        "worker_4": "4 Workers (High VRAM)",
        "lbl_theme": "Appearance Theme",
        "lbl_opencc": "Traditional Chinese Variant (OpenCC)",
        "cache_info": "Cached entries: {count} (Saved on disk)",
        "btn_clear_cache": "Clear Cache",
        "btn_done": "Done",
        "badge_ai": "Local AI ({model}) → {target}",
        "badge_argos": "Argos Offline → {target}",
    },
    "zh_tw": {
        "app_title": "Minecraft 模組自動漢化工具",
        "current_path": "目前選擇路徑",
        "no_path": "尚未選擇資料夾（請點擊下方「選擇資料夾」）",
        "select_folder": "選擇資料夾",
        "start_btn": "▶  開始翻譯",
        "running_btn": "翻譯執行中...",
        "cancel_btn": "⏹  取消翻譯",
        "cancelling_btn": "正在取消...",
        "open_pack_btn": "開啟資源包目錄",
        "settings_btn": "⚙  設定",
        "status_title": "執行狀態",
        "status_idle": "待機中 — 請先選擇 .minecraft 資料夾",
        "status_valid": "檔案格式正確",
        "status_invalid": "錯誤：檔案格式不符，請選擇 .minecraft 資料夾",
        "status_scanning": "正在掃描 mods 資料夾與語系檔...",
        "status_done": "執行完成 — 漢化資源包已就緒",
        "status_no_mods": "檢查完成 — 無需翻譯新的模組",
        "status_cancelling": "正在取消翻譯（等待當前批次安全結束）...",
        "status_cancelled": "已取消 — 翻譯任務已中止（已保存快取進度）",
        "status_error": "執行異常：{err}",
        "clear_log": "清除紀錄",
        "metric_progress": "整體進度",
        "metric_current": "目前處理模組",
        "metric_entries": "已翻譯詞條",
        "metric_time": "耗時 / 預估剩餘",
        "none_pending": "無待處理項目",
        "all_done": "全部完成",
        "aborted": "已中止",
        "dialog_select_mc": "請選擇 .minecraft 資料夾",
        "settings_title": "偏好設定",
        "lbl_ui_lang": "介面語言 (Interface Language)",
        "lbl_target_lang": "目標翻譯語言 (Target Language)",
        "lbl_engine": "翻譯引擎",
        "engine_ai": "本地 AI 翻譯 (Ollama・未安裝時自動下載)",
        "engine_argos": "Argos Translate (免裝 Ollama 離線引擎)",
        "lbl_model": "本地 AI 模型（2B～3B 均衡型 / 超輕量高速型）",
        "btn_check": "檢測",
        "ollama_hint": "點擊右側「檢測」確認本機 Ollama 狀態",
        "ollama_checking": "正在檢測本地 Ollama 服務...",
        "ollama_not_started": "● Ollama 已安裝但未啟動（執行時自動喚醒）",
        "ollama_not_installed": "● 本機尚未安裝 Ollama（執行時自動下載安裝）",
        "ollama_ready": "● Ollama 運行中・{model} 已安裝就緒",
        "ollama_need_pull": "● Ollama 運行中・{model} 尚未下載（執行時自動拉取）",
        "ollama_disabled": "已切換至離線 Argos Translate，無需啟動 Ollama",
        "chk_builtin_zh": "優先使用模組內建簡繁直轉（zh_cn ↔ zh_tw + MC 詞庫）",
        "lbl_workers": "AI 並行管線數（入門配備建議 1～2，高顯存可調高）",
        "worker_1": "1 路（最低記憶體佔用）",
        "worker_2": "2 路（管線重疊加速・推薦）",
        "worker_3": "3 路（中高階顯卡加速）",
        "worker_4": "4 路（高顯存極速並行）",
        "lbl_theme": "介面外觀主題",
        "lbl_opencc": "繁體中文轉換規範 (OpenCC)",
        "cache_info": "已快取詞條：{count} 筆（永久保存於本機）",
        "btn_clear_cache": "清空快取",
        "btn_done": "完成",
        "badge_ai": "本地 AI ({model}) → {target}",
        "badge_argos": "Argos 離線 → {target}",
    },
    "zh_cn": {
        "app_title": "Minecraft 模组自动本地化工具",
        "current_path": "当前选择路径",
        "no_path": "尚未选择文件夹（请点击下方「选择文件夹」）",
        "select_folder": "选择文件夹",
        "start_btn": "▶  开始翻译",
        "running_btn": "翻译执行中...",
        "cancel_btn": "⏹  取消翻译",
        "cancelling_btn": "正在取消...",
        "open_pack_btn": "打开资源包目录",
        "settings_btn": "⚙  设置",
        "status_title": "执行状态",
        "status_idle": "待机中 — 请先选择 .minecraft 文件夹",
        "status_valid": "文件夹格式正确",
        "status_invalid": "错误：路径不符，请选择 .minecraft 文件夹",
        "status_scanning": "正在扫描 mods 文件夹与语言文件...",
        "status_done": "执行完成 — 翻译资源包已就绪",
        "status_no_mods": "检查完成 — 无需翻译新的模组",
        "status_cancelling": "正在取消翻译（等待当前批次安全结束）...",
        "status_cancelled": "已取消 — 翻译任务已中止（已保存缓存进度）",
        "status_error": "执行异常：{err}",
        "clear_log": "清除记录",
        "metric_progress": "整体进度",
        "metric_current": "当前处理模组",
        "metric_entries": "已翻译词条",
        "metric_time": "耗时 / 预计剩余",
        "none_pending": "无待处理项目",
        "all_done": "全部完成",
        "aborted": "已中止",
        "dialog_select_mc": "请选择 .minecraft 文件夹",
        "settings_title": "偏好设置",
        "lbl_ui_lang": "界面语言 (Interface Language)",
        "lbl_target_lang": "目标翻译语言 (Target Language)",
        "lbl_engine": "翻译引擎",
        "engine_ai": "本地 AI 翻译 (Ollama・未安装时自动下载)",
        "engine_argos": "Argos Translate (免装 Ollama 离线引擎)",
        "lbl_model": "本地 AI 模型（2B～3B 均衡型 / 超轻量高速型）",
        "btn_check": "检测",
        "ollama_hint": "点击右侧「检测」确认本机 Ollama 状态",
        "ollama_checking": "正在检测本地 Ollama 服务...",
        "ollama_not_started": "● Ollama 已安装但未启动（运行时自动唤醒）",
        "ollama_not_installed": "● 本机尚未安装 Ollama（运行时自动下载安装）",
        "ollama_ready": "● Ollama 运行中・{model} 已安装就绪",
        "ollama_need_pull": "● Ollama 运行中・{model} 尚未下载（运行时自动拉取）",
        "ollama_disabled": "已切换至离线 Argos Translate，无需启动 Ollama",
        "chk_builtin_zh": "优先使用模组内置简繁直转（zh_tw ↔ zh_cn + MC 词库）",
        "lbl_workers": "AI 并行管线数（入门配置建议 1～2，高显存可调高）",
        "worker_1": "1 路（最低内存占用）",
        "worker_2": "2 路（管线重叠加速・推荐）",
        "worker_3": "3 路（中高阶显卡加速）",
        "worker_4": "4 路（高显存极速并行）",
        "lbl_theme": "界面外观主题",
        "lbl_opencc": "繁体中文转换规范 (OpenCC)",
        "cache_info": "已缓存词条：{count} 条（永久保存于本机）",
        "btn_clear_cache": "清空缓存",
        "btn_done": "完成",
        "badge_ai": "本地 AI ({model}) → {target}",
        "badge_argos": "Argos 离线 → {target}",
    },
}

KEY_CATEGORY_HINTS = {
    "block.": "Block",
    "item.": "Item",
    "entity.": "Entity",
    "enchantment.": "Enchantment",
    "effect.": "Status Effect",
    "potion.": "Potion",
    "biome.": "Biome",
    "advancement.": "Advancement",
    "advancements.": "Advancement",
    "tooltip.": "Tooltip",
    "lore.": "Lore",
    "gui.": "GUI Button",
    "container.": "Container UI",
    "key.": "Keybind",
    "subtitles.": "Subtitle",
    "death.": "Death Message",
    "fluid.": "Fluid",
    "gas.": "Gas",
    "jei.": "Recipe Info",
    "patchouli.": "Guidebook",
    "config.": "Config Option",
}

MC_CN_TO_TW_TERMS = sorted(
    [
        ("下界合金", "獄髓"), ("远古残骸", "遠古遺骸"), ("红石比较器", "紅石比較器"),
        ("红石中继器", "紅石中繼器"), ("阳光探测器", "日光感測器"), ("远古守卫者", "遠古深海守衛"),
        ("深海守卫者", "深海守衛"), ("恶魂", "地獄幽靈"), ("烈焰人", "烈焰使者"),
        ("猪灵", "豬布林"), ("疣猪兽", "豬布獸"), ("炽足兽", "熾足獸"),
        ("凋灵", "凋靈"), ("监守者", "伏守者"), ("悦灵", "悅靈"),
        ("美西螈", "六角恐龍"), ("发光鱿鱼", "螢光魷魚"), ("掠夺者", "掠奪者"),
        ("劫掠兽", "劫毀獸"), ("卫道士", "衛道士"), ("唤魔者", "喚魔者"),
        ("恼鬼", "惱鬼"), ("幻翼", "夜魅"), ("溺尸", "沉屍"),
        ("尸壳", "屍殼"), ("蠹虫", "蠹魚"), ("末影螨", "終界蟎"),
        ("岩浆怪", "岩漿立方怪"), ("潜影盒", "界伏盒"), ("潜影贝", "界伏蚌"),
        ("潜影", "界伏"), ("末影", "終界"), ("末地", "終界"),
        ("下界", "地獄"), ("刷怪笼", "生怪磚"), ("刷怪蛋", "生怪蛋"),
        ("生物群系", "生態域"), ("酿造台", "釀造台"), ("工作台", "工作臺"),
        ("切石机", "切石機"), ("制图台", "製圖台"), ("锻造台", "鍛造台"),
        ("织布机", "織布機"), ("烟熏炉", "煙燻爐"), ("高炉", "高爐"),
        ("信标", "烽火台"), ("发射器", "發射器"), ("投掷器", "投擲器"),
        ("侦测器", "偵測器"), ("活板门", "地板門"), ("压力板", "壓力板"),
        ("拉杆", "控制桿"), ("绊线钩", "絆線鉤"), ("台阶", "半磚"),
        ("楼梯", "階梯"), ("栅栏", "柵欄"), ("箱子", "儲物箱"),
    ],
    key=lambda pair: len(pair[0]),
    reverse=True,
)

MC_TW_TO_CN_TERMS = sorted(
    [(tw, cn) for cn, tw in MC_CN_TO_TW_TERMS if tw != cn],
    key=lambda pair: len(pair[0]),
    reverse=True,
)

_PLACEHOLDER_TOKEN_RE = re.compile(r"§[0-9a-fk-orA-FK-OR]|%(?:\d+\$)?[0-9.]*[sdif]|\\n")
_TRANSLATABLE_CHAR_RE = re.compile(
    r"[A-Za-z\u00C0-\u024F\u0400-\u04FF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]"
)


def is_translatable_text(text: str) -> bool:
    if not text or not text.strip():
        return False
    stripped = _PLACEHOLDER_TOKEN_RE.sub("", text)
    return bool(_TRANSLATABLE_CHAR_RE.search(stripped))


def infer_key_context(lang_key: str) -> str:
    lower_key = lang_key.lower()
    for prefix, label in KEY_CATEGORY_HINTS.items():
        if lower_key.startswith(prefix) or f".{prefix}" in lower_key:
            return label
    if lower_key.endswith(".name"):
        return "Name"
    if lower_key.endswith((".desc", ".description", ".tooltip", ".info")):
        return "Description"
    return "General"


def validate_placeholders(source: str, translated: str) -> bool:
    src_tokens = Counter(_PLACEHOLDER_TOKEN_RE.findall(source))
    if not src_tokens:
        return True
    dst_tokens = Counter(_PLACEHOLDER_TOKEN_RE.findall(translated))
    return src_tokens == dst_tokens


class TranslationCancelled(Exception):
    """Raised when user cancels an active translation task."""


@dataclass
class AppConfig:
    ui_lang: str = "en"
    target_lang: str = "zh_tw"
    engine: str = "ai"
    model_name: str = "qwen3.5:2b"
    opencc_mode: str = "s2twp"
    use_builtin_zh_cn: bool = True
    theme: str = "Dark"
    ai_workers: int = 2
    ollama_url: str = "http://localhost:11434"
    last_mc_dir: str = ""

    @classmethod
    def load(cls) -> "AppConfig":
        if CONFIG_FILE.exists():
            try:
                raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                valid_keys = cls.__dataclass_fields__.keys()
                cfg = cls(**{k: v for k, v in raw.items() if k in valid_keys})
                if cfg.ui_lang not in UI_STRINGS:
                    cfg.ui_lang = "en"
                if cfg.target_lang not in TARGET_LANGUAGES:
                    cfg.target_lang = "zh_tw"
                return cfg
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def tr(self, key: str, **kwargs) -> str:
        lang_map = UI_STRINGS.get(self.ui_lang, UI_STRINGS["en"])
        template = lang_map.get(key, UI_STRINGS["en"].get(key, key))
        return template.format(**kwargs) if kwargs else template

    @property
    def engine_display_name(self) -> str:
        if self.engine == "ai":
            return self.tr("badge_ai", model=self.model_name, target=self.target_lang)
        return self.tr("badge_argos", target=self.target_lang)

    @property
    def optimal_chunk_size(self) -> int:
        lower = self.model_name.lower()
        if any(tag in lower for tag in ("0.6b", "0.8b", ":1b")):
            return 6
        if any(tag in lower for tag in ("1.7b", ":2b", ":3b")):
            return 8
        return 10


# =========================================================================
# 3. Thread-Safe Persistent Cache
# =========================================================================
class PersistentCache:
    def __init__(self, cache_path: Path):
        self._path = cache_path
        self._lock = threading.Lock()
        self._data: dict[str, str] = {}
        self._dirty = False
        self._load()

    def _load(self) -> None:
        if self._path.exists():
            try:
                self._data = json.loads(self._path.read_text(encoding="utf-8"))
            except Exception:
                self._data = {}

    @staticmethod
    def _make_key(
        engine_key: str, target_lang: str, variant_key: str, from_code: str, ctx: str, text: str
    ) -> str:
        return f"{CACHE_SCHEMA_VERSION}|{engine_key}|{target_lang}|{variant_key}|{from_code}|{ctx}|{text}"

    def get(
        self, engine_key: str, target_lang: str, variant_key: str, from_code: str, ctx: str, text: str
    ) -> str | None:
        key = self._make_key(engine_key, target_lang, variant_key, from_code, ctx, text)
        with self._lock:
            return self._data.get(key)

    def set(
        self, engine_key: str, target_lang: str, variant_key: str, from_code: str, ctx: str, text: str, value: str
    ) -> None:
        key = self._make_key(engine_key, target_lang, variant_key, from_code, ctx, text)
        with self._lock:
            self._data[key] = value
            self._dirty = True

    def flush(self) -> None:
        with self._lock:
            if not self._dirty:
                return
            snapshot = dict(self._data)
            self._dirty = False
        APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._dirty = False
        if self._path.exists():
            try:
                self._path.unlink()
            except OSError:
                pass

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


# =========================================================================
# 4. Ollama Service & HTTP Keep-Alive Client
# =========================================================================
class OllamaService:
    def __init__(self, base_url: str, cancel_event: threading.Event):
        self.base_url = base_url.rstrip("/")
        self.cancel_event = cancel_event
        parsed = urllib.parse.urlparse(self.base_url)
        self._host = parsed.hostname or "localhost"
        self._port = parsed.port or 11434
        self._thread_local = threading.local()

    def _check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise TranslationCancelled("Translation cancelled by user")

    def _get_conn(self) -> http.client.HTTPConnection:
        conn = getattr(self._thread_local, "conn", None)
        if conn is None:
            conn = http.client.HTTPConnection(self._host, self._port, timeout=180)
            self._thread_local.conn = conn
        return conn

    def _reset_conn(self) -> None:
        conn = getattr(self._thread_local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self._thread_local.conn = None

    def post_json(self, endpoint: str, payload: dict) -> dict:
        self._check_cancelled()
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "Connection": "keep-alive"}

        for attempt in range(2):
            try:
                conn = self._get_conn()
                conn.request("POST", endpoint, body=body, headers=headers)
                resp = conn.getresponse()
                raw = resp.read().decode("utf-8")
                if resp.status >= 400:
                    raise RuntimeError(f"Ollama HTTP {resp.status}: {raw}")
                return json.loads(raw)
            except (http.client.HTTPException, OSError):
                self._reset_conn()
                if attempt == 1:
                    raise

    def check_status(self, model_name: str | None = None) -> tuple[bool, bool, list[str]]:
        try:
            req = urllib.request.Request(f"{self.base_url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=3) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "") for m in payload.get("models", [])]
            if not model_name:
                return True, False, models
            base_tag = model_name if ":" in model_name else f"{model_name}:latest"
            has_model = any(
                m == model_name or m == base_tag or m.startswith(f"{model_name}:")
                for m in models
            )
            return True, has_model, models
        except Exception:
            return False, False, []

    @staticmethod
    def find_executable() -> str | None:
        cmd = shutil.which("ollama")
        if cmd:
            return cmd
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        return str(candidate) if candidate.exists() else None

    def start_service(self) -> bool:
        exe = self.find_executable()
        if not exe:
            return False

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            [exe, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        for _ in range(30):
            self._check_cancelled()
            time.sleep(0.5)
            running, _, _ = self.check_status()
            if running:
                return True
        return False

    def download_and_install(self) -> None:
        url = "https://ollama.com/download/OllamaSetup.exe"
        setup_path = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
        last_report = [0.0]

        def _reporthook(block_num: int, block_size: int, total_size: int) -> None:
            self._check_cancelled()
            now = time.time()
            downloaded = block_num * block_size
            if total_size > 0 and (now - last_report[0] >= 1.5 or downloaded >= total_size):
                last_report[0] = now
                pct = min(int(downloaded * 100 / total_size), 100)
                print(
                    f"[Local AI] Downloading Ollama installer: {pct}% "
                    f"({min(downloaded, total_size) // (1024 * 1024)}/{total_size // (1024 * 1024)} MB)"
                )

        try:
            print("[Local AI] Connecting to Ollama server to download installer...")
            urllib.request.urlretrieve(url, setup_path, reporthook=_reporthook)
            self._check_cancelled()
            print("[Local AI] Download complete, installing Ollama silently (30-60s)...")
            subprocess.run([str(setup_path), "/VERYSILENT", "/NORESTART"], check=True)
        finally:
            try:
                setup_path.unlink(missing_ok=True)
            except OSError:
                pass

        self._check_cancelled()
        print("[Local AI] Installation complete, starting service...")
        if not self.start_service():
            raise RuntimeError("Ollama installed, but service startup timed out. Please launch Ollama manually.")

    def ensure_ready(self, model_name: str) -> None:
        self._check_cancelled()
        is_running, has_model, _ = self.check_status(model_name)

        if not is_running:
            if self.find_executable():
                print("[Local AI] Waking up local Ollama service...")
                if not self.start_service():
                    raise RuntimeError("Failed to start local Ollama service.")
            else:
                self.download_and_install()
            _, has_model, _ = self.check_status(model_name)

        if has_model:
            return

        print(f"[Local AI] Pulling model {model_name} (click Cancel anytime to abort)...")
        req = urllib.request.Request(
            f"{self.base_url}/api/pull",
            data=json.dumps({"name": model_name, "stream": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        last_log = 0.0
        with urllib.request.urlopen(req, timeout=900) as resp:
            for raw_line in resp:
                self._check_cancelled()
                line = raw_line.decode("utf-8").strip()
                if not line:
                    continue
                event = json.loads(line)
                if "error" in event:
                    raise RuntimeError(f"Model download failed: {event['error']}")
                total_b = event.get("total", 0)
                done_b = event.get("completed", 0)
                now = time.time()
                if total_b > 0 and now - last_log >= 2.0:
                    last_log = now
                    pct = int(done_b * 100 / total_b)
                    print(
                        f"[Local AI] Downloading {model_name}: {pct}% "
                        f"({done_b // (1024 * 1024)}/{total_b // (1024 * 1024)} MB)"
                    )
                if event.get("status") == "success":
                    print(f"[Local AI] Model {model_name} ready!")
                    return

    def warmup_async(self, model_name: str) -> None:
        def _worker():
            running, has_m, _ = self.check_status(model_name)
            if running and has_m:
                try:
                    self.post_json("/api/chat", {
                        "model": model_name,
                        "messages": [],
                        "keep_alive": "15m",
                    })
                except Exception:
                    pass

        threading.Thread(target=_worker, daemon=True).start()


# =========================================================================
# 5. Mod Scanner & Resource Pack Writer
# =========================================================================
class ModScanner:
    @staticmethod
    def scan_mods(
        mods_dir: Path,
        cancel_event: threading.Event,
        target_lang: str = "zh_tw",
        use_builtin_zh_cn: bool = True,
    ) -> tuple[int, list[tuple[Path, str, str, str]]]:
        jar_files = sorted(
            p for p in mods_dir.iterdir()
            if p.is_file() and p.suffix.lower() == ".jar"
        )
        targets: list[tuple[Path, str, str, str]] = []
        target_filename = f"{target_lang}.json"

        for jar_path in jar_files:
            if cancel_event.is_set():
                raise TranslationCancelled("Translation cancelled by user")
            try:
                with zipfile.ZipFile(jar_path, "r") as jar:
                    lang_groups: dict[str, list[str]] = {}
                    for name in jar.namelist():
                        if name.endswith("/") or not name.startswith("assets/"):
                            continue
                        parts = name.split("/")
                        if len(parts) == 4 and parts[2] == "lang" and name.endswith(".json"):
                            lang_groups.setdefault(parts[1], []).append(name)

                    for modid, files in lang_groups.items():
                        basenames = {os.path.basename(f): f for f in files}
                        if target_filename in basenames:
                            continue

                        if use_builtin_zh_cn:
                            if target_lang == "zh_tw" and "zh_cn.json" in basenames:
                                targets.append((jar_path, modid, basenames["zh_cn.json"], "zh_cn_builtin"))
                                continue
                            if target_lang == "zh_cn" and "zh_tw.json" in basenames:
                                targets.append((jar_path, modid, basenames["zh_tw.json"], "zh_tw_builtin"))
                                continue

                        target_arc = None
                        for candidate in SOURCE_CANDIDATES:
                            if candidate != target_filename and candidate in basenames:
                                target_arc = basenames[candidate]
                                break

                        if target_arc:
                            from_code = os.path.basename(target_arc)[:2]
                            targets.append((jar_path, modid, target_arc, from_code))
            except zipfile.BadZipFile:
                print(f"[Skip] Corrupted JAR file: {jar_path.name}")

        return len(jar_files), targets

    @staticmethod
    def init_resource_pack(resourcepacks_dir: Path) -> Path:
        pack_root = resourcepacks_dir / "autotranslate_pack"
        (pack_root / "assets").mkdir(parents=True, exist_ok=True)
        mcmeta = {
            "pack": {
                "pack_format": 15,
                "supported_formats": [4, 64],
                "min_format": [4, 0],
                "max_format": 100,
                "description": "Auto-Translated Mod Localization Pack",
            }
        }
        (pack_root / "pack.mcmeta").write_text(
            json.dumps(mcmeta, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return pack_root

    @staticmethod
    def write_mod_lang(
        pack_root: Path, modid: str, target_lang: str, translated_data: dict[str, str]
    ) -> None:
        lang_dir = pack_root / "assets" / modid / "lang"
        lang_dir.mkdir(parents=True, exist_ok=True)
        (lang_dir / f"{target_lang}.json").write_text(
            json.dumps(translated_data, ensure_ascii=False, indent=4),
            encoding="utf-8",
        )


# =========================================================================
# 6. Multi-Language Parallel Translation Engine
# =========================================================================
class TranslationEngine:
    _ZH_TW_BATCH_PROMPT = (
        "你是專業的 Minecraft 模組繁體中文（台灣）翻譯員。\n"
        "輸入為 JSON 物件，每筆包含 `ctx`（遊戲詞條類型）與 `src`（原文）。\n"
        "請輸出對應相同鍵名的 JSON 物件，值為翻譯後的繁體中文純字串。\n"
        "【官方標準術語】Nether=地獄, Netherite=獄髓, End/Ender=終界, Creeper=苦力怕, "
        "Redstone=紅石, Spawner=生怪磚, Biome=生態域, Advancement=進度, Enchantment=附魔, "
        "Ingot=錠, Slab=半磚, Trapdoor=地板門。\n"
        "【嚴格規則】1. 依據 `ctx` 決定詞義（方塊 Chest=儲物箱，護甲=胸甲；金屬 Lead=鉛）。\n"
        "2. 完整保留所有色碼與佔位符（如 §a、§r、%s、%1$s、%d、\\n）。\n"
        "3. 僅輸出合法 JSON 物件，鍵名與輸入完全一致。\n"
        '範例輸入：{"0": {"ctx": "Block", "src": "§6Netherite Chest"}, "1": {"ctx": "Tooltip", "src": "Stores %s items"}}\n'
        '範例輸出：{"0": "§6獄髓儲物箱", "1": "可儲存 %s 個物品"}'
    )

    _ZH_CN_BATCH_PROMPT = (
        "你是专业的 Minecraft 模组简体中文翻译员。\n"
        "输入为 JSON 对象，每条包含 `ctx`（游戏词条类型）与 `src`（原文）。\n"
        "请输出对应相同键名的 JSON 对象，值为翻译后的简体中文纯字符串。\n"
        "【官方标准术语】Nether=下界, Netherite=下界合金, End/Ender=末影, Creeper=苦力怕, "
        "Redstone=红石, Spawner=刷怪笼, Biome=生物群系, Advancement=进度, Enchantment=附魔, "
        "Ingot=锭, Slab=台阶, Trapdoor=活板门。\n"
        "【严格规则】1. 依据 `ctx` 决定词义（方块 Chest=箱子，护甲=胸甲；金属 Lead=铅）。\n"
        "2. 完整保留所有色码与占位符（如 §a、§r、%s、%1$s、%d、\\n）。\n"
        "3. 仅输出合法 JSON 对象，键名与输入完全一致。"
    )

    def __init__(
        self,
        config: AppConfig,
        cache: PersistentCache,
        ollama: OllamaService,
        cancel_event: threading.Event,
    ):
        self.config = config
        self.cache = cache
        self.ollama = ollama
        self.cancel_event = cancel_event
        self._cc_tc = OpenCC(config.opencc_mode)
        self._cc_sc = OpenCC("t2s")
        self._cc_lock = threading.Lock()
        self._argos_packages_cache = None
        self._argos_lock = threading.Lock()

    def set_opencc_mode(self, mode: str) -> None:
        with self._cc_lock:
            self.config.opencc_mode = mode
            self._cc_tc = OpenCC(mode)

    def _postprocess_target(self, text: str, target_lang: str) -> str:
        if target_lang == "zh_tw":
            with self._cc_lock:
                return self._cc_tc.convert(text)
        if target_lang == "zh_cn":
            with self._cc_lock:
                return self._cc_sc.convert(text)
        return text

    def _variant_key(self, target_lang: str) -> str:
        return self.config.opencc_mode if target_lang == "zh_tw" else "default"

    def _get_batch_prompt(self, target_lang: str) -> str:
        if target_lang == "zh_tw":
            return self._ZH_TW_BATCH_PROMPT
        if target_lang == "zh_cn":
            return self._ZH_CN_BATCH_PROMPT
        lang_name = TARGET_LANGUAGES[target_lang]["en_name"]
        return (
            f"You are a professional Minecraft mod localizer translating into {lang_name} ({target_lang}).\n"
            "Input is a JSON object where each item has `ctx` (game element category) and `src` (source text).\n"
            f"Output a valid JSON object with the exact same keys and {lang_name} translated string values.\n"
            "Rules:\n"
            "1. Use `ctx` to disambiguate game terms (e.g., Block 'Chest' vs Armor 'Chest', Metal 'Lead' vs Leash).\n"
            "2. Preserve all formatting codes and placeholders verbatim (e.g., §a, §r, %s, %1$s, %d, \\n).\n"
            "3. Output ONLY a valid JSON object with identical keys.\n"
            'Example Input: {"0": {"ctx": "Block", "src": "§6Iron Chest"}, "1": {"ctx": "Tooltip", "src": "Stores %s items"}}\n'
            f'Example Output: {{"0": "<{lang_name} for §6Iron Chest>", "1": "<{lang_name} for Stores %s items>"}}'
        )

    def _get_single_prompt(self, target_lang: str) -> str:
        lang_name = TARGET_LANGUAGES[target_lang]["en_name"]
        return (
            f"You are a professional Minecraft mod localizer translating into {lang_name}. "
            "Translate accurately according to the game category (`ctx`), preserve all § color codes and "
            "%s/%1$s/%d/\\n placeholders verbatim, and output ONLY the translated text."
        )

    def convert_builtin_chinese(self, text: str, direction: str) -> str:
        if not text or not text.strip():
            return text
        target_lang = "zh_tw" if direction == "zh_cn_builtin" else "zh_cn"
        vkey = self._variant_key(target_lang)
        cached = self.cache.get("builtin_zh", target_lang, vkey, direction, "General", text)
        if cached is not None:
            return cached

        converted = text
        if direction == "zh_cn_builtin" and self.config.opencc_mode == "s2twp":
            for cn_term, tw_term in MC_CN_TO_TW_TERMS:
                if cn_term in converted:
                    converted = converted.replace(cn_term, tw_term)
        elif direction == "zh_tw_builtin":
            for tw_term, cn_term in MC_TW_TO_CN_TERMS:
                if tw_term in converted:
                    converted = converted.replace(tw_term, cn_term)

        converted = self._postprocess_target(converted, target_lang)
        self.cache.set("builtin_zh", target_lang, vkey, direction, "General", text, converted)
        return converted

    def _check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise TranslationCancelled("Translation cancelled by user")

    # --- Argos Package Management ---
    def ensure_argos_model(self, from_code: str, to_code: str) -> bool:
        if from_code == to_code:
            return True
        self._check_cancelled()
        with self._argos_lock:
            installed = {
                (pkg.from_code, pkg.to_code)
                for pkg in argostranslate.package.get_installed_packages()
            }
            if (from_code, to_code) in installed:
                return True

            if self._argos_packages_cache is None:
                argostranslate.package.update_package_index()
                self._argos_packages_cache = argostranslate.package.get_available_packages()

            for pkg in self._argos_packages_cache:
                self._check_cancelled()
                if pkg.from_code == from_code and pkg.to_code == to_code:
                    download_path = pkg.download()
                    argostranslate.package.install_from_path(download_path)
                    print(f"Installed Argos translation package: {from_code} -> {to_code}")
                    return True
            return False

    def prepare_argos_pair(self, from_code: str, target_lang: str) -> bool:
        argos_target = TARGET_LANGUAGES[target_lang]["argos"]
        if from_code == argos_target:
            return True
        if from_code == "en" or argos_target == "en":
            return self.ensure_argos_model(from_code, argos_target)
        return self.ensure_argos_model(from_code, "en") and self.ensure_argos_model("en", argos_target)

    def _run_argos_raw(self, text: str, from_code: str, argos_target: str) -> str:
        if from_code == argos_target:
            return text
        if from_code == "en" or argos_target == "en":
            return argostranslate.translate.translate(text, from_code, argos_target)
        mid = argostranslate.translate.translate(text, from_code, "en")
        return argostranslate.translate.translate(mid, "en", argos_target)

    # --- Ollama Chat Request ---
    def _call_ollama(self, sys_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        self._check_cancelled()
        model = self.config.model_name
        lower_name = model.lower()

        if "translategemma" in lower_name:
            messages = [{"role": "user", "content": f"{sys_prompt}\n\n{user_prompt}"}]
        else:
            user_text = f"{user_prompt}\n/no_think" if "qwen3" in lower_name else user_prompt
            messages = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_text},
            ]

        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "keep_alive": "15m",
            "options": {
                "temperature": 0.1,
                "num_ctx": 2048,
                "num_predict": 1024,
            },
        }
        if "qwen3" in lower_name:
            payload["think"] = False
        if json_mode:
            payload["format"] = "json"

        data = self.ollama.post_json("/api/chat", payload)
        self._check_cancelled()
        content = data.get("message", {}).get("content", "")
        return re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()

    # --- Single Entry Translation ---
    def _translate_single_ai(self, text: str, ctx: str, from_code: str, target_lang: str) -> str:
        engine_key = f"ai:{self.config.model_name}"
        vkey = self._variant_key(target_lang)
        cached = self.cache.get(engine_key, target_lang, vkey, from_code, ctx, text)
        if cached is not None:
            return cached

        tokens = _PLACEHOLDER_TOKEN_RE.findall(text)
        token_hint = f" (Must preserve tokens: {', '.join(tokens)})" if tokens else ""
        prompt = f"Category: {ctx}{token_hint}\nSource: {text}"
        sys_prompt = self._get_single_prompt(target_lang)

        res = self._call_ollama(sys_prompt, prompt, json_mode=False)
        res = self._postprocess_target(res, target_lang) if res else text

        if not validate_placeholders(text, res):
            retry_prompt = (
                f"Warning: Placeholders {tokens} were altered or missing. "
                f"Re-translate and preserve {tokens} verbatim.\nCategory: {ctx}\nSource: {text}"
            )
            retry_res = self._call_ollama(sys_prompt, retry_prompt, json_mode=False)
            retry_res = self._postprocess_target(retry_res, target_lang) if retry_res else text
            if validate_placeholders(text, retry_res):
                res = retry_res

        self.cache.set(engine_key, target_lang, vkey, from_code, ctx, text, res)
        return res

    def _translate_single_argos(self, text: str, ctx: str, from_code: str, target_lang: str) -> str:
        vkey = self._variant_key(target_lang)
        cached = self.cache.get("argos", target_lang, vkey, from_code, ctx, text)
        if cached is not None:
            return cached

        argos_target = TARGET_LANGUAGES[target_lang]["argos"]
        res = self._run_argos_raw(text, from_code, argos_target)
        res = self._postprocess_target(res, target_lang)
        self.cache.set("argos", target_lang, vkey, from_code, ctx, text, res)
        return res

    # --- Batch Workers ---
    def _process_ai_chunk(self, chunk: list[tuple[str, str]], from_code: str, target_lang: str) -> int:
        self._check_cancelled()
        engine_key = f"ai:{self.config.model_name}"
        vkey = self._variant_key(target_lang)
        indexed_input = {
            str(idx): {"ctx": ctx, "src": text}
            for idx, (ctx, text) in enumerate(chunk)
        }

        try:
            raw_json = self._call_ollama(
                self._get_batch_prompt(target_lang),
                json.dumps(indexed_input, ensure_ascii=False),
                json_mode=True,
            )
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_json, flags=re.IGNORECASE)
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict) and all(
                str(idx) in parsed and isinstance(parsed[str(idx)], str)
                for idx in range(len(chunk))
            ):
                for idx, (ctx, orig) in enumerate(chunk):
                    trans_val = self._postprocess_target(parsed[str(idx)], target_lang)
                    if validate_placeholders(orig, trans_val):
                        self.cache.set(engine_key, target_lang, vkey, from_code, ctx, orig, trans_val)
                    else:
                        self._translate_single_ai(orig, ctx, from_code, target_lang)
                return len(chunk)
            raise ValueError("JSON keys misaligned")
        except TranslationCancelled:
            raise
        except Exception:
            for ctx, item in chunk:
                self._translate_single_ai(item, ctx, from_code, target_lang)
            return len(chunk)

    def _process_argos_chunk(self, chunk: list[tuple[str, str]], from_code: str, target_lang: str) -> int:
        self._check_cancelled()
        vkey = self._variant_key(target_lang)
        if any("\n" in text for _, text in chunk):
            for ctx, item in chunk:
                self._translate_single_argos(item, ctx, from_code, target_lang)
            return len(chunk)

        argos_target = TARGET_LANGUAGES[target_lang]["argos"]
        joined = "\n".join(text for _, text in chunk)
        block = self._run_argos_raw(joined, from_code, argos_target)
        lines = self._postprocess_target(block, target_lang).split("\n")

        if len(lines) == len(chunk):
            for (ctx, orig), trans in zip(chunk, lines):
                self.cache.set("argos", target_lang, vkey, from_code, ctx, orig, trans)
        else:
            for ctx, item in chunk:
                self._translate_single_argos(item, ctx, from_code, target_lang)
        return len(chunk)

    # --- Parallel Entry Point ---
    def translate_entries(
        self,
        entries: list[tuple[str, str]],
        from_code: str,
        target_lang: str,
        on_chunk_done=None,
    ) -> dict[str, str]:
        if from_code in ("zh_cn_builtin", "zh_tw_builtin"):
            result: dict[str, str] = {}
            total = len(entries)
            for idx, (k, v) in enumerate(entries, start=1):
                self._check_cancelled()
                result[k] = self.convert_builtin_chinese(v, from_code)
                if on_chunk_done and (idx % 200 == 0 or idx == total):
                    on_chunk_done(idx, total)
            return result

        is_ai = self.config.engine == "ai"
        engine_key = f"ai:{self.config.model_name}" if is_ai else "argos"
        vkey = self._variant_key(target_lang)

        unique_pending: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        entry_contexts: list[tuple[str, str, str]] = []

        for k, v in entries:
            ctx = infer_key_context(k)
            entry_contexts.append((k, ctx, v))
            if not is_translatable_text(v):
                continue
            pair = (ctx, v)
            if pair in seen:
                continue
            seen.add(pair)
            if self.cache.get(engine_key, target_lang, vkey, from_code, ctx, v) is None:
                unique_pending.append(pair)

        total_unique = len(unique_pending)
        if total_unique > 0:
            chunk_size = self.config.optimal_chunk_size if is_ai else 45
            workers = max(1, self.config.ai_workers) if is_ai else 3
            worker_fn = self._process_ai_chunk if is_ai else self._process_argos_chunk
            chunks = [unique_pending[i:i + chunk_size] for i in range(0, total_unique, chunk_size)]

            processed = 0
            executor = ThreadPoolExecutor(max_workers=workers)
            futures = [executor.submit(worker_fn, ch, from_code, target_lang) for ch in chunks]
            try:
                for fut in as_completed(futures):
                    self._check_cancelled()
                    processed += fut.result()
                    if on_chunk_done:
                        on_chunk_done(processed, total_unique)
            except BaseException:
                for f in futures:
                    f.cancel()
                executor.shutdown(wait=False, cancel_futures=True)
                raise
            else:
                executor.shutdown(wait=True)

        return {
            k: (self.cache.get(engine_key, target_lang, vkey, from_code, ctx, v) or v)
            if is_translatable_text(v) else v
            for k, ctx, v in entry_contexts
        }


# =========================================================================
# 7. Modern Desktop GUI (Custom Taskbar & Toplevel Window Icons)
# =========================================================================
class ModTranslatorApp(ctk.CTk):
    BG_MAIN = ("#F4F6F9", "#0F1115")
    BG_CARD = ("#FFFFFF", "#171A21")
    BG_SUBTLE = ("#F8FAFC", "#12151B")
    BORDER_COLOR = ("#E2E8F0", "#262B36")
    TEXT_PRIMARY = ("#0F172A", "#F1F5F9")
    TEXT_MUTED = ("#64748B", "#8B949E")
    BTN_SEC_BG = ("#FFFFFF", "#1F242D")
    BTN_SEC_HOVER = ("#F1F5F9", "#2A303C")
    ACCENT_GREEN = "#10B981"
    ACCENT_GREEN_HOVER = "#059669"
    ACCENT_RED = "#EF4444"
    ACCENT_RED_HOVER = "#DC2626"
    

    def __init__(self):
        super().__init__()
        self.config_data = AppConfig.load()
        self.cache = PersistentCache(CACHE_FILE)
        self.cancel_event = threading.Event()
        self.ollama = OllamaService(self.config_data.ollama_url, self.cancel_event)
        self.engine = TranslationEngine(self.config_data, self.cache, self.ollama, self.cancel_event)

        self.mc_dir: Path | None = None
        self.mods_dir: Path | None = None
        self.resourcepacks_dir: Path | None = None
        self.path_state = "idle"
        self.is_running = False
        self.timer_state = {"running": False, "start_time": 0.0, "completed": 0, "total": 0}
        self._icon_photo: tk.PhotoImage | None = None

        ctk.set_appearance_mode(self.config_data.theme)
        ctk.set_default_color_theme("green")

        self.title(self.config_data.tr("app_title"))
        self.geometry("920x695")
        self.minsize(780, 560)
        self.configure(fg_color=self.BG_MAIN)

        # Apply custom icon to both the main window titlebar and the Windows taskbar
        self._apply_window_icon(self)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._init_vars()
        self._build_path_card()
        self._build_toolbar()
        self._build_status_panel()
        self._restore_last_path()
        self._precheck_argos_background()
        ico_path = get_resource_path("translator.ico")
        if ico_path.exists():
            self.iconbitmap(str(ico_path))

    def _get_or_create_photo_icon(self) -> tk.PhotoImage:
        """Load translator.png if present, otherwise generate a built-in 32x32 emerald block icon."""
        if self._icon_photo is not None:
            return self._icon_photo

        png_path = get_resource_path("translator.png")
        if png_path.exists():
            try:
                self._icon_photo = tk.PhotoImage(file=str(png_path))
                return self._icon_photo
            except Exception:
                pass

        # Built-in 32x32 emerald translation badge (prevents default Python/CTk icon fallback)
        img = tk.PhotoImage(width=32, height=32)
        img.put("#059669", to=(2, 2, 30, 30))
        img.put("#10B981", to=(4, 4, 28, 28))
        # Crisp white 'T' / translation glyph in center
        img.put("#FFFFFF", to=(8, 8, 24, 11))
        img.put("#FFFFFF", to=(14, 11, 18, 24))
        self._icon_photo = img
        return img

    def _apply_window_icon(self, window: tk.Misc) -> None:
        """Apply custom .ico or PhotoImage icon to a CTk or CTkToplevel window."""
        if not window.winfo_exists():
            return
        ico_path = get_resource_path("translator.ico")
        if ico_path.exists():
            try:
                window.iconbitmap(str(ico_path))
                return
            except Exception:
                pass

        try:
            photo = self._get_or_create_photo_icon()
            window.iconphoto(False, photo)
        except Exception:
            pass

    def _init_vars(self) -> None:
        tr = self.config_data.tr
        self.path_var = ctk.StringVar(value=tr("no_path"))
        self.status_var = ctk.StringVar(value=tr("status_idle"))
        self.engine_badge_var = ctk.StringVar(value=self.config_data.engine_display_name)

        self.prog_mod_var = ctk.StringVar(value="0 / 0 (0%)")
        self.prog_current_var = ctk.StringVar(value="—")
        self.prog_entries_var = ctk.StringVar(value="0")
        self.prog_time_var = ctk.StringVar(value="00:00 / --:--")

    def _refresh_ui_texts(self) -> None:
        tr = self.config_data.tr
        self.title(tr("app_title"))
        self.path_header_lbl.configure(text=tr("current_path"))
        self.engine_badge_var.set(self.config_data.engine_display_name)
        self.select_btn.configure(text=tr("select_folder"))
        self.run_btn.configure(text=tr("running_btn") if self.is_running else tr("start_btn"))
        self.cancel_btn.configure(text=tr("cancel_btn"))
        self.open_folder_btn.configure(text=tr("open_pack_btn"))
        self.settings_btn.configure(text=tr("settings_btn"))
        self.status_header_lbl.configure(text=tr("status_title"))
        self.clear_log_btn.configure(text=tr("clear_log"))

        metric_keys = ["metric_progress", "metric_current", "metric_entries", "metric_time"]
        for lbl, key in zip(self.metric_title_labels, metric_keys):
            lbl.configure(text=tr(key))

        if not self.is_running:
            if self.path_state == "idle":
                self.path_var.set(tr("no_path"))
                self.status_var.set(tr("status_idle"))
            elif self.path_state == "valid":
                self.status_var.set(tr("status_valid"))
            elif self.path_state == "invalid":
                self.status_var.set(tr("status_invalid"))

    def _restore_last_path(self) -> None:
        if self.config_data.last_mc_dir and Path(self.config_data.last_mc_dir).is_dir():
            self._apply_selected_folder(Path(self.config_data.last_mc_dir), save_cfg=False)

    def _precheck_argos_background(self) -> None:
        def _bg():
            try:
                argos_t = TARGET_LANGUAGES[self.config_data.target_lang]["argos"]
                if argos_t != "en":
                    self.engine.ensure_argos_model("en", argos_t)
            except Exception:
                pass

        threading.Thread(target=_bg, daemon=True).start()

    # --- UI Construction ---
    def _build_path_card(self) -> None:
        self.path_frame = ctk.CTkFrame(
            self,
            fg_color=self.BG_CARD,
            border_width=1,
            border_color=self.BORDER_COLOR,
            corner_radius=12,
        )
        self.path_frame.grid(row=0, column=0, padx=24, pady=(24, 14), sticky="ew")
        self.path_frame.grid_columnconfigure(0, weight=1)

        top_row = ctk.CTkFrame(self.path_frame, fg_color="transparent")
        top_row.grid(row=0, column=0, padx=16, pady=(12, 2), sticky="ew")
        top_row.grid_columnconfigure(0, weight=1)

        self.path_header_lbl = ctk.CTkLabel(
            top_row,
            text=self.config_data.tr("current_path"),
            font=("Segoe UI", 11, "bold"),
            text_color=self.TEXT_MUTED,
            anchor="w",
        )
        self.path_header_lbl.grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            top_row,
            textvariable=self.engine_badge_var,
            font=("Segoe UI", 11, "bold"),
            text_color=self.ACCENT_GREEN,
            anchor="e",
        ).grid(row=0, column=1, sticky="e")

        ctk.CTkLabel(
            self.path_frame,
            textvariable=self.path_var,
            font=("Segoe UI", 14),
            text_color=self.TEXT_PRIMARY,
            wraplength=840,
            justify="left",
            anchor="w",
        ).grid(row=1, column=0, padx=16, pady=(0, 14), sticky="w")

    def _build_toolbar(self) -> None:
        tr = self.config_data.tr
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, padx=24, pady=(0, 16), sticky="ew")

        self.select_btn = ctk.CTkButton(
            bar,
            text=tr("select_folder"),
            font=("Segoe UI", 13, "bold"),
            fg_color=self.BTN_SEC_BG,
            hover_color=self.BTN_SEC_HOVER,
            text_color=self.TEXT_PRIMARY,
            border_width=1,
            border_color=self.BORDER_COLOR,
            corner_radius=8,
            width=126,
            height=38,
            command=self._on_select_folder,
        )
        self.select_btn.pack(side="left", padx=(0, 10))

        self.run_btn = ctk.CTkButton(
            bar,
            text=tr("start_btn"),
            font=("Segoe UI", 13, "bold"),
            fg_color=self.ACCENT_GREEN,
            hover_color=self.ACCENT_GREEN_HOVER,
            text_color="#FFFFFF",
            corner_radius=8,
            width=126,
            height=38,
            state="disabled",
            command=self._start_translation,
        )
        self.run_btn.pack(side="left", padx=(0, 10))

        self.cancel_btn = ctk.CTkButton(
            bar,
            text=tr("cancel_btn"),
            font=("Segoe UI", 13, "bold"),
            fg_color=self.BTN_SEC_BG,
            hover_color=self.ACCENT_RED_HOVER,
            text_color=self.ACCENT_RED,
            text_color_disabled=self.TEXT_MUTED,
            border_width=1,
            border_color=self.BORDER_COLOR,
            corner_radius=8,
            width=122,
            height=38,
            state="disabled",
            command=self._request_cancel,
        )
        self.cancel_btn.pack(side="left", padx=(0, 10))

        self.open_folder_btn = ctk.CTkButton(
            bar,
            text=tr("open_pack_btn"),
            font=("Segoe UI", 13),
            fg_color=self.BTN_SEC_BG,
            hover_color=self.BTN_SEC_HOVER,
            text_color=self.TEXT_PRIMARY,
            border_width=1,
            border_color=self.BORDER_COLOR,
            corner_radius=8,
            width=136,
            height=38,
            command=self._open_output_folder,
        )
        self.open_folder_btn.pack(side="left")

        self.settings_btn = ctk.CTkButton(
            bar,
            text=tr("settings_btn"),
            font=("Segoe UI", 13),
            fg_color=self.BTN_SEC_BG,
            hover_color=self.BTN_SEC_HOVER,
            text_color=self.TEXT_PRIMARY,
            border_width=1,
            border_color=self.BORDER_COLOR,
            corner_radius=8,
            width=100,
            height=38,
            command=self._open_settings_window,
        )
        self.settings_btn.pack(side="right")

    def _build_status_panel(self) -> None:
        tr = self.config_data.tr
        panel = ctk.CTkFrame(
            self,
            fg_color=self.BG_CARD,
            border_width=1,
            border_color=self.BORDER_COLOR,
            corner_radius=12,
        )
        panel.grid(row=2, column=0, padx=24, pady=(0, 24), sticky="nsew")
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(3, weight=1)

        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.grid(row=0, column=0, padx=16, pady=(12, 10), sticky="ew")
        header.grid_columnconfigure(2, weight=1)

        self.status_dot = ctk.CTkLabel(header, text="●", font=("Segoe UI", 12), text_color=self.TEXT_MUTED)
        self.status_dot.grid(row=0, column=0, padx=(0, 6), sticky="w")

        self.status_header_lbl = ctk.CTkLabel(
            header,
            text=tr("status_title"),
            font=("Segoe UI", 13, "bold"),
            text_color=self.TEXT_PRIMARY,
        )
        self.status_header_lbl.grid(row=0, column=1, padx=(0, 8), sticky="w")

        self.status_label = ctk.CTkLabel(
            header,
            textvariable=self.status_var,
            text_color=self.TEXT_MUTED,
            font=("Segoe UI", 13),
            anchor="w",
        )
        self.status_label.grid(row=0, column=2, sticky="ew")

        self.clear_log_btn = ctk.CTkButton(
            header,
            text=tr("clear_log"),
            font=("Segoe UI", 12),
            width=78,
            height=26,
            corner_radius=6,
            fg_color="transparent",
            hover_color=self.BTN_SEC_HOVER,
            text_color=self.TEXT_MUTED,
            command=self._clear_log,
        )
        self.clear_log_btn.grid(row=0, column=3, sticky="e")

        metrics_bar = ctk.CTkFrame(
            panel,
            fg_color=self.BG_SUBTLE,
            border_width=1,
            border_color=self.BORDER_COLOR,
            corner_radius=8,
        )
        metrics_bar.grid(row=1, column=0, padx=14, pady=(0, 10), sticky="ew")
        for col_idx in range(4):
            metrics_bar.grid_columnconfigure(col_idx, weight=1)

        metrics = [
            (tr("metric_progress"), self.prog_mod_var, self.ACCENT_GREEN),
            (tr("metric_current"), self.prog_current_var, self.TEXT_PRIMARY),
            (tr("metric_entries"), self.prog_entries_var, self.TEXT_PRIMARY),
            (tr("metric_time"), self.prog_time_var, self.TEXT_PRIMARY),
        ]
        self.metric_title_labels: list[ctk.CTkLabel] = []
        for idx, (label_txt, var_ref, val_color) in enumerate(metrics):
            cell = ctk.CTkFrame(metrics_bar, fg_color="transparent")
            cell.grid(row=0, column=idx, padx=12, pady=8, sticky="w")
            title_lbl = ctk.CTkLabel(cell, text=label_txt, font=("Segoe UI", 11), text_color=self.TEXT_MUTED)
            title_lbl.pack(anchor="w")
            self.metric_title_labels.append(title_lbl)

            ctk.CTkLabel(
                cell,
                textvariable=var_ref,
                font=("Consolas", 12, "bold") if idx != 1 else ("Segoe UI", 12, "bold"),
                text_color=val_color,
            ).pack(anchor="w", pady=(1, 0))

        ctk.CTkFrame(panel, height=1, fg_color=self.BORDER_COLOR).grid(row=2, column=0, sticky="ew")

        self.log_box = ctk.CTkTextbox(
            panel,
            font=("Consolas", 12),
            fg_color=self.BG_SUBTLE,
            text_color=("#334155", "#CBD5E1"),
            corner_radius=8,
            border_width=0,
            state="disabled",
        )
        self.log_box.grid(row=3, column=0, padx=14, pady=14, sticky="nsew")

    # --- Event Handlers ---
    def append_log(self, text: str) -> None:
        def _write():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", text + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.after(0, _write)

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _set_status(self, message: str, color: str) -> None:
        self.after(0, lambda: (
            self.status_dot.configure(text_color=color),
            self.status_label.configure(text_color=color),
            self.status_var.set(message),
        ))

    def _on_select_folder(self) -> None:
        selected = filedialog.askdirectory(title=self.config_data.tr("dialog_select_mc"), initialdir="/")
        if selected:
            self._apply_selected_folder(Path(selected), save_cfg=True)

    def _apply_selected_folder(self, folder: Path, save_cfg: bool) -> None:
        self.mc_dir = folder
        self.path_var.set(str(folder))
        if ".minecraft" in folder.parts:
            self.path_state = "valid"
            self.mods_dir = folder / "mods"
            self.resourcepacks_dir = folder / "resourcepacks"
            self.path_frame.configure(border_color="#2ECC71")
            self._set_status(self.config_data.tr("status_valid"), "#2ECC71")
            self.run_btn.configure(state="normal")
            if save_cfg:
                self.config_data.last_mc_dir = str(folder)
                self.config_data.save()
        else:
            self.path_state = "invalid"
            self.path_frame.configure(border_color="#D9534F")
            self._set_status(self.config_data.tr("status_invalid"), "#D9534F")
            self.run_btn.configure(state="disabled")

    def _open_output_folder(self) -> None:
        if self.resourcepacks_dir and self.resourcepacks_dir.exists():
            os.startfile(str(self.resourcepacks_dir))
        else:
            self.append_log("[Info] resourcepacks folder not found. Select .minecraft path and run first.")

    def _update_timer_loop(self) -> None:
        if not self.timer_state["running"]:
            return
        elapsed = time.time() - self.timer_state["start_time"]
        done = self.timer_state["completed"]
        total = self.timer_state["total"]
        if done > 0 and total > done:
            eta = int((elapsed / done) * (total - done))
            eta_str = f"{eta // 60:02d}:{eta % 60:02d}"
        elif done >= total and total > 0:
            eta_str = "00:00"
        else:
            eta_str = "--:--"
        el_int = int(elapsed)
        self.prog_time_var.set(f"{el_int // 60:02d}:{el_int % 60:02d} / {eta_str}")
        self.after(500, self._update_timer_loop)

    def _request_cancel(self) -> None:
        if self.cancel_event.is_set():
            return
        self.cancel_event.set()
        self.cancel_btn.configure(state="disabled", text=self.config_data.tr("cancelling_btn"))
        self._set_status(self.config_data.tr("status_cancelling"), self.ACCENT_RED)
        self.append_log("[Cancel] Stop signal sent, waiting for active batch to finish safely...")

    # --- Settings Modal ---
    def _open_settings_window(self) -> None:
        ico_path = get_resource_path("translator.ico")
        if ico_path.exists():
            win.after(200, lambda: win.iconbitmap(str(ico_path)))
        tr = self.config_data.tr
        win = ctk.CTkToplevel(self)
        win.title(tr("settings_title"))
        win.geometry("540x680")
        win.resizable(False, False)
        win.configure(fg_color=self.BG_MAIN)
        win.grab_set()

        # Apply custom top-left icon immediately AND after CTkToplevel's 200ms default icon reset
        self._apply_window_icon(win)
        win.after(250, lambda: self._apply_window_icon(win))

        outer = ctk.CTkFrame(
            win,
            fg_color=self.BG_CARD,
            border_width=1,
            border_color=self.BORDER_COLOR,
            corner_radius=12,
        )
        outer.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            outer,
            text=tr("settings_title"),
            font=("Segoe UI", 16, "bold"),
            text_color=self.TEXT_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(14, 8))

        scroll = ctk.CTkScrollableFrame(outer, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        # 1. Interface Language
        ctk.CTkLabel(scroll, text=tr("lbl_ui_lang"), font=("Segoe UI", 12, "bold"), text_color=self.TEXT_MUTED).pack(
            anchor="w", padx=10, pady=(2, 4)
        )
        reverse_ui_langs = {v: k for k, v in UI_LANGUAGES.items()}

        def on_ui_lang_change(choice: str):
            new_lang = reverse_ui_langs[choice]
            if new_lang != self.config_data.ui_lang:
                self.config_data.ui_lang = new_lang
                self.config_data.save()
                self._refresh_ui_texts()
                win.destroy()
                self.after(20, self._open_settings_window)

        ui_lang_menu = ctk.CTkOptionMenu(
            scroll,
            values=list(UI_LANGUAGES.values()),
            fg_color=self.BTN_SEC_BG,
            button_color=self.BTN_SEC_HOVER,
            button_hover_color=self.BORDER_COLOR,
            text_color=self.TEXT_PRIMARY,
            corner_radius=8,
            command=on_ui_lang_change,
        )
        ui_lang_menu.set(UI_LANGUAGES[self.config_data.ui_lang])
        ui_lang_menu.pack(fill="x", padx=10, pady=(0, 12))

        # 2. Target Translation Language
        ctk.CTkLabel(
            scroll, text=tr("lbl_target_lang"), font=("Segoe UI", 12, "bold"), text_color=self.TEXT_MUTED
        ).pack(anchor="w", padx=10, pady=(0, 4))

        target_labels = {code: info["label"] for code, info in TARGET_LANGUAGES.items()}
        reverse_target_labels = {v: k for k, v in target_labels.items()}

        def on_target_lang_change(choice: str):
            self.config_data.target_lang = reverse_target_labels[choice]
            self.config_data.save()
            self.engine_badge_var.set(self.config_data.engine_display_name)
            opencc_state = "normal" if self.config_data.target_lang == "zh_tw" else "disabled"
            cc_menu.configure(state=opencc_state)
            self.append_log(f"[Settings] Target translation language set to: {choice}")

        target_lang_menu = ctk.CTkOptionMenu(
            scroll,
            values=list(target_labels.values()),
            fg_color=self.BTN_SEC_BG,
            button_color=self.BTN_SEC_HOVER,
            button_hover_color=self.BORDER_COLOR,
            text_color=self.TEXT_PRIMARY,
            corner_radius=8,
            command=on_target_lang_change,
        )
        target_lang_menu.set(target_labels[self.config_data.target_lang])
        target_lang_menu.pack(fill="x", padx=10, pady=(0, 12))

        # 3. Translation Engine
        ctk.CTkLabel(scroll, text=tr("lbl_engine"), font=("Segoe UI", 12, "bold"), text_color=self.TEXT_MUTED).pack(
            anchor="w", padx=10, pady=(0, 4)
        )
        engine_labels = {
            "ai": tr("engine_ai"),
            "argos": tr("engine_argos"),
        }
        reverse_engine = {v: k for k, v in engine_labels.items()}
        ollama_status_var = ctk.StringVar(value=tr("ollama_hint"))

        def run_ollama_check():
            ollama_status_var.set(tr("ollama_checking"))
            def _worker():
                running, has_m, _ = self.ollama.check_status(self.config_data.model_name)
                if not running:
                    txt = (
                        tr("ollama_not_started")
                        if self.ollama.find_executable()
                        else tr("ollama_not_installed")
                    )
                elif has_m:
                    txt = tr("ollama_ready", model=self.config_data.model_name)
                else:
                    txt = tr("ollama_need_pull", model=self.config_data.model_name)
                if win.winfo_exists():
                    win.after(0, lambda: ollama_status_var.set(txt))
            threading.Thread(target=_worker, daemon=True).start()

        def on_engine_change(choice: str):
            self.config_data.engine = reverse_engine[choice]
            self.config_data.save()
            is_ai = self.config_data.engine == "ai"
            state = "normal" if is_ai else "disabled"
            model_menu.configure(state=state)
            worker_menu.configure(state=state)
            check_btn.configure(state=state)
            self.engine_badge_var.set(self.config_data.engine_display_name)
            self.append_log(f"[Settings] Translation engine changed to: {choice}")
            if is_ai:
                run_ollama_check()
            else:
                ollama_status_var.set(tr("ollama_disabled"))

        engine_menu = ctk.CTkOptionMenu(
            scroll,
            values=list(engine_labels.values()),
            fg_color=self.BTN_SEC_BG,
            button_color=self.BTN_SEC_HOVER,
            button_hover_color=self.BORDER_COLOR,
            text_color=self.TEXT_PRIMARY,
            corner_radius=8,
            command=on_engine_change,
        )
        engine_menu.set(engine_labels[self.config_data.engine])
        engine_menu.pack(fill="x", padx=10, pady=(0, 12))

        # 4. Local AI Model
        ctk.CTkLabel(scroll, text=tr("lbl_model"), font=("Segoe UI", 12, "bold"), text_color=self.TEXT_MUTED).pack(
            anchor="w", padx=10, pady=(0, 4)
        )

        def on_model_change(choice: str):
            self.config_data.model_name = LOCAL_AI_MODELS[choice]
            self.config_data.save()
            self.engine_badge_var.set(self.config_data.engine_display_name)
            self.append_log(
                f"[Settings] Selected model: {self.config_data.model_name} (batch {self.config_data.optimal_chunk_size})"
            )
            run_ollama_check()

        model_menu = ctk.CTkOptionMenu(
            scroll,
            values=list(LOCAL_AI_MODELS.keys()),
            fg_color=self.BTN_SEC_BG,
            button_color=self.BTN_SEC_HOVER,
            button_hover_color=self.BORDER_COLOR,
            text_color=self.TEXT_PRIMARY,
            corner_radius=8,
            state="normal" if self.config_data.engine == "ai" else "disabled",
            command=on_model_change,
        )
        current_model_label = next(
            (k for k, v in LOCAL_AI_MODELS.items() if v == self.config_data.model_name),
            list(LOCAL_AI_MODELS.keys())[0],
        )
        model_menu.set(current_model_label)
        model_menu.pack(fill="x", padx=10, pady=(0, 6))

        ollama_row = ctk.CTkFrame(scroll, fg_color="transparent")
        ollama_row.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkLabel(
            ollama_row,
            textvariable=ollama_status_var,
            font=("Segoe UI", 11),
            text_color=self.TEXT_MUTED,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        check_btn = ctk.CTkButton(
            ollama_row,
            text=tr("btn_check"),
            font=("Segoe UI", 11),
            width=58,
            height=24,
            corner_radius=6,
            fg_color=self.BTN_SEC_BG,
            hover_color=self.BTN_SEC_HOVER,
            text_color=self.TEXT_PRIMARY,
            border_width=1,
            border_color=self.BORDER_COLOR,
            state="normal" if self.config_data.engine == "ai" else "disabled",
            command=run_ollama_check,
        )
        check_btn.pack(side="right")

        # 5. Built-in Chinese Fast Conversion
        zh_cn_var = ctk.BooleanVar(value=self.config_data.use_builtin_zh_cn)

        def on_zh_cn_toggle():
            self.config_data.use_builtin_zh_cn = zh_cn_var.get()
            self.config_data.save()

        ctk.CTkCheckBox(
            scroll,
            text=tr("chk_builtin_zh"),
            variable=zh_cn_var,
            font=("Segoe UI", 12, "bold"),
            text_color=self.TEXT_PRIMARY,
            fg_color=self.ACCENT_GREEN,
            hover_color=self.ACCENT_GREEN_HOVER,
            command=on_zh_cn_toggle,
        ).pack(anchor="w", padx=10, pady=(2, 12))

        # 6. Parallel Workers
        ctk.CTkLabel(scroll, text=tr("lbl_workers"), font=("Segoe UI", 12, "bold"), text_color=self.TEXT_MUTED).pack(
            anchor="w", padx=10, pady=(0, 4)
        )
        worker_options = {
            tr("worker_1"): 1,
            tr("worker_2"): 2,
            tr("worker_3"): 3,
            tr("worker_4"): 4,
        }
        reverse_workers = {v: k for k, v in worker_options.items()}

        def on_worker_change(choice: str):
            self.config_data.ai_workers = worker_options[choice]
            self.config_data.save()

        worker_menu = ctk.CTkOptionMenu(
            scroll,
            values=list(worker_options.keys()),
            fg_color=self.BTN_SEC_BG,
            button_color=self.BTN_SEC_HOVER,
            button_hover_color=self.BORDER_COLOR,
            text_color=self.TEXT_PRIMARY,
            corner_radius=8,
            state="normal" if self.config_data.engine == "ai" else "disabled",
            command=on_worker_change,
        )
        worker_menu.set(reverse_workers.get(self.config_data.ai_workers, tr("worker_2")))
        worker_menu.pack(fill="x", padx=10, pady=(0, 12))

        # 7. Theme & OpenCC
        ctk.CTkLabel(scroll, text=tr("lbl_theme"), font=("Segoe UI", 12, "bold"), text_color=self.TEXT_MUTED).pack(
            anchor="w", padx=10, pady=(0, 4)
        )

        def on_theme_change(choice: str):
            self.config_data.theme = choice
            self.config_data.save()
            ctk.set_appearance_mode(choice)

        theme_menu = ctk.CTkOptionMenu(
            scroll,
            values=["Dark", "Light", "System"],
            fg_color=self.BTN_SEC_BG,
            button_color=self.BTN_SEC_HOVER,
            button_hover_color=self.BORDER_COLOR,
            text_color=self.TEXT_PRIMARY,
            corner_radius=8,
            command=on_theme_change,
        )
        theme_menu.set(self.config_data.theme)
        theme_menu.pack(fill="x", padx=10, pady=(0, 12))

        ctk.CTkLabel(scroll, text=tr("lbl_opencc"), font=("Segoe UI", 12, "bold"), text_color=self.TEXT_MUTED).pack(
            anchor="w", padx=10, pady=(0, 4)
        )

        def on_opencc_change(choice: str):
            self.engine.set_opencc_mode(OPENCC_MODES[choice])
            self.config_data.save()

        cc_menu = ctk.CTkOptionMenu(
            scroll,
            values=list(OPENCC_MODES.keys()),
            fg_color=self.BTN_SEC_BG,
            button_color=self.BTN_SEC_HOVER,
            button_hover_color=self.BORDER_COLOR,
            text_color=self.TEXT_PRIMARY,
            corner_radius=8,
            state="normal" if self.config_data.target_lang == "zh_tw" else "disabled",
            command=on_opencc_change,
        )
        current_cc_label = next(
            (k for k, v in OPENCC_MODES.items() if v == self.config_data.opencc_mode),
            "Taiwan Standard (s2twp)",
        )
        cc_menu.set(current_cc_label)
        cc_menu.pack(fill="x", padx=10, pady=(0, 12))

        # 8. Cache Management
        cache_row = ctk.CTkFrame(scroll, fg_color="transparent")
        cache_row.pack(fill="x", padx=10, pady=(2, 8))
        cache_info_var = ctk.StringVar(value=tr("cache_info", count=len(self.cache)))

        ctk.CTkLabel(cache_row, textvariable=cache_info_var, font=("Segoe UI", 12), text_color=self.TEXT_MUTED).pack(
            side="left"
        )

        def handle_clear_cache():
            self.cache.clear()
            cache_info_var.set(tr("cache_info", count=0))
            self.append_log("[Settings] Cleared memory and disk translation cache.")

        ctk.CTkButton(
            cache_row,
            text=tr("btn_clear_cache"),
            font=("Segoe UI", 12),
            width=88,
            height=26,
            corner_radius=6,
            fg_color=self.BTN_SEC_BG,
            hover_color=self.BTN_SEC_HOVER,
            text_color=self.TEXT_PRIMARY,
            border_width=1,
            border_color=self.BORDER_COLOR,
            command=handle_clear_cache,
        ).pack(side="right")

        ctk.CTkButton(
            outer,
            text=tr("btn_done"),
            font=("Segoe UI", 13, "bold"),
            fg_color=self.ACCENT_GREEN,
            hover_color=self.ACCENT_GREEN_HOVER,
            text_color="#FFFFFF",
            corner_radius=8,
            height=36,
            command=win.destroy,
        ).pack(fill="x", padx=20, pady=(4, 16))

        if self.config_data.engine == "ai":
            run_ollama_check()

    # --- Background Translation Workflow ---
    def _start_translation(self) -> None:
        self.cancel_event.clear()
        self.is_running = True
        target_lang = self.config_data.target_lang

        class _GuiLogRedirect:
            def __init__(self, log_fn):
                self._log = log_fn

            def write(self, text: str) -> None:
                if text and text.strip():
                    self._log(text.rstrip())

            def flush(self) -> None:
                pass

        def _worker():
            orig_stdout = sys.stdout
            sys.stdout = _GuiLogRedirect(self.append_log)
            translated_entries_total = 0
            tr = self.config_data.tr

            try:
                self.after(0, lambda: (
                    self.run_btn.configure(state="disabled", text=tr("running_btn")),
                    self.cancel_btn.configure(state="normal", text=tr("cancel_btn")),
                    self.select_btn.configure(state="disabled"),
                    self.settings_btn.configure(state="disabled"),
                ))
                self._set_status(tr("status_scanning"), "#F59E0B")

                if not self.mods_dir or not self.mods_dir.is_dir():
                    raise FileNotFoundError(f"mods folder not found: {self.mods_dir}")

                if self.config_data.engine == "ai":
                    self.ollama.warmup_async(self.config_data.model_name)

                self.append_log(f"── Starting localization task ({self.config_data.engine_display_name}) ──")
                jar_count, targets = ModScanner.scan_mods(
                    self.mods_dir,
                    self.cancel_event,
                    target_lang=target_lang,
                    use_builtin_zh_cn=self.config_data.use_builtin_zh_cn,
                )
                self.append_log(f"[1/3] Scanned {jar_count} .jar mod files")

                total_mods = len(targets)
                if total_mods == 0:
                    self.after(0, lambda: (
                        self.prog_mod_var.set("0 / 0 (100%)"),
                        self.prog_current_var.set(tr("none_pending")),
                    ))
                    self.append_log(f"[2/3] All mods already include {target_lang}.json or have no translatable files.")
                    self._set_status(tr("status_no_mods"), self.ACCENT_GREEN)
                    return

                self.timer_state.update({
                    "running": True,
                    "start_time": time.time(),
                    "completed": 0,
                    "total": total_mods,
                })
                self.after(0, lambda: (
                    self.prog_mod_var.set(f"0 / {total_mods} (0%)"),
                    self.prog_entries_var.set("0"),
                    self._update_timer_loop(),
                ))

                needs_engine = any(fc not in ("zh_cn_builtin", "zh_tw_builtin") for _, _, _, fc in targets)
                if needs_engine and self.config_data.engine == "ai":
                    self.ollama.ensure_ready(self.config_data.model_name)

                self.append_log(f"[2/3] Found {total_mods} target language files → {target_lang}.json")
                pack_root = ModScanner.init_resource_pack(self.resourcepacks_dir)

                for idx, (jar_path, modid, arc_name, from_code) in enumerate(targets, start=1):
                    if self.cancel_event.is_set():
                        raise TranslationCancelled("Translation cancelled by user")

                    if from_code not in ("zh_cn_builtin", "zh_tw_builtin") and self.config_data.engine == "argos":
                        if not self.engine.prepare_argos_pair(from_code, target_lang):
                            self.timer_state["completed"] = idx
                            pct = int((idx / total_mods) * 100)
                            self.after(0, lambda p=pct, i=idx: self.prog_mod_var.set(f"{i} / {total_mods} ({p}%)"))
                            self.append_log(f"  - Skipped {modid} (Missing Argos {from_code} -> {target_lang} model)")
                            continue

                    try:
                        with zipfile.ZipFile(jar_path, "r") as jar:
                            content = jar.read(arc_name).decode("utf-8-sig").strip()
                            if not content:
                                raise ValueError("Empty language file")
                            data = json.loads(content)
                    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as err:
                        self.timer_state["completed"] = idx
                        pct = int((idx / total_mods) * 100)
                        self.after(0, lambda p=pct, i=idx: self.prog_mod_var.set(f"{i} / {total_mods} ({p}%)"))
                        self.append_log(f"  - Skipped {modid} (Invalid JSON: {err})")
                        continue

                    entries = [(k, v) for k, v in data.items() if isinstance(v, str)]
                    entry_count = len(entries)
                    start_pct = int(((idx - 1) / total_mods) * 100)
                    source_tag = (
                        "Built-in CN↔TW"
                        if from_code in ("zh_cn_builtin", "zh_tw_builtin")
                        else f"{from_code} → {target_lang}"
                    )

                    self.after(0, lambda i=idx, p=start_pct, m=modid, st=source_tag: (
                        self.prog_mod_var.set(f"{i - 1} / {total_mods} ({p}%)"),
                        self.prog_current_var.set(f"{m} ({st})"),
                    ))
                    self._set_status(f"[{idx}/{total_mods}] {modid} ({source_tag})", "#F59E0B")
                    self.append_log(f"[{idx}/{total_mods}] Translating {modid} ({source_tag}, {entry_count} entries)...")

                    def _on_chunk(done_u: int, tot_u: int, m=modid):
                        if not self.cancel_event.is_set():
                            self.after(0, lambda: self.prog_current_var.set(f"{m} ({done_u}/{tot_u})"))

                    translated_dict = self.engine.translate_entries(
                        entries, from_code, target_lang, on_chunk_done=_on_chunk
                    )

                    if self.cancel_event.is_set():
                        raise TranslationCancelled("Translation cancelled by user")

                    ModScanner.write_mod_lang(pack_root, modid, target_lang, translated_dict)
                    self.cache.flush()

                    self.timer_state["completed"] = idx
                    translated_entries_total += entry_count
                    done_pct = int((idx / total_mods) * 100)
                    self.after(0, lambda i=idx, p=done_pct, tot=translated_entries_total: (
                        self.prog_mod_var.set(f"{i} / {total_mods} ({p}%)"),
                        self.prog_entries_var.set(str(tot)),
                    ))
                    self.append_log(f"  ✓ {modid} done ({entry_count} entries)")

                self.after(0, lambda: self.prog_current_var.set(tr("all_done")))
                self.append_log("[3/3] Completed! Resource pack saved to resourcepacks/autotranslate_pack")
                self._set_status(tr("status_done"), self.ACCENT_GREEN)

            except TranslationCancelled:
                self.cache.flush()
                self.after(0, lambda: self.prog_current_var.set(tr("aborted")))
                self.append_log(f"[Cancelled] Aborted. Saved {len(self.cache)} cached entries to disk.")
                self._set_status(tr("status_cancelled"), self.TEXT_MUTED)
            except Exception as err:
                self.cache.flush()
                err_text = str(err)
                self.append_log(f"[Error] Failed: {err_text}")
                self._set_status(tr("status_error", err=err_text), self.ACCENT_RED)
            finally:
                self.is_running = False
                self.timer_state["running"] = False
                self.cancel_event.clear()
                sys.stdout = orig_stdout
                self.after(0, lambda: (
                    self.run_btn.configure(state="normal", text=tr("start_btn")),
                    self.cancel_btn.configure(state="disabled", text=tr("cancel_btn")),
                    self.select_btn.configure(state="normal"),
                    self.settings_btn.configure(state="normal"),
                ))

        threading.Thread(target=_worker, daemon=True).start()


if __name__ == "__main__":
    set_windows_app_id()
    app = ModTranslatorApp()
    app.mainloop()