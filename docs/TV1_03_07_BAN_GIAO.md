# Bàn giao TV1-03 đến TV1-07

Ngày cập nhật: 15/12/2026. Phạm vi theo tài liệu phân công hai thành viên. Chỉ triển khai phần TV1; không tự làm API facets, validator specs hoặc benchmark thuộc TV2.

## Trạng thái và bằng chứng

| Task | Phần đã triển khai | Phần cần nghiệm thu môi trường thật |
|---|---|---|
| TV1-03 | Tạo sản phẩm + opening trong transaction; PUT không ghi stock; checkout ghi sale; khách/admin hủy ghi cancellation; chặn xóa SKU đã có đơn/ledger | Transaction, tranh chấp đồng thời trên Atlas/replica set |
| TV1-04 | `/admin/inventory`, tìm sản phẩm/tồn, form nhập/điều chỉnh, giữ mã retry trong sessionStorage theo user, lịch sử có bộ lọc và phân trang; link từ sửa sản phẩm | Thao tác trình duyệt với dữ liệu Atlas, mobile và ảnh demo |
| TV1-05 | BSON Date UTC cho đơn mới; schema_version=2 và validator theo phiên bản; audit/dry-run, backup, migration CAS, script khôi phục ngày; pipeline tháng match trực tiếp | Dry-run/apply trên bản sao database trước khi chuyển dữ liệu chính |
| TV1-06 | Test domain, ASGI API, giới hạn kho, rollback bằng test double; test Mongo thật cho retry/concurrency/rollback/edit-vs-purchase; ma trận demo | Chạy các test có TEST_MONGODB_URI và lưu kết quả thật |
| TV1-07 | Cập nhật README, báo cáo model/transaction/migration, tài liệu kiểm thử và bàn giao | Review chéo với TV2, E2E sau khi tích hợp dev, ảnh và kết quả transaction thật |

Kết quả ghi nhận: 102 bài kiểm thử backend, 78 đạt và 24 bỏ qua vì chưa có TEST_MONGODB_URI; không có lỗi trong tập đã chạy. Frontend production build thành công (19/19 trang), gồm route kho; TypeScript và các script test inventory/comparison đạt. Chi tiết có trong [TV1_TEST_RESULTS.json](TV1_TEST_RESULTS.json). Không coi test double hoặc ASGI trong tiến trình là bằng chứng MongoDB đã commit/rollback thực tế.

## Các quy tắc nghiệp vụ

1. `products.stock` là tồn hiện tại. Mỗi biến động mới có một document `inventory_movements` riêng; `orders.items` vẫn giữ snapshot lúc mua.
2. Tạo sản phẩm nhận `request_id` tùy chọn (frontend luôn gửi mã ổn định trong cùng form). Stock > 0 tạo opening trong cùng transaction; stock=0 không tạo dòng delta=0. Retry cùng SKU, user, mã và payload trả sản phẩm hiện tại, không tạo thêm opening; nội dung khác trả 409.
3. `PUT /admin/products/{sku}` nhận stock tùy chọn để tương thích client cũ: nếu khác tồn hiện tại trả 409, nếu bằng chỉ kiểm tra điều kiện và không `$set` stock. Client mới bỏ stock khi sửa. Sửa tên/giá không ghi đè tồn đã bị trừ bởi khách.
4. Đặt hàng: đọc giỏ/giá/địa chỉ → chuyển đổi số dư nếu cần → trừ stock có điều kiện → ghi sale → ghi order v2 → cập nhật giỏ → commit. Hủy: kiểm tra quyền/trạng thái → hoàn kho → ghi cancellation → đổi trạng thái/ngày hủy → commit. Cả hai dùng snapshot/majority.
5. Đơn đã hủy trả lại trạng thái cũ khi retry, không hoàn thêm. Unique order_code + sku theo từng loại sale/cancellation bảo vệ sự kiện nghiệp vụ. Đơn cũ chưa có sale ledger vẫn được hoàn lượng snapshot đã mua, reason ghi rõ là đơn cũ; không dựng thêm sale trong quá khứ.
6. Không xóa cứng SKU đã xuất hiện trong bất kỳ đơn hoặc lịch sử kho nào, kể cả đơn đã giao/hủy. Đây là chính sách bảo toàn tham chiếu mạnh hơn yêu cầu chặn đơn chờ. SKU chưa từng có đơn/ledger và tồn tạo ban đầu 0 vẫn có thể xóa. Chưa có chức năng ngừng kinh doanh/soft delete.
7. Nếu SKU của đơn cũ đã bị xóa trước khi nâng cấp, hủy trả 409 thay vì im lặng mất hoàn kho. Cần quản trị xử lý dữ liệu cũ trước.

## Số dư chuyển đổi dữ liệu cũ

Sản phẩm mới có `inventory_ledger_version=1` và `inventory_baseline_at`. Với sản phẩm cũ chưa có marker, giao dịch mới đầu tiên tạo opening bằng tồn đang có tại thời điểm đó (nếu >0) và ghi marker trong cùng transaction. Stock=0 chỉ ghi marker. Có thể dùng script baseline để thực hiện tập trung trước khi mở ứng dụng:

```powershell
cd C:\Dev_CSDLPQH\backend
.\.venv\Scripts\python.exe database\schema_validation.py
.\.venv\Scripts\python.exe scripts\baseline_inventory.py
# Sau khi sao lưu products + inventory_movements và tạm dừng ghi:
.\.venv\Scripts\python.exe scripts\baseline_inventory.py --apply --maintenance-ack
```

Script chỉ áp dụng sau khi không có stock cũ sai kiểu/âm/vượt int32; chạy lại bỏ qua sản phẩm đã đánh marker. Không suy luận các lần nhập/xuất trước đây từ đơn cũ. Nếu đã ghi receipt/adjustment trong TV1-02 trước khi triển khai baseline, các dòng đó là lịch sử trước mốc chuyển đổi; đối chiếu tồn từ opening/`inventory_baseline_at` trở đi, không cộng cả lịch sử trước mốc lần nữa. Đây không phải hệ thống kế toán phục dựng đầy đủ quá khứ.

## Migration ngày đơn hàng

Các trường được xử lý: `dates.created_at`, `paid_at`, `estimated_delivery`, `cancelled_at`. Chuỗi phải là ISO datetime có múi giờ. Không tự đoán ngày thiếu hoặc chuỗi không có timezone. BSON Date khi PyMongo decode không kèm timezone được hiểu là UTC, đúng quy ước BSON. Mỗi lần apply ghi `schema_version=2` và giữ nguyên các trường nghiệp vụ.

Validator mới chỉ bắt BSON Date cho document v2; không ép toàn bộ đơn cũ thành date-only khi chưa audit. Script seed mới chuẩn hóa ngày của dữ liệu mẫu trước khi insert; không sửa các bản ghi seed đã tồn tại.

Quy trình đề nghị:

1. Sao lưu database bằng công cụ MongoDB phù hợp quyền của nhóm. Tạo bản sao database riêng để chạy thử; cấu hình DB_NAME trỏ bản sao trong terminal, không sửa URI/mật khẩu vào code.
2. Chạy dry-run mặc định. Báo cáo chỉ gồm số lượng, ID lỗi, tên trường và fingerprint, không in thông tin khách hàng.
3. Sửa thủ công dữ liệu được báo thiếu/sai timezone theo nguồn đúng. Không apply khi còn invalid.
4. Tạm dừng backend/seed và các nguồn ghi. Chạy apply với file backup mới (không ghi đè backup cũ). Backup JSONL Extended JSON chứa đầy đủ đơn và thông tin khách nên nằm trong `.backups/` đã được gitignore.
5. Kiểm tra `updated`, `conflicts`, `remaining_legacy`, `invalid_after`, `business_unchanged` và count. CAS kiểm tra dates/schema_version cũ; bản ghi thay đổi đồng thời bị bỏ qua và báo conflict. Có thể chạy lại với backup mới khi đã giải quyết conflict.
6. Mở lại backend và thử đơn/biểu đồ qua ranh giới tháng/năm theo giờ Việt Nam. API giữ ngày dạng JSON ISO, UI lịch sử hiển thị giờ Việt Nam.

```powershell
# Chỉ thực hiện khi DB_NAME đã trỏ đúng database định kiểm tra:
.\.venv\Scripts\python.exe scripts\migrate_order_dates.py

# Sau khi thử bản sao thành công và đã tạm dừng ghi:
.\.venv\Scripts\python.exe scripts\migrate_order_dates.py --apply --maintenance-ack --backup .backups\orders-before-tv1.jsonl
```

Chỉ có thay đổi `dates`/`schema_version`. Fingerprint chuẩn hóa BSON của tất cả trường còn lại trước/sau dùng để phát hiện thay đổi ngoài phạm vi, không phải số liệu hiệu năng. Script apply không phải transaction toàn database; các bản ghi đã chuyển thành công được giữ nếu có conflict, và lần chạy tiếp theo bỏ qua chúng.

Khôi phục khi cần:

```powershell
.\.venv\Scripts\python.exe scripts\restore_order_dates.py --backup .backups\orders-before-tv1.jsonl
.\.venv\Scripts\python.exe scripts\restore_order_dates.py --backup .backups\orders-before-tv1.jsonl --apply --maintenance-ack
```

Script khôi phục chỉ sửa dates/schema_version khi document hiện tại vẫn khớp bản backup sau chuyển đổi; nếu trạng thái, giỏ, giá hoặc dữ liệu nghiệp vụ khác đã đổi thì báo conflict, không ghi đè. Nó không thay thế quy trình restore toàn database. Sau khi restore về chuỗi, biểu đồ tháng sẽ yêu cầu migration lại.

## Kiểm thử và giới hạn môi trường

```powershell
# Backend, trong thư mục backend:
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Bật kiểm thử thật trên database test được phép tạo/xóa:
# TEST_MONGODB_URI lấy từ cấu hình bảo mật của nhóm, không chép mật khẩu vào Git.
# Sau khi đặt biến trong terminal:
.\.venv\Scripts\python.exe -m unittest tests.test_inventory.InventoryMongoFlowTests tests.test_inventory_api.InventoryTransactionTests tests.test_inventory_model.InventorySchemaMongoTests -v

# Frontend, trong thư mục frontend:
npm run test:inventory
npm run test:comparison
npm run build
```

Các test thật tạo/xóa database riêng có tiền tố `week2_test_`, `inventory_api_test_` hoặc `inventory_model_test_`; không sử dụng tên database ứng dụng để xóa dữ liệu. Có kịch bản mua sản phẩm cuối, hủy hai lần đồng thời, hủy đua với giao hàng, sửa metadata đua với mua, unique indexes, validator v2 và rollback khi ghi ledger/order thất bại.

Môi trường agent không phân giải/kết nối được Atlas (ConfigurationError) và kết nối MongoDB loopback thử nghiệm cũng timeout. Vì vậy chưa có bằng chứng transaction thật, chưa áp migration hoặc baseline lên database chính. Sandbox Windows còn kẹt ở socketpair khi tạo event loop chuẩn; các test ASGI/logic đã được chạy bằng harness event/timer không socket ở scratch, không thay runtime production. Khi chạy trên máy phát triển bình thường, dùng lệnh unittest chuẩn.

## Bàn giao cho TV2 và demo

- API sản phẩm tiếp tục giữ các trường cũ. Không thay API facets hoặc validator specs của TV2. `ProductUpdate` bỏ stock ở client mới; `ProductCreate` nhận request_id cho retry.
- Thời gian order lưu BSON Date và trả ISO; benchmark đơn theo ngày của TV2 cần chạy sau migration. Index mới: orders.items.sku và status + dates.created_at, cần đo explain trước khi kết luận hiệu quả.
- Chưa có implementation/diff facets mới để review chéo; cần TV2 gửi PR rồi chạy E2E trên dev. Chưa merge/push thay người dùng.
- Demo: tạo SKU có 10 hàng → xem opening → mua 2 → tồn 8 và sale -2 → hủy đơn → tồn 10 và cancellation +2 → retry không sinh dòng mới. Thử sửa stock trong PUT (409), giảm vượt kho (409), customer vào API kho (403), xóa SKU có đơn (409).
- Ảnh trình duyệt và ảnh Atlas/Compass cần chụp khi chạy môi trường thật. Không đưa ảnh giả hoặc kết quả test double vào mục bằng chứng Atlas.
