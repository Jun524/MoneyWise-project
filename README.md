# MoneyWise — 개인 소비 분석 및 예산 관리 서비스

클라우드 응용SW개발 개인 프로젝트. **1차 제안서**의 기능과 데이터 모델을 그대로 구현했습니다.

**현재 검증 범위:** 로컬 SQLite CRUD·집계·보고서·인증 헬퍼 단위 테스트 8개 통과. Azure 리소스 생성, Entra 로그인, App Service 외부 접속, 예약 함수의 실제 클라우드 실행은 **배포 후 별도 검증 필요**. 이 저장소에 배포 성공 스크린샷이나 운영 URL이 없는 한 배포를 완료했다고 주장하지 않습니다.

## 기능

| 메뉴 | 기능 |
| --- | --- |
| 대시보드 | 월 총지출, 전월 대비 증감, 카테고리 도넛 차트, 일별 지출, 월말 지출 추정 |
| 지출 내역 | 날짜·분류·금액·메모 등록, 월 조회/필터, 수정, 삭제, CSV 다운로드 |
| 예산 관리 | 월 단위 예산, 잔여액·소진율, 80% 주의 및 100% 초과 안내 |
| 월간 보고서 | JSON 보고서 생성/조회/다운로드, 클라우드에서 Blob Storage 보관 |
| 자동 집계 | Azure Functions Timer Trigger가 매월 첫날 00:00 UTC에 지난달 보고서 생성 |

금융 계좌/카드 API 연결, 자동 이체, 실제 결제, 금융 개인정보 수집은 지원하지 않습니다. 학교 과제용 단일 사용자 프로토타입입니다.

## 프로젝트 구조

```text
MoneyWise/
├── app.py                    # Streamlit UI
├── function_app.py           # Azure Functions Python v2 (Timer Trigger)
├── host.json                 # Functions 호스트 설정
├── moneywise/
│   ├── auth.py               # App Service Easy Auth 헤더 검사
│   ├── core.py               # 금액/날짜 검증, 집계, CSV 출력
│   ├── storage.py            # SQLite 개발용 + Azure Table Storage 운영용
│   └── reports.py            # 로컬 JSON / Azure Blob 보고서
├── scripts/generate_report.py  # 수동 집계 도구
├── scripts/seed_demo.py        # 가상 거래 예시 생성
├── tests/                    # pytest
├── docs/architecture.drawio  # 편집 가능한 아키텍처
├── requirements.txt
├── startup.sh                # App Service 시작 스크립트
├── .env.example
└── .gitignore
```

## 1. 로컬 실행 (macOS/Linux)

Python 3.11~3.12 권장. Git 설치가 필요합니다.

```bash
cd MoneyWise
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Windows PowerShell에서는 `source .venv/bin/activate` 대신 `.venv\Scripts\Activate.ps1`을 사용합니다.

브라우저: `http://localhost:8501`. 기본값 `APP_ENV=local`, `STORAGE_BACKEND=sqlite`이므로 **Azure 계정 없이** 테스트할 수 있습니다. 데이터는 `.local/moneywise.db`에 저장되며 `.gitignore`로 제외됩니다. 로그인은 로컬 테스트 전용 고정 ID `demo-user`입니다.

원한다면 가상의 지출 예시를 한 번에 넣을 수 있습니다. 기존 월별 지출이 있는 경우 샘플 추가를 건너뜁니다.

```bash
python -m scripts.seed_demo
```

### 시연용 테스트 절차

1. **지출 내역**에서 오늘 날짜로 식비 12,000원과 교통 5,000원 등록.
2. **예산 관리**에서 이번 달 예산 20,000원 저장.
3. **대시보드**에서 총지출 17,000원, 사용률 85%와 주의 안내 확인.
4. **지출 내역**에서 금액을 수정한 후 합계가 갱신되는지 확인.
5. 앱을 재시작하여 데이터가 유지되는지 확인.
6. **월간 보고서**에서 JSON 생성·다운로드 확인.

### 단위 테스트와 수동 집계

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m scripts.generate_report 2026-12
```

## 2. GitHub 저장소 만들기

GitHub 로그인 후 `https://github.com/new`에서 **MoneyWise** 이름으로 새 저장소를 만듭니다. README/.gitignore 자동 추가 옵션을 선택하지 않는 것이 간단합니다.

```bash
cd MoneyWise
git init
git branch -M main
git add .
git commit -m "feat: build MoneyWise Streamlit expense app"
git remote add origin https://github.com/Jun524/MoneyWise.git
git push -u origin main
```

기존 원격 저장소/연결이 있다면 `git remote -v`를 먼저 확인하세요. **연결 문자열, `.env`, `local.settings.json`, 실제 지출 데이터는 절대 커밋하지 않습니다.**

## 3. Azure 운영 준비

> Azure 구독/결제/역할 부여는 사용자 계정에서 진행해야 합니다. 이 문서는 설정 절차입니다. 실제 배포 결과를 보증하지 않습니다.

### 리소스

- 리소스 그룹: `rg-moneywise`
- Storage Account(Standard GPv2 권장): Table Storage 테이블 `Expenses`, `Budgets`; 비공개 Blob 컨테이너 `reports`를 **사전 생성**.
- Azure App Service(Linux/Python): Streamlit 호스팅.
- Microsoft Entra ID + App Service Authentication(Easy Auth): **Require authentication** 및 과제 수행자만 허용.
- Azure Functions(Python 3.11, Functions v4): Timer Trigger 실행.
- Application Insights: 호출·에러 모니터링(선택 시 실제 연결).

### App Service 환경 변수

| 이름 | 값 예시 |
| --- | --- |
| `APP_ENV` | `production` |
| `APP_REQUIRE_AUTH` | `true` |
| `ALLOWED_USER_ID` | 로그인 사용자 Entra principal ID (앱에서 수신하는 헤더 값과 일치) |
| `STORAGE_BACKEND` | `azure` |
| `AZURE_TABLE_URL` | `https://<account>.table.core.windows.net` |
| `AZURE_BLOB_URL` | `https://<account>.blob.core.windows.net` |
| `AZURE_REPORT_CONTAINER` | `reports` |
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | `true` |

**운영 시 필수:** App Service 인증에서 요청을 **인증되지 않으면 차단/로그인**하도록 설정하고, 특정 본인 계정만 접근하도록 제한합니다. `ALLOWED_USER_ID` 검사만으로 인터넷 공개 앱을 보호할 수 없습니다. Easy Auth 구성 미완성이라면 서비스 공개를 하지 마세요.

App Service **System-assigned Managed Identity**를 켠 후 Storage 계정에 다음 RBAC 역할을 할당합니다.

- App Service ID → `Storage Table Data Contributor`, `Storage Blob Data Contributor`
- Function App ID → `Storage Table Data Reader`, `Storage Blob Data Contributor`

스토리지 자체에 `Expenses`/`Budgets` 테이블과 `reports` Blob 컨테이너를 사전 생성합니다. 코드에 Storage 계정 키를 넣지 않습니다. 로컬 Azure 연결 테스트에서는 `az login` 또는 개발용 연결 문자열을 활용할 수 있지만 보안 정보를 Git에 올리지 않습니다.

### App Service 시작 명령

배포 후 **Settings → Configuration → General settings → Startup Command**(포털 화면 이름은 변경될 수 있음):

```bash
bash startup.sh
```

`startup.sh`는 `${PORT:-8000}` 포트에서 Streamlit을 실행합니다. Python 웹 앱 사용자 지정 시작 명령 및 포트 구성은 Azure 공식 문서와 실제 로그를 함께 확인합니다. GitHub Actions 배포 파이프라인은 Azure 구독 준비 후 추가할 수 있습니다.

Azure CLI로 사용자 지정 시작 명령 설정(이미 App Service를 만든 경우):

```bash
az webapp config set --resource-group rg-moneywise --name <APP_SERVICE_NAME> --startup-file "bash startup.sh"
```

### Function App 환경 변수 및 배포

| 이름 | 값 |
| --- | --- |
| `APP_ENV` | `production` |
| `STORAGE_BACKEND` | `azure` |
| `REPORT_USER_ID` | **동일한** 단일 사용자 Entra principal ID |
| `AZURE_TABLE_URL` | 위와 동일 |
| `AZURE_BLOB_URL` | 위와 동일 |
| `AZURE_REPORT_CONTAINER` | `reports` |
| `AzureWebJobsStorage` | **Functions 호스트용 필수 스토리지 연결** (공식 방식으로 구성) |

`host.json`과 `function_app.py`가 저장소 루트에 있으므로 **저장소 루트**에서 Functions Core Tools로 배포합니다.

```bash
func azure functionapp publish <FUNCTION_APP_NAME>
```

타이머 설정은 `0 0 0 1 * *`: 매월 1일 00:00 **UTC**, 대한민국 시간 오전 9시. 서버리스의 예약 실행은 로그와 보고서가 실제로 생성되는 것으로 검증합니다. 수동 검증 시 `python -m scripts.generate_report YYYY-MM` 명령도 가능합니다. 예약 실행 테스트는 함수 관리자 API 또는 Azure Portal의 Test/Run 지원 여부를 확인하세요.

Azure App Service 배포는 Azure Portal의 Deployment Center에서 GitHub 저장소/브랜치 연동을 구성할 수 있습니다. **소스 저장소를 Azure에 연결한 것만으로 함수 앱이 함께 배포되지는 않습니다.** 웹 앱과 함수 앱의 배포는 각각 검증해야 합니다.

## 4. 제출 시 캡처할 증빙

- GitHub 소스 목록/README와 실행 명령
- Streamlit 등록 화면 및 CRUD 이후 결과
- 80%, 100% 예산 알림 화면
- 차트와 대시보드
- Azure Portal의 Table/Blob 데이터 및 비공개 설정
- Azure App Service 외부 접속 주소와 실제 로그인 화면(개인정보 가림)
- Azure Functions 실행 로그 및 Blob의 월간 JSON
- 오류 해결 내역과 실제 조치 내용

실제로 확인하지 못한 항목은 결과보고서에 **미검증**이라고 표시합니다. 과제 종료 후 불필요한 유료 리소스를 삭제해 비용 발생을 막습니다.

## 데이터 및 보안 유의 사항

- 단일 사용자 과제용 앱이며 은행·결제 서비스와 연동하지 않습니다.
- 프로덕션에서는 반드시 `APP_ENV=production`, `STORAGE_BACKEND=azure`, Entra/Easy Auth를 함께 활성화합니다.
- 사용자 ID는 Entra principal ID입니다. Table Storage `PartitionKey`로 사용자 데이터를 구분합니다.
- `Expenses.RowKey`는 `YYYYMMDD#UUID`, `Budgets.RowKey`는 `YYYY-MM`입니다.
- 수정으로 날짜가 바뀌는 경우 RowKey가 달라져 Azure Table에서 새 레코드 생성 후 원본 삭제를 수행하므로, 두 단계 중 장애가 발생하면 중복 항목을 점검해야 합니다. 운영 규모 확대 시 보상 처리 설계가 필요합니다.
- Azure Table/Blob 실제 연동·Entra 헤더 동작·App Service 시작 포트는 **배포 환경에서 실증이 필요합니다.**

## 참고 문서

- [Microsoft Learn — Configure a Linux Python app](https://learn.microsoft.com/en-us/azure/app-service/configure-language-python)
- [Microsoft Learn — Azure Tables SDK for Python](https://learn.microsoft.com/en-us/python/api/overview/azure/data-tables-readme?view=azure-python)
- [Microsoft Learn — Azure Functions Python programming model](https://learn.microsoft.com/en-us/azure/azure-functions/functions-reference-python)
- [Microsoft Learn — Azure Functions Timer trigger](https://learn.microsoft.com/en-us/azure/azure-functions/functions-bindings-timer)
- [Microsoft Learn — Azure Blob Storage Python](https://learn.microsoft.com/en-us/azure/storage/blobs/storage-quickstart-blobs-python)
