# devops-ai-review

Repo trung tâm để review Pull Request bằng DeepSeek cho nhiều app, theo mô hình
**GitHub Reusable Workflow**. Repo app chỉ cần một file workflow mỏng gọi về đây.

Repo tool này được để **public**; repo app vẫn có thể để private. Workflow không chứa
API key và không chạy code của app trong PR.

Repo hiện tại: <https://github.com/VNDevWorld/devops-ai-review>.

## Cách hoạt động

1. Repo app gọi reusable workflow khi có PR (`opened`, `synchronize`, `reopened`).
2. Workflow checkout code của PR, checkout repo tool và tạo diff từ base SHA đến head SHA.
3. `scripts/review_pr.py` lọc file sinh tự động/lockfile, chia diff thành từng phần nhỏ,
   đọc prompt theo `tech_stack`, gọi DeepSeek và validate kết quả JSON với diff thật.
4. Bot đăng **một comment tổng hợp** trên PR. Các lần chạy sau sẽ cập nhật comment cũ
   thay vì tạo comment trùng. Bật `inline_comments` nếu muốn thêm comment theo dòng.
5. Nếu PR quá lớn, một phần diff có thể bị bỏ qua; phần này luôn được ghi rõ trong mục
   "Phạm vi & giới hạn" của comment.

Workflow này **không build và không chạy code của app**. Nó chỉ đọc diff và chạy script
review nằm trong repo tool.

## Cấu trúc

```text
devops-ai-review/
├── .github/
│   └── workflows/
│       ├── reusable-pr-review.yml   # Workflow dùng chung
│       └── ai-pr-review.yml         # Caller tự review cho chính repo tool
├── prompts/
│   ├── base_prompt.txt              # Quy tắc chung
│   ├── ios_swift.txt                # Quy chuẩn iOS/Swift
│   ├── backend.txt                  # Quy chuẩn Backend
│   ├── flutter.txt                  # Quy chuẩn Flutter/Dart
│   └── general.txt                  # Fallback
├── scripts/
│   ├── review_pr.py                 # Logic review + comment PR
│   └── set_repo_secrets.sh          # Set secret cho nhiều repo private
├── examples/
│   └── caller-pr-review.yml         # Mẫu gắn vào repo app
├── tests/
│   └── test_review_pr.py
├── docs/
│   └── HUONG-DAN-TESTER.md          # Hướng dẫn kiểm thử cho tester
├── requirements.txt
└── README.md
```

## Cài đặt nhanh

### 1. Tạo repo trung tâm (Public)

Tạo repo `devops-ai-review` ở chế độ **Public** trong owner/org bạn muốn, sau đó push
nội dung thư mục này lên. Repo hiện tại của team là
`VNDevWorld/devops-ai-review`.

Các repo app **vẫn có thể để private**. Chỉ repo tool cần public để app ở mọi owner
gọi được mà không cần cấu hình access policy hoặc token đọc chéo repo.

Khuyến nghị đặt tag cho phiên bản:

```bash
git init
git add .
git commit -m "Add reusable DeepSeek PR review workflow"
git branch -M main
git remote add origin git@github.com:VNDevWorld/devops-ai-review.git
git push -u origin main
git tag v2
git push origin v2
```

Tag `v2` bổ sung prompt `flutter`; các caller đang dùng `v1` vẫn chạy bình thường.

Repo tool chỉ chứa script và prompt, không chứa API key hay code app. Rủi ro chính khi
để public là chuỗi cung ứng: nếu repo tool bị sửa độc hại, code sẽ chạy với token và
API key của app gọi nó. Xem [Bảo mật và giới hạn](#bảo-mật-và-giới-hạn-cần-biết) để
biết cách bảo vệ repo.

> Bản workflow này không hỗ trợ tool repo private. Nếu sau này cần private, phải bổ
> sung PAT/secret cho bước checkout và cấu hình access policy cho reusable workflow.

### 2. Khai báo secret

| Secret | Bắt buộc | Giá trị |
|---|---|---|
| `DEEPSEEK_API_KEY` | Có | API key DeepSeek |

- Với **GitHub Team/Enterprise**: có thể tạo organization secret và chia sẻ cho các
  repo app private.
- Với **GitHub Free**: organization secret **không dùng được cho repo private**
  (chỉ dùng được cho repo public). Vì vậy phải tạo repository secret
  `DEEPSEEK_API_KEY` cho từng repo app private. Xem script bên dưới.
- Repo app thuộc tài khoản cá nhân (không phải organization) luôn cần repository
  secret riêng cho từng repo.
- **Không** commit `DEEPSEEK_API_KEY` vào code. Repo tool có workflow tự review riêng;
  nếu muốn dùng, khai báo repository secret `DEEPSEEK_API_KEY` cho chính repo tool.
- Không cần secret phụ hay PAT: repo tool public nên `actions/checkout` đọc được
  bằng token mặc định của workflow.
- Ở repo app, Actions permissions phải cho phép dùng actions/reusable workflows từ
  owner của repo tool. Nếu org đang dùng allowlist, thêm
  `VNDevWorld/devops-ai-review` vào danh sách được phép.

Tham khảo: [Access to reusable workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#access-to-reusable-workflows).

#### Set nhanh cho nhiều repo private

Script [scripts/set_repo_secrets.sh](scripts/set_repo_secrets.sh) dùng GitHub CLI để
set `DEEPSEEK_API_KEY` cho các repo private mà tài khoản hiện tại có quyền ADMIN
(bỏ qua repo archived):

```bash
gh auth login

# Cách 1: script hỏi key và nhập ẩn (không ghi vào shell history)
./scripts/set_repo_secrets.sh VNDevWorld

# Cách 2: truyền key qua biến môi trường, không hỏi xác nhận
export DEEPSEEK_API_KEY="sk-..."
./scripts/set_repo_secrets.sh VNDevWorld --yes
```

Script có thể dùng cho owner cá nhân (`./scripts/set_repo_secrets.sh thanhBkap`) nếu
tài khoản có quyền admin trên các repo. Kiểm tra sau khi chạy:

```bash
gh secret list --repo VNDevWorld/<repo-name>
```

Tham khảo giới hạn của GitHub Free:
[Creating secrets for an organization](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets#creating-secrets-for-an-organization).

### 3. Gắn workflow mẫu vào từng repo app

Copy `examples/caller-pr-review.yml` vào repo app tại
`.github/workflows/ai-pr-review.yml`, rồi sửa:

```yaml
jobs:
  review:
    uses: VNDevWorld/devops-ai-review/.github/workflows/reusable-pr-review.yml@v2
    with:
      tech_stack: ios
      tool_ref: v2
      tool_repo: VNDevWorld/devops-ai-review
```

- Repo tool hiện tại là `VNDevWorld/devops-ai-review`.
- `tech_stack`: `ios` (hoặc `swift`/`ios_swift`), `backend`, `flutter`, hoặc
  `general`.
- `tool_ref` phải khớp với ref ở dòng `uses`. Nếu `uses` là `@main` thì để
  `tool_ref: main`; nếu `uses` là `@v2` thì để `tool_ref: v2`.
- App ở owner khác `VNDevWorld` (ví dụ các repo dưới `thanhBkap`) vẫn dùng repo public
  này được, nhưng phải truyền `tool_repo: VNDevWorld/devops-ai-review`.
- Nếu repo tool đổi tên hoặc chuyển owner, cập nhật `tool_repo` tương ứng.

File mẫu đã khai báo các quyền cần thiết:

```yaml
permissions:
  contents: read
  issues: write
  pull-requests: write
```

Và `GITHUB_TOKEN` của repo app phải có quyền ghi comment/review. Nếu org/repo đang
chặn quyền ghi của workflow, cần mở quyền trong phần Actions settings hoặc kiểm tra
chính sách của org.

### 4. Kiểm tra

Mở một PR thử trong repo app. Kỳ vọng:

- Job `review` chạy thành công.
- Có một comment của bot với tiêu đề `## 🤖 AI PR Review`.
- Push thêm commit vào PR: comment cũ được cập nhật, không tạo comment mới.

Muốn tạo tag mới khi thay đổi tool, dùng `v2`, `v3`... và cập nhật `uses` +
`tool_ref` ở các repo app.

## Inputs của reusable workflow

| Input | Mặc định | Ý nghĩa |
|---|---|---|
| `tech_stack` | `general` | Chọn prompt: `general`, `ios`, `backend`, `flutter` |
| `tool_repo` | `OWNER/devops-ai-review` của repo gọi | Repo public chứa script/prompt |
| `tool_ref` | `main` | Branch/tag/commit của repo tool |
| `model` | `deepseek-chat` | Model DeepSeek |
| `language` | `vi` | Ngôn ngữ summary/finding (`vi`, `en`, ...) |
| `inline_comments` | `false` | Bật comment theo dòng |
| `max_chunks` | `6` | Giới hạn số lần gọi DeepSeek trong một PR |

Secrets:

| Secret | Bắt buộc | Ý nghĩa |
|---|---|---|
| `DEEPSEEK_API_KEY` | Có | Gọi DeepSeek API |

Khi bật `inline_comments`, bot tạo một review gắn với từng commit; comment của commit
cũ vẫn được GitHub giữ lại và đánh dấu outdated. Mặc định tool gửi tối đa 15 vị trí
inline cho mỗi lần chạy; mọi finding vẫn nằm đầy đủ trong comment tổng hợp.

## Prompt theo stack

- `general`: quy tắc chung cho mọi project.
- `ios`: retain cycle, concurrency/MainActor, force unwrap, lifecycle, privacy,
  ATS/App Store, tương thích iOS.
- `backend`: injection, authz/IDOR, transaction/idempotency, migration, API contract,
  N+1, retry/timeout, logging/PII.
- `flutter`: dispose/controller lifecycle, BuildContext sau await, null safety, isolate,
  rebuild/perf, platform channel, permission, secure storage, deep link.
- `base_prompt.txt`: quy tắc chung, định dạng JSON, phân loại severity, chống prompt
  injection và giới hạn số finding.

Muốn thêm stack mới, thêm file prompt vào `prompts/` và thêm mapping trong
`STACK_PROMPT_FILES` của `scripts/review_pr.py`. Có thể bổ sung thêm mô tả trong input
`tech_stack` của workflow.

## Giới hạn / cấu hình nâng cao

Các giá trị dưới đây là biến môi trường của script. Mặc định đã hợp lý cho đa số PR;
muốn đổi thì thêm vào `env` của step `Run AI review` trong
`.github/workflows/reusable-pr-review.yml`.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `MAX_FILES` | `50` | Số file tối đa được review |
| `MAX_CHUNK_CHARS` | `36000` | Kích thước tối đa một phần diff gửi AI |
| `MAX_TOTAL_CHARS` | `160000` | Tổng ký tự diff tối đa |
| `MAX_CHUNKS` | `6` | Số lần gọi API tối đa |
| `MAX_FINDINGS_PER_CHUNK` | `10` | Finding tối đa mỗi phần |
| `MAX_FINDINGS_TOTAL` | `40` | Finding tối đa trong comment |
| `INLINE_MAX_COMMENTS` | `15` | Comment inline tối đa |
| `DEEPSEEK_MAX_TOKENS` | `2500` | Token output tối đa |
| `DEEPSEEK_TIMEOUT` | `180` | Timeout mỗi request (giây) |
| `DEEPSEEK_THINKING` | trống | Ví dụ `enabled` nếu model hỗ trợ thinking |
| `DEEPSEEK_REASONING_EFFORT` | trống | Ví dụ `high` nếu model hỗ trợ |
| `LOG_LEVEL` | `INFO` | Mức log |

Giới hạn theo file nằm ở đồng thời hai nơi: pathspec trong workflow và
`EXCLUDED_GLOBS` trong script. Nếu thêm loại file cần bỏ qua, cập nhật cả hai.

## Chạy thử local

Không cần push gì lên GitHub, nhưng vẫn gọi DeepSeek API:

```bash
# 1. Chạy trong repo app cần review để tạo diff
git diff --no-ext-diff --no-color --no-prefix --unified=3 origin/main...HEAD > /tmp/pr.diff

# 2. Chạy trong thư mục devops-ai-review
cd /duong-dan/devops-ai-review
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

DEEPSEEK_API_KEY="sk-..." \
DRY_RUN=1 \
DIFF_FILE=/tmp/pr.diff \
GITHUB_REPOSITORY=owner/app \
PR_NUMBER=123 \
TECH_STACK=ios \
python scripts/review_pr.py
```

`DRY_RUN=1` chỉ in comment tổng hợp ra stdout, không đăng/cập nhật gì lên GitHub.
Vẫn cần `DEEPSEEK_API_KEY`.

## Chạy test

```bash
python -m unittest discover -s tests -v
```

Test không gọi mạng. Chúng kiểm tra parser diff, lọc file, chunking, parse JSON,
validate finding với line thật, render comment và prompt selection.

Hướng dẫn dành cho tester: [docs/HUONG-DAN-TESTER.md](docs/HUONG-DAN-TESTER.md).

## Bảo mật và giới hạn cần biết

- **Dữ liệu rời khỏi GitHub:** Diff/code sẽ được gửi tới DeepSeek API. Kiểm tra chính
  sách dữ liệu của tổ chức trước khi dùng cho repo nhạy cảm.
- **AI có thể sai:** Review mang tính tham khảo. Không nên biến job này thành required
  check bắt buộc nếu chưa có quy trình xử lý false positive.
- **Prompt injection:** Diff là dữ liệu không tin cậy; prompt có cảnh báo, dùng ranh
  giới ngẫu nhiên và output được validate lại với diff. Biện pháp này giảm thiểu chứ
  không loại bỏ hoàn toàn rủi ro. Khi bật `inline_comments`, bot có quyền ghi review
  comment; nên xem xét kỹ trước khi dùng với PR từ người lạ.
- **Fork PR:** PR từ fork trên repo public không nhận được secrets và `GITHUB_TOKEN`
  thường chỉ read-only, nên bot không đăng được comment. Workflow mẫu dùng
  `pull_request`, không dùng `pull_request_target`. Không chuyển sang
  `pull_request_target` nếu chưa hiểu rõ rủi ro lộ secret cho code không tin cậy.
- **Quyền token:** Tool repo public nên không cần PAT/secret phụ. `DEEPSEEK_API_KEY`
  chỉ nằm trong secret của repo app. Bot chỉ nhận `contents: read`,
  `issues: write`, `pull-requests: write`.
- **Supply chain của repo tool public:** Code trong repo tool sẽ được chạy trong repo
  app với token và API key của app. Nếu repo tool hoặc tag phát hành (ví dụ `v2`) bị chiếm quyền/sửa
  độc hại, ảnh hưởng có thể lan sang mọi app gọi nó. Bảo vệ `main` và tag, bật 2FA,
  bắt buộc review thay đổi, ưu tiên đặt repo dưới tổ chức, và cân nhắc pin caller
  theo full commit SHA.
- **Phạm vi public:** Người ngoài có thể đọc/copy prompt và gọi workflow bằng repo,
  token, runner, API key của họ. Họ không đọc được secret của app bạn. Không đưa dữ
  liệu bí mật vào prompt hay repo tool.
- **Phiên bản tool:** Có hai ref cần khớp: ref gọi workflow (`uses: ...@v2`) và
  `tool_ref: v2`. Pin cả hai để tránh chạy workflow và script lệch phiên bản.
- **Actions pin:** Workflow dùng `actions/checkout@v4` và `actions/setup-python@v5`.
  Muốn siết hơn nữa, pin theo commit SHA và dùng Dependabot để cập nhật.

### Checklist trước khi để repo tool public

- [ ] Repo thuộc tổ chức (khuyến nghị), bật 2FA cho người có quyền ghi.
- [ ] Bảo vệ nhánh `main` và các tag phát hành (`v1`, `v2`...); hạn chế người merge.
- [ ] Quét toàn bộ lịch sử git để chắc chắn chưa từng commit `.env`, PAT, API key.
- [ ] Không đặt secret của app trong repo tool; chỉ giữ `DEEPSEEK_API_KEY` ở repo/org
  app.
- [ ] Bật secret scanning/push protection nếu có.
- [ ] Review kỹ mọi thay đổi dependency và workflow; cân nhắc pin caller theo SHA.

## Sự khác biệt so với bản nháp ban đầu

Bản nháp trong yêu cầu của bạn gần như đúng hướng; một vài chỗ đã được sửa để chạy
ổn định hơn:

1. Repo tool được để public nên checkout tool dùng token mặc định, không cần PAT hay
   access policy chéo repo. Nếu chuyển sang private, phải thêm lại secret/PAT và cấu
   hình quyền truy cập.
2. Checkout `refs/pull/<n>/head` và fetch base SHA thay vì dựa vào
   `origin/${{ github.base_ref }}` (không phải lúc nào cũng tồn tại) hoặc merge ref
   (dễ fail khi PR conflict).
3. Khai báo quyền `contents: read`, `issues: write`, `pull-requests: write`.
4. Script tự lọc, chia nhỏ diff, retry API, parse JSON, validate line/path và upsert
   comment. Không đăng comment nếu diff sau lọc rỗng.
5. Có thể bật inline review comments, nhưng mặc định chỉ đăng một comment tổng hợp để
   tránh trùng lặp và giảm nhiễu.
6. Không chạy `pip install openai`; dùng `requests` trực tiếp cho API tương thích
   OpenAI để giảm dependency không cần thiết.

## Troubleshooting

| Triệu chứng | Nguyên nhân thường gặp |
|---|---|
| `Resource not accessible by integration` | Thiếu `issues: write` / `pull-requests: write` ở caller hoặc chính sách org chặn quyền ghi |
| Checkout tool repo báo `Repository not found` | Repo tool chưa public, sai owner/tên, hoặc `tool_repo` chưa đúng |
| Workflow báo không tìm thấy reusable workflow | Repo app chưa được phép dùng workflow public, hoặc owner/tên repo tool sai |
| Tìm thấy commit head/base thất bại | Checkout/fetch base bị lỗi hoặc PR ref không còn tồn tại; kiểm tra log bước `Build pull request diff` |
| DeepSeek trả `401` | `DEEPSEEK_API_KEY` sai/hết hạn |
| Không thấy org secret trong repo private | GitHub Free không cho repo private dùng organization secret; dùng repository secret hoặc `scripts/set_repo_secrets.sh` |
| Không có comment nào | Diff rỗng hoặc chỉ có lockfile/pbxproj/generated/binary; xem log `Không có chunk nào` |
| Bot báo "Review chưa đầy đủ" | Một phần diff lỗi API/JSON; xem log job; job sẽ fail để bạn không bỏ sót |
| Fork PR không được review | Secrets không có sẵn cho PR từ fork; xem mục bảo mật |
