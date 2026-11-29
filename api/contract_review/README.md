# 청약 공급계약서 검토

당첨 후 작성하는 공급계약서 PDF를 텍스트로 읽고 Gemini로 요약, 주의 조항 후보, 공고 API 대조 결과를 생성합니다. --notice-number는 필수입니다. 저장된 청약홈 검색 결과를 사용하며, --live로 공고와 주택형을 다시 조회할 수 있습니다.

```powershell
python -m pip install pypdf
$env:GEMINI_API_KEY = "발급받은 Gemini API 키"
python api/contract_review/review_contract.py "계약서.pdf" --notice-number 2026000560
```

결과는 contract_review_result.json에 저장됩니다. --output으로 다른 경로를 지정할 수 있습니다. --model-number로 비교 주택형을 명시할 수 있습니다. 스캔된 페이지는 수동 확인 대상으로 처리합니다.

- summary: 계약 내용 요약
- risks: 명시적으로 계약자에게 불리한 독소 조항 후보와 확인 질문
- cautions: 일반적인 계약 조건 중 추가 확인이 필요한 사항과 질문
- comparisons: 공고 번호, 단지·주소·사업주체·시공사, 계약기간, 입주 예정 연월, 주택형, 공급면적, 기본 분양대금 대조
- facts: 추출한 계약 정보와 원문 근거

Gemini가 지정한 페이지와 줄 번호에서 실제 PDF 텍스트를 인용합니다. 추출한 사실 값이 해당 원문에 존재하는지도 확인합니다. 대조 결과는 matched, difference, needs_review, unavailable, within_maximum 등으로 표시합니다. API의 주택형별 금액은 최고 공급금액이므로, 그 이내라는 결과로 동·호별 분양가 일치를 확정할 수 없습니다. 계약서 검토 결과는 법률적 유효성이나 안전성을 확정하지 않습니다.

참고: [주택공급 규칙 제59조](https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1030378993), [약관의 규제에 관한 법률](https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1025032405), [청약홈 API](https://www.data.go.kr/data/15098547/openapi.do)

공고 API의 비교 항목을 기준으로 누락된 계약서 정보와 근거 오류를 Gemini에 최대 2회 추가 요청합니다. API 값 자체는 보내지 않으며 계약서 원문에서 확인된 값만 사용합니다. 해결되지 않은 비교 항목과 근거는 수동 확인 대상으로 유지합니다.

## 화면 표시용 결과

- display.verdict / message: pass(통과), fail(문제 발견), incomplete(검사 미완료) 및 안내 문구
- display.toxic_clauses: 독소 조항 후보의 설명, 확인 질문, 원문 위치
- display.notice_mismatches: 공고와 다른 항목의 계약서 값, API 값, 설명
- display.summary / cautions: 간단한 계약서 요약과 일반 주의사항
- display.unverified_items: 확인하지 못한 항목(해당하는 경우)
- display.disclaimer: 검토 범위 안내

문제가 없으면 요약과 주의사항만 표시하고, 문제가 있으면 그 위에 독소 조항과 공고 비교 문제를 표시합니다. 검사하지 못한 항목은 통과로 표시하지 않습니다. 원래 분석 결과도 JSON에 유지합니다.

## 테스트 자료

테스트용 가상 계약서, 공고 데이터, 검사 결과 및 출력 예시는 test 폴더에 있습니다.

- test/sample_contract.pdf: 가상 계약서 한 건
- test/contract_review_result.json: 예시 계약서 검사 결과
- test/display_examples.json: 통과·실패·미완료 화면 표시 예시
- test/notices/: 10개 공고와 30개 가상 계약서
- test/notice_data.json, expected.json: 공고 데이터와 예상 검사 결과
- test/results_v4/, benchmark_result_v4.json: 최종 검사 결과 (이전 검사 기록도 보존)

프로젝트 최상위에서 벤치마크를 실행할 때는 python -m api.contract_review.test.run_benchmark 를 사용합니다.
실제 새 계약서 검사 결과의 기본 저장 위치는 기존과 동일하게 contract_review_result.json입니다.
