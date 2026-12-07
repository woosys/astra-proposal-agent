# 데이터 모델 · 상태 전이 · 핵심 인터페이스 명세

운영 API 서버(Spring Boot + PostgreSQL)의 핵심 엔터티, 작업 상태 머신, 주요 REST/SSE 인터페이스 규약을 요약합니다.

## 1. 주요 데이터 모델 (PostgreSQL / Flyway 마이그레이션)

| ID | 논리 엔터티 | 주요 컬럼 및 역할 |
|---|---|---|
| D-01 | 사용자 (`users`) | 이메일 계정, 비밀번호 해시, 로그인 실패 횟수·잠금 시각, 전역 역할 |
| D-02 | 조직·팀스페이스·워크스페이스 | 기관 > 팀스페이스 > 워크스페이스 계층, 구성원 역할(소유자/관리자/연구원), AI 사용 권한 |
| D-03 | 작업 (`proposal_cases`) | 공개 UUID, 소유자, 소속 워크스페이스/프로젝트, 상태·현재 단계·진행률, 공유 범위 |
| D-04 | 작업 입력·첨부 | 공고 URL, 연구 프로필 스냅샷 참조, 추가 지시문, 업로드 첨부(파일당 최대 50MB, SHA-256) |
| D-05 | 실행 명령 (`execution_commands`) | 명령 종류(`EXECUTE`, `PAUSE_AUTHOR`, `RESUME_RESEARCH`, `RESUME_AUTHOR`), 멱등키, 처리 상태, 오류 메시지 |
| D-06 | Worker 실행 상태 (`worker_job_states`) | 내부 Worker job ID, 시도 번호, 단계별 체크포인트 해시, 15초 heartbeat, 스냅샷 경로 |
| D-07 | 대화·메시지·행동 제안 | 작업×사용자별 대화방, 메시지 이력, 작업 수정/실행 행동 카드 및 사용자 확인 여부 |
| D-08 | 연구 프로필 | 소개 링크(최대 5개), 추출된 전문 분야·논문·과제·특허, 버전, 사용자 검토 완료 여부 |
| D-09 | 공고·공고 매칭 | 일일 수집 공고, 구조화된 자격·배점·양식 메타, 프로필별 적합도 점수, 관심 공고·체크리스트 |
| D-10 | 이용권·사용량 | 팀스페이스/개인 이용권, 이용 기간, 사용량 기록 (온라인 PG 결제는 파일럿 후 연동 예정) |

## 2. 작업 상태 전이 (State Machine)

```mermaid
stateDiagram-v2
    [*] --> DRAFT: 작업 생성 및 입력 작성
    DRAFT --> QUEUED: EXECUTE 명령 (입력 검증 통과)
    QUEUED --> RUNNING: Worker 명령 수령
    RUNNING --> PAUSING: 작성 단계 일시정지 요청
    PAUSING --> PAUSED: 현재 도구 호출 종료 및 스냅샷 저장
    PAUSED --> QUEUED: 사용자 재개 (동일 job, 새 시도)
    RUNNING --> COMPLETED: S3 결과물 게시 완료
    RUNNING --> FAILED: 복구 불가 오류 또는 재시도 한도 초과
    FAILED --> QUEUED: 조사/작성 체크포인트부터 재개
```

- **체크포인트 기반 재개**: `FAILED` 또는 `PAUSED`에서 `QUEUED`로 재진입할 때, 이전 단계의 출력 파일 해시가 일치하면 해당 단계를 건너뛰고 다음 단계부터 이어서 실행합니다.
- **스냅샷 분기**: `PAUSED` 또는 완료 상태의 스냅샷에서 입력이나 전략을 바꿔 새 작업(`DRAFT`/`QUEUED`)으로 분기할 수 있습니다.

## 3. 핵심 인터페이스 (REST & SSE)

| ID | 메서드 및 경로 | 설명 | 주요 응답 |
|---|---|---|---|
| API-01 | `POST /api/v1/proposal/cases/{id}/execute` | 계획서 실행 요청 (`Idempotency-Key` 필수, `DRAFT` 상태 검증) | `202 Accepted` |
| API-02 | `GET /api/v1/proposal/cases/{id}` | 작업 상태, 5단계 진행률, 결과물 메타데이터 조회 | `200 OK` |
| API-03 | `GET /api/v1/proposal/cases/{id}/execution` | 명령 처리 상태, Worker 연결 여부, 최근 단계·오류 조회 | `200 OK` |
| API-04 | `POST /api/v1/proposal/cases/{id}/pause-author` 외 | 작성 일시정지(`pause-author`), 조사/작성 재개(`resume-research`, `resume-author`) | `202 Accepted` |
| API-05 | `POST .../conversations/{cid}/messages` / `GET .../events` | 대화 메시지 전송 및 SSE 스트리밍(답변 토큰, 행동 제안 카드, 화면 갱신 이벤트) | `200 OK` / `text/event-stream` |
| API-06 | 내부 리서치 claim 경로 | 리서치 실행기 전용 일일 공고·프로필 작업 수령 (별도 토큰 해시 인증) | `200 OK` |

### 공통 HTTP 오류 규약

- `400 Bad Request`: 필수 입력 누락 또는 파일 용량·형식 제한 초과
- `401 Unauthorized`: JWT 만료 또는 인증 실패
- `404 Not Found`: 존재하지 않는 작업이거나 접근 권한이 없는 타인의 작업(존재 여부 비공개)
- `409 Conflict`: 현재 작업 상태에서 허용되지 않는 전이 요청 또는 이미 처리 중인 명령과 충돌

## 4. 이 저장소의 코드 매핑

독립 구현 코드(`astra/`)는 위 운영 아키텍처의 핵심 4단계 파이프라인을 외부 의존성 없이 재현합니다.

- `astra/scout.py`, `astra/scholar.py`: 공고 평가항목·서식 규칙 추출 및 연구자 실적 정규화 (`ThreadPoolExecutor` 병렬 실행)
- `astra/mapper.py`: 평가 항목별 근거 실적 매핑 및 근거 미충족 항목(`보완 필요`) 판별
- `astra/author.py`, `astra/hwpx.py`: 근거 식별자 기반 섹션 작성 및 HWPX 패키지 구조 유지 채우기
- `astra/reviewer.py`, `astra/checker.py`, `astra/llm.py`: 작성·심사 모델 동일성 차단(`assert_cross_model`), 4관점 심사, 글자 수·상투 표현 점검
- `astra/pipeline.py`: 승인 게이트(`--ask`) 및 지적 섹션 선택적 재작성 루프 제어
