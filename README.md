<div align="center">

**中文简体** | [English](./docs/en/README_EN.md)

</div>

---

<div align="center">

[👑 捐助本项目](https://pyvideotrans.com/about)

</div>

---


# 语音识别转文字工具

这是一个离线运行的本地语音识别转文字工具，基于 fast-whipser 开源模型，可将视频/音频中的人类声音识别并转为文字，可输出json格式、srt字幕带时间戳格式、纯文字格式。可用于自行部署后替代 openai 的语音识别接口或百度语音识别等，准确率基本等同openai官方api接口。


fast-whisper 开源模型有 tiny/base/small/medium/large-v3, 内置 tiny 模型，tiny->large-v3识别效果越来越好，但所需计算机资源也更多，根据需要可自行下载后解压到 models 目录下即可。

识别中文请选多语言模型，例如 `small` 或 `large-v3`，并把发音语言设为中文。默认列表里的 [`distil-whisper-large-v2`](https://huggingface.co/distil-whisper/distil-large-v2) 和 [`distil-whisper-large-v3`](https://huggingface.co/distil-whisper/distil-large-v3) 虽然没有 `.en` 后缀，官方模型也只支持英语。



# 视频演示


https://github.com/jianchang512/stt/assets/3378335/d716acb6-c20c-4174-9620-f574a7ff095d


![image](https://github.com/jianchang512/stt/assets/3378335/0f724ff1-21b3-4960-b6ba-5aa994ea414c)




# 预编译Win版使用方法/Linux和Mac源码部署

1. [点击此处打开Releases页面下载](https://github.com/jianchang512/stt/releases)预编译文件

2. 下载后解压到某处，比如 E:/stt

3. 双击 start.exe ，等待自动打开浏览器窗口即可

4. 点击页面中的上传区域，在弹窗中找到想识别的音频或视频文件，或直接拖拽音频视频文件到上传区域，然后选择发生语言、文本输出格式、所用模型，点击“立即开始识别”，稍等片刻，底部文本框中会以所选格式显示识别结果

5. 默认使用 CPU。如果已为 NVIDIA 显卡配置好 CUDA，请打开解压目录中的 `set.ini`（如 `E:/stt/set.ini`），将 `devtype=cpu` 改为 `devtype=cuda`，保存后重启 `start.exe`。

   也可以在网页的「识别设备」里选 CPU 或 CUDA。点击「立即识别」后，同一浏览器会为这个地址记住选择。选「默认」可恢复跟随 `set.ini` 的 `devtype`。网页选择只影响新提交的网页任务，不改配置文件和两个 API 的设置。使用 CUDA 前仍需配置好 NVIDIA 运行环境。


# Docker 部署（CPU）

在仓库根目录构建并在本机启动。容器包含 FFmpeg 和 ffprobe，模型保存在单独的卷中。

```bash
docker build -t stt-local .
docker run --rm --name stt-local --cpus=2 -p 127.0.0.1:9977:9977 -v stt-models:/opt/stt/models stt-local
```

用浏览器打开 [本机页面](http://127.0.0.1:9977/)。首次使用未缓存的模型时需要联网下载，建议先选 tiny。结束时按 Ctrl+C，或另开终端执行 `docker stop stt-local`。同名模型卷可供下次启动复用。

镜像以普通用户运行，构建时复制项目中的 `set.ini` 并在镜像内设置 CPU、监听地址和关闭自动打开浏览器。修改其他设置后请重新构建。请检查自己的配置内容，避免发布包含私人提示词的镜像。模型、个人词表和上传目录不进入构建上下文。

# 源码部署(Linux/Mac/Window)

0. 要求 python 3.9->3.11

1. 创建空目录，比如 E:/stt, 在这个目录下打开 cmd 窗口，方法是地址栏中输入 `cmd`, 然后回车。

	使用git拉取源码到当前目录 ` git clone git@github.com:jianchang512/stt.git . `

2. 创建虚拟环境 `python -m venv venv`

3. 激活环境，win下命令 `%cd%/venv/scripts/activate`，linux和Mac下命令 `source ./venv/bin/activate`

4. 安装依赖 `python -m pip install -r requirements.txt`。在当前虚拟环境执行 `python -m pip check`，再用 `python -c "import faster_whisper, onnxruntime"` 确认识别和默认开启的 VAD 依赖都能导入。请勿跳过依赖安装。CPU 识别无需安装 PyTorch。

5. win下解压 ffmpeg.7z，将其中的`ffmpeg.exe`和`ffprobe.exe`放在项目目录下, linux和mac 自行搜索 如何安装ffmpeg

6. [下载模型压缩包](https://github.com/jianchang512/stt/releases/tag/0.0)，根据需要下载模型，下载后将压缩包里的文件夹放到项目根目录的 models 文件夹内

   **离线模型**。例如要使用 `tiny.en`，将完整的 faster-whisper（CTranslate2）模型文件夹放到 `models/tiny.en/`。`model.bin`、`config.json`、`tokenizer.json` 直接位于此目录内，同时保留原模型的词表和其他文件。不要只复制指向其他缓存文件的链接，也不要给其他格式的权重改名。可以先检查这三个文件是否存在且大小非零，这项检查不能发现所有损坏情况。

   网页和两个转录接口会优先查找同名目录。API 传 `model=tiny.en`，网页在 `set.ini` 的 `model_list` 中列出要使用的名字，单个名字也可以。已有的 Hugging Face 缓存保持原有层次，包括 `refs`、`snapshots` 和 `blobs`。没有同名目录时，先检查已有的缓存快照。

   **自动下载**。需要下载内置的公开模型时，先用短超时检查 `https://huggingface.co`。无法连接时本次下载使用 `https://hf-mirror.com`，不会向镜像发送 Hugging Face 令牌。镜像由第三方运营。若只想使用指定站点，请在启动前设置 `HF_ENDPOINT`，例如 `https://huggingface.co`。自定义 `owner/repo` 不自动切换镜像。也可以从上面的 GitHub Releases 手动下载。

   若电脑不能联网，先准备好模型，将 `local_models_only=true` 写入 `set.ini` 后重启。此时只读取本地目录或已缓存的快照，并跳过启动时的更新检查。找不到模型时请检查名称和目录层次。

7. 执行  `python  start.py `，等待自动打开本地浏览器窗口。

   如果只需要启动服务，在 `set.ini` 中设置 `open_browser=false` 后重启。仍可手动访问 `web_address` 配置的地址。默认值为 `true`。


## 纯文字行末标点

在 `set.ini` 中设置 `text_line_punctuation=。` 后重启。网页和两个 API 选择纯文字（`text`）时，如果一行以汉字、字母或数字结尾，就补上指定的标点。例如「明天出发」会变成「明天出发。」，「几点出发？」保持原样。

可选 `。`、`.`、`，` 或 `,`，留空时保留模型原文。此选项按识别片段逐行处理，不判断语义或补充句中标点，不影响 SRT 和 JSON。

## 可选的字幕切分

网页和两个 API 的 SRT、JSON 输出共用 `set.ini` 设置。例如把以下几项设好并重启，再选择 SRT 输出：

```ini
max_subtitle_chars=28
max_subtitle_seconds=10
subtitle_gap_ms=800
```

每条字幕以 28 个字符、10 秒为目标，词间停顿达到 800 毫秒时也另起一条。三项各自设为 0 即关闭，默认全部关闭。任一项开启后，程序会请求模型返回逐词时间戳，可能增加识别耗时。纯文字输出不受影响。

只在模型给出的词边界上切分，单个词过长时保留完整词。缺少可靠词时间或词与原文不一致时保留原段，不按字数估算时间。模型的时间戳本身仍可能有偏差。

# Api接口

接口地址: http://127.0.0.1:9977/api

请求方法: POST

请求参数:

    language: 语言代码:可选如下

    >
    > 中文：zh
    > 英语：en
    > 法语：fr
    > 德语：de
    > 日语：ja
    > 韩语：ko
    > 俄语：ru
    > 西班牙语：es
    > 泰国语：th
    > 意大利语：it
    > 葡萄牙语：pt
    > 越南语：vi
    > 阿拉伯语：ar
    > 土耳其语：tr
    > 罗马尼亚语：ro
    > 粤语：yue（需使用支持粤语的多语言模型，如 large-v3）
    > 多语言（分段检测）：multi

    录音中有分段的中文、英文等多种语言时，可选「多语言（分段检测）」。
    网页可设置 `default_language=multi`，两个转录接口都可传 `language=multi`。
    请选择多语言模型（例如 `tiny`，不要选 `tiny.en`），并使用支持
    `multilingual` 的 faster-whisper 版本。此模式在各音频窗口重新检测语言，
    不自动添加默认中文提示词，仍可通过 `/api` 或 `/v1/audio/transcriptions` 传入自己的 `prompt`。
    为避免静音过滤将两种语言拼进同一检测窗口，`multi` 模式不启用 VAD。
    长停顿较多时可能耗时更长。短句和同一句内的语种切换仍可能识别错误。
    已有 `auto` 和固定语言选项继续使用原来的 VAD 设置。
    >

    model: 模型名称，可选如下
    >
    > base 对应于 models/models--Systran--faster-whisper-base
    > small 对应于 models/models--Systran--faster-whisper-small
    > medium 对应于 models/models--Systran--faster-whisper-medium
    > large-v3 对应于 models/models--Systran--faster-whisper-large-v3
    >

    response_format: 返回的字幕格式，可选 text|json|srt

    file: 音视频文件，二进制上传

可选的表单参数 `cleanup=true`（也可用 `1`）适用于 `/api` 和 `/v1/audio/transcriptions`。开启时，上传的原文件和转换后的 WAV 存在本次请求独立的系统临时目录中。正常返回、转换失败或识别报错后均会清理该目录。未传或设为 `false` 时保持原有保存方式。

这个选项不会删除以前的文件或网页排队任务。进程被强制终止时临时目录可能残留。

### API 并发

默认 `api_workers=1` 保持原来的处理方式。如需同时处理多个 API 请求，可在 `set.ini` 设置 `api_workers=2` 后重启服务。`/api` 和 `/v1/audio/transcriptions` 共用两个工作线程，同时运行的转码和识别步骤合计最多两个。每个请求仍等待自己的结果，网页识别队列仍串行处理。

并发模式下，`/api` 会给上传文件分配独立文件名，避免同名文件互相覆盖。`cleanup=true` 仍只清理当前请求。每次识别会单独加载模型，请先准备好本地模型，从小并发量开始，根据内存和显存占用调整。资源不足时改回 `1`。

### 批量上传和长音频

网页可以一次选择多个文件，上传完成后点击「立即开始识别」。`/api` 每次接收一个文件。
先启动本地服务，在项目目录另开终端。示例客户端会依次提交每个文件，逐个打印文件名和结果。

```bash
python test.py "第一段.wav" "第二段.mp3" --model base --language zh --read-timeout 3600
```

长音频的转录时间可能超过示例默认的 600 秒。`--read-timeout 3600` 允许客户端等待响应数据的间隔最长为 3600 秒，连接超时仍为 10 秒。
收到读取超时不代表服务器停止了转录。示例遇到失败时停止，不会自动重复上传。检查服务端日志后再决定是否重试。

在自己的 Python 代码中可用 `timeout=(连接超时, 读取超时)`。

```python
import requests

data = {"language": "zh", "model": "base", "response_format": "json"}
with open("第一段.wav", "rb") as audio:
    response = requests.post(
        "http://127.0.0.1:9977/api", data=data, files={"file": audio}, timeout=(10, 3600)
    )
response.raise_for_status()
print(response.json())
```

### 在浏览器里用 JavaScript 调用 /api

启动服务后，把下面的代码保存为项目内的 `static/example.html`，从 `http://127.0.0.1:9977/static/example.html` 打开。若改过服务地址，请换成自己的地址。先准备好 `base` 模型，或改用已安装的模型。

```html
<meta charset="utf-8">
<input type="file" id="audio" accept="audio/*,video/*">
<pre id="result"></pre>
<script>
const input = document.querySelector("#audio");
const result = document.querySelector("#result");
input.onchange = async () => {
  const file = input.files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  form.append("model", "base");
  form.append("language", "zh");
  form.append("response_format", "text");
  form.append("cleanup", "true");
  input.disabled = true;
  result.textContent = "正在识别…";
  try {
    const response = await fetch("/api", { method: "POST", body: form });
    if (!response.ok) throw new Error("HTTP " + response.status);
    const reply = await response.json();
    if (reply.code !== 0) throw new Error(reply.msg);
    result.textContent = reply.data || "未识别到文字";
  } catch (error) {
    result.textContent = error.message;
  } finally {
    input.value = "";
    input.disabled = false;
  }
};
</script>
```

让浏览器为 `FormData` 生成带分隔符的 `Content-Type`。即使选择纯文字，`/api` 仍返回 JSON，文字在 `data` 里。看到临时文件只说明上传已开始，转码和识别结束后才会返回结果。

示例使用同源相对地址。直接双击 HTML 文件或从其他端口打开页面时，请检查浏览器开发者工具中的请求地址和跨域错误。`no-cors` 模式下脚本无法读取响应正文。

# 兼容 openai 语音转文字接口

示例代码
```
# openai兼容格式
from openai import OpenAI

client = OpenAI(api_key='123',base_url='http://127.0.0.1:9977/v1')
audio_file= open("/users/c1/videos/60.wav", "rb")

transcription = client.audio.transcriptions.create(
    model="tiny", 
    file=audio_file,
    response_format="text" # 支持 text 、srt 格式，json格式会返回srt字幕解析后的json数据
)

print(transcription.text)

```


## 可选的本地词表

在 `set.ini` 同一目录新建 UTF-8 编码的 `hotwords.txt`，每行写一个人名、术语或短语。例如：

```text
OpenCC
深中通道
New York
```

网页和两个 API 在每次识别开始前读取词表，无需重启。空行、以 `#` 开头的注释和重复行会被忽略。删除或清空文件即可停用。已有的 `initial_prompt_zh` 和请求中的 `prompt` 保持原样。

使用支持 `hotwords` 参数的 faster-whisper 版本（已测试 1.2.1）。这是给模型的提示，不能保证每次都识别正确。模型能接收的提示长度有限，请把重要的词放在前面。该文件对本服务的全部请求生效。

## 可选的识别片段过滤

如需隐藏单独成行的声音提示，可在 `set.ini` 同目录新建 UTF-8 编码的 `ignored_segments.txt`，每行写一条要跳过的完整文字。下面的列表会跳过两种提示。

```text
[掌声]
（笑声）
```

网页和两个 API 每次识别都会重新读取列表。只在片段文字完全匹配时跳过，区分大小写，忽略首尾空格、空行和以 `#` 开头的注释。例如「还有[掌声]」仍会保留。启用字幕切分或简繁转换时，以处理后的片段为准。纯文字的可选行末标点在过滤后添加。保留片段的时间戳不变，SRT 和 JSON 按顺序重新编号。

列表对所有请求生效，也会过滤碰巧相同的真实对白。请只添加确定要忽略的片段。清空或删除文件即可停用。

# CUDA 加速支持

**安装CUDA工具** [详细安装方法](https://juejin.cn/post/7318704408727519270)

如果你的电脑拥有 Nvidia 显卡，先升级显卡驱动到最新，然后去安装对应的 
   [CUDA Toolkit](https://developer.nvidia.com/cuda-downloads)  和  [cudnn for CUDA11.X](https://developer.nvidia.com/rdp/cudnn-archive)。
   
   安装完成成，按`Win + R`,输入 `cmd`然后回车，在弹出的窗口中输入`nvcc --version`,确认有版本信息显示，类似该图
   ![image](https://github.com/jianchang512/pyvideotrans/assets/3378335/e68de07f-4bb1-4fc9-bccd-8f841825915a)

   然后继续输入`nvidia-smi`,确认有输出信息，并且能看到cuda版本号，类似该图
   ![image](https://github.com/jianchang512/pyvideotrans/assets/3378335/71f1d7d3-07f9-4579-b310-39284734006b)

    可选的 `python testcuda.py` 只检查 PyTorch 的 CUDA 环境，需另行[安装 PyTorch](https://pytorch.org/get-started/locally/)。实际识别使用 CTranslate2，请按 [faster-whisper 的 GPU 依赖说明](https://github.com/SYSTRAN/faster-whisper#requirements) 检查运行环境。
    
    默认使用 cpu 运算，如果确定使用英伟达显卡，并且配置好了cuda环境，请修改 set.ini 中 `devtype=cpu`为 `devtype=cuda`,并重新启动，可使用cuda加速

# 注意事项

0. 如果没有英伟达显卡或未配置好CUDA环境，不要使用 large/large-v3 模型，可能导致内存耗尽死机
1. 中文在某些情况下会输出繁体字
2. 有时会遇到“cublasxx.dll不存在”的错误，此时需要下载 cuBLAS，然后将dll文件复制到系统目录下，[点击下载 cuBLAS](https://github.com/jianchang512/stt/releases/download/0.0/cuBLAS_win.7z)，解压后将里面的dll文件复制到 C:/Windows/System32下
3. 如果控制台出现"[W:onnxruntime:Default, onnxruntime_pybind_state.cc:1983 onnxruntime::python::CreateInferencePybindStateModule] Init provider bridge failed.", 可忽略，不影响使用
4. 默认使用 cpu 运算，如果确定使用英伟达显卡，并且配置好了cuda环境，请修改 set.ini 中 `devtype=cpu`为 `devtype=cuda`,并重新启动，可使用cuda加速



5. 尚未执行完毕就闪退

如果启用了cuda并且电脑已安装好了cuda环境，但没有手动安装配置过cudnn，那么会出现该问题，去安装和cuda匹配的cudnn。比如你安装了cuda12.3，那么就需要下载cudnn for cuda12.x压缩包，然后解压后里面的3个文件夹复制到cuda安装目录下。具体教程参考 https://juejin.cn/post/7318704408727519270

如果cudnn按照教程安装好了仍闪退，那么极大概率是GPU显存不足，可以改为使用 medium模型，显存不足8G时，尽量避免使用largev-3模型，尤其是视频大于20M时，否则可能显存不足而崩溃

# 相关联项目

[视频翻译配音工具:翻译字幕并配音](https://github.com/jianchang512/pyvideotrans)

[声音克隆工具:用任意音色合成语音](https://github.com/jianchang512/clone-voice)

[人声背景乐分离:极简的人声和背景音乐分离工具，本地化网页操作](https://github.com/jianchang512/vocal-separate)

# 致谢

本项目主要依赖的其他项目

1. https://github.com/SYSTRAN/faster-whisper
2. https://github.com/pallets/flask
3. https://ffmpeg.org/
4. https://layui.dev

