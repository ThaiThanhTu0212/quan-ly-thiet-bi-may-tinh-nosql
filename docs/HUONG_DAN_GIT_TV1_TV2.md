# Lưu TV1, lấy TV2 và tích hợp để demo

## Trạng thái đã kiểm tra

- Nhánh hiện tại: `feat/project-report`, commit `bc165d1`.
- TV1-01 đến TV1-07 còn nhiều file modified/untracked; chưa được commit/push trong phiên agent.
- Agent không fetch được vì `.git/FETCH_HEAD` bị chặn quyền ghi; `git ls-remote` cũng lỗi phân giải github.com. Vì vậy các nhánh `origin/*` đang thấy chỉ là cache cũ, chưa chứng minh TV2 đang ở dev/main hay feat nào.
- Chưa lấy hoặc merge code TV2. Không thể cam kết không có conflict khi chưa đối chiếu hai phiên bản. Push nhánh riêng không ghi đè nhánh TV2; conflict nội dung nếu có sẽ xử lý khi merge.

Thực hiện các lệnh dưới trong PowerShell của bạn, tại `C:\Dev_CSDLPQH`. Không chạy reset --hard, clean, push --force, checkout --ours/--theirs toàn bộ. Không dùng lệnh đổi nhánh main/dev khi đang còn code chưa lưu.

Chạy theo từng bước; nếu một lệnh lỗi, dừng để xử lý trước khi chạy lệnh kế tiếp. Lỗi quyền `.git` phía trên là giới hạn phiên agent, không phải kết luận thư mục Git trên tài khoản Windows của bạn bị hỏng; không cần đổi quyền hay chạy Administrator chỉ để làm theo hướng dẫn.

## 1. Xác nhận code TV2 nằm ở đâu

Fetch chỉ cập nhật thông tin remote, chưa thay file làm việc nên có thể chạy trước khi commit:

```powershell
cd C:\Dev_CSDLPQH
git status --short --branch
git fetch origin --prune
git branch -r
```

Hỏi/xem PR của TV2 để xác nhận nhánh đã push. Nếu đã merge vào dev, dùng dev. Nếu chỉ mới push feature, dùng tên feature đó. Không mặc định main/dev đã chứa TV2. Nếu fetch lỗi, dừng bước xác nhận; không dựa vào log origin cũ để kết luận.

```powershell
$nhanhTV2 = Read-Host 'Nhap ten nhanh TV2 (khong co origin/), vi du dev'
git rev-parse --verify "origin/${nhanhTV2}^{commit}"
git log -5 --oneline "origin/$nhanhTV2"
```

Chỉ tiếp tục nếu verify thành công và log/PR đúng code TV2. Biến `$nhanhTV2` dùng lại trong cùng terminal ở bước 5.

## 2. Nhánh 1 — Backend TV1

Đây là nhánh mới từ HEAD hiện tại để mang theo thay đổi đang làm; không bắt đầu từ dev cũ. Nếu tên nhánh đã tồn tại, kiểm tra `git branch -vv` rồi dùng đúng nhánh đã có thay vì tạo tên ngẫu nhiên hoặc xóa nhánh cũ.

```powershell
git switch -c feat/tv1-inventory-core
git add -- .gitignore backend/app/main.py backend/app/models/order.py backend/app/models/inventory.py
git add -- backend/app/routers/admin.py backend/app/routers/analytics.py backend/app/routers/orders.py backend/app/routers/inventory.py
git add -- backend/app/services/inventory.py backend/app/services/order_dates.py backend/database/schema_validation.py backend/database/inventory_schema.py backend/database/order_schema.py backend/database/seed.py
git add -- backend/scripts/baseline_inventory.py backend/scripts/migrate_order_dates.py backend/scripts/restore_order_dates.py
git add -- backend/tests/inventory_memory.py backend/tests/test_inventory.py backend/tests/test_inventory_api.py backend/tests/test_inventory_model.py backend/tests/test_customer_features.py backend/tests/test_week2.py backend/tests/test_week3.py
git status --short
git commit -m "feat(inventory): add transactional ledger and order date migration"
git show --stat --oneline HEAD
git push -u origin feat/tv1-inventory-core
```

Backend kho và ngày đang có dependency chung nên đi cùng nhánh core, không tách các file cần nhau sang commit làm code không import được. Frontend/docs vẫn còn unstaged là đúng; chưa merge TV2 khi còn những file này chưa commit.

## 3. Nhánh 2 — Frontend TV1

Tạo từ nhánh core vừa commit, vì UI cần API core. Không chuyển sang dev ở giữa.

```powershell
git switch -c feat/tv1-inventory-admin-ui
git add -- frontend/app/admin/inventory frontend/lib/inventory-api.ts frontend/scripts/test-inventory.cjs
git add -- frontend/app/admin/products/page.tsx frontend/app/admin/layout.tsx frontend/app/admin/orders/page.tsx frontend/app/account/orders/page.tsx frontend/package.json
git status --short
git commit -m "feat(admin): add inventory interface and safe retry workflow"
git show --stat --oneline HEAD
git push -u origin feat/tv1-inventory-admin-ui
```

Nhánh UI chứa commit core do được tạo từ core; đây là dependency có chủ đích. Chưa merge riêng các nhánh này vào main. Chúng lưu công việc theo đợt và phục vụ review.

## 4. Nhánh 3 — Tài liệu và bản tích hợp

```powershell
git switch -c feat/tv1-demo-integration
git add -- README.md docs
git status --short
git commit -m "docs: add TV1 handover and end-to-end demo guide"
git status --short
```

Sau commit này working tree phải sạch. Nếu vẫn có file lạ, xác định chủ sở hữu và lưu đúng phần đó trước khi merge; không xóa hay stage tùy tiện. `.env`, `.env.local`, uploads và `.backups` không được xuất hiện trong commit. Có thể kiểm tra file đang được Git theo dõi bằng:

```powershell
git ls-files -- backend/.env frontend/.env.local
```

Lệnh không được trả hai file môi trường. Không đưa password vào commit message hoặc hướng dẫn demo.

## 5. Gộp code TV2 trên nhánh tích hợp

```powershell
git fetch origin --prune
git log -5 --oneline "origin/$nhanhTV2"
git diff --stat HEAD "origin/$nhanhTV2"
git merge --no-edit "origin/$nhanhTV2"
```

Nếu mở terminal mới, khai báo lại `$nhanhTV2` đúng như bước 1. Chỉ merge vào `feat/tv1-demo-integration`. Lệnh này không push và không sửa main/dev trên GitHub.

### Nếu có conflict

```powershell
git status
git diff --name-only --diff-filter=U
```

Mở từng file trong VS Code và ghép logic. Không chọn Current/Incoming cho toàn bộ file chỉ vì một bên là TV1/TV2.

| File | Logic TV1 cần giữ | Logic TV2 cần giữ |
|---|---|---|
| backend/app/routers/admin.py | ProductCreate/ProductUpdate, stock không ghi đè, opening transaction, delete guard, truyền user vào cập nhật trạng thái | safe_specs/validation đa hình và thay đổi hợp lệ của TV2 |
| backend/database/schema_validation.py | inventory_movements, versioned_order_schema, indexes kho, index đơn | PRODUCT_SCHEMA đa hình và index truy vấn đã đo của TV2 |
| backend/app/main.py | Đăng ký inventory.router và các router hiện có | Các router TV2 mới nếu có |
| backend/app/routers/products.py | Giữ hợp đồng API cũ mà các màn hình đang dùng | Facets và bộ lọc mới của TV2; kiểm tra tương thích ProductListResponse |
| frontend/lib/api.ts | Các API account/orders/builder và Product cũ vẫn dùng được | Kiểu facets/query mới; inventory-api.ts vẫn tách riêng |
| frontend/package.json | test:inventory và các script đang dùng | Dependency/scripts hợp lệ của TV2 |
| README.md; docs | Hướng dẫn kho, migration và giới hạn kiểm thử | Hợp đồng facets, benchmark thật và hướng dẫn TV2 |

Sau khi ghép, xóa marker `<<<<<<<`, `=======`, `>>>>>>>`. Stage từng file đã sửa, ví dụ:

```powershell
git add -- backend/app/routers/admin.py backend/database/schema_validation.py
git diff --name-only --diff-filter=U
git status
```

Chỉ commit khi không còn file U và đã xử lý hết các file conflict thực tế. Không copy ví dụ git add rồi bỏ qua những file còn lại. Nếu package.json/lock cùng conflict: ghép package.json trước, giữ dependency đúng cả hai bên, dùng npm install trong frontend để đồng bộ lock rồi stage cả hai; không xóa dependency của người còn lại.

```powershell
git commit -m "merge: integrate TV2 catalog with TV1 inventory"
```

Nếu cần dừng lần merge này: `git merge --abort` (chỉ khi Git đang báo merge chưa hoàn tất). Code đã commit ở ba bước trước được giữ nguyên. Không dùng abort khi merge đã commit.

## 6. Kiểm thử rồi push nhánh tích hợp

Trong backend, chạy tests. Test Mongo thật chỉ chạy khi TEST_MONGODB_URI đã được cấu hình an toàn cho môi trường test có replica set:

```powershell
cd C:\Dev_CSDLPQH\backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Kiểm tra dependencies frontend bằng lock đã tích hợp; dùng npm ci nếu package.json và package-lock.json khớp. Nếu đang giải quyết dependency/lock, dùng npm install rồi commit lock thay đổi hợp lệ trước:

```powershell
cd C:\Dev_CSDLPQH\frontend
npm ci
npm run test:inventory
npm run test:comparison
npm run build
```

Sau đó thực hiện demo trong file Word. Schema/index và migration cần áp lên bản sao có sao lưu; Git merge không tự đồng bộ database hay file ảnh upload. Không dùng seed thay migration.

```powershell
cd C:\Dev_CSDLPQH
git status --short
git diff --check
git log -5 --oneline
git push -u origin feat/tv1-demo-integration
```

Tạo một PR tích hợp từ `feat/tv1-demo-integration` vào dev để TV2 review. Hai nhánh core/UI là mốc lưu công việc; không đồng thời merge các PR trùng commit. Nếu TV2 chưa merge feature vào dev, nêu rõ PR tích hợp đang mang cả hai phần. Chỉ đưa dev lên main sau nghiệm thu. Nếu repo không dùng dev trên remote, hai thành viên thống nhất base thật trước khi mở PR.

## 7. Khi push bị rejected

- Tên nhánh mới bị trùng hoặc remote có commit mới: fetch, đọc log và merge đúng remote của chính nhánh đó rồi test lại; không force push.
- 403: kiểm tra tài khoản/quyền repo, không đổi origin sang repo khác để chữa lỗi quyền.
- Secret scanning: gỡ secret khỏi commit liên quan, không bỏ qua cảnh báo bằng cách công khai password.
- Git báo merge conflict: xử lý file và commit merge, không tiếp tục pull nhiều lần.

Hướng dẫn này không xác nhận TV2 đã được lấy về. Sau khi bạn chạy được fetch, kết quả `git branch -r` và log đúng nhánh TV2 sẽ cho phép đối chiếu chính xác thay vì dự đoán.
