# Roadmap

- **Bắt đầu:** 16/12/2026
- **Hạn nộp:** khoảng 16/03/2027, tức 13 tuần với khoảng 10 giờ/ngày.

Roadmap có 16 phase nhỏ, mỗi phase dài 3–7 ngày, bám theo 7 giai đoạn trong README. Mỗi phase có ba phần:

- **Demo:** việc chạy được để cho người khác xem.
- **Eval:** số đo cùng ngưỡng đạt. Ngưỡng ở đây chỉ là mục tiêu ban đầu; chốt ngưỡng sau khi có baseline thì phải ghi vào spec của phase đó.
- **Xong khi:** điều kiện để đóng phase.

Trước khi bắt đầu một phase, viết spec vào `specs/features/NN-ten-phase.md`. Khi một phase trễ quá 2 ngày, cập nhật lại lịch ở file này.

## Tổng quan

| Phase | Tên | Giai đoạn README | Ngày (dự kiến) | Số ngày |
|---|---|---|---|---|
| 0 | Nền móng hạ tầng | – | 16/12 – 20/12 | 5 |
| 1 | Lõi LLM và bộ eval | – | 21/12 – 24/12 | 4 |
| 2 | Chạy nền và graph khung | – | 25/12 – 28/12 | 4 |
| 3 | Quản lý chủ đề | 1 | 29/12 – 02/01 | 5 |
| 4 | Tìm nguồn | 2 | 03/01 – 07/01 | 5 |
| 5 | Chấm nguồn | 2 | 08/01 – 12/01 | 5 |
| 6 | Kho tri thức (chunk và embed) | 2–3 | 13/01 – 16/01 | 4 |
| 7 | Lộ trình | 3 | 17/01 – 20/01 | 4 |
| 8 | Viết bài có trích dẫn | 3 | 21/01 – 27/01 | 7 |
| — | **Mốc M1: MVP nộp được** | | **27/01** | |
| 9 | Song ngữ và glossary | 4 | 28/01 – 31/01 | 4 |
| 10 | Quiz cho bài | 4 | 01/02 – 03/02 | 3 |
| — | Nghỉ Tết Đinh Mùi (dự phòng) | | 04/02 – 10/02 | 7 |
| 11 | Ôn tập FSRS | 5 | 11/02 – 13/02 | 3 |
| 12 | Tin tức hằng ngày | 5 | 14/02 – 18/02 | 5 |
| 13 | Gia sư | 6 | 19/02 – 25/02 | 7 |
| — | **Mốc M2: đủ tính năng** | | **25/02** | |
| 14 | Thống kê điểm yếu | 7 | 26/02 – 28/02 | 3 |
| 15 | Hoàn thiện và eval tổng hợp | – | 01/03 – 07/03 | 7 |
| 16 | Báo cáo, demo, dự phòng | – | 08/03 – 16/03 | 9 |

**Nếu trễ, cắt theo thứ tự sau:** ảnh minh họa Cloudflare, quiz cho tin (Phase 12), Phase 14, Phase 11. Không cắt eval của các phase còn giữ lại.

---

## Phase 0: Nền móng hạ tầng

**Mục tiêu:** bật toàn bộ service bằng một lệnh.

- Xóa khung `uv init` ở thư mục gốc và dựng cấu trúc thư mục như trong README.
- Viết `compose.yaml` cho postgres (có pgvector), redis, llm-local, embedder, cùng khung rỗng của api, worker, beat và web. Mọi cổng bind `127.0.0.1`.
- Viết script tải model GGUF và cấu hình llama.cpp (ctx 8192, parallel 1).
- Viết `Makefile` với các lệnh `up`, `down`, `migrate`, `seed`, `test`, `eval`, `smoke`. Tạo `.env.example`.
- Viết `.claude/rules/infra.md` hướng dẫn xử lý khi hết VRAM.
- Dựng CI: GitHub Actions chạy lint và `make test`, lúc này chưa có test nào.

**Demo:** `make up && make smoke` báo xanh. `curl` tới llm-local và embedder đều trả kết quả.
**Eval:** đo baseline VRAM đỉnh và token/giây (prompt và sinh). Mục tiêu VRAM đỉnh ≤ 3,8 GB.
**Xong khi:** máy sạch chỉ cần `make up` là chạy được. Số đo được ghi vào `backend/evals/reports/`.

## Phase 1: Lõi LLM và bộ eval

**Mục tiêu:** một lớp gọi LLM dùng chung, cùng bộ khung eval mà mọi agent sau này sẽ dùng.

- Viết `app/llm/`: client gọi llama.cpp, output có cấu trúc theo schema Pydantic, kiểm tra và retry, đếm và cắt token, ghi bảng `llm_calls`.
- Làm cổng điều phối LLM trên Redis, có hàng ưu tiên dành cho gia sư.
- Viết `FakeLLM` cho test.
- Viết runner `backend/evals/`: đọc dataset JSONL, chạy agent, tính metric, ghi báo cáo Markdown và JSON.

**Demo:** `make eval` chạy một eval mẫu (trích xuất JSON trên khoảng 30 prompt) rồi in báo cáo.
**Eval:** tỉ lệ JSON hợp lệ lần đầu và sau retry, độ trễ p50/p95. Mục tiêu sau retry ≥ 98%.
**Xong khi:** test cổng điều phối LLM chạy không cần GPU. Báo cáo eval đầu tiên được commit.

## Phase 2: Chạy nền và graph khung

**Mục tiêu:** đường ống job nền cho mọi agent.

- Tạo Celery worker và beat (múi giờ `Asia/Ho_Chi_Minh`), cùng bảng `jobs` lưu trạng thái và tiến độ.
- Dựng graph LangGraph khung với các node giả, có checkpoint vào Postgres và chạy tiếp được sau khi worker khởi động lại.
- Làm API SSE đẩy tiến độ job và trang web hiện tiến độ.
- Thêm nút "thử lại" cho job lỗi.

**Demo:** tạo một job giả, xem tiến độ cập nhật trực tiếp, kill worker giữa chừng rồi chạy tiếp.
**Eval:** không có eval AI. Test integration cho resume và retry.
**Xong khi:** job sống sót qua việc khởi động lại worker và giao diện hiện đúng trạng thái.

## Phase 3: Quản lý chủ đề (giai đoạn 1)

**Mục tiêu:** agent **Scoper**, cùng CRUD chủ đề.

- Tạo bảng `topics`, viết API CRUD và trang tạo/sửa chủ đề.
- Scoper sinh phạm vi, từ khóa và chủ đề con. Người dùng sửa tay rồi duyệt.
- Nạp settings và glossary mặc định bằng `make seed`.

**Demo:** gõ "Kubernetes", nhận phạm vi và từ khóa, sửa rồi duyệt.
**Eval:** khoảng 20 chủ đề có nhãn tay về từ khóa cần có. Đo độ phủ từ khóa (recall) và tỉ lệ từ khóa lạc đề. Mục tiêu recall ≥ 0,7.
**Xong khi:** báo cáo eval Scoper đã commit.

## Phase 4: Tìm nguồn (giai đoạn 2)

**Mục tiêu:** agent **Searcher** cùng các adapter nguồn.

- Viết adapter cho Tavily, GitHub và arXiv, mỗi adapter có giới hạn tần suất và cache. Test dùng respx, không gọi mạng.
- Searcher sinh truy vấn từ phạm vi đã duyệt, gộp kết quả trùng theo URL chuẩn hóa và nội dung.
- Tải nguồn và trích nội dung bằng trafilatura. Lưu vào bảng `sources`.

**Demo:** chủ đề đã duyệt cho ra khoảng 30–60 nguồn đủ cả bốn loại: tài liệu chính thức, blog, GitHub, arXiv.
**Eval:** tỉ lệ trùng sau khi gộp, tỉ lệ trích nội dung thành công, độ đa dạng loại nguồn. Mục tiêu trích thành công ≥ 85%.
**Xong khi:** số đo trên khoảng 5 chủ đề mẫu đã commit.

## Phase 5: Chấm nguồn (giai đoạn 2)

**Mục tiêu:** agent **Grader** cho điểm từ 0 đến 10 kèm lý do.

- Viết rubric chấm gồm độ chính thức, độ mới, độ liên quan và chiều sâu. Viết prompt theo rubric.
- Chấm theo lô cho vừa context 8K, mỗi nguồn chỉ đưa phần tóm lược.
- Làm trang danh sách nguồn có điểm, lý do và nút loại nguồn.

**Demo:** trang nguồn sắp xếp theo điểm, mỗi nguồn có lý do.
**Eval:** khoảng 100 nguồn có nhãn tay. Đo tương quan Spearman giữa điểm của Grader và nhãn, và precision@10. Mục tiêu Spearman ≥ 0,6.
**Xong khi:** báo cáo eval Grader đã commit, có so sánh ít nhất 2 phiên bản prompt.

## Phase 6: Kho tri thức

**Mục tiêu:** lớp truy xuất dùng chung cho Writer, Quizzer và gia sư.

- Cắt nguồn đã duyệt thành đoạn khoảng 400–500 token có chồng lấn.
- Gửi sang `embedder` theo lô ở nền, lưu bằng pgvector với index HNSW.
- Viết hàm `retrieve(query, topic, k)` có lọc theo chủ đề và điểm nguồn.

**Demo:** ô tìm kiếm trả về các đoạn liên quan kèm nguồn.
**Eval:** khoảng 50 câu hỏi, mỗi câu có nhãn đoạn đúng. Đo recall@5 và MRR. So sánh vài kích thước đoạn. Mục tiêu recall@5 ≥ 0,8.
**Xong khi:** kích thước đoạn được chọn dựa trên số đo và ghi vào spec.

## Phase 7: Lộ trình (giai đoạn 3)

**Mục tiêu:** agent **Planner** cùng bước duyệt lộ trình.

- Planner dựng lộ trình Cơ bản → Trung cấp → Nâng cao. Mỗi bài có mục tiêu và nguồn gợi ý.
- Làm trang duyệt cho phép sửa, đổi thứ tự, thêm hoặc xóa bài. Writer chỉ chạy sau khi lộ trình được duyệt.

**Demo:** lộ trình 8–15 bài cho "Kubernetes", sửa rồi duyệt.
**Eval:** khoảng 10 chủ đề. Chấm tay theo checklist gồm thứ tự tiên quyết, độ phủ phạm vi và trùng lặp. Mục tiêu ≥ 80% bài không vi phạm thứ tự tiên quyết.
**Xong khi:** báo cáo eval Planner đã commit.

## Phase 8: Viết bài có trích dẫn (giai đoạn 3)

**Mục tiêu:** agent **Writer**. Đây là phase quan trọng nhất về chất lượng AI.

- Viết theo map-reduce trong giới hạn 8K: lập dàn ý, viết từng phần từ các đoạn truy xuất được, rồi ghép lại.
- Mỗi câu khẳng định trích một đoạn nguồn theo dạng `[n]`. Một bước hậu kiểm loại các trích dẫn trỏ tới đoạn không tồn tại.
- Làm trang đọc bài có Markdown, Mermaid và trích dẫn bấm được.

**Demo:** bài "Pod là gì" có trích dẫn, bấm vào trích dẫn thì mở đúng đoạn nguồn.
**Eval:** khoảng 15 bài, chấm tay từng câu. Đo **citation precision** (đoạn được trích có ủng hộ câu đó không), tỉ lệ câu không có trích dẫn và thời gian viết mỗi bài. Mục tiêu citation precision ≥ 0,85.
**Xong khi:** báo cáo eval Writer đã commit, có so sánh trước và sau bước hậu kiểm.

> **Mốc M1 (27/01):** luồng chủ đề → nguồn → lộ trình → bài có trích dẫn chạy trọn. Nếu dự án dừng ở đây, đồ án vẫn nộp được.

## Phase 9: Song ngữ và glossary (giai đoạn 4)

**Mục tiêu:** agent **Translator**.

- Mọi nội dung có bản Việt và bản Anh. Glossary quy định thuật ngữ được giữ nguyên hay dịch.
- Dịch theo từng đoạn để vừa context. Bước kiểm tra phát hiện thuật ngữ bị dịch sai so với glossary.
- Thêm nút chuyển ngôn ngữ trên trang bài.

**Demo:** chuyển một bài qua lại giữa Việt và Anh, các thuật ngữ như "Pod" và "Deployment" giữ nguyên.
**Eval:** tỉ lệ tuân thủ glossary (tự động) và chấm tay độ trung thành trên khoảng 30 đoạn. Mục tiêu tuân thủ glossary ≥ 95%.
**Xong khi:** báo cáo eval Translator đã commit.

## Phase 10: Quiz cho bài (giai đoạn 4)

**Mục tiêu:** agent **Quizzer**.

- Mỗi bài có 5–10 câu trắc nghiệm, mỗi câu trỏ về một đoạn nguồn chứng minh đáp án.
- Làm giao diện làm quiz và lưu kết quả vào bảng `quiz_attempts`.

**Demo:** làm quiz của một bài và xem giải thích kèm nguồn.
**Eval:** khoảng 50 câu, chấm tay. Đo tỉ lệ đáp án đúng được nguồn chứng minh và tỉ lệ câu có hai đáp án cùng đúng. Mục tiêu ≥ 90% đáp án có nguồn chứng minh.
**Xong khi:** báo cáo eval Quizzer đã commit.

## Phase 11: Ôn tập FSRS (giai đoạn 5)

**Mục tiêu:** ôn ngắt quãng.

- Lên lịch ôn bằng thư viện `fsrs` cho từng câu quiz, dùng kết quả từ `quiz_attempts`.
- Làm trang "Hôm nay cần ôn".

**Demo:** trả lời sai một câu và thấy câu đó quay lại sớm hơn.
**Eval:** không có eval AI. Unit test cho lịch ôn với thời gian giả lập.
**Xong khi:** test lịch ôn đạt.

## Phase 12: Tin tức hằng ngày (giai đoạn 5)

**Mục tiêu:** agent **Curator**.

- Celery beat chạy lúc 05:00. Lấy tin từ RSS và Tavily theo từ khóa chủ đề, chỉ lấy tin mới.
- Curator lọc độ liên quan và gộp tin trùng, rồi giữ tối đa 5 tin mỗi chủ đề. Chỉ lưu tóm tắt và link.
- Quizzer sinh quiz cho tin (có thể cắt nếu trễ).

**Demo:** chạy job tay thay cho lịch 05:00 và xem 5 tin kèm tóm tắt.
**Eval:** khoảng 50 tin có nhãn tay về độ liên quan. Đo precision của tin được chọn và chấm tay độ trung thành của tóm tắt. Mục tiêu precision ≥ 0,8.
**Xong khi:** báo cáo eval Curator đã commit. Job beat chạy thật trong 3 ngày liên tiếp.

## Phase 13: Gia sư (giai đoạn 6)

**Mục tiêu:** chatbot RAG trong API.

- Truy xuất từ kho tri thức của chủ đề, trả lời có trích nguồn và stream qua SSE.
- Vẽ sơ đồ Mermaid khi câu hỏi cần giải thích luồng hoặc cấu trúc.
- Khi không có nguồn phù hợp, nói rõ là không biết.
- Được ưu tiên ở cổng điều phối LLM.
- Lịch sử hội thoại bị cắt cho vừa context 8K.

**Demo:** hỏi đáp về chủ đề, có trích dẫn và sơ đồ. Hỏi một câu ngoài kho thì gia sư từ chối đúng.
**Eval:** khoảng 40 câu hỏi gồm 30 câu có trong kho và 10 câu ngoài kho. Đo citation precision, tỉ lệ từ chối đúng với câu ngoài kho, thời gian ra token đầu khi worker đang bận. Mục tiêu từ chối đúng ≥ 90%.
**Xong khi:** báo cáo eval gia sư đã commit.

> **Mốc M2 (25/02):** đủ tính năng của giai đoạn 1–6.

## Phase 14: Thống kê điểm yếu (giai đoạn 7)

**Mục tiêu:** chỉ ra người dùng yếu ở đâu.

- Tổng hợp kết quả quiz theo bài, chủ đề con và mức độ.
- Làm trang thống kê và gợi ý bài cần ôn lại.

**Demo:** sau vài lượt quiz, trang thống kê chỉ đúng phần làm sai nhiều.
**Eval:** không có eval AI. Unit test cho phần tổng hợp.
**Xong khi:** test đạt và trang hiển thị đúng với dữ liệu mẫu.

## Phase 15: Hoàn thiện và eval tổng hợp

- Chạy lại toàn bộ eval trên commit cuối và tổng hợp thành một bảng.
- Tối ưu các điểm nghẽn dựa trên số liệu trong `llm_calls`, như prompt quá dài hay retry nhiều.
- Thử ít nhất một biến thể để có số so sánh, ví dụ một mức lượng tử khác, một kích thước đoạn khác, hoặc bật/tắt hậu kiểm trích dẫn.
- Sửa lỗi và cập nhật README.

**Xong khi:** có `backend/evals/reports/final.md` tổng hợp mọi số đo.

## Phase 16: Báo cáo, demo, dự phòng

- Viết báo cáo đồ án dựa trên `specs/` và `backend/evals/reports/`.
- Viết kịch bản demo kèm dữ liệu mẫu đã chạy sẵn, vì job nặng mất nhiều phút.
- Quay video demo để dự phòng.
- Thời gian còn lại dùng để bù phần trễ.

**Xong khi:** đã nộp.
