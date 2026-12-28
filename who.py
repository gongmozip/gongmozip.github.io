# 공고 글을 읽고 누가 지원할 수 있는지 정한다. 대외활동(activity.py)과 공모전(collect.py)이 같이 쓴다.
# u 대학생, g 대학원생, j 졸업생과 취준생, a 모두(직장인도 됨).
# 글에 적힌 것이 먼저고, 글에 없을 때만 올린 사람이 고른 대상 칸을 본다.
# 대학생만 적혀 있고 대학원생 이야기가 없으면 추측하지 않고 비워 둔다(사이트에 '대학원생은 안 적힘'으로 나온다)
import html, re
from datetime import date, timedelta

HEAD = (r'(지원|모집|참가|참여|신청|응모|선발|채용|활동)\s*(자격|대상|요건|조건)|자격\s*(요건|조건)|^\W*(대상|자격)\b|이런\s*(분|사람)|누가\s*지원'
        r'|(찾습니다|기다립니다|모집합니다)')
NEXT = (r'(모집|선발|활동|접수|지원|신청|교육|참가|운영)\s*(인원|기간|분야|일정|지역|내용|방법|혜택|절차|장소|규모|일시|서류|특전|비용)|^\W*(혜택|일정|문의|일시|장소|기간|특전|유의|활동비|제출|우대|기타)'
        r'|우대\s*사항|제출\s*서류|접수처')
GRAD = r'대학\s*\(\s*원\s*\)|대학원\s*(생|재|휴|석|박|과정|이상|졸|수료|에\s*재)|대\s*\(원\)생|석[·∙,/ ]*박사\s*(과정|재학|생)|석사\s*(과정|재학|생)|박사\s*(과정|재학|수료)|대학[·/, ]+대학원'
NOT = r'(불가|제외|어려|미포함|해당\s*없|안\s*(됨|돼|되|됩)|받지\s*않|없습니다|[Xx✕✖❌](?![a-z]))'
STUDENT = r'대학생|재학생|휴학생|휴학\s*중|재학\s*중|대학교?\s*(재|학부|휴)|전문대학|학부생|재[·∙/,()\s]*휴학|캠퍼스|졸업\s*(예정|유예)|학적|\d\s*학년'
ANY = (r'일반인|직장인|프리랜서|주부|성인|남녀노소|모든\s*사람|일반\s*(기수|부문|참가)|(시민|주민|도민)\s*(누구나|및|,|·|이면|이라면|\)|$)'
       r'|대학생부터(?![^\n]{0,20}(이용객|환자|초년생|취준생|취업\s*준비))|대학생\s*등(?!록)|대학생\s*(및|,|·|과|또는)\s*([^\n]{0,12}청년|시민|주민|도민)')                  # 대학생과 나란히 적혀 있어도 모두
AFTER = r'취준생|취업\s*준비\s*(생|중|자)|졸업\s*\(\s*예정\s*\)|사회\s*초년생|졸업생|졸업자|기졸업|졸업\s*(후|이후|한\s*(분|자))|구직자|미취업'                               # 졸업한 사람까지
LOOSE = r'누구나|누구든|누구라도|모든\s*분|청년(?!\s*(센터|재단|의회|몰|마을|기본|정책))|(시민|주민|도민)(?!들?의|단|기|참|패|회|위)|국민|내국인|한국인|2030|[23]0대|제한\s*(없|無|X)|제한없음|만?\s*\d{2}\s*세'         # 대학생이라는 말이 없을 때만 모두
FREE = (r'(팔로워|구독자|이웃|주제|소재|분량|횟수|인원|전공|학년|학과|학교|지역|출품)[^.\n]{0,14}(제한\s*(없|無|X)[가-힣]*|제한없음|상관\s*없이|무관|불문)(\s*누구나)?|누구나\s*(손?\s*쉽게|간편하게|금방)')      # 나이나 신분이 아니라 다른 것에 제한이 없다는 말
UNDER = r'학부생|학부\s*\d|[1-4]\s*[~∼,·-]\s*[1-4]\s*학년|[1-4]\s*학년\s*(재학|이하)'


def text_of(body):
    t = re.sub(r'(?i)<(br|/p|/div|/li|/h\d|/tr|/td)[^>]*>', '\n', body or '')
    t = html.unescape(re.sub(r'<[^>]+>', '', t)).replace('\xa0', ' ').replace('\u200b', '').replace('\ufeff', '')
    return [re.sub(r'\s+', ' ', x).strip() for x in t.split('\n') if x.strip() and '채용 사이트' not in x]       # 복사한 글 끝에 붙는 사이트 소개는 뺀다


def eligible(lines):
    """자격이 적힌 줄만. 자격 제목 줄부터 다음 제목 줄 앞까지, 길어도 아홉 줄"""
    out, left = [], 0
    for x in lines:
        x = re.sub(r'\(\s*\+?\s*졸업생\s*가능\s*여부\s*\)|(초등|중학|고등)(학교|학생)?\s*(\d\s*[~∼-]\s*)?\d?\s*학년', '', x)      # 양식에 박혀 있는 말, 가르칠 아이들의 학년
        if re.search(HEAD, x) and len(x) < 160:
            left = 9
        elif re.search(NEXT, x) and not re.search(STUDENT + '|' + GRAD, x):
            left = 0
        if left and x:
            out.append(x)
            left -= 1
    return out


def grad_said(lines):
    """대학원생이 된다고 적혀 있으면 1, 안 된다고 적혀 있으면 -1, 말이 없으면 0. (판단, 그 줄)"""
    yes = ''
    for x in lines:
        for m in re.finditer(GRAD, x):
            after = re.split(r'[.※▪■●○*\n]', x[m.end():m.end() + 26])[0]
            shut = re.match(r'[생\s]*(재?학생|휴학생)?\s*[)\]]', after)                    # 괄호가 닫힌 뒤는 다른 이야기
            near = after[:shut.end()] if shut else after
            if re.search(r'진학|입시|합격|교수|졸업식|원장|연구실|장학', near[:6]):
                continue
            if re.search(NOT, near) or re.search(r'(제외|불가)[^가-힣]{0,4}$', x[:m.start()][-8:]):
                return -1, x
            yes = yes or x
    return (1, yes) if yes else (0, '')


def age_of(lines):
    for x in lines:
        if m := re.search(r'(?:만\s*)?(\d{2})\s*세?\s*(?:이상)?\s*(?:[~∼〜–-]|부터)?\s*(?:만\s*)?(\d{2})\s*세(?!대)', x):          # '2030세대'는 나이가 아니다
            if 15 <= int(m[1]) < int(m[2]) <= 49:
                return f"만 {m[1]}~{int(m[2]) - bool(re.match(r'\s*(미만|이전)', x[m.end():]))}세"            # '39세 미만'은 38세까지
        if m := re.search(r'(?:만\s*)?(\d{2})\s*세\s*(이하|미만)', x):
            if 24 <= int(m[1]) <= 45:
                return f'만 {m[1]}세 {m[2]}'
        if m := re.search(r'((?:19|20)\d\d)\s*년?\s*(?:생|출생)?\s*[~∼〜–-]\s*((?:19|20)\d\d)\s*년?\s*(?:생|출생)', x):
            return f'{m[1]}~{m[2]}년생'
        if (m := re.search(r'20\s*[~∼·,-]?\s*30\s*대|2030(?!\s*년)|(?<!\d)20대(?!\s*\d)', x)) and not re.search(r'고객|소비자|타깃|타겟|트렌드|독자|시청자|말합니다|란\?', x):       # '2030세대 고객을 위한'은 나이 제한이 아니다
            return '20대' if '30' not in m[0] else '20~30대'
    for x in lines:                                                         # '만 19세 이상'. 부모님 동의나 계약 이야기에 나오는 나이는 뺀다
        m = re.search(r'(만\s*)?(?<!\d)(1[4-9]|20)\s*세\s*(이상|부터)', x)
        if m and not re.search(r'동의|보호자|대리인|계약|수령|등급|관람|시청|아동|어린이|어르신|미만', x):
            return f"{'만 ' if m[1] else ''}{m[2]}세 이상"
    return ''


def teen(targets, lines):
    """청소년 나이(많아야 25세)만 되는 공고면 (가장 적은 나이, 가장 많은 나이, 그 줄)"""
    found = None
    for x in lines:
        m = re.search(r'(\d{1,2})\s*세?\s*(?:이상)?\s*[~∼〜–-]\s*(?:만\s*)?(\d{2})\s*세', x) or re.search(r'()[~∼〜–-]\s*만?\s*(\d{2})\s*세\s*(?:\([^)]*\))?[^가-힣]{0,14}까지', x)
        if m and int(m[2]) > 25:
            return None                                                     # 더 나이 많은 사람도 되는 공고
        if m and ('청소년' in targets or re.search(r'후기\s*청소년', x)):       # 그 밖에는 가르치거나 도울 아이들의 나이다
            found = found or (int(m[1] or 0), int(m[2]), x)
    return found


def who_of(title, targets, lines):
    """{can, no, age, why}. why 는 판단한 근거 줄이고 사이트에는 싣지 않는다. can 이 비면 대학생도 직장인도 못 내는 것(청소년만, 외국인만)"""
    free, work, only = '대상 제한 없음' in targets, '직장인/일반인' in targets, set(targets) == {'대학생'}
    E = eligible(lines) or ([] if free and '대학생' not in title else [x for x in lines if re.search(STUDENT + '|누구나|' + (ANY + '|' + GRAD if only else LOOSE), x)][:6])
    if E and not any(re.search('|'.join((STUDENT, GRAD, ANY, AFTER, LOOSE, '외국인')), x) for x in E):
        E = [x for x in lines if re.search(r'(성인|일반인|직장인|시민|주민)[^\n]{0,8}대학생|대학생[^\n]{0,8}(성인|일반인|직장인|시민|주민)', x)][:2] or E
    young = teen(targets, E)
    if young or targets == ['청소년']:
        if not young or young[1] < 19:
            return dict(can='', why=young[2][:160] if young else '대상 칸 청소년')
        every = young[1] > 21 and not re.search(STUDENT, young[2])          # 9~24세처럼 나이만 맞으면 되는 것은 대학원생과 직장인도 된다. 대학생이라고 적혀 있으면 대학생만(12월 28일에 정함)
        return dict(can='uga' if every else 'u', age=f'만 {young[0]}~{young[1]}세' if young[0] >= 15 else f'만 {young[1]}세 이하', why=young[2][:160])
    said, where = grad_said(E)
    if not said:
        said, where = grad_said([x for x in lines if '대학원생' in x or '대학(원)' in x])
        E = E + [where] if where else E
    any_, after, student, foreign = '', '', '', ''
    for x in E:
        bare = re.sub(r'(졸업생|졸업자|기졸업자?|일반인|직장인|외국인)[^.\n]{0,12}' + NOT + r'|대학생\s*(응모|지원|참가|신청)?\s*불가|기?졸업(생|자|예정자)?[^.,/\n(]{0,45}(불가|제외|어렵)', '', x)       # '졸업생 지원 불가'는 졸업생이 된다는 말이 아니다
        bare = re.sub(FREE, '', bare)
        s = re.search(STUDENT + '|' + GRAD, bare)
        if re.search(ANY, bare) or not s and re.search(LOOSE, bare) and not re.search(AFTER, bare):
            any_ = any_ or x
        elif re.search(AFTER, bare):
            after = after or x
        elif s:
            student = student or x
        elif re.search(r'국적의\s*외국인|외국인\s*(또는|및)\s*재외동포\s*(총|\d)|외국인\s*(만|한정)', x):
            foreign = foreign or x
    if not any_ and re.search(ANY, title):
        any_ = title
    if any_ and only and '대학생' in title and not re.search(ANY, any_):       # '대학생 서포터즈'에 적힌 '누구나'는 대학생 누구나
        any_ = ''
    if any_ and (student or after or said) and not re.search(ANY + r'|누구나|제한', any_):
        any_ = ''                                                       # 대학생이라고 적은 줄이 따로 있으면 그쪽이 맞다
    under = next((x for x in E if re.search(UNDER, x)), '')
    told = any_ or student or after or said
    if foreign and not told:
        return dict(can='', why=foreign[:160])
    if said < 0:
        out, why = dict(can='uj' if after else 'u', no=1), where
    elif any_ or not told and (free or work and '대학생' in targets) and '대학생' not in title:
        out, why = dict(can='uga'), any_ or '대상 칸 ' + '/'.join(targets)
    elif not told and targets and '대학생' not in targets:
        out, why = dict(can='a' if work else ''), '대상 칸 ' + '/'.join(targets)               # 직장인만, 또는 청소년만
    elif said:
        out, why = dict(can='g' if '대학생' not in title and grad_only(E) else 'ugj' if after else 'ug'), where
    elif after:
        out, why = dict(can='uj'), after
    elif under:
        out, why = dict(can='u', no=1), under
    else:
        out, why = dict(can='u'), student or '대상 칸 ' + '/'.join(targets)
    if age := age_of(E):
        out['age'] = age
    return {**out, 'why': why[:160]}


def grad_only(E):
    """자격 줄에 대학원 이야기만 있고 대학생 이야기는 없다(로스쿨 재학생만 되는 공모전)"""
    for x in E:
        g, m = re.search('대학원', x), re.search(r'재학생|휴학생|재[·∙/, ]*휴학|학년', x)
        if re.search(r'대학생|대학\s*\(\s*원|학부|학사|대학교|대학\s*(및|또는|이상|재|휴|[·∙,/])|졸업\s*(예정|유예)', x) or m and not (g and g.start() < m.start()):
            return False
    return any('대학원' in x for x in E)


def grad_of(title, body):
    """대학생만 적힌 공고에서 대학원생이 되는지. 2 대학원생만 된다, 1 된다, -1 안 된다(학부생만), 0 안 적혀 있다"""
    lines = text_of(body)
    E = eligible(lines) + [title]
    said = grad_said(E)[0] or grad_said([x for x in lines if '대학원생' in x or '대학(원)' in x])[0]
    if said > 0 and '대학생' not in title and grad_only(asked(lines)):
        return 2
    return said or (-1 if any(re.search(UNDER, x) for x in E) else 0)


def asked(lines):
    """'참가 자격'이나 '모집 대상' 제목 바로 밑의 줄만, 제목마다 네 줄까지. '중등부', '일반부'처럼 짧은 줄은 세지 않는다"""
    E, left = [], 0
    for x in lines:
        if m := re.search(r'(참가|지원|응모|참여|신청|공모|모집|출품)\s*(가능\s*)?(자격|대상|요건)(?!자)\s*(및[^:：]{0,14})?[\])】>」]*\s*[:：]?\s*(.*)$', x):
            left = 4
            x = m[5]
        elif m := re.match(r'\W*(대상|자격)\s*[:：]\s*(?=[^\n]*(누구나|대학|학생|국민|일반|청년|제한|시민|도민|거주|성인))(.*)$', x):
            left = max(left, 1)
            x = m[3]
        elif re.search(NEXT, x) or re.search(r'^\W*(공모|출품|응모|시상)\s*(주제|분야|부문|내역|일정|기간|방법|내용|규격)', x) or re.match(r'\W*\d\s*[.)]\s', x) and E:
            left = 0
        if left and x.strip(' -·*:：'):
            E.append(x)
            left -= len(x) > 8
    return E


def students_only(title, lines):
    """자격 줄에 학생만 적혀 있으면 'u'(대학생) 또는 'ug'(대학원생도), 아니면 ''.
    공모전의 대상 칸이 '누구나'인데 글에는 학생만 된다고 적힌 때를 잡는다. 다른 사람 이야기가 글 어디에든 있으면 건드리지 않는다"""
    E = asked(lines)
    whole, own = '\n'.join([title] + lines), '\n'.join(E)
    other = (ANY + r'|일반부|일반\s*디자이너|거주|거소|도민|시민|구민|군민|주민|창업(가|자|기업)|전문가|연구자|연구원|교수|교사|작가|크리에이터|제작사|스타트업|기업\s*(및|또는|,)|단체|가족|회원|초[·,./ ]*중|중[·,./ ]*고|고등학생|중학생|청소년|만\s*\d{1,2}\s*세|\d{2}\s*세\s*(이상|이하)|외국인|졸업(생|자)|취준|취업\s*준비')
    if not re.search(STUDENT + '|' + GRAD, own) or re.search(other, own) or re.search(r'일반인|일반부|직장인|남녀노소|전\s*국민|국민\s*누구나|전문가\s*부문', whole):
        return ''
    if re.search(r'누구나|누구든|제한\s*없', re.sub('(' + STUDENT + '|' + GRAD + r')[^\n]{0,12}(누구나|누구든)|' + FREE, '', own)):
        return ''
    return 'ug' if grad_said(E + [title])[0] > 0 else 'u'


# ── 보통 대학생은 낼 수 없는 공고 ──────────────────────────
FEW = [('발달장애인', r'발달\s*장애|지적\s*장애|자폐성'), ('장애인', r'장애인'), ('환자와 가족', r'(?<!중)환자|투병'),
       ('아이를 키우는 가족', r'학부모|양육자|(자녀|아이)를?\s*(둔|키우|양육)|임신|임산부|육아'), ('예술인', r'예술인|예술\s*단체|예술\s*분야에서\s*활동'),
       ('교사', r'교사|교원|교직원'), ('의료인', r'의료인|의료진|의사(?!소통)|간호사|약사'), ('초등학생', r'초등학생(?!\s*대상)|유치부|초등부'), ('군 장병', r'장병|군인'),
       ('해외 거주자', r'(?<![가-힣])(?!국)[가-힣]{2,6}\s*내에?\s*(거주|체류)(하는|\s*중인)?\s*한국|재외국민|재외동포\s*만')]
PLAIN = (r'누구나|누구든|일반인|일반부|(?<![가-힣])일반\s*(?=[,·/)]|$)|직장인|성인|청년|국민|시민|도민|구민|주민|지역민|남녀노소|제한\s*(없|無)|관심|희망|환영|봉사자|작가\s*지망|신인|회원|고객|만\s*\d\d\s*세\s*이상')
CAMPUS = r'(?<![가-힣])(?!전문대|국내대|해외대|일반대|각대|타대|본대|소재대|지역대|전국대|모든대|참여대)([가-힣]{2,9}대)(?:학교)?\s*(?:\d\s*[~∼-]\s*\d\s*학년\s*)?(?:학부\s*)?(?:재학생|재[·/, ]*휴학생|학생|학부생)'


def only_for(title, lines):
    """자격 줄에 특별한 사람(환자 가족, 예술인)만 적혀 있으면 그 이름, 아니면 ''. 대학생이나 누구나 되는 줄이 하나라도 있으면 건드리지 않는다"""
    E = asked(lines)
    if re.search(r'발달\s*장애인|장애인\s*(미술|문학|예술|사진|가요)', title) and any(re.search(r'지적|자폐|발달|등록\s*장애', x) for x in lines):
        return '발달장애인' if '발달' in title else '장애인'
    if re.search(r'비장애', '\n'.join(E)):
        return ''
    few = []
    for x in E:
        bare = re.sub(r'(모든\s*)?(가족|양육자|학습자|이용자|사람|분)\s*누구나|경험을\s*바탕으로[^\n]*누구나', '', x)
        hit = next((n for n, p in FEW if re.search(p, bare)), '')
        if hit:
            few.append(hit)
        if re.search(PLAIN, bare) or re.search(r'대학생|대학원생|대학\s*\(\s*원\s*\)\s*생' if hit else STUDENT + '|' + GRAD, bare):
            return ''
    return ' · '.join(dict.fromkeys(few))


def campus(lines):
    '''어느 한 대학 학생만 되는 공모전이면 그 대학 이름. 대학생은 맞지만 좁은 것이라 대학생 버튼에 두고 "○○대 학생만"이라고 적는다'''
    names = set()
    for x in asked(lines):
        school = re.findall(CAMPUS, x)
        names |= set(school)
        if not school and re.search(PLAIN + '|' + STUDENT + '|' + GRAD, x):
            return ''
    return names.pop() if len(names) == 1 else ''


LAND = r'서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|충청|전북|전남|전라|경북|경남|경상|제주|수도권|부울경'


NARROW = (r'거주|거소|주민등록|주소지|생활권|(?<![가-힣])(?!대국민|전국민|세계시민|민주시민)[가-힣]{2,7}(시민|도민|구민|군민)(?![가-힣])|(소재|관내)[^,]{0,8}(대학|학교|고등)|(' + LAND + r')[가-힣·∙/, ]{0,10}(대학생|청년)'
          r'|(학과|전공)\s*(재학생|학생|휴학생|전공자|[2-4]\s*학년)|자격증\s*(소지|보유)|전공자만|(여성|남성)만|여학생|남학생|[2-5]\s*년제|[1-4]\s*학년\s*(이상|이하|만|[,)]|$)|[1-4]\s*[·,~∼-]\s*[2-6]\s*학년|\d\s*[·,~∼]\s*\d\s*학기|학기\s*이상'
          r'|(이공|인문|사회|자연|상경|예체능|공학|의학|보건|의료|간호|교육|사범|디자인|미술|음악|체육|건축|IT|SW|ICT)[가-힣·∙/, ]{0,8}(계열|전공)|관련\s*(학과|전공)|전공한|비전공자는'
          r'|(팔로워|구독자|이웃)\s*(수)?\s*[^\n가-힣]{0,4}\d[\d,.]*\s*(천|만|명|K|k|이상)|(채널|계정|SNS|유튜브|블로그|인스타그램?)[^\n]{0,10}(운영\s*(중|자|하)|보유)'
          r'|비자(?![카])|(영어|일본어|중국어|외국어|한국어)[^\n]{0,14}(소통|회화|능통|구사|가능)|토익|(?i:TOEIC|TOEFL|IELTS|JLPT|HSK)'
          r'|(출국|여행|방문|유학|이용|구매|송금)\s*(예정|할\s*분)|(구매|이용|가입|기존)\s*(고객|회원|이력)|이용객'
          r'|미등단|등단\s*(하지|경력|여부|\d)|창업\s*\d|업력|사업자\s*등록|예비\s*창업|재직\s*(중|자)|종사자|경력\s*\d'
          r'|운전\s*면허|면허\s*소지|(학점|평점)\s*(평균)?\s*[^\n가-힣]{0,4}\d|\d\.\d\s*/\s*4\.\d|졸업\s*(후|한\s*지)?\s*\d\s*년|추천을?\s*받은|추천서(?!를?\s*(발급|드리|드려|제공|수여|증정))'
          r'|군필|병역|군\s*복무를|남성은|신자|세례|교인|기독교인|소득|기초생활|차상위|한부모|다문화|북한이탈|보호\s*종료|자립\s*준비|미취업|\d\s*개월\s*이상\s*(취업|구직)'
          r'|(?<!\d)(2[1-9]|[3-5]\d)\s*세\s*(이상|부터)|팀\s*(단위)?으?로만|팀\s*단위\s*(로\s*)?(만|지원|신청|참가|접수|참여)|\d+\s*[~∼-]\s*\d+\s*(인|명)\s*(1\s*)?(팀|단체)|\d+\s*(인|명)\s*이상[^\n]{0,6}(팀|단체)|팀장은|경험자(?!\s*[/·])|경험이\s*(있는|반드시)')


def narrow(lines):
    """대학생이어도 사는 곳, 학년, 전공이 맞아야 하는 활동인지. 어디까지인지는 잘못 읽기 쉬워서, 직접 읽고 fix.json 의 lim 에 적는다(조건이 아니면 빈칸)"""
    free = r'[가-힣·,/\s]{0,12}?(제한\s*(없|無)|무관|상관\s*없)[가-힣]*|(국내|한국|국내·?외)\s*(에\s*)?거주'                # "성별·지역 제한 없음", "전공 무관"은 떼고 본다
    return int(any(re.search(NARROW, re.sub(free, ' ', x)) and '우대' not in x for x in eligible(lines)))


def limit(lines):
    """공모전 자격 줄에 적힌 지역이나 나이. '제주도민', '서울·경기 거주자', '서울시 거주 만 19~39세'. 부문마다 다르거나 분명하지 않으면 빈칸"""
    E = [x for x in asked(lines) if not re.search(r'가산점|가점|우대', x)]
    if re.search(r'제한\s*(없|無)|전\s*국민|국민\s*누구나|전국\s*(누구나|대학)|부문|[가-힣]부\s*[:：)]', '\n'.join(E)):
        return ''
    place = ''
    for x in E:
        if m := re.search(r'(?<![가-힣])(?!대국민|전국민|세계시민|민주시민|일반시민|모든시민|해당)([가-힣]{2,7}(?:시민|도민|구민|군민))', x):
            place = m[1]
        elif m := re.search('((?:' + LAND + r')[가-힣]{0,6}?(?:\s*[·∙/,]\s*(?:' + LAND + r')[가-힣]{0,6}?)*)\s*(?:지역|내|관내|도내)?\s*(?:에\s*)?(거주|소재\s*(?:대학|학교))', x):
            place = re.sub(r'\s*[·∙/,]\s*', '·', m[1]) + (' 거주자' if m[2] == '거주' else ' 소재 대학')
        elif m := re.search('((?:' + LAND + r')(?:\s*[·∙/,]\s*(?:' + LAND + r'))*)\s*(?:지역\s*)?(?:청년|대학생)', x):
            place = re.sub(r'\s*[·∙/,]\s*', '·', m[1])
        if place:
            break
    ages = {a for a in (age_of([x]) for x in E) if a}
    age = ages.pop() if len(ages) == 1 else ''
    return f"{place.replace('거주자', '거주')} {age}" if place and age else place or age


def told(lines):
    """누가 낼 수 있는지가 글에도 적혀 있으면 1. 대상 칸과 맞대 볼 것이 있다는 뜻"""
    who = '|'.join((STUDENT, GRAD, ANY, AFTER, LOOSE, '국민|성인|청소년|어린이|신인|기성|작가|개인|회원|고객|창작자|[가-힣]부$')) + '|' + '|'.join(p for _, p in FEW)
    return int(any(re.search(who, re.sub(FREE, '', x)) for x in asked(lines))
               or any(re.search(r'누구나', re.sub(FREE, '', x)) and re.search(r'참여|참가|응모|지원|신청|가능|1인|환영|도전', x) for x in lines))


def wide(lines):
    """자격 줄에 누구나나 직장인이 된다고 적혀 있으면 1. 대상 칸에 학생만 골라 둔 공고와 맞대 보려는 것이다"""
    return int(any(re.search(ANY, y) or re.search(r'누구나|누구든|제한\s*(없|無)', y) and not re.search(STUDENT + '|' + GRAD, y) for y in (re.sub(FREE, '', x) for x in asked(lines))))


# ── 글에 적힌 모집 마감 ─────────────────────────────────
DAY = re.compile(r"(?:(20\d\d|(?<!\d)['’]?2\d)\s*[.년/-]\s*)?(?<![\d:])(1[0-2]|0?[1-9])\s*[.월/-]\s*(3[01]|[12]\d|0?[1-9])(?!\d)"
                 r"(?!\s*(?:배|점|%|km|[Ll]\b|m[lm]?\b|cm|kg|시간|만|억|천|명|인|회|개|팀|주|차|부|권|편|장|쪽|학년|층|호|번|대\b|:\d))")
OFF = (r'발표|심사|결과|합격|시상|발대|면접|활동|교육|행사|개최|대회|본선|예선|결선|OT|오리엔|사전|얼리|early|설명회|캠프|일시|입금|수료|전시|상영|공연|납부|추첨|당첨|안내|통보|게시|공지|제작|방문|체험|운영|박람회|전시회|콘서트'
       r'|1차(?!\s*(?:모집|접수|신청|서류\s*접수))|이후|출생|현재(?!\s*[~∼〜])|기준')
HELD = r'일시|행사|개최|공연|교육|활동|체험|방문|캠프|대회|강연|특강|워크숍|타임'
RECRUIT = (r'(모집|접수|신청|지원|응모|공모|참여|참가|등록|제출)\s*(기간|기한|마감|일정|일자|접수)|(모집|접수|신청|서류)[^\n]{0,6}(마감|까지)|^\W*(\d\s*차\s*)?(모집|접수|신청)\s*[:：~∼〜\d]|접수\s*[:：]|마감\s*(일|[:：])|[~∼〜][^~∼〜\n]{3,24}(마감|까지)\s*!*$'
           r'|(?i:deadline|closing\s*date|due\s*(date|by)|apply\s*by|submi(t|ssion)s?\s*(by|until|due|period)|application\s*period)')
LAST = r'마감|기한|(?i:deadline|closing|due\b|until)'
OPEN, FIRST = r'상시|수시|연중', r'선착순|충원|정원\s*(이|에|의)?\s*(초과|마감|도달|충족|차|내|\d)|소진|조기\s*(마감|종료)|(?<!\d)(?<!\d\s)시\s*까지|때까지|마감\s*시(?![간각상점작])|완료\s*시|모집\s*시(?!작)'


MONTH = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()
EN = r'(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?'


def plain_dates(x):
    """'12 APR 2027', 'January 7, 2027', '28 February' 를 '2027.4.12', '2.28' 로"""
    put = lambda y, m, d: f"{y + '.' if y else ''}{MONTH.index(m.lower()) + 1}.{int(d)}"
    x = re.sub(r'(?i)\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?' + EN + r',?\s*(20\d\d)?(?![a-z\d])', lambda m: put(m[3], m[2], m[1]), x)
    return re.sub(r'(?i)\b' + EN + r'\s+(\d{1,2})(?:st|nd|rd|th)?(?!\d)(?:,?\s*(20\d\d))?', lambda m: put(m[3], m[1], m[2]), x)


def dates(x, born):
    """한 줄에 적힌 날짜들 [(날짜, 시작 자리, 끝 자리, 앞 날짜와 '~'로 이어짐)]. 해를 안 적었으면 올라온 날에서 가까운 해로 본다.
    'A ~ B'의 B가 A보다 이르거나 요일이 안 맞으면 해를 잘못 적은 것으로 보고 한 해를 옮긴다. 적힌 해와 요일이 서로 맞으면 지난해 공고이므로 그대로 둔다"""
    out, up = [], date.fromisoformat(born)
    for m in DAY.finditer(x):
        tied = bool(out) and bool(re.search(r'[~∼〜–—-]|부터', x[out[-1][2]:m.start()])) and m.start() - out[-1][2] < 22
        prev = date.fromisoformat(out[-1][0]) if out else None
        try:
            d = date(int(re.sub(r'\D', '', m[1])) % 2000 + 2000 if m[1] else prev.year if tied else up.year, int(m[2]), int(m[3]))
            if not m[1] and not tied:
                d = d.replace(year=d.year + ((up - d).days > 150) - ((d - up).days > 250))
            if tied and d < prev:
                d = d.replace(year=d.year + 1)
            if m[1] and (w := re.match(r'\s*[.일]?\s*\(\s*([월화수목금토일])\s*\)', x[m.end():])) and '월화수목금토일'[d.weekday()] != w[1]:
                d = next((e for e in (d.replace(year=d.year + 1), d.replace(year=d.year - 1)) if '월화수목금토일'[e.weekday()] == w[1] and abs((e - up).days) < 200), d)
        except ValueError:
            continue
        out.append((d.isoformat(), m.start(), m.end(), tied))
        if n := re.match(r'\s*[.일]?\s*(?:\([^)]*\))?\s*[~∼〜–-]\s*(3[01]|[12]\d|0?[1-9])(?:\s*일|(?=\.?\s*(?:$|\)|\(|까지|[가-힣]{2})))(?!\s*(?:까지\s*)?(?:[./]\s*\d|월))', x[m.end():]):          # '12월 25일-31일', '2027.01.04-18'
            if int(n[1]) > d.day and int(n[1]) <= (d.replace(day=28) + timedelta(days=4)).replace(day=1).toordinal() - d.replace(day=1).toordinal():
                out.append((d.replace(day=int(n[1])).isoformat(), m.end(), m.end() + n.end(), True))
    return out


def glue(lines):
    """포스터에서는 '12.5(토) ~' 와 '12.31(목)' 이 두 줄로 나뉘어 읽히기도 한다. 한 줄로 붙인다"""
    out = []
    for x in lines:
        if out and max(len(x), len(out[-1])) <= 60 and DAY.search(x) and DAY.search(out[-1]) and (re.search(r'[~∼〜–_-]\s*$', out[-1]) or re.match(r'\s*[~∼〜–-]\s*\d', x)):
            out[-1] = re.sub(r'\s*[~∼〜–_-]\s*$', '', out[-1]) + ' ~ ' + re.sub(r'^\s*[~∼〜–-]\s*', '', x)
        else:
            out.append(x)
    return out


CLOCK = re.compile(r"\s*[.일]?\s*(?:[(\[]\s*(?:[월화수목금토일](?:요일)?|(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*)\.?\s*[)\]]|[월화수목금토일]요일)?\s*[,.·|]?\s*[(]?\s*"
                   r"(?:(?P<w>오전|오후|낮|밤|저녁|새벽|AM|PM)\s*)?(?:(?P<h>\d{1,2})\s*(?::\s*(?P<m>\d\d)(?:\s*:\s*\d\d)?|시(?!간)(?:\s*(?P<n>\d{1,2})\s*분)?)\s*(?P<z>am\b|pm\b)?|(?P<s>정오|자정))", re.I)


def clock(t):
    """날짜 바로 뒤에 적힌 시각을 '18:00' 처럼. 없으면 빈칸. '10:00 ~ 18:00'이면 뒤의 것. 자정과 밤 12시는 24:00, 오전인지 오후인지 모를 '6시'나 '12시'는 앞에 ? 를 붙인다"""
    m = CLOCK.match(t)
    if not m:
        return ''
    if later := re.match(r'\s*[~∼〜–-]\s*(?=(오전|오후|낮|밤|저녁)?\s*\d{1,2}\s*(:\s*\d\d|시))', t[m.end():]):
        return clock(t[m.end() + later.end():])
    if m['s']:
        return '12:00' if m['s'] == '정오' else '24:00'
    h, mi, w = int(m['h']), int(m['m'] or m['n'] or 0), (m['w'] or m['z'] or '').lower()
    if h > 24 or mi > 59:
        return ''
    if w in ('오후', '저녁', 'pm') and h < 12 or w == '밤' and 5 < h < 13:
        h += 12
    elif w in ('오전', '새벽', 'am') and h == 12:
        h = 0
    return '?' * (not w and not m['m'] and (h < 8 or h == 12)) + f'{h:02d}:{mi:02d}'


def period(lines, born, end, title=''):
    """모집 기간을 글에서 읽는다. end 는 공고 칸에 적힌 마감. 제목에 '(~12/31)'처럼 적힌 마감도 본다.
    till 글에 분명하게 적힌 모집 마감. 여럿이면 가장 이른 날(신청 마감이 작품 제출보다 먼저인 공모전), 추가 모집이나 연장이 적혀 있으면 그 날 / said 그런 줄은 없어도 end 가 마감처럼('~', '까지', '마감') 글에 적혀 있으면 1
    last 글에 나오는 가장 늦은 날, held 그날이 행사나 활동을 하는 날이면 1(이미 지났으면 끝난 공고) / roll 's' 상시 모집, 'f' 선착순 / hrs 마감으로 적힌 날들의 시각 [[날짜, '18:00']]"""
    got, said, last, held, roll, hrs = [], 0, '', 0, '', []
    if m := re.search(r'(?:^|[^\d.)일\s])\s*[~∼〜]\s*(\d{1,2}\s*[./월]\s*\d{1,2})', title):
        lines = ['모집 마감: ~ ' + m[1]] + lines
    lines = glue([plain_dates(x) if re.search('(?i)' + EN, x) else x for x in lines])
    for k, x in enumerate(lines):
        head = bool(re.search(RECRUIT, x)) and len(x) <= 140
        y = x if not head or DAY.search(x) or re.search(OPEN + '|' + FIRST, x) else ' '.join(lines[k + 1:k + 2])
        near = re.search(OPEN, y) and 's' or re.search(FIRST, y) and 'f' or ''
        roll = roll if not head or not near or roll == 's' else near
        good = []
        for d, a, b, tied in dates(y, born):
            label = y[max(0, a - 14):a]
            if not re.search('[가-힣]', y[:a]):            # 날짜만 있는 줄은 바로 윗줄이 제목이다
                label = (lines[k - 1][-16:] if k and y is x else x[-16:]) + label
            off = good[-1][3] if tied and good else bool(re.search(OFF, label, re.I))
            good.append((d, a, b, off, tied))
            if y is x and d > last:
                last, held = d, int(bool(re.search(HELD, label)))
        only_start = head and near and len(good) == 1 or re.search(r'[~∼〜]\s*$', y) and len(good) == 1          # '모집 기간: 10월 29일 ~ 모집 시까지'
        if only_start and last == good[0][0]:
            last = ''
        for m in re.finditer(r'(20\d\d)\s*[.년]\s*(1[0-2]|0?[1-9])\s*월?(?![\d월]|\s*[.월]?\s*\d)', x):          # '2027년 2월까지 활동'처럼 달만 적힌 것
            last = max(last, f'{m[1]}-{int(m[2]):02d}-28')
        fine = [g for g in good if not g[3]]
        fits = [(d, b) for d, a, b, off, t in good if not off
                and (t or re.search(r'([~∼〜]|(?i:\b(to|until|by)))\s*$', y[:a]) or re.match(r'[^~∼〜\n]{0,18}(까지|마감|접수분)', y[b:])
                     or re.search(LAST, y[max(0, a - 16):a] + ' ' + (lines[k - 1][-14:] if k and not re.search('[가-힣]', y[:a]) else '')))]
        said = said or int(any(d == end for d, _ in fits))                    # 그냥 적힌 날짜는 행사하는 날일 수 있어서 치지 않는다
        if head and fine and not only_start:
            d, a, b, _, _ = max(fine)                    # '~ 1/17 (1/3까지 지원하면 먼저 검토)'처럼 뒤에 이른 날이 더 적혀 있기도 하다
            if len(fine) > 1 and fine[0][0] <= d or re.search(r'[~∼〜]\s*$', y[:a]) or '까지' in y[b:b + 14] or re.search(LAST, x):
                got.append((d, bool(re.search(r'추가\s*(모집|접수)|연장|재모집|[2-9]\s*차\s*(모집|접수|신청)', x))))
                fits.append((d, b))
        below = lines[k + 1] if y is x and k + 1 < len(lines) and re.match(CLOCK.pattern[CLOCK.pattern.index('(?:(?P<w>'):] + r'\s*(까지|마감)', lines[k + 1], re.I) else ''
        # '12.31.(목) 18:00 마감'처럼 날짜로 시작하는 줄은 윗줄이 '발표공모'여도 마감이다
        fits += [(d, b) for d, a, b, off, t in good if off and not re.search('[가-힣]', y[:a]) and re.match(CLOCK.pattern + r'\s*(까지|마감)', y[b:], re.I)]
        for d, b in fits:
            h = clock(y[b:] if re.search(r'\d|정오|자정', y[b:]) else y[b:] + ' ' + below)
            if h and [d, h] not in hrs:
                hrs.append([d, h])
    got = [g for g in got if g[0] >= born]
    more = [d for d, late in got if late]
    return dict(till=max(more) if more else min(got)[0] if got else '', said=said, last=last if last >= born else '', held=held, roll=roll, hrs=hrs)


# ── 글에 적힌 접수 시작일 ────────────────────────────────
CALL = r'모집|접수|신청|지원(?!금|사업|단|자)|응모|공모|투고|출품|서류|등록|(?:참여|참가)\s*(?=기간|신청|접수|방법)|(?i:apply|application|submission|entry|registration)'

FROM = (r'\s*[.일]?\s*(\([^)]*\))?\s*((오전|오후)?\s*\d{1,2}\s*(:\s*\d\d|시)(\s*\d\d\s*분)?|자정|정오)?\s*(에\s*)?'
        r'([~∼〜]|부터|((접수|공모|모집|응모)\s*)?(시작|오픈|개시))')


def marks_in(t):
    """글 속에서 모집이나 접수를 뜻하는 말은 yes, 활동이나 발표처럼 다른 날을 뜻하는 말은 no 로 차례대로"""
    return [m.lastgroup for m in re.finditer(f'(?P<yes>{CALL})|(?P<no>{OFF})', t, re.I) if m[0] != '1차']


def spans(lines, born):
    """글에 적힌 모집·접수 기간들 [[시작, 끝]]. 활동이나 행사를 하는 기간은 뺀다. '12월 14일부터'처럼 끝이 없으면 끝은 빈칸.
    올린 사람이 고른 접수 시작일은 글을 올린 날일 때가 많아서, 화면에는 여기서 읽은 것과 맞는 것만 보인다"""
    out, notice = [], []                     # notice 는 '공고 기간'. 접수 기간이 따로 적혀 있으면 버린다(공고는 11월 20일부터인데 접수는 1월 1일부터인 곳이 있었다)
    lines = glue([plain_dates(x) if re.search('(?i)' + EN, x) else x for x in lines])
    for k, x in enumerate(lines):
        D, nth = dates(x, born), -1
        for n, (d, a, b, tied) in enumerate(D):
            to = D[n + 1][0] if n + 1 < len(D) and D[n + 1][3] else ''
            if tied or not to and not re.match(FROM, x[b:]):
                continue
            nth += 1
            word = (marks_in(x[max(0, a - 18):a]) or [None])[-1]
            if word is None and k and len(re.sub('[^가-힣A-Za-z]', '', x[:a])) <= 16:            # 날짜로 시작하는 줄은 윗줄이 제목이다. '모집기간 활동기간'처럼 제목이 나란하면 차례대로 짝을 짓는다
                head = marks_in(lines[k - 1][-24:])
                word = head[nth] if len(head) > 1 and nth < len(head) and sum(t[3] for t in D) > 1 else head[-1] if head else 'yes'
            box = notice if re.search(r'공고\s*(기간|일)[^가-힣]*$', x[max(0, a - 18):a]) else out
            if word == 'yes' and [d, to] not in box:
                box.append([d, to])
    return (out or notice)[:12]


def began(first, end, S):
    """화면에 보일 접수 시작일. first 는 올린 사람이 고른 날, S 는 글, 포스터, 양식에서 읽은 기간들.
    고른 날이 어디에든 시작일로 적혀 있으면 그날, 아니면 우리 마감과 끝이 같은 기간의 가장 이른 시작일, 둘 다 없으면 안 보인다"""
    if first and first <= end and any(s == first for s, _ in S):
        return first
    return min((s for s, e in S if e == end and s <= end), default='')
