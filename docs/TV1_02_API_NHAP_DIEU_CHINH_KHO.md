# TV1-02 — API nhập và điều chỉnh kho

> Cập nhật 15/12/2026: API và tích hợp mua/hủy, giao diện kho, migration ngày đã được bổ sung sau mốc tài liệu này. Trạng thái hiện tại và giới hạn nghiệm thu nằm trong [bàn giao TV1-03 đến TV1-07](TV1_03_07_BAN_GIAO.md). Nội dung dưới mô tả phạm vi tại thời điểm TV1-01/02.

## Chức năng bàn giao

| Method | Endpoint | Chức năng |
|---|---|---|
| POST | /api/v1/admin/inventory/receipts | Nhập thêm hàng |
| POST | /api/v1/admin/inventory/adjustments | Điều chỉnh tăng/giảm tồn |
| GET | /api/v1/admin/inventory/movements | Lịch sử có lọc, phân trang và total |

Tất cả yêu cầu admin đã đăng nhập; kiểm tra Origin như router quản trị hiện có. Tài khoản chưa đăng nhập trả 401, customer trả 403. API dùng cookie HttpOnly hoặc Bearer đã có. Body không được truyền actor_id, movement_id, movement_type hoặc created_at; server tự xác định.

## Chuẩn bị

Trong `backend`, sau khi cấu hình MongoDB Atlas hoặc replica set:

```powershell
.\.venv\Scripts\python.exe database\schema_validation.py
.\.venv\Scripts\python.exe main.py
```

Script setup hiện có áp dụng schema/index của toàn dự án, không nạp thêm dữ liệu mẫu. Task này bổ sung unique index `idx_unique_inventory_manual_request` nên phải chạy lại setup dù đã làm TV1-01. Index dùng partial `$or`, phù hợp MongoDB 6.0+ theo dự án. Nếu có bản ghi thủ công cũ trùng actor/request, cần kiểm tra trước; không xóa lịch sử để ép tạo index.

API ghi sẽ trả 503 nếu thiếu unique indexes bắt buộc. Không tự tạo index trong từng request. Lịch sử có thể trả danh sách rỗng khi chưa có dữ liệu. Standalone MongoDB không hỗ trợ transaction cho nghiệp vụ này và được trả lỗi 503.

## Thử bằng Swagger

Mở http://localhost:8000/docs. Đăng nhập bằng API auth với tài khoản admin; dùng cùng trình duyệt để cookie được gửi, hoặc dùng Authorize với token nếu luồng đăng nhập trả token. Chọn SKU thực tế đang có trong products và ghi nhận stock trước khi thử.

Nhập hàng:

```json
{
  "sku": "SP01",
  "quantity": 3,
  "reason": "Nhập thêm hàng từ nhà cung cấp",
  "request_id": "inventory_receipt_demo_0001"
}
```

Điều chỉnh giảm:

```json
{
  "sku": "SP01",
  "quantity_delta": -2,
  "reason": "Điều chỉnh sau kiểm kê",
  "request_id": "inventory_adjust_demo_0001"
}
```

Cả hai endpoint trả 200 với `movement`, `current_stock`, `replayed`. Nhập tăng 3 rồi giảm 2 làm tồn cuối bằng tồn ban đầu + 1. `current_stock` là tồn tại thời điểm đọc/thao tác, không phải tồn lịch sử được đóng băng trong movement; khi retry sau các giao dịch khác, giá trị này có thể đổi. Nếu sản phẩm đã bị xóa sau lần thành công, retry vẫn trả movement cũ và current_stock=null.

Gửi lại cùng body/request_id: replayed=true, giữ movement_id cũ, không ghi thêm hay thay đổi tồn. Dùng lại request_id của cùng actor cho SKU, loại, số lượng hoặc lý do khác trả 409. Quy tắc này áp dụng chung cho hai API thủ công, một request chỉ dành cho một SKU; thao tác mới phải dùng request_id mới. Actor khác có namespace request riêng.

Lịch sử:

```text
/api/v1/admin/inventory/movements?sku=SP01&type=receipt&limit=20&skip=0
/api/v1/admin/inventory/movements?from=2026-12-07T00:00:00Z&to=2026-12-08T00:00:00Z
```

`type`: opening/receipt/adjustment/sale/cancellation. Khoảng ngày từ bao gồm, đến không bao gồm `[from,to)`; bắt buộc múi giờ nếu truyền ngày. Với `+07:00` phải URL-encode dấu + nếu nhập URL bằng tay. Sắp xếp created_at giảm dần, movement_id tăng dần; response `{items,total}`. limit từ 1 đến 100, skip >= 0.

## Transaction và lỗi

Trong snapshot transaction với majority write concern: tìm movement theo actor/request → kiểm tra retry → đọc SKU và tồn → kiểm tra miền int32 và tồn sau >=0 → `$inc` với điều kiện tồn cũ → insert movement → commit. Nếu insert thất bại, stock rollback. Driver xử lý transient transaction retries; nếu hai request cùng mã đụng unique index, API đọc kết quả đã thắng và kiểm tra payload trước khi replay.

| Mã | Ý nghĩa |
|---|---|
| 404 | SKU chưa tồn tại |
| 409 | Giảm quá tồn, vượt int32, tồn dữ liệu cũ sai, payload khác với request đã dùng, hoặc xung đột cập nhật |
| 422 | Quantity không phải số nguyên, receipt <=0, adjustment=0, trường giả mạo, ngày không kèm múi giờ hoặc from >= to |
| 503 | Thiếu indexes, MongoDB chưa sẵn sàng hoặc không hỗ trợ transaction |

Tạo movement chỉ qua transaction; lỗi database không được đổi thành thành công. Không thay stock bằng giá trị tuyệt đối nhận từ client.

## Kiểm thử

```powershell
# Logic service, contract route/model, không cần MongoDB/socket event loop:
.\.venv\Scripts\python.exe -m unittest tests.test_inventory_api.InventoryServiceTests tests.test_inventory_api.InventoryRouteContractTests tests.test_inventory_model.InventoryModelTests -v

# Thử toàn bộ HTTP ASGI + transaction (Mongo tests chỉ bật khi đã đặt TEST_MONGODB_URI):
.\.venv\Scripts\python.exe -m unittest tests.test_inventory_api tests.test_inventory_model -v
```

Integration tests tạo database `inventory_api_test_<uuid>` riêng và xóa đúng database đó khi xong; kiểm tra nhập đồng thời cùng request, giảm đồng thời không âm và validator gây rollback. URI test phải trỏ tới môi trường cho phép tạo database test và transaction. Không ghi URI thật vào tài liệu/log/commit.

Môi trường agent hiện bị kẹt khi Python tạo event loop Windows tại socketpair; vì vậy HTTP ASGI và Mongo transaction tests phải chạy lại ở máy phát triển. Không dùng kết quả test double làm bằng chứng transaction thật.

## Giới hạn phạm vi

Chưa có giao diện kho (TV1-04). Chưa sửa form/PUT sản phẩm để ngăn ghi đè stock, chưa ghi movement khi tạo sản phẩm, mua hoặc hủy đơn (TV1-03). Vì vậy ledger hiện chỉ đầy đủ cho nhập/điều chỉnh qua API mới; chưa thể coi là lịch sử toàn kho hoàn chỉnh. Chưa tạo số dư đầu kỳ cho dữ liệu cũ.
