# 공고 글, 포스터, 양식에 적힌 활동 기간을 읽는다. 올린 사람이 고른 칸은 글과 한 달씩 다른 때가 많아서(2026-12-28에 155개 중 42개) 그대로 믿지 않는다.
import re
from datetime import date, timedelta

LABEL = (r'활동\s*(기간|일정|일시|시기|일자)',
         r'(봉사|근무|멘토링|위촉|인턴십?|실습|계약|서포터즈|참여|업무|제작|파견|전시|여행|캠프|수행)\s*(활동\s*)?(기간|일정|일시|시기|날짜)|임\s*기',
         r'활동\s*시작(?=\s*[:：])|(?<![가-힣])활동(?=\s*[:：])',
         r'(프로그램|교육|운영|행사|대회|탐방|연수|수업|챌린지|사업|강의|봉사활동)\s*(기간|일정|일시|시기|일자)')
ALONE = r'^[\s\W\d]*(일\s*시|일\s*정|기\s*간)(?=\s*[:：|∣ㅣ])|^[\s\W]*(일\s*정|일\s*시)\s*(?=20\d\d)'          # '일시: 2027.1.3'처럼 무슨 날인지 안 적힌 것
BAN = r'(모집|접수|신청|지원|서류|면접|발표|선발|홍보|제출|합격|심사|등록|납부|투표|사전|수습|방학|보유|이용|제공|응모)\s*$'
YEAR, MON = r"(?:(20\d\d)|(?<!\d)'?(2[678]))\s*[년.\-/]\s*", r'(1[0-2]|0?[1-9])'
FIRST = '(?:' + YEAR + MON + r'(?!\d)|(?<![\d.])' + MON + r'\s*(?:월|[./]\s*\d{1,2}(?!\d|\s*/\s*\d))(?!\s*개월|\s*\d*\s*회))'
LAST = '(?:' + YEAR + MON + r'(?!\d)|(?<!\d)' + MON + r'\s*(?:월|[./]\s*\d{1,2}(?!\d)|\.(?!\s*\d))(?!\s*개월))'
CUT = r'모집|접수|신청|지원|서류|면접|발표|선발(?!\s*후)|발대식(?!부터)|오리엔테이션|OT|합격(?!\s*후)|사전\s*모임|설명회'
TO = r'[~∼〜]'
HOUR = r'(?:오전|오후|낮|밤|저녁|아침)?\s*\d{1,2}\s*(?::\s*\d\d|시(?![가-힣]))(?:\s*\d\d\s*분|\s*반)?'
HOURS = HOUR + r'(?:\s*[-–~∼〜]\s*' + HOUR + ')?'                    # 오후 1시~5시, 14:00~17:00. 날짜 사이의 ~ 와 헷갈리지 않게 지운다


def parts(m):
    return (int(m[1]) if m[1] else 2000 + int(m[2]) if m[2] else 0), int(m[3] or m[4])


def add(y, m, n):
    n += m - 1
    return f'{y + n // 12}-{n % 12 + 1:02d}'


def one(t, word, born, end):
    """활동 기간이라는 말 뒤에 이어지는 글(t)에서 (시작 달, 끝 달). 모르는 쪽은 빈칸, 날짜가 없으면 None"""
    by, bm = int(born[:4]), int(born[5:7])
    year = lambda m: by + (m < bm)                              # 해가 안 적힌 달은 공고가 올라온 뒤 처음 오는 그 달로 본다
    far = lambda y, m: (y - int(end[:4])) * 12 + m - int(end[5:7]) > 6
    whole = re.search(r'(20\d\d)\s*년?\s*(연중|연간|상시\s*활동)', t[:22])
    if whole:
        return f'{whole[1]}-01', f'{whole[1]}-12'
    r = re.search(r'(?<![\d.])' + MON + r'\s*[~∼-]\s*' + MON + r'\s*월', t)                          # 1~3월, 05-08월
    a = re.search(FIRST, t)
    if r and r.start() <= 26 and (not a or r.start() <= a.start() + 6):
        y = re.search(r'(20\d\d)\s*[년.]\s*$', t[:r.start()])
        known, y, m, n = bool(y), int(y[1]) if y else year(int(r[1])), int(r[1]), int(r[2])
        s, last = add(y, m, 0), add(y + (n < m), n, 0)
        return (s, last) if known or not far(y, m) and last >= end[:7] else None
    if not a or a.start() > 26:
        return None
    y, m = parts(a)
    known, y = bool(y), y or year(m)
    if not known and far(y, m):
        return None
    s, rest, before = add(y, m, 0), t[a.end():], t[:a.start()]
    if re.search(r'위촉일|(선발|합격|위촉|계약|승인)\s*(된|후|시|일)|즉시|' + TO + r'\s*$', before) or re.match(r'[^~∼〜]{0,12}까지', rest):
        return '', s                                          # 위촉일~2027.12.31., 4월 28일까지
    b = re.search(r'(?:~|–|—|-|∼|〜|부터|에서|→)\s*[^0-9]{0,8}' + LAST, rest)
    if b:
        z, n = parts(b)
        z = z or y + (n < m)
        return (s, add(z, n, 0)) if 0 <= (z - y) * 12 + n - m <= 30 and (known or add(z, n, 0) >= end[:7]) else None
    if re.match(r'\s*[월./-]?\s*\d{1,2}\s*일?\.?\s*(\([^)]\))?\s*[-–~∼〜]\s*\d{1,2}\s*(일|\()', rest):          # 2월 15일~18일
        return s, s
    k = re.search(r'(\d{1,2})\s*개월', rest[:44])
    if k and re.search(r'부터|[~,(/]', rest[:12]):
        late = re.match(r'\s*[월./-]?\s*(3[01]|[12]\d|0?[2-9])(?!\d)', rest)          # 1월 20일부터 6개월은 7월까지다
        return s, add(y, m, int(k[1]) - (not late))
    if re.search(r'부터\s*(약\s*)?1년|1년\s*(간|동안)', rest[:30]):
        return s, add(y, m, 11)
    if re.search(TO + '|부터', rest[:16]):
        return s, ''
    alone = re.search(r'일\s*시|일\s*자|날짜', word) or re.search(r'일\s*정', word) and re.match(r'\s*[월./-]\s*\d', rest)          # 하루짜리 행사
    return s, s if alone else ''


def day_of(t, s):
    """t 의 첫 날짜를 하루까지. 달만 적혀 있으면 그 달 1일"""
    m = re.search(r'(?:' + YEAR + r')?(?<!\d)0?' + str(int(s[5:])) + r'\s*[월./-]\s*(3[01]|[12]\d|0?[1-9])(?!\d)', t)
    return s + '-' + (m[3].zfill(2) if m else '01')


def stay(lines, born, end):
    """글에 적힌 활동 기간 (시작 달, 끝 달). 못 찾으면 None"""
    after = min(end, str(date.fromisoformat(born) + timedelta(3)))
    for label in LABEL + (ALONE,):
        for i, x in enumerate(lines):
            for m in re.finditer(label, x):
                if re.search(BAN, x[max(0, m.start() - 8):m.start()]) or label == ALONE and i and re.search(r'모집|접수|신청|면접|발표|발대식|교육|설명회', lines[i - 1]):
                    continue
                t = x[m.end():m.end() + 80]
                if not re.search(r'\d', t) and len(t) < 12 and i + 1 < len(lines):
                    t += ' ' + lines[i + 1][:80]
                t = re.split(CUT, re.sub(HOURS, ' ', t))
                got = one(t[0], m[0] if len(t) < 2 else '', born, end)
                if got and (label != ALONE or got[0] and day_of(t[0], got[0]) > after):          # 무슨 날인지 안 적힌 것은 공고가 올라오고 며칠 뒤에 시작할 때만(모집 기간이 아니다)
                    return got
    return None


def settle(field, *reads):
    """올린 사람이 고른 칸(field)과 글, 포스터, 양식에서 읽은 것(reads)으로 화면에 낼 활동 기간을 정한다. 어디에도 안 적혀 있거나 서로 다르면 None"""
    R, field = [tuple(r) for r in reads if r], tuple(field) if field else None
    whole = [r for r in R if all(r)]
    if whole:
        top = max(whole, key=lambda r: (whole.count(r), r == field, -whole.index(r)))
        return list(top) if whole.count(top) > 1 or len(set(whole)) == 1 or top == field else None
    for r in R:
        if r[0] and (reads[0] and r == tuple(reads[0]) or not field or field[0] == r[0]):          # 글에 적힌 시작은 칸보다 믿고, 그림에서 읽은 것은 칸과 같을 때만
            return [r[0], '']
        if not r[0] and field and field[0] <= r[1]:
            return [field[0], r[1]]
    return None
