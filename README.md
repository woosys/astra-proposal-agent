# astra-proposal-agent (RNDIX)

고려대학교 대학원 컴퓨터학과 2026학년도 2학기 「기업가정신과 기술창업」(AAA725) Team #24 아스트라의 기말 프로젝트 저장소입니다.

상용화 준비와 핵심 기술 보호를 위해 실제 운영 서비스(`rndix.app`) 저장소 전체를 공개하기는 어려운 상황입니다. 대신 교수님과 조교님께서 설계와 구현을 충분히 검토하실 수 있도록, 이 저장소에 **(1) 실제 운영 환경의 아키텍처·인프라·데이터/API 설계 문서**와 **(2) 핵심 4단계 파이프라인(조사, 매핑, 작성, 이종 모델 심사)을 외부 의존성 없이 재현한 독립 구현 코드**를 함께 정리해 두었습니다.

<p align="center">
  <img src="docs/img/demo.gif" width="880" alt="RNDIX 실제 서비스 시연"><br>
  <sub>실제 운영 서비스 RNDIX 시연 (기관 시연 계정, 개인 이름은 가명 처리) · 홈 → 맞춤 공고 → AI 대화 → 결과물 → 계획서 미리보기 (약 3배속)</sub>
</p>

## 발표·데모 영상

[![RNDIX 팁스(TIPS) 과제 제안서 발표 및 데모 (3분 41초)](docs/img/video_thumb.jpg)](https://youtu.be/O06W7O70zS8)

팁스(TIPS) 과제 제안서 발표와 실제 서비스 시연(AI 대화 답변, 완성된 계획서 미리보기)을 3분 41초 영상으로 담았습니다. https://youtu.be/O06W7O70zS8

## 서비스 체험 및 평가용 계정 안내

실제 동작하는 웹 서비스와 AI 대화, 생성된 계획서 결과물(HWPX·PDF)은 아래 경로로 확인하실 수 있습니다.

- **로그인 없는 체험판 (예시 데이터)**: https://demo.rndix.app
- **실제 운영 서비스**: https://rndix.app
  - 교수님·조교님 평가용 계정은 LMS에 제출한 팁스 과제 제안서 1쪽(수정 사항 요약)에 적어 두었습니다.
  - 로그인하시면 실제 AI 대화 응답과 완성된 연구계획서 결과물(미리보기 및 HWPX/PDF 내려받기)을 바로 확인하실 수 있습니다.

## 주요 화면

실제 운영 서비스에서 기관 시연 계정으로 찍었습니다. 화면에 나오는 개인 이름은 가명으로 바꿔 표시했습니다.

<table>
  <tr>
    <td width="50%"><img src="docs/img/screen_home.jpg" alt="홈"><br><sub>홈: 조직 › 팀스페이스 구조와 진행 중인 작업, 다가오는 마감을 한곳에서 봅니다.</sub></td>
    <td width="50%"><img src="docs/img/screen_calls.jpg" alt="맞춤 공고"><br><sub>맞춤 공고: 연구 프로필의 전문 분야와 맞는 공고를 적합도 순으로 보여 주고 지원 자격과 마감을 정리합니다.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/screen_chat.jpg" alt="AI 대화"><br><sub>AI 대화: 연구 프로필과 실제 공고를 찾아본 뒤 후보 공고와 준비할 일을 표로 정리하고 출처를 답니다.</sub></td>
    <td><img src="docs/img/screen_result.jpg" alt="결과물"><br><sub>결과물: 기관 양식 HWPX와 PDF를 내려받고 바로 미리 봅니다.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/screen_preview.jpg" alt="계획서 미리보기"><br><sub>계획서 미리보기: 실제로 생성된 신진연구 계획서. 그래프와 연구 체계도가 기관 양식에 맞춰 들어가 있습니다.</sub></td>
    <td></td>
  </tr>
</table>

## 운영 아키텍처 및 인프라 문서 (`docs/`)

실제 운영 서비스의 시스템 구조와 비동기 실행·보안 설계는 아래 문서에 상세히 정리했습니다.

- [`docs/architecture.md`](docs/architecture.md): 전체 컴포넌트 구성(React SPA, Spring Boot API, PostgreSQL, S3, 비동기 AI Worker, Windows 한컴 렌더 서버), 이종 모델 역할 분담(총괄·SCHOLAR·SCOUT·AUTHOR·REVIEWER), 실행 시퀀스, 조직 권한 모델(RBAC)
- [`docs/infrastructure.md`](docs/infrastructure.md): AWS/Vercel 배포 토폴로지, 장시간 작업 체크포인트·멱등성·장애 복구 설계, 네트워크 격리 및 보안 경계, 관측·알림 체계, 운영 환경과 이 저장소 코드의 범위 차이
- [`docs/api-and-data.md`](docs/api-and-data.md): PostgreSQL 핵심 데이터 모델(D-01~D-10), 작업 상태 전이(State Machine), 주요 REST/SSE API 및 오류 규약

## 핵심 4단계 흐름 (이 저장소의 독립 구현)

```mermaid
flowchart LR
    Call["공고<br/>파일 · URL"] --> SCOUT["① SCOUT<br/>평가 항목 · 배점 · 서식 규칙"]
    Prof["연구자<br/>프로필 JSON · 소개 페이지"] --> SCHOLAR["① SCHOLAR<br/>논문 · 과제 · 특허 정규화"]
    SCOUT --> MAP["② 연결표 (mapper)<br/>평가 항목 ↔ 근거 실적<br/>근거 없으면 보완 필요"]
    SCHOLAR --> MAP
    MAP -->|"연구자 승인 (--ask)"| AUTHOR["③ AUTHOR<br/>항목별 섹션 작성<br/>문장마다 근거 실적 ID"]
    AUTHOR --> REVIEW["④ REVIEWER<br/>작성과 다른 모델이 심사<br/>+ checker 양식 · 문체 점검"]
    REVIEW -->|"지적받은 섹션만 다시 쓰기 (기본 최대 3회)"| AUTHOR
    REVIEW --> OUT["출력<br/>연결표 · 초안 · 심사 기록 · HWPX"]
```

SCOUT와 SCHOLAR는 동시에 실행됩니다. 작성 모델과 심사 모델이 같으면 실행 단계에서 막습니다(`assert_cross_model`).

## 저장소 구조

```text
astra-proposal-agent/
├── docs/
│   ├── architecture.md      # 운영 시스템 아키텍처 및 에이전트 설계
│   ├── infrastructure.md    # 배포 토폴로지, 비동기 실행·복구, 보안 설계
│   └── api-and-data.md      # 데이터 모델, 상태 전이, REST/SSE 인터페이스
├── astra/
│   ├── scout.py             # 공고 평가 항목, 배점, 서식 규칙 추출
│   ├── scholar.py           # 연구자 논문·과제·특허 실적 정규화
│   ├── mapper.py            # 평가 항목별 근거 실적 매핑 및 보완 필요 항목 판별
│   ├── author.py            # 근거 식별자 기반 섹션 초안 작성
│   ├── reviewer.py          # 작성 모델과 다른 모델의 4관점 독립 심사
│   ├── checker.py           # 분량·양식 규칙 추정 검증 및 AI 문체 점검
│   ├── hwpx.py              # HWPX 패키지 구조 유지 채우기
│   ├── llm.py               # 모델 어댑터 및 동일 모델 심사 차단(assert_cross_model)
│   ├── pipeline.py          # 병렬 조사 → 승인 → 작성·검수 반복 제어
│   └── cli.py               # CLI 진입점
├── examples/                # 가상 공고, 가상 연구자 프로필, 데모 HWPX 템플릿
└── tests/
    └── test_pipeline.py     # 파이프라인 단위·통합 테스트 (12건)
```

## 빠른 실행

Python 3.10 이상이면 별도 패키지 설치 없이 바로 실행됩니다.

```bash
# 1. 데모용 HWPX 템플릿 생성
python -m astra demo-template examples/template_demo.hwpx

# 2. API 키 없이 전체 파이프라인 실행 (결정적 mock 모델 사용)
python -m astra run \
  --call examples/call_sample.md \
  --profile examples/profile_sample.json \
  --template examples/template_demo.hwpx \
  --out out/

# 3. 평가 항목-실적 연결표 확인 후 사용자 승인을 거쳐 작성
python -m astra run \
  --call examples/call_sample.md \
  --profile examples/profile_sample.json \
  --template examples/template_demo.hwpx \
  --out out/ --ask
```

실제 LLM을 연결할 때는 작성 모델과 심사 모델에 서로 다른 모델을 지정합니다. 같은 모델을 넣으면 자기평가 방지를 위해 실행 단계에서 차단됩니다.

```bash
export ANTHROPIC_API_KEY=...
export OPENAI_API_KEY=...

python -m astra run \
  --call examples/call_sample.md \
  --profile examples/profile_sample.json \
  --template examples/template_demo.hwpx \
  --author anthropic:<claude-model> \
  --reviewer openai:<gpt-model> \
  --out out/
```

실행이 끝나면 `out/` 디렉토리에 `1_mapping.md`(연결표), `2_draft.md`(초안), `3_review.md`(심사 기록), `4_proposal.hwpx`(양식 채운 파일), `report.json`(근거 연결률·문체 지표)이 생성됩니다.

## 테스트

```bash
python -m unittest discover -s tests -v
```

## 팀

Team #24 아스트라: 우성원(팀장, 개발 총괄), 이시현(백엔드), 최예름(프론트엔드·UX), 김동현(AI), 정영훈(AI)
