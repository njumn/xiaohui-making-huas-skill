# 一弧成徽 · emblem-trace

把湖南文理学院《一弧见文理》的制作经验整理成 Codex Skill。用同一组坐标跨镜头描线，让风景里的边缘逐渐拼成徽章。

## 安装

下载仓库并解压，将包含 SKILL.md 的目录改名为 emblem-trace，放到 ~/.codex/skills/ 下，重启 Codex。使用渲染器前，在技能目录执行下面的命令。需要 Python 3.10+ 和 FFmpeg。

```sh
python -m pip install -r requirements.txt
python scripts/demo.py demo
python scripts/trace.py demo/plan.json preview.png --at 1.8
python scripts/trace.py demo/plan.json film.mp4
```

## 在 Codex 中使用

> $emblem-trace 用我上传的校徽和照片设计一条 45 秒竖屏片。先给我难匹配部位的叠线候选图。换景时已画部分不动，结尾保留校徽。

[44 秒案例](references/huas.md) · [分镜参数和导出](references/render.md)

示例生成三张原创几何底图，演示连续描线与换景。仓库不包含学校照片、校徽原件、参考视频和配乐。请使用有权使用的素材。
