# 링커리어에서 접수 중인 대외활동을 모아 site/data/activities.json 과 작은 포스터를 만든다. collect.py 다음에 하루 두 번 돈다.
# 국비지원 같은 교육 광고는 뺀다. 이미 아는 공고는 다시 열지 않는다. 실패하면 어제 자료를 그대로 두고 오류로 끝낸다.
import io, json, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

from PIL import Image

import collect as K
from who import text_of, who_of

DATA = K.SITE / 'data' / 'activities.json'
POSTERS = K.POSTERS / 'a'
CACHE = K.ROOT / 'cache_act.json'                    # 합치기 전 원자료. 공고 본문은 담지 않는다(담당자 전화나 메일이 섞여 있다)
MAX, WAIT = 150, 1.2                                 # 한 번에 새로 열 공고 수, 사이 쉬는 초
LIST = (K.LK + '/list/activity?filterBy_activityTypeID=1&filterBy_status=OPEN&orderBy_direction=DESC&orderBy_field=CREATED_AT'
        '&excludeEducation=true&page=')
KIND = {'해외탐방-무료': '해외탐방', '해외탐방-유료': '해외탐방', '봉사단-해외': '봉사단', '봉사단-국내': '봉사단'}
GAIN = {'수료증 및 인증서': '수료증', '인턴쉽 기회': '인턴 기회', '봉사활동시간': '봉사시간', '전문가/임직원 멘토링': '멘토링',
        '사은품 지급': '사은품', '입사시 혜택': '입사 우대'}


# ── 링커리어에서 읽기 ─────────────────────────────────────
def listed():
    out = {}
    for page in range(1, 80):
        st = K.next_data(K.get(LIST + str(page)))
        root = next(v for k, v in st['ROOT_QUERY'].items() if k.startswith('activities('))
        nodes = [st[n['__ref']] for n in root['nodes']]
        out.update({n['id']: {**n, 'thumb': (st.get((n.get('thumbnailImage') or {}).get('__ref')) or {}).get('url')}
                    for n in nodes if n['recruitCloseAt']})
        if len(nodes) < 20 or page * 20 >= root['totalCount']:
            break
        time.sleep(.5)
    return out


def flat(st, i):
    """공고 하나에 흩어져 있는 이름과 파일 주소를 한 겹으로 편다"""
    d = st['Activity:' + i]
    names = lambda k: [K.clean(st[r['__ref']].get('name')) if '__ref' in r else r.get('name') for r in d.get(k) or []]
    files = [st[f['__ref']] for f in d.get('files') or []]
    return dict(targets=names('targets'), kinds=names('categories'), gains=names('benefits'), regions=names('regions'), districts=names('regionDistricts'),
                body=(st.get((d.get('detailText') or {}).get('__ref')) or {}).get('text') or '', apply=d.get('applyDetail'), home=d.get('homepageURL'),
                poster=next((f['url'] for f in files if st[f['type']['__ref']]['name'] == '포스터'), None),
                times=[d.get(k) for k in ('recruitStartAt', 'activityStartAt', 'activityEndAt', 'createdAt')])


def basic(a):
    """목록에 있는 것만. 상세를 못 열었을 때 쓰고, thin 표시가 있으면 다음에 다시 연다"""
    return dict(id='lk' + a['id'], src='링커리어', url=f"{K.LK}/activity/{a['id']}", title=K.clean(a['title']), host=K.clean(a['organizationName']),
                can='u' if '대학생' in a['title'] else '', kind=[k for k in ('서포터즈', '마케터', '기자단', '봉사단', '멘토링', '체험단') if k in a['title']] or ['기타'],
                gain=[], start='', end=K.day(a['recruitCloseAt']), pop=a['scrapCount'], poster_src=a.get('thumb'), thin=True)


def full(a, d):
    """사이트에 쓸 것만 뽑는다. d 는 flat 이 준 것"""
    c = basic(a)
    del c['thin']
    w = who_of(c['title'], d['targets'], text_of(d['body']))
    c.update({k: w[k] for k in ('can', 'no', 'age') if k in w})
    if not w['can']:
        c['who'] = '·'.join(d['targets'])
    c['kind'] = list(dict.fromkeys(KIND.get(k, k) for k in d['kinds'])) or c['kind']
    c['gain'] = list(dict.fromkeys(GAIN.get(g, g) for g in d['gains']))
    if '해외탐방-유료' in d['kinds']:
        c['pay'] = 1
    place = [x for x in d['districts'] if x and x != '전체'] if len(d['regions']) < 2 else []
    if d['regions'] and not any('제한' in r for r in d['regions']):
        c['where'] = ' '.join(['·'.join(d['regions'][:3]) + (' 등' if len(d['regions']) > 3 else '')] + place[:1])
    recruit, first, last, born = map(K.day, d['times'])
    c['start'], c['born'] = recruit or '', born
    if first and first[:7] >= max(recruit or '', K.TODAY)[:7] and (not last or first <= last and K.days(first, last) < 800):
        c['run'] = [first[:7], last[:7] if last else '']          # 활동 기간이 모집보다 이르게 적힌 공고는 해를 잘못 적은 것이라 싣지 않는다
    c['poster_src'] = d['poster'] or c['poster_src']
    c.update(K.links_of(d['body'], d['apply'], d['home']))
    return c


def collect(old):
    """새로 올라왔거나 제목, 마감이 바뀐 공고만 한 번에 하나씩 쉬어 가며 연다. 잇달아 막히면 그만두고 다음 갱신 때 이어서 받는다"""
    out, blocked, opened, L = [], 0, 0, listed()
    if len(L) < max(1, len(old) // 4):                     # 갑자기 반의반으로 줄면 사이트 모양이 바뀐 것으로 본다
        raise RuntimeError(f'{len(L)}개뿐')
    for a in sorted(L.values(), key=lambda a: a['recruitCloseAt']):
        prev, now = old.get('lk' + a['id']), basic(a)
        if prev and not prev.get('thin') and (prev['title'], prev['end']) == (now['title'], now['end']):
            out.append({**prev, 'pop': now['pop']})
            continue
        if blocked < 3 and opened < MAX:
            opened += 1
            try:
                now, blocked = full(a, flat(K.next_data(K.get(f"{K.LK}/activity/{a['id']}")), a['id'])), 0
            except Exception as e:
                print('상세 실패', a['id'], type(e).__name__, e)
                blocked += 1
                time.sleep(4)
            time.sleep(WAIT)
        out.append(prev if prev and now.get('thin') and prev['end'] == now['end'] else now)
    print('대외활동 새로 연 공고', opened, '목록', len(L), '막힘' if blocked >= 3 else '')
    return out


# ── 정리 ────────────────────────────────────────────────
def twins(a, b):
    """같은 곳에서 같은 활동을 다시 올린 것. 제목이 거의 같아도 기수나 시간이 다르면 다른 활동이다"""
    nums = lambda t: re.findall(r'\d+:\d\d', t) + re.findall(r'\d+', re.sub(r'\([^)]*\)|20\d\d|\d+:\d\d', '', t))
    return (K.same_host(a['host'], b['host']) and nums(a['title']) == nums(b['title'])
            and SequenceMatcher(None, K.key(a['title']), K.key(b['title'])).ratio() > .92)


def merge(items):
    """두 번 넘게 올라온 활동은 가장 나중에 올라온 것 하나만 남긴다. 올라온 날은 처음 것을 써서 NEW 가 또 붙지 않게 한다"""
    kept = []
    for c in sorted(items, key=lambda c: c.get('born') or '', reverse=True):
        twin = next((o for o in kept if twins(o, c)), None)
        if twin:
            K.absorb(twin, c)
            twin['pop'] = max(twin['pop'], c['pop'])
        else:
            kept.append(dict(c))
    return kept


def poster(c):
    """목록에 작게 나오는 그림이라 가로 220px 이면 넉넉하다"""
    path = POSTERS / f"{c['id']}.webp"
    if not path.exists() and c['poster_src'] and not c.get('thin'):          # 목록의 작은 그림은 잘려 있을 때가 있어서 상세를 연 뒤에 받는다
        try:
            im = Image.open(io.BytesIO(K.get(c['poster_src'], tries=2))).convert('RGBA')
            bg = Image.new('RGB', im.size, 'white')
            bg.paste(im, mask=im.split()[3])
            if bg.height > bg.width * 1.5:                     # 아주 긴 안내 그림은 윗부분만
                bg = bg.crop((0, 0, bg.width, int(bg.width * 1.414)))
            bg.thumbnail((220, 320), Image.LANCZOS)
            bg.save(path, 'WEBP', quality=70, method=5)
        except Exception as e:
            print('포스터 실패', c['id'], type(e).__name__)
    c['img'] = path.exists()


KEEP = ('id', 'title', 'host', 'url', 'can', 'no', 'yet', 'age', 'who', 'kind', 'gain', 'pay', 'where', 'run', 'start', 'end', 'born', 'pop', 'img')


def main():
    POSTERS.mkdir(parents=True, exist_ok=True)
    old = {c['id']: c for c in json.loads(CACHE.read_text('utf8'))} if CACHE.exists() else {}
    items = list(old.values()) if '--다시정리' in sys.argv else collect(old)
    K.choose_links(items)
    CACHE.write_text(json.dumps(items, ensure_ascii=False, indent=0), 'utf8', newline='\n')

    # 공고를 직접 열어 보고 바로잡은 값을 덧씌운다(대상, 대학원생 안 됨, 나이, 종류, 마감, 주소, 같은 활동)
    fix = json.loads((K.ROOT / 'fix.json').read_text('utf8'))
    items = [{**c, **{k: v for k, v in fix.get(c['id'], {}).items() if k != 'same'}} for c in items if c['end'] >= K.TODAY]
    ids = {c['id'] for c in items}
    items = [c for c in items if fix.get(c['id'], {}).get('same') not in ids and not fix.get(c['id'], {}).get('drop')]
    live = [c for c in merge(items) if c['can'] or c.get('thin')]                     # 청소년이나 어린이만 되는 것은 뺀다
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(poster, live))
    names = {c['id'] for c in live}
    for f in POSTERS.glob('*.webp'):
        if f.stem not in names:
            f.unlink()
    for c in live:
        # 접수 양식은 로그인해야 열리고 남은 주소가 회사 첫 화면뿐이면, 모집 글이 있는 원래 공고가 낫다
        only_front = c.get('rank') == 3 and any(re.search(K.FORMS, u) for u in c['links'])
        c['url'] = c['link'] if c.get('link') and not only_front else c['url']
        c['host'] = '' if c['host'].strip() == '링커리어' else c['host']
        if c.get('thin'):                 # 글을 아직 못 읽었다
            c['yet'] = 1
    live.sort(key=lambda c: (c['end'], -c['pop']))
    when = json.loads(DATA.read_text('utf8'))['updated'] if '--다시정리' in sys.argv and DATA.exists() else K.NOW.strftime('%Y-%m-%d %H:%M')
    DATA.write_text(json.dumps(dict(updated=when, items=[{k: c[k] for k in KEEP if c.get(k) not in (None, '', 0)} for c in live]),
                               ensure_ascii=False, separators=(',', ':')), 'utf8', newline='\n')
    n = lambda k: sum(k in c['can'] for c in live)
    print('대외활동', len(live), '대학생', n('u'), '대학원생', n('g'), '모두', n('a'),
          '대학원생은 안 적힘', sum('g' not in c['can'] and not c.get('no') for c in live), '글 못 읽음', sum(bool(c.get('thin')) for c in live), '포스터 없음', sum(not c['img'] for c in live))


if __name__ == '__main__':
    main()
