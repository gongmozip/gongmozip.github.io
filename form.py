# 접수 양식(구글, 네이버, 마이크로소프트, 탈리)을 열어 아직 받고 있는지와 거기 적힌 글을 읽는다. 답을 쓰거나 보내지 않는다.
# 화면에 숨어 있는 '마감되었습니다' 문구는 믿지 않는다. 주최 측이 미리 써 둔 것이라 받는 중에도 들어 있다(12월 28일 셀라듀에서 잘못 읽었다)
import html, json, re, urllib.error, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (compatible; contest-calendar/1.0)'}
FORM = (r'forms\.gle|docs\.google\.com/forms|form\.naver\.com|naver\.me|forms\.(cloud\.microsoft|office\.com|microsoft\.com)|tally\.so/'
        r'|//(www\.)?(bit\.ly|buly\.kr|tinyurl\.com|url\.kr|me2\.do|han\.gl|abit\.ly|vo\.la|vvd\.bz|zrr\.kr|c11\.kr|m\.site\.naver\.com)/')          # 뒤의 것은 짧은 주소. 열어 보면 양식인 때가 많다(동양북스 스터디는 여기에만 도서 구매가 필수라고 적혀 있었다)

LINK = (r'https?://(?:www\.)?(?:forms\.gle|docs\.google\.com/forms|form\.naver\.com|naver\.me|forms\.(?:cloud\.microsoft|office\.com|microsoft\.com)|tally\.so'
        r'|bit\.ly|buly\.kr|tinyurl\.com|url\.kr|me2\.do|han\.gl|abit\.ly|vo\.la|vvd\.bz|zrr\.kr|c11\.kr|m\.site\.naver\.com)/[\w\-./?=&%]+')


def inside(page):
    """공식 글 안에 걸린 접수 양식 주소들. 공고 글에는 주소가 없고 여기에만 걸려 있는 곳이 많다"""
    t = html.unescape(page.replace('\\/', '/').replace('\\u002F', '/'))
    return list(dict.fromkeys(u.rstrip('.&') for u in re.findall(LINK, t)))

def fetch(u, n=1500000):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15) as r:
        return r.geturl(), r.read(n).decode('utf8', 'replace')


def google(url, page):
    """(받고 있는지, 줄들)"""
    if 'closedform' in url:
        return False, []
    m = re.search(r'FB_PUBLIC_LOAD_DATA_\s*=\s*(\[.*?\]);\s*</script>', page, re.S)
    if not m:
        return None, []
    d = json.loads(m[1])[1]
    text = [d[8] if len(d) > 8 else '', d[0]] + [x for q in d[1] or [] for x in q[1:3]]          # 제목, 설명, 물음과 도움말
    return True, [x for t in text if isinstance(t, str) for x in t.split('\n')]


def naver(url):
    m = re.search(r'form\.naver\.com/response/([\w-]+)', url)
    if not m:
        return None, []
    try:
        d = json.loads(fetch(f'https://survey-api.naver.com/api/form/surveys/{m[1]}/access?ignoreCount=true')[1])
    except urllib.error.HTTPError as e:                  # 로그인해야 보이는 양식은 401. 받고 있는지 알 수 없다
        if e.code == 429 or e.code >= 500:
            raise
        return None, []
    said = lambda o: ''.join(x['insert'] for x in o.get('richDescription') or [] if isinstance(x.get('insert'), str)) or ('' if 'SNS 체험단을 모집합니다.\n▶활동 내용 :\n' in (o.get('description') or '') else o.get('description') or '')
    text = [d.get('title') or '', said(d)]
    for p in d.get('pages') or []:
        text += [p.get('title') or '', said(p)] + [x for q in p.get('questions') or [] for x in (q.get('title') or '', said(q))]
    return False if re.search('CLOS|FINISH|END|COMPLET|EXPIR|STOP', d.get('status') or '') else True, [x for t in text for x in t.split('\n')]


def plain(x):
    return html.unescape(re.sub(r'<br ?/?>|</(p|div|li)>', '\n', x or '', flags=re.I)).replace('\xa0', ' ')


def microsoft(page):
    """다음 쪽에 숨은 물음까지 읽는다. 굿네이버스 활동은 매달 1만 원 후원이 필수라는 말이 둘째 쪽에만 있었다(12월 28일)"""
    m = re.search(r'"prefetchFormWithResponsesUrl"\s*:\s*"([^"]+)"', page)
    if not m:
        return None, []
    d = json.loads(fetch(json.loads(f'"{m[1]}"'))[1])
    d = d.get('form') or d
    text = [d.get('title'), d.get('description')]
    for q in (d.get('descriptiveQuestions') or []) + sorted(d.get('questions') or [], key=lambda q: q.get('order') or 0):
        pick = json.loads(q.get('questionInfo') or '{}').get('Choices') or []
        text += [q.get('title'), q.get('subtitle')] + [c.get('Description') for c in pick]
    return d.get('status') == 'Active', [re.sub('<[^>]+>', '', x) for t in text for x in plain(t).split('\n')]


def tally(page):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if not m:
        return None, []
    d = json.loads(m[1])['props']['pageProps']
    text = []
    def walk(v):
        if isinstance(v, str):
            if re.search('[가-힣]', v):
                text.append(re.sub('<[^>]+>', '', v))
        elif isinstance(v, (list, dict)):
            for x in v if isinstance(v, list) else v.values():
                walk(x)
    walk(d.get('blocks') or [])
    return (False if d.get('isClosed') or d.get('closed') else True) if text else None, [x for t in text for x in t.split('\n')]


LOST = set()       # 이번에 잠깐 못 연 주소(끊김, 너무 많이 열어서 막힘, 서버 오류). 지워진 것(404)과 로그인해야 보이는 것은 넣지 않는다


def read(u):
    """양식이면 dict(open=받고 있는지(모르면 None), lines=적힌 글). 양식이 아니거나 못 열면 None"""
    if not re.search(FORM, u):
        return None
    try:
        url, page = fetch(u)
        m = re.search(r'forms(?:/|%2F)d(?:/|%2F)([\w-]{20,})(?:/|%2F)edit', url)          # 고치는 주소를 잘못 걸어 둔 공고. 답하는 주소로 바꿔 연다
        if m:
            url, page = fetch(f'https://docs.google.com/forms/d/{m[1]}/viewform')
        ok, lines = (google(url, page) if 'docs.google.com/forms' in url else microsoft(page) if re.search(r'forms\.(cloud\.microsoft|office\.com|microsoft\.com)', url)
                     else tally(page) if 'tally.so/' in url else naver(url))
    except Exception as e:
        if not isinstance(e, urllib.error.HTTPError) or e.code in (403, 408, 425, 429) or e.code >= 500:
            LOST.add(u)
        return None
    return None if ok is None else dict(open=ok, lines=[re.sub(r'\s+', ' ', x).strip() for x in lines if x and x.strip()])
