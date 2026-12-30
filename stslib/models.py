import os
import re
from pathlib import Path

import requests
from faster_whisper import utils
from huggingface_hub import constants, snapshot_download


def _hub_available():
    try:
        response = requests.head("https://huggingface.co", timeout=3)
        return response.ok
    except requests.RequestException:
        return False


def _missing_file(folder):
    for filename in ("model.bin", "config.json", "tokenizer.json"):
        path = folder / filename
        if not path.is_file() or not path.stat().st_size:
            return filename


def _checked(folder, name):
    # 缺少 tokenizer 时 faster-whisper 可能尝试联网获取分词器。
    missing = _missing_file(folder)
    if missing:
        raise ValueError(f"{name}: {missing} 文件缺失或为空 / missing or empty")
    return str(folder)


def resolve_model(name, model_dir, local_only=False):
    root = Path(model_dir)
    alias = name.replace("distil-whisper-", "distil-", 1) if name.startswith("distil-whisper-") else name
    for candidate in (name, alias):
        if re.fullmatch(r"[\w-][\w.-]*", candidate) and (root / candidate).is_dir():
            return _checked(root / candidate, name)

    offline = local_only or constants.HF_HUB_OFFLINE
    try:
        cached = Path(utils.download_model(alias, cache_dir=str(root), local_files_only=True))
    except (OSError, ValueError) as exc:
        if offline:
            raise ValueError(
                f"未找到离线模型 / No cached model for {name}. "
                "请检查 models 目录、模型名称、local_models_only 和 HF_HUB_OFFLINE 设置。"
            ) from exc
    else:
        if offline or not _missing_file(cached):
            return _checked(cached, name)

    # 仅在需要下载内置公开模型时探测。自定义仓库和显式设置的站点沿用原下载逻辑。
    repo = getattr(utils, "_MODELS", {}).get(alias)
    if not repo or os.environ.get("HF_ENDPOINT") or _hub_available():
        return alias

    # Hub 在导入时读取 HF_ENDPOINT。按次传入地址，避免改变其他请求的站点。
    print("无法连接 huggingface.co，本次从 https://hf-mirror.com 下载公开模型。")
    folder = snapshot_download(
        repo, cache_dir=str(root), endpoint="https://hf-mirror.com", token=False,
        allow_patterns=["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"],
    )
    return _checked(Path(folder), name)
