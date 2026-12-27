# 공고 글을 읽고 누가 지원할 수 있는지 정한다. 대외활동(activity.py)과 공모전(collect.py)이 같이 쓴다.
# u 대학생, g 대학원생, j 졸업생과 취준생, a 모두(직장인도 됨).
# 글에 적힌 것이 먼저고, 글에 없을 때만 올린 사람이 고른 대상 칸을 본다.
# 대학생만 적혀 있고 대학원생 이야기가 없으면 추측하지 않고 비워 둔다(사이트에 '대학원생은 안 적힘'으로 나온다)
import html, re

HEAD = (r'(지원|모집|참가|참여|신청|응모|선발|채용|활동)\s*(자격|대상|요건|조건)|자격\s*(요건|조건)|^\W*(대상|자격)\b|이런\s*(분|사람)|누가\s*지원'
        r'|(찾습니다|기다립니다|모집합니다)')
NEXT = (r'(모집|선발|활동|접수|지원|신청|교육|참가|운영)\s*(인원|기간|분야|일정|지역|내용|방법|혜택|절차|장소|규모|일시|서류|특전|비용)|^\W*(혜택|일정|문의|일시|장소|기간|특전|유의|활동비|제출|우대|기타)'
        r'|우대\s*사항|제출\s*서류|접수처')
GRAD = r'대학\s*\(\s*원\s*\)|대학원\s*(생|재|휴|석|박|과정|이상|졸|수료|에\s*재)|대\s*\(원\)생|석[·∙,/ ]*박사\s*(과정|재학|생)|석사\s*(과정|재학|생)|박사\s*(과정|재학|수료)|대학[·/, ]+대학원'
NOT = r'(불가|제외|어려|미포함|해당\s*없|안\s*(됨|돼|되|됩)|받지\s*않|없습니다|[Xx✕✖❌](?![a-z]))'
STUDENT = r'대학생|재학생|휴학생|휴학\s*중|재학\s*중|대학교?\s*(재|학부|휴)|전문대학|학부생|재[·∙/,()\s]*휴학|캠퍼스|졸업\s*(예정|유예)|학적|\d\s*학년'
ANY = (r'일반인|직장인|프리랜서|주부|성인|남녀노소|이용객|모든\s*사람|일반\s*(기수|부문|참가)|(시민|주민|도민)\s*(누구나|및|,|·|이면|이라면|\)|$)'
       r'|대학생부터|대학생\s*등(?!록)|대학생\s*(및|,|·|과|또는)\s*([^\n]{0,12}청년|시민|주민|도민)')                  # 대학생과 나란히 적혀 있어도 모두
AFTER = r'취준생|취업\s*준비\s*(생|중|자)|졸업\s*\(\s*예정\s*\)|사회\s*초년생|졸업생|졸업자|기졸업|졸업\s*(후|이후|한\s*(분|자))|구직자|미취업'                               # 졸업한 사람까지
LOOSE = r'누구나|누구든|누구라도|모든\s*분|청년(?!\s*(센터|재단|의회|몰|마을|기본|정책))|(시민|주민|도민)(?!들?의|단|기|참|패|회|위)|국민|내국인|한국인|2030|[23]0대|제한\s*(없|無|X)|제한없음|만?\s*\d{2}\s*세'         # 대학생이라는 말이 없을 때만 모두
FREE = (r'(팔로워|구독자|이웃|주제|소재|분량|횟수|인원|전공|학년|학과|학교|지역|출품)[^.\n]{0,14}(제한\s*(없|無|X)[가-힣]*|제한없음|상관\s*없이|무관|불문)(\s*누구나)?')      # 나이나 신분이 아니라 다른 것에 제한이 없다는 말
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
        if m := re.search(r'(?:만\s*)?(\d{2})\s*세?\s*(?:이상)?\s*(?:[~∼〜–-]|부터)?\s*(?:만\s*)?(\d{2})\s*세', x):
            if 15 <= int(m[1]) < int(m[2]) <= 49:
                return f'만 {m[1]}~{m[2]}세'
        if m := re.search(r'(?:만\s*)?(\d{2})\s*세\s*(이하|미만)', x):
            if 24 <= int(m[1]) <= 45:
                return f'만 {m[1]}세 {m[2]}'
        if m := re.search(r'((?:19|20)\d\d)\s*년?\s*(?:생|출생)?\s*[~∼〜–-]\s*((?:19|20)\d\d)\s*년?\s*(?:생|출생)', x):
            return f'{m[1]}~{m[2]}년생'
        if m := re.search(r'20\s*[~∼·,-]?\s*30\s*대|2030(?!\s*년)|(?<!\d)20대', x):
            return '20대' if '30' not in m[0] else '20~30대'
    return ''


def teen(targets, lines):
    """청소년 나이(많아야 25세)만 되는 공고면 (가장 적은 나이, 가장 많은 나이, 그 줄)"""
    found = None
    for x in lines:
        m = re.search(r'(\d{1,2})\s*세?\s*(?:이상)?\s*[~∼〜–-]\s*(?:만\s*)?(\d{2})\s*세', x) or re.search(r'()[~∼〜–-]\s*만?\s*(\d{2})\s*세[^가-힣]{0,14}까지', x)
        if m and int(m[2]) > 25:
            return None                                                     # 더 나이 많은 사람도 되는 공고
        if m and ('청소년' in targets or re.search(r'후기\s*청소년', x)):       # 그 밖에는 가르치거나 도울 아이들의 나이다
            found = found or (int(m[1] or 0), int(m[2]), x)
    return found


def who_of(title, targets, lines):
    """{can, no, age, why}. why 는 판단한 근거 줄이고 사이트에는 싣지 않는다. can 이 비면 대학생도 직장인도 못 내는 것(청소년만, 외국인만)"""
    free, work, only = '대상 제한 없음' in targets, '직장인/일반인' in targets, set(targets) == {'대학생'}
    E = eligible(lines) or ([] if free and '대학생' not in title else [x for x in lines if re.search(STUDENT + '|누구나|' + (ANY + '|' + GRAD if only else LOOSE), x)][:6])
    young = teen(targets, E)
    if young or targets == ['청소년']:                                      # 만 24세까지면 대학생도 된다
        if not young or young[1] < 19:
            return dict(can='', why=young[2][:160] if young else '대상 칸 청소년')
        return dict(can='u', age=f'만 {young[0]}~{young[1]}세' if young[0] >= 15 else f'만 {young[1]}세 이하', why=young[2][:160])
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
        out, why = dict(can='ugj' if after else 'ug'), where
    elif after:
        out, why = dict(can='uj'), after
    elif under:
        out, why = dict(can='u', no=1), under
    else:
        out, why = dict(can='u'), student or '대상 칸 ' + '/'.join(targets)
    if age := age_of(E):
        out['age'] = age
    return {**out, 'why': why[:160]}


def grad_of(title, body):
    """대학생만 적힌 공고에서 대학원생이 되는지. 1 된다, -1 안 된다(학부생만), 0 안 적혀 있다"""
    lines = text_of(body)
    E = eligible(lines) + [title]
    said = grad_said(E)[0] or grad_said([x for x in lines if '대학원생' in x or '대학(원)' in x])[0]
    return said or (-1 if any(re.search(UNDER, x) for x in E) else 0)


def students_only(title, lines):
    """자격 줄에 학생만 적혀 있으면 'u'(대학생) 또는 'ug'(대학원생도), 아니면 ''.
    공모전의 대상 칸이 '누구나'인데 글에는 학생만 된다고 적힌 때를 잡는다. 다른 사람 이야기가 글 어디에든 있으면 건드리지 않는다"""
    E, left = [], 0
    for x in lines:
        if m := re.search(r'(참가|지원|응모|참여|신청|공모|모집|출품)\s*(가능\s*)?(자격|대상|요건)(?!자)\s*(및[^:：]{0,14})?[\])】>」]*\s*[:：]?\s*(.*)$', x):
            left = 4
            x = m[5]
        elif re.search(NEXT, x) or re.match(r'\W*\d\s*[.)]\s', x) and E:
            left = 0
        if left and x.strip(' -·*:：'):
            E.append(x)
            left -= 1
    whole, own = '\n'.join([title] + lines), '\n'.join(E)
    other = (ANY + r'|일반부|일반\s*디자이너|거주|거소|창업(가|자|기업)|전문가|연구자|연구원|교수|교사|작가|크리에이터|제작사|스타트업|기업\s*(및|또는|,)|단체|가족|회원|초[·,./ ]*중|중[·,./ ]*고|고등학생|중학생|청소년|만\s*\d{1,2}\s*세|\d{2}\s*세\s*(이상|이하)|외국인|졸업(생|자)|취준|취업\s*준비')
    if not re.search(STUDENT + '|' + GRAD, own) or re.search(other, own) or re.search(r'일반인|일반부|직장인|남녀노소|전\s*국민|국민\s*누구나|전문가\s*부문', whole):
        return ''
    if re.search(r'누구나|누구든|제한\s*없', re.sub('(' + STUDENT + '|' + GRAD + r')[^\n]{0,12}(누구나|누구든)|' + FREE, '', own)):
        return ''
    return 'ug' if grad_said(E + [title])[0] > 0 else 'u'
