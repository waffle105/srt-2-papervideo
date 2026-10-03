# 运行、预览、导出与分享

Python 3.10+，依赖 numpy、opencv-python、Pillow、PyAV。PyAV 编码 H.264/AAC，无需系统 FFmpeg。本技能不含模型，图像生成由当前会话工具提供。

```powershell
$env:PYTHONUTF8='1'
$env:PYTHONIOENCODING='utf-8'
python '<技能目录>\scripts\prepare_env.py'
```

创建或复用 `.venv`，缺依赖时下载，末行输出 `ENV_PY`。后续用该解释器，或其他已验证依赖的解释器，记为 `<ENV_PY>`。`--check` 只检查技能独立环境，不安装。ZIP 不含虚拟环境，接收者需首次准备环境。

```text
<ENV_PY> scripts/parse_srt.py <字幕.srt> --output <项目目录>/字幕解析.json
<ENV_PY> scripts/check_project.py <项目目录>
<ENV_PY> scripts/serve_preview.py <项目目录> --port 0 --url-file <项目目录>/预览地址.txt
<ENV_PY> scripts/render_video.py <项目目录> --verify-only
<ENV_PY> scripts/render_video.py <项目目录> --output <项目目录>/成片/剪纸视频.mp4 --width 1920 --fps 24
```

脚本路径按技能目录解析。中文文件直接 UTF-8 写入，不用 PowerShell 默认重定向产生 JSON。Windows 后台服务用 `Start-Process -WindowStyle Hidden`，记录进程号与日志。服务绑定 127.0.0.1，端口 0 自动选空闲端口，只停止本项目服务。

## 预览台

打开实际 `PREVIEW_URL`。通过 Python 合成器请求 960 宽 PNG，约每秒 12 次更新；忙时降低刷新率，不影响成片 24fps。支持单场景静音播放与字幕联动，听查用成片或原音轨。

调整表单后保存，按开始时间重排元素，同时间保持原相对顺序。检查成功提示后重新载入确认磁盘版本。保存校验坐标、时间、素材和字幕映射，冲突返回 409。不修改原台词、画布或场景时长。更换图片后刷新载入；临时缺失素材先修复。

## 编码与验收

默认 H.264/CRF18/fast、24fps、AAC 48kHz 立体声 192kbps、MP4 faststart；按源画幅算偶数高度。音频从 0 连续读取，逐帧按全局时间选场景；未入画口播保留声音。无音频导出无声版。

`--audio-tail-pad-ms <已核实毫秒>` 可显式补至多 1000ms 尾端静音，默认不补，只在确认口播完整后使用，不替代丢失口播。不烧录字幕，需要时另做合成并核对位置。

原素材、方案和标注只读；同名成片另存。保留快照、素材哈希、逐场景纸底/出场中/完成抽帧与 `成片验收.json`。检查解码帧数、时间戳、音视频时长、抽帧误差、口播多点相关性；只证明合成一致性，纸艺质感、文案、背景和内容对应仍需实际查看。渲染时保存变化，标快照版并按最新版本重做。

修改程序后运行 `<ENV_PY> scripts/smoke_test.py`。临时生成纸底、RGBA 纸片与音频，验证三类动画、非整帧切页、静音/有声编码、字幕筛选、保存与冲突，目录自动删除。普通排版调整无需重跑维护测试。

## 文字图层

```text
<ENV_PY> scripts/make_text_layer.py --text "申请条件" --font <实际字体.ttf或ttc> --font-size 64 --color "#263F45" --output <项目目录>/layers/title.png
```

可用 `--max-width` 换行，输出透明余量。实际查看中文字形，尺寸检查不能证明字体覆盖能力。保留 PNG 即可移植，字体绝对路径不作为项目运行依赖。

## 分享

```text
python scripts/package_skill.py --output <技能目录外>/srt-2-papervideo.zip
```

标准库打包，无需安装视频依赖；只含技能说明、元数据、参考、脚本、预览，不含 `.venv`、缓存与客户项目，已有 ZIP 不覆盖。解压后将完整 `srt-2-papervideo` 文件夹放入技能目录，按环境步骤准备。保留来源与署名。
