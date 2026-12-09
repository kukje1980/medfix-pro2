# AI 라운드테이블

구독 중인 AI(Claude, ChatGPT, Gemini)에게 같은 질문을 던지고, 서로의 답변을 반박·보완하게 한 뒤 하나의 보고서로 종합합니다. API 키 없이 각 공식 CLI의 **구독 로그인**을 사용합니다.

## 진행 순서

1. **1라운드**: 모든 AI가 같은 질문에 동시에 독립적으로 답변
2. **토론 라운드**: 각 AI가 다른 AI들의 답을 읽고 동의/반박/누락을 지적한 뒤 자기 답을 수정 (`--rounds`로 횟수 지정)
3. **최종 종합**: 한 AI(`--judge`)가 합의점, 의견 차이, 수치와 출처 신뢰도를 표로 정리

## Mac 설치 (처음 한 번)

Node.js가 없으면 먼저 설치합니다.

```bash
brew install node
```

쓰는 구독에 해당하는 CLI만 설치하면 됩니다. 설치되지 않은 AI는 자동으로 빠집니다.

```bash
npm install -g @anthropic-ai/claude-code @openai/codex @google/gemini-cli
```

각 CLI를 한 번씩 실행해 구독 계정으로 로그인합니다.

```bash
claude
```

```bash
codex
```

```bash
gemini
```

- `claude`: Claude Pro/Max 계정으로 로그인
- `codex`: "Sign in with ChatGPT" 선택 (Plus/Pro)
- `gemini`: "Login with Google" 선택

## 실행

```bash
cd tools/ai-roundtable
```

```bash
python3 roundtable.py "국내 안과 의료기기 시장 규모와 2030년까지 성장 요인, 주요 경쟁사"
```

긴 질문은 파일에 적어서 넘길 수 있습니다.

```bash
python3 roundtable.py -f question.txt --rounds 2 --judge gemini
```

결과는 `results/날짜-시간/` 폴더에 저장됩니다.

- `final_report.md`: 최종 종합 보고서
- `report.html`: 브라우저에서 전체 토론 과정까지 보기
- `round1.md`, `round2.md`, …: 라운드별 원문

## 옵션

| 옵션 | 설명 | 기본값 |
|---|---|---|
| `--agents` | 참가 AI (`claude,codex,gemini`) | 셋 다 |
| `--rounds` | 토론 라운드 수 | 1 |
| `--judge` | 최종 종합을 맡을 AI | claude |
| `--timeout` | AI 호출 1회 제한 시간(초) | 600 |
| `--mock` | AI를 호출하지 않고 흐름만 테스트 | - |

## 참고

- 각 AI는 빈 임시 폴더에서 실행되고, Claude는 웹 검색 도구만, Codex는 읽기 전용으로 실행되므로 PC의 파일을 수정하지 않습니다.
- 라운드마다 AI당 1회씩 호출되므로 3개 AI, 토론 1라운드면 총 7회 호출됩니다. 구독 사용량 한도에 유의하세요.
- 구독 계정으로 CLI를 스크립트에서 호출하는 범위는 서비스별 약관을 확인하세요.
- AI들이 틀린 수치에 함께 동의하는 경우가 있으니, 보고서의 "신뢰도 하" 수치는 원 출처를 직접 확인하세요.
- CLI 명령어가 바뀌면 `roundtable.py` 상단의 `AGENTS` 설정만 고치면 됩니다.
