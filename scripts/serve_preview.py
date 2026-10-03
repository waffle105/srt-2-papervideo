"""Local paper preview/editor using exactly the export compositor."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
from urllib.parse import parse_qs, urlparse
import cv2
from check_project import load_project, local_file, validate_config
from paper_renderer import PaperRenderer


def version(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def make_server(project, port=0):
    root, _, _, _, _ = load_project(project)
    lock = threading.RLock()
    renderers = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, data, kind='application/json; charset=utf-8'):
            if isinstance(data, (dict, list)):
                data = json.dumps(data, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(data)

        def permitted(self):
            expected = f'127.0.0.1:{self.server.server_port}'
            return self.headers.get('Host') == expected

        def do_GET(self):
            if not self.permitted():
                return self.send(403, {'error': '只允许本机同源访问'})
            try:
                url = urlparse(self.path)
                if url.path == '/':
                    return self.send(200, (Path(__file__).parent.parent/'assets/preview.html').read_bytes(), 'text/html; charset=utf-8')
                with lock:
                    _, plan, configs, _, _ = load_project(root)
                    if url.path == '/api/project':
                        return self.send(200, dict(plan=plan, scenes=[dict(config=c, version=version(c)) for c in configs]))
                    if url.path == '/api/frame':
                        query = parse_qs(url.query)
                        index = int(query.get('scene', ['0'])[0])
                        if not 0 <= index < len(configs):
                            raise ValueError('场景索引无效')
                        cfg = configs[index]
                        at = float(query.get('t', ['0'])[0])
                        if not 0 <= at <= cfg['sceneDurationMs']:
                            raise ValueError('预览时间无效')
                        # Asset mtimes join the cache key so image replacements refresh too.
                        files = [cfg['backgroundImage']]+[e['imageFile'] for e in cfg['elements']]
                        signature = tuple((name, local_file(root,name).stat().st_mtime_ns) for name in files)
                        key = (version(cfg), signature)
                        if key not in renderers:
                            renderers.clear()
                            renderers[key] = PaperRenderer(root, cfg, 960)
                        frame = renderers[key].frame(at)
                        return self.send(200, cv2.imencode('.png', frame)[1].tobytes(), 'image/png')
                return self.send(404, {'error': '找不到资源'})
            except (ValueError, KeyError, IndexError, TypeError, OSError) as exc:
                return self.send(400, {'error': str(exc)})

        def do_POST(self):
            expected = f'http://127.0.0.1:{self.server.server_port}'
            if not self.permitted() or self.headers.get('Origin') != expected:
                return self.send(403, {'error': '只允许本机同源保存'})
            try:
                if self.path != '/api/save':
                    return self.send(404, {'error': '找不到接口'})
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length < 2_000_000:
                    raise ValueError('保存请求大小无效')
                data = json.loads(self.rfile.read(length))
                with lock:
                    _, plan, configs, _, _ = load_project(root)
                    index = next(i for i,c in enumerate(configs) if c['sceneId'] == data['sceneId'])
                    old, new = configs[index], data['config']
                    if version(old) != data['version']:
                        return self.send(409, {'error': '磁盘版本已变化，先保留当前修改再重新载入比较'})
                    for field in ('sceneId', 'canvas', 'sourceStartMs', 'sceneDurationMs', 'cues'):
                        if new.get(field) != old.get(field):
                            raise ValueError('预览台不能修改字幕或原始时间轴：'+field)
                    validate_config(root, new, plan.get('unillustratedCueIndices', []))
                    destination = local_file(root, plan['scenes'][index]['annotationFile'])
                    temporary = destination.with_suffix(destination.suffix+'.saving')
                    try:
                        temporary.write_text(json.dumps(new, ensure_ascii=False, indent=2), encoding='utf-8')
                        os.replace(temporary, destination)
                    finally:
                        if temporary.exists():
                            temporary.unlink()
                    renderers.clear()
                    return self.send(200, dict(ok=True, version=version(new)))
            except (ValueError, KeyError, TypeError, StopIteration, OSError) as exc:
                return self.send(400, {'error': str(exc)})

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--url-file', type=Path)
    args = parser.parse_args()
    server = make_server(args.project, args.port)
    url = f'http://127.0.0.1:{server.server_port}'
    if args.url_file:
        args.url_file.write_text(url, encoding='utf-8')
    print('PREVIEW_URL='+url, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
