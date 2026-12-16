# Hướng dẫn tester — AI PR Review

Tài liệu này dành cho tester kiểm tra luồng tự động review Pull Request bằng DeepSeek.

> Bot chỉ đưa ra góp ý tự động, không thay thế review của con người và không tự
> approve/merge PR. Khi test, **không merge** các commit cố tình thêm lỗi.

## 1. Trước khi test

- Repo test đã có file workflow (ví dụ `.github/workflows/ai-pr-review.yml`).
- Admin đã khai báo secret `DEEPSEEK_API_KEY` cho repo test, đồng thời bật quyền
  Actions cần thiết. Repo tool `devops-ai-review` để public nên không cần token đọc
  chéo repo.
- Tài khoản tester có quyền **push branch, mở Pull Request và xem tab Actions**
  (thường cần quyền collaborator/write).
- Nên test trên **branch riêng** hoặc repo test riêng, không sửa trực tiếp `main`.
- **Không test bằng PR từ fork**: workflow cần secret và token ghi của repo gốc nên
  PR từ fork sẽ không review được.
- `tech_stack` (`ios`, `backend`, `flutter`, `general`) do workflow của repo test quy định,
  tester không đổi được theo từng PR. Muốn test iOS và backend, cần hai repo test
  (hoặc nhờ admin đổi workflow).
- `inline_comments` mặc định tắt. Nếu cần test inline comment, nhờ admin bật
  `inline_comments: true` trong file workflow của repo test.
- Tester không cần chạy script local. Cách test bên dưới dùng giao diện GitHub.

## 2. Quy trình test cơ bản

1. Tạo branch test, ví dụ:

   ```bash
   git checkout main
   git pull
   git checkout -b test/ai-review-<ten-tester>
   ```

2. Sửa một file code nhỏ trên branch. Có thể cố tình thêm một lỗi dễ nhận biết
   (xem mẫu ở mục 5).

3. Commit, push và mở PR vào branch đích (`main` hoặc branch base của repo):

   ```bash
   git add .
   git commit -m "test: AI review flow"
   git push -u origin test/ai-review-<ten-tester>
   ```

4. Vào tab **Actions**, tìm workflow **AI PR Review** (job `review`) và chờ chạy xong.
   Thông thường mất khoảng 1–3 phút; PR rất lớn có thể lâu hơn.

5. Quay lại tab **Conversation** của PR, tìm comment của `github-actions[bot]` với
   tiêu đề:

   ```text
   ## 🤖 AI PR Review
   ```

6. Đọc comment và đối chiếu với mục "Kết quả mong đợi" bên dưới.

7. Push thêm một commit nhỏ vào cùng PR, chờ bot chạy lại và kiểm tra comment.
   Comment cũ phải được **cập nhật**, không tạo thêm comment trùng.

8. Test xong: đóng PR, xoá branch test. Không merge branch test.

## 3. Kết quả mong đợi

- Job **AI PR Review / review** chạy **màu xanh** khi review hoàn tất.
  Việc AI tìm thấy lỗi **không làm job đỏ**.
- PR có **một comment tổng hợp** của bot, gồm các phần:
  - `Phạm vi`: số file/chunk đã review.
  - `Tóm tắt`: nhận xét chung.
  - `Phát hiện`: danh sách finding kèm `path:line` và mức độ
    `critical` / `high` / `medium` / `low`.
  - `Phạm vi & giới hạn`: các file/chunk bị bỏ qua nếu PR quá lớn.
- PR sạch vẫn có comment, với `Phát hiện (0)` và câu
  "Không phát hiện vấn đề đáng kể nào...".
- Push thêm commit vào cùng PR: comment cũ được **cập nhật**, không có comment thứ hai.
- Chạy lại job trên cùng commit (Actions → Re-run jobs): vẫn chỉ có **một** comment
  tổng hợp (nội dung có thể được cập nhật nếu DeepSeek trả lời khác), không bị nhân đôi.
- Nếu bật `inline_comments`: bot tạo thêm review comment ngay tại dòng code trong tab
  **Files changed**. Lần chạy lại trên cùng commit không tạo lại inline comment.
- PR chỉ đổi lockfile/project file/generated/binary: job vẫn xanh nhưng **không có
  comment**, vì không còn nội dung code để review.
- Nếu job **đỏ** kèm thông báo "Review chưa đầy đủ": một phần diff chưa gọi được
  DeepSeek hoặc phản hồi AI sai định dạng. Đây là lỗi cần báo cho admin, không phải
  lỗi của PR.
- Bot không approve, không request changes và không tự merge PR.

## 4. Các trường hợp nên test

| Trường hợp | Cách làm | Kỳ vọng |
|---|---|---|
| PR có lỗi rõ ràng | Thêm force unwrap (iOS) hoặc query ghép chuỗi (backend) vào branch test | Có ít nhất một finding, vị trí gần đúng, mức độ hợp lý |
| PR sạch | Chỉ thêm comment/log vô hại | Có comment tổng hợp, `Phát hiện (0)` |
| Push thêm commit | Sửa thêm một dòng rồi push vào cùng PR | Comment cũ được cập nhật, không tạo comment trùng |
| Chạy lại job | Actions → Re-run jobs trên cùng commit | Không nhân đôi comment; inline comment (nếu bật) cũng không nhân đôi |
| Chỉ đổi file bị lọc | Sửa `Podfile.lock` hoặc file generated trên branch test | Job xanh, không có comment |
| PR nhiều file | Thêm nhiều thay đổi nhỏ vượt giới hạn cấu hình | Có ghi chú file/chunk bị bỏ qua trong "Phạm vi & giới hạn" |
| Bật inline comments | Nhờ admin bật, mở lại PR/push commit | Có comment tại dòng code; comment tổng hợp vẫn đủ finding |
| Prompt iOS | Dùng repo được cấu hình `tech_stack: ios` | Finding nên thiên về force unwrap, retain cycle, concurrency... |
| Prompt backend | Dùng repo được cấu hình `tech_stack: backend` | Finding nên thiên về SQL injection, authz, transaction... |
| Prompt Flutter | Dùng repo được cấu hình `tech_stack: flutter` | Finding nên thiên về dispose, BuildContext sau await, null safety... |
| PR từ fork (không bắt buộc) | Mở PR từ fork của repo public | Không có comment do thiếu secret; đây là hành vi đã biết |

## 5. Mẫu code cố tình thêm lỗi

Chỉ dùng trên branch test và không merge.

**iOS/Swift**

```swift
func openProfile(from input: String) {
    let url = URL(string: input)!
    UIApplication.shared.open(url)
}
```

**Backend (ví dụ Python)**

```python
@app.get("/users/<user_id>")
def get_user(user_id):
    return db.execute(f"SELECT * FROM users WHERE id = {user_id}")
```

Không nhất thiết phải khớp chính xác finding. Điều quan trọng là bot đọc được diff,
phản hồi đúng định dạng và comment hoạt động đúng vòng đời PR.

## 6. Khi cần báo lỗi

Gửi cho admin/team kèm các thông tin sau:

```text
PR: <link>
Commit: <short SHA>
Thời gian test:
Workflow/job: AI PR Review / review
Run URL (tab Actions):
Loại vấn đề:
[ ] Workflow không chạy
[ ] Job đỏ
[ ] Không có comment
[ ] Comment không cập nhật / bị nhân đôi
[ ] Inline comment sai vị trí hoặc không xuất hiện
[ ] AI bỏ sót lỗi / báo lỗi sai
[ ] Khác
Thực tế:
Kỳ vọng:
Ảnh chụp comment / log liên quan:
```

- Với lỗi chất lượng AI (bỏ sót hoặc báo sai), đính kèm đoạn code và finding liên
  quan để team tinh chỉnh prompt. Đây vẫn là phản hồi có giá trị, kể cả khi workflow
  chạy đúng.
- Không gửi kèm API key, PAT hoặc nội dung secret trong log/ảnh chụp.
- Nếu không xem được log Actions, ghi rõ trong báo cáo và nhờ admin kiểm tra.

## 7. Lưu ý

- Diff/code trong PR sẽ được gửi tới DeepSeek API. Không đưa dữ liệu thật nhạy cảm
  vào PR test.
- AI có thể sai. Tester không nên dùng finding của bot làm căn cứ duy nhất để chặn
  hoặc merge PR.
- Không sửa file workflow, secret hay cấu hình repo trong lúc test nếu chưa trao đổi
  với admin.
- Thời gian chờ tối đa của job là 30 phút. Nếu lâu bất thường, kiểm tra tab Actions
  xem job còn xếp hàng hay đang chạy.
