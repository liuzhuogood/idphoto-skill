#!/usr/bin/env python3
"""证件照生成 CLI —— 撮合调用 https://photo.5slive.com 的接口能力。

流程：/idphoto（抠图裁切）→ /add_background（换底色）→
      /generate_layout_photos（六寸排版）→ /set_kb（限定文件大小，输出 JPG）

只依赖 Python 标准库，不依赖 PIL / requests。
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

DEFAULT_API = "https://photo.5slive.com/api"
TIMEOUT = 300

SPECS = {
    "一寸": (413, 295),
    "二寸": (626, 413),
    "小一寸": (378, 260),
    "小二寸": (531, 413),
    "大一寸": (567, 390),
    "大二寸": (626, 413),
    "五寸": (1499, 1050),
    "教师资格证": (413, 295),
    "国家公务员考试": (413, 295),
    "初级会计考试": (413, 295),
    "英语四六级考试": (192, 144),
    "计算机等级考试": (567, 390),
    "研究生考试": (709, 531),
    "社保卡": (441, 358),
    "电子驾驶证": (378, 260),
    "美国签证": (600, 600),
    "日本签证": (413, 295),
    "韩国签证": (531, 413),
}

COLORS = {
    "蓝色": "628bce",
    "蓝底": "628bce",
    "白色": "ffffff",
    "白底": "ffffff",
    "红色": "d74532",
    "红底": "d74532",
    "深蓝": "4b6190",
    "浅灰": "f2f0f0",
    "灰色": "f2f0f0",
    "黑色": "000000",
}

COLOR_CODES = {
    "628bce": "蓝色",
    "ffffff": "白色",
    "d74532": "红色",
    "4b6190": "深蓝",
    "f2f0f0": "浅灰",
    "000000": "黑色",
}

MATTING_MODELS = {
    "快速": "hivision_modnet",
    "标准": "modnet_photographic_portrait_matting",
    "精细": "rmbg-1.4",
    "最精细": "birefnet-v1-lite",
}


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def build_multipart(fields: dict[str, str], files: dict[str, tuple[str, bytes, str]]) -> tuple[bytes, str]:
    boundary = "----idphoto" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    for name, (filename, data, content_type) in files.items():
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n".encode()
        )
        chunks.append(data)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def post(api: str, path: str, fields: dict[str, str], files: dict[str, tuple[str, bytes, str]] | None = None) -> dict:
    body, content_type = build_multipart(fields, files or {})
    request = urllib.request.Request(
        api.rstrip("/") + path,
        data=body,
        headers={"Content-Type": content_type, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            payload = json.loads(error.read())
            detail = payload.get("detail") if isinstance(payload.get("detail"), str) else json.dumps(payload, ensure_ascii=False)
        except Exception:  # noqa: BLE001 - 响应体不一定是 JSON
            detail = ""
        if "maximum size" in detail or error.code == 413:
            raise RuntimeError("上传内容超出服务端限制，请换一张更小的照片") from error
        raise RuntimeError(f"接口 {path} 返回 {error.code}：{detail or '无详情'}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"无法连接证件照服务（{api}）：{error.reason}") from error


def data_url_bytes(data_url: str) -> bytes:
    import base64

    payload = data_url.split(",", 1)[1] if "," in data_url else data_url
    return base64.b64decode(payload)


def image_ext(data: bytes) -> str:
    if data.startswith(b"\xff\xd8"):
        return "jpg"
    if data.startswith(b"\x89PNG"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "png"


def png_size(data: bytes) -> tuple[int, int] | None:
    if not data.startswith(b"\x89PNG") or len(data) < 24:
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    if not data.startswith(b"\xff\xd8"):
        return None
    index = 2
    while index + 9 < len(data):
        if data[index] != 0xFF:
            index += 1
            continue
        marker = data[index + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            height, width = struct.unpack(">HH", data[index + 5 : index + 9])
            return width, height
        index += 2 + struct.unpack(">H", data[index + 2 : index + 4])[0]
    return None


def image_size(data: bytes) -> tuple[int, int] | None:
    return png_size(data) or jpeg_size(data)


def normalize_color(value: str) -> tuple[str, str]:
    name = value.strip()
    if name in COLORS:
        code = COLORS[name]
        return COLOR_CODES.get(code, code.upper()), code
    hex_value = name.lstrip("#").lower()
    if len(hex_value) == 6 and all(char in "0123456789abcdef" for char in hex_value):
        return COLOR_CODES.get(hex_value, hex_value.upper()), hex_value
    choices = "、".join(sorted(COLOR_CODES.values()))
    raise SystemExit(f"无法识别的底色：{value}（可用：{choices} 或 6 位十六进制）")


def load_photo(source: str) -> tuple[str, bytes, str]:
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=60) as response:
            data = response.read()
        filename = os.path.basename(urllib.parse.urlparse(source).path) or "photo.jpg"
        content_type = response.headers.get_content_type() or "image/jpeg"
        return filename, data, content_type
    path = os.path.expanduser(source)
    if not os.path.isfile(path):
        raise SystemExit(f"照片不存在：{path}")
    with open(path, "rb") as handle:
        data = handle.read()
    content_type = mimetypes.guess_type(path)[0] or "image/jpeg"
    return os.path.basename(path), data, content_type


def parse_size(args: argparse.Namespace) -> tuple[str, int, int]:
    if args.width and args.height:
        return args.label or f"{args.width}x{args.height}", args.height, args.width
    if args.mm:
        try:
            width_mm, height_mm = (float(part) for part in args.mm.lower().replace("*", "x").split("x"))
        except ValueError as error:
            raise SystemExit("--mm 写法应为 25x35（宽x高，毫米）") from error
        width = round(width_mm / 25.4 * args.dpi)
        height = round(height_mm / 25.4 * args.dpi)
        return args.label or f"{width_mm:g}x{height_mm:g}mm", height, width
    if args.spec in SPECS:
        height, width = SPECS[args.spec]
        return args.spec, height, width
    raise SystemExit(f"未知规格：{args.spec}（可用：{'、'.join(SPECS)}，或用 --width/--height、--mm）")


def main() -> int:
    parser = argparse.ArgumentParser(description="自然语言证件照生成的命令行实现，调用 photo.5slive.com 接口")
    parser.add_argument("--photo", required=True, help="照片路径或 http(s) 地址")
    parser.add_argument("--spec", default="一寸", help="规格名称，默认一寸")
    parser.add_argument("--width", type=int, help="自定义宽度（像素）")
    parser.add_argument("--height", type=int, help="自定义高度（像素）")
    parser.add_argument("--mm", help="自定义物理尺寸，例如 25x35（毫米），配合 --dpi")
    parser.add_argument("--label", help="自定义尺寸的展示名")
    parser.add_argument("--color", default="蓝色", help="底色名称或十六进制，默认蓝色")
    parser.add_argument("--matting", default="快速", help="抠图精度：快速 / 标准 / 精细 / 最精细")
    parser.add_argument("--dpi", type=int, default=300, help="输出 DPI，默认 300")
    parser.add_argument("--no-hd", action="store_true", help="不生成高清照")
    parser.add_argument("--layout", action="store_true", help="额外生成六寸排版照")
    parser.add_argument("--kb", type=int, help="额外输出限定大小的 JPG（单位 KB）")
    parser.add_argument("--jpg", action="store_true", help="额外输出 JPG 版本")
    parser.add_argument("--brightness", type=float, default=0, help="亮度，-5 到 25")
    parser.add_argument("--contrast", type=float, default=0, help="对比度，-10 到 50")
    parser.add_argument("--saturation", type=float, default=0, help="饱和度，-10 到 50")
    parser.add_argument("--sharpen", type=float, default=0, help="锐化，0 到 5")
    parser.add_argument("--out", default="./证件照", help="输出目录，默认 ./证件照")
    parser.add_argument("--api", default=DEFAULT_API, help=f"服务地址，默认 {DEFAULT_API}")
    parser.add_argument("--json", action="store_true", help="输出机器可读的 JSON 结果")
    args = parser.parse_args()

    color_label, color_hex = normalize_color(args.color)
    size_label, height, width = parse_size(args)
    matting = MATTING_MODELS.get(args.matting, args.matting)

    started = time.time()
    log(f"读取照片：{args.photo}")
    filename, photo_bytes, content_type = load_photo(args.photo)

    log(f"抠图裁切：{size_label} {width}x{height}，抠图模型 {matting}")
    result = post(
        args.api,
        "/idphoto",
        {
            "height": str(height),
            "width": str(width),
            "human_matting_model": matting,
            "face_detect_model": "mtcnn",
            "hd": "false" if args.no_hd else "true",
            "dpi": str(args.dpi),
            "brightness_strength": str(args.brightness),
            "contrast_strength": str(args.contrast),
            "saturation_strength": str(args.saturation),
            "sharpen_strength": str(args.sharpen),
        },
        {"input_image": (filename, photo_bytes, content_type)},
    )
    if not result.get("status") or not result.get("image_base64_standard"):
        log("没有检测到清晰的正脸，请换一张正脸、光线均匀的照片")
        return 2

    out_dir = os.path.expanduser(args.out)
    os.makedirs(out_dir, exist_ok=True)
    saved: list[dict] = []

    def save(data_url: str, suffix: str) -> bytes:
        data = data_url_bytes(data_url)
        extension = image_ext(data)
        path = os.path.join(out_dir, f"证件照_{size_label}_{color_label}底_{suffix}.{extension}")
        with open(path, "wb") as handle:
            handle.write(data)
        size = image_size(data)
        saved.append(
            {
                "kind": suffix,
                "path": path,
                "bytes": len(data),
                "width": size[0] if size else None,
                "height": size[1] if size else None,
                "format": extension,
            }
        )
        log(f"已保存 {suffix}：{path}（{os.path.getsize(path) / 1024:.0f} KB）")
        return data

    def add_background(image_base64: str) -> str:
        response = post(
            args.api,
            "/add_background",
            {"input_image_base64": image_base64, "color": color_hex, "dpi": str(args.dpi)},
        )
        if not response.get("status") or not response.get("image_base64"):
            raise RuntimeError("换底色失败，服务未返回图片")
        return response["image_base64"]

    log(f"换底色：{color_label}")
    standard = add_background(result["image_base64_standard"])
    standard_bytes = save(standard, "标准")

    hd_bytes = None
    if not args.no_hd and result.get("image_base64_hd"):
        hd_bytes = save(add_background(result["image_base64_hd"]), "高清")

    if args.layout:
        log("生成六寸排版照")
        layout_source = result["image_base64_hd"] if hd_bytes else result["image_base64_standard"]
        layout_color_source = add_background(layout_source)
        response = post(
            args.api,
            "/generate_layout_photos",
            {
                "input_image_base64": layout_color_source,
                "height": str(height),
                "width": str(width),
                "dpi": str(args.dpi),
            },
        )
        if response.get("status") and response.get("image_base64"):
            save(response["image_base64"], "六寸排版")
        else:
            log("六寸排版生成失败，已跳过")

    if args.kb or args.jpg:
        target_kb = args.kb or 2000
        log(f"导出 JPG（目标 {target_kb} KB）")
        import base64

        response = post(
            args.api,
            "/set_kb",
            {
                "input_image_base64": "data:image/png;base64," + base64.b64encode(standard_bytes).decode(),
                "kb": str(target_kb),
                "dpi": str(args.dpi),
            },
        )
        if response.get("status") and response.get("image_base64"):
            save(response["image_base64"], f"标准{target_kb}KB")

    summary = {
        "spec": size_label,
        "width": width,
        "height": height,
        "color": color_label,
        "color_hex": color_hex,
        "dpi": args.dpi,
        "files": saved,
        "elapsed_seconds": round(time.time() - started, 1),
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"完成：{size_label} {color_label}底，{len(saved)} 个文件，耗时 {summary['elapsed_seconds']}s")
        for item in saved:
            dims = f" {item['width']}x{item['height']}" if item["width"] else ""
            print(f"  {item['kind']}：{item['path']}{dims}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        log(f"失败：{error}")
        sys.exit(3)
    except KeyboardInterrupt:
        sys.exit(130)
