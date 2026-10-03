"""Validate paper assets, scene coverage and cue-to-layer timing."""
import argparse
import json
import math
from pathlib import Path
from PIL import Image


def local_file(root, name):
    path = (root/name).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('素材必须为项目内文件：'+str(name))
    return path


def number(value, label, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('需要有限数值：'+label)
    if low is not None and value < low or high is not None and value > high:
        raise ValueError('数值越界：'+label)
    return value


def validate_config(root, cfg, excluded=()):
    if cfg.get('renderMode') != 'paper_layers':
        raise ValueError('需要 paper_layers 标注')
    w, h = cfg['canvas']['width'], cfg['canvas']['height']
    for value in (w, h):
        number(value, 'canvas', 2, 8192)
        if int(value) != value:
            raise ValueError('画布需要整数像素')
    duration = number(cfg['sceneDurationMs'], 'sceneDurationMs', 1)
    hold = number(cfg.get('endingHoldMs', 500), 'endingHoldMs', 0, duration)
    background = local_file(root, cfg['backgroundImage'])
    with Image.open(background) as image:
        if image.size != (w, h):
            raise ValueError('纸底尺寸应与画布一致')
        if image.mode == 'RGBA' and image.getextrema()[3] != (255, 255):
            raise ValueError('纸底必须完整不透明')
    cues = {c['index']: c for c in cfg.get('cues', [])}
    if len(cues) != len(cfg.get('cues', [])):
        raise ValueError('字幕编号重复')
    for c in cues.values():
        number(c['startMs'], 'cue start', 0, duration)
        number(c['endMs'], 'cue end', c['startMs'], duration)
    if not cfg.get('elements'):
        raise ValueError('场景需要至少一个实质纸片')
    ids, last_start = set(), -1
    for i, e in enumerate(cfg['elements'], 1):
        if not e.get('id') or e['id'] in ids or e['sequence'] != i:
            raise ValueError('纸片 id 唯一且 sequence 连续')
        ids.add(e['id'])
        image = local_file(root, e['imageFile'])
        with Image.open(image) as asset:
            if asset.mode != 'RGBA' or asset.getextrema()[3][0] != 0 or asset.getextrema()[3][1] != 255:
                raise ValueError('纸片需要有透明外部和不透明主体的 RGBA PNG：'+str(image))
        r = e['region']
        for key in ('x', 'y', 'width', 'height'):
            number(r[key], key, 0 if key in ('x', 'y') else 1)
        if r['x']+r['width'] > w or r['y']+r['height'] > h:
            raise ValueError('纸片位置超出画布：'+e['id'])
        angle = number(e.get('rotationDeg', 0), 'rotationDeg', -180, 180)
        # The final rotated paper itself must fit; soft shadows may reach the edge.
        rad = math.radians(angle)
        bw = abs(r['width']*math.cos(rad))+abs(r['height']*math.sin(rad))
        bh = abs(r['height']*math.cos(rad))+abs(r['width']*math.sin(rad))
        cx, cy = r['x']+r['width']/2, r['y']+r['height']/2
        if cx-bw/2 < -.01 or cy-bh/2 < -.01 or cx+bw/2 > w+.01 or cy+bh/2 > h+.01:
            raise ValueError('旋转后纸片被裁切：'+e['id'])
        rv = e['reveal']
        start = number(rv['startMs'], 'startMs', 0)
        length = number(rv['durationMs'], 'durationMs', 1)
        if start < last_start or start+length > duration-hold:
            raise ValueError('纸片顺序、时间或末尾停留不合法：'+e['id'])
        last_start = start
        if rv.get('style', 'paste') not in ('paste', 'slide', 'uncover'):
            raise ValueError('不支持的纸片动画')
        if rv.get('direction', 'up') not in ('up', 'down', 'left', 'right'):
            raise ValueError('不支持的滑入方向')
        number(rv.get('distancePx', 60), 'distancePx', 0, max(w, h))
        number(rv.get('seed', 1), 'seed', 0)
        shadow = e.get('shadow', {})
        number(shadow.get('opacity', .16), 'shadow opacity', 0, .5)
        number(shadow.get('blurPx', 5), 'shadow blurPx', 0, 30)
        for key in ('offsetX', 'offsetY'):
            number(shadow.get(key, 2 if key == 'offsetX' else 4), key, -40, 40)
        references = e.get('cueIndices', [])
        if not references or set(references).intersection(excluded):
            raise ValueError('实质纸片需要映射入画字幕：'+e['id'])
        for index in references:
            if index not in cues or cues[index].get('makeVisual') is False:
                raise ValueError('纸片引用不存在或不入画字幕：'+e['id'])
    return True


def asset_files(root, cfg):
    return {local_file(root, cfg['backgroundImage'])} | {local_file(root, e['imageFile']) for e in cfg['elements']}


def load_project(project):
    root = Path(project).resolve(strict=True)
    plan = json.loads((root/'分镜方案.json').read_text(encoding='utf-8-sig'))
    configs, checks, previous = [], [], 0
    if not plan.get('scenes'):
        raise ValueError('缺少场景')
    scene_ids = set()
    for scene in plan['scenes']:
        if scene['sceneId'] in scene_ids:
            raise ValueError('场景编号重复')
        scene_ids.add(scene['sceneId'])
        start = number(scene['startMs'], 'scene start', 0)
        duration = number(scene['sceneDurationMs'], 'scene duration', 1)
        if start != previous or scene['endMs'] != start+duration:
            raise ValueError('场景必须从0连续覆盖时间轴')
        previous = scene['endMs']
        cfg = json.loads(local_file(root, scene['annotationFile']).read_text(encoding='utf-8-sig'))
        validate_config(root, cfg, plan.get('unillustratedCueIndices', []))
        if cfg['sceneId'] != scene['sceneId'] or cfg['sourceStartMs'] != start or cfg['sceneDurationMs'] != duration:
            raise ValueError('标注与方案时间不一致')
        if configs and cfg['canvas'] != configs[0]['canvas']:
            raise ValueError('各场景画布需一致')
        configs.append(cfg)
        checks.append(dict(scene=scene['sceneId'], elements=len(cfg['elements']), startMs=start, durationMs=duration))
    if previous != plan['totalDurationMs']:
        raise ValueError('总时长不一致')
    audio = (root/plan['sourceAudio']).resolve(strict=True) if plan.get('sourceAudio') else None
    return root, plan, configs, audio, checks


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    args = parser.parse_args()
    _, plan, _, audio, checks = load_project(args.project)
    print(json.dumps(dict(ok=True, scenes=checks, totalDurationMs=plan['totalDurationMs'], audioAvailable=audio is not None), ensure_ascii=False, indent=2))
