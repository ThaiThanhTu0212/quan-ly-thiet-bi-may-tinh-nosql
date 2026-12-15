# Kiểm thử và kịch bản demo tuần 3

## Chuẩn bị

1. Cấu hình backend/.env dùng Atlas; frontend/.env.local trỏ API /api/v1. Không đưa secrets vào Git.
2. Tại backend chạy database/seed.py. Để tạo admin mẫu, đặt SEED_ADMIN_PASSWORD trong .env trước khi seed; username admin lấy từ seed_data.json. Không tự nâng quyền từ màn hình đăng ký.
3. Cài dependency frontend bằng npm install, khởi động backend và npm run dev.
4. Chuẩn bị hai tài khoản riêng: customer và admin.

## Ma trận nghiệm thu

| Nhóm | Thao tác | Kết quả |
| --- | --- | --- |
| Auth | Customer mở /admin và gọi API /admin/products | UI từ chối; API trả 403 |
| Auth | Chưa đăng nhập gọi API quản trị | 401 |
| Sản phẩm | Tạo SKU mới và specs có socket, tdp_watt | Lưu đúng kiểu, khách tìm thấy sản phẩm |
| Sản phẩm | Tạo trùng SKU, giá âm, tồn kho thập phân, specs có khóa $ | 409 hoặc 422, dữ liệu không đổi |
| Sản phẩm | Sửa giá, tồn kho và trường specs rồi tải lại | Dữ liệu đúng với server |
| Sản phẩm | Xóa SKU thử nghiệm | Không còn trong danh mục, snapshot cũ vẫn giữ |
| Builder | Chọn CPU/main lệch socket, RAM lệch chuẩn, PSU yếu | Báo xung đột, ngăn thêm toàn bộ |
| Builder | Lưu cấu hình và mở link khi chưa đăng nhập | Xem được cấu hình chia sẻ |
| Giỏ hàng | Thay số lượng rồi tải lại | users.cart giữ số lượng đúng |
| Checkout | Chọn địa chỉ 3 cấp và đặt đơn | Kho giảm, snapshot đúng, giỏ cập nhật |
| Checkout | Gửi lại request_id | Một đơn, chỉ trừ kho một lần |
| Đơn hàng | Chờ xác nhận → Đang giao → Đã giao | Trạng thái đúng; COD chuyển đã thanh toán |
| Đơn hàng | Thử Đã giao → Đã hủy | 409, kho không đổi |
| Hủy | Hủy đơn chờ, gửi lại trạng thái hủy | Kho hoàn đúng một lần |
| Dashboard | Đơn chờ, đơn hủy, đơn đã giao cùng tồn tại | Doanh thu chỉ gồm Đã giao |
| Dashboard | Đổi năm | 12 tháng đúng năm, tháng trống = 0 |
| Snapshot | Đổi tên/giá/danh mục sản phẩm sau khi mua | Đơn và doanh thu lịch sử không đổi |
| Responsive | Màn hình 375px và desktop | Form dùng được, bảng cuộn ngang, biểu đồ vừa khung |
| Lỗi mạng | Ngắt backend rồi mở quản trị | Hiện lỗi và tải lại, không hiện số liệu giả |

## Các lệnh kiểm tra

Trong backend:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:TEST_MONGODB_URI = .\.venv\Scripts\python.exe -c "from app.core.config import settings; print(settings.MONGODB_URI)"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:\TEST_MONGODB_URI
.\.venv\Scripts\python.exe scripts\benchmark_indexes.py
```

Test tích hợp tạo/xóa database week2_test_ riêng; benchmark dùng week3_benchmark_ riêng. Database user cần quyền trên các database thử nghiệm. Không chạy với tài khoản chỉ có readWrite một database cố định.

Trong frontend:

```powershell
npm run build
```

## Bàn giao TV2-06

Kiểm tra ngày 15/12/2026. Phần API dùng mã facets từ PR #7 (commit `0f9c917`, có trong nhánh `feat/query-index-benchmark`) và các ca bổ sung trong [bộ test catalog](../backend/tests/test_catalog_facets.py). Phần UI lấy từ PR #8 (commit `03ab307`), đã bao gồm mã API của PR #7. [Hợp đồng facets và fixture](API_FACETS.md#dataset-và-đối-chiếu) · [PR #7](https://github.com/ThaiThanhTu0212/quan-ly-thiet-bi-may-tinh-nosql/pull/7) · [PR #8](https://github.com/ThaiThanhTu0212/quan-ly-thiet-bi-may-tinh-nosql/pull/8)

### Backend facets

Chạy từ thư mục `backend`. Lần đầu bỏ cả hai biến URI test. Lần sau đặt `CATALOG_TEST_MONGODB_URI` trỏ tới MongoDB 8.0.38 chạy trên loopback với cổng riêng do phiên kiểm thử cấp. Bộ tích hợp tự tạo và xóa database `catalog_test_*` cho từng test.

```powershell
Remove-Item Env:CATALOG_TEST_MONGODB_URI,Env:TEST_MONGODB_URI -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_catalog_facets*.py' -v

# $mongoPort là cổng của tiến trình MongoDB cục bộ dành riêng cho lần kiểm thử.
$env:CATALOG_TEST_MONGODB_URI = "mongodb://127.0.0.1:$mongoPort"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_catalog_facets*.py' -v
Remove-Item Env:CATALOG_TEST_MONGODB_URI
```

| Lần chạy | Kết quả thực tế | Phạm vi |
| --- | --- | --- |
| Không đặt URI test | 5 đạt, 4 bỏ qua | Kiểm tra fixture trong bộ nhớ, cấu trúc pipeline, validation và lỗi driver giả lập 500/503. |
| MongoDB 8.0.38 standalone cục bộ | 9 đạt, 0 bỏ qua | 4 test tích hợp gọi router FastAPI qua ASGI với MongoDB thật, gồm 14 query trên fixture 9 sản phẩm. Các test offline và giả lập vẫn chạy cùng suite. Chưa chạy trên Atlas. |

- Đối chiếu thứ tự SKU, `total`, count từng bucket của cả bốn nhóm và các trường tương thích client cũ. Cùng nhóm dùng OR, khác nhóm dùng AND. Mỗi bucket bỏ điều kiện của nhóm đang đếm và giữ các điều kiện còn lại. Giá trị đang chọn có `count = 0` vẫn hiện.
- Fixture đã có ca kết hợp `$text`, hai cận giá, nhiều thương hiệu và phân trang. Hai SKU cùng giá được xếp theo SKU. Trang vượt phạm vi trả `items=[]` và giữ `total` cùng bucket. Ca tập kết quả rỗng kiểm tra cả tình huống còn bucket của nhóm khác và tình huống toàn bộ bucket rỗng.
- Ca mới so sánh toàn bộ response khi thêm tham số rỗng hoặc trùng của `brand_id`, `socket`, `ram_type`, cả trên truy vấn thường và trên trang 2 của truy vấn có text, giá và nhiều lựa chọn. Test validation cũng xác nhận `capacity_gb` lặp có phần tử rỗng hoặc sai kiểu trả 422 trước khi truy cập MongoDB.

### Typecheck, build và giao diện danh mục

Chạy trên bản sao tạm của PR #8 với Node 24.21.0, npm 11.19.0 và Next.js 14.2.35. `package.json` chưa có script `typecheck`, nên gọi trực tiếp `tsc` qua npm.

| Lệnh từ thư mục `frontend` | Kết quả thực tế |
| --- | --- |
| `npm.cmd exec --offline -- tsc --noEmit --incremental false` | Exit 0, không có lỗi TypeScript. |
| `npm.cmd run build` | Exit 0, sinh đủ 18/18 trang, gồm `/products`. |
| `node .\node_modules\next\dist\bin\next start --hostname 127.0.0.1 --port $webPort`, rồi `node ..\playwright_tv2_06.cjs` | 6 nhóm kiểm tra đạt trên bản build production, dùng Playwright 1.65.2 và Chromium 159.0.8154.6. Tệp chạy Playwright được tạo trong bản sao tạm. |

Trình duyệt gọi API FastAPI cục bộ qua proxy Next.js. API đọc MongoDB cục bộ với fixture 9 sản phẩm và 3 sản phẩm phụ để tạo trang thứ hai. Các ca lỗi dùng Playwright điều khiển phản hồi HTTP ở trình duyệt.

| Kịch bản đã chạy | Kết quả thực tế |
| --- | --- |
| Chọn nhiều hãng, URL và lịch sử điều hướng | Chọn Aster và Beryl tạo hai tham số `brand_id`, cho 6 kết quả. Refresh giữ cả hai lựa chọn. Back/Forward khôi phục lựa chọn và đúng số kết quả. |
| Phân trang và đổi bộ lọc | Từ 12 kết quả, sang trang 2 gửi `skip=9`. Bật lọc Aster bỏ `skip`, về trang đầu và còn 3 kết quả. |
| `count = 0`, kết quả rỗng và mobile | Lựa chọn DDR4 vẫn bật với `count = 0` khi các điều kiện khác loại hết DDR4. Tìm `Nova` trong tổ hợp đó hiện thông báo không có kết quả. Ở viewport 375px, nút bộ lọc mở được và trang không tràn ngang. |
| Phản hồi cũ đến trễ | Giữ request `Nova`, chuyển sang `Orbit` và đợi 7 kết quả. Sau đó cho phản hồi cũ HTTP 200 từ API thật (2 kết quả), hoặc HTTP 503 giả lập, đến dù signal đã bị hủy. UI vẫn giữ 7 kết quả của `Orbit` và không hiện lỗi cũ. |
| Ngắt request phía trình duyệt | Playwright ngắt một request `Nova`. UI báo lỗi kết nối, ẩn danh sách cũ và không hiện thông báo rỗng. Nút **Thử lại** gửi cùng bộ lọc tới API thật và khôi phục 2 kết quả. |
| API trả HTTP 503 | Playwright trả 503 một lần với thông báo lỗi như API. UI hiển thị thông báo và nút **Thử lại**. Lần thử lại gọi API thật, nhận 200 cùng 2 kết quả và xóa lỗi. |

Trong mã UI, mỗi lần đổi truy vấn hoặc thử lại tạo một `AbortController` mới. Khi nhận dữ liệu hoặc lỗi, component chỉ cập nhật trạng thái nếu signal chưa bị hủy và khóa truy vấn vẫn khớp URL. Ca trễ mô phỏng lớp truyền tải vẫn chuyển phản hồi sau khi hủy. Ca HTTP 503 kiểm tra cách UI xử lý lỗi, với lỗi được chèn trong trình duyệt. [ProductCatalog.tsx trên PR #8](https://github.com/ThaiThanhTu0212/quan-ly-thiet-bi-may-tinh-nosql/blob/03ab3073a6d315459ff5832ff9a28525c8657f11/frontend/components/ProductCatalog.tsx)

### Trước và sau khi merge PR #7 và PR #8 vào dev

1. Trước khi merge, đưa các ca test bổ sung vào bản bàn giao TV2-06. Review PR #7 trước vì UI của PR #8 yêu cầu `facets` có đủ bốn nhóm từ API. Kiểm tra cấu hình text index của `products` trong môi trường nghiệm thu theo [schema_validation.py](../backend/database/schema_validation.py). Kiểm tra PR #8 dựa trên API dự kiến triển khai và lưu kết quả kiểm thử theo commit.
2. Sau khi PR #7 vào `dev`, đồng bộ PR #8 với `dev` và đối chiếu lại diff, nhất là nếu PR #7 được squash. Xác nhận diff còn đúng phần UI dự kiến trước khi merge PR #8.
3. Sau khi cả hai vào `dev`, chạy lại bộ backend, typecheck/build và các ca Chromium trên đúng commit của `dev`. Smoke test `GET /api/v1/products` với text, giá, nhiều `brand_id`, `limit` và `skip`, xác nhận đủ `items`, `total`, bốn nhóm `facets` và các trường tương thích. Sau đó mở đúng frontend trỏ về API đó và kiểm tra URL, phân trang, bộ lọc và **Thử lại**. Ghi riêng kết quả Atlas khi chạy với database test được cấp quyền.

Tại thời điểm ghi nhận, PR #7 và #8 còn mở. Kiểm tra trên `dev` sau merge và trên Atlas còn chờ.

### Review chéo TV1

**Chờ PR của TV1** theo trạng thái GitHub ngày 15/12/2026. Đã đối chiếu `git ls-remote --symref origin HEAD 'refs/heads/*' 'refs/pull/*/head'` với danh sách PR GitHub. Các PR đang mở là #7–#10 của TV2, đều trỏ vào `dev`. Các nhánh `feat/admin-analytics` và `feat/customer-account-orders` vẫn ở `ee0ff60`, commit tuần 2 đã có trong `dev`. Chưa thấy PR riêng để nghiệm thu phần kho/retry, các kịch bản admin/customer và migration ngày. [Danh sách PR](https://github.com/ThaiThanhTu0212/quan-ly-thiet-bi-may-tinh-nosql/pulls) · [Nhánh dev đã đối chiếu](https://github.com/ThaiThanhTu0212/quan-ly-thiet-bi-may-tinh-nosql/tree/b67858c37c9e5943b36af06d9f9d65734d0b1a52)

Đọc nền `dev` cho thấy checkout đã dùng `with_transaction` và khóa retry theo `user_id` + `request_id`. Mốc thời gian do luồng đơn hàng ghi vẫn là chuỗi ISO. Analytics có `$convert` và gom tháng theo `Asia/Ho_Chi_Minh`, còn màn hình đơn hàng admin/customer mới đặt locale `vi-VN`, chưa chỉ định múi giờ. Đây là ghi nhận từ mã đang có. Kiểm thử transaction, migration và đối chiếu giờ trên nhánh bàn giao TV1 đang chờ PR.

| Hạng mục chờ review | Thao tác và kết quả cần xác nhận |
| --- | --- |
| Checkout và retry | Gửi lại cùng `request_id` tuần tự và đồng thời với cùng tài khoản. Kiểm tra chỉ có một `order_code`, kho giảm đúng một lần và giỏ thay đổi một lần. Kiểm tra hai tài khoản với cùng mã retry được tách riêng. Thử gián đoạn lúc commit rồi gửi lại request để đối chiếu API với dữ liệu lưu. |
| Kho và rollback | Cho hai khách mua SKU còn một sản phẩm. Kiểm tra chỉ một khách thành công và kho bằng 0. Tạo lỗi sau khi đã cập nhật SKU đầu của đơn nhiều dòng. Đối chiếu trước/sau để xác nhận kho, giỏ và đơn cùng rollback. Đổi giá sau checkout để xác nhận snapshot tên, giá, số lượng và danh mục vẫn đúng. |
| Quyền và chuyển trạng thái | Dùng một admin và hai customer. Kiểm tra khách chỉ đọc được đơn mình sở hữu, gồm cả bản ghi cũ theo email khi thiếu `user_id`. Kiểm tra mã 401/403/404 theo từng quyền. Xác nhận khách chỉ hủy đơn đang chờ, hủy lặp hoặc admin/customer hủy đồng thời chỉ hoàn kho một lần. Kiểm tra admin chuyển trạng thái giao hàng hợp lệ, từ chối chuyển trái phép và cập nhật thanh toán COD khi giao thành công. |
| Migration BSON Date | Chạy chế độ kiểm kê hoặc dry-run trên bản sao thử nghiệm có chuỗi ISO, BSON Date sẵn, null, trường thiếu và chuỗi lỗi. Đối chiếu số bản ghi trước/sau, cách xử lý dữ liệu lỗi, rồi chạy lại để kiểm tra tính lặp an toàn. Xác minh mốc mới ghi xuống MongoDB là BSON Date UTC, API trả thời gian có múi giờ và phân trang giữ thứ tự `dates.created_at` giảm dần, `order_code` tăng dần khi trùng thời điểm. |
| Giờ Việt Nam và biểu đồ | Đặt múi giờ trình duyệt thành UTC rồi kiểm tra cả màn hình đơn hàng admin và customer vẫn hiển thị giờ Việt Nam. Dùng mốc `2025-12-31T17:00:00Z` (00:00 ngày 01/01/2026 tại Việt Nam) và bản ghi ngay trước mốc để kiểm tra chuyển tháng/năm. So doanh thu biểu đồ với đơn đã giao, kiểm tra đơn chờ/hủy bị loại, tháng rỗng bằng 0 và số tiền lấy từ snapshot. |

Khi TV1 mở PR, review diff theo commit bàn giao rồi chạy các test đơn hàng và thống kê hiện có trên một replica set hoặc Atlas dành riêng cho test. Dùng `TEST_MONGODB_URI` trỏ tới môi trường đó và chạy từ `backend`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_week2.py' -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_week3.py' -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_customer_features.py' -v
```

Ba lệnh trên là checklist cho lần review TV1. Chạy thêm test hoặc lệnh migration do PR cung cấp, lưu mã commit, kết quả trước/sau và bằng chứng admin/customer. MongoDB standalone dùng cho TV2-06 chưa xác nhận được hành vi transaction trên replica set.

## Demo bảo vệ khoảng 8 phút

1. Giới thiệu 5 collection và specs đa hình (1 phút).
2. Customer lọc sản phẩm, thử lệch socket rồi chọn cấu hình phù hợp (1 phút).
3. Lưu link chia sẻ, thêm giỏ và đặt hàng địa chỉ 3 cấp (1 phút).
4. Trên Atlas mở order snapshot, đối chiếu giá và kho (1 phút).
5. Admin thêm/sửa specs linh kiện thử nghiệm (1 phút).
6. Chuyển đơn sang Đang giao rồi Đã giao; mở dashboard xem doanh thu (1 phút).
7. Hủy một đơn khác để minh họa hoàn kho một lần (1 phút).
8. Mở kết quả executionStats trước/sau index và giải thích embedding/referencing (1 phút).

## Bàn giao Git

Tạo Pull Request vào dev, nhờ thành viên còn lại review/approve, chạy kiểm thử Atlas và lưu bằng chứng. Chỉ merge dev vào main sau khi đạt nghiệm thu. Không tự động merge trong lúc sửa code.


## Ma trận bổ sung TV1-03 đến TV1-07

| Mã | Thao tác | Kết quả cần đối chiếu | Bằng chứng |
|---|---|---|---|
| K01 | Tạo SKU tồn 10, gửi lại cùng request | 1 product, 1 opening +10 | Logic test + Mongo test tùy chọn |
| K02 | Khách mua 2 rồi gửi lại checkout | Tồn 8, 1 sale -2, snapshot đúng | Domain/ASGI + Mongo test tùy chọn |
| K03 | Khách/admin hủy và retry | Tồn 10, 1 cancellation +2 | Logic + Mongo test hủy đồng thời |
| K04 | Sửa metadata khi có mua đồng thời | Tên/giá sửa được; stock không bị ghi đè | Logic + Mongo race test |
| K05 | PUT stock khác tồn hiện tại | 409, không đổi kho | Logic test; thử Swagger |
| K06 | Lỗi ghi ledger/order sau khi đã trừ kho | Rollback stock/cart/order/ledger | Test double đạt; phải chạy Mongo thật |
| K07 | Xóa SKU có đơn chờ hoặc ledger | 409; SKU chưa dùng/tồn đầu kỳ 0 xóa được | Logic/Mongo test |
| K08 | Nhập thêm/điều chỉnh giảm vượt tồn | Delta đúng; vượt tồn trả 409 | Service/API tests |
| K09 | Tải lại trang khi yêu cầu mất phản hồi | Giữ request_id/payload; retry không tạo dòng mới | Script payload + kiểm thử trình duyệt thật |
| K10 | Lọc SKU/type/from/to/limit/skip | Đếm đúng; khoảng [from,to); UTC/giờ Việt Nam đúng | Route/ASGI; thử UI |
| K11 | Migration mặc định/dữ liệu sai | Dry-run không ghi, báo thiếu/sai timezone | Unit script tests |
| K12 | Apply ngày có backup/CAS | Có JSONL; không ghi đè conflict; fingerprint nghiệp vụ giữ nguyên | Unit script + chạy bản sao Mongo |
| K13 | Restore khi nghiệp vụ đã thay đổi | Báo conflict, không ghi đè dữ liệu mới | Unit restore tests |
| K14 | Ranh giới 00:00 Việt Nam đầu tháng/năm | Nhóm tháng đúng; pipeline lọc BSON Date trước unwind | Unit pipeline + thử dữ liệu Mongo |
| K15 | Customer/chưa login/Origin sai vào API kho | 403/401/403 | ASGI tests |

Lệnh chi tiết và checklist nghiệm thu môi trường thật nằm trong [bàn giao TV1](TV1_03_07_BAN_GIAO.md). Frontend type/build và unit/ASGI có thể xác nhận độc lập; các dòng yêu cầu Mongo thật và ảnh UI chỉ được đánh đạt sau khi có bằng chứng chạy tương ứng. Review facets của TV2 chưa thực hiện vì phần nâng cấp đó chưa có trong source hiện tại.
