# RNDIX 시스템 아키텍처

현재 운영 중인 RNDIX 웹 서비스(`rndix.app`)와 정적 체험판(`demo.rndix.app`)의 컴포넌트 구조, 에이전트 역할 분담, 주요 행위 흐름, 조직 권한 모델을 정리한 문서입니다. 9주차에 제출한 SSAD v1.0을 바탕으로 11월 고도화 사항(대화형 부분 수정, 웹 푸시 알림, 팀스페이스 권한 및 운영자 접근 동의, 정적 체험판 분리)을 반영했습니다.

## 1. 전체 컴포넌트 구성

계획서 한 건을 조사부터 최종 검수까지 끝내는 데 1~3시간이 걸리기 때문에, 요청 접수와 권한 제어를 맡는 **API 서버**와 실제 AI 파이프라인을 돌리는 **비동기 AI Worker 영역**을 물리적으로 분리했습니다.

```mermaid
flowchart TB
    User["연구자 / 기관 관리자 (Browser)"]

    subgraph Frontend["웹 클라이언트 (Vercel 정적 호스팅)"]
        WebApp["C-01 React SPA (React 19 · TypeScript · Vite)<br/>해시 라우터 · 작업 패널 · AI 대화창 · 공고/프로필"]
        DemoApp["정적 체험판 (demo.rndix.app)<br/>예시 데이터(fixtures) 기반 브라우저 목 백엔드"]
    end

    subgraph Service["서비스 영역 (AWS)"]
        API["C-02 API 서버 (Spring Boot 4.1 · Java 25)<br/>JWT/CSRF 인증 · RBAC 권한 · 작업/대화 관리 · SSE · 웹 푸시"]
        DB[("C-03 PostgreSQL (RDS)<br/>서비스 데이터 원본 + 실행 명령 큐")]
        S3[("C-04 S3 비공개 버킷<br/>업로드 원본 · HWPX/PDF 결과물 · 작업공간 백업")]
    end

    subgraph WorkerZone["비동기 AI 작업 영역 (외부 직접 접속 차단)"]
        Worker["C-05 계획서 Worker (Python · Docker Compose)<br/>큐 소비 · 단계 체크포인트 · 15초 생존 신호"]
        Runtime["C-06 에이전트 런타임<br/>역할별 세션 유지 (총괄 · SCHOLAR · SCOUT · AUTHOR · REVIEWER)"]
        Chat["C-07 대화 처리기 (Python)<br/>SSE 스트리밍 응답 · 작업 변경 행동 제안"]
        Research["C-08 리서치 실행기 (Python · headless Chromium)<br/>연구실 프로필 분석 · 매일 07:00 공고 수집/매칭"]
        Hancom["C-09 한컴 렌더 서버 (Windows)<br/>실제 한컴오피스로 HWPX → PDF 페이지 렌더링"]
    end

    Ext["C-10 외부 서비스<br/>LLM(Anthropic / OpenAI) · 공고 포털 · 학술/연구자 페이지"]

    User -->|HTTPS REST + SSE| WebApp
    User -->|로그인 없이 둘러보기| DemoApp
    WebApp -->|HTTPS| API
    API --> DB
    API --> S3
    DB -->|명령 큐 · LISTEN/NOTIFY| Worker
    DB -->|대화 이벤트| Chat
    Worker --> Runtime
    Worker --> S3
    Worker --> Hancom
    Runtime --> Ext
    Chat --> Ext
    Research -->|내부 토큰 인증| API
    Research --> Ext
```

| ID | 컴포넌트 | 기술 스택 | 주요 책임 |
|---|---|---|---|
| C-01 | 웹 클라이언트 | React 19, TypeScript, Vite, Vercel | 작업 패널, 실시간 5단계 진행률, AI 대화창, 프로필·공고 화면, 웹 푸시 수신 |
| C-02 | API 서버 | Spring Boot 4.1, Java 25 | 10개 도메인 관리(회원, 팀, 계획서, 실행, 대화, 연구 프로필, 공고, 업로드, 이용권, 알림), 모든 요청의 소유권 검증 |
| C-03 | 데이터베이스 | PostgreSQL (AWS RDS), Flyway | 서비스 데이터 원본, 비동기 실행 명령 큐, 체크포인트·생존 신호 저장 |
| C-04 | 파일 저장소 | AWS S3 (비공개 버킷) | 사용자 업로드 첨부, 최종 HWPX·PDF·발표자료, 작업공간 manifest 백업 |
| C-05 | 계획서 Worker | Python, Docker Compose | DB 명령 소비, 단계별 해시 체크포인트, 결과물 S3 게시, 15초 heartbeat |
| C-06 | 에이전트 런타임 | 역할별 세션 런타임 | 조사·작성·심사 역할별 독립 컨텍스트 유지 및 재개/분기 지원 |
| C-07 | 대화 처리기 | Python | 사용자 질문 스트리밍 응답, 계획서 수정 요청을 확인 카드(행동 제안)로 변환 |
| C-08 | 리서치 실행기 | Python, headless Chromium | 소개 링크 기반 연구자 프로필 추출, 매일 오전 7시 공고 수집 및 적합도 매칭 |
| C-09 | 한컴 실행기 | Windows, 한컴오피스 | 기관 양식 HWPX를 실제 한글 엔진으로 PDF 렌더링(쪽수·표 넘침·서식 검증용) |

## 2. 이종 모델 에이전트 역할 분담

작성과 심사를 같은 모델에 맡기면 자기 글을 후하게 평가하는 편향이 생기기 때문에, 작성 모델(Claude 계열)과 조사·심사 모델(GPT 계열)을 의도적으로 분리했습니다.

| 역할 | 모델 계열 | 담당 기능 |
|---|---|---|
| 총괄 (Orchestrator) | Claude | 사용자 대화 창구, 조사 결과 기반 수주 전략 제안, 사용자 승인 후 작성·수정 지휘 |
| SCHOLAR | GPT | 연구자 소개 페이지 및 공개 실적에서 논문, 과제, 특허, 핵심 연구 방향 정규화 |
| SCOUT | GPT | 공고문과 평가표에서 지원 자격, 평가 항목·배점, 신청서 양식과 서식 규칙 추출 |
| AUTHOR | Claude | 승인된 전략과 연결표에 따라 기관 HWPX 양식 원본에 직접 기입, 한컴 렌더링 PDF 전 페이지 자체 검수 |
| REVIEWER | GPT | AUTHOR와 다른 모델로 근거/과학성, 한국어 문체, 시각·양식, 종합의 4관점 독립 심사 및 문단 단위 수정 지시 |

## 3. 핵심 실행 흐름

### 3.1 계획서 생성 파이프라인 (B-01)

```mermaid
sequenceDiagram
    participant U as 연구자 (Web)
    participant A as API 서버 (Spring)
    participant D as PostgreSQL (큐/상태)
    participant W as 계획서 Worker
    participant H as 한컴 서버 (Windows)
    participant S as S3

    U->>A: 실행 요청 (Idempotency-Key 포함)
    A->>D: DRAFT → QUEUED + EXECUTE 명령 기록 (단일 트랜잭션)
    A-->>U: 202 Accepted
    W->>D: FOR UPDATE SKIP LOCKED로 명령 수령 → RUNNING
    par 병렬 조사
        W->>W: SCHOLAR (연구자 실적)
        W->>W: SCOUT (공고 평가항목·양식 분석)
    end
    W->>D: 조사 체크포인트 저장 · 전략안 제시
    U->>A: 전략 확인 및 승인
    W->>W: AUTHOR가 HWPX 양식 원본에 작성
    W->>H: HWPX → PDF 실제 렌더링 요청
    H-->>W: 페이지별 PDF 반환 (쪽수·표 넘침 자체 검수)
    W->>W: REVIEWER (이종 모델) 4관점 독립 심사 → 지적 영역만 AUTHOR 재작성
    W->>S: 최종 HWPX · PDF · 발표자료 업로드
    W->>D: COMPLETED 갱신
    A-->>U: 완료 상태 반영 + 웹 푸시 알림
```

### 3.2 대화형 부분 수정 및 일시정지/재개 (B-02, B-03)

- **대화 및 부분 수정**: 사용자가 대화창에 수정 요청을 보내면 API 서버가 메시지를 저장하고 `LISTEN/NOTIFY`로 대화 처리기에 알립니다. 응답은 SSE로 스트리밍되며, 실제 문서를 바꾸는 요청은 작성자 본인에게 확인 카드(행동 제안)로 표시되어 승인 시 명령 큐로 전달됩니다.
- **일시정지·스냅샷·분기**: 작성 단계에서 일시정지를 누르면 현재 도구 호출을 마친 뒤 파일과 대화 상태를 스냅샷으로 저장합니다. 재개 시 동일 세션에서 이어 쓰거나, 특정 스냅샷에서 새 작업으로 분기할 수 있습니다.

### 3.3 맞춤 공고 일일 수집 (B-04)

- 매일 오전 7시에 리서치 실행기가 등록된 공고 채널을 수집해 원문을 구조화합니다. 이미 분석한 공고는 재사용해 LLM 호출 비용을 줄이며, 검토 완료된 연구 프로필의 전문 분야와 적합도 점수를 계산해 화면에 정렬합니다.

## 4. 조직 및 권한 모델 (RBAC)

대학병원 연구원이나 대학 산학협력단처럼 한 기관 안에 여러 연구팀이 함께 사용하는 환경을 기준으로 4단계 계층(`조직 > 팀스페이스 > 프로젝트 > 작업`)과 역할을 설계했습니다.

| 역할 | 권한 범위 |
|---|---|
| 팀스페이스 소유자 | 하위 워크스페이스 생성, 구성원 초대 한도 및 역할 관리, 이용권 관리 |
| 관리자 (연구팀장) | 담당 워크스페이스 구성원 초대, 역할 지정, AI 사용 권한 부여 |
| 연구원 (교수·대학원생) | 본인 작업 생성·실행, 공유받은 작업 읽기 및 질문 |
| 외부 전문가 (초대 시) | 지정된 작업의 보기 전용 열람 및 의견 작성 |
| 서비스 운영자 | 기본 접근 차단. 기술 지원이 필요한 경우 **팀 전원 동의**가 완료된 작업에 한해 제한적으로 접근 |
