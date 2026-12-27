# 주최 측 누리집에서 이 공고의 모집 글을 찾는다. 제목을 누르면 지원 폼이 아니라 이 글이 열리게 하려는 것이다.
import html, re, ssl, urllib.error, urllib.request
from urllib.parse import quote, unquote_plus, urldefrag, urljoin, urlsplit

UA = {'User-Agent': 'Mozilla/5.0 (compatible; contest-calendar/1.0)', 'Accept-Language': 'ko,en;q=0.6'}
# 적어 내기만 하는 화면. 줄인 주소(naver.me, bit.ly)는 열어 보고 도착한 곳으로 판단한다
FORM = (r'//forms?\.|/forms?/|contestkorea\.com/accept|grnh\.se|greenhouse\.io|forms\.gle|docs\.google\.com/forms|form\.naver\.com|walla\.my|moaform\.com|tally\.so|forms\.office|forms\.cloud\.microsoft|the-form\.io|typeform\.com|smore\.im'
        r'|jotform|surveymonkey|fillout\.com|airtable\.com|catchsecu|paperform|office\.com/r/')
SHUT = r'accounts\.google\.com|nid\.naver\.com|band\.us|open\.kakao\.com|pf\.kakao\.com|cafe\.naver\.com|youtube\.com/(@|channel|c/)|play\.google|apps\.apple|smartstore\.naver|drive\.google|docs\.google'   # 로그인이나 가입을 해야 보이는 곳, 모집 글이 아닌 채널과 가게
BOARD = r'공지|소식|알림|모집|공고|뉴스|새\s*글|게시판|이벤트|(?i:notice|news|board|event|recruit)'
NTH = r'(?:제\s*)?(\d+)\s*(기|회|차|시즌)'
WEAK = r'모집|공고|안내|참가자?|참여자?|신청|대학생|청년|프로그램|및|위한|함께|단원|기획단|서포터즈|봉사자?|자원봉사자?|전국|온라인|무료|공모전?|대회|지원|선발'


LOOSE = ssl.create_default_context()          # 인증서를 덜 갖춘 기관 누리집도 글은 읽는다. 보내는 것이 없고, 읽은 글은 주소를 고르는 데만 쓴다
LOOSE.check_hostname, LOOSE.verify_mode = False, ssl.CERT_NONE


def opened(u):
    host = urlsplit(u).hostname
    q = urllib.request.Request(quote(u.replace(host, host.encode('idna').decode(), 1), safe=":/?#[]@!$&'()*+,;=%~"), headers=UA)
    try:
        return urllib.request.urlopen(q, timeout=10)
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLError):
            return urllib.request.urlopen(q, timeout=10, context=LOOSE)
        raise


def fetch(u, n=900000):
    """(도착한 주소, 글). 화면이 아니라 파일이면 글을 비운다. 네이버 블로그는 폰 화면에서, 인스타그램 글은 퍼 가기 화면에서 읽는다"""
    m = re.match(r'https?://(?:m\.)?blog\.naver\.com/(?:PostView\.naver\?blogId=)?([\w-]+)(?:/|&logNo=)(\d+)', u)
    i = re.match(r'https?://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:p|reel)/([\w-]+)', u)
    with opened(f'https://m.blog.naver.com/{m[1]}/{m[2]}' if m else f'https://www.instagram.com/p/{i[1]}/embed/captioned/' if i else u) as r:
        v = f'https://blog.naver.com/{m[1]}/{m[2]}' if m else f'https://www.instagram.com/p/{i[1]}/' if i else r.geturl()
        if 'html' not in r.headers.get('Content-Type', 'html'):
            return v, ''
        b = r.read(n)
    t = min((b.decode(e, 'replace') for e in ('utf8', 'cp949')), key=lambda t: t.count('\ufffd'))
    return v, '' if i and re.search(r'링크가 잘못되었거나|게시물이 삭제', t) else t


def blog_posts(name):
    """네이버 블로그의 최근 글 30개 (주소, 제목)"""
    with opened(f'https://blog.naver.com/PostTitleListAsync.naver?blogId={name}&viewdate=&currentPage=1&categoryNo=0&parentCategoryNo=&countPerPage=30') as r:
        t = r.read(200000).decode('utf8', 'replace')
    return [(f'https://blog.naver.com/{name}/{n}', html.unescape(unquote_plus(x))) for n, x in re.findall(r'"logNo":"(\d+)","title":"([^"]*)"', t)]


def bare(t):
    t = re.sub(r'(?s)<!--.*?-->|<(script|style)\b.*?</\1>', ' ', t)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).strip()


def words(title, host=''):
    """제목에서 이 공고를 가려내는 낱말. 주최 이름은 그 누리집 어디에나 나오므로 뺀다"""
    t = re.sub(r'20\d\d\s*(년도?|학년도)?|' + NTH + r'|\([~∼][^)]*\)', ' ', title.lower())
    h = re.sub(r'\W', '', host.lower())
    return [w for w in dict.fromkeys(re.findall(r'[0-9a-z가-힣]{2,}', t)) if w not in h]


def score(title, text, host=''):
    """이 글이 그 공고인가(0~1). 제목의 낱말이 글에 얼마나 나오는지 보고, '모집'처럼 흔한 말은 반만 친다.
    기수나 회차는 같아야 한다. 글에 안 적혀 있거나, 제목에 이 공고만의 낱말이 없으면 확실하지 않으므로 깎는다"""
    t, want = text.lower(), {m[0] for m in re.findall(NTH, title)}
    have = {m[0] for m in re.findall(NTH, text)}
    if want and have and not want & have:
        return 0
    W = [(w, .5 if re.fullmatch(WEAK, w) else 1) for w in words(title, host)]
    s = sum(k for w, k in W if w in t) / max(1, sum(k for _, k in W))
    own = any(k == 1 and w in t for w, k in W)
    return s if own and (not want or want & have) or not own and want & have else min(s, .7) if own else min(s, .5)


def same_year(title, text):
    """목록의 글 제목에 지난해가 적혀 있으면 아니다"""
    y = {int(x) for x in re.findall(r'20[2-3]\d', text)}
    return not y or bool(y & ({int(x) for x in re.findall(r'20[2-3]\d', title)} or {max(y)})) and max(y) >= max(map(int, re.findall(r'20[2-3]\d', title)), default=2026) - 1


COMMON = '모집|공고|공모|안내|알림|행사|접수|공지|신청|선발|추가|연장|수정|재공|긴급|필독|결과|발표|채용|교육|이벤트|홍보|참여|참가|서포터|봉사|활동|청년|대학|청소년|무료|라인|상시|마감'


def stranger(title, text):
    """글 제목에 다른 기관 이름이 있으면 참. 재단 누리집에는 센터마다 비슷한 모집 글이 있다('[장안] 동아리 모집')"""
    names = re.findall(r'[가-힣]{2,}(?:센터|문화의집|수련관|도서관|복지관|대학교|구청|시청|군청)', text)
    names += [w for w in re.findall(r'[\[【(<〈]\s*([가-힣]{2,6})\s*[\]】)>〉]', text) if not re.search(COMMON, w)]
    return any(w not in title for w in names)


def plain(t):
    """주소에 든 '&amp;'만 푼다. 쌍반점 없는 '&notAncmtMgtNo'까지 풀면 주소가 깨진다"""
    return re.sub(r'&(#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+\d*);', lambda m: html.unescape(m[0]), t)


def anchors(page, base):
    """화면 안의 (주소, 글자) 목록"""
    out = {}
    for a, x in re.findall(r'(?is)<a\b([^>]*)>(.*?)</a>', page):
        h = re.search(r'(?i)href\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))', a)
        u = plain(next((g for g in h.groups() if g), '')).strip() if h else ''
        if not u or re.match(r'(?i)javascript|mailto|tel|#', u):
            continue
        u = urldefrag(urljoin(base, u))[0]
        tip = re.search(r'title\s*=\s*"([^"]*)"', a)
        t = bare(x) + ' ' + (html.unescape(tip[1]) if tip else '')
        if u.startswith('http'):
            out[u] = (out.get(u, '') + ' ' + t).strip()
    return list(out.items())


def find(front, title, host, seen=6):
    """누리집 첫 화면과 거기서 이어지는 공지 게시판에서 제목이 가장 비슷한 글을 찾는다. (주소, 얼마나 비슷한지, 글 제목)"""
    try:
        blog = re.match(r'https?://(?:m\.)?blog\.naver\.com/([\w-]+)/?$', front)
        base, page = (front, '') if blog else fetch(front)
        posts = blog_posts(blog[1]) if blog else []
    except Exception:
        return '', 0, ''
    site = '.'.join(urlsplit(base).hostname.split('.')[-3:])
    A = posts or anchors(page, base)
    look = lambda L: max(((u, score(title, t, host), t[:80]) for u, t in L if t and u.rstrip('/') != base.rstrip('/') and same_year(title, t) and not stranger(title + host, t)
                                      and not re.search(FORM + '|' + SHUT + r'|\.(zip|hwpx?|pdf|docx?|jpe?g|png)\b|[\\\\"]', u, re.I)),
                         key=lambda x: x[1], default=('', 0, ''))
    best = look(A)
    if best[1] < .75:
        boards = [u for u, t in A if len(t) < 30 and re.search(BOARD, t) and site in (urlsplit(u).hostname or '')]
        for u in list(dict.fromkeys(boards))[:seen]:
            try:
                b, p = fetch(u)
            except Exception:
                continue
            best = max(best, look(anchors(p, b)), key=lambda x: x[1])
            if best[1] >= .9:
                break
    return best
