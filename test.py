"""本机 /api 示例。逐个上传文件，等待每次转录完成再发送下一个。"""
import argparse
import math
from pathlib import Path

import requests


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+", help="一个或多个音频或视频文件")
    parser.add_argument("--model", default="base")
    parser.add_argument("--language", default="zh")
    parser.add_argument("--read-timeout", type=float, default=600, help="等待读取响应的秒数，默认 600")
    args = parser.parse_args(argv)
    if not math.isfinite(args.read_timeout) or args.read_timeout <= 0:
        parser.error("--read-timeout 必须是正数")

    data = {"language": args.language, "model": args.model, "response_format": "json"}
    for path in args.files:
        try:
            with path.open("rb") as audio:
                response = requests.post(
                    "http://127.0.0.1:9977/api", data=data, files={"file": audio},
                    timeout=(10, args.read_timeout),
                )
            response.raise_for_status()
            result = response.json()
        except requests.ReadTimeout:
            parser.exit(1, f"{path} 等待响应超时，服务端可能仍在识别。请先检查服务端，再按需增大 --read-timeout。\n")
        except (OSError, ValueError) as error:
            parser.exit(1, f"{path} 请求失败：{error}\n")
        if not isinstance(result, dict) or "code" not in result or (result["code"] == 0 and "data" not in result):
            parser.exit(1, f"{path} 服务端响应格式不符合 /api 约定。\n")
        if result["code"] != 0:
            parser.exit(1, f"{path} 识别失败：{result.get('msg')}\n")
        print(path, result["data"], flush=True)


if __name__ == "__main__":
    main()
