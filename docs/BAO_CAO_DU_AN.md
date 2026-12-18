# Báo cáo thiết kế PC Builder NoSQL

## Phạm vi và kết quả

Hệ thống bán linh kiện và xây dựng cấu hình PC dùng Next.js, FastAPI và MongoDB. Báo cáo trình bày lựa chọn mô hình dữ liệu, luồng đặt hàng, thống kê doanh thu và phương pháp đo index. Số liệu hiệu năng chỉ được công nhận khi có kết quả chạy thực tế; không suy diễn thời gian truy vấn từ code.

## Mô hình collection

| Collection | Dữ liệu nhúng | Lý do |
| --- | --- | --- |
| products | category, brand, specs, images | Đọc một sản phẩm và thuộc tính theo loại trong một document |
| users | cart gồm SKU và số lượng | Cập nhật giỏ hàng theo tài khoản, giới hạn kích thước giỏ |
| orders | items snapshot, shipping_address, dates | Giữ lịch sử mua dù tên, giá hoặc danh mục sản phẩm thay đổi |
| pc_builds | components snapshot | Cấu hình chia sẻ có dữ liệu linh kiện tại thời điểm lưu |
| locations | districts chứa wards | Chọn địa chỉ ba cấp với một truy vấn |
| inventory_movements | Mỗi document là một biến động, tham chiếu SKU/đơn/người thực hiện | Lịch sử tăng liên tục được tách riêng, không làm phình product |

## Denormalization và snapshot

Tên danh mục và thương hiệu được nhúng vào products, giảm các lần đọc bổ sung khi hiển thị danh sách. Khi đổi tên thương hiệu trên toàn hệ thống, ứng dụng phải chủ động cập nhật các bản sao liên quan; đây là chi phí của denormalization.

Mỗi order item giữ SKU, product_id, name, unit_price, quantity và category ở thời điểm mua. Doanh thu theo danh mục lấy từ snapshot này, không tra ngược danh mục hiện tại. Đơn cũ chưa lưu category được nhóm vào “Chưa phân loại (đơn cũ)” để không gán sai lịch sử.

Giỏ hàng chỉ tham chiếu SKU, không tin giá từ client. Khi đặt hàng, server kiểm tra tồn kho, giá và địa chỉ rồi mới tạo snapshot. Giá thay đổi so với expected_total trả lỗi để khách xác nhận lại.

## Embedding và referencing

| Tiêu chí | Embedding | Referencing |
| --- | --- | --- |
| Đọc dữ liệu cùng nhau | Một document chứa dữ liệu liên quan | Thường cần đọc bổ sung |
| Cập nhật dữ liệu dùng chung | Có thể cần cập nhật nhiều bản sao | Đổi tại nguồn dùng chung |
| Lịch sử giá và tên | Snapshot độc lập phù hợp đơn hàng | Dữ liệu hiện tại có thể khác lúc mua |
| Kích thước | Cần giới hạn mảng, tránh document quá lớn | Phù hợp dữ liệu liên quan tăng không giới hạn |

Hệ thống kết hợp hai cách: users.cart tham chiếu SKU, orders.items nhúng snapshot. Không nhúng mọi đơn hàng vào user vì số đơn có thể tăng không giới hạn; orders giữ user_id và có index phục vụ truy vấn lịch sử.

## Toàn vẹn và transaction

Đặt hàng dùng session.with_transaction với readConcern snapshot và writeConcern majority. Trong cùng transaction: kiểm tra giỏ, kiểm tra địa chỉ, đọc giá, trừ kho có điều kiện stock >= quantity, ghi order snapshot và cập nhật giỏ. Lỗi ghi đơn khiến các thay đổi trong transaction bị rollback. Unique index user_id + request_id chống tạo hai đơn cho cùng yêu cầu gửi lại.

Quản trị chỉ chuyển Chờ xác nhận sang Đang giao hoặc Đã hủy; Đang giao sang Đã giao hoặc Đã hủy. Đơn đã giao và đã hủy là trạng thái cuối. Hủy đơn hoàn kho trong cùng transaction; gửi lại cùng trạng thái không hoàn kho lần hai. Đơn COD khi giao được ghi nhận đã thanh toán. Chuyển khoản chưa có tích hợp ngân hàng nên không tự xác nhận thanh toán.

## Ba pipeline doanh thu

1. Theo tháng: match đơn đã giao và khoảng dates.created_at BSON Date theo năm/múi giờ Việt Nam, unwind items, group theo tháng và sum quantity × unit_price, sort tăng dần. API điền tháng không có đơn bằng 0.
2. Top 10: match đơn đã giao, unwind items, group theo SKU, sum số lượng và doanh thu snapshot, sort theo số lượng giảm dần, limit 10.
3. Theo danh mục: match đơn đã giao, unwind items, group theo category.name snapshot, sum doanh thu và số lượng, sort theo doanh thu giảm dần.

Đơn mới trong KPI được định nghĩa là đơn đang Chờ xác nhận. Tổng đơn bao gồm mọi trạng thái. Doanh thu và lượt bán chỉ tính Đã giao. Biểu đồ tháng lọc theo năm; tỷ trọng danh mục và top 10 tính toàn thời gian. Các định nghĩa này được hiển thị trên dashboard.

## Index và phép đo executionStats

### Index theo truy vấn

- **Wildcard `specs.$**`** hỗ trợ lọc trên các trường thông số thay đổi theo loại linh kiện. Ví dụ, truy vấn `specs.socket = AM5` có thể dùng wildcard để tìm đúng socket. Khi truy vấn còn sắp xếp theo `sku`, wildcard không cấp thứ tự đó. Trong phép đo, planner vẫn chọn index SKU và tránh bước sort, còn ép wildcard giảm lượt đọc document nhưng cần stage `SORT`. [MongoDB về giới hạn của wildcard index](https://www.mongodb.com/docs/v8.0/core/indexes/index-types/index-wildcard/reference/restrictions/)
- **Compound `{ "category.id": 1, price: 1, sku: 1 }`** là ứng viên cho truy vấn cố định theo danh mục, khoảng giá rồi sắp xếp `price, sku`. `category.id` là điều kiện bằng, `price` vừa giới hạn khoảng vừa đứng đầu thứ tự sắp xếp, `sku` phân định khi trùng giá. Phép đo chỉ trả `sku` và bỏ `_id`, nên index chứa đủ dữ liệu cho truy vấn. API trả sản phẩm đầy đủ vẫn có thể phải đọc document. [MongoDB về thứ tự khóa compound](https://www.mongodb.com/docs/v8.0/tutorial/equality-sort-range-guideline/) · [Cách đọc truy vấn được index bao phủ](https://www.mongodb.com/docs/v8.0/reference/explain-results/)
- **Facets nhiều nhóm và text search.** Pipeline chỉ đưa điều kiện chung như danh mục, giá và text lên trước `$facet`. Nhánh đếm từng nhóm bỏ lựa chọn của chính nhóm đó nên không thể đẩy toàn bộ lựa chọn lên `$match` đầu pipeline. Với `$text`, MongoDB chọn text index trên tên, tên hãng, mô tả và SKU. Cấu hình ép index bị bỏ qua ở ca text vì `$text` không hỗ trợ `hint()`. [Hợp đồng facets](API_FACETS.md) · [MongoDB về `$text`](https://www.mongodb.com/docs/v8.0/reference/operator/query/text/)

### Kết quả đo trước và sau

Kết quả lưu ngày 14/12/2026, chạy trên MongoDB 8.0.38 standalone cục bộ với 100.000 sản phẩm và 100.000 đơn tổng hợp. Seed lần lượt là `20261214` và `20261215`. Mỗi cấu hình có 3 lượt làm nóng và 20 lượt đo. Mỗi nhóm giữ nguyên query và dữ liệu rồi thêm một index ứng viên. Tool đối chiếu ID theo thứ tự, tổng kết quả và từng bucket facets. Bảng dưới dùng trung vị của 20 lượt. [Báo cáo HTML](index-benchmark.html) · [Pipeline, winningPlan và số liệu gốc](index-benchmark.json)

| Query và cấu hình so sánh | Index trước → sau | `nReturned` | Document đọc trước → sau | Khóa đọc trước → sau | Explain ms trước → sau | Wall ms trước → sau |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Socket AM5, planner tự chọn | `idx_unique_sku` → `idx_unique_sku` | 3.304 | 100.000 → 100.000 | 100.000 → 100.000 | 245 → 265 | 236,120 → 251,029 |
| Socket AM5, ép wildcard ở pha sau | `idx_unique_sku` → `idx_wildcard_specs` | 3.304 | 100.000 → 3.304 | 100.000 → 3.304 | 245 → 11 | 236,120 → 14,889 |
| Danh mục + khoảng giá + sắp xếp | `idx_category_price` → `idx_bench_category_price_sku` | 24 | 3.179 → 0 | 3.179 → 48 | 10 → 0 | 10,534 → 0,839 |
| Facets nhiều nhóm, ép ứng viên ở pha sau | `idx_category_price` → `idx_bench_category_price_sku` | 3.179 | 3.179 → 3.179 | 3.179 → 3.179 | 31 → 30 | 31,712 → 31,377 |
| Facets với `$text`, planner tự chọn | `idx_text_name_brand_desc` → `idx_text_name_brand_desc` | 577 | 40.232 → 40.232 | 20.116 → 20.116 | 89 → 87 | 88,303 → 89,900 |
| Lịch sử đơn theo user + ngày, bộ đo tổng hợp | `idx_user_orders` → `idx_bench_user_date_code` | 24 | 845 → 0 | 845 → 48 | 5 → 0 | 3,288 → 0,655 |

Ca danh mục chạy với `category.id = LSP02`, giá từ 1.750.000 đến 4.500.000 đồng, `sort({price: 1, sku: 1})`, `skip(24)`, `limit(24)`. Trước khi thêm ứng viên, plan dùng `IXSCAN`, `FETCH` và `SORT`. Sau khi thêm, plan dùng `IXSCAN` và `PROJECTION_COVERED`, đọc 48 khóa để bỏ 24 và trả đúng 24 SKU. Hai ca facets vẫn phải lấy document cho pipeline. `nReturned` của chúng là số dòng cursor đưa vào pipeline. Kết quả API tương ứng là `total` 192 với 24 item trên trang, và `total` 38 với 14 item trên trang khi có text. [Chi tiết từng ca](index-benchmark.json)

**Kết luận.** Compound là ứng viên đáng thử cho truy vấn danh mục và giá có cùng projection và sort. Wildcard hữu ích cho truy vấn specs linh hoạt, nhưng cần đọc `winningPlan` trước khi kết luận planner sẽ chọn nó. Phép đo chưa cho thấy giảm số document phải đọc với facets. `executionTimeMillis = 0` phản ánh độ phân giải hiển thị. Kết quả không đo cache lạnh, HTTP, Atlas hay toàn bộ tải thực tế. Ca lịch sử đơn dùng BSON Date tổng hợp và chỉ đo nhánh `user_id`. Cần đo lại sau TV1-05 với query thực và nhánh đơn cũ theo email. [Phương pháp và giới hạn đo](index-benchmark.html)

### Chi phí ghi và dung lượng

Mỗi index thêm lưu cấu trúc riêng trên đĩa. Khi chèn, xóa hoặc cập nhật trường đã đánh index, MongoDB còn phải duy trì các khóa tương ứng. Wildcard có phạm vi rộng trong `specs`, nên số khóa có thể tăng theo số trường thông số. Compound giới hạn vào các trường chỉ định, nhưng vẫn có chi phí duy trì. Lần đo này chỉ đo đọc. Trước khi chọn index triển khai, so sánh `indexSizes` và độ trễ p50/p95 của cùng một tập ghi trên hai cấu hình trong database thử nghiệm. [MongoDB về chi phí index](https://www.mongodb.com/docs/v8.0/faq/indexes/) · [MongoDB về hiệu năng ghi](https://www.mongodb.com/docs/manual/core/write-performance/)

### Tái lập kết quả

Mở PowerShell thứ nhất và chạy một MongoDB standalone riêng trên loopback. Chọn cổng trống khác `27017`. Thư mục dưới đây là thư mục dữ liệu riêng cho benchmark.

```powershell
$benchData = Join-Path ([IO.Path]::GetTempPath()) ('pcbuilder-bench-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $benchData | Out-Null
mongod --dbpath $benchData --bind_ip 127.0.0.1 --port 27028
```

Trong PowerShell thứ hai, từ thư mục `backend`, trỏ biến riêng về đúng cổng vừa mở. Có thể giảm tạm số bản ghi để smoke test, nhưng giữ cấu hình 100.000/100.000 khi đối chiếu bảng.

```powershell
$env:BENCHMARK_MONGODB_URI = 'mongodb://127.0.0.1:27028'
try {
    .\.venv\Scripts\python.exe scripts\benchmark_indexes.py --products 100000 --orders 100000 --output-dir ..\docs
} finally {
    Remove-Item Env:BENCHMARK_MONGODB_URI
}
```

Script tạo và dọn database `tv205_benchmark_*` trên instance thử nghiệm. Lệnh ghi lại [JSON](index-benchmark.json) và [HTML](index-benchmark.html) ở thư mục đầu ra. Dùng thư mục đầu ra khác nếu cần giữ nguyên bộ số liệu đã lưu cùng repo.

## Bảo mật và giao diện

API admin yêu cầu quyền admin tại server; frontend kiểm tra phiên và quyền trước khi hiển thị. Các thao tác ghi kiểm tra Origin. Token lưu cookie HttpOnly, không đưa MongoDB URI vào frontend. Product input kiểm tra số âm, số không hữu hạn và tên khóa specs không hợp lệ. Frontend có skeleton, thông báo lỗi, nút tải lại và toast sau thao tác thành công. Bảng dài có cuộn ngang trên màn hình nhỏ.

## Giới hạn

Chưa có cổng thanh toán hoặc xác minh giao dịch ngân hàng. Xóa sản phẩm không xóa snapshot đơn hàng; cart có SKU đã xóa hiển thị không còn bán. Số liệu đơn cũ không có category snapshot không tự phục hồi được chính xác nên được ghi rõ là chưa phân loại. Merge dev vào main cần review và phê duyệt trước khi thực hiện.


## Bổ sung TV1: lịch sử kho và lựa chọn mô hình

`inventory_movements` là collection thứ sáu, mỗi lần tăng/giảm có SKU, delta, loại, actor_id, request_id, order_code và created_at BSON Date. Không nhúng toàn bộ lịch sử vào products vì mảng này tăng theo số giao dịch. Dữ liệu giỏ và địa chỉ có giới hạn vẫn nhúng trong users; chi tiết đơn là snapshot vì cần đọc chung và giữ lịch sử giá/tên.

```mermaid
flowchart TD
    A["Kiểm tra giỏ, giá, địa chỉ"] --> B["Transaction snapshot / majority"]
    B --> C["Số dư chuyển đổi nếu cần; trừ stock"]
    C --> D["Ghi sale; đơn snapshot; cập nhật giỏ"]
    D --> E{"Mọi bước thành công?"}
    E -->|Có| F["Commit cùng nhau"]
    E -->|Không| G["Rollback toàn bộ"]
```

Tạo sản phẩm có tồn đầu kỳ ghi opening cùng transaction. Hủy đơn hoàn kho, ghi cancellation và trạng thái cùng transaction. Stock chỉ cập nhật bằng nghiệp vụ kho và mua/hủy; API sửa metadata bỏ stock khỏi $set. Unique request chống lặp thao tác thủ công; unique order/SKU theo từng loại chống lặp sale/cancellation. Cần phân biệt retry cùng request với một thao tác mới hợp lệ, và so sánh payload khi request_id bị dùng lại.

SKU đã có đơn/ledger không được xóa cứng. Việc này giữ tham chiếu và tránh mất nơi hoàn kho. Khách chỉ hủy đơn chờ của chính mình; admin có luồng cập nhật trạng thái riêng. Actor của lịch sử lấy từ tài khoản đã xác thực, không lấy từ body client.

### Chuyển đổi dữ liệu và giới hạn

Đơn mới có schema_version=2, ngày là BSON Date UTC. Validator theo phiên bản giữ khả năng chuyển đổi đơn cũ; migration dry-run trước, báo ngày thiếu/không có timezone, sao lưu Extended JSON trước ghi và dùng compare-and-set để không ghi đè thay đổi đồng thời. Fingerprint các trường nghiệp vụ trước/sau kiểm tra số đơn/giá/tổng tiền và các trường khác không bị migration thay đổi. Script khôi phục chỉ thay ngày/phiên bản nếu dữ liệu còn khớp bản đã chuyển.

Sản phẩm cũ có số dư chuyển đổi tại thời điểm bắt đầu theo dõi. Không tạo các biến động trong quá khứ giả định. Nếu có lịch sử TV1-02 trước mốc này, đối chiếu từ inventory_baseline_at, không cộng lặp lịch sử trước mốc. Không có số dư 0; sản phẩm tồn 0 vẫn được đánh marker.

Bản bàn giao source đã có unit/ASGI tests và production build. Transaction thật, kết quả migration trên bản sao, review chéo TV2 và ảnh Atlas phải được bổ sung sau chạy thực tế. Môi trường agent hiện không kết nối được MongoDB; không coi mock rollback là bằng chứng ACID. Chi tiết lệnh, ma trận bàn giao: [TV1-03 đến TV1-07](TV1_03_07_BAN_GIAO.md).
