# Backlog nâng cấp PC Builder cho một người

**Người thực hiện** Một thành viên phụ trách frontend, backend, kiểm thử và demo.  
**Phạm vi chính** 11–15 giờ. **Mở rộng** thêm 6–8 giờ. Đây là ước lượng công làm việc.

## Hiện trạng

- Build PC đã lưu và chia sẻ cấu hình. Backend đã có API liệt kê cấu hình theo tài khoản, còn giao diện tài khoản chưa có trang để mở lại danh sách đã lưu.
- Trang quản trị đã có biểu đồ doanh thu tháng, doanh thu theo danh mục, sản phẩm bán chạy và cảnh báo kho. Bộ chọn năm hiện áp dụng cho biểu đồ tháng. Các số liệu bán hàng khác đang tính toàn thời gian.
- Đơn hàng đã lưu tên, giá tại thời điểm đặt, số lượng và danh mục trong `orders.items`. Dự án đã có lịch sử kho, đối soát và công cụ đo index.

## Thứ tự thực hiện

| Task | Kết quả bàn giao | Ưu tiên | Thời lượng | Nhánh gợi ý |
|---|---|---|---|---|
| UI-01 | Trang Cấu hình của tôi | P1 | 4–5 giờ | `feat/account-saved-builds` |
| DB-02 | Cùng một bộ lọc thời gian cho các số liệu bán hàng | P1 | 5–7 giờ | `feat/analytics-period-filter` |
| QA-03 | Checklist và bộ dữ liệu demo kiểm tra kết quả | P1 | 2–3 giờ | `test/demo-smoke` |
| DB-04 | Lịch sử giá linh kiện | P2 | 6–8 giờ | `feat/product-price-history` |

UI-01 và DB-02 có thể làm độc lập. Một người làm lần lượt, hoàn tất QA-03 trước khi quyết định có làm DB-04 hay không.

## UI-01. Cấu hình của tôi

**Mục tiêu** Người dùng đăng nhập có thể mở lại cấu hình đã lưu mà không phải giữ đường dẫn chia sẻ.

**Việc cần làm**

- Thêm mục **Cấu hình của tôi** trong khu vực tài khoản. Dùng lại API `GET /api/v1/builder/builds`, giới hạn trang đầu ở 10 cấu hình.
- Hiển thị tên, số linh kiện, tổng giá lúc lưu và các nút **Mở trong Build PC**, **Sao chép liên kết**. Khi mở lại, Build PC tiếp tục dùng giá và tồn kho hiện tại theo luồng đã có.
- Sắp xếp bản lưu mới trước bằng thứ tự `_id` hiện có cho phạm vi danh sách này. Dùng dữ liệu nhúng trong `pc_builds.components` để dựng thẻ tóm tắt.
- Bổ sung trạng thái tải, danh sách trống, lỗi tải, lỗi sao chép và phản hồi sao chép thành công.

**Tiêu chí nghiệm thu**

- Lưu hai cấu hình, mở trang tài khoản và thấy bản mới ở đầu. Mở một bản và kiểm tra đúng các ô linh kiện đã lưu.
- Đăng nhập tài khoản thứ hai và xác nhận danh sách không có cấu hình riêng của tài khoản thứ nhất.
- Khi giá danh mục thay đổi, giá lúc lưu trên thẻ vẫn đúng với bản lưu, còn Build PC hiển thị giá hiện hành. Liên kết chia sẻ cũ vẫn mở được.

Điểm bắt đầu [API Build PC](../backend/app/routers/pc_builder.py) và [trang tài khoản](../frontend/app/account/page.tsx).

## DB-02. Bộ lọc thời gian cho báo cáo bán hàng

**Mục tiêu** Quản trị viên chọn khoảng ngày và đối chiếu các chỉ số bán hàng trong cùng kỳ.

**Việc cần làm**

- Dùng chung khoảng ngày cho tổng doanh thu, doanh thu theo danh mục và top bán chạy. Giữ cảnh báo tồn kho là số liệu hiện tại và đặt nhãn riêng. Biểu đồ tháng có thể giữ bộ chọn năm với nhãn phạm vi rõ ràng.
- Quy ước phạm vi theo ngày **tạo đơn** của đơn ở trạng thái **Đã giao**, theo múi giờ Việt Nam. Tính từ đầu ngày bắt đầu đến trước đầu ngày sau ngày kết thúc. Kiểm tra đầu vào khi ngày kết thúc trước ngày bắt đầu.
- Dùng `$match` theo trạng thái và BSON Date trước `$unwind`. Tính tiền từ `orders.items.quantity × orders.items.unit_price` và nhóm theo danh mục hoặc mã linh kiện bằng `$group`. Đối chiếu kế hoạch truy vấn bằng `explain` với index trạng thái và ngày tạo đã có.
- Xử lý kỳ trống, đơn cũ thiếu danh mục và đơn cũ chưa chuyển sang BSON Date. Có phản hồi rõ ràng nếu dữ liệu cần chạy migration trước khi lọc theo ngày. Giữ tương thích cho client gọi API mà chưa truyền bộ lọc.

**Tiêu chí nghiệm thu**

- Với dữ liệu mẫu có đơn đã giao, đơn đã hủy và đơn ngoài kỳ, các chỉ số bán hàng cho cùng kết quả kỳ mong đợi. Kiểm tra thêm đơn tại ranh giới 00:00 giờ Việt Nam.
- Đổi giá sản phẩm sau khi tạo đơn. Chạy báo cáo lại và xác nhận vẫn lấy giá snapshot trong đơn.
- Tài khoản khách hàng nhận phản hồi từ chối ở API quản trị. Kỳ trống hiển thị số 0 và trạng thái rỗng có chủ đích.

Điểm bắt đầu [pipeline thống kê](../backend/app/routers/analytics.py), [dashboard](../frontend/app/admin/page.tsx) và [index MongoDB](../backend/database/schema_validation.py).

## QA-03. Chuẩn bị demo và kiểm thử

**Việc cần làm**

- Chuẩn bị hai tài khoản thử nghiệm, một tài khoản quản trị và bộ dữ liệu có đơn trong kỳ, ngoài kỳ và đã hủy trên database demo.
- Kiểm tra luồng **chọn cấu hình → lưu → mở lại từ tài khoản → đặt đơn → đánh dấu đã giao → đổi giá danh mục → kiểm tra báo cáo**.
- Bổ sung các bước và kết quả kỳ vọng vào tài liệu demo dự án. Ghi rõ số liệu thực tế, điểm còn giới hạn và trạng thái đạt hay chưa đạt. Kiểm tra build frontend sau khi tích hợp hai task.

**Tiêu chí nghiệm thu**

- Có thể chạy lại demo từ dữ liệu đã chuẩn bị trong 4–6 phút.
- Có bảng đối chiếu nhỏ gồm mã đơn, trạng thái, giá snapshot và doanh thu kỳ vọng. Người xem có thể đối chiếu số trên dashboard.

## DB-04. Lịch sử giá linh kiện

**Chỉ thực hiện sau khi demo chính đã chạy ổn.**

**Việc cần làm**

- Khi quản trị viên đổi giá, ghi SKU, giá trước, giá sau và thời điểm BSON Date vào collection `product_price_history`. Dùng transaction để cập nhật giá hiện tại và ghi lịch sử trong cùng một thao tác trên Atlas hoặc replica set.
- Tạo index ghép theo SKU và thời điểm, có khóa phụ để sắp xếp ổn định khi trùng thời gian. Hiển thị tối đa 20 lần đổi gần nhất trên trang chi tiết linh kiện.
- Xử lý sản phẩm chưa có lịch sử và các lần lưu sản phẩm mà giá giữ nguyên. Bắt đầu ghi từ lúc triển khai.

**Tiêu chí nghiệm thu**

- Sửa giá tạo đúng một mốc với giá trước và sau. Sửa mô tả hoặc lưu lại cùng giá không tạo mốc.
- Khi thao tác ghi lịch sử lỗi, giá hiện tại không bị cập nhật dở dang. Giá snapshot trong đơn cũ không đổi sau các lần cập nhật giá.

## Điểm nên trình bày trước giảng viên

Chọn hai màn hình liền nhau. **Cấu hình của tôi** cho thấy có thể đọc một bản cấu hình với danh sách linh kiện nhúng. **Báo cáo bán hàng** cho thấy cùng một đơn vẫn giữ giá lịch sử sau khi giá trong danh mục thay đổi, và MongoDB tổng hợp được doanh thu trực tiếp từ mảng `orders.items`.
