# Sứ mệnh

## Một câu

Xây một trợ lý học tập chạy hoàn toàn trên máy cá nhân có GPU 4 GB. Từ tên một chủ đề, hệ thống tự tìm nguồn, dựng lộ trình, viết bài có trích dẫn, ra quiz, cập nhật tin mỗi ngày và trả lời câu hỏi như một gia sư. Mọi khẳng định về chất lượng AI đều có số liệu đo được.

## Bối cảnh

- Đây là **đồ án cá nhân**, một người làm, khoảng 10 giờ/ngày.
- Hạn nộp: **giữa tháng 3/2027**, khoảng 12 tuần tính từ 16/12/2026.
- Dự án có hai mục đích ngang nhau: học cách xây hệ thống LLM/agent chạy local, và được chấm điểm.
- Code được **xây lại từ đầu**. Stack trong [tech-stack.md](tech-stack.md) giữ nguyên như đã thiết kế.

## Ai hưởng lợi

| Ai | Cần gì |
|---|---|
| Người chấm | Thấy kỹ thuật rõ ràng, có số liệu chứng minh, demo chạy được |
| Tác giả (người dùng duy nhất) | Học sâu về LLM local, RAG, multi-agent; có công cụ tự học dùng được |

App chỉ có một người dùng và không có đăng nhập.

## Thứ tự ưu tiên khi đánh đổi

Người chấm đánh giá theo thứ tự dưới đây. Khi phải chọn, làm theo thứ tự này:

1. **Chất lượng AI đo được.** Gồm RAG có trích nguồn, eval có số liệu và bài toán chạy LLM 4B trong 4 GB VRAM với context 8K.
2. **Kiến trúc hệ thống và multi-agent.** Gồm graph LangGraph cố định, hàng đợi, các service tách rời và cách chia sẻ một GPU.
3. **Kỹ thuật phần mềm.** Gồm test, CI, tài liệu, quy trình spec trước code.

Hệ quả: một tính năng có eval kém hơn nhưng đo được thì có giá trị hơn một tính năng trông đẹp mà không đo được. Giao diện chỉ cần đủ để demo.

## Thành công nghĩa là

- Demo được trọn luồng trên máy local: nhập chủ đề, ra nguồn có điểm, lộ trình được duyệt, bài song ngữ có trích dẫn, quiz và ôn tập, tin hằng ngày, gia sư, thống kê điểm yếu.
- Mỗi agent có một bộ eval riêng với số đo cụ thể. Báo cáo eval được lưu trong repo ở `backend/evals/reports/`.
- Có số đo vận hành: VRAM đỉnh, token/giây, độ trễ từng bước, tỉ lệ JSON hợp lệ.
- `make test` chạy được mà không cần GPU và không gọi mạng ngoài.
- Có báo cáo cuối kỳ, trong đó mỗi kết luận đều dẫn tới số liệu eval.

## Nguyên tắc (constitution)

Các nguyên tắc này áp dụng cho mọi phase. Muốn phá một nguyên tắc thì phải ghi lý do trong `specs/decisions/`.

1. **Đo trước khi tin.** Một agent chỉ được coi là xong khi có eval với ngưỡng đạt rõ ràng. Mọi thay đổi prompt hay model phải chạy lại eval liên quan.
2. **Spec trước code.** Mỗi phase có spec trong `specs/features/` trước khi bắt đầu code. Roadmap thay đổi thì cập nhật [roadmap.md](roadmap.md).
3. **Luồng cố định.** Bộ điều phối là graph LangGraph cố định. LLM không được chọn bước tiếp theo.
4. **Một agent, một việc.** Mỗi agent có input/output là Pydantic schema và prompt riêng, test được độc lập.
5. **Output LLM luôn có cấu trúc.** Output đi qua JSON schema, được kiểm tra và retry có giới hạn. Không parse văn bản tự do.
6. **Không có nguồn thì không khẳng định.** Bài viết và câu trả lời của gia sư phải trích nguồn có trong kho. Không tìm được nguồn thì nói rõ là không biết.
7. **Người dùng duyệt ở điểm then chốt.** Phạm vi chủ đề và lộ trình phải được duyệt trước khi hệ thống viết bài.
8. **Tôn trọng giới hạn phần cứng.** Context 8K và mỗi lúc chỉ một request LLM. Việc nặng chạy nền và giao diện luôn hiện tiến độ.
9. **Local-first.** LLM và embedding chạy trên máy. Chỉ từ khóa tìm kiếm được gửi ra ngoài (Tavily, GitHub, arXiv, RSS). Tin tức chỉ lưu tóm tắt và link.
10. **Chỉ mở trên 127.0.0.1.** Mọi cổng chỉ bind vào localhost.

## Ngoài phạm vi

- Nhiều người dùng, đăng nhập, phân quyền.
- Deploy lên cloud, LAN hoặc internet.
- LLM qua API trả phí (OpenAI, Anthropic...) cho luồng chính.
- Ứng dụng mobile.
- Độ chính xác "đủ để dùng thật" vượt quá ngưỡng eval đã đặt.
- Tối ưu UX, thiết kế giao diện vượt mức cần cho demo.
- Fine-tune model.
