# TV1-01 — Model biến động kho

> Cập nhật 15/12/2026: API và tích hợp mua/hủy, giao diện kho, migration ngày đã được bổ sung sau mốc tài liệu này. Trạng thái hiện tại và giới hạn nghiệm thu nằm trong [bàn giao TV1-03 đến TV1-07](TV1_03_07_BAN_GIAO.md). Nội dung dưới mô tả phạm vi tại thời điểm TV1-01/02.

## Phạm vi bàn giao

Thiết kế collection `inventory_movements`, model Pydantic, helper tạo document/so sánh retry, MongoDB validator và indexes. Chưa có API nhập/điều chỉnh, chưa thay đổi stock, chưa ghi lịch sử vào luồng mua/hủy hiện tại. Các phần đó thuộc TV1-02/03. Không tự tạo số dư đầu kỳ cho dữ liệu cũ trong task này.

## Cấu trúc document

| Trường | Kiểu lưu MongoDB | Quy tắc |
|---|---|---|
| movement_id | string | `IM_` + UUID hex 32 ký tự, sinh tại server, unique |
| sku | string | 1–64 ký tự chữ/số/gạch dưới/gạch ngang; tham chiếu products.sku |
| quantity_delta | int32 | Khác 0; trong khoảng -2147483647 đến 2147483647 |
| movement_type | string enum | opening, receipt, adjustment, sale, cancellation |
| actor_id | string | 1–100 ký tự; lấy từ user đã xác thực; migration dùng định danh riêng như system:migration |
| reason | string | 1–500 ký tự, không chỉ khoảng trắng |
| request_id | string | 8–100 ký tự chữ/số/gạch dưới/gạch ngang; giữ nguyên khi retry |
| order_code | string hoặc null | Bắt buộc có giá trị cho sale/cancellation; các loại khác là null |
| created_at | BSON Date | Server sinh UTC; model chỉ nhận datetime có múi giờ và chuẩn hóa UTC |

Lưu bằng `model_dump(mode='python')`, không dùng JSON dump khi ghi MongoDB. MongoDB lưu Date theo thời điểm UTC; JSON trả về UI có thể serialize thành ISO. `actor_id`, `movement_id`, `created_at` là dữ liệu nội bộ, không phải trường được tin cậy từ body client.

## Ý nghĩa và hướng biến động

| Loại | Delta | Nguồn nghiệp vụ |
|---|---|---|
| opening | > 0 | Tồn ban đầu lúc tạo SKU hoặc số dư chuyển đổi có kiểm soát |
| receipt | > 0 | Nhập thêm hàng |
| adjustment | > 0 hoặc < 0 | Điều chỉnh kiểm kê, bắt buộc lý do |
| sale | < 0 | Trừ tồn khi tạo đơn thành công |
| cancellation | > 0 | Hoàn đúng lượng đã trừ khi hủy đơn |

SKU có tồn ban đầu bằng 0 không tạo movement 0. Không cho opening thứ hai: nhập thêm dùng receipt. Không tái sử dụng SKU đã xóa cho sản phẩm khác vì sẽ làm sai tham chiếu lịch sử. Sự kiện sale/cancellation giả định mỗi đơn chỉ có một dòng cho mỗi SKU; luồng đặt hàng hiện tại đã gộp SKU. Hoàn hàng từng phần chưa nằm trong phạm vi này.

## Indexes và retry

| Index | Mục đích |
|---|---|
| unique movement_id | Định danh mỗi dòng |
| unique (actor_id, request_id, sku, movement_type) | Một thao tác nhiều SKU có một dòng mỗi SKU/loại; chống gửi lại |
| unique (actor_id, request_id), partial receipt/adjustment | Bổ sung TV1-02: một request thủ công chỉ dành cho một SKU/loại |
| unique (order_code, sku), partial movement_type=sale | Một lần trừ hàng cho cùng SKU/đơn dù actor hoặc request đổi |
| unique (order_code, sku), partial movement_type=cancellation | Một lần hoàn hàng cho cùng SKU/đơn |
| unique sku, partial movement_type=opening | Một số dư đầu kỳ cho mỗi SKU |
| (sku, created_at desc, movement_id asc) | Lịch sử theo SKU, thứ tự ổn định khi trùng thời gian |
| (created_at desc, movement_id asc) | Lịch sử toàn kho theo thời gian |

Index là tập ứng viên theo nghiệp vụ; đo explain ở task benchmark trước khi thêm index theo loại hoặc tối ưu tiếp. Không có TTL: lịch sử kho không tự hết hạn.

Quy trình cho TV1-02: chuẩn hóa request → tìm theo key → so sánh payload → nếu giống trả kết quả đã lưu; nếu khác trả 409. Helper `same_movement_payload` so sánh cả delta, reason, order_code và key, bỏ qua ID/thời gian sinh mới. `DuplicateKeyError` không tự được coi là thành công: phải đọc bản ghi và kiểm tra lại. Sale/cancellation còn cần tra theo order_code + sku + type khi xung đột business index. Với batch, caller phải xác minh toàn bộ tập SKU/request; index từng dòng không thay thế kiểm tra batch.

## Toàn vẹn và transaction ở bước tiếp theo

- Model kiểm tra kiểu, dấu delta và liên kết mã đơn. MongoDB validator chặn cả ghi trực tiếp sai cấu trúc/dấu/ngày; collection mới dùng strict/error.
- Validator không kiểm tra được SKU/user/đơn có tồn tại, stock không âm sau cập nhật, hoặc cancellation khớp sale. Dịch vụ TV1-02/03 phải xác thực và xử lý trong transaction.
- Cập nhật stock bằng điều kiện tồn phù hợp + `$inc`, ghi movement trong cùng transaction. Ghi movement thất bại phải rollback stock. Không dùng helper hiện tại để ghi rời ngoài transaction.
- Ledger có quy ước append-only, không cung cấp API sửa/xóa. Sửa sai bằng một movement adjustment bù trừ có lý do. Validator không tự ngăn người có quyền database update/delete; phân quyền vận hành phải kiểm soát điều này.
- Tồn cũ chưa có ledger: chỉ lập số dư tại thời điểm chuyển đổi, có kế hoạch dừng/đồng bộ ghi và đối chiếu; không lấy lịch sử đơn cũ cộng trừ để dựng lịch sử giả.
- Stock trước/sau chưa lưu trong model để tránh thêm dữ liệu suy diễn phải đồng bộ. Kết quả API và cách phục hồi response retry chốt ở TV1-02.

## Áp dụng schema và kiểm thử

Tại thư mục `backend`:

```powershell
# Áp dụng validators/indexes qua script hiện có, không nạp thêm seed:
.\.venv\Scripts\python.exe database\schema_validation.py

# Logic model/helper và đăng ký schema, không cần MongoDB:
.\.venv\Scripts\python.exe -m unittest tests.test_inventory_model.InventoryModelTests -v

# Test validator/index thật khi đã đặt TEST_MONGODB_URI của môi trường test:
.\.venv\Scripts\python.exe -m unittest tests.test_inventory_model.InventorySchemaMongoTests -v
```

Script schema hiện có áp dụng các collection của dự án, không chỉ ledger. Tạo unique indexes trên collection ledger đã có dữ liệu có thể thất bại nếu dữ liệu cũ trùng; rà soát trước, không tự xóa dữ liệu/index để ép thành công.

Integration tests tạo database `inventory_model_test_<uuid>` riêng và xóa đúng database đó sau test. Không dùng URI kèm mật khẩu trong commit/log. Chạy mock/unit tests không thay cho kiểm thử validator/index trên MongoDB thật hoặc transaction. Schema được tích hợp vào setup; backend startup hiện chưa tự tạo toàn bộ schema/index ledger, cần chạy lệnh setup trước API kho ở task sau.
