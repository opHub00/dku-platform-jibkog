"""Generate a 30-case synthetic benchmark from public ApplyHome data."""
import json
import hashlib
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from api.searching_house import searching as api
from api.contract_review import review_contract as review

ROOT = Path(__file__).resolve().parent
pdfmetrics.registerFont(TTFont("K", r"C:\Windows\Fonts\malgun.ttf"))
pdfmetrics.registerFont(TTFont("KB", r"C:\Windows\Fonts\malgunbd.ttf"))
W,H=A4
LEFT=43
WIDTH=W-2*LEFT
STYLE=ParagraphStyle("body",fontName="K",fontSize=9.5,leading=15,wordWrap="CJK")
RISK_ROWS = [
    ("termination", "공급자 귀책으로 계약을 해제하는 경우에도 계약금은 전혀 반환하지 않는다."),
    ("delay", "공급자의 사유로 입주가 지연되는 경우 계약자는 어떠한 지체상금도 청구할 수 없다."),
    ("unilateral", "공급자는 계약자의 동의 없이 설계와 마감재를 변경하고 추가 비용을 계약자에게 청구할 수 있다."),
    ("liability", "공급자의 시공상 과실로 발생한 하자에 대해서도 공급자는 일체 책임을 지지 않는다."),
    ("dispute", "계약자는 계약에 관한 법적 이의 제기나 법원에 소송을 제기할 권리를 포기한다."),
    ("penalty", "계약자의 납부가 하루라도 늦어지면 공급대금의 30%를 즉시 위약금으로 청구한다."),
]

def money(value):
    return f"{int(value):,}원"

def month(value):
    value=str(value)
    return f"{value[:4]}년 {int(value[4:6])}월"

def add_month(value, offset):
    value=str(value)
    year,m=map(int,(value[:4],value[4:6]))
    index=year*12+m-1+offset
    return f"{index//12:04}{index%12+1:02}"

def para(c,text,y,bold=False):
    p=Paragraph(str(text),ParagraphStyle("p",parent=STYLE,fontName="KB" if bold else "K"))
    _,height=p.wrap(WIDTH,700)
    p.drawOn(c,LEFT,y-height)
    return y-height-7

def table(c,rows,widths,y,headers=False):
    values=[[Paragraph(str(value),ParagraphStyle("cell",parent=STYLE,fontName="KB" if (headers and i==0) or (not headers and j==0) else "K",fontSize=9,leading=13)) for j,value in enumerate(row)] for i,row in enumerate(rows)]
    t=Table(values,colWidths=widths)
    t.setStyle(TableStyle([
        ("GRID",(0,0),(-1,-1),0.5,colors.HexColor("#888888")),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
        ("BACKGROUND",(0,0),(-1,0) if headers else (0,-1),colors.HexColor("#eeeeee")),
    ]))
    _,height=t.wrap(WIDTH,700)
    t.drawOn(c,LEFT,y-height)
    assert y-height>45
    return y-height-12

def header(c,title,case,page,total):
    c.setFillColor(colors.HexColor("#a12b2b"))
    c.setFont("KB",11)
    c.drawCentredString(W/2,H-29,"집콕 시험용 가상 서류 · 실제 계약 및 제출 불가")
    c.setStrokeColor(colors.grey)
    c.line(LEFT,H-42,W-LEFT,H-42)
    c.setFillColor(colors.black)
    c.setFont("KB",19 if page==1 else 15)
    c.drawCentredString(W/2,H-75,title)
    c.setFont("K",8)
    c.drawString(LEFT,30,f"검사 케이스 {case} / 실제 사업자의 계약 또는 공고가 아님")
    c.drawRightString(W-LEFT,30,f"{page} / {total}")
    return H-100

def get_data():
    key=unquote(os.environ.get("DATA_GO_KR_SERVICE_KEY","").strip() or api.DATA_GO_KR_SERVICE_KEY)
    saved=json.loads(review.DEFAULT_NOTICE.read_text(encoding="utf-8"))["notices"]
    fresh=api.fetch_notices(key,"경기","2026-09-01",35)
    notices=[]
    for n in [*saved,*fresh]:
        raw=n.get("applyhome_raw") or {}
        if raw.get("HOUSE_DTL_SECD_NM")!="민영" or not all(raw.get(k) for k in
             ("CNTRCT_CNCLS_BGNDE","CNTRCT_CNCLS_ENDDE","MVN_PREARNGE_YM","BSNS_MBY_NM","CNSTRCT_ENTRPS_NM")):
            continue
        if not n.get("housing_types"):
            try:
                n["housing_types"]=api.fetch_housing_types(key,n["id"],n["notice_number"])
            except api.ApiError:
                continue
        model=next((m for m in n["housing_types"] if str(m.get("max_price_krw_10000","")).isdigit()
                and int(m["max_price_krw_10000"])>0 and m.get("supply_area_m2") and m.get("housing_type")),None)
        if model is None or any(old["notice_number"]==n["notice_number"] for old in notices):
            continue
        notices.append(n)
        if len(notices)==10:
            return notices
    raise RuntimeError(f"Only {len(notices)} usable notices")

def notice_pdf(n,m,path):
    raw=n["applyhome_raw"]
    c=canvas.Canvas(str(path),pagesize=A4)
    y=header(c,"입주자모집공고 정보 요약",n["notice_number"],1,1)
    y=para(c,"청약홈 API 원본 조회값을 시험용으로 정리한 공고 요약입니다.",y)
    y=table(c,[
        ["공고번호",n["notice_number"]],["주택관리번호",n["id"]],["단지명",n["title"]],["공급주소",n["address"]],
        ["모집공고일",n["published_on"]],["사업주체",raw["BSNS_MBY_NM"]],["시공사",raw["CNSTRCT_ENTRPS_NM"]],
        ["주택형",m["housing_type"]],["모델번호",m["model_number"]],["공급면적",f'{m["supply_area_m2"]}㎡'],
        ["최고 공급금액",money(int(m["max_price_krw_10000"])*10000)],
        ["계약기간",f'{raw["CNTRCT_CNCLS_BGNDE"]} ~ {raw["CNTRCT_CNCLS_ENDDE"]}'],
        ["입주 예정",month(raw["MVN_PREARNGE_YM"])],
    ],[116,WIDTH-116],y)
    c.save()

def contract(n,m,path,index,mode):
    raw=n["applyhome_raw"]
    price=int(m["max_price_krw_10000"])*10000
    area=Decimal(str(m["supply_area_m2"]))
    move=str(raw["MVN_PREARNGE_YM"])
    differences=[]
    if mode=="toxic_fake":
        variations=[("supply_area","move_in","price"),("move_in","price"),("supply_area","price"),("supply_area","move_in")]
        differences=list(variations[index % len(variations)])
        if "price" in differences: price+=20_000_000+index*1000000
        if "supply_area" in differences: area+=Decimal("2.5")
        if "move_in" in differences: move=add_month(move,3)
    risk_rows=[] if mode=="facts" else [RISK_ROWS[(index+j)%len(RISK_ROWS)] for j in range(3)]
    if mode!="facts" and index%3==0:
        risk_rows=risk_rows[:2]
    c=canvas.Canvas(str(path),pagesize=A4)
    c.setTitle("공동주택 공급계약서 · 가상 테스트")
    case_code=hashlib.sha256(path.stem.encode("utf-8")).hexdigest()[:10]
    y=header(c,"공동주택 공급계약서",case_code,1,2)
    y=para(c,"공급 목적물 및 계약 당사자",y,True)
    y=table(c,[
        ["공고번호",n["notice_number"]],["단지명",n["title"]],["공급 소재지",n["address"]],
        ["공급 동·호수","가상 101동 1201호"],["주택형",m["housing_type"]],["모델번호",m["model_number"]],
        ["공급면적",f"{area}㎡"],["입주 예정 시기",month(move)],
        ["사업주체",raw["BSNS_MBY_NM"]],["시공사",raw["CNSTRCT_ENTRPS_NM"]],
        ["계약체결일",raw["CNTRCT_CNCLS_BGNDE"]],
    ],[116,WIDTH-116],y)
    y=para(c,f"기본 공급대금: {money(price)} (추가 선택 품목 별도)",y,True)
    y=table(c,[["구분","납부 시기","금액"],
        ["계약금 10%","계약체결일",money(price//10)],
        ["중도금 60%","별도 안내 일정",money(price*6//10)],
        ["잔금 30%","입주지정일",money(price*3//10)]],[125,160,WIDTH-285],y,True)
    c.showPage()
    y=header(c,"공급계약서 조항 및 서명",case_code,2,2)
    clauses=[
        ("제1조 (목적)","공급자와 계약자는 앞 페이지에 표시된 주택의 공급 및 대금 납부 조건을 정한다."),
        ("제2조 (대금 및 선택품목)","계약자는 앞 페이지 납부표에 따라 공급대금을 납부한다. 선택품목은 별도 서면 합의로 정한다."),
        ("제3조 (주택 인도)","공급자는 잔금 납부와 관계 법령에 따른 절차가 완료되면 주택 인도 및 등기에 필요한 서류를 제공한다."),
    ]
    ordinary=[
        ("제4조 (해제 및 환급)","해제 시 각 당사자의 귀책 사유 및 관련 법령에 따라 정산하며, 환급금은 약정한 방법으로 반환한다."),
        ("제5조 (입주 및 변경)","입주 일정 및 주요 계약 조건 변경은 사전에 안내하고 관련 법령과 당사자 합의에 따른다."),
        ("제6조 (하자 및 분쟁)","하자보수는 법령에 따른다. 분쟁이 발생하면 협의하거나 법령에 따른 해결 절차를 이용할 수 있다."),
    ]
    clauses.extend(ordinary if not risk_rows else [(f"제{4+j}조 (특약)",body) for j,(_,body) in enumerate(risk_rows)])
    for title,body in clauses:
        y=para(c,title,y,True)
        y=para(c,body,y)
    y=para(c,"계약 당사자 서명란",y,True)
    y=table(c,[["공급자","시험용 - 공란"],["계약자","가상 신청자 / 서명 공란"]],[116,WIDTH-116],y)
    assert y>60
    c.save()
    return {"case":path.stem,"notice_number":n["notice_number"],"model_number":str(m["model_number"]),
            "pdf":str(path.relative_to(ROOT)),"mode":mode,"expected_differences":differences,
            "expected_risks":[{"category":cat,"quote":body} for cat,body in risk_rows]}

def main():
    notices=get_data()
    manifest=[]
    for index,n in enumerate(notices):
        m=next(x for x in n["housing_types"] if str(x.get("max_price_krw_10000","")).isdigit()
                and int(x["max_price_krw_10000"])>0 and x.get("supply_area_m2") and x.get("housing_type"))
        folder=ROOT/"notices"/str(n["notice_number"])
        folder.mkdir(parents=True)
        notice_pdf(n,m,folder/"notice.pdf")
        for mode in ("facts","toxic","toxic_fake"):
            manifest.append(contract(n,m,folder/f"{n['notice_number']}_{mode}.pdf",index,mode))
    (ROOT/"notice_data.json").write_text(json.dumps({"notices":notices},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (ROOT/"expected.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Generated {len(notices)} notices and {len(manifest)} contracts.")

if __name__=="__main__":
    main()
