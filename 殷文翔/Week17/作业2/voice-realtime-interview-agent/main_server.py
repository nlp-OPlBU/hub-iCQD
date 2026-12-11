#!/usr/bin/env python3
"""语音模拟面试服务入口。

启动 FastAPI/ASGI 服务，并托管静态页面与面试 API。面试准备阶段由大模型
生成面试方案；通话结束后，/api/extract 通过 JEV 先判断逐题回答状态，再统一评分。
"""
import argparse
from pathlib import Path

import uvicorn

from router.app import create_app


def main():
    """读取监听与静态目录配置，并启动 ASGI 服务。"""
    parser = argparse.ArgumentParser(description="Simplified Seeduplex single-page voice app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--static-dir", default=str(Path(__file__).with_name("static")))
    args = parser.parse_args()
    app = create_app(args.static_dir)
    print(f"Serving at http://{args.host}:{args.port}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
