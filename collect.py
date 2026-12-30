# 링커리어, 씽굿, 위비티에서 접수 중인 공모전을 모아 site/data/contests.json 과 작은 포스터를 만든다.
# 매일 한 번 실행. 이미 아는 공고의 상세 화면과 포스터는 다시 받지 않는다.
# 한쪽 사이트가 실패하면 그쪽은 어제 자료를 그대로 쓴다. 둘 다 실패하면 파일을 건드리지 않고 오류로 끝낸다.
import copy, hashlib, html, io, json, re, socket, ssl, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

from PIL import Image

import form, gain, notice, poster as ocr, prize, stay
from who import asked, began, campus, eligible, grad_of, grad_said, limit, narrow, only_for, period, spans, students_only, text_of, told, who_of, wide

ROOT = Path(__file__).resolve().parent
SITE = ROOT / 'site'
DATA = SITE / 'data' / 'contests.json'
POSTERS = SITE / 'posters'
KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
TODAY = NOW.strftime('%Y-%m-%d')
SOON = (NOW + timedelta(days=14)).strftime('%Y-%m-%d')
HORIZON = (NOW + timedelta(days=400)).strftime('%Y-%m-%d')  # 마감이 이보다 먼 공고는 자리만 차지하는 상시 모집으로 보고 넣지 않는다(200일이던 때는 내년 가을에 닫는 문학상과 사진 공모전이 빠졌다)
UA = {'User-Agent': 'Mozilla/5.0 (compatible; contest-calendar/1.0)'}
CACHE = ROOT / 'cache.json'                        # 합치기 전 원자료
HOLD = ROOT / 'hold.json'                          # 확인이 안 끝나서 사이트에 싣지 않은 공고와 그 까닭
SEEN = ROOT / 'seen.json'                          # 직접 읽고 원문과 맞대 본 공고와 그때 화면에 보이던 값. 확인도구/적기.py 가 적고, 갱신은 읽기만 한다
LK_MAX, LK_WAIT, LK_AGAIN = 400, 2, 0           # 한 번에 열 공고 수, 사이 쉬는 초, 그중 다시 읽어 볼 공고 수(0 = 이미 실은 공고는 다시 읽지 않고 새 공고만 연다. 12월 28일 결정)
GONE_MAX, OFF = 40, '원래 공고가 내려감: '           # 한 번에 이만큼 넘게 사라지면 사이트 모양이 바뀐 것으로 보고 지난 자료를 지킨다
LK = 'https://linkareer.com'
TC = 'https://www.thinkcontest.com'
WV = 'https://www.wevity.com'

# 화면에 보일 분야 여섯 개로 묶는다
FIELDS = [
    ('영상·사진', r'영상|사진|UCC|숏폼'),
    ('디자인', r'디자인|미술|공예|캐릭터|만화|웹툰|건축'),
    ('기획·마케팅', r'기획|아이디어|광고|마케팅|네이밍|슬로건|창업'),
    ('글·논문', r'문학|수기|논문|학술|시나리오|리포트'),
    ('IT·과학', r'게임|소프트웨어|과학|공학|IT|데이터'),
]
# 올린 사람이 고른 칸은 자주 틀린다(제목은 '영상·사진 공모전'인데 기획만 고른 것). 제목에 적힌 것과 견줘 다르면 읽는 사람에게 알린다
TOLD = [
    ('영상·사진', r'영상|사진|숏폼|쇼츠|영화|UCC|뮤직비디오|music video|필름|다큐|드라마'),
    ('디자인', r'디자인|design|캐릭터|로고|포스터|웹툰|만화|일러스트|그림|미술|공예|마스코트|상징물'),
    ('기획·마케팅', r'아이디어|명칭|교명|네이밍|슬로건|문구|창업|기획|마케팅|광고|홍보'),
    ('글·논문', r'수기|문학|논문|소설|신춘문예|신인상|에세이|동화|극본|희곡|시나리오|백일장|독후감|스토리'),
    ('IT·과학', r'해커톤|데이터|소프트웨어|메이커톤|게임 ?개발|개발 ?공모'),
]
TC_FIELD = dict(zip([f'CCFD{i:03}' for i in range(1, 19)],
    '건축 게임/소프트웨어 과학 광고/마케팅 기획/아이디어 네이밍/슬로건 논문 대회 디자인 만화/캐릭터 문학/수기 미술 사진 영상/UCC 음악 이벤트 취업/창업 해외'.split()))
TC_TARGET = {1: '어린이', 2: '초등학생', 3: '중학생', 4: '고등학생', 5: '청소년', 6: '대학생', 7: '대학원생',
             8: '일반인', 9: '기업', 10: '누구나', 11: '지역 제한'}
WV_WHO = ('제한없음', '일반인', '대학생', '대학원생', '청소년', '어린이')               # '기타'는 아무것도 알려 주지 않아서 버린다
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


def fields_of(names, title=''):
    # '캐릭터/만화/게임'은 한 칸이라, 제목에 게임이 있으면 게임만, 없으면 캐릭터와 만화만 본다
    joined = ' '.join(re.sub('캐릭터|만화' if '게임' in title else '게임', '', n) if re.search('캐릭터|만화', n) else n for n in names)
    return [f for f, pat in FIELDS if re.search(pat, joined)] or ['기타']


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
SHORT = r'naver\.me|bit\.ly|buly\.kr|me2\.do|url\.kr|han\.gl|vo\.la|m\.site\.naver'          # 줄인 주소. 도착한 곳을 쓴다
LR = 2                                    # 주소 고르는 규칙을 바꾸면 하나 올린다. 전에 고른 주소도 다시 고른다


def kind(u):
    """'앞' 누리집이나 블로그의 첫 화면, '목록' 글 목록, '남' 인스타그램 계정처럼 모집 글을 찾을 수 없는 곳, '글' 그 밖의 안쪽 화면"""
    p = urlsplit(u)
    path = [x for x in p.path.split('/') if x]
    if re.search(r'(^|\.)(instagram|facebook|threads|x|twitter|tiktok|linktr|litt)\.(com|net|ee|ly)$', p.netloc) and not re.search(r'/(p|reel|posts)/', p.path):
        return '남'
    if re.search(r'(blog\.naver|cafe\.daum)\.(com|net)$', p.netloc) and len(path) < 2 and not p.query:
        return '앞'
    if not p.query and (not path or len(path) < 4 and re.fullmatch(r'(main|mainIntro|index|home|intro|default|kr|ko|kor|web)(\.\w+)?', path[-1], re.I)):
        return '앞'
    if path and re.search(r'(^|[_-])(notice|board|bbs|news|list)s?(\.\w+)?$|list\.\w+$', path[-1], re.I) and not re.search(r'(idx|no|seq|id|num|article\w*)=\d{2,}', p.query, re.I):
        return '목록'
    return '글'


def urls_in(*texts):
    """글에서 홈페이지 주소만 뽑는다. 메일 주소, 전화번호, 공고를 모아 둔 사이트는 버린다"""
    out = []
    for t in texts:
        for u in re.findall(r'https?://[^\s<>"\'()\[\]]+|(?<![@\w./])www\.[^\s<>"\'()\[\]]+', notice.plain(t or '')):
            u = (u if u.startswith('http') else 'http://' + u).rstrip('.,;')
            u = re.sub(r'(?<=[?&])(utm_\w+|igshid?|fbclid|__pwa)=[^&#]*&?', '', u)      # 어디서 눌렀는지 적힌 꼬리표
            u = re.sub(r'[?&]+(?=#|$)', '', u)
            if u not in out and not re.search(LISTS, u):
                out.append(u)
    return out


def links_of(body, *texts):
    """접수 칸과 홈페이지 칸의 주소(links), 본문에만 적힌 주소(more)"""
    links = urls_in(*texts)
    return dict(links=links, more=[u for u in urls_in(re.sub(r'<[^>]+>', ' ', notice.plain(body or '')))
                                   if u not in links and 'drive.google' not in u][:5])


def gate(u):
    """누리집 안의 지원서나 로그인 화면이면 그 누리집의 첫 화면. 거기에 모집 안내가 있다"""
    p = urlsplit(u)
    return f'{p.scheme}://{p.netloc}/' if not p.query and re.search(r'(?i)/(apply|auth|login|sign-?(in|up)|register|submit|join)(/|$)', p.path) else u


def look(u, c):
    """화면을 열어 (도착한 주소, 이 공고가 나오는 정도 0~1, 제목의 낱말이 나오는 비율, 마감도 보이는지, 화면 이름이 이 공고인지)를 준다.
    못 읽었거나, 없어졌거나, 로그인해야 보이거나, 파일이거나, 지원 양식이면 None. 읽어서 확인한 화면만 쓴다"""
    if re.search(notice.FORM + '|' + notice.SHUT, u):
        return None
    try:
        v, page = notice.fetch(u)
    except Exception:
        return None
    if not page or re.search(notice.FORM + '|' + notice.SHUT, v) or len(page) < 3000 and re.search(r'alert\([^)]*(존재하지|없는|없습니다|삭제|잘못)', page):       # 지워진 글
        return None
    t, name = notice.bare(page).lower(), re.search(r'(?is)<title[^>]*>(.*?)</title>', page)
    w = re.findall(r'[0-9a-z가-힣]{2,}', re.sub(r'20\d\d년?|제?\s*\d+\s*회|공모전?', '', c['title'].lower()))
    m, d = int(c['end'][5:7]), int(c['end'][8:])
    share = lambda x: sum(i in x for i in w) / max(1, len(w))
    return (v, notice.score(c['title'], t, c['host']), share(t), bool(re.search(rf'(?<!\d)0?{m}\s*[./월-]\s*0?{d}(?!\d)', t)),
            bool(name) and share(notice.bare(name[1]).lower()) >= .5)


def official(c):
    """(주소, 순위). 이 공고를 알리는 공식 글 0, 공고가 나와 있는 첫 화면이나 글 목록 1, 없으면 9.
    지원 양식과 아무 말도 없는 첫 화면은 고르지 않는다. 9면 포스터와 자격이 다 적힌 원래 공고로 간다"""
    good, fronts = [], []
    for u in list(dict.fromkeys(map(gate, c['links'] + c.get('more', [])))):
        if not (r := look(u, c)) or (k := kind(r[0])) == '남':
            continue
        v, own, share, day, mine = r
        go = v if re.search(SHORT, u) else u
        if k == '글' and max(own, share) >= .6:               # 공고에 적힌 안쪽 화면은 제목이 웬만큼 나오면 맞다
            good.append((0, not day, -own - share, go))
        elif k != '글':
            fronts.append(go)
            if own >= .75:                                   # 이 공고만을 위한 누리집이면 첫 화면이 가장 좋다
                good.append((0 if k == '앞' and (mine or day) else 1, not day, -own - share, go))
    if good and not min(good)[0]:
        return min(good)[3], int(kind(min(good)[3]) != '글')
    for u in fronts:                                        # 첫 화면만 적혀 있으면 그 누리집의 게시판에서 모집 글을 찾는다
        v, own, _ = notice.find(u, c['title'], c['host'])
        if own >= .75 and (r := look(v, c)) and max(r[1], r[2]) >= .6:
            return v, 0
    return (min(good)[3], 1) if good else ('', 9)


def away(u):
    """없어진 것이 아니라 지금 여기서만 안 열리는가. 깃허브는 외국에 있어서, 외국에서 오면 막는 기관 누리집이 있다"""
    try:
        t = notice.bare(notice.fetch(u)[1])
    except urllib.error.HTTPError as e:
        return e.code not in (404, 410)
    except Exception as e:
        return not re.search(r'getaddrinfo|Name or service|No address', str(e))          # 주소 자체가 없어졌으면 지운다
    return not t or len(t) < 1500 and bool(re.search(r'차단|해외|access denied|forbidden|captcha|just a moment|robot', t, re.I))


def choose_links(items):
    """아직 못 고른 공고를 열어 본다. 못 찾으면 비워 두고(원래 공고로 감) 다음 날 다시 해 본다.
    고른 주소도 첫 화면이나 목록은 날마다, 글은 사흘마다 다시 열어서 없어졌거나 내려갔으면 바꾼다"""
    old = (datetime.fromisoformat(TODAY) - timedelta(days=3)).strftime('%Y-%m-%d')
    todo = [c for c in items if (c.get('links') or c.get('more')) and c['end'] >= TODAY and c.get('tried') != TODAY
            and not (c.get('link') and c.get('lr') == LR and c.get('rank') == 0 and c.get('tried', '') > old)]
    with ThreadPoolExecutor(24) as ex:
        got = list(ex.map(official, todo))
        lost = [c for c, (_, rank) in zip(todo, got) if c.get('link') and c.get('lr') == LR and rank > c.get('rank', 9)]
        kept = {c['id'] for c, up in zip(lost, ex.map(lambda c: away(c['link']), lost)) if up}      # 확인해 둔 주소가 여기서만 안 열리면 그대로 둔다
    for c, (link, rank) in zip(todo, got):
        c.update(dict(tried=TODAY) if c['id'] in kept else dict(link=link, rank=rank, lr=LR, tried=TODAY))
    print('공식 주소 새로 확인', len(todo), '못 찾음', sum(not c.get('link') for c in todo), '여기서만 안 열려 그대로 둠', len(kept), '바뀜', len(lost) - len(kept))


RULE = 2           # 글을 읽는 규칙(who.py)을 고치면 하나 올린다. 이미 읽은 링커리어 공고도 다음 갱신 때 다시 연다


def again(prevs, n):
    """이미 읽은 공고 가운데 이번에 글을 다시 읽을 것들. 주최 측이 나중에 고친 내용을 잡으려는 것이다.
    사흘 안에 마감하는 것부터, 그다음은 읽은 지 오래된 것부터 n개. 오늘 읽은 것은 건너뛴다"""
    L = [c for c in prevs if c['end'] >= TODAY and c.get('read', '') < TODAY]
    L.sort(key=lambda c: (days(TODAY, c['end']) > 3, c.get('read', ''), c['end']))
    return {c['id'] for c in L[:n]}


def kept(prev, now):
    """글을 못 열었을 때(막힘, 끊김) 쓸 기록. 전에 읽어 둔 것이 있으면 그대로 지킨다. 버리면 멀쩡한 공고가 사이트에서 빠진다.
    목록의 제목이나 마감이 그때와 달라졌으면 late 에 적어 두어 '가려진' 목록에 뜨게 한다. 다시 읽으면 저절로 없어진다"""
    if not prev or prev.get('thin') or not now:
        return now or prev
    late = ' / '.join(now[k] for k in ('end', 'title') if now[k] != prev[k])
    return {**{k: v for k, v in prev.items() if k != 'late'}, **({'late': late} if late else {})}


def hidden(c):
    """사이트에는 전에 확인한 값 그대로 두되 한 번 볼 까닭. 없으면 빈칸"""
    if c.get('off'):
        return '원래 사이트에서 가려짐: ' + c['off']
    if c.get('late'):
        return '제목이나 마감이 바뀌었는데 글을 못 엶: ' + c['late']
    if c.get('weak'):
        return '확인할 때 본 근거가 지금 안 열림: ' + c['weak']
    return '접수 양식이 사흘째 안 열림: ' + c['pg']['u'] if (c.get('pg') or {}).get('miss', 0) >= 6 else ''


def calm(prev, a):
    """이미 읽었고 목록에서 본 제목과 마감도 그대로인 공고. 바뀐 것보다 나중에 다시 읽는다. 읽다가 막혀도 바뀐 공고가 빠지지 않게 하려는 것이다"""
    return bool(prev) and not prev.get('thin') and prev['title'] == clean(a['title']) and bool(a['recruitCloseAt']) and prev['end'] == day(a['recruitCloseAt'])


def vanished(old, listed, kind):
    """'모집 중' 목록에서 사라진 공고를 하나씩 열어 본다. 올린 쪽이 글을 고치면 다시 심사받는 동안(PENDING) 목록에서 가려지고, 목록을 넘겨 보는 사이에 자리가 밀려 놓치기도 한다
    (12월 28일 10시 갱신에서 모집 중인 공고 두 개가 이렇게 빠졌다). (목록에 도로 넣을 것, 닫혔거나 지워진 것)을 준다.
    닫힌 것도 마감까지는 자료에 남겨 hold.json 에 올린다. 공식 화면에서 아직 받고 있으면 fix.json 의 seen 에 '내려감'을 적어 살린다"""
    lost, back, shut = [c for i, c in old.items() if i[:2] == 'lk' and i[2:] not in listed and c['end'] >= TODAY], {}, []
    blocked = 0                                      # 잇달아 세 번 막히면 그 사이트가 멈춘 것이다. 더 두드리지 않고 나머지는 있던 그대로 둔다
    if len(lost) > GONE_MAX:
        raise RuntimeError(f'목록에서 {len(lost)}개가 한꺼번에 사라짐')
    for c in lost:
        i = c['id'][2:]
        a = dict(id=i, title=c['title'], organizationName=c['host'], scrapCount=c.get('pop') or 0, recruitType=c.get('rt'),
                 recruitCloseAt=int(datetime.strptime(c['end'] + ' 23:59 +0900', '%Y-%m-%d %H:%M %z').timestamp() * 1000))
        d = None
        if blocked < 3:
            time.sleep(LK_WAIT)
            try:
                d, blocked = next_data(get(f'{LK}/activity/{i}')).get('Activity:' + i) or {}, 0
            except Exception as e:
                print('목록에서 사라진 공고를 못 엶', i, type(e).__name__)
                blocked += 1
        if d is None:                                # 못 열었으면 있던 그대로 둔다
            if c.get('off', 'PENDING') != 'PENDING':  # 닫혔거나 반려된 것을 이미 봤으면 그것도 그대로. 안 그러면 내려간 공고가 사이트에 다시 실린다
                shut.append(c)
            else:
                back[i] = a
            continue
        say = d.get('status') or '지워짐'
        if say in ('OPEN', 'PENDING') and d.get('activityTypeID') == kind and d.get('recruitCloseAt'):
            back[i] = {**a, **{k: d[k] for k in a if d.get(k)}, 'off': say}
        else:
            shut.append({**c, 'off': '다른 칸으로 옮겨짐' if say in ('OPEN', 'PENDING') else '닫힘(CLOSED)' if say == 'CLOSED' else say})
        print('목록에서 사라진 공고', i, say, c['title'][:40])
    return back, shut


def marked(out, listed):
    """다시 심사받는 동안에만 off 를 남긴다. 사이트에는 그대로 싣고 hold.json 의 '가려진'에 올린다"""
    for c in out:
        c.pop('off', None)
        if listed[c['id'][2:]].get('off') == 'PENDING':
            c['off'] = 'PENDING'
    return out


def keep_links(new, prev):
    """주소가 그대로면 전에 고른 공식 주소와 공식 화면에서 본 마감을, 포스터가 그대로면 거기서 읽은 것을 이어 쓴다"""
    if prev and prev.get('pt') and prev['pt'].get('u') == new.get('poster_src') and prev['end'] == new['end']:
        new['pt'] = prev['pt']
    if prev and prev.get('links') == new.get('links') and prev.get('link'):
        new.update({k: prev[k] for k in ('link', 'rank', 'lr', 'page', 'moved', 'pfee', 'inner', 'phr') if k in prev})
    if prev and prev.get('links') == new.get('links') and prev['end'] == new['end']:          # 양식은 갱신 때마다 새로 읽는다. 그때 안 열리면 이것을 쓴다(look_forms)
        new.update({k: prev[k] for k in ('pg', 'pi') if prev.get(k)})
    if prev and prev.get('links') == new.get('links') and prev.get('tried'):
        new['tried'] = prev['tried']
    return new


def finger(lines):
    """올린 쪽이 글을 고쳤는지 알아볼 짧은 표시. 띄어쓰기나 문장 부호만 바뀐 것은 같은 글로 본다"""
    return hashlib.sha1(re.sub(r'[\W_]+', '', ' '.join(lines)).encode()).hexdigest()[:10]


def prints(c):
    """{번호: [글 표시, 포스터 표시]}. 하나로 합친 공고는 그 번호들을 모두 담는다"""
    return c.get('fps') or {c['id']: [c.get('fp') or '', hashlib.sha1((c.get('poster_src') or '').encode()).hexdigest()[:6]]}


def read(title, body, born, end):
    """공고 글에서 대상과 마감을 읽는다. 글은 저장하지 않고 여기서 읽은 것만 남긴다.
    only 특정한 사람만 됨(환자 가족), lim 지역이나 나이나 학교 제한, told 대상이 글에도 적혀 있음. 나머지는 who.py 의 period"""
    L = text_of(body)
    school = campus(L)
    return dict(grad=grad_of(title, body), stu=students_only(title, L) or 'u' * bool(school), only=only_for(title, L), told=told(L), nar=narrow(L), wide=wide(L), buy=gain.buy(L),
                lim=f'{school} 학생만' if school else limit(L), rule=RULE, read=TODAY, fp=finger(L), spans=spans(L, born or TODAY), pz=prize.money(L), **period(L, born or TODAY, end, title))


def settle(c):
    """마감을 여러 곳에서 맞대 본다: 공고 칸(end), 공고 글(till, said), 포스터(pt), 접수 양식(pg), 공식 화면(page).
    (사이트에 실을 마감, 표시, 싣지 않는 까닭)을 준다. 두 곳이 같고 다른 날이 어디에도 없어야 싣는다. 까닭이 있으면 hold.json 에만 남는다.
    표시 s 상시 모집, f 선착순, b 마감일이 어디에도 안 적혀 있지만 접수 양식이 지금 받고 있음"""
    e, first = c['end'], c.get('start') or c.get('born') or ''
    if c.get('off', 'PENDING') != 'PENDING':
        return e, '', OFF + c['off']
    form_ = c.get('pg') or {}
    if form_.get('open') is False:
        return e, '', '접수 양식이 닫힘'
    unread = '글을 아직 못 읽음' if c.get('rule') != RULE or c.get('thin') else '포스터를 아직 못 읽음' if c.get('poster_src') and (c.get('pt') or {}).get('r') != RULE else ''
    # 올릴 때 '상시모집'(ALWAYS)이나 '모집 시 마감'(ASAP)을 고르면 마감 칸은 시작일에서 꼭 90일 뒤로 저절로 채워진다. 이 날짜는 믿지 않는다
    blank = c['rt'] != 'NORMAL' if c.get('rt') else c['src'] == '링커리어' and bool(first) and days(first, e) in ((90,) if c.get('start') else (89, 90))
    P = [c] + [p for p in (c.get('pt'), form_) if p]
    same = sum(p.get('till') == e or bool(p.get('said')) and (not p.get('till') or p['till'] > e) for p in P) + (c.get('page') == e and not blank)
    other = [p['till'] for p in P if p.get('till') and p['till'] != e and not (p.get('said') and p['till'] > e)]
    roll, last = {p.get('roll') for p in P}, max(p.get('last') or '' for p in P)
    f = 'f' * ('f' in roll)
    if unread and not other:                      # 다른 날이 적힌 것을 이미 봤으면 그 까닭이 먼저다. 못 읽은 것은 다음에 읽으면 되지만 서로 다른 것은 직접 봐야 한다
        return e, '', unread
    if same and not other:
        return e, f, ''
    if not unread and other and not same and len(set(other)) == 1 and (len(other) > 1 or blank):              # 글과 포스터가 같은 다른 날을 말한다. 칸이 비어 있었으면 글에 적힌 날
        return other[0], f, ''
    if other:
        return e, '', '마감이 서로 다름: ' + ', '.join(f"{n} {d[5:].replace('-', '/')}" for n, d in [('칸', e)] * (not blank) + [(n, p.get('till')) for n, p in (('글', c), ('포스터', c.get('pt') or {}), ('양식', form_))] if d)
    if last and last < (SOON if 's' in roll or blank else TODAY):                       # '상시 모집'이라고 적어 두고 활동은 이미 끝나 가는 글
        return e, '', '적힌 날짜가 모두 지났거나 곧 끝남 ' + last
    if 's' in roll:
        return e, 's', ''
    if blank and form_.get('open'):
        return e, 'b' + f, ''
    return e, '', '마감일이 어디에도 없음' if blank else '마감일이 공고 칸에만 있음'


# ── 포스터와 접수 양식 ────────────────────────────────────
def proof(c, lines, act, is_form=False):
    """포스터나 접수 양식에 적힌 글에서 마감과 대상만 뽑는다. 글에는 담당자 연락처가 섞여 있어서 저장하지 않는다"""
    p = dict(period(lines, c.get('born') or TODAY, c['end']), spans=spans(lines, c.get('born') or TODAY))
    if act:
        w = who_of('', [], asked(lines) if is_form else lines)
        p.update({k: w[k] for k in ('can', 'no', 'age') if k in w} if not w['why'].startswith('대상 칸') else {}, gs=gain.said(lines), bw=gain.named(lines), nar=narrow(lines), told=told(lines), fee=gain.fee(lines), buy=gain.buy(lines),
                 run=stay.stay(lines, c.get('born') or TODAY, c['end']))
    else:
        school = campus(lines)
        p.update(stu=students_only('', lines) or 'u' * bool(school), only=only_for('', lines), lim=f'{school} 학생만' if school else limit(lines),
                 no=int(grad_said(eligible(lines))[0] < 0), told=told(lines), nar=narrow(lines), wide=wide(lines), buy=gain.buy(lines), pz=prize.money(lines))
    return {k: v for k, v in p.items() if v}


def look_posters(items, act=False, limit_s=720):
    """처음 보는 포스터의 글자를 읽어 둔다. 마감이 가까운 것부터 읽고, 12분이 넘으면 나머지는 다음 갱신 때 읽는다"""
    todo = [c for c in items if c['end'] >= TODAY and c.get('poster_src') and not c.get('thin') and not ((c.get('pt') or {}).get('u') == c['poster_src'] and c['pt'].get('r') == RULE)]
    todo.sort(key=lambda c: c['end'])
    t, n = time.time(), 0

    def fetch(c):
        try:
            return get(c['poster_src'], tries=2)
        except Exception as e:                  # 지워진 그림만 빈 것으로 친다. 잠깐 못 받은 것은 다음 갱신 때 다시 읽는다
            return b'' if isinstance(e, urllib.error.HTTPError) and e.code in (400, 404, 410) else None
    with ThreadPoolExecutor(6) as ex:
        for c, raw in zip(todo, ex.map(fetch, todo)):
            if time.time() - t > limit_s:
                break
            if raw is None:
                continue
            try:
                L = ocr.lines(raw) if raw else []
            except Exception as e:
                print('포스터 못 읽음', c['id'], type(e).__name__)
                L = []
            if L is None:                    # 글자 읽는 도구가 없다
                break
            c['pt'], n = dict(u=c['poster_src'], r=RULE, **proof(c, L, act)), n + 1
    print('포스터 글자 읽음', n, '/', len(todo), round(time.time() - t), '초')


def look_forms(items, act=False):
    """접수 양식을 갱신할 때마다 열어서 아직 받고 있는지 보고, 거기 적힌 마감과 대상도 맞대 본다"""
    fix = json.loads((ROOT / 'fix.json').read_text('utf8'))

    def one(c):
        U = [u for u in dict.fromkeys([fix.get(c['id'], {}).get('form', '')] + c.get('links', []) + c.get('more', [])) if re.search(form.FORM, u)][:4]
        R = [(u, r) for u, r in ((u, form.read(u)) for u in U) if r]
        good = next((x for x in R if x[1]['open']), R[0] if R else None)
        was = c.get('pg') or {}                 # 지난번에 본 양식이 잠깐 안 열리면 그때 본 것을 그대로 둔다. 잇달아 여섯 번(사흘) 안 열리면 직접 볼 목록에 뜬다(hidden)
        if was.get('u') in U and was['u'] in form.LOST:
            return {**was, 'miss': was.get('miss', 0) + 1}
        return dict(u=good[0], open=good[1]['open'], **proof(c, good[1]['lines'], act, True)) if good else None
    L = [c for c in items if c['end'] >= TODAY and not c.get('thin')]
    with ThreadPoolExecutor(12) as ex:
        for c, r in zip(L, ex.map(one, L)):
            c['pg'] = r or {}
    print('접수 양식 열어 봄', sum(bool(c['pg']) for c in L), '닫힘', sum(c['pg'].get('open') is False for c in L))


def page_says(u, c, ours):
    """공식 화면을 열어 마감을 맞대 본다. (공고 칸의 마감이 그대로 적혀 있는지, 우리 마감(ours)은 안 보이고 다른 마감만 적혀 있으면 그 날, 참가비가 금액과 함께 적혀 있는지, 글 안의 신청 화면, 마감 시각).
    발표나 행사 날짜로 적힌 것은 치지 않는다. 공고 글에 적힌 다른 마감까지 같이 있으면 어느 쪽인지 알 수 없으므로 맞다고 하지 않는다(공모 기간과 접수 기간이 따로 적힌 화면)"""
    try:
        t = notice.fetch(u)[1]
    except Exception:
        return None
    inner = form.inside(t)
    L = text_of(re.sub(r'(?s)<(script|style)\b.*?</\1>', ' ', t))
    cost = gain.fee(L) == 2
    dot = lambda d: r'(?<!\d)0?{}\s*[./월-]\s*0?{}(?!\d)'.format(*(int(x) for x in d[5:].split('-')))

    def there(d):
        p = period(L, c.get('born') or TODAY, d)
        return p['till'] == d or bool(p['said']) and not p['till']          # 옆에 걸린 다른 행사 날짜를 마감으로 세지 않게, 화면의 모집 기간이 다르면 아니라고 본다
    ok = there(c['end']) and not (c.get('till') and c['till'] != c['end'] and there(c['till']))
    q = period(L, c.get('born') or TODAY, ours)
    till, hrs = q['till'], [x for x in q['hrs'] if x[0] == ours]
    if not till or till == ours or any(re.search(dot(ours), x) for x in L):
        return ok, '', cost, inner, hrs
    if days(ours, till) == 1 and any(re.search(dot(till) + r'.{0,8}(?<!\d)0?0\s*(:\s*00|시)', x) for x in L):       # 14일 0시 마감은 13일까지와 같은 말
        return True, '', cost, inner, hrs
    return ok, till, cost, inner, hrs


def confirm(items):
    """갱신할 때마다 모든 공고의 공식 화면을 다시 열어 본다. page 화면에도 적힌 마감, moved 화면에만 다르게 적힌 마감(주최 측이 날짜를 바꿈)"""
    fix = json.loads((ROOT / 'fix.json').read_text('utf8'))
    F = lambda c: fix.get(c['id'], {})
    goes = lambda c: F(c).get('link', c.get('link'))                       # 손으로 정해 둔 주소가 먼저
    todo = [c for c in items if c['end'] >= TODAY and goes(c)]
    with ThreadPoolExecutor(24) as ex:
        for c, r in zip(todo, ex.map(lambda c: page_says(goes(c), c, by_hand(c, F(c))[0]), todo)):
            if r:                                   # 못 열었으면 지난번에 본 것을 그대로 둔다
                c['page'], c['moved'], c['pfee'], c['inner'], c['phr'] = c['end'] if r[0] else '', r[1], r[2], r[3][:6], r[4]
    print('공식 화면 열어 봄', len(todo), '마감이 그대로 보임', sum(bool(c.get('page')) for c in todo), '다른 마감이 보임', [c['id'] for c in todo if c.get('moved')])



def look_inner(items, act=False):
    """공식 글 안에만 걸린 접수 양식을 읽어 지원 조건과 내는 돈이 적혀 있는지만 본다(기자단 가입비 48만 원, 간호대 활동의 매달 후원이 여기에만 있었다).
    다른 행사의 양식이 섞여 있어서 제목이 닮은 것만 읽고, 마감이나 대상을 정하는 데는 쓰지 않는다"""
    def one(c):
        had = {(c.get('pg') or {}).get('u'), *c.get('links', [])}
        for u in [u for u in c.get('inner') or [] if u not in had][:4]:
            r = form.read(u)
            if r and r['open'] and notice.score(c['title'], ' '.join(r['lines'][:8]), c['host']) >= .3:
                return dict(u=u, **{k: v for k, v in dict(nar=narrow(r['lines']), fee=gain.fee(r['lines']), buy=gain.buy(r['lines'])).items() if v})
            if u in form.LOST and (c.get('pi') or {}).get('u') == u:          # 잠깐 못 열었으면 지난번에 본 것
                return c['pi']
        return {}
    L = [c for c in items if c['end'] >= TODAY and c.get('inner')]
    with ThreadPoolExecutor(12) as ex:
        for c, r in zip(L, ex.map(one, L)):
            c['pi'] = r
    print('공식 글 안의 접수 양식', sum(bool(c.get('pi')) for c in L), '/', len(L))


def shifted(c, f, end):
    """공식 화면에만 다른 마감이 적혀 있으면 싣지 않는 까닭. mv 는 직접 열어 보고 마감이 아닌 줄 안 날짜"""
    m = c.get('moved')
    return f"마감이 서로 다름: 공식 화면 {int(m[5:7])}/{int(m[8:])}" if m and m not in (end, f.get('mv'), *f.get('ends', [])) else ''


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
                    field=fields_of([a['title']]), pop=a['scrapCount'], rt=a.get('recruitType'), poster_src=a.get('thumb'), thin=True)

    back, shut = vanished(old, listed, 3)
    listed.update(back)
    more = again([c for i, c in old.items() if i[:2] == 'lk' and i[2:] in listed], LK_AGAIN) | {'lk' + i for i, a in back.items() if a.get('off')}      # 고친 글일 수 있으니 다시 읽는다

    def known(prev):       # 다시 열지 않아도 되는 공고. 지금 규칙으로 글까지 읽었고, 이번에 다시 읽을 차례가 아니어야 한다
        return prev and not prev.get('thin') and prev.get('rule') == RULE and prev['id'] not in more

    def detail(a):
        prev = old.get('lk' + a['id'])
        end = datetime.fromtimestamp(a['recruitCloseAt'] / 1000, KST).strftime('%Y-%m-%d') if a['recruitCloseAt'] else None
        if not end:
            return None
        if known(prev) and prev['end'] == end and prev['title'] == clean(a['title']):
            return {**{k: v for k, v in prev.items() if k != 'late'}, 'pop': a['scrapCount'], 'rt': a.get('recruitType')}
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
        return keep_links(dict(id='lk' + a['id'], src='링커리어', url=f"{LK}/activity/{a['id']}", title=clean(a['title']), **read(clean(a['title']), text, day(d.get('createdAt')), end),
                    host=clean(a['organizationName']), who=who, man=man, prize=prize.won(man) if man else '',
                    start=datetime.fromtimestamp(start / 1000, KST).strftime('%Y-%m-%d') if start else '',
                    end=end, field=fields_of(names('categories'), a['title']), pop=a['scrapCount'], rt=a.get('recruitType'), poster_src=poster, born=day(d.get('createdAt')),
                    sig=marks(text), **links_of(text, d.get('applyDetail'), d.get('homepageURL'))), prev)

    # 한 번에 하나씩, 쉬어 가며 연다. 잇달아 막히면 그만두고 나머지는 다음 갱신 때 이어서 받는다.
    # 새 공고와 제목이나 마감이 바뀐 공고를 먼저 읽고(calm), 그다음 마감이 가까운 것부터 다시 읽는다. 읽는 대로 cache.json 에 저장한다.
    out, blocked, opened = [], 0, 0
    for a in sorted(listed.values(), key=lambda a: (calm(old.get('lk' + a['id']), a), a['recruitCloseAt'] or 9e15)):
        prev = old.get('lk' + a['id'])
        fresh = known(prev) and prev['title'] == clean(a['title']) and prev['end'] == day(a['recruitCloseAt'])
        if not fresh and (blocked >= 3 or opened >= LK_MAX):
            if c := kept(prev, basic(a)):
                out.append(c)
            continue
        try:
            c = detail(a)
            blocked = 0
        except Exception as e:
            print('상세 실패', a['id'], type(e).__name__, e)
            blocked += 1
            c = kept(prev, basic(a))
            time.sleep(4)
        if c:
            out.append(c)
        if not fresh:
            opened += 1
            time.sleep(LK_WAIT)
            if c and c is not prev:
                old[c['id']] = c
                CACHE.write_text(json.dumps(list(old.values()), ensure_ascii=False, indent=0), 'utf8', newline='\n')
    print('링커리어 연 공고', opened, '그중 다시 읽은 것', len(more), '목록', len(listed), '막힘' if blocked >= 3 else '')
    return marked(out, listed) + shut


# ── 씽굿 ────────────────────────────────────────────────
def thinkgood(old):
    out = {}

    def page(n):
        return json.loads(get(TC + '/thinkgood/user/contest/subList.do', dict(
            currentPageNo=n, recordsPerPage=10, searchStatus='Y', sidx='d_day', sord='DESC',
            contest_field='', host_organ='', enter_qualified='', award_size='')))['listJsonData'] or []

    for turn in range(2):                  # 넘겨 보는 사이에 자리가 밀려 놓친 공고가 있으면 한 번 더 본다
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
                    who=who, **read(clean(r['program_nm']), r['competition_syllabus'], (r.get('putup_sdt') or '')[:10], r['finish_dt'][:10]), man=man, prize=prize.won(man) if man else TC_SIZE.get(r['award_size'], ''),
                    start=(r['accept_dt'] or '')[:10], end=r['finish_dt'][:10],
                    field=fields_of([TC_FIELD.get(c, '') for c in (r['contest_field'] or '').split(',')], r['program_nm']),
                    pop=(r['hit'] or 0) // 40, sig=marks(r['competition_syllabus']), born=(r.get('putup_sdt') or '')[:10],
                    poster_src=f"{TC}/thinkgood/common/display.do?filepath={r['poster_path']}&filename={r['poster_name']}&filegubun=poster"
                    if r['poster_name'] else None, **links_of(r['competition_syllabus'], r.get('hompage_url')))
                keep_links(out[r['contest_pk']], old.get(f"tc{r['contest_pk']}"))
            if done or not rows:
                break
        have = {c['id'] for c in out.values()}
        lost = [c for i, c in old.items() if i[:2] == 'tc' and i not in have and c['end'] >= TODAY]
        if not lost:
            break
    if len(lost) > GONE_MAX:
        raise RuntimeError(f'목록에서 {len(lost)}개가 한꺼번에 사라짐')
    return [*out.values(), *({**c, 'off': '목록에서 사라짐'} for c in lost)]


# ── 위비티 ──────────────────────────────────────────────
WV_MAX, WV_WAIT = 90, 2                    # 한 번에 열 공고 수, 사이 쉬는 초


def wv_text(s):
    return clean(re.sub(r'<[^>]+>', ' ', s or ''))


def wv_list():
    """접수 중이거나 곧 여는 공고를 {번호: 목록에 보이는 것}으로. 목록에는 날짜 대신 D-숫자만 있다(마감 당일이 D-1)"""
    out = {}
    for n in range(1, 80):
        page = get(f'{WV}/?c=find&s=1&gub=1&gp={n}').decode('utf8', 'replace')
        rows = [x for x in re.split(r'<li\b', page.split('<ul class="list">')[1].split('</ul>')[0]) if 'gbn=view' in x]
        if not rows:
            raise RuntimeError('목록 모양이 바뀜')
        more = False
        for x in rows:
            part = lambda k: wv_text((re.search(rf'<div class="{k}">(.*?)</div>', x, re.S) or ['', ''])[1])
            left = re.search(r'D-(\d+|day)', part('day'), re.I)
            if not left:                       # 'D+3 마감'
                continue
            more, i = True, re.search(r'ix=(\d+)', x)[1]
            out[i] = dict(id=i, title=wv_text(re.sub(r'<span.*?</span>', '', re.search(r'<a [^>]*gbn=view[^>]*>(.*?)</a>', x, re.S)[1], flags=re.S)), host=part('organ'),
                          kinds=re.sub(r'^분야\s*:\s*', '', part('sub-tit')).split(', '), read=int(re.sub(r'\D', '', part('read')) or 0),
                          end=(NOW + timedelta(days=max(int(left[1]) - 1, 0) if left[1].isdigit() else 0)).strftime('%Y-%m-%d'))
        if not more:                           # 여기부터는 지난 공고뿐이다
            return out
        time.sleep(1)
    raise RuntimeError('목록이 끝나지 않음')


def wv_side(r):
    """공모전이 아니라 서포터즈나 봉사단처럼 활동할 사람을 뽑는 글. 대외활동 쪽(activity.py)에서 모은다"""
    t = re.sub(r'\[[^\]]*\]', ' ', r['title'])          # 앞에 붙은 주최 이름은 빼고 본다. '[방송미디어통신위원회] …영상대전'
    return not re.search(CONTEST + '|' + WORK, t, re.I) and (bool(re.search(JOIN + r'|봉사|앰버서더|자문단|위원(?=.*모집)|멘토|동아리|패널|운영진|단원', t)) or bool({'대외활동/서포터즈', '봉사활동'} & set(r['kinds'])))


def wv_twin(r, pool):
    """다른 곳에서 이미 모은 공고면 (그 공고, 닮은 정도), 없으면 (None, 0). 마감이 하루 안쪽으로 같거나 주최가 같은 것만 견준다.
    둘 다 같으면 제목이 반쯤만 닮아도 같은 것으로 보되, 0.9 가 안 되면 '비슷한 …' 목록에 적어 눈으로 한 번 본다"""
    low = lambda t: re.sub(r'[^0-9a-z가-힣]', '', re.sub(r'20\d\d년?|제?\s*\d+\s*회|공모전|경진대회|참가자|모집|개최', '', t.lower()))
    ratio = lambda x, y: SequenceMatcher(None, x, y).ratio()

    def bare(c):                               # 제목에 든 주최 이름을 뺀 것. 같은 곳이 여는 두 대회를 이름 때문에 같다고 보지 않게
        x, h = low(c['title']), low(re.sub(r'\([^)]*\)|㈜|주식회사|재단법인|사단법인', '', c['host']))
        return y if len(h) > 1 and len(y := x.replace(h, '')) > 2 else x
    best, a, b = (None, 0), key(r['title']), low(r['title'])
    for o in pool:
        near, host = abs(days(o['end'], r['end'])) <= 1, same_host(o['host'], r['host'])
        if not (near or host):
            continue
        v = max((ratio(x, y) for x, y in ((a, key(o['title'])), (b, low(o['title']))) if min(len(x), len(y)) > 3 or x == y), default=0)
        v = v if v > .84 else 0
        if near and host:
            x, y = bare(r), bare(o)
            w = max(ratio(x, y), .86 if min(len(x), len(y)) > 3 and (x in y or y in x) else 0)
            v = max(v, w if w > .5 else 0)
        if v > best[1]:
            best = o, v
    return best


def wv_open(i):
    url = f'{WV}/?c=find&s=1&gub=1&gbn=view&gp=1&ix={i}'
    t = get(url).decode('utf8', 'replace')
    info = {wv_text(k): v for k, v in re.findall(r'<li\b[^>]*>\s*<span class="tit">(.*?)</span>(.*?)</li>', t.split('<ul class="cd-info-list">')[1].split('</ul>')[0], re.S)}
    body = t.split('id="viewContents">')[1].split('<a name="interview">')[0]
    term = re.findall(r'20\d\d-\d\d-\d\d', info['접수기간'])
    pics = [WV + u if u.startswith('/') else u for u in re.findall(r'<img[^>]+src="([^"]+)"', body) + re.findall(r'<div class="thumb">\s*<img src="([^"]+)"', t)]          # 글 속 그림이 크고 또렷하다. 옆의 작은 그림은 마지막
    born = re.search(r'/upload/contest/(20\d\d)(\d\d)(\d\d)\d{6}_', ' '.join(pics))          # 그림 이름에 올린 때가 적혀 있다
    val = lambda k: wv_text(info.get(k))
    return dict(url=url, title=wv_text(re.search(r'<h6 class="tit">(.*?)</h6>', t, re.S)[1]), host=val('주최/주관'), start=term[0], end=term[-1], born='-'.join(born.groups()) if born else TODAY, body=body, pics=pics,
                home=html.unescape((re.search(r'href="([^"]+)"', info.get('홈페이지') or '') or ['', ''])[1]), who=[w.strip() for w in val('응모대상').split(',') if w.strip()], first=val('1등 상금'), total=val('총 상금'))


def wv_new(name, old, pool, make):
    """다른 곳에 없는 공고만 연다. 한 번 읽은 공고는 목록에 있는 동안 그대로 쓴다. name 은 '공모전' 이나 '대외활동'.
    fix.json 에 same: 번호 가 있으면 그 공고와 같은 것이라 안 열고, same: 0 이면 비슷해 보여도 다른 것이라 연다"""
    out, opened, like, mine = {}, 0, {}, {i: c for i, c in old.items() if i[:2] == 'wv'}
    fix = json.loads((ROOT / 'fix.json').read_text('utf8'))
    pool = [c for c in pool if c['id'][:2] != 'wv' and not c.get('off')]
    for turn in range(2):                      # 넘겨 보는 사이에 자리가 밀려 놓친 공고가 있으면 한 번 더 본다
        listed = wv_list()
        for i, r in listed.items():
            prev = mine.get('wv' + i)
            if 'wv' + i in out or not prev and wv_side(r) != (name == '대외활동'):
                continue
            if not prev and (tell := fix.get('wv' + i, {}).get('same')) != 0:
                o, v = (1, 1) if tell else wv_twin(r, pool)
                if o:
                    if v < .9:
                        like[i] = dict(id='wv' + i, end=r['end'], hold=f"{o['id']} {o['title']} | {o['host']} | {o['end']} 와 같은 것으로 봄", title=f"{r['title']} | {r['host']}", url=f'{WV}/?c=find&s=1&gub=1&gbn=view&gp=1&ix={i}')
                    continue
            if prev and prev['lt'] == r['title'] and abs(days(prev['end'], r['end'])) <= 1 and prev.get('rule') == RULE:
                out['wv' + i] = {k: v for k, v in prev.items() if k != 'off'}
                continue
            if opened < WV_MAX:
                opened += 1
                time.sleep(WV_WAIT)
                try:
                    d = wv_open(i)
                    out['wv' + i] = keep_links({**make(r, d), 'id': 'wv' + i, 'src': '위비티', 'url': d['url'], 'lt': r['title']}, prev)
                    continue
                except Exception as e:         # 못 열면 있던 그대로 두고, 새 공고는 다음 갱신 때 다시 연다
                    print('위비티 상세 실패', i, type(e).__name__, e)
            if prev:
                out['wv' + i] = prev
        lost = [c for i, c in mine.items() if i not in out and c['end'] >= TODAY]
        if not lost:
            break
    print('위비티 목록', len(listed), '연 공고', opened, name, len(out), '사라짐', len(lost))
    park('비슷한 ' + name, [*like.values()], '이미 있는 공고와 같은 것으로 보고 안 연 것. 눈으로 볼 것')
    if len(lost) > GONE_MAX:
        raise RuntimeError(f'목록에서 {len(lost)}개가 한꺼번에 사라짐')
    return [*out.values(), *({**c, 'off': '목록에서 사라짐'} for c in lost)]


def wevity(old):
    """링커리어와 씽굿에 없는 공모전. 누리집과 포스터는 있지만 글은 비어 있는 공고가 많다"""
    act = ROOT / 'cache_act.json'

    def make(r, d):
        man, song = won_parse(d['first']), re.search(r'음악|작곡|노래|가요|댄스|무용|연주', d['title'])
        who = [w for w in d['who'] if w in WV_WHO]
        return dict(title=d['title'], host=r['host'], who=['누구나'] if '제한없음' in who else who, **read(d['title'], d['body'], d['born'], d['end']), man=man, prize=prize.won(man) if man else '', start=d['start'], end=d['end'],
                    field=fields_of([k.replace('예체능/미술/음악', '음악' if song else '미술') for k in r['kinds']], d['title']), pop=r['read'] // 200, sig=marks(d['body']), born=d['born'],
                    poster_src=d['pics'][0] if d['pics'] else None, **links_of(d['body'], d['home']))
    return wv_new('공모전', old, [*old.values(), *(json.loads(act.read_text('utf8')) if act.exists() else [])], make)


# ── 정리 ────────────────────────────────────────────────
def key(title):
    t = re.sub(r'\[[^\]]*\]|\([^)]*\)|〈|〉|20\d\d년?|제?\s*\d+\s*회|공모전|작품\s*공모|공모$', '', title)
    return re.sub(r'[^0-9a-z가-힣]', '', t.lower())


def same_host(a, b):
    a, b = (re.sub(r'\([^)]*\)|㈜|주식회사|재단법인|사단법인|\s', '', x).lower() for x in (a, b))
    return len(a) > 1 and a == b or min(len(a), len(b)) > 2 and (a in b or b in a)


def same(a, b):
    if a.get('solo') or b.get('solo'):
        return False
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
    if a.get('solo') or b.get('solo') or not same_host(a['host'], b['host']):
        return False
    x, y, gap = key(a['title']), key(b['title']), abs(days(a['end'], b['end']))
    return (len(x) > 7 and x == y and gap <= 60
            or bool(a['start']) and a['start'] == b['start'] and gap <= 3
            and (SequenceMatcher(None, x, y).ratio() > .75 or bool(a['man']) and a['man'] == b['man']))


def starts(c, f):
    """화면에 보일 접수 시작일과 마감 시각을 정할 거리. spn 글, 포스터, 양식에서 읽은 접수 기간들, clk 거기에 공식 화면까지 보탠 마감 시각들,
    sfix 와 afix 는 fix.json 에 직접 적은 시작일과 시각(안 보이게 하려면 빈칸)"""
    P = (c, c.get('pt') or {}, c.get('pg') or {})
    return dict(spn=[s for p in P for s in p.get('spans') or []], sfix=f.get('start'), clk=[h for p in P for h in p.get('hrs') or []] + (c.get('phr') or []),
                afix=f.get('at') if f.get('of', c['end']) == c['end'] else None)


def shown_at(c):
    """화면에 보일 마감 시각과 더 확인할 것. 오후 6시에 닫는 공고를 날짜만 적으면 그날 밤에 헛걸음한다. 여러 곳에 다르게 적혀 있으면 가장 이른 시각을 보이고 직접 읽어 본다.
    밤 11시 뒤에 닫으면 하루가 다 간 것이라 적지 않는다"""
    if set('sb') & set(c['ck'] or ''):
        return '', []
    if c.get('afix') is not None:
        return c['afix'], []
    H = sorted({h for d, h in c['clk'] if d == c['end']})
    sure = [h for h in H if '00:00' < h < '24:01']                          # '?06:00' 은 오전인지 오후인지 모르는 것, 00:00 은 전날 밤에 끝난다는 말일 수 있다
    return sure[0] if sure and sure[0] < '23:00' else '', ['마감 시각'] * (len(sure) < len(H) or len({min(h, '23:00') for h in sure}) > 1)


def shown_start(c):
    """올린 사람이 고른 시작일은 글을 올린 날일 때가 많아서(적힌 것과 맞대 본 349개 중 99개가 달랐다), 글이나 포스터, 양식에 적힌 것만 보인다.
    두 사이트의 칸이 같아도 쓰지 않는다. 둘 다 글을 올린 날이나 1월 1일을 골라 둔 곳이 있었다"""
    if c.get('sfix') is not None:
        return c['sfix']
    return began(c.get('start') or '', c['end'], c['spn'])


def prizes(c, f):
    """화면에 보일 상금을 정할 거리. pzs 글, 포스터, 양식에서 읽은 상금과 참가비, pfix fix.json 에 직접 적은 말(안 보이게 하려면 빈칸)"""
    return dict(pzs=[c.get('pz'), *((c.get(k) or {}).get('pz') for k in ('pt', 'pg'))], pfix=f.get('prize'))


def shown_prize(c):
    """화면에 보일 상금과 참가비, 더 확인할 것. 올린 사람이 고른 상금 칸은 글이나 포스터에 적힌 것과 맞을 때만 쓴다(맞대 본 172개 중 65개가 달랐다).
    직접 읽고 적은 것이 있으면 그 말을 그대로 쓴다"""
    if c.get('pfix') is not None:
        return c['pfix'], []
    s, sure = prize.shown(c['man'], c['pzs'])
    fee = any((p or {}).get('c') for p in c['pzs'])
    return ', '.join(x for x in (s, '참가비 있음' * fee) if x), ['상금'] * (not sure or bool(c['prize']) and not c['man']) + ['참가비'] * fee


def absorb(twin, c):
    """두 곳에 올라온 공모전이면 더 알맞은 주소와 더 먼저 올라온 날을 남긴다(모르면 옛것으로 본다).
    fix.json 의 rank -1 은 원래 공고로 두라는 뜻"""
    twin['born'] = min(twin.get('born') or '', c.get('born') or '')
    twin['ids'] = twin.get('ids', []) + [c['id']] + c.get('ids', [])
    twin['fps'] = {**prints(c), **prints(twin)}
    twin['spn'] = twin['spn'] + c['spn']
    twin['clk'] = twin['clk'] + c['clk']
    for k in ('sfix', 'afix'):
        twin[k] = c[k] if twin[k] is None else twin[k]
    if 'pzs' in twin:                    # 공모전만. 대외활동은 상금이 없다
        twin['pzs'], twin['pfix'] = twin['pzs'] + c['pzs'], c['pfix'] if twin['pfix'] is None else twin['pfix']
    if c.get('rank', 9) < twin.get('rank', 9):
        twin['link'], twin['rank'] = c['link'], c['rank']


def join_who(twin, c):
    """대상을 직접 확인한 쪽이 있으면 묻지 않고, 없으면 어느 한쪽이라도 걸린 까닭을 남긴다"""
    twin['whold'] = '' if twin.get('wset') or c.get('wset') else twin['whold'] or c['whold']
    twin['wset'] = twin.get('wset') or c.get('wset')
    both = twin.get('uask') or c.get('uask') or []          # 안 보이게 되는 쪽 글에만 적힌 조건도 읽어 본다. 참가비는 대상과 따로 확인한다
    twin['cset'] = twin.get('cset') or c.get('cset')                      # 참가비를 직접 확인한 쪽이 있으면 참가비는 다시 묻지 않는다
    twin['uask'] = [x for x in both if not (twin['cset'] if '참가비' in x else twin['wset'])]


def join_end(o, L):
    """두 번 올라온 공고 o 의 마감을 정한다. L 은 (마감, 표시, 싣지 않는 까닭, 사이트, 직접 확인함)들"""
    L = [x for x in L if x[4]] or L                                              # 직접 확인한 것이 있으면 그것만 본다
    sure, ends = [x[:2] for x in L if not x[2]], {x[0] for x in L}
    clash = next((x[2] for x in L if '서로 다름' in x[2]), '')
    if sure and not clash and len({e for e, _ in sure}) == 1:                    # 한쪽이라도 확인된 마감이 있으면 그 날
        o['end'], o['ck'], o['hold'] = *min(sure), ''
    elif sure:
        o['hold'] = clash or '두 곳에 올라온 마감이 서로 다름: ' + ', '.join(sorted({e[5:].replace('-', '/') for e, _ in sure}))
    elif len(ends) == 1 and len({x[3] for x in L}) > 1 and all('칸에만' in x[2] for x in L):      # 두 사이트의 칸에 같은 날이 적혀 있다
        o['ck'], o['hold'] = '', ''


def merge(items):
    """같은 공모전이 두 번 있으면 하나로. 정보가 빈 칸은 서로 채운다.
    마감일은 확인된 쪽을 쓴다. 어느 쪽도 글에서는 확인이 안 됐지만 두 사이트의 칸이 같으면 확인된 것으로 본다"""
    kept = []
    for c in sorted(items, key=lambda c: ('mate' in c, c['src'] != '링커리어')):
        twin = next((o for o in kept if o['end'] == c['end'] and (c.get('mate') == o['id'] or same(o, c)) or relisted(o, c)), None)
        if twin:
            for f in ('prize', 'man', 'who', 'start', 'poster_src'):
                twin[f] = twin[f] or c[f]
            g = 1 if '대학원생' in c['who'] and c.get('grad') != 2 else c.get('grad')     # 씽굿에는 대학원생 칸이 따로 있어서, 한쪽에만 적혀 있어도 안다
            if g is not None and not twin.get('grad'):
                twin['grad'] = g
            join_who(twin, c)
            for f in () if twin.get('set') else ('stu', 'only', 'lim'):                    # 대상을 직접 정해 둔 공고는 그대로 둔다
                twin[f] = twin.get(f) or c.get(f) or ''
            absorb(twin, c)
            twin['all'].append((c['end'], c['ck'], c['hold'], c['src'], c.get('hset')))
        else:
            kept.append({**c, 'all': [(c['end'], c['ck'], c['hold'], c['src'], c.get('hset'))]})
    for o in kept:
        if len(L := o.pop('all')) > 1:
            join_end(o, L)
    return kept


# ── 공모전과 상시·기타 나누기 ─────────────────────────────
# 달력에는 작품이나 아이디어를 내고 겨루는 것만 남긴다. 나머지는 지우지 않고 '상시·기타'에 모은다
CONTEST = r'공모전|경진대회|콘테스트|contest|해커톤'
STAGE = (r'콩쿠르|콩쿨|piano competition|마라톤|러닝|audition|가요제|가수|싱어송라이터|시낭송|말하기 대회|퍼레이드'
         r'|(댄스|무용|합창|밴드|노래|가창|치어리딩|태권도|바둑) ?(경연|대회|페스티벌)')
SKIP = r'오디션|슈퍼스타K|audition|내일배움카드|국비 ?(지원|교육|과정)|K-?디지털 ?트레이닝'           # 기획사 오디션과 국비 교육 광고는 싣지 않는다
JOIN = (r'장학생|입주기업|수강생|교육생|서포터즈|기자단|체험단|탐정단|발표자|유튜버|크리에이터 모집|내일배움카드|연구과제|지원사업|지원 ?프로젝트'
        r'|전시 지원|전시회|초대전|개인전|국제전(?!자)|open call|작가 모집|작가 공모|작가 \d+명|출간 작가|이벤트|설문|매주')
WORK = r'공모|챌린지|challenge|competition|대회|메이커톤|아이디어톤|게임잼|신춘문예|문학상|신인상|award|어워드|어워즈|영화제|영상제|사진전|등단'


def is_etc(c):
    has = lambda pat: re.search(pat, c['title'], re.I)
    if 'etc' in c:                                       # fix.json 에 손으로 정해 둔 것
        return bool(c['etc'])
    if has(r'상시|수시 ?(접수|모집)') or set('sb') & set(c['ck']) or c['start'] and days(c['start'], c['end']) > 200:
        return True                                      # 반년 넘게 열어 두는 것, 마감일이 안 적힌 것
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
    if c.get('poster_src') == '':                  # fix.json 에서 뺀 그림(다른 공고의 포스터를 잘못 올린 것)
        path.unlink(missing_ok=True)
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
    """제목은 다르게 적혔어도 포스터와 마감일이 같으면 같은 공모전이다.
    포스터가 닮기만 한 다른 공모전이 합쳐져 하나가 안 보인 적이 있어서(12월 28일), 주최가 같거나 제목도 어느 정도 닮아야 한다"""
    akin = lambda a, b: same_host(a['host'], b['host']) or SequenceMatcher(None, key(a['title']), key(b['title'])).ratio() > .4
    kept, marks = [], {}
    for c in live:
        m = shape(c) if c['img'] else []
        # 거의 빈 그림(40칸 미만)은 서로 닮아 보이므로 견주지 않는다
        twin = next((o for o in kept if sum(m) > 40 and o['end'] == c['end'] and marks[o['id']] and not (o.get('solo') or c.get('solo')) and akin(o, c)
                     and sum(x != y for x, y in zip(m, marks[o['id']])) <= 12), None)
        if twin:
            for f in ('prize', 'man', 'who', 'start'):
                twin[f] = twin[f] or c[f]
            if twin['hold'] and not c['hold']:
                twin['ck'], twin['hold'] = c['ck'], ''
            join_who(twin, c)
            absorb(twin, c)
        else:
            kept.append(c)
            marks[c['id']] = m if sum(m) > 40 else []
    return kept


def cert_end(host):
    """누리집 보안 인증서가 끝나는 때(세계 표준시, 20261226235959). 못 이으면 빈칸.
    확인하는 기능에 맡기지 않고 날짜를 직접 읽는다. 중간 인증서를 빠뜨린 누리집은 갱신하는 컴퓨터가 날짜를 보기도 전에 다른 까닭으로 멈춰서, 끝난 것을 놓쳤다(12월 28일 안양시청소년재단)"""
    way = ssl.create_default_context()
    way.check_hostname, way.verify_mode, way.options = False, ssl.CERT_NONE, way.options | 4          # 4 는 오래된 서버와도 잇는다
    way.set_ciphers('DEFAULT:@SECLEVEL=0')
    for _ in range(2):
        try:
            with socket.create_connection((host, 443), 7) as s, way.wrap_socket(s, server_hostname=host) as t:
                short, full = re.findall(rb'\x17\x0d(\d{12})Z|\x18\x0f(\d{14})Z', t.getpeercert(True))[1]          # 앞의 것은 시작하는 때
            return (b'20' + short if short else full).decode()
        except Exception:
            pass
    return ''


def lapsed(items):
    """보안 인증서 날짜가 지난 누리집들. 누르면 '연결이 비공개로 설정되어 있지 않습니다' 경고가 뜨므로, 그 기관이 고칠 때까지 원래 공고로 보낸다.
    이번에 못 이은 곳은 지난번에 본 대로 둔다. hold.json 의 '인증서 끝난 누리집'에 적어 둔다"""
    all_ = json.loads(HOLD.read_text('utf8')) if HOLD.exists() else {}
    was = {x['host']: x for x in all_.get('인증서 끝난 누리집', [])}
    hosts = sorted({urlsplit(c['link']).hostname for c in items if (c.get('link') or '').startswith('https')} - {None})
    now = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
    with ThreadPoolExecutor(24) as ex:
        for h, end in zip(hosts, ex.map(cert_end, hosts)):
            if end and end > now:
                was.pop(h, None)
            elif end:
                was[h] = dict(host=h, end=end)
    all_['인증서 끝난 누리집'] = [was[h] for h in sorted(was)]
    HOLD.write_text(json.dumps(all_, ensure_ascii=False, indent=1), 'utf8', newline='\n')
    if was:
        print('보안 인증서가 끝나서 원래 공고로 보내는 곳', ', '.join(sorted(was)))
    return set(was)


def opens(c, bad):
    """누르면 열릴 주소. 공식 모집 글이 없거나 그 누리집에 경고가 뜨면 원래 공고"""
    return c['link'] if c.get('link') and urlsplit(c['link']).hostname not in bad else c['url']


KEYS = ('title', 'etc', 'field', 'who', 'grad', 'only', 'lim', 'link', 'rank', 'poster_src', 'prize', 'where', 'by')       # fix.json 에서 그대로 덧씌우는 칸. by 는 원문에 적힌 주최
KEEP = ('id', 'title', 'host', 'url', 'who', 'few', 'lim', 'no', 'ck', 'memo', 'man', 'prize', 'start', 'end', 'at', 'where', 'born', 'field', 'pop', 'etc', 'img')


def who_hold(c):
    """포스터나 접수 양식에 적힌 대상이 글이나 대상 칸보다 좁으면 그 까닭. 대학원생이 안 된다고 적혀 있으면 묻지 않고 바로 따른다"""
    wide = bool((WIDE | {'대상 제한 없음'}) & set(c.get('who') or [])) and not c.get('stu')
    for name, p in (('포스터', c.get('pt') or {}), ('양식', c.get('pg') or {})):
        if p.get('only') and not c.get('only'):
            return f"대상 확인: {name}에는 {p['only']}"
        if p.get('stu') and wide:
            return f'대상 확인: {name}에는 학생만'
        if p.get('lim') and p['lim'].replace('만 ', '') != (c.get('lim') or '').replace('만 ', ''):
            return f"대상 확인: {name}에는 {p['lim']}"
    return ''


def unsure(c, f):
    """사이트에는 싣되 지원 조건을 직접 읽어 봐야 하는 까닭. 조건을 적었거나(lim, only, few) 읽어 봤으면(seen 대상) 끝난 것이다"""
    if {'lim', 'only', 'few'} & f.keys() or '대상' in f.get('seen', ''):
        return []
    P = [p for p in (c, c.get('pt'), c.get('pg')) if p]
    out = ['지역·학년·전공·경력·팀 조건'] * any(p.get('nar') for p in P + [c.get('pi') or {}]) + ['대상이 글에 안 적혀 있음. 공식 화면을 볼 것'] * (not any(p.get('told') or p.get('can') for p in P))
    if 'can' in c:
        young = re.search(r'(1\d|2[01])세( 이하)?$', c.get('age') or '')                 # 스물한 살까지만 받는 활동은 대학원생이 있을 수 없다
        more = {k for p in P[1:] if p.get('told') for k in p.get('can') or ''} - set(c['can']) if c.get('told') and 'can' not in f and not young else ()
        return out + [f"포스터나 양식에는 {'·'.join({'u': '대학생', 'g': '대학원생', 'j': '졸업생', 'a': '모두'}[k] for k in sorted(more))}도 됨"] * bool(more)
    return out + ['글에는 누구나로 적혀 있음'] * (any(p.get('wide') for p in P) and bool(c.get('who')) and not (WIDE | {'대상 제한 없음'}) & set(c['who']) and 'who' not in f)


def sorts(c):
    """분야 버튼이 제목과 다르면 글을 보고 fix.json 의 field 로 정한다. 무엇을 내는 대회인지가 기준이다"""
    t = [n for n, pat in TOLD if re.search(pat, c['title'], re.I)]
    return [f"분야: 제목은 {', '.join(t)} / 고른 칸은 {', '.join(c['field'])}"] if t and set(t) != set(c['field']) and not c.get('fset') and not c.get('etc') else []


def costly(c, f):
    """책이나 제품을 사야 하는지, 공식 화면에만 참가비가 적혀 있는지 직접 읽어 봐야 하는 까닭. 읽어 봤으면 seen 에 참가비를 적는다"""
    P = [c, c.get('pt') or {}, c.get('pg') or {}]
    inner = c.get('pi') or {}
    known = any(p.get('fee') or (p.get('pz') or {}).get('c') for p in P) or 'pay' in f or c.get('pay') or re.search('참가비|회비|출품료|기금|구매', f.get('prize') or '')
    if known or '참가비' in f.get('seen', ''):
        return []
    return ['참가비나 사야 할 것이 있는지 볼 것'] if any(p.get('buy') for p in P + [inner]) or inner.get('fee') else ['공식 화면에 참가비가 적혀 있음'] * bool(c.get('pfee'))


def by_hand(c, f):
    """마감과 표시를 정한다. (마감, 표시, 싣지 않는 까닭, 덧붙일 말)
    fix.json 은 공고를 직접 열어 보고 바로잡은 값이다. of 는 그때 공고 칸에 있던 마감이라, 주최 측이 그 뒤에 칸을 바꿨으면 쓰지 않고 처음부터 다시 맞대 본다.
    end 바로잡은 마감, ends 여러 번 여는 대회의 마감들(지나면 다음 것), ck 표시, seen 눈으로 확인한 것(마감, 대상), memo 화면에 덧붙일 말"""
    end, ck, hold = settle(c)
    if f.get('of', c['end']) != c['end'] or not ({'end', 'ends', 'ck'} & f.keys() or '마감' in f.get('seen', '')):
        return end, ck, hold, None
    left = [d for d in f.get('ends', []) if d >= TODAY]
    memo = f.get('memo', f"다음 접수는 {int(left[1][5:7])}월 {int(left[1][8:])}일까지" if len(left) > 1 else '')
    if hold == '접수 양식이 닫힘' or hold.startswith(OFF) and '내려감' not in f.get('seen', ''):
        return c['end'], '', hold, ''
    # 마감도 표시(ck)도 따로 안 적었으면 글에서 확인된 날을 쓴다. 칸에는 석 달 뒤가 저절로 들어가 있을 때가 있다(12월 31일 창동 애플 봉사단: 글 1월 31일, 칸 3월 27일)
    return (left or [f.get('end', c['end'] if hold or 'ck' in f else end)])[0], f.get('ck', re.sub('[bs]', '', ck) if not hold else 'f' * ('f' in (c.get('roll') or ''))), '', memo


def checked(c, f):
    """맞대 본 결과와 직접 확인한 값(f)을 넣는다. hold 마감 때문에, whold 대상 때문에 싣지 않는 까닭"""
    end, ck, hold, memo = by_hand(c, f)
    hold = hold or shifted(c, f, end)
    if not c.get('lim') and not {'who', 'only', 'lim'} & f.keys():          # 나이가 포스터나 양식에만 적혀 있으면 그 값을 쓴다
        c = {**c, 'lim': next((p['lim'] for p in (c.get('pt') or {}, c.get('pg') or {}) if re.fullmatch(r'(만 )?\d\d세 이상', p.get('lim') or '')), c.get('lim') or '')}
    whold = '' if {'who', 'only', 'lim', 'grad'} & f.keys() or '대상' in f.get('seen', '') else who_hold(c)
    no = any((c.get(k) or {}).get('no') for k in ('pt', 'pg')) and c.get('grad', 0) in (0, None)
    ask = unsure(c, f) + costly(c, f)
    return {**c, **starts(c, f), **prizes(c, f), 'end': end, 'ck': ck, 'hold': hold, 'whold': whold, 'uask': ask, 'cset': '참가비' in f.get('seen', ''), 'fset': 'field' in f, 'memo': memo or '', 'hset': memo is not None, 'wset': not whold and bool({'who', 'only', 'lim', 'grad'} & f.keys() or '대상' in f.get('seen', '')), **({'grad': -1} if no else {}),
            **(dict(stu='', only='', lim='', set=1) if 'who' in f else {}), **{k: v for k, v in f.items() if k in KEYS}}


def dropped(c, f):
    """끝났거나 모집이 아니라고 직접 확인한 공고. of 가 있으면 주최 측이 마감을 바꿨을 때 다시 살린다"""
    return bool(f.get('drop')) and f.get('of', c['end']) == c['end']


def park(name, items, say='확인이 안 끝나서 안 실은 것'):
    """확인이 안 끝난 공고를 hold.json 에 적어 둔다. 사이트에는 안 나온다. 나중에 직접 열어 보고 fix.json 에 적으면 실린다"""
    all_ = json.loads(HOLD.read_text('utf8')) if HOLD.exists() else {}
    all_[name] = [dict(id=c['id'], end=c['end'], why=c['hold'] or c['whold'], title=c['title'], url=c['url'], **{k: c[k] for k in ('v', 'ask', 'ids') if c.get(k)}) for c in sorted(items, key=lambda c: c['end'])]
    HOLD.write_text(json.dumps(all_, ensure_ascii=False, indent=1), 'utf8', newline='\n')
    print(name, say, len(items))
    for c in all_[name]:
        print('  ', c['id'], c['end'], c['why'], '|', c['title'][:40])


def tidy(items, bad=None):
    """같은 공모전을 합치고 화면에 나갈 값을 정한다. (실어도 되는 것, 확인이 안 끝난 것, 보안 인증서가 끝난 누리집)"""
    # 끝난 옛 공고는 먼저 뺀다(합치면 접수를 연장한 공모전이 사라진다)
    live = merge([c for c in items if TODAY <= c['end'] <= HORIZON and not re.search(SKIP, c['title'], re.I)])
    # 대학생이 낼 수 있는 것만. 대상이 비어 있으면 남긴다
    # 올린 사람이 고른 칸이 '직장인/일반인'이나 '지역 제한'뿐이어도 글에는 누구나 된다고 적힌 공고가 있어서, 빼지 않고 읽어 본 뒤에 정한다(12월 29일에 스무 개 가운데 여섯 개가 그랬다)
    ok = {'누구나', '대학생', '대학원생', '일반인', '직장인/일반인', '지역 제한'}
    live = [c for c in live if not c['who'] or ok & set(c['who']) or any('대학' in w or '누구나' in w for w in c['who'])]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(poster, live))
    live = merge_posters(live)
    trusted(live)
    held = [c for c in live if c['hold'] or c['whold']]
    live = [c for c in live if not c['hold'] and not c['whold']]
    bad = lapsed(live) if bad is None else bad
    for c in live:             # 주최 칸에 모은 사이트 이름만 적힌 공고는 비워 둔다
        if c['man'] > 100000:      # 10억 원이 넘으면 잘못 적힌 금액으로 보고 비운다(65억 원으로 적힌 작곡 공모전이 있었다)
            c['man'], c['prize'] = 0, ''
        if c.get('only'):           # 환자 가족이나 어느 한 대학 학생처럼 특정한 사람만 되는 공모전. '전체'에는 두고 대상 버튼에서는 뺀다
            c.update(who=[c['only']], few=1)
        elif c.get('grad') == 2:    # 로스쿨처럼 대학원에 다니는 사람만
            c['who'] = ['대학원생']
        elif c.get('stu') and {'누구나', '대학생'} & set(c['who']) and WIDE & set(c['who']):     # 대상 칸은 '누구나'인데 글에는 학생만 된다고 적힌 공모전
            c['who'] = ['대학생'] + ['대학원생'] * ('g' in c['stu'])
        if only_student(c):         # 대학원생도 된다고 적혀 있으면 대상에 더하고, 학부생만 되면 no
            g = c['grad'] if 'grad' in c else grad_of(c['title'], '') or None
            c.update({} if g is None else dict(who=c['who'] + ['대학원생']) if g > 0 else dict(no=1) if g else {})
        if is_etc(c):
            c['etc'] = 1
        else:
            c.pop('etc', None)
        c['start'] = shown_start(c)
        c['prize'], c['pask'] = shown_prize(c)
        c['at'], more = shown_at(c)
        c['uask'] = c['uask'] + more + sorts(c)
        c['url'] = opens(c, bad)
        if not c.get('born'):       # 올라온 날(NEW 표시와 최신순에 쓴다)을 모르면 칸을 비운다. 최신순에서는 맨 뒤로 간다
            c.pop('born', None)
        c['host'] = c.get('by') or ('' if c['host'].strip() in ('링커리어', '씽굿', '위비티') else c['host'])      # 올린 사람(대행사)이 아니라 원문의 주최
    return live, held, bad


# ── 직접 읽은 공고만 싣기 ─────────────────────────────────
# 저절로 읽은 값만으로는 모자란다. 12월 28일에 재어 보니 공고 450개 가운데 350개에서 대상, 조건, 참가비가 틀리거나 빠졌다.
# 그래서 새 공고는 원문과 직접 맞대 보고 적기.py 봄 으로 적은 뒤에야 실리고, 실린 뒤에는 그때 본 값만 보인다(사용자 "틀린내용 절대 있어선 안됨").
# seen.json 에 1 이나 again 이 적혀 있으면 방금 읽었거나 고친 공고다. 내 컴퓨터에서 --다시정리 를 돌릴 때 그 값이 적힌다
LOOSE = ('id', 'pop', 'img')                       # 틀릴 것이 없는 칸


def shows(c, keep):
    return {k: c[k] for k in keep if k not in LOOSE and c.get(k) not in (None, '', 0, [])}


def just(s):
    """방금 읽었거나 고쳐서 아직 값을 안 적은 공고"""
    return s is not None and (not isinstance(s, dict) or bool(s.get('again')))


def mates(items, seen, fix={}):
    """읽을 때 하나로 합쳐져 있던 짝에 대표 번호를 적어 둔다. 짝은 늘 대표 뒤에 온다.
    받은 순서가 바뀌거나 포스터를 못 받아서 짝이 갈라지면, 읽은 공고가 '새 공고'로 바뀌어 사이트에서 빠졌다(12월 28일에 흉내 내 보고 찾음).
    fix.json 에 same 0 이라고 적은 공고(solo)는 읽어 보고 다른 모집으로 정한 것이라 저절로 합치지 않는다(모두다양성센터 수요일반과 토요일반)"""
    own = {i: r for r, s in seen.items() if isinstance(s, dict) for i in s.get('with', []) if i != r and i not in seen}
    return [{**c, 'mate': own[c['id']]} if c['id'] in own else {**c, 'solo': 1} if fix.get(c['id'], {}).get('same') == 0 else c for c in items]


WEAK = r'글을 아직 못 읽음|포스터를 아직 못 읽음|마감일이 (공고 칸에만 있음|어디에도 없음)'          # 다른 말이 적힌 것이 아니라, 볼 것이 지금 없는 것


def known(items, seen, full):
    """읽어 본 공고와, 그때 하나로 합쳐져 있던 공고. 방금 읽은 것은 지금 합쳐져 있는 공고까지.
    직접 확인한 공고에는 그때의 마감과 표시를 sure 에 적어 둔다(trusted 가 쓴다)"""
    def trust(c):
        s = seen.get(c['id'])
        return {**c, 'sure': [s['end'], s.get('ck', '')]} if isinstance(s, dict) and s.get('end') else c
    ids = set(seen) | {i for s in seen.values() if isinstance(s, dict) for i in s.get('with', [])} | {i for c in full if just(seen.get(c['id'])) for i in c.get('ids', [])}
    return [trust(c) for c in items if c['id'] in ids]


def trusted(live):
    """직접 확인한 공고는 마감이 그대로면 근거가 잠깐 안 열린다고 빼지 않는다. 까닭은 weak 에 남겨 직접 볼 목록에 뜨게 한다"""
    for c in live:
        if c.get('sure') and c['sure'][0] == c['end'] and re.fullmatch(WEAK, c['hold']):
            c['weak'], c['hold'], c['ck'] = c['hold'], '', c['sure'][1]


def astray(name, seen, fix, live, act, old=()):
    """읽고 실었던 공고가 마감 전인데 사이트에도, 어느 목록에도 없으면 '빠진 …'에 적는다. 늘 0이어야 한다. 까닭 없이 사라지는 것을 놓치지 않으려는 것이다.
    올린 쪽이 마감을 앞당겨 이미 끝난 것은 다음 날 자료에서 지워지므로, 지난 자료 old 에서 보고 '끝난 …'에 적어 가른다(12월 28일에 두 개가 그랬다).
    같은 곳이 새로 올리면서 지운 옛 글은 새 글의 ids 에 들어 있다"""
    all_ = json.loads(HOLD.read_text('utf8')) if HOLD.exists() else {}
    have = {i for c in live for i in (c['id'], *c.get('ids', []))} | {i for k in ('', '새 ', '바뀐 ', '고친 ') for c in all_.get(k + name, []) for i in (c['id'], *c.get('ids', []))}
    left = {i: s for i, s in seen.items() if isinstance(s, dict) and s.get('end', '') >= TODAY and ('kind' in s) == act and i not in have and not {'drop', 'same'} & fix.get(i, {}).keys()}
    over = {c['id'] for c in old if c['end'] < TODAY} | {c['id'] for c in all_.get('끝난 ' + name, [])}
    rows = lambda say, done: [dict(id=i, end=s['end'], hold=say, title=s.get('title', ''), url=s.get('url', '')) for i, s in left.items() if (i in over) == done]
    park('끝난 ' + name, rows('올린 쪽이 마감을 앞당겨 이미 끝남', True), '읽은 뒤에 마감이 앞당겨져 내린 것')
    park('빠진 ' + name, rows('읽고 실었던 공고가 까닭 없이 빠짐', False), '있으면 안 되는 것. 까닭을 찾을 것')


def sound(c):
    """화면이 읽을 수 있는 모양인지. 하나만 어긋나도 목록 전체가 안 뜨므로 그 공고만 뺀다. 빠진 것은 '빠진 …' 목록에 뜬다(astray)"""
    text = lambda x: isinstance(x, str) and bool(x)
    many = lambda x: isinstance(x, list) and all(map(text, x))
    run = c.get('run') or ['-', '']
    return (all(text(c.get(k)) for k in ('id', 'title', 'url', 'end')) and c['url'].startswith('http') and bool(re.fullmatch(r'20\d\d-\d\d-\d\d', c['end']))
            and all(isinstance(c.get(k) or '', str) for k in ('host', 'start', 'at', 'ck', 'memo', 'where', 'lim', 'born', 'prize'))
            and (many(c['kind']) and bool(c['kind']) and isinstance(c.get('can') or '', str) and many(c.get('gain') or []) and isinstance(run, (list, tuple)) and len(run) == 2 and text(run[0]) and isinstance(run[1], str)
                 if 'kind' in c else many(c.get('field')) and bool(c['field']) and many(c.get('who'))))


def looked(name, live, full, keep, seen, fix):
    """읽어 본 공고 live 를 그때 본 값으로 맞춘다. 그 뒤에 값이 달라진 것과 처음 보는 공고는 hold.json 에 적어 다음 확인 때 읽는다.
    달라진 값은 읽을 때까지 보이지 않고, 마감이 앞당겨졌으면 바로 내린다. 여러 번 여는 대회가 직접 적어 둔 다음 마감으로 넘어가는 것은 괜찮다.
    직접 적은 조건은 원문이 바뀌어도 그대로 남으므로, 글이나 포스터가 고쳐졌는지도 본다(12월 28일에 발대식 날짜가 3월 6일에서 13일로 바뀐 공고가 있었다)"""
    out, moved, edited, wrote = [], [], [], 0
    for c in live:
        if c['id'] not in seen:                    # 합쳐져 있던 짝만 남은 것
            continue
        v, s, f, now = shows(c, keep), seen[c['id']], fix.get(c['id'], {}), prints(c)
        had = s.get('h') or {} if isinstance(s, dict) and s.get('again') != 2 else {}          # 읽을 때의 글과 포스터. 다시 읽고 '봄'을 적은 공고(again 2)만 지금 것으로 바꾼다
        what = [w for n, w in enumerate(('글', '포스터')) if any(i in had and x[n] and had[i][n] and x[n] != had[i][n] for i, x in now.items())]
        if what:
            edited.append({**c, 'hold': f"읽어 본 뒤에 올린 쪽이 고침: {', '.join(what)}"})
        if just(s):
            if '--다시정리' in sys.argv:
                seen[c['id']], wrote = {**v, **({'with': sorted(set(c['ids']))} if c.get('ids') else {}), 'h': {**now, **had}}, wrote + 1
                if isinstance(s, dict):
                    print('   고친 값', c['id'], c['title'][:24], {k: [s.get(k), v.get(k)] for k in keep if k not in LOOSE and s.get(k) != v.get(k)})
        else:
            free = {'url'} if v['url'].startswith((LK, TC, WV)) or v['url'] == f.get('link') else set()
            if v['end'] != s['end'] and v['end'] in f.get('ends', []):
                free |= {'end', 'ck', 'memo', 'at', 'start'}
            diff = [k for k in keep if v.get(k) != s.get(k) and k not in free and k not in LOOSE]
            if diff:
                moved.append({**c, 'hold': '읽어 본 뒤에 바뀜: ' + ', '.join(diff), 'v': {k: [s.get(k), v.get(k)] for k in diff}})
                if v['end'] < s['end']:
                    continue
                c = {**c, **{k: s.get(k, type(v.get(k))()) for k in diff}}
        if c['end'] >= TODAY and sound(c):
            out.append(c)
    if wrote:
        SEEN.write_text('{\n' + ',\n'.join(f' "{i}": {json.dumps(seen[i], ensure_ascii=False, separators=(",", ":"))}' for i in sorted(seen)) + '\n}\n', 'utf8', newline='\n')
        print(name, '읽은 값을 적음', wrote)
    park('새 ' + name, [{**c, 'hold': '새 공고', 'v': shows(c, keep), 'ask': c.get('uask', []) + c.get('pask', []) + c.get('gask', [])} for c in full if c['id'] not in seen], '읽어 본 뒤에 실을 새 공고')
    park('바뀐 ' + name, moved, '읽어 본 뒤에 값이 달라진 것')
    park('고친 ' + name, edited, '올린 쪽이 글이나 포스터를 고친 것. 직접 적은 값이 옛것일 수 있으니 다시 읽을 것')
    return out


def main():
    POSTERS.mkdir(parents=True, exist_ok=True)
    DATA.parent.mkdir(parents=True, exist_ok=True)
    old = {c['id']: c for c in json.loads(CACHE.read_text('utf8'))} if CACHE.exists() else {}
    items, failed = [], []
    for name, fn, pre in (('링커리어', linkareer, 'lk'), ('씽굿', thinkgood, 'tc'), ('위비티', wevity, 'wv')):       # 위비티는 앞의 두 곳에 없는 것만 더한다
        before = [c for i, c in old.items() if i.startswith(pre)]
        if '--다시정리' in sys.argv:       # 새로 받지 않고 지난 자료로 화면 자료만 다시 만든다
            items += before
            continue
        try:
            got = fn({**old, **{c['id']: c for c in items}})
            # 갑자기 반의반으로 줄면 사이트 모양이 바뀐 것으로 보고 어제 자료를 지킨다
            if len(got) < max(1, len(before) // 4):
                raise RuntimeError(f'{len(got)}개뿐')
        except Exception as e:
            print(f'{name} 실패: {type(e).__name__} {e} → 지난 자료 {len(before)}개 사용')
            failed.append(name)
            got = before
        print(name, len(got))
        items += got
    if {'링커리어', '씽굿'} <= set(failed):
        sys.exit('큰 두 곳이 모두 실패해서 아무것도 바꾸지 않았습니다.')
    if '--다시정리' not in sys.argv:
        choose_links(items)
        look_posters(items)
        look_forms(items)
        confirm(items)
        look_inner(items)
    CACHE.write_text(json.dumps(items, ensure_ascii=False, indent=0), 'utf8', newline='\n')

    # 공고를 직접 열어 보고 바로잡은 값(마감일, 같은 공모전, 나누기, 누르면 열릴 주소)을 덧씌운다
    fix = json.loads((ROOT / 'fix.json').read_text('utf8'))
    items = [checked(c, fix.get(c['id'], {})) for c in items if not dropped(c, fix.get(c['id'], {}))]
    ids = {c['id'] for c in items if c['end'] >= TODAY} | {i for i, f in fix.items() if f.get('drop')}
    items = [c for c in items if fix.get(c['id'], {}).get('same') not in ids]
    seen = json.loads(SEEN.read_text('utf8'))      # 없으면 여기서 멈추고 사이트는 지난 모습 그대로 남는다
    items = mates(items, seen, fix)
    full, held, bad = tidy(copy.deepcopy(items))
    live = looked('공모전', tidy(known(items, seen, full), bad)[0], full, KEEP, seen, fix)
    park('공모전', [c for c in held if c['id'] not in {x['id'] for x in live}])
    park('가려진 공모전', [{**c, 'hold': hidden(c)} for c in live if hidden(c)], '사이트에는 그대로 두고 공식 화면을 볼 것')
    astray('공모전', seen, fix, live, False, old.values())
    park('상금', [{**c, 'hold': '더 확인: ' + ', '.join(c['pask'])} for c in full if c['pask'] and c['id'] in seen], '사이트에는 실었지만 상금이나 참가비를 더 확인할 것')
    park('조건', [{**c, 'hold': '더 확인: ' + ', '.join(c['uask'])} for c in full if c['uask'] and c['id'] in seen], '사이트에는 실었지만 지원 조건을 더 확인할 것')
    live.sort(key=lambda c: (c['end'], -c['pop']))
    names = {c['id'] for c in live}
    for f in POSTERS.glob('*.webp'):
        if f.stem not in names:
            f.unlink()
    # 새로 받지 않았으면 화면의 확인 시각도 그대로 둔다
    when = json.loads(DATA.read_text('utf8'))['updated'] if '--다시정리' in sys.argv and DATA.exists() else NOW.strftime('%Y-%m-%d %H:%M')
    DATA.write_text(json.dumps(dict(updated=when, stale=failed, items=[{k: c[k] for k in KEEP if c.get(k) not in (None, '') or k in ('prize', 'host', 'start')} for c in live]),
                               ensure_ascii=False, separators=(',', ':')), 'utf8', newline='\n')
    main_ = [c for c in live if 'etc' not in c]
    print('공모전', sum('etc' not in c for c in live), '상시·기타', sum('etc' in c for c in live), '포스터 없음', sum(not c['img'] for c in live), '상금 모름', sum(not c['prize'] for c in live))


if __name__ == '__main__':
    main()
