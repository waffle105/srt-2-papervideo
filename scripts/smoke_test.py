"""Exercise paper animation, continuous A/V export, and preview save conflicts."""
import argparse
import copy
import json
from pathlib import Path
import shutil
import tempfile
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import wave
import cv2
import numpy as np
from PIL import Image, ImageDraw
from check_project import load_project, validate_config
from paper_renderer import PaperRenderer
from parse_srt import parse_srt
from render_video import render
from serve_preview import make_server


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


def fixture(root):
    (root/'layers').mkdir()
    (root/'backgrounds').mkdir()
    rng = np.random.default_rng(7)
    noise = rng.normal(0, .65, (540, 960, 1))
    paper = np.clip(np.array([246, 241, 231])+noise, 0, 255).astype(np.uint8)
    Image.fromarray(paper).save(root/'backgrounds/paper.png')
    for name in ('house', 'sun', 'tree'):
        image = Image.new('RGBA', (240, 240))
        d = ImageDraw.Draw(image)
        if name == 'house':
            d.polygon([(40,105),(45,210),(199,209),(201,108)], fill='#D8B886')
            d.polygon([(22,109),(114,24),(222,105),(216,114),(117,43),(26,117)], fill='#A85D49')
            d.polygon([(104,139),(140,137),(142,210),(103,209)], fill='#536C70')
            d.rectangle((57,132,86,163), fill='#FAF4E3')
            d.rectangle((161,132,188,163), fill='#FAF4E3')
        elif name == 'sun':
            points = []
            for i in range(100):
                angle = i*np.pi*2/100
                radius = 80+rng.uniform(-2,2)
                points.append((120+np.cos(angle)*radius,120+np.sin(angle)*radius))
            d.polygon(points, fill='#DDB44A')
        else:
            d.polygon([(107,118),(123,117),(134,215),(110,215)], fill='#987454')
            d.polygon([(40,138),(53,98),(63,100),(50,70),(85,45),(116,32),(143,41),(169,71),(174,101),(197,125),(183,150),(145,163),(112,167),(75,156)], fill='#668474')
            d.polygon([(68,115),(97,73),(119,69),(148,98),(164,137),(119,146),(83,136)], fill='#829B81')
        array = np.asarray(image).copy()
        grain = rng.normal(0,1.4,array.shape[:2])[...,None]
        array[:,:,:3] = np.clip(array[:,:,:3].astype(float)+grain,0,255)
        Image.fromarray(array).save(root/f'layers/{name}.png')
    scenes = []
    for index, (start, length) in enumerate(((0,2450),(2450,3550)),1):
        scene_id = f'scene-{index:02d}'
        elements, cues = [], []
        for i, (name, style, x, y, size, at) in enumerate([
                ('sun','paste',670,45,170,200),
                ('house','slide',340,135,300,800),
                ('tree','uncover',110,180,250,1400)],1):
            cue = (index-1)*3+i
            cues.append(dict(index=cue,startMs=at,endMs=min(length,at+700),text=f'讲解{name}纸片',makeVisual=True))
            elements.append(dict(id=name,label={'sun':'太阳手撕纸','house':'房屋剪纸','tree':'树木拼贴'}[name],sequence=i,
                imageFile=f'layers/{name}.png',cueIndices=[cue],subtitle=f'讲解{name}纸片',
                region=dict(x=x,y=y,width=size,height=size),rotationDeg=-2 if name=='house' else 0,
                shadow=dict(opacity=.16,blurPx=3,offsetX=2,offsetY=4),
                reveal=dict(startMs=at,durationMs=450,style=style,direction='up',distancePx=40,seed=i)))
        cfg = dict(sceneId=scene_id,renderMode='paper_layers',canvas=dict(width=960,height=540),
                   sourceStartMs=start,sceneDurationMs=length,endingHoldMs=300,
                   backgroundImage='backgrounds/paper.png',cues=cues,elements=elements)
        write(root/(scene_id+'.annotation.json'),cfg)
        scenes.append(dict(sceneId=scene_id,title='三种纸片出场 · '+str(index),startMs=start,endMs=start+length,
                           sceneDurationMs=length,annotationFile=scene_id+'.annotation.json'))
    plan = dict(title='剪纸出场测试',sourceAudio=None,totalDurationMs=6000,
                unillustratedCueIndices=[99],audioExcludedCueIndices=[],scenes=scenes)
    write(root/'分镜方案.json',plan)
    return plan


def run(demo_dir=None, keep_project=None):
    with tempfile.TemporaryDirectory(prefix='papervideo-test-') as temp:
        root = Path(temp)
        plan = fixture(root)
        _,_,configs,_,_ = load_project(root)
        renderer = PaperRenderer(root,configs[0],480)
        renderer.verify()
        for element in configs[0]['elements']:
            solo = copy.deepcopy(configs[0])
            solo['elements'] = [element]
            r = PaperRenderer(root,solo,480)
            at = element['reveal']['startMs']
            assert np.array_equal(r.frame(at-1),r.background), '提前露出纸片'
            assert not np.array_equal(r.frame(at+225),r.background), '纸片动画未出现'
            assert np.array_equal(r.frame(at+450),r.frame(2450)), '最终纸片未稳定'
        assert np.array_equal(renderer.frame(199),renderer.background)
        bad = copy.deepcopy(configs[0]);bad['elements'][0]['cueIndices']=[99]
        try:
            validate_config(root,bad,[99])
            raise AssertionError('排除字幕映射未拒绝')
        except ValueError:
            pass
        classified = parse_srt('1\n00:00:00,000 --> 00:00:01,000\n准备申请材料\n\n2\n00:00:01,000 --> 00:00:02,000\n感谢大家观看\n')
        assert classified[0]['makeVisual'] and not classified[1]['makeVisual']
        silent = render(root,root/'silent.mp4',width=480,fps=24)
        assert silent['decodedFrames']==144 and silent['audio'] is None
        if demo_dir:
            demo_dir.mkdir(parents=True,exist_ok=True)
            # Re-render at preview resolution for a clean user-facing motion example.
            demo = render(root,root/'demo.mp4',width=960,fps=24)
            shutil.copy2(demo['output'],demo_dir/'剪纸出场-无声测试样片.mp4')
            r = PaperRenderer(root,configs[0],960)
            sheet = np.concatenate([r.frame(t) for t in (0,1200,2400)],axis=1)
            cv2.imencode('.jpg',sheet,[cv2.IMWRITE_JPEG_QUALITY,94])[1].tofile(str(demo_dir/'剪纸出场-测试预览.jpg'))
        samples = np.arange(48000*6)
        pcm = (np.sin(samples*2*np.pi*220/48000)*.1*32767).astype('<i2')
        with wave.open(str(root/'audio.wav'),'wb') as audio:
            audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(48000);audio.writeframes(pcm.tobytes())
        plan['sourceAudio']='audio.wav';write(root/'分镜方案.json',plan)
        voiced = render(root,root/'voiced.mp4',width=480,fps=24)
        assert voiced['audio']['sampleRate']==48000 and voiced['continuousAudioChecks']
        server = make_server(root)
        thread = threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url = f'http://127.0.0.1:{server.server_port}'
        try:
            with urlopen(url+'/api/project') as response:
                current = json.load(response)
            with urlopen(url+'/api/frame?scene=0&t=1200') as response:
                data = response.read()
                assert cv2.imdecode(np.frombuffer(data,np.uint8),1).shape==(540,960,3)
            entry = current['scenes'][0]
            entry['config']['elements'][0]['region']['x']-=10
            body = dict(sceneId='scene-01',config=entry['config'],version=entry['version'])
            request = Request(url+'/api/save',json.dumps(body).encode(),headers={'Content-Type':'application/json','Origin':url})
            with urlopen(request) as response:
                assert json.load(response)['ok']
            disk = json.loads((root/'scene-01.annotation.json').read_text(encoding='utf-8'))
            assert disk['elements'][0]['region']['x']==660
            try:
                urlopen(request)
                raise AssertionError('版本冲突未拒绝')
            except HTTPError as error:
                assert error.code==409
            try:
                urlopen(Request(url+'/api/save',json.dumps(body).encode(),headers={'Origin':'https://example.org'}))
                raise AssertionError('跨源保存未拒绝')
            except HTTPError as error:
                assert error.code==403
        finally:
            server.shutdown();server.server_close();thread.join()
        if keep_project:
            if keep_project.exists():
                raise ValueError('测试项目输出目录已存在')
            shutil.copytree(root,keep_project,ignore=shutil.ignore_patterns('制作记录','*.mp4','audio.wav'))
            plan['sourceAudio']=None;write(keep_project/'分镜方案.json',plan)
        print('SMOKE_TEST_OK: paper styles, cue filtering, 144 global frames, silent/AAC export, saved edits, conflict and origin checks')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo-dir',type=Path)
    parser.add_argument('--keep-project',type=Path)
    args=parser.parse_args()
    run(args.demo_dir,args.keep_project)
