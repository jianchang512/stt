from contextlib import nullcontext
from tempfile import TemporaryDirectory
import logging,shutil
import tempfile
import re
import threading
import sys
from flask import Flask, request, render_template, jsonify, send_from_directory,Response
import os
from gevent.pywsgi import WSGIServer, WSGIHandler, LoggingLogAdapter
from gevent.threadpool import ThreadPool
from logging.handlers import RotatingFileHandler
import warnings
warnings.filterwarnings('ignore')
import stslib
from stslib import cfg, tool
from stslib.models import resolve_model
from stslib.cfg import ROOT_DIR
from stslib.subtitles import SubtitleLimits
from faster_whisper import WhisperModel
import time
from werkzeug.utils import secure_filename
import uuid

class CustomRequestHandler(WSGIHandler):
    def log_request(self):
        pass


# 配置日志
# 禁用 Werkzeug 默认的日志处理器
log = logging.getLogger('werkzeug')
log.handlers[:] = []
log.setLevel(logging.WARNING)
app = Flask(__name__, static_folder=os.path.join(ROOT_DIR, 'static'), static_url_path='/static',  template_folder=os.path.join(ROOT_DIR, 'templates'))
root_log = logging.getLogger()  # Flask的根日志记录器
root_log.handlers = []
root_log.setLevel(logging.WARNING)

# 配置日志
app.logger.setLevel(logging.WARNING)  # 设置日志级别为 INFO
# 创建 RotatingFileHandler 对象，设置写入的文件路径和大小限制
file_handler = RotatingFileHandler(os.path.join(ROOT_DIR, 'sts.log'), maxBytes=1024 * 1024, backupCount=5)
# 创建日志的格式
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
# 设置文件处理器的级别和格式
file_handler.setLevel(logging.WARNING)
file_handler.setFormatter(formatter)
# 将文件处理器添加到日志记录器中
app.logger.addHandler(file_handler)


@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory(app.config['STATIC_FOLDER'], filename)


@app.route('/')
def index():
    sets=cfg.parse_ini()
    return render_template("index.html",
       devtype=sets.get('devtype'),
       lang_code=cfg.lang_code,
       default_language=sets.get('default_language', 'zh'),
       language=cfg.LANG,
       version=stslib.version_str,
       root_dir=ROOT_DIR.replace('\\', '/'),
       model_list=sets.get('model_list', [])
    )


# 上传音频
@app.route('/upload', methods=['POST'])
def upload():
    try:
        # 获取上传的文件
        audio_file = request.files['audio']
        # 同名文件也可能是不同的录音。仅将原文件名用于网页显示和导出。
        name = os.path.basename(audio_file.filename.replace("\\", "/"))
        stem, ext = os.path.splitext(name)
        wav_name = f"{uuid.uuid4().hex}.wav"
        wav_file = os.path.join(cfg.TMP_DIR, wav_name)
        converted = False
        try:
            with tempfile.TemporaryDirectory() as directory:
                source = os.path.join(directory, "upload" + ext)
                audio_file.save(source)
                result = tool.runffmpeg(["-i", source, "-ar", "16000", "-ac", "1", wav_file])
                if result != "ok":
                    return jsonify({"code": 1, "msg": result})
            converted = True
        except Exception as e:
            return jsonify({"code": 1, "msg": str(e)})
        finally:
            if not converted and os.path.isfile(wav_file):
                os.remove(wav_file)

        return jsonify({
            "code": 0,
            "msg": cfg.transobj["lang1"] + "," + cfg.transobj["lang9"],
            "data": wav_name,
            "display_name": stem + ".wav",
        })
    except Exception as e:
        app.logger.error(f'[upload]error: {e}')
        return jsonify({'code': 2, 'msg': cfg.transobj['lang2']})

def _segment_text(text):
    text = re.sub(r'&#\d+;', '', text.replace('&#39;', "'")).strip()
    # 单字和数字也可以是完整的回答，只跳过没有文字或数字的片段。
    if not any(char.isalnum() for char in text):
        return ""
    return cfg.cc.convert(text) if cfg.cc is not None else text


def _plain_text_line(text, settings):
    mark = settings.get("text_line_punctuation")
    if mark in ("。", ".", "，", ",") and text[-1:].isalnum():
        return text + mark
    return text


def _load_model(name, settings):
    name = (name or "").strip()
    if not name:
        raise ValueError("请指定模型名称 / The model field is required")
    path = resolve_model(name, cfg.MODEL_DIR, settings.get("local_models_only", False))
    return WhisperModel(path, device=settings.get("devtype"), download_root=str(cfg.MODEL_DIR))


def _release_models(device):
    if not any(model is not None for model in cfg.MODEL_DICT.values()):
        return
    for name in cfg.MODEL_DICT:
        cfg.MODEL_DICT[name] = None
    if device == "cuda":
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass  # PyTorch 是可选依赖。


# 后端线程处理
def shibie():
    active_device = cfg.devtype
    while 1:
        if len(cfg.TASK_QUEUE)<1:
            _release_models(active_device)
            time.sleep(2)
            continue
    

        sets=cfg.parse_ini()
        task=cfg.TASK_QUEUE.pop(0)
        if task.get("device"):
            sets = dict(sets, devtype=task["device"])
        device = sets.get("devtype", cfg.devtype)
        if device != active_device:
            # 队列仍串行执行。切换设备前卸载旧模型，避免按同名模型复用。
            _release_models(active_device)
            active_device = device
        print(f'{task=}')
        wav_name = task['wav_name']
        model = task['model']
        language = task['language']
        data_type = task['data_type']
        wav_file = task['wav_file']
        key = task['key']
        prompt = task.get("prompt")
        
        cfg.progressbar[key]=0
        print(f'{model=}')
        modelobj=cfg.MODEL_DICT.get(model)
        if not modelobj:
            try:
                modelobj = _load_model(model, sets)
                cfg.MODEL_DICT[model]=modelobj
            except Exception as e:
                cfg.progressresult[key] = "error:" + str(e)
                continue
        try:
            limits = SubtitleLimits.from_settings(sets, data_type)
            ignored = tool.ignored_segments()
            segments,info = modelobj.transcribe(
                wav_file,  
                **tool.hotword_options(),
                beam_size=sets.get('beam_size'),
                best_of=sets.get('best_of'),
                condition_on_previous_text=sets.get('condition_on_previous_text'),
                **tool.language_options(modelobj, language, prompt, sets),
                **limits.options()
            )
            total_duration = round(info.duration, 2)  # Same precision as the Whisper timestamps.

            raw_subtitles = []
            for segment in limits.cues(segments):
                # 前端在 100% 时停止轮询，写入完整结果前不能提前报完成。
                if total_duration > 0:
                    cfg.progressbar[key] = min(0.99, round(segment.end / total_duration, 2))
                start = segment.start * 1000
                end = segment.end * 1000
                startTime = tool.ms_to_time_string(ms=start)
                endTime = tool.ms_to_time_string(ms=end)
                text = _segment_text(segment.text)
                if not text or text in ignored:
                    continue
                if data_type == 'json':
                    # 原语言字幕
                    raw_subtitles.append(
                        {"line": len(raw_subtitles) + 1, "start_time": startTime, "end_time": endTime, "text": text})
                elif data_type == 'text':
                    raw_subtitles.append(_plain_text_line(text, sets))
                else:
                    raw_subtitles.append(f'{len(raw_subtitles) + 1}\n{startTime} --> {endTime}\n{text}\n')
            if data_type != 'json':
                raw_subtitles = "\n".join(raw_subtitles)
            cfg.progressresult[key]=raw_subtitles
            cfg.progressbar[key]=1
        except Exception as e:
            cfg.progressresult[key]='error:'+str(e)
            print(str(e))
        finally:
            modelobj = segments = None  # 空闲或切换设备时仅由缓存持有模型。


def _task_key(wav_name, model, language, data_type, device):
    key = f"{wav_name}{model}{language}{data_type}"
    return f"{key}|{device}" if device else key


# params
# wav_name:tmp下的wav文件
# model 模型名称
@app.route('/process', methods=['GET', 'POST'])
def process():
    # 原始字符串
    wav_name = request.form.get("wav_name","").strip()
    if not wav_name:
        return jsonify({"code": 1, "msg": f"No file had uploaded"})
    model = request.form.get("model")
    # 语言
    language = request.form.get("language")
    # 返回格式 json txt srt
    data_type = request.form.get("data_type")
    wav_file = os.path.join(cfg.TMP_DIR, wav_name)
    if not os.path.exists(wav_file):
        return jsonify({"code": 1, "msg": f"{wav_file} {cfg.transobj['lang5']}"})

    device = request.form.get("device", "")
    if device not in ("", "cpu", "cuda"):
        return jsonify({"code": 1, "msg": "请选择 CPU 或 CUDA / Select CPU or CUDA"})
    key = _task_key(wav_name, model, language, data_type, device)
    #重设结果为none
    cfg.progressresult[key]=None
    # 重设进度为0
    cfg.progressbar[key]=0
    #存入任务队列
    cfg.TASK_QUEUE.append({"wav_name": wav_name, "model": model, "language": language, "device": device,
                           "data_type": data_type, "wav_file": wav_file, "key": key})
    return jsonify({"code":0, "msg":"ing"})

# 前端获取进度及完成后的结果
@app.route('/progressbar', methods=['GET', 'POST'])
def progressbar():
    # 原始字符串
    wav_name = request.form.get("wav_name").strip()
    model_name = request.form.get("model")
    # 语言
    language = request.form.get("language")
    # 返回格式 json txt srt
    data_type = request.form.get("data_type")
    key = _task_key(wav_name, model_name, language, data_type, request.form.get("device", ""))
    if key in cfg.progressresult and  isinstance(cfg.progressresult[key],str) and cfg.progressresult[key].startswith('error:'):
        return jsonify({"code":1,"msg":cfg.progressresult[key][6:]})

    progressbar = cfg.progressbar.get(key)
    if progressbar is None:
        msg = ("识别任务不存在，请检查服务是否已重启。" if cfg.LANG == "zh" else
               "Task not found. Check whether the server restarted.")
        return jsonify({"code": 1, "msg": msg}), 500
    if progressbar>=1:
        return jsonify({"code":0, "data":progressbar, "msg":"ok", "result":cfg.progressresult[key]})
    return jsonify({"code":0, "data":progressbar, "msg":"ok"})


"""
# openai兼容格式
from openai import OpenAI

client = OpenAI(api_key='123',base_url='http://127.0.0.1:9977/v1')
audio_file= open("C:/users/c1/videos/60.wav", "rb")

transcription = client.audio.transcriptions.create(
    model="tiny", 
    file=audio_file,
    response_format="text" # srt json
)

print(transcription.text)

"""


api_pool = None


def _run_api_step(func, *args, **kwargs):
    if api_pool is None:
        return func(*args, **kwargs)
    # 只传普通参数。Flask 请求、响应和临时目录仍由原请求协程管理。
    return api_pool.apply(func, args, kwargs)


def _api_directory():
    # 只清理当前请求独占的目录，不接受客户端指定要删除的文件。
    if request.form.get("cleanup", "").strip().lower() in ("true", "1"):
        return TemporaryDirectory(prefix="stt-")
    return nullcontext(cfg.TMP_DIR)


@app.route('/v1/audio/transcriptions', methods=['POST'])
def transcribe_audio():
    with _api_directory() as directory:
        return _transcribe_audio(directory)


def _transcribe_audio(directory):
    if 'file' not in request.files:
        return jsonify({"error": "请求中未找到文件部分"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "未选择文件"}), 400
    model = request.form.get("model", "").strip()
    if not model:
        return jsonify({"error": "请指定模型名称 / The model field is required"}), 400
    if not shutil.which('ffmpeg'):
        return jsonify({"error": "FFmpeg 未安装或未在系统 PATH 中"}), 500
    if not shutil.which('ffprobe'):
        return jsonify({"error": "ffprobe 未安装或未在系统 PATH 中"}), 500
    # 用 model 参数传递特殊要求，例如 ----*---- 分隔字符串和json
    # prompt 用于获取语言
    prompt = request.form.get('prompt', '')
    language = request.form.get('language', '')
    response_format = request.form.get('response_format', 'text')

    original_filename = secure_filename(file.filename)
    wav_name = str(uuid.uuid4())+f"_{original_filename}"
    temp_original_path = os.path.join(directory, wav_name)
    wav_file = os.path.join(directory, wav_name+"-target.wav")
    file.save(temp_original_path)
    
    params = [
            "-i",
            temp_original_path,
            "-ar",
            "16000",
            "-ac",
            "1",
            wav_file
        ]
        
    try:
        print(params)
        rs = _run_api_step(tool.runffmpeg, params)
        if rs != 'ok':
            return jsonify({"error": rs}),500
    except Exception as e:
        print(e)
        return jsonify({"error": str(e)}),500

    try:
        res = _run_api_step(
            _api_process, model_name=model, wav_file=wav_file, language=language,
            response_format=response_format, prompt=prompt,
        )
        if response_format=='srt':
            return Response(res,mimetype='text/plain')
        
        if response_format =='text':
            res={"text":res}            
        return jsonify(res)
    except Exception as e:
        return jsonify({"error":str(e)}),500

# 原api接口，保留兼容
@app.route('/api',methods=['GET','POST'])
def api():
    with _api_directory() as directory:
        return _legacy_api(directory)


def _legacy_api(directory):
    try:
        # 获取上传的文件
        audio_file = request.files['file']
        model_name = request.form.get("model", "").strip()
        if not model_name:
            return jsonify({"code": 1, "msg": "请指定模型名称 / The model field is required"})
        language = request.form.get("language")
        response_format = request.form.get("response_format",'srt')

        basename = os.path.basename(audio_file.filename)
        if api_pool is not None:
            # 并发转码时，另一个同名上传不能覆盖正在读取的文件。
            basename = uuid.uuid4().hex + os.path.splitext(basename)[1]
        video_file = os.path.join(directory, basename)
        audio_file.save(video_file)
        
        wav_file = os.path.join(directory, f'{basename}-{time.time()}.wav')
        params = [
            "-i",
            video_file,
            "-ar",
            "16000",
            "-ac",
            "1",
            wav_file
        ]
        
        try:
            print(params)
            rs = _run_api_step(tool.runffmpeg, params)
            if rs != 'ok':
                return jsonify({"code": 1, "msg": rs})
        except Exception as e:
            print(e)
            return jsonify({"code": 1, "msg": str(e)})
        
        raw_subtitles = _run_api_step(
            _api_process, model_name=model_name, wav_file=wav_file, language=language,
            response_format=response_format, prompt=request.form.get("prompt"),
        )
        # _api_process already returns the correct format (string for text/srt, list for json)
        # No need to join again - it's already processed
        return jsonify({"code": 0, "msg": 'ok', "data": raw_subtitles})
    except Exception as e:
        print(e)
        app.logger.error(f'[api]error: {e}')
        return jsonify({'code': 2, 'msg': str(e)})

# api接口调用
def _api_process(model_name,wav_file,language=None,response_format="text",prompt=None):
    try:
        sets=cfg.parse_ini()
        model = _load_model(model_name, sets)
    except Exception as e:
        raise
        
    limits = SubtitleLimits.from_settings(sets, response_format)
    ignored = tool.ignored_segments()
    segments,info = model.transcribe(
        wav_file, 
        **tool.hotword_options(),
        beam_size=sets.get('beam_size'),
        best_of=sets.get('best_of'),
        temperature=0 if sets.get('temperature')==0 else [0.0,0.2,0.4,0.6,0.8,1.0],
        condition_on_previous_text=sets.get('condition_on_previous_text'),
        **tool.language_options(model, language, prompt, sets),
        **limits.options()
    )
    raw_subtitles = []
    for segment in limits.cues(segments):
        start = segment.start * 1000
        end = segment.end * 1000
        startTime = tool.ms_to_time_string(ms=start)
        endTime = tool.ms_to_time_string(ms=end)
        text = _segment_text(segment.text)
        if not text or text in ignored:
            continue
        if response_format == 'json':
            # 原语言字幕
            raw_subtitles.append(
                {"line": len(raw_subtitles) + 1, "start_time": startTime, "end_time": endTime, "text": text})
        elif response_format == 'text':
            raw_subtitles.append(_plain_text_line(text, sets))
        else:
            raw_subtitles.append(f'{len(raw_subtitles) + 1}\n{startTime} --> {endTime}\n{text}\n')
    
    # Handle empty results - ensure raw_subtitles is always defined
    if response_format != 'json':
        # Convert list to string, or return empty string if no valid segments
        raw_subtitles = "\n".join(raw_subtitles) if raw_subtitles else ""
    # For json format, return empty list if no valid segments
    return raw_subtitles
    
@app.route('/checkupdate', methods=['GET', 'POST'])
def checkupdate():
    return jsonify({'code': 0, "msg": cfg.updatetips})


if __name__ == '__main__':
    http_server = None
    try:
        workers = cfg.sets.get("api_workers", 1)
        if type(workers) is int and workers > 1:
            api_pool = ThreadPool(workers)
        if not cfg.sets.get("local_models_only"):
            threading.Thread(target=tool.checkupdate).start()
        threading.Thread(target=shibie).start()
        try:
            if cfg.devtype=='cpu':
                print('\n如果设备使用英伟达显卡并且CUDA环境已正确安装，可修改set.ini中\ndevtype=cpu 为 devtype=cuda, 然后重新启动以加快识别速度\n')
            host = cfg.web_address.split(':')
            http_server = WSGIServer((host[0], int(host[1])), app, handler_class=CustomRequestHandler)
            if cfg.sets.get('open_browser', True):
                threading.Thread(target=tool.openweb, args=(cfg.web_address,)).start()
            http_server.serve_forever()
        finally:
            if http_server:
                http_server.stop()
    except Exception as e:
        if http_server:
            http_server.stop()
        print("error:" + str(e))
        app.logger.error(f"[app]start error:{str(e)}")
    finally:
        if api_pool is not None:
            api_pool.kill()
