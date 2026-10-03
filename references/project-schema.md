# 项目与标注

```text
项目目录/
  分镜方案.json
  字幕解析.json
  scene-01.annotation.json
  backgrounds/paper.png
  layers/house.png
  layers/title.png
  成片/
  制作记录/
```

JSON 为 UTF-8。背景、纸片、标注必须在项目内；音频与 SRT 可引用外部绝对路径。各页画布一致，区域使用原画布坐标。PNG 包含透明外部、不透明主体和可选抗锯齿边；`region` 为整个 PNG 放置框，透明余量也算在内。外缘来自 alpha，不需要多边形遮罩。

## 分镜方案.json

```json
{
  "title": "申请材料",
  "sourceSrt": "口播.srt",
  "sourceAudio": null,
  "totalDurationMs": 5000,
  "unillustratedCueIndices": [2],
  "audioExcludedCueIndices": [],
  "scenes": [{
    "sceneId": "scene-01",
    "title": "准备证明",
    "startMs": 0,
    "endMs": 5000,
    "sceneDurationMs": 5000,
    "visualCueIndices": [1],
    "annotationFile": "scene-01.annotation.json"
  }]
}
```

## scene-01.annotation.json

素材需实际生成、尺寸匹配，不直接复制坐标当成完成排版。

```json
{
  "sceneId": "scene-01",
  "renderMode": "paper_layers",
  "canvas": {"width": 1920, "height": 1080},
  "sourceStartMs": 0,
  "sceneDurationMs": 5000,
  "endingHoldMs": 500,
  "backgroundImage": "backgrounds/paper.png",
  "cues": [
    {"index": 1, "startMs": 0, "endMs": 3500, "text": "准备身份证明", "makeVisual": true, "visualText": "身份证明"},
    {"index": 2, "startMs": 3500, "endMs": 5000, "text": "感谢观看", "makeVisual": false, "visualText": ""}
  ],
  "elements": [{
    "id": "certificate",
    "label": "身份证明纸片",
    "sequence": 1,
    "imageFile": "layers/certificate.png",
    "cueIndices": [1],
    "subtitle": "准备身份证明",
    "region": {"x": 700, "y": 240, "width": 520, "height": 500},
    "rotationDeg": -2,
    "shadow": {"opacity": 0.16, "blurPx": 5, "offsetX": 2, "offsetY": 4},
    "reveal": {"startMs": 200, "durationMs": 550, "style": "paste", "seed": 1}
  }]
}
```

场景从 0 连续覆盖总时长；`sourceStartMs` 为绝对起点，`cues/reveal` 为页内时间。字幕横跨切页时将该条起止裁到各页范围，保留原编号。每片映射实际入画字幕，不能引用排除编号。

纸底不写在 `elements`。id 唯一，`sequence` 从 1 连续递增，开始时间不递减；同时间按 sequence 叠放，后片在上。`region` 与最终旋转主体需在画布内，投影和滑入过程可短暂经过边缘，实际观看确认未影响内容。完成不晚于 `sceneDurationMs-endingHoldMs`。

`style` 支持 `paste/slide/uncover`。`slide` 可加 `direction: up/down/left/right` 与 `distancePx`，方向指运动方向，`up` 是从下方往上。默认距离 60 原画布像素。`uncover` 从左到右揭开，不真实切割或撕裂资产；`seed` 控制推进边缘。`rotationDeg` 正角度逆时针。

阴影默认浓度 0.16，模糊 5px，向右 2px、向下 4px，按原画布设置。文字一般关投影（opacity 0）。预览尺寸不自动锁宽高比，应按原 PNG 比例修改，避免拉伸。
