"""Create typography as its own transparent PNG, without editing artwork."""
import argparse
from pathlib import Path
import re
from PIL import Image, ImageDraw, ImageFont


def create(text, font, output, font_size=64, color='#263F45', max_width=1000, padding=12):
    if font_size <= 0 or max_width <= 0 or padding < 0 or not text.strip():
        raise ValueError('文案不能为空，尺寸需为正数')
    face = ImageFont.truetype(str(font), font_size)
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        tokens = re.findall(r'\d+(?:[.,]\d+)*(?:%|万元|亿元|元|毫秒|秒|分钟|小时|天|月|年|人|户|个)?|[A-Za-z][A-Za-z0-9_-]*|.', paragraph)
        for token in tokens:
            if line and face.getlength(line+token) > max_width:
                lines.append(line)
                line = token
            else:
                line += token
        lines.append(line)
    boxes = [face.getbbox(line or ' ') for line in lines]
    left = min(0, *(b[0] for b in boxes))
    top = min(0, *(b[1] for b in boxes))
    line_height = max(round(font_size*1.4), max(b[3]-top for b in boxes))
    width = max(1, max(b[2] for b in boxes)-left)+padding*2
    height = line_height*len(lines)+padding*2
    image = Image.new('RGBA', (width, height))
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((padding-left, padding-top+i*line_height), line, font=face, fill=color)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, format='PNG')
    return image.size


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--text', required=True)
    parser.add_argument('--font', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--font-size', type=int, default=64)
    parser.add_argument('--color', default='#263F45')
    parser.add_argument('--max-width', type=int, default=1000)
    args = parser.parse_args()
    print('CANVAS='+str(create(args.text, args.font, args.output, args.font_size, args.color, args.max_width)))
