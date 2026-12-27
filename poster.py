# 포스터에 적힌 글자를 읽는다. 공고 칸, 공고 글과 맞는지 한 번 더 볼 때 쓴다(collect.py 의 look_posters).
# 도구는 rapidocr 이고 돈이 들지 않는다. 처음 한 번만 글자 읽는 파일(약 20MB)을 받는다.
# 도구가 없거나 못 받으면 None 을 준다. 그러면 전에 읽은 것을 쓰고, 처음 보는 공고는 확인될 때까지 싣지 않는다
import io
from pathlib import Path

from PIL import Image

MODELS = Path.home() / '.cache' / 'contest-ocr'
_engine = None


def engine():
    global _engine
    if _engine is None:
        try:
            from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
            MODELS.mkdir(parents=True, exist_ok=True)
            _engine = RapidOCR(params={'Rec.lang_type': LangRec.KOREAN, 'Rec.ocr_version': OCRVersion.PPOCRV5, 'Rec.model_type': ModelType.MOBILE,
                                       'Global.model_root_dir': str(MODELS), 'Global.log_level': 'error', 'Global.use_cls': False})
            _engine(__import__('numpy').full((64, 256, 3), 255, 'uint8'))              # 파일을 여기서 받는다
        except Exception as e:
            print('포스터 글자를 읽는 도구를 못 켬', type(e).__name__, str(e)[:120])
            _engine = False
    return _engine


def lines(raw):
    """그림 파일을 받아 글자를 위에서 아래로 한 줄씩. 같은 높이에 있는 조각은 한 줄로 잇는다"""
    if not engine():
        return None
    import numpy as np
    im = Image.open(io.BytesIO(raw)).convert('RGB')
    if im.height > im.width * 4:                                                     # 아주 긴 안내 그림은 잘라서 읽는다
        step = im.width * 2
        return [x for y in range(0, min(im.height, step * 8), step) for x in rows(im.crop((0, y, im.width, min(im.height, y + step))), np)]
    return rows(im, np)


def rows(im, np):
    if max(im.size) > 2000:
        im.thumbnail((2000, 2000), Image.LANCZOS)
    if im.width < 900:
        im = im.resize((900, round(im.height * 900 / im.width)), Image.LANCZOS)
    r = _engine(np.array(im)[:, :, ::-1])
    if not r.txts:
        return []
    out = []
    for y, x, h, t in sorted((b[:, 1].mean(), b[:, 0].min(), b[:, 1].max() - b[:, 1].min(), t) for b, t in zip(r.boxes, r.txts)):
        if out and abs(out[-1][0] - y) < min(out[-1][1], h) * .5:
            out[-1][2].append((x, t))
        else:
            out.append([y, h, [(x, t)]])
    return ['  '.join(t for _, t in sorted(q)) for _, _, q in out]
