# idphoto-skill · 证件照生成技能

用自然语言说清楚「多大、什么底色、要不要排版」，调用 [photo.5slive.com](https://photo.5slive.com) 的接口出一套证件照：抠图、换底、裁切、六寸排版、指定 KB 导出。

技能只做撮合调用，图像算法在服务端（HivisionIDPhotos + 自建 API）。不想用命令行，直接打开 **https://photo.5slive.com** 上传照片点「生成证件照」即可，结果完全一致。照片只上传到自己的服务器处理，不经过第三方。

## 效果样例

源图取自公有领域的白宫官方肖像（`samples/source.jpg`，910×1137）：

| 原图 | 一寸蓝底 295×413 | 二寸白底 413×626 |
| --- | --- | --- |
| ![原图](samples/source.jpg) | ![一寸蓝底](samples/one-inch-blue.png) | ![二寸白底](samples/two-inch-white.png) |

一寸红底 + 六寸排版（1795×1205，带裁剪线，可直接冲印）：

![六寸排版](samples/layout-six-inch.png)

## 快速开始

只依赖 Python 3.9+ 标准库，不需要安装任何包：

```bash
git clone https://github.com/liuzhuogood/idphoto-skill.git
cd idphoto-skill

# 一寸蓝底：标准照 + 高清照
python3 scripts/idphoto.py --photo samples/source.jpg --spec 一寸 --color 蓝色

# 二寸白底 + 六寸排版
python3 scripts/idphoto.py --photo photo.jpg --spec 二寸 --color 白色 --layout --out ~/Desktop/证件照

# 报名系统：一寸红底、不超过 50KB
python3 scripts/idphoto.py --photo photo.jpg --spec 一寸 --color 红色 --no-hd --kb 50
```

输出示例：

```
完成：一寸 蓝色底，2 个文件，耗时 12.8s
  标准：/Users/me/证件照/证件照_一寸_蓝色底_标准.png 295x413
  高清：/Users/me/证件照/证件照_一寸_蓝色底_高清.png 600x841
```

## 参数

| 参数 | 说明 | 默认 |
| --- | --- | --- |
| `--photo` | 必填，本地路径或 http(s) 链接 | — |
| `--spec` | 规格名称，见下表 | `一寸` |
| `--width` `--height` | 自定义像素尺寸 | — |
| `--mm` | 自定义毫米尺寸，如 `25x35`，配合 `--dpi` | — |
| `--color` | 底色名称或十六进制色值 | `蓝色` |
| `--no-hd` | 不生成高清照 | 生成 |
| `--layout` | 额外生成六寸排版照 | 不生成 |
| `--kb` | 额外导出限定大小的 JPG | 不导出 |
| `--jpg` | 额外导出 JPG（不限大小） | 不导出 |
| `--matting` | 抠图精度：快速 / 标准 / 精细 / 最精细 | `快速` |
| `--dpi` | 输出 DPI | `300` |
| `--brightness` `--contrast` `--saturation` `--sharpen` | 美颜参数 | `0` |
| `--out` | 输出目录 | `./证件照` |
| `--api` | 服务地址 | `https://photo.5slive.com/api` |
| `--json` | 输出机器可读结果 | 否 |

### 规格

一寸、二寸、小一寸、小二寸、大一寸、大二寸、五寸、教师资格证、国家公务员考试、初级会计考试、英语四六级考试、计算机等级考试、研究生考试、社保卡、电子驾驶证、美国签证、日本签证、韩国签证。

### 底色

| 名称 | 色值 | 名称 | 色值 |
| --- | --- | --- | --- |
| 蓝色 | `#628bce` | 白色 | `#ffffff` |
| 红色 | `#d74532` | 深蓝 | `#4b6190` |
| 浅灰 | `#f2f0f0` | 黑色 | `#000000` |

## 输出与退出码

- 标准照按规格像素输出，高清照约 2 倍像素，六寸排版 1795×1205（300dpi）。
- 文件名形如 `证件照_二寸_白色底_标准.png`；`--kb` 产出 `证件照_一寸_红色底_标准50KB.jpg`。
- 退出码：`0` 成功、`2` 没有检测到单张正脸、`3` 服务不可用或参数被拒。

## 作为技能使用

`SKILL.md` 是给 AI 助手看的说明：怎么用自然语言追问照片、规格、底色、高清、排版、KB，再映射成上面的命令。把它放进你的技能目录（例如 `~/.pi/agent/skills/` 或项目内的 `.agents/skills/`）即可被触发。

## 许可

脚本与说明为 MIT。`samples/source.jpg` 为公有领域白宫官方肖像，仅作演示。
