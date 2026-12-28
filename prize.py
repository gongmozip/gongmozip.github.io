# 공모전 상금과 참가비를 글, 포스터, 접수 양식에서 읽어 상금 칸과 맞대 본다. collect.py 가 쓴다.
# 올린 사람이 고른 상금 칸은 그대로 믿지 않는다. 12월 28일에 화면의 금액 172개를 맞대 보니 총상금이 다른 것, 글 어디에도 없는 금액, 1등 상금만 적힌 것이 섞여 있었다
import re

NUM = r'(\d[\d,]*(?:\.\d+)?)'
AWAY = r'(?!\s*(?:미국|홍콩|대만|캐나다|호주)?\s*(?:달러|엔(?![가-힣])|유로|위안|파운드|USD|EUR|JPY|HKD|마일|포인트|명|자|km|개|회|부|평|건))'        # 원이 아닌 돈, 돈이 아닌 수
MONEY = re.compile(rf'(?<![\d.,$€¥])(?:(?:{NUM}\s*억)?\s*(?:{NUM}\s*천)?\s*(?:{NUM}\s*백)?\s*(?:{NUM})?\s*만\s*원?{AWAY}|{NUM}\s*억\s*원?{AWAY}|(\d{{1,3}}(?:,\d{{3}}){{1,3}})\s*원|(\d{{5,9}})\s*원)')
ALL = r'총\s*상금|상금\s*총|총\s*시상|시상\s*규모|상금\s*규모'                                   # 전체 상금이라고 분명히 적힌 말
SUM = r'총\s*규모|총액|총\s*(약\s*)?$|총\s*\d+\s*(명|편|팀|점|작품)[\s,/·(]*(상금\s*)?(총\s*)?$'
COUNT = r'(\d+)\s*(?:명|팀|편|점|작품|인(?!증|턴)|건|곳|개|곡)'
PAID = r'참가비|참가\s*비용|응모[비료]|출품[비료]|심사[비료]|전형료|회비|등록비|교육비|계좌|입금|정가|판매가'           # 받는 돈이 아니라 내는 돈
GIFT = r'(?:온누리|문화|도서\s*문화|백화점|모바일)?\s*상품권|이용권|크레딧|기프티콘|기프트\s*카드|포인트|마일리지'
BEST = (r'(그랑프리|(?<!참가)(?<!참여)(?<!지원)(?<!응모)(?<!모집)(?<!신청)(?<!선정)(?<!참가 )(?<!참여 )(?<!지원 )(?<!응모 )(?<!모집 )(?<!신청 )(?<!선정 )대상|1등|1위|최우수상|당선작|금상)[^가-힣\d]{0,4}(\(?\s*(각\s*)?\d+\s*(명|팀|편|점|인|건|작품|개)\s*(/\s*팀)?\s*\)?)?[^가-힣\d]{0,6}'
        r'((상장|상패)\s*(및|과|와|,|\+)\s*)?((상금|현금|시상금|고료|' + GIFT + r')\s*)?$')
RANK = ('그랑프리', '대상', '1등', '1위', '최우수상', '당선작', '금상')
COST = r'(참가|출품|응모|접수|심사|전형|등록|참여)\s*(비용|비|료)(?!율|고|교|중)|(?i:entry|submission|registration)\s*(?i:fee)'
FREE = r'무료|없|무상|면제|일절|지\s*않(습|는|아|고)|제외|지급|지원|(?<!\d)0\s*원'
PRICE = r'(?<!\d)[1-9][\d,.]*\s*(만|천|원|엔|달러|유로)|(USD|\$|€|￥|¥)\s*[1-9]'


def amounts(x):
    """줄에 적힌 원 금액들 [(만 원, 시작, 끝)]"""
    out = []
    for m in MONEY.finditer(x):
        g = [float(v.replace(',', '')) if v else 0 for v in m.groups()]
        v = g[4] * 10000 if g[4] else (g[5] or g[6]) / 10000 if g[5] or g[6] else g[0] * 10000 + g[1] * 1000 + g[2] * 100 + g[3]
        if v:
            out.append((round(v, 2), m.start(), m.end()))
    return out


def gift_of(x, a, b, end):
    """이 금액이 현금이 아니라 상품권이나 이용권이면 그 이름. '300만 원 + 숙박권'처럼 덧붙여 주는 것은 현금으로 본다"""
    m = re.match(rf'\s*(상당)?\s*(의|어치의?)?\s*[,(]?\s*({GIFT})', x[b:min(end, b + 26)]) or re.search(rf'({GIFT})\s*(총|각)?\s*$', x[:a][-18:])
    return re.sub(r'\s', '', next(g for g in reversed(m.groups()) if g and re.fullmatch(GIFT, g))) if m else ''


def money(lines):
    """글에 적힌 상금. t 전체 상금이라고 적힌 금액, u '총 330만 원 상당'처럼 총이 붙은 금액, s 상마다 인원과 금액을 곱해 더한 값, m 그 가운데 한 사람(팀)이 받는 가장 큰 금액,
    b 가장 큰 상의 이름과 금액, g 상금을 모두 상품권이나 이용권으로 주면 그 이름, c 참가비가 있음"""
    t, u, s, best, gifts, cash, most = [], [], 0, {}, [], 0, 0
    for k, x in enumerate(lines):
        if re.search(PAID, x):
            continue
        A, last = amounts(x), 0
        for q, (v, a, b) in enumerate(A):
            seg, end = x[last:a], A[q + 1][1] if q + 1 < len(A) else len(x)
            alone = not x[:a].strip(' -·:※■●○▶*') and k
            gift = gift_of(x, a, b, end)
            gifts += [gift] if gift else []
            if re.search(ALL, seg[-14:], re.I) or alone and re.search('(' + ALL + r')\s*$', lines[k - 1].strip(' :'), re.I):
                t.append(v)
            elif re.search(SUM, seg[-16:]):
                u.append(v)
            else:
                pre, post = re.findall(COUNT, seg), re.findall(COUNT, x[b:min(end, b + 14)])
                c = int(pre[-1]) if pre else int(post[0]) if post else 1
                if c <= 300 and v >= 1:
                    s += c * v
                    most = max(most, v)
                    cash += not gift
                if m := re.search(BEST, seg):
                    best.setdefault(m[1], set()).add((v, bool(gift) or '상당' in x[b:b + 5]))
            last = b
    top = next((w for w in RANK if w in best), None)
    one = [top, *best[top].copy().pop()] if top and len(best[top]) == 1 else None
    return {k: v for k, v in dict(t=sorted(set(t))[-3:], u=sorted(set(u))[-3:], s=round(s, 1), m=most, b=one, g=max(set(gifts), key=gifts.count) if gifts and not cash else '', c=cost(lines)).items() if v}


def cost(lines):
    """참가비나 출품료가 있다고 적혀 있으면 1. 무료라고 적힌 것, 주최 측이 대신 내 주는 것은 0"""
    for k, x in enumerate(lines):
        for m in re.finditer(COST, x):
            after = x[m.end():m.end() + 70] + (' ' + lines[k + 1][:34] if m.end() + 6 > len(x) and k + 1 < len(lines) else '')          # 제목만 있는 줄이면 다음 줄까지
            free, paid = re.search(FREE, x[max(0, m.start() - 12):m.start()] + after), re.search(PRICE, after[:40])
            if paid and not re.search(FREE, after[:paid.start()]) and not re.search(r'^\s*(지급|지원)', after[paid.end():]) or not free:
                return 1
    return 0


def won(v):
    """만 원 단위 숫자를 화면에 쓸 글자로"""
    if v >= 10000:
        rest = v % 10000
        return f'{v // 10000:.0f}억' + (f' {rest:,.0f}만' if rest else '') + ' 원'
    return f'{v:,.0f}만 원' if v == int(v) else f'{v * 10000:,.0f}원'


def shown(man, reads):
    """화면에 쓸 상금과, 칸의 금액이 확인됐는지. man 상금 칸(만 원), reads 글, 포스터, 양식에서 읽은 것(없으면 None).
    전체 상금이 글에 적혀 있으면 그 금액, 상마다 더한 값이 칸과 같으면 칸의 금액, 아니면 글에 적힌 가장 큰 상 하나. 셋 다 아니면 빈칸"""
    a, rest = reads[0] or {}, [r for r in reads[1:] if r]
    R = [a, *rest]
    word = next((r['g'] + ' ' for r in R if r.get('g')), '')
    own, others = a.get('t') or [], {max(r['t']) for r in rest if r.get('t')}
    if own:
        good = man in (max(own), sum(own))
        if not good and len(own) == 1 and (not others or own[0] in others):
            return f'{word}총 {won(own[0])}', False
    elif others:
        good = others == {man} or any(sum(r.get('t') or []) == man for r in rest)
    else:
        good = any(man == r.get('s') or man in (r.get('u') or []) or man == sum(r.get('u') or []) for r in R)
    if man and good:                     # 여러 상을 더한 것이면 '총 300만 원', 한 사람이 받는 것이면 '300만 원'
        most = [m for r in R if (m := r.get('m') or (r.get('b') or [0, 0])[1])]                         # 가장 큰 상 하나의 금액
        many = own or others or any(man in (r.get('u') or []) or man == sum(r.get('u') or []) for r in R) or most and man not in most
        return f"{word}{'총 ' if many else ''}{won(man)}", True
    if a.get('b'):
        w, v, gift = a['b']
        return f'{w} {won(v)} 상당' if gift else f'{w} 상금 {won(v)}', False
    return '', not man
