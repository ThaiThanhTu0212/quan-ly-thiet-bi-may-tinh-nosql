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
```

Test tích hợp tự tạo và dọn database thử nghiệm. Tài khoản MongoDB cần quyền tạo và xóa các database này. Benchmark chạy trên một instance cục bộ riêng theo [hướng dẫn tái lập](BAO_CAO_DU_AN.md#tái-lập-kết-quả).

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

Tại thời điểm bàn giao TV2-06, PR #7 và #8 còn mở. Kết quả chạy lại sau khi các PR TV2 được merge có trong [ma trận minh chứng TV2-07](#ma-trận-minh-chứng-tv2-07).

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

## Ma trận minh chứng TV2-07

Ngày 15/12/2026, kiểm tra trên `dev` tại [`3355072`](https://github.com/ThaiThanhTu0212/quan-ly-thiet-bi-may-tinh-nosql/commit/33550720780a4da9e5fc31d4e6fe60db5e11e51b), đã tích hợp PR #7–#10. Backend dùng MongoDB replica set 8.0.38 cục bộ và database riêng. Chromium chạy trên build production với 9 sản phẩm fixture và 3 sản phẩm giả lập bổ sung để có trang 2. Ảnh chỉ hiển thị dữ liệu thử nghiệm.

| Hạng mục | Kết quả và bằng chứng |
| --- | --- |
| Backend trên `dev` | 75/75 đạt, 0 bỏ qua khi chạy toàn bộ suite với `TEST_MONGODB_URI` trỏ vào replica set cục bộ. Gồm 14 ca fixture facets, retry đơn, rollback và hai khách mua SKU cuối. |
| Frontend trên `dev` | Typecheck và kiểm tra chọn sản phẩm so sánh đạt. Production build đạt 18/18 trang. |
| Facets trong Chromium | Chọn nhiều hãng, URL/refresh/Back–Forward và quay về trang đầu khi đổi lọc đều đạt. Hai mainboard khớp tổ hợp hãng, socket và RAM, trong khi lựa chọn DDR4 vẫn được giữ với count 0. [Ảnh desktop](evidence/tv2-07/facets-desktop.png) |
| Mobile và lỗi mạng | Bộ lọc mở được ở 375px. Phản hồi 200 hoặc 503 đến trễ không ghi đè truy vấn mới. Khi request bị ngắt hoặc nhận 503 giả lập, UI báo lỗi và nút **Thử lại** khôi phục kết quả qua API thật. [Ảnh mobile](evidence/tv2-07/facets-mobile.png) · [Ảnh lỗi và nút Thử lại](evidence/tv2-07/api-retry.png) |
| Luồng HTTP admin/customer trên `dev` | Customer mua 2 sản phẩm, gửi lại cùng request và nhận cùng mã đơn. Tồn kho **10 → 8 → 10** sau khi mua và hủy, hủy lặp không hoàn kho lần hai. Customer khác không đọc được đơn, customer bị chặn API quản trị. Một đơn COD khác chuyển qua Đang giao → Đã giao, được ghi nhận thanh toán. Doanh thu tổng và doanh thu 12 tháng cộng lại đúng 1.000.000 đồng, lấy từ đơn đã giao. |
| Benchmark index | Số liệu trước/sau, plan được chọn, chế độ tự chọn và ép index, giới hạn phép đo và chi phí ghi/dung lượng. [Phần hiệu năng](BAO_CAO_DU_AN.md#index-và-phép-đo-executionstats) · [HTML benchmark](index-benchmark.html) |
| Bàn giao chung với TV1 | Chờ PR TV1 cho nhập/điều chỉnh kho, sổ biến động và migration BSON Date. Sau tích hợp, chạy lại E2E nhập → mua → hủy, đối chiếu movement và mốc Việt Nam, đồng thời đo lại truy vấn lịch sử đơn theo `user_id` và email cũ. Phần này cùng phép kiểm thử Atlas hiện còn chờ. |

Lệnh backend chạy từ `backend` sau khi đặt `TEST_MONGODB_URI` cho replica set thử nghiệm. Lệnh frontend chạy từ `frontend`.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

```powershell
npm.cmd run test:comparison
npm.cmd exec --offline -- tsc --noEmit --incremental false
npm.cmd run build
```

Phép kiểm tra trực tiếp trong đợt review TV2 phát hiện schema mặc định vẫn nhận CPU có `specs.cores` dạng số lẻ, dù API chặn. Bộ test validator thử schema ứng viên trên collection riêng. Mục này cần được xử lý và kiểm thử lại trên quy trình khởi tạo thật trước khi xác nhận nghiệm thu validator trên dữ liệu chung.

## QA-03. Demo tích hợp Build PC và báo cáo bán hàng

### Chuẩn bị trước khi bấm giờ

1. Checkout `feat/demo-smoke`, có UI-01 và DB-02. Dùng một MongoDB replica set cục bộ hoặc cụm Atlas dành cho demo. Cấu hình `MONGODB_URI` riêng cho môi trường đó và `NEXT_PUBLIC_API_URL` trỏ đến API `/api/v1` của backend đang chạy. Đặt thông tin kết nối và mật khẩu trong môi trường cục bộ.
2. Từ thư mục `backend`, với môi trường Python của dự án đã cài dependencies, tạo một database mới và giữ giá trị `DB_NAME` cho tiến trình backend. Script gọi seed hiện có để nạp schema, index, danh mục và dữ liệu mẫu. Script bổ sung hai tài khoản khách, địa chỉ mặc định cho khách A và hai đơn demo trong ngày.

   ```powershell
   $env:DB_NAME = 'qa03_' + [guid]::NewGuid().ToString('N')
   python database/seed_demo_smoke.py --db $env:DB_NAME
   python -m uvicorn app.main:app --port 8000
   ```

   Script dùng `SEED_ADMIN_PASSWORD`, `DEMO_CUSTOMER_A_PASSWORD` và `DEMO_CUSTOMER_B_PASSWORD` nếu đã đặt. Với biến còn thiếu, script hỏi mật khẩu trong terminal. Ghi lại ngày báo cáo theo giờ Việt Nam mà script in ra. Để chạy lại từ đầu sau khi đã đổi giá hoặc tạo đơn, tạo database mới bằng bước này.

3. Từ thư mục `frontend`, chạy `npm ci` nếu chưa có dependencies, rồi chạy `npm run build` và `npm run start`. Chuẩn bị ba phiên trình duyệt tách biệt đã đăng nhập `qa03_a`, `qa03_b` và `admin`. Thực hiện demo trong ngày ghi ở bước seed để đơn vừa tạo nằm trong kỳ.

### Thao tác và đối chiếu

Lịch trình trình bày dự kiến **5 phút**. Dùng cùng ngày bắt đầu và ngày kết thúc là ngày báo cáo do seed in ra.

| Mốc | Thao tác | Kết quả kỳ vọng |
| --- | --- | --- |
| 0:00–0:50 | Khách A mở `/build-pc`, chọn CPU `SP01` và RAM `SP08`, đặt tên `QA-03 PC demo`, bấm **Lưu và chia sẻ**. | Cấu hình có 2 linh kiện, tổng 5.400.000 đ. |
| 0:50–1:35 | A vào **Tài khoản → Cấu hình của tôi → Mở trong Build PC**. Trong phiên B, mở **Cấu hình của tôi**. | A mở lại đúng CPU và RAM. Danh sách B trống. |
| 1:35–2:30 | A thêm toàn bộ cấu hình vào giỏ, bấm **Tiến hành thanh toán**, dùng địa chỉ demo đã điền và đặt COD. Ghi mã đơn trong **Lịch sử đơn hàng**. | Đơn chờ xác nhận. Snapshot `SP01` 4.300.000 đ và `SP08` 1.100.000 đ, mỗi mã một chiếc. |
| 2:30–3:10 | Admin mở `/admin/orders`, tìm đúng mã vừa ghi, bấm **Đang giao**, rồi **Đã giao**, xác nhận mỗi lần. | Đơn COD chuyển sang **Đã giao** và **Đã thanh toán**. |
| 3:10–4:05 | Admin mở `/admin/products`, tìm `SP01`, sửa giá thành **4.800.000 đ** và lưu. A tải lại danh sách cấu hình và mở lại bản lưu. | Thẻ và đơn giữ 5.400.000 đ. Build PC hiển thị 5.900.000 đ theo giá hiện hành. |
| 4:05–5:00 | Admin mở `/admin`, áp dụng ngày báo cáo, đối chiếu tổng, danh mục và top bán chạy. Sau đó đặt cả hai ngày sang ngày báo cáo cộng 7 ngày. | Kỳ demo có 14.100.000 đ. Kỳ trống có 0 đ và thông báo rỗng cho danh mục lẫn top bán chạy. |

### Bảng mẫu từ lần chạy ngày 18/12/2026

| Mã đơn | Ngày tạo tại Việt Nam | Trạng thái sau demo | Giá snapshot và số lượng | Doanh thu kỳ vọng trong ngày 18/12 |
| --- | --- | --- | --- | ---: |
| `QA03-IN` | 18/12/2026 | Đã giao | `SP03` × 1, 4.200.000 đ; `SP05` × 1, 4.500.000 đ | 8.700.000 đ |
| `DH002` | 02/09/2025 | Đã giao | `SP03` × 1, 4.200.000 đ; `SP05` × 1, 4.500.000 đ | 0 đ |
| `QA03-CANCELLED` | 18/12/2026 | Đã hủy | `SP17` × 1, 1.300.000 đ | 0 đ |
| `DH_2BC663F7C47243588C3F512EEA797CA3` | 18/12/2026 | Đã giao | `SP01` × 1, 4.300.000 đ; `SP08` × 1, 1.100.000 đ | 5.400.000 đ |
| | | | **Tổng doanh thu trong kỳ** | **14.100.000 đ** |

Mã đơn đặt qua UI được sinh mới trong mỗi lần chạy. Trước khi giao đơn đó, tổng trong kỳ là 8.700.000 đ. Sau khi giao và sau khi sửa giá danh mục, tổng là 14.100.000 đ, gồm CPU 8.500.000 đ, Mainboard 4.500.000 đ và RAM 1.100.000 đ. Top bán chạy có `SP01`, `SP03`, `SP05`, `SP08`, mỗi mã bán một chiếc, doanh thu từng mã trùng với giá snapshot tương ứng trong bảng.

### Kết quả thực tế

| Hạng mục | Trạng thái | Kết quả |
| --- | --- | --- |
| Chuẩn bị và chạy lại | Đạt | Seed tạo đủ ba tài khoản demo và các đơn mẫu. Lượt chạy thứ hai dùng database mới. Script từ chối seed lại vào database đã có collection. |
| Lưu, mở lại và cách ly tài khoản | Đạt | A mở đúng `SP01` và `SP08`; B có danh sách trống. Liên kết chia sẻ cũ mở được bằng tài khoản B. |
| Đặt và giao đơn | Đạt | Checkout tạo một đơn COD 5.400.000 đ. Lịch sử hiện mã đơn. Sau khi admin giao đơn, trạng thái là Đã giao, thanh toán là Đã thanh toán và có hai biến động xuất kho. |
| Snapshot sau khi sửa giá | Đạt | Giá `SP01` trong danh mục lên 4.800.000 đ. Thẻ và đơn giữ 5.400.000 đ. Build PC và liên kết chia sẻ cũ hiển thị 5.900.000 đ. |
| Báo cáo theo kỳ | Đạt | Tổng, danh mục và top bán chạy khớp bảng. Kỳ 25/12/2026 hiển thị 0 đ và hai trạng thái rỗng. |
| Banner xác nhận checkout | Chưa đạt | Bản production chuyển tới lịch sử với tham số `placed` và hiển thị đơn vừa tạo. Banner **Đặt hàng thành công** không hiện trong lượt chạy. Khi demo, xác nhận bằng mã đơn trong lịch sử. |
| Build và kiểm thử hồi quy | Đạt | `npm run build`, `npm run test:comparison` và `npm run test:inventory` thành công sau tích hợp. Bộ kiểm thử backend chạy 126 ca thành công cùng replica set tạm. |

Hai lượt Chromium tự động trên MongoDB 8.3.16 replica set cục bộ hoàn thành toàn bộ thao tác trong **3,59 giây** và **3,37 giây**, tính từ lúc mở Build PC sau khi seed và đăng nhập đến khi xác nhận kỳ trống. Kịch bản 5 phút ở trên dành thời gian cho người trình bày đọc và giải thích số liệu. Chưa đo một lượt trình bày thủ công có thuyết minh.

## Demo bảo vệ khoảng 8 phút

Chuẩn bị hai phiên đăng nhập riêng cho admin và customer, một SKU thử nghiệm tồn 10, cùng [báo cáo benchmark](index-benchmark.html) để sẵn ở phần **Danh mục + khoảng giá + sort**. Dùng MongoDB replica set hoặc Atlas thử nghiệm cho luồng mua/hủy.

| Thời lượng | Người trình bày | Thao tác và bằng chứng |
| --- | --- | --- |
| 1 phút | TV1 | Mở mẫu `products.specs`, `users.cart` và `orders.items`. Giải thích embedding, tham chiếu SKU và snapshot giữ tên/giá sau khi đặt hàng. |
| 2 phút | TV2 | Mở `/products`, chọn hai hãng và thêm socket hoặc RAM. Giải thích OR trong cùng nhóm, AND giữa các nhóm và cách một bucket được đếm. Dùng URL, tải lại và chuyển trang để minh họa trạng thái được giữ hoặc đặt lại khi đổi lọc. |
| 1 phút 30 giây | TV1 | Tạo đơn mua 2 sản phẩm, đối chiếu snapshot và tồn từ 10 còn 8. Gửi lại cùng `request_id`, rồi hủy hai lần. Đối chiếu cùng mã đơn và tồn về 10 đúng một lần. |
| 1 phút 30 giây | TV1 | Mở quản trị đơn hàng. Cho đơn COD khác qua Đang giao → Đã giao rồi đối chiếu doanh thu, đơn hủy không được tính. Khi PR kho và ngày đã tích hợp, đối chiếu thêm movement nhập/mua/hủy và giao điểm đổi tháng theo giờ Việt Nam. |
| 2 phút | TV2 | Mở HTML hoặc JSON và đối chiếu category/price trước–sau. Cùng trả 24 SKU, document đọc từ 3.179 xuống 0 và khóa đọc từ 3.179 xuống 48. Chỉ ra `FETCH` và `SORT` ở plan cũ, `PROJECTION_COVERED` ở plan mới. Giải thích vì sao planner có thể không chọn wildcard và vì sao facets chưa giảm lượt đọc document. |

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
