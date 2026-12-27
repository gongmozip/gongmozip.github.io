# 링커리어, 씽굿에서 접수 중인 공모전을 모아 site/data/contests.json 과 작은 포스터를 만든다.
# 매일 한 번 실행. 이미 아는 공고의 상세 화면과 포스터는 다시 받지 않는다.
# 한쪽 사이트가 실패하면 그쪽은 어제 자료를 그대로 쓴다. 둘 다 실패하면 파일을 건드리지 않고 오류로 끝낸다.
import html, io, json, re, socket, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

from PIL import Image

from who import grad_of, students_only, text_of

ROOT = Path(__file__).resolve().parent
SITE = ROOT / 'site'
DATA = SITE / 'data' / 'contests.json'
POSTERS = SITE / 'posters'
KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
TODAY = NOW.strftime('%Y-%m-%d')
HORIZON = (NOW + timedelta(days=200)).strftime('%Y-%m-%d')  # 이보다 먼 상시 모집은 달력에 넣지 않는다
UA = {'User-Agent': 'Mozilla/5.0 (compatible; contest-calendar/1.0)'}
CACHE = ROOT / 'cache.json'                        # 합치기 전 원자료
LK_MAX, LK_WAIT = 400, 1.2                          # 하루에 새로 열 공고 수, 사이 쉬는 초
LK = 'https://linkareer.com'
TC = 'https://www.thinkcontest.com'

# 화면에 보일 분야 여섯 개로 묶는다
FIELDS = [
    ('영상·사진', r'영상|사진|UCC|숏폼'),
    ('디자인', r'디자인|미술|공예|캐릭터|만화|웹툰|건축'),
    ('기획·마케팅', r'기획|아이디어|광고|마케팅|네이밍|슬로건|창업'),
    ('글·논문', r'문학|수기|논문|학술|시나리오|리포트'),
    ('IT·과학', r'게임|소프트웨어|과학|공학|IT|데이터'),
]
TC_FIELD = dict(zip([f'CCFD{i:03}' for i in range(1, 19)],
    '건축 게임/소프트웨어 과학 광고/마케팅 기획/아이디어 네이밍/슬로건 논문 대회 디자인 만화/캐릭터 문학/수기 미술 사진 영상/UCC 음악 이벤트 취업/창업 해외'.split()))
TC_TARGET = {1: '어린이', 2: '초등학생', 3: '중학생', 4: '고등학생', 5: '청소년', 6: '대학생', 7: '대학원생',
             8: '일반인', 9: '기업', 10: '누구나', 11: '지역 제한'}
TC_SIZE = {'AWSZ001': '1억 원 이상', 'AWSZ002': '5천만 원 이상', 'AWSZ003': '3천만 원 이상',
           'AWSZ004': '1천만 원 이상', 'AWSZ005': '1천만 원 미만'}


def get(url, body=None, tries=3):
    head = dict(UA)
    if body is not None:
        body = json.dumps(body).encode()
        head.update({'Content-Type': 'application/json; charset=utf-8', 'X-Requested-With': 'XMLHttpRequest'})
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, body, head), timeout=25) as r:
                return r.read()
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(1.5 * (n + 1))


def clean(s):
    s = re.sub(r'[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\uFEFF]', '', html.unescape(s or ''))   # 제목 앞 그림 문자는 뺀다
    return re.sub(r'\s+', ' ', s).strip()


def fields_of(names):
    joined = ' '.join(names)
    return [f for f, pat in FIELDS if re.search(pat, joined)] or ['기타']


def won_text(man):
    if man >= 10000:
        rest = man % 10000
        return f'{man // 10000}억' + (f' {rest:,}만' if rest else '') + ' 원'
    return f'{man:,}만 원'


def won_parse(s):
    """'1억 2천만원', '1,000만원', '40만원 상당', '5000000원' → 만 원 단위 숫자. 모르면 0"""
    s = re.sub(r'[,\s]', '', s or '')
    if re.search(r'달러|크레딧|포인트|\$', s) and '만원' not in s:
        return 0
    if m := re.match(r'(\d{5,})$', s):                    # 숫자만 적힌 경우는 원 단위
        return int(m[1]) // 10000
    s = re.sub(r'(^|[^0-9])(일?)천만', r'\g<1>1천만', s)
    m = re.search(r'(?:(\d+(?:\.\d+)?)억)?(?:(\d+)천)?(?:(\d+)백)?(\d+)?만원?|(\d+(?:\.\d+)?)억|(\d{5,})원', s)
    if not m:
        return 0
    if m[6]:
        return int(m[6]) // 10000
    if m[5]:
        return int(float(m[5]) * 10000)
    return int(float(m[1] or 0) * 10000 + int(m[2] or 0) * 1000 + int(m[3] or 0) * 100 + int(m[4] or 0))


def marks(body):
    """본문은 저장하지 않고 표시만 남긴다. '공': 스스로 공모전이나 대회라고 적음, '상': 시상이나 심사가 있음"""
    t = re.sub(r'<[^>]+>', ' ', html.unescape(body or ''))
    return ('공' if re.search(r'공모전\s*(입니다|을\s*(개최|진행)|에\s*참)|경연\s*대회|경진\s*대회', t) else '') + \
           ('상' if re.search(r'시상|상금|수상|심사', t) else '')


# ── 제목을 누르면 열리는 주소 ───────────────────────────────
# 공고에 적힌 접수 주소와 홈페이지를 한 번씩 열어 보고, 공모전을 연 곳의 화면 중 가장 알맞은 것을 고른다
LISTS = r'linkareer\.com|thinkcontest\.com|wevity\.com|all-con\.co\.kr|allforyoung\.com|campuspick\.com|contestkorea\.com'
FORMS = r'forms\.gle|docs\.google\.com|form\.naver\.com|naver\.me|walla\.my|moaform\.com|tally\.so|onoffmix\.com'
CLOSED = r'accounts\.google\.com|nid\.naver\.com|band\.us|open\.kakao\.com'       # 로그인이나 가입을 해야 보이는 곳
FRONT = r'[^/]+(/|/(main|index|home|kr|ko)(/|\.\w+)?)?|(www\.)?(instagram|facebook|blog\.naver|cafe\.naver|cafe\.daum)\.(com|net)/[^/]+/?'


def urls_in(*texts):
    """글에서 홈페이지 주소만 뽑는다. 메일 주소, 전화번호, 공고를 모아 둔 사이트는 버린다"""
    out = []
    for t in texts:
        for u in re.findall(r'https?://[^\s<>"\'()\[\]]+|(?<![@\w./])www\.[^\s<>"\'()\[\]]+', html.unescape(t or '')):
            u = (u if u.startswith('http') else 'http://' + u).rstrip('.,;')
            u = re.sub(r'(?<=[?&])(utm_\w+|igshid?|fbclid|__pwa)=[^&#]*&?', '', u)      # 어디서 눌렀는지 적힌 꼬리표
            u = re.sub(r'[?&]+(?=#|$)', '', u)
            if u not in out and not re.search(LISTS, u):
                out.append(u)
    return out


def get_once(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=12)


def links_of(body, *texts):
    """접수 칸과 홈페이지 칸의 주소(links), 본문에만 적힌 주소(more)"""
    links = urls_in(*texts)
    return dict(links=links, more=[u for u in urls_in(re.sub(r'<[^>]+>', ' ', html.unescape(body or '')))
                                   if u not in links and 'drive.google' not in u][:5])


def look(u, title):
    """화면을 열어 공모전 이름이 얼마나 나오는지 본다(0~1).
    막혀서 못 읽으면 0. 없어졌거나, 로그인해야 보이거나, 파일이 바로 받아지는 주소면 None"""
    try:
        host = urlsplit(u).hostname
        u = quote(u.replace(host, host.encode('idna').decode(), 1), safe=":/?#[]@!$&'()*+,;=%~")
        with get_once(u) as r:
            if re.search(CLOSED, r.geturl()) or 'html' not in r.headers.get('Content-Type', 'html'):
                return None
            if m := re.search(r'form\.naver\.com/response/([\w-]+)', r.geturl()):       # 네이버 양식은 로그인해야 보이면 여기서 401을 준다
                get_once(f'https://survey-api.naver.com/api/form/surveys/{m[1]}/access?ignoreCount=true')
            b = r.read(600000)
    except urllib.error.HTTPError as e:
        return None if e.code in (401, 404, 410) or e.code >= 500 else 0
    except urllib.error.URLError as e:
        return None if isinstance(e.reason, socket.gaierror) else 0
    except (AttributeError, UnicodeError):
        return None
    except Exception:
        return 0
    t = min((b.decode(e, 'replace') for e in ('utf8', 'cp949')), key=lambda t: t.count('\ufffd')).lower()     # 글자가 덜 깨지는 쪽
    if len(t) < 3000 and re.search(r'alert\([^)]*(존재하지|없는|없습니다|삭제|잘못)', t):       # 지워진 글
        return None
    w = re.findall(r'[0-9a-z가-힣]{2,}', re.sub(r'20\d\d년?|제?\s*\d+\s*회|공모전?', '', title.lower()))
    return sum(x in t for x in w) / max(1, len(w))


def official(title, links, more=()):
    """(주소, 순위). 공모전 이름이 나오는 화면 0, 접수 양식 1, 그 밖의 안쪽 화면 2, 홈페이지나 계정 첫 화면 3, 없으면 9.
    첫 화면밖에 없으면 공고 본문에 적힌 주소(more) 가운데 공모전 이름이 나오는 화면을 쓴다"""
    best = ('', 9)
    for u in links:
        s, p = look(u, title), urlsplit(u)
        if s is None:
            continue
        front = re.fullmatch(FRONT, p.netloc + p.path) and not p.query
        rank = 1 if re.search(FORMS, u) else 0 if s >= .6 else 3 if front else 2
        best = min(best, (u, rank), key=lambda b: b[1])
    if best[1] >= 3:
        best = next(((u, 1) for u in more if (look(u, title) or 0) >= .6), best)
    safe = best[0].replace('http://', 'https://', 1)         # https 로도 똑같이 열리면 그쪽을 쓴다
    if safe != best[0] and (look(safe, title) or 0) >= (look(best[0], title) or .01):
        best = (safe, best[1])
    return best


def choose_links(items):
    """아직 못 고른 공고만 열어 본다. 하나도 안 열리면 비워 두고(원래 공고로 감) 다음 갱신 때 다시 해 본다"""
    todo = [c for c in items if (c.get('links') or c.get('more')) and not c.get('link') and c['end'] >= TODAY]
    with ThreadPoolExecutor(12) as ex:
        for c, (link, rank) in zip(todo, ex.map(lambda c: official(c['title'], c['links'], c.get('more', ())), todo)):
            c['link'], c['rank'] = link, rank
    print('공식 주소 새로 확인', len(todo), '못 찾음', sum(not c['link'] for c in todo))


WIDE = {'누구나', '일반인', '직장인/일반인'}


def only_student(c):
    """대상 칸에 대학생만 있는 공고. 대학원생이 되는지는 글을 읽어야 안다"""
    return '대학생' in c['who'] and not (WIDE | {'대학원생'}) & set(c['who'])


def day(ms):
    return datetime.fromtimestamp(ms / 1000, KST).strftime('%Y-%m-%d') if ms else None


def next_data(page):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page.decode('utf8'), re.S)
    return json.loads(m[1])['props']['pageProps']['__APOLLO_STATE__']


# ── 링커리어 ─────────────────────────────────────────────
def linkareer(old):
    listed = {}
    for page in range(1, 40):
        st = next_data(get(f'{LK}/list/contest?filterBy_activityTypeID=3&filterBy_status=OPEN'
                           f'&orderBy_direction=DESC&orderBy_field=CREATED_AT&page={page}'))
        root = next(v for k, v in st['ROOT_QUERY'].items() if k.startswith('activities('))
        nodes = [st[n['__ref']] for n in root['nodes']]
        listed.update({n['id']: {**n, 'thumb': (st.get((n.get('thumbnailImage') or {}).get('__ref')) or {}).get('url')} for n in nodes})
        if len(nodes) < 20 or len(listed) >= root['totalCount']:
            break
        time.sleep(.3)

    def basic(a):          # 상세를 못 열었을 때: 목록에 있는 것만. thin 표시가 있으면 다음에 다시 연다
        if not a['recruitCloseAt']:
            return None
        return dict(id='lk' + a['id'], src='링커리어', url=f"{LK}/activity/{a['id']}", title=clean(a['title']),
                    host=clean(a['organizationName']), who=[], man=0, prize='', start='', end=day(a['recruitCloseAt']),
                    field=fields_of([a['title']]), pop=a['scrapCount'], poster_src=a.get('thumb'), thin=True)

    def known(prev):       # 다시 열지 않아도 되는 공고. 대상 칸이 글과 맞는지(대학생만이면 grad, 누구나면 stu)까지 읽었어야 한다
        return (prev and not prev.get('thin') and ('grad' in prev or not only_student(prev))
                and ('stu' in prev or not WIDE & set(prev['who']) or is_etc(prev)))

    def detail(a):
        prev = old.get('lk' + a['id'])
        end = datetime.fromtimestamp(a['recruitCloseAt'] / 1000, KST).strftime('%Y-%m-%d') if a['recruitCloseAt'] else None
        if not end:
            return None
        if known(prev) and prev['end'] == end and prev['title'] == clean(a['title']):
            return {**prev, 'pop': a['scrapCount']}
        st = next_data(get(f"{LK}/activity/{a['id']}"))
        d = st['Activity:' + a['id']]
        names = lambda key: [clean(st[r['__ref']]['name']) for r in d.get(key) or []]
        who = [{'대상 제한 없음': '누구나'}.get(t, t) for t in names('targets')]
        man = int(d.get('tenThousandUnitOfReward') or 0)
        start = d.get('recruitStartAt')
        poster = next((st[f['__ref']]['url'] for f in d.get('files') or []
                       if st[st[f['__ref']]['type']['__ref']]['name'] == '포스터'), None)
        if not poster and d.get('thumbnailImage'):
            poster = st[d['thumbnailImage']['__ref']]['url']
        text = (st.get((d.get('detailText') or {}).get('__ref')) or {}).get('text')
        return dict(id='lk' + a['id'], src='링커리어', url=f"{LK}/activity/{a['id']}", title=clean(a['title']), grad=grad_of(clean(a['title']), text), stu=students_only(clean(a['title']), text_of(text)),
                    host=clean(a['organizationName']), who=who, man=man, prize=won_text(man) if man else '',
                    start=datetime.fromtimestamp(start / 1000, KST).strftime('%Y-%m-%d') if start else '',
                    end=end, field=fields_of(names('categories')), pop=a['scrapCount'], poster_src=poster, born=day(d.get('createdAt')),
                    sig=marks(text), **links_of(text, d.get('applyDetail'), d.get('homepageURL')))

    # 새 공고만 한 번에 하나씩, 쉬어 가며 연다. 잇달아 막히면 그날은 그만두고 나머지는 다음 날 이어서 받는다.
    # 마감이 가까운 것부터 읽고, 읽는 대로 cache.json 에 저장한다.
    out, blocked, opened = [], 0, 0
    for a in sorted(listed.values(), key=lambda a: a['recruitCloseAt'] or 9e15):
        prev = old.get('lk' + a['id'])
        fresh = known(prev) and prev['title'] == clean(a['title']) and prev['end'] == day(a['recruitCloseAt'])
        if not fresh and (blocked >= 3 or opened >= LK_MAX):
            if c := prev or basic(a):
                out.append(c)
            continue
        try:
            c = detail(a)
            blocked = 0
        except Exception as e:
            print('상세 실패', a['id'], type(e).__name__, e)
            blocked += 1
            c = prev or basic(a)
            time.sleep(4)
        if c:
            out.append(c)
        if not fresh:
            opened += 1
            time.sleep(LK_WAIT)
            if c and c is not prev:
                old[c['id']] = c
                CACHE.write_text(json.dumps(list(old.values()), ensure_ascii=False, indent=0), 'utf8', newline='\n')
    print('링커리어 새로 연 공고', opened, '목록', len(listed), '막힘' if blocked >= 3 else '')
    return out


# ── 씽굿 ────────────────────────────────────────────────
def thinkgood(old):
    out = {}

    def page(n):
        return json.loads(get(TC + '/thinkgood/user/contest/subList.do', dict(
            currentPageNo=n, recordsPerPage=10, searchStatus='Y', sidx='d_day', sord='DESC',
            contest_field='', host_organ='', enter_qualified='', award_size='')))['listJsonData'] or []

    done = False
    for first in range(1, 100, 3):
        with ThreadPoolExecutor(3) as ex:
            rows = [r for p in ex.map(page, range(first, first + 3)) for r in p]
        for r in rows:
            if r['process'] == 'END':
                done = True
                continue
            if r['reg_type'] != 'contest' or not r['finish_dt']:
                continue
            codes = [int(c[-3:]) for c in (r['enter_qualified'] or '').split(',') if c]
            who = ['누구나'] if 10 in codes or set(range(1, 9)) <= set(codes) else [TC_TARGET[c] for c in codes if c in TC_TARGET]
            raw = clean(r['prize_money'])
            man = won_parse(raw)
            out[r['contest_pk']] = dict(
                id=f"tc{r['contest_pk']}", src='씽굿', title=clean(r['program_nm']), host=clean(r['host_company']),
                url=f"{TC}/thinkgood/user/contest/view.do?contest_pk={r['contest_pk']}",
                who=who, grad=grad_of(clean(r['program_nm']), r['competition_syllabus']), stu=students_only(clean(r['program_nm']), text_of(r['competition_syllabus'])), man=man, prize=won_text(man) if man else TC_SIZE.get(r['award_size'], ''),
                start=(r['accept_dt'] or '')[:10], end=r['finish_dt'][:10],
                field=fields_of([TC_FIELD.get(c, '') for c in (r['contest_field'] or '').split(',')]),
                pop=(r['hit'] or 0) // 40, sig=marks(r['competition_syllabus']), born=(r.get('putup_sdt') or '')[:10],
                poster_src=f"{TC}/thinkgood/common/display.do?filepath={r['poster_path']}&filename={r['poster_name']}&filegubun=poster"
                if r['poster_name'] else None, **links_of(r['competition_syllabus'], r.get('hompage_url')))
            new, prev = out[r['contest_pk']], old.get(f"tc{r['contest_pk']}", {})
            if prev.get('links') == new['links'] and prev.get('link'):        # 어제 고른 주소를 그대로
                new['link'], new['rank'] = prev['link'], prev['rank']
        if done or not rows:
            break
    return list(out.values())


# ── 정리 ────────────────────────────────────────────────
def key(title):
    t = re.sub(r'\[[^\]]*\]|\([^)]*\)|〈|〉|20\d\d년?|제?\s*\d+\s*회|공모전|작품\s*공모|공모$', '', title)
    return re.sub(r'[^0-9a-z가-힣]', '', t.lower())


def same_host(a, b):
    a, b = (re.sub(r'\([^)]*\)|㈜|주식회사|재단법인|사단법인|\s', '', x).lower() for x in (a, b))
    return len(a) > 1 and a == b or min(len(a), len(b)) > 2 and (a in b or b in a)


def same(a, b):
    x, y = key(a['title']), key(b['title'])
    if min(len(x), len(y)) < 4:
        return x == y
    alike, other = SequenceMatcher(None, x, y).ratio(), a['src'] != b['src']
    host = same_host(a['host'], b['host'])
    return (alike > .84 or other and (x in y or y in x) or other and host and alike > .62
            or bool(other and host and a['man'] and a['man'] == b['man'] and a['start'] == b['start']))


def days(a, b):
    return (datetime.strptime(b, '%Y-%m-%d') - datetime.strptime(a, '%Y-%m-%d')).days


def relisted(a, b):
    """마감일이 다르게 적힌 채 두 번 올라온 같은 공모전. 주최가 같고, 제목이 똑같거나 접수 시작일까지 같을 때만"""
    if not same_host(a['host'], b['host']):
        return False
    x, y, gap = key(a['title']), key(b['title']), abs(days(a['end'], b['end']))
    return (len(x) > 7 and x == y and gap <= 60
            or bool(a['start']) and a['start'] == b['start'] and gap <= 3
            and (SequenceMatcher(None, x, y).ratio() > .75 or bool(a['man']) and a['man'] == b['man']))


def absorb(twin, c):
    """두 곳에 올라온 공모전이면 더 알맞은 주소와 더 먼저 올라온 날을 남긴다(모르면 옛것으로 본다).
    fix.json 의 rank -1 은 원래 공고로 두라는 뜻"""
    twin['born'] = min(twin.get('born') or '', c.get('born') or '')
    if c.get('rank', 9) < twin.get('rank', 9):
        twin['link'], twin['rank'] = c['link'], c['rank']


def merge(items):
    """같은 공모전이 두 번 있으면 하나로. 정보가 빈 칸은 서로 채운다.
    마감일이 다르면 많이 적힌 날짜를, 수가 같으면 놓치지 않게 빠른 날짜를 쓴다."""
    kept = []
    for c in sorted(items, key=lambda c: c['src'] != '링커리어'):
        twin = next((o for o in kept if o['end'] == c['end'] and same(o, c) or relisted(o, c)), None)
        if twin:
            for f in ('prize', 'man', 'who', 'start', 'poster_src'):
                twin[f] = twin[f] or c[f]
            g = 1 if '대학원생' in c['who'] else c.get('grad')     # 씽굿에는 대학원생 칸이 따로 있어서, 한쪽에만 적혀 있어도 안다
            if g is not None and not twin.get('grad'):
                twin['grad'] = g
            twin['stu'] = twin.get('stu') or c.get('stu') or ''
            absorb(twin, c)
            twin['ends'].append(c['end'])
        else:
            kept.append({**c, 'ends': [c['end']]})
    for o in kept:
        ends = o.pop('ends')
        o['end'] = max(sorted(set(ends)), key=ends.count)
    return kept


# ── 공모전과 상시·기타 나누기 ─────────────────────────────
# 달력에는 작품이나 아이디어를 내고 겨루는 것만 남긴다. 나머지는 지우지 않고 '상시·기타'에 모은다
CONTEST = r'공모전|경진대회|콘테스트|contest|해커톤'
STAGE = (r'콩쿠르|콩쿨|piano competition|마라톤|러닝|audition|가요제|가수|싱어송라이터|시낭송|말하기 대회|퍼레이드'
         r'|(댄스|무용|합창|밴드|노래|가창|치어리딩|태권도|바둑) ?(경연|대회|페스티벌)')
JOIN = (r'장학생|입주기업|수강생|교육생|서포터즈|기자단|체험단|탐정단|발표자|유튜버|크리에이터 모집|내일배움카드|연구과제|지원사업|지원 ?프로젝트'
        r'|전시 지원|전시회|초대전|개인전|국제전(?!자)|open call|작가 모집|작가 공모|작가 \d+명|출간 작가|이벤트|설문|매주')
WORK = r'공모|챌린지|challenge|competition|대회|메이커톤|아이디어톤|게임잼|신춘문예|문학상|신인상|award|어워드|어워즈|영화제|영상제|사진전|등단'


def is_etc(c):
    has = lambda pat: re.search(pat, c['title'], re.I)
    if 'etc' in c:                                       # fix.json 에 손으로 정해 둔 것
        return bool(c['etc'])
    if has(r'상시|수시 ?(접수|모집)') or c['start'] and days(c['start'], c['end']) > 200:
        return True                                      # 반년 넘게 열어 두는 것
    if has(CONTEST):
        return False
    if has(STAGE):
        return not has('작곡|작사')                         # 곡이나 가사를 내는 건 공모전
    if has(JOIN):
        return True
    if has('참가자|참여자'):                                # 사람을 뽑는 모집. 본문에 공모전이라고 적혀 있으면 공모전
        return '공' not in c.get('sig', '')
    return not (has(WORK) or c['man'] or '상' in c.get('sig', ''))


def poster(c):
    """세로 480px 안쪽의 작은 webp. 실패하면 포스터 없이 보여 준다."""
    path = POSTERS / f"{c['id']}.webp"
    if not path.exists() and c['poster_src']:
        try:
            im = Image.open(io.BytesIO(get(c['poster_src'], tries=2)))
            im = im.convert('RGBA')
            bg = Image.new('RGB', im.size, 'white')
            bg.paste(im, mask=im.split()[3])
            if bg.height > bg.width * 1.6:         # 아주 긴 안내 그림은 윗부분만
                bg = bg.crop((0, 0, bg.width, int(bg.width * 1.414)))
            bg.thumbnail((340, 480), Image.LANCZOS)
            bg.save(path, 'WEBP', quality=72, method=5)
        except Exception as e:
            print('포스터 실패', c['id'], type(e).__name__)
    c['img'] = path.exists()


def shape(c):
    """포스터 윗부분의 밝기 모양을 256칸 0과 1로. 같은 포스터인지 견줄 때 쓴다."""
    im = Image.open(POSTERS / f"{c['id']}.webp").convert('L')
    im = im.crop((0, 0, im.width, min(im.height, int(im.width * 1.2)))).resize((17, 16), Image.LANCZOS)
    px = im.tobytes()
    return [px[y * 17 + x + 1] > px[y * 17 + x] for y in range(16) for x in range(16)]


def merge_posters(live):
    """제목은 다르게 적혔어도 포스터와 마감일이 같으면 같은 공모전이다."""
    kept, marks = [], {}
    for c in live:
        m = shape(c) if c['img'] else []
        # 거의 빈 그림(40칸 미만)은 서로 닮아 보이므로 견주지 않는다
        twin = next((o for o in kept if sum(m) > 40 and o['end'] == c['end'] and marks[o['id']]
                     and sum(x != y for x, y in zip(m, marks[o['id']])) <= 12), None)
        if twin:
            for f in ('prize', 'man', 'who', 'start'):
                twin[f] = twin[f] or c[f]
            absorb(twin, c)
        else:
            kept.append(c)
            marks[c['id']] = m if sum(m) > 40 else []
    return kept


def main():
    POSTERS.mkdir(parents=True, exist_ok=True)
    DATA.parent.mkdir(parents=True, exist_ok=True)
    old = {c['id']: c for c in json.loads(CACHE.read_text('utf8'))} if CACHE.exists() else {}
    items, failed = [], []
    for name, fn, pre in (('링커리어', linkareer, 'lk'), ('씽굿', thinkgood, 'tc')):
        before = [c for i, c in old.items() if i.startswith(pre)]
        if '--다시정리' in sys.argv:       # 새로 받지 않고 지난 자료로 화면 자료만 다시 만든다
            items += before
            continue
        try:
            got = fn(old)
            # 갑자기 반의반으로 줄면 사이트 모양이 바뀐 것으로 보고 어제 자료를 지킨다
            if len(got) < max(1, len(before) // 4):
                raise RuntimeError(f'{len(got)}개뿐')
        except Exception as e:
            print(f'{name} 실패: {type(e).__name__} {e} → 지난 자료 {len(before)}개 사용')
            failed.append(name)
            got = before
        print(name, len(got))
        items += got
    if len(failed) == 2:
        sys.exit('두 사이트 모두 실패해서 아무것도 바꾸지 않았습니다.')
    choose_links(items)
    CACHE.write_text(json.dumps(items, ensure_ascii=False, indent=0), 'utf8', newline='\n')

    # 공고를 직접 열어 보고 바로잡은 값(마감일, 같은 공모전, 나누기, 누르면 열릴 주소)을 덧씌운다
    fix = json.loads((ROOT / 'fix.json').read_text('utf8'))
    items = [{**c, **{k: v for k, v in fix.get(c['id'], {}).items() if k in ('end', 'etc', 'who', 'grad', 'link', 'rank')}, **({'stu': ''} if 'who' in fix.get(c['id'], {}) else {})} for c in items]
    ids = {c['id'] for c in items if c['end'] >= TODAY}
    items = [c for c in items if fix.get(c['id'], {}).get('same') not in ids]
    # 끝난 옛 공고는 먼저 뺀다(합치면 접수를 연장한 공모전이 사라진다). 기획사 오디션은 싣지 않는다
    live = merge([c for c in items if TODAY <= c['end'] <= HORIZON and not re.search('오디션|슈퍼스타K', c['title'])])
    # 대학생이 낼 수 있는 것만. 대상이 비어 있으면 남긴다
    ok = {'누구나', '대학생', '대학원생', '일반인'}
    live = [c for c in live if not c['who'] or ok & set(c['who']) or any('대학' in w or '누구나' in w for w in c['who'])]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(poster, live))
    live = merge_posters(live)
    for c in live:             # 주최 칸에 모은 사이트 이름만 적힌 공고는 비워 둔다
        if c['man'] > 100000:      # 10억 원이 넘으면 잘못 적힌 금액으로 보고 비운다(65억 원으로 적힌 작곡 공모전이 있었다)
            c['man'], c['prize'] = 0, ''
        if c.get('stu') and {'누구나', '대학생'} & set(c['who']) and WIDE & set(c['who']):     # 대상 칸은 '누구나'인데 글에는 학생만 된다고 적힌 공모전
            c['who'] = ['대학생'] + ['대학원생'] * ('g' in c['stu'])
        if only_student(c):         # 대학원생도 된다고 적혀 있으면 대상에 더하고, 학부생만 되면 no, 글을 아직 못 읽었으면 yet
            g = c['grad'] if 'grad' in c else grad_of(c['title'], '') or None
            c.update(dict(yet=1) if g is None else dict(who=c['who'] + ['대학원생']) if g > 0 else dict(no=1) if g else {})
        if is_etc(c):
            c['etc'] = 1
        else:
            c.pop('etc', None)
        c['url'] = c.get('link') or c['url']         # 공식 주소가 없으면 원래 공고
        if not c.get('born'):       # 올라온 날(NEW 표시와 최신순에 쓴다)을 모르면 칸을 비운다. 최신순에서는 맨 뒤로 간다
            c.pop('born', None)
        c['host'] = '' if c['host'].strip() in ('링커리어', '씽굿') else c['host']
    live.sort(key=lambda c: (c['end'], -c['pop']))
    names = {c['id'] for c in live}
    for f in POSTERS.glob('*.webp'):
        if f.stem not in names:
            f.unlink()
    # 새로 받지 않았으면 화면의 확인 시각도 그대로 둔다
    when = json.loads(DATA.read_text('utf8'))['updated'] if '--다시정리' in sys.argv and DATA.exists() else NOW.strftime('%Y-%m-%d %H:%M')
    DATA.write_text(json.dumps(dict(updated=when, stale=failed,
        items=[{k: v for k, v in c.items() if k not in ('poster_src', 'thin', 'sig', 'grad', 'stu', 'links', 'more', 'link', 'rank')} for c in live]), ensure_ascii=False, separators=(',', ':')), 'utf8', newline='\n')
    print('공모전', sum('etc' not in c for c in live), '상시·기타', sum('etc' in c for c in live), '포스터 없음', sum(not c['img'] for c in live), '상금 모름', sum(not c['prize'] for c in live))


if __name__ == '__main__':
    main()
