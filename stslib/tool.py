import logging
from pathlib import Path
import subprocess
import sys
import webbrowser
from datetime import timedelta

import requests
import stslib
from stslib import cfg

def _word_list(filename):
    path = Path(cfg.ROOT_DIR) / filename
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return []
    except (OSError, UnicodeError) as exc:
        logging.warning("Cannot read %s (%s). Skipping this list.", filename, type(exc).__name__)
        return []
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def hotword_options():
    """每次识别前读取本地词表，保留大小写和词组中的空格。"""
    words = dict.fromkeys(_word_list("hotwords.txt"))
    return {"hotwords": " ".join(words)} if words else {}


def ignored_segments():
    return set(_word_list("ignored_segments.txt"))


def language_options(model, language, prompt, settings):
    if language == "multi":
        if getattr(getattr(model, "model", None), "is_multilingual", None) is False:
            raise ValueError("分段检测需要多语言模型 / Select a multilingual model instead of an English-only model")
        # 不把 multi 当成 Whisper 语言代码，也不自动添加中文提示词。
        # VAD 会把停顿两侧的片段拼到同一识别窗口，导致不同语言共用一次检测。
        return {"language": None, "multilingual": True, "initial_prompt": prompt or None, "vad_filter": False}
    return {
        "language": language if language and language != "auto" else None,
        "initial_prompt": prompt or settings.get("initial_prompt_zh"),
        "vad_filter": settings.get("vad"),
    }


def runffmpeg(arg):
    cmd = ["ffmpeg","-hide_banner","-y"]
    # if cfg.devtype =='cuda':
    #     cmd.extend(["-hwaccel", "cuda","-hwaccel_output_format","cuda"])
    cmd = cmd + arg
    p = subprocess.Popen(cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=0 if sys.platform != 'win32' else subprocess.CREATE_NO_WINDOW)
    while True:
        try:
            #等待0.1未结束则异常
            outs, errs = p.communicate(timeout=0.5)
            errs=str(errs)
            if errs:
                errs = errs.replace('\\\\','\\').replace('\r',' ').replace('\n',' ')
                errs=errs[errs.find("Error"):]
            # 成功
            if p.returncode==0:
                return "ok"
            # 失败
            # if cfg.devtype=='cuda':
            #     errs+="[error] Please try upgrading the graphics card driver and reconfigure CUDA"
            return errs
        except subprocess.TimeoutExpired as e:
            # 如果前台要求停止
            pass
        except Exception as e:
            #出错异常
            errs=f"[error]ffmpeg:error {cmd=},\n{str(e)}"
            return errs
def checkupdate():
    try:
        res=requests.get("https://raw.githubusercontent.com/jianchang512/sts/main/version.json")
        if res.status_code==200:
            d=res.json()
            if d['version_num']>stslib.VERSION:
                cfg.updatetips=f'New version {d["version"]}'
    except Exception as e:
        pass

def openweb(web_address):
    try:
        webbrowser.open("http://"+web_address)
        print(f"\n{cfg.transobj['lang8']} http://{web_address}")
    except Exception:
        pass

def ms_to_time_string(*, ms=0, seconds=None):
    # 计算小时、分钟、秒和毫秒
    if seconds is None:
        td = timedelta(milliseconds=ms)
    else:
        td = timedelta(seconds=seconds)
    hours, remainder = divmod(td.seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    milliseconds = td.microseconds // 1000

    # 格式化为字符串
    time_string = f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"

    return time_string