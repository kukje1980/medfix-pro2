#!/usr/bin/env python3
"""AI 라운드테이블: 구독 중인 AI CLI(Claude Code, Codex, Gemini)에게 같은 질문을 던지고,
서로의 답변을 반박·보완하게 한 뒤 하나의 보고서로 종합한다.

API 키 없이 각 CLI의 구독 로그인을 그대로 사용한다. 외부 패키지 불필요(Python 3.9+).

사용 예:
    python3 roundtable.py "국내 안과 의료기기 시장 규모와 성장 요인"
    python3 roundtable.py -f question.txt --rounds 2 --judge gemini
    python3 roundtable.py --mock "테스트 질문"      # CLI 없이 흐름만 확인
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import html
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# ---------------------------------------------------------------------------
# 참가자 설정. 명령이 바뀌면 여기만 고치면 된다.
# {prompt} 자리에 프롬프트가, {outfile} 자리에 결과 파일 경로가 들어간다.
# ---------------------------------------------------------------------------
AGENTS = {
    "claude": {
        "label": "Claude",
        "bin": "claude",
        # 웹 검색 도구만 허용(파일 수정·명령 실행은 하지 않음)
        "cmd": ["claude", "-p", "{prompt}", "--allowedTools", "WebSearch", "WebFetch"],
    },
    "codex": {
        "label": "ChatGPT (Codex)",
        "bin": "codex",
        # 읽기 전용 샌드박스, 마지막 답변만 파일로 받음
        "cmd": ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only",
                "--output-last-message", "{outfile}", "{prompt}"],
        "read_outfile": True,
    },
    "gemini": {
        "label": "Gemini",
        "bin": "gemini",
        "cmd": ["gemini", "-p", "{prompt}"],
    },
}

SYSTEM_BRIEF = (
    "당신은 안과(ophthalmology) 의료기기·의약품 시장 전문 애널리스트입니다. "
    "한국어로 답하세요. 수치에는 반드시 연도와 출처(기관/보고서/기사)를 함께 적고, "
    "출처를 확인할 수 없는 추정치는 '추정'이라고 명시하세요. 웹 검색을 쓸 수 있으면 사용하세요."
)

ROUND1_TMPL = """{brief}

[질문]
{question}

구조화된 답변(핵심 요약 → 상세 분석 → 주요 수치와 출처 → 불확실한 점)으로 작성하세요."""

DEBATE_TMPL = """{brief}

[질문]
{question}

[당신의 직전 답변]
{own}

[다른 AI들의 답변]
{others}

다른 AI들의 답변을 비판적으로 검토하세요.
1. 동의하는 점
2. 동의하지 않는 점과 그 근거(특히 수치·출처가 서로 다른 부분)
3. 다른 AI가 놓친 중요한 내용
4. 위를 반영해 수정·보완한 당신의 최종 답변
"""

SYNTH_TMPL = """{brief}

[질문]
{question}

아래는 여러 AI가 토론한 최종 답변들입니다.

{answers}

이 내용을 종합해 의사결정자가 읽을 최종 보고서를 작성하세요.
## 핵심 결론 (3~5줄)
## AI 간 합의된 내용
## 의견이 갈린 내용 (표: 항목 | AI별 주장 | 판단)
## 주요 수치 (표: 지표 | 값 | 출처 | 신뢰도 상/중/하)
## 추가 확인이 필요한 사항
## 실행 시사점
"""


def run_agent(name: str, prompt: str, timeout: int, mock: bool) -> str:
    """에이전트 하나를 호출하고 답변 텍스트를 돌려준다. 실패하면 [오류] 문자열."""
    if mock:
        first = prompt.strip().splitlines()[-1][:60]
        return f"(모의 답변: {AGENTS[name]['label']})\n- 프롬프트 마지막 줄: {first}\n- 시장 규모 예시 수치 X억 원 (추정)"
    spec = AGENTS[name]
    workdir = tempfile.mkdtemp(prefix=f"rt-{name}-")  # 빈 폴더에서 실행해 파일 접근을 막음
    outfile = os.path.join(workdir, "answer.md")
    cmd = [a.replace("{prompt}", prompt).replace("{outfile}", outfile) for a in spec["cmd"]]
    try:
        proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL)
        text = ""
        if spec.get("read_outfile") and os.path.exists(outfile):
            text = Path(outfile).read_text(encoding="utf-8")
        if not text.strip():
            text = proc.stdout
        if proc.returncode != 0 and not text.strip():
            return f"[오류] {spec['label']} 종료코드 {proc.returncode}\n{proc.stderr.strip()[-1500:]}"
        return text.strip() or f"[오류] {spec['label']} 빈 응답\n{proc.stderr.strip()[-1500:]}"
    except subprocess.TimeoutExpired:
        return f"[오류] {spec['label']} {timeout}초 시간 초과"
    except FileNotFoundError:
        return f"[오류] '{spec['bin']}' 명령을 찾을 수 없음"
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def ask_all(prompts: dict[str, str], timeout: int, mock: bool) -> dict[str, str]:
    """여러 에이전트에 동시에 묻는다."""
    with cf.ThreadPoolExecutor(max_workers=len(prompts)) as ex:
        futs = {ex.submit(run_agent, n, p, timeout, mock): n for n, p in prompts.items()}
        out = {}
        for fut in cf.as_completed(futs):
            n = futs[fut]
            out[n] = fut.result()
            status = "실패" if out[n].startswith("[오류]") else f"{len(out[n])}자"
            print(f"   - {AGENTS[n]['label']}: {status}", flush=True)
        return out


def ok(answers: dict[str, str]) -> dict[str, str]:
    return {n: a for n, a in answers.items() if not a.startswith("[오류]")}


def format_others(answers: dict[str, str], exclude: str) -> str:
    return "\n\n".join(f"### {AGENTS[n]['label']}\n{a}" for n, a in answers.items() if n != exclude)


def write_html(path: Path, question: str, rounds: list[tuple[str, dict[str, str]]], final: str) -> None:
    parts = [f"<h1>AI 라운드테이블</h1><p class=q><b>질문</b> {html.escape(question)}</p>",
             "<h2>최종 종합 보고서</h2>", f"<pre class=final>{html.escape(final)}</pre>"]
    for title, answers in rounds:
        parts.append(f"<h2>{html.escape(title)}</h2><div class=grid>")
        for n, a in answers.items():
            parts.append(f"<details><summary>{AGENTS[n]['label']}</summary><pre>{html.escape(a)}</pre></details>")
        parts.append("</div>")
    css = ("body{font-family:-apple-system,'Apple SD Gothic Neo',sans-serif;max-width:1100px;margin:2em auto;"
           "padding:0 1em;line-height:1.6;color:#222}pre{white-space:pre-wrap;font-family:inherit;margin:0}"
           ".final{background:#f4f8ff;border:1px solid #c9dcff;padding:1em;border-radius:8px}"
           "details{border:1px solid #ddd;border-radius:8px;padding:.5em 1em;margin:.5em 0}"
           "summary{cursor:pointer;font-weight:600}.q{background:#fafafa;padding:.7em;border-radius:6px}")
    path.write_text(f"<!DOCTYPE html><html lang=ko><meta charset=utf-8><title>AI 라운드테이블</title>"
                    f"<style>{css}</style><body>{''.join(parts)}</body></html>", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="구독 AI CLI 라운드테이블")
    ap.add_argument("question", nargs="?", help="질문 (또는 -f 로 파일 지정)")
    ap.add_argument("-f", "--file", help="질문이 담긴 텍스트 파일")
    ap.add_argument("--agents", default="claude,codex,gemini", help="참가 AI (쉼표 구분)")
    ap.add_argument("--rounds", type=int, default=1, help="상호 토론 라운드 수 (기본 1)")
    ap.add_argument("--judge", default="claude", help="최종 종합을 맡을 AI")
    ap.add_argument("--timeout", type=int, default=600, help="AI 한 번 호출당 제한 시간(초)")
    ap.add_argument("--out", default="results", help="결과 저장 폴더")
    ap.add_argument("--mock", action="store_true", help="CLI 호출 없이 흐름만 테스트")
    args = ap.parse_args()

    question = Path(args.file).read_text(encoding="utf-8").strip() if args.file else args.question
    if not question:
        ap.error("질문을 입력하세요")

    names = [n.strip() for n in args.agents.split(",") if n.strip()]
    unknown = [n for n in names if n not in AGENTS]
    if unknown:
        ap.error(f"알 수 없는 AI: {unknown} (가능: {list(AGENTS)})")
    if not args.mock:
        missing = [n for n in names if not shutil.which(AGENTS[n]["bin"])]
        for n in missing:
            print(f"! {AGENTS[n]['label']} CLI('{AGENTS[n]['bin']}')가 설치되지 않아 제외합니다.")
        names = [n for n in names if n not in missing]
    if not names:
        print("사용 가능한 AI CLI가 없습니다. README의 설치 방법을 참고하세요.")
        return 1

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    outdir = Path(args.out) / stamp
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "question.txt").write_text(question, encoding="utf-8")
    rounds: list[tuple[str, dict[str, str]]] = []

    def save(title: str, fname: str, answers: dict[str, str]) -> None:
        rounds.append((title, answers))
        body = "\n\n".join(f"## {AGENTS[n]['label']}\n\n{a}" for n, a in answers.items())
        (outdir / fname).write_text(f"# {title}\n\n{body}\n", encoding="utf-8")

    print(f"▶ 1라운드: 독립 답변 ({', '.join(AGENTS[n]['label'] for n in names)})")
    prompt1 = ROUND1_TMPL.format(brief=SYSTEM_BRIEF, question=question)
    current = ask_all({n: prompt1 for n in names}, args.timeout, args.mock)
    save("1라운드 - 독립 답변", "round1.md", current)

    for r in range(args.rounds):
        alive = ok(current)
        if len(alive) < 2:
            print("! 답변한 AI가 2개 미만이라 토론을 건너뜁니다.")
            break
        print(f"▶ 토론 {r + 1}라운드")
        prompts = {n: DEBATE_TMPL.format(brief=SYSTEM_BRIEF, question=question, own=alive[n],
                                         others=format_others(alive, n)) for n in alive}
        new = ask_all(prompts, args.timeout, args.mock)
        current = {n: (new[n] if not new[n].startswith("[오류]") else alive[n]) for n in alive}
        save(f"토론 {r + 1}라운드", f"round{r + 2}.md", new)

    alive = ok(current)
    judge = args.judge if args.judge in alive else next(iter(alive), None)
    if judge is None:
        print("! 모든 AI가 실패했습니다. 각 CLI에 로그인되어 있는지 확인하세요.")
        return 1
    print(f"▶ 최종 종합 ({AGENTS[judge]['label']})")
    answers_txt = "\n\n".join(f"### {AGENTS[n]['label']}\n{a}" for n, a in alive.items())
    final = run_agent(judge, SYNTH_TMPL.format(brief=SYSTEM_BRIEF, question=question,
                                               answers=answers_txt), args.timeout, args.mock)
    (outdir / "final_report.md").write_text(f"# 최종 종합 보고서\n\n> 질문: {question}\n> 종합: "
                                            f"{AGENTS[judge]['label']}\n\n{final}\n", encoding="utf-8")
    write_html(outdir / "report.html", question, rounds, final)
    print(f"\n완료: {outdir.resolve()}\n  - final_report.md (최종 보고서)\n  - report.html (브라우저로 전체 보기)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
