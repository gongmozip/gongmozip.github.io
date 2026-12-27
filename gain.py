# 활동비와 사은품을 참여자에게 준다고 공고에 적혀 있는지 읽는다. 대외활동(activity.py)이 쓴다.
# 올린 사람이 고른 혜택 칸만 믿지 않는다. 칸에는 있는데 글에는 우수자만 준다고 적힌 공고, 칸에는 없는데 글에는 준다고 적힌 공고가 있다(12월 28일에 338개를 읽어 보고 정함).
# 활동비: 활동하면 받는 돈(원고료, 제작비, 수당, 급여, 용돈, 강사비까지). 팀에 주는 활동비도 활동비로 본다. 우수자 상금, 결제액 나눠 받기, 자사몰 적립금은 아니다.
# 사은품: 참여자에게 주는 물건, 제품, 굿즈, 상품권. 우수자나 추첨으로만 주는 것, 할인 쿠폰, 강의나 요금제는 아니다
import re

PAY = (r'(?<!봉사)활동\s*(비(?!용)|지원금|수당|급여|금(?![지융])|사례비|실비)|원고료|(?<![가-힣])고료|제작비|강사비|강의료|강사료|출연료|멘토링\s*비|수당|급여|시급|월급|일당|용돈(?!\s*(관리|기입장|보드))'
       r'|(?<![가-힣] )(?<![가-힣])보수(?=\s*(:|\(|는|를|지급|협의))|(건당|편당|회당|회차당|차시당?|시간당|영상당|개당|\d건당?)\s*(약\s*)?[\d,.]+\s*(만|천)?\s*원')
GIVE = r'지급|제공|지원|드[려립]|정산|보장|수여|증정|발송|배송|선물|받[아을는으]|수령|전원|시급제'
MONEY = r'\d\s*(만|천)?\s*원|\d\s*달러|\$\s*\d|USD|파운드|유로'
STRONG = r'사은품|기념품|(웰컴|서포터즈|활동|단원)\s*(키트|킷|kit|기프트|박스|패키지|팩|선물)|기프티콘|기프트(?!카드\s*추첨)|상품권|선물\s*(세트|박스|상자)|단체복|단체티|활동복'
GOODS = (STRONG + r'|굿즈(?!\s*(제작|판매|및\s*리플렛|디자인|\(|를\s*한눈))|(네이버|N|카카오)\s*페이[^.,/|]{0,10}(\d|포인트|상품권|혜택)|(제품|물품|실물)[^.,/|]{0,14}(증정|무상|발송|배송|제공|협찬)'
         r'|(교재|도서|(?<![가-힣])책)[^.,/|]{0,14}(증정|발송|1권\s*제공)|(샘플|쇼핑백|굿즈|입장권|캐리커쳐|\w+팩)\s*증정|\d\s*(박스|세트|개|매|종|팩|병|권|캔)\s*(제공|증정|지급|무상)|상당의?\s*[^.,/|]{0,14}(제공|증정|무상)')
FEW = r'우수|우승|으뜸|베스트|best|top\s*\d|\d\s*등|\d\s*위|추첨|선정된|선정\s*시|선정\s*후|당첨|경품|수상|입상|시상|달성\s*시|추천인|첫\s*구매|스테디'
NOT = r'없|않|무급|미지급|불가|제외|본인\s*부담|자부담|무료|납부|면제|아닌|포함되지'
COST = r'참가비|교육비|회비|참가\s*비용|활동\s*비용|여행\s*대금|수강료|예치금|보증금|구매비|수수료|결제|커미션|패스|할인|유지\s*(및|·)?\s*보수|체험\s*기회|우선\s*체험|프로그램|수업|강의|광고비|인강|랜덤|필요\s*물품|운영\s*물품'

TOLD = r'(혜택|특전)\s*(\W|$|안내|내역|내용|및)|(활동|지원)\s*(내역|지원)(\W|$)'          # 혜택을 적은 자리가 글에 있는지


def parts(lines):
    """줄을 / · + 로 나눈 조각. 제목만 있는 줄(활동비)은 다음 줄과 이어서 본다"""
    out = []
    for i, x in enumerate(lines):
        if len(x) < 16 and re.fullmatch(r'\W*(활동비|원고료|급여|보수|기본\s*보수|활동비\s*(및|·|&)\s*\w+|사은품)[^가-힣]*', x) and i + 1 < len(lines):
            x = x + ' ' + lines[i + 1]
        out += [p for p in re.split(r'\s*[/|+•·▪✔✅]\s+|\s{2,}|(?<=[다요음])\.\s', x) if p.strip()]
    return out


def said(lines):
    """글에 적힌 것. p 활동비, f 사은품. 1 준다, -1 안 준다고 적힘"""
    r, draw = {}, any('추첨' in x for x in lines)
    for x in parts(lines):
        for k, word in (('p', PAY), ('f', GOODS)):
            for m in re.finditer('(?i)' + word, x):
                before, after = x[max(0, m.start() - 24):m.start()], x[m.end():m.end() + 26]
                if k == 'p' and (re.search(r'^\W{0,4}(가|는|은|이)?\s*(별도로?\s*)?(없|지급(되|하)지\s*않|미지급)|^.{0,8}무급', after) or re.search(r'(별도의?|고정)\s*$', before) and re.search('없|않', after)):
                    r.setdefault(k, -1)
                    continue
                if (re.search('(?i)' + FEW, x[:m.start()]) or k == 'f' and draw and not re.search('전원|모두|100%', x) or re.search(r'추첨|\(\s*\d+\s*(명|팀)\s*\)', m[0] + after) or re.search(NOT, after[:16])
                        or re.search(COST, before[-14:] + m[0] + after[:6]) or k == 'p' and re.search('쿠폰|적립금', after)):
                    continue
                if re.search(GIVE + '|' + MONEY + '|소정', before[-10:] + m[0] + after) or re.search(STRONG, m[0], re.I) or len(x) < 26:
                    r[k] = 1
    return r


def settle(box, kind, *saids):
    """칸에 있는 혜택(box)을 글, 포스터, 양식에서 읽은 것과 맞춘다. (사이트에 쓸 혜택, 직접 확인해야 할 것)
    칸에 없으면 두 곳에 적혀 있어야 쓴다. 한 곳에만 있으면 직접 열어 볼 때까지 쓰지 않는다"""
    out, ask = [g for g in box if g not in ('활동비', '사은품')], []
    for name, k in (('사은품', 'f'), ('활동비', 'p')):
        v = [s[k] for s in saids if s and k in s]
        if name in box and (1 in v or k == 'f' and '체험단' in kind) or v.count(1) > 1:           # 체험단은 써 볼 제품을 받는다
            out.insert(0, name)
        elif 1 in v or name in box and -1 not in v:
            ask.append(name)
    return out, ask


FEE = r'(?<!\d차 )(참가|참여|신청|등록|가입|캠프|프로그램|멤버십|수강|교육|접수)\s*(비용|비|료|금액)(?![가-힣]*\s*[^:|]{0,6}(지급|지원|무료|면제))|참가\s*금|(?<![가-힣])연?회비|여행\s*대금'
DEPOSIT = r'(?<!주거지원 )(출석\s*)?보증금|예치금|의지금|디파짓|(?<![a-z])deposit(?![a-z])|발급\s*(수수료|비용|비)(?!\s*(무료|없))|비용이?\s*(따로|별도로?|개별적으로)?\s*발생'
WON = r'\d[\d,.]*\s*(만\s*(\d+\s*천)?|천)?\s*원|[\d,.]+\s*(만\s*)?(엔|달러|유로)|[￦₩$]\s*[\d,]+'
FREE = r'무료|없|무상|면제|일절|받지\s*않|요구하지|제외|상당|(?<!일부 )지원|지급|절감|할인\s*쿠폰|(?<![\d,.])0\s*원|발생하지\s*않'


def fee(lines):
    """참가하는 사람이 내야 하는 돈. 2 참가비나 회비가 금액과 함께 적힘, 1 보증금이나 발급비처럼 직접 읽어 봐야 하는 것"""
    r = 0
    for i, x in enumerate(lines):
        for m in re.finditer('(?i)' + FEE + '|' + DEPOSIT, x):
            after = x[m.end():m.end() + 34] + (' ' + lines[i + 1][:34] if m.end() + 6 > len(x) and i + 1 < len(lines) else '')          # 제목만 있는 줄이면 다음 줄의 금액까지
            won = re.search(WON, after)
            near = x[max(0, m.start() - 12):m.start()] + after[:won.end() + 10 if won else 12]
            if re.search(FREE, near) or re.search('수수료|결제액|판매', x[max(0, m.start() - 8):m.start()]):
                continue
            deposit = re.fullmatch('(?i)' + DEPOSIT, m[0])
            if won or deposit and '발생' in m[0]:
                r = max(r, 1 if deposit else 2)
    return r
