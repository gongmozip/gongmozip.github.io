# 링커리어와 위비티에서 접수 중인 대외활동을 모아 site/data/activities.json 과 작은 포스터를 만든다. collect.py 다음에 하루 두 번 돈다.
# 국비지원 같은 교육 광고는 뺀다. 이미 아는 공고는 다시 열지 않는다. 실패하면 어제 자료를 그대로 두고 오류로 끝낸다.
import copy, io, json, re, sys, time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

from PIL import Image

import collect as K
import gain, stay
from who import narrow, spans, text_of, who_of

DATA = K.SITE / 'data' / 'activities.json'
POSTERS = K.POSTERS / 'a'
CACHE = K.ROOT / 'cache_act.json'                    # 합치기 전 원자료. 공고 본문은 담지 않는다(담당자 전화나 메일이 섞여 있다)
MAX, WAIT, AGAIN = 400, 2, 0                     # 한 번에 열 공고 수, 사이 쉬는 초, 그중 다시 읽어 볼 공고 수(0 = 이미 실은 공고는 다시 읽지 않고 새 공고만 연다. 12월 28일 결정)
LIST = (K.LK + '/list/activity?filterBy_activityTypeID=1&filterBy_status=OPEN&orderBy_direction=DESC&orderBy_field=CREATED_AT'
        '&excludeEducation=true&page=')
KIND = {'해외탐방-무료': '해외탐방', '해외탐방-유료': '해외탐방', '봉사단-해외': '봉사단', '봉사단-국내': '봉사단'}
# 종류도 올린 사람이 고른 칸이라 자주 틀린다(봉사자를 뽑는데 '기타', 금융 교육인데 '서포터즈'). 글과 제목에 그 말이 있는지 견준다
WORD = {'봉사단': r'봉사|자원활동|volunteer|나눔', '기자단': r'기자|취재|기사 ?(작성|를|쓰)|에디터|필진|편집위원|리포터|방송국', '멘토링': r'멘토|멘티|코칭|튜터|강사|선생님|피드백|교사',
        '강연': r'강연|특강|세미나|컨퍼런스|콘퍼런스|아카데미|강의|스쿨|교육|포럼|보고회', '해외탐방': r'해외|일본|중국|미국|캐나다|호주|유럽|이탈리아|베트남|라오스|필리핀|몽골|캄보디아|영국|조지아|싱가포르',
        '체험단': r'체험단|리뷰|후기|제품 ?(을 )?(제공|사용|체험)|베타|테스터', '마케터': r'마케팅|마케터|홍보|콘텐츠|크리에이터|숏폼|광고|SNS',
        '서포터즈': r'서포터|앰[배버]서더|엠[배버]서더|홍보대사|홍보단|크루|기획단|위원|단원|자문단|알림단|프렌즈|메이트|크리에이터|모니터'}
NAMED = {'봉사단': r'봉사|나누미|자원활동', '기자단': r'기자단|리포터|편집위원', '멘토링': r'멘토|멘티|튜터', '강연': r'강연|특강|세미나|컨퍼런스|콘퍼런스|아카데미', '체험단': r'체험단|리뷰단|베타',
         '마케터': r'마케팅|마케터', '서포터즈': r'서포터|앰[배버]서더|엠[배버]서더|홍보대사'}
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
                body=(st.get((d.get('detailText') or {}).get('__ref')) or {}).get('text') or '', extra=K.clean(d.get('additionalBenefit') or ''), apply=d.get('applyDetail'), home=d.get('homepageURL'),
                poster=next((f['url'] for f in files if st[f['type']['__ref']]['name'] == '포스터'), None),
                times=[d.get(k) for k in ('recruitStartAt', 'activityStartAt', 'activityEndAt', 'createdAt')])


def basic(a):
    """목록에 있는 것만. 상세를 못 열었을 때 쓰고, thin 표시가 있으면 다음에 다시 연다"""
    return dict(id='lk' + a['id'], src='링커리어', url=f"{K.LK}/activity/{a['id']}", title=K.clean(a['title']), host=K.clean(a['organizationName']),
                can='u' if '대학생' in a['title'] else '', kind=[k for k in ('서포터즈', '마케터', '기자단', '봉사단', '멘토링', '체험단') if k in a['title']] or ['기타'],
                gain=[], start='', end=K.day(a['recruitCloseAt']), pop=a['scrapCount'], rt=a.get('recruitType'), poster_src=a.get('thumb'), thin=True)


def full(a, d):
    """사이트에 쓸 것만 뽑는다. d 는 flat 이 준 것"""
    c = basic(a)
    del c['thin']
    L = text_of(d['body'])
    w = who_of(c['title'], d['targets'], L)
    c.update({k: w[k] for k in ('can', 'no', 'age') if k in w})
    if not w['can']:
        c['who'] = '·'.join(d['targets'])
    c['kind'] = list(dict.fromkeys(KIND.get(k, k) for k in d['kinds'])) or c['kind']
    if len(t := c['title'] + ' ' + ' '.join(L)) > 400:            # 글이 짧은 공고는 포스터에만 적혀 있어서 견줄 수 없다
        c['kw'] = [k for k, pat in WORD.items() if re.search(pat, t, re.I)]
    c['gain'] = list(dict.fromkeys(GAIN.get(g, g) for g in d['gains']))           # 올린 사람이 고른 칸. 활동비와 사은품은 checked 에서 글과 맞춰 본다
    c['gs'], c['bw'] = gain.said(L + [d['extra']]), gain.named(L + [d['extra']])
    c['pic'] = int('<img' in d['body'] and not re.search(gain.TOLD, ' '.join(L)))      # 혜택이 글 속 그림에만 적혀 있을 수 있는 공고
    c['nar'], c['fee'], c['buy'] = narrow(L), gain.fee(L), gain.buy(L)
    if '해외탐방-유료' in d['kinds']:
        c['pay'] = 1
    place = [x for x in d['districts'] if x and x != '전체'] if len(d['regions']) < 2 else []
    if d['regions'] and not any('제한' in r for r in d['regions']):
        c['where'] = ' '.join(['·'.join(d['regions'][:3]) + (' 등' if len(d['regions']) > 3 else '')] + place[:1])
    elif place and not re.fullmatch('중구|동구|서구|남구|북구|강서구|고성군', place[0]):          # 시·도는 안 고르고 구만 고른 공고. 여러 시에 있는 구 이름은 쓰지 않는다
        c['where'] = '·'.join(place[:3])
    recruit, first, last, born = map(K.day, d['times'])
    c['start'], c['born'], c['rule'], c['read'], c['fp'] = recruit or '', born, K.RULE, K.TODAY, K.finger(L + [d['extra']])
    c['told'] = int(not w['why'].startswith('대상 칸'))                  # 대상이 글에도 적혀 있다
    c.update(K.period(L, born or K.TODAY, c['end'], c['title']), spans=spans(L, born or K.TODAY))
    if first and first[:7] >= max(recruit or '', K.TODAY)[:7] and (not last or first <= last and K.days(first, last) < 800):
        c['fld'] = [first[:7], last[:7] if last else '']          # 올린 사람이 고른 활동 기간. 모집보다 이르게 적힌 것은 해를 잘못 적은 것이다
    c['run'] = stay.stay(L, born or K.TODAY, c['end'])
    c['poster_src'] = d['poster'] or c['poster_src']
    c.update(K.links_of(d['body'], d['apply'], d['home']))
    return c


def collect(old):
    """새로 올라왔거나 제목, 마감이 바뀐 공고와, 다시 읽어 볼 차례가 된 공고(K.again)를 한 번에 하나씩 쉬어 가며 연다.
    잇달아 막히면 그만두고 다음 갱신 때 이어서 받는다"""
    out, blocked, opened, L = [], 0, 0, listed()
    if len(L) < max(1, len(old) // 4):                     # 갑자기 반의반으로 줄면 사이트 모양이 바뀐 것으로 본다
        raise RuntimeError(f'{len(L)}개뿐')
    back, shut = K.vanished(old, L, 1)
    L.update(back)
    more = K.again([c for i, c in old.items() if i[2:] in L], AGAIN) | {'lk' + i for i, a in back.items() if a.get('off')}
    for a in sorted(L.values(), key=lambda a: (K.calm(old.get('lk' + a['id']), a), a['recruitCloseAt'])):          # 새것과 바뀐 것부터
        prev, now = old.get('lk' + a['id']), basic(a)
        if prev and not prev.get('thin') and prev.get('rule') == K.RULE and prev['id'] not in more and (prev['title'], prev['end']) == (now['title'], now['end']):
            out.append({**{k: v for k, v in prev.items() if k != 'late'}, 'pop': now['pop'], 'rt': now['rt']})
            continue
        if blocked < 3 and opened < MAX:
            opened += 1
            try:
                now, blocked = K.keep_links(full(a, flat(K.next_data(K.get(f"{K.LK}/activity/{a['id']}")), a['id'])), prev), 0
            except Exception as e:
                print('상세 실패', a['id'], type(e).__name__, e)
                blocked += 1
                time.sleep(4)
            time.sleep(WAIT)
        out.append(K.kept(prev, now) if now.get('thin') else now)
    print('대외활동 연 공고', opened, '그중 다시 읽은 것', len(more), '목록', len(L), '막힘' if blocked >= 3 else '')
    return K.marked(out, L) + shut


# ── 위비티 ──────────────────────────────────────────────
def wevity(old):
    """링커리어에 없는 대외활동. 혜택, 장소, 활동 기간 칸이 따로 없어서 글과 포스터에서만 읽는다"""
    ms = lambda d: int(datetime.strptime(d + ' 23:59 +0900', '%Y-%m-%d %H:%M %z').timestamp() * 1000)

    def make(r, d):
        a = dict(id=r['id'], title=d['title'], organizationName=r['host'], recruitCloseAt=ms(d['end']), scrapCount=r['read'] // 200, recruitType='NORMAL', thumb=None)
        return full(a, dict(body=d['body'], targets=[w for w in d['who'] if w in K.WV_WHO], kinds=[], gains=[], regions=[], districts=[], extra='', apply='', home=d['home'], poster=(d['pics'] or [None])[0],
                            times=[ms(d['start']), None, None, ms(d['born'])]))
    both = K.ROOT / 'cache.json'
    return K.wv_new('대외활동', old, [*old.values(), *(json.loads(both.read_text('utf8')) if both.exists() else [])], make)


# ── 정리 ────────────────────────────────────────────────
def twins(a, b):
    """같은 곳에서 같은 활동을 다시 올린 것. 제목이 거의 같아도 기수나 시간이 다르면 다른 활동이다"""
    nums = lambda t: re.findall(r'\d+:\d\d', t) + re.findall(r'\d+', re.sub(r'\([^)]*\)|20\d\d|\d+:\d\d', '', t))
    return (not (a.get('solo') or b.get('solo')) and K.same_host(a['host'], b['host']) and nums(a['title']) == nums(b['title'])
            and SequenceMatcher(None, K.key(a['title']), K.key(b['title'])).ratio() > .92)


def merge(items):
    """두 번 넘게 올라온 활동은 가장 나중에 올라온 것 하나만 남긴다. 올라온 날은 처음 것을 써서 NEW 가 또 붙지 않게 한다.
    마감은 다시 올린 글이 맞으므로, 그 글이 확인이 안 됐고 옛 글의 확인된 마감도 다르면 싣지 않는다"""
    kept = []
    for c in sorted(sorted(items, key=lambda c: c.get('born') or '', reverse=True), key=lambda c: 'mate' in c):
        twin = next((o for o in kept if c.get('mate') == o['id'] or twins(o, c)), None)
        if twin:
            K.absorb(twin, c)
            twin['pop'] = max(twin['pop'], c['pop'])
            if twin['hold'] and not c['hold'] and c['end'] == twin['end'] and '서로 다름' not in twin['hold']:
                twin['ck'], twin['hold'] = c['ck'], ''
        else:
            kept.append(dict(c))
    return kept


def poster(c):
    """목록에 작게 나오는 그림이라 가로 220px 이면 넉넉하다"""
    path = POSTERS / f"{c['id']}.webp"
    if c.get('poster_src') == '':                  # fix.json 에서 뺀 그림(다른 공고의 포스터를 잘못 올린 것)
        path.unlink(missing_ok=True)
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


KEEP = ('id', 'title', 'host', 'url', 'can', 'no', 'few', 'lim', 'ck', 'memo', 'age', 'who', 'kind', 'gain', 'pay', 'where', 'run', 'start', 'end', 'at', 'born', 'pop', 'img')
NAME = {'u': '대학생', 'g': '대학원생', 'j': '졸업생', 'a': '모두'}


def who_hold(c):
    """포스터나 접수 양식에 적힌 대상이 사이트에 나갈 것보다 좁으면 그 까닭"""
    for name, p in (('포스터', c.get('pt') or {}), ('양식', c.get('pg') or {})):
        can = p.get('can', '')
        if can and ('a' in c['can'] and 'a' not in can or not c.get('told') and can != c['can'] or p.get('no') and 'g' in c['can']):
            return f"대상 확인: {name}에는 {'·'.join(NAME[k] for k in can)}" + (', 대학원생 안 됨' if p.get('no') else '')
        if p.get('age') and c.get('age') and p['age'].replace('만 ', '') != c['age'].replace('만 ', ''):
            return f"대상 확인: {name}에는 {p['age']}"
    return ''


def gained(c, f):
    """혜택은 칸만 믿지 않고 글, 포스터, 양식에도 적힌 것만 쓴다. gask 는 직접 열어 봐야 하는 것이고, fix.json 에 gain 을 적으면 끝난다"""
    if 'gain' in f or 'gs' not in c:
        return {'gask': []}
    got, ask = gain.settle(c['gain'], c['kind'], c['gs'], *((c.get(k) or {}).get('gs') for k in ('pt', 'pg')))
    got = gain.backed(got, {n for p in (c, c.get('pt'), c.get('pg')) for n in (p or {}).get('bw') or ()})
    return dict(gain=got, gask=ask + ['글 속 그림'] * bool(c.get('pic')))


def paid(c, f):
    """참가비 표시. 글이나 포스터에 금액까지 적혀 있으면 붙이고, 양식에만 있거나 보증금이면 직접 읽어 본다.
    fix.json 의 pay 는 화면에 나갈 말('참가비 45만원')이고, 0 이면 내는 돈이 없다는 뜻"""
    if 'pay' in f:
        return {}, []
    if c.get('pay'):                     # 올린 사람이 돈을 내는 활동이라고 골랐다. 금액은 읽고 적는다
        return {}, ['참가비']
    F = [(p or {}).get('fee', 0) for p in (c, c.get('pt'), c.get('pg'))]
    return dict(pay=1) if 2 in F[:2] else {}, ['참가비'] * any(F)


def spent(c):
    """활동 기간. 고른 칸만 있으면 틀릴 때가 많아서, 글이나 포스터, 양식에 적힌 것만 쓴다. fix.json 의 run 은 checked 에서 덮어쓴다"""
    return dict(run=stay.settle(c.get('fld'), *((p or {}).get('run') for p in (c, c.get('pt'), c.get('pg')))))


def sorts(c, f):
    """활동 종류 버튼이 글이나 제목과 다르면 글을 보고 fix.json 의 kind 로 정한다. 실제로 무엇을 하는 활동인지가 기준이다"""
    if 'kind' in f:
        return []
    more = [k for k, pat in NAMED.items() if k not in c['kind'] and re.search(pat, c['title'], re.I)]
    less = [k for k in c['kind'] if k != '기타' and k not in c.get('kw', WORD)] + ['기타'] * (len(c['kind']) > 1 and '기타' in c['kind'])
    return [f"종류: 지금 {', '.join(c['kind'])}" + f" / 제목에는 {', '.join(more)}" * bool(more) + f" / 글에 없는 것 {', '.join(less)}" * bool(less)] if more or less else []


def checked(c, f):
    """collect.py 의 checked 와 같다. 대상은 can, few, age, lim 으로 바로잡는다"""
    end, ck, hold, memo = K.by_hand(c, f)
    hold = hold or K.shifted(c, f, end)
    P = [c.get('pt') or {}, c.get('pg') or {}]
    more = {k: next((p[k] for p in P if p.get(k)), None) for k in ('no', 'age') if not c.get(k)}
    if 'g' in c['can']:
        more.pop('no', None)
    got, (pay, cost) = gained(c, f), paid(c, f)
    return {**c, **K.starts(c, f), **got, **pay, **spent(c), 'gask': got['gask'] + K.unsure(c, f) + cost + K.costly(c, f) + sorts(c, f), **{k: v for k, v in more.items() if v}, 'end': end, 'ck': ck, 'hold': hold, 'memo': memo or '',
            'whold': '' if {'can', 'few'} & f.keys() or '대상' in f.get('seen', '') else who_hold(c),
            **{k: v for k, v in f.items() if k not in ('same', 'end', 'ends', 'of', 'ck', 'seen', 'why', 'memo', 'drop', 'start', 'at')}}


def tidy(items, bad=None):
    """collect.py 의 tidy 와 같다. 청소년이나 어린이만 되는 것은 뺀다. few 는 예술인처럼 특정한 사람만 되는 것"""
    live = [c for c in merge(items) if c['can'] or c.get('thin') or c.get('few')]
    K.trusted(live)
    held = [c for c in live if c['hold'] or c['whold']]
    live = [c for c in live if not c['hold'] and not c['whold']]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(poster, live))
    bad = K.lapsed(live) if bad is None else bad
    for c in live:
        c['at'], more = K.shown_at(c)
        c['gask'] = c['gask'] + more
        c['start'] = K.shown_start(c)
        c['url'] = K.opens(c, bad)
        c['host'] = c.get('by') or ('' if c['host'].strip() == '링커리어' else c['host'])
    return live, held, bad


def main():
    POSTERS.mkdir(parents=True, exist_ok=True)
    old = {c['id']: c for c in json.loads(CACHE.read_text('utf8'))} if CACHE.exists() else {}
    items = list(old.values()) if '--다시정리' in sys.argv else collect(old)
    if '--다시정리' not in sys.argv:
        try:
            items += wevity({**old, **{c['id']: c for c in items}})
        except Exception as e:
            back = [c for i, c in old.items() if i[:2] == 'wv']
            print(f'위비티 실패: {type(e).__name__} {e} → 지난 자료 {len(back)}개 사용')
            items += back
    if '--다시정리' not in sys.argv:
        K.choose_links(items)
        K.look_posters(items, True)
        K.look_forms(items, True)
        K.confirm(items)
        K.look_inner(items, True)
    CACHE.write_text(json.dumps(items, ensure_ascii=False, indent=0), 'utf8', newline='\n')

    # 공고를 직접 열어 보고 바로잡은 값을 덧씌운다(대상, 대학원생 안 됨, 나이, 종류, 마감, 주소, 같은 활동)
    fix = json.loads((K.ROOT / 'fix.json').read_text('utf8'))
    items = [checked(c, fix.get(c['id'], {})) for c in items if not K.dropped(c, fix.get(c['id'], {}))]
    items = [c for c in items if c['end'] >= K.TODAY and not re.search(K.SKIP, c['title'], re.I)]
    ids = {c['id'] for c in items} | {i for i, f in fix.items() if f.get('drop')}
    items = [c for c in items if fix.get(c['id'], {}).get('same') not in ids]
    seen = json.loads(K.SEEN.read_text('utf8'))
    items = K.mates(items, seen, fix)
    full, held, bad = tidy(copy.deepcopy(items))
    live = K.looked('대외활동', tidy(K.known(items, seen, full), bad)[0], full, KEEP, seen, fix)
    K.park('대외활동', [c for c in held if c['id'] not in {x['id'] for x in live}])
    K.park('가려진 대외활동', [{**c, 'hold': K.hidden(c)} for c in live if K.hidden(c)], '사이트에는 그대로 두고 공식 화면을 볼 것')
    K.astray('대외활동', seen, fix, live, True, old.values())
    K.park('혜택', [{**c, 'hold': '더 확인: ' + ', '.join(c['gask'])} for c in full if c['gask'] and c['id'] in seen], '사이트에는 실었지만 혜택이나 지원 조건을 더 확인할 것')
    names = {c['id'] for c in live}
    for f in POSTERS.glob('*.webp'):
        if f.stem not in names:
            f.unlink()
    live.sort(key=lambda c: (c['end'], -c['pop']))
    when = json.loads(DATA.read_text('utf8'))['updated'] if '--다시정리' in sys.argv and DATA.exists() else K.NOW.strftime('%Y-%m-%d %H:%M')
    DATA.write_text(json.dumps(dict(updated=when, items=[{k: c[k] for k in KEEP if c.get(k) not in (None, '', 0, [])} for c in live]),
                               ensure_ascii=False, separators=(',', ':')), 'utf8', newline='\n')
    n = lambda k: sum(k in c['can'] for c in live)
    print('대외활동', len(live), '대학생', n('u'), '대학원생', n('g'), '모두', n('a'),
          '대학원생은 안 적힘', sum('g' not in c['can'] and not c.get('no') for c in live), '포스터 없음', sum(not c['img'] for c in live))


if __name__ == '__main__':
    main()
