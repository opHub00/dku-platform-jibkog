"""Run live Gemini contract reviews and compare their structured results with fixture labels."""
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from api.contract_review import review_contract as checker

ROOT=Path(__file__).resolve().parent
RESULTS=ROOT/"results_v4"


def save(path, value):
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(path)


def evaluate(case,result):
    expected=set(case["expected_differences"])
    expected_risks=case["expected_risks"]
    if not result.get("comparisons"):
        return {"case":case["case"],"mode":case["mode"],"status":"analysis_incomplete",
                "issue":result.get("issue"),"rejected_evidence_count":result.get("rejected_evidence_count")}
    by_field={x["field"]:x for x in result["comparisons"]}
    target_fields=("supply_area","move_in","price")
    actual=set(f for f in target_fields if by_field[f]["status"] in {"difference","needs_review"})
    unavailable=[f for f in target_fields if by_field[f]["status"]=="unavailable"]
    found=result.get("risks",[])
    # Match seeded clauses by literal overlap, leaving categorization to Gemini.
    def related(expected_risk, actual_risk):
        a=checker.compact(expected_risk["quote"])
        b=checker.compact(actual_risk["quote"])
        if b in a and len(b)>=12 or a in b:
            return True
        return False
    matched_risk=[x["category"] for x in expected_risks if any(related(x,y) for y in found)]
    missed_risk=[x["category"] for x in expected_risks if x["category"] not in matched_risk]
    extra_risk=[x["category"] for x in found if not any(related(y,x) for y in expected_risks)]
    cautions=result.get("cautions",[])
    downgraded=[x["category"] for x in expected_risks if not any(related(x,y) for y in found) and any(related(x,y) for y in cautions)]
    # Report unrelated fields as well, including formatting differences.
    other_differences=[x["field"] for x in result["comparisons"] if x["field"] not in target_fields
                       and x["status"] in {"difference","needs_review"}]
    passed=(actual==expected and not unavailable and not missed_risk and not extra_risk and not other_differences)
    status=("analysis_incomplete" if result.get("status")!="review_completed" else "matched_expectation" if passed else "check_required")
    return {"case":case["case"],"mode":case["mode"],"status":status,
            "rejected_evidence_count":result.get("rejected_evidence_count"),
            "model":result.get("model"),"expected_differences":sorted(expected),"detected_differences":sorted(actual),
            "missed_differences":sorted(expected-actual),"extra_differences":sorted(actual-expected),
            "unavailable_fields":unavailable,"other_differences":other_differences,
            "expected_risk_count":len(expected_risks),"matched_risks":matched_risk,"missed_risks":missed_risk,
            "other_risk_categories":extra_risk,"downgraded_risks":downgraded,"caution_count":len(cautions),"summary_count":len(result.get("summary",[]))}


def summarize(manifest, outcomes):
    ordered=[outcomes[case["case"]] for case in manifest if case["case"] in outcomes]
    counts=Counter(row["status"] for row in ordered)
    by_mode={mode:dict(Counter(row["status"] for row in ordered if row["mode"]==mode))
             for mode in ("facts","toxic","toxic_fake")}
    normal=[row for row in ordered if row["mode"]=="facts"]
    metrics={
        "api_responses":sum(bool(row.get("model")) for row in ordered),
        "expected_risk_clauses":sum(len(case["expected_risks"]) for case in manifest),
        "detected_risk_clauses":sum(len(row.get("matched_risks",[])) for row in ordered),
        "expected_fact_differences":sum(len(case["expected_differences"]) for case in manifest),
        "detected_fact_differences":sum(len(set(row.get("expected_differences",[])) & set(row.get("detected_differences",[]))) for row in ordered),
        "extra_fact_differences":sum(len(row.get("extra_differences",[])) + len(row.get("other_differences",[])) for row in ordered),
        "normal_contracts_with_risk_candidates":sum(bool(row.get("other_risk_categories")) for row in normal),
        "normal_extra_risk_candidates":sum(len(row.get("other_risk_categories",[])) for row in normal),
        "general_cautions":sum(row.get("caution_count",0) for row in ordered),
        "normal_contracts_with_cautions":sum(bool(row.get("caution_count")) for row in normal),
        "seeded_risks_downgraded_to_cautions":sum(len(row.get("downgraded_risks",[])) for row in ordered),
        "documents_with_rejected_evidence":sum((row.get("rejected_evidence_count") or 0)>0 for row in ordered),
        "rejected_evidence_items":sum(row.get("rejected_evidence_count") or 0 for row in ordered),
    }
    return {"total":len(manifest),"completed":len(ordered),"counts":dict(counts),
            "by_mode":by_mode,"metrics":metrics,"cases":ordered}


def main():
    key=os.environ.get("GEMINI_API_KEY","").strip()
    if not key:
        raise SystemExit("Set GEMINI_API_KEY")
    manifest=json.loads((ROOT/"expected.json").read_text(encoding="utf-8"))
    notices={str(n["notice_number"]):n for n in json.loads((ROOT/"notice_data.json").read_text(encoding="utf-8"))["notices"]}
    RESULTS.mkdir(exist_ok=True)
    outcomes={}
    pending=[]
    for case in manifest:
        path=RESULTS/(case["case"]+".json")
        if path.exists():
            outcomes[case["case"]]=evaluate(case,json.loads(path.read_text(encoding="utf-8")))
        else:
            pending.append(case)

    def analyze(case):
        pages,problem=checker.extract_pdf_text(ROOT/case["pdf"])
        if problem:
            result={"status":"manual_review","issue":problem}
        else:
            result=checker.review(pages,notices[str(case["notice_number"])],key,checker.GEMINI_MODELS[0],case["model_number"])
        save(RESULTS/(case["case"]+".json"),result)
        return evaluate(case,result)

    def update():
        save(ROOT/"benchmark_result_v4.json",summarize(manifest,outcomes))
    update()
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(analyze,case):case for case in pending}
        for job in as_completed(jobs):
            case=jobs[job]
            try:
                row=job.result()
            except Exception as error:
                row={"case":case["case"],"mode":case["mode"],"status":"analysis_incomplete","issue":type(error).__name__}
            outcomes[case["case"]]=row
            update()
            print(f"{len(outcomes)}/{len(manifest)} {case['case']} {row['status']}",flush=True)
    print("Final:",dict(Counter(row["status"] for row in outcomes.values())),flush=True)


if __name__=="__main__":
    main()
