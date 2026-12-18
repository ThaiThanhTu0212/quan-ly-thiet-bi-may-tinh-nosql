# Hợp đồng API bộ lọc sản phẩm

TV2-01 chốt giao diện cho `GET /api/v1/products`. Router hiện tại truy vấn trực tiếp MongoDB. TV2-02 sẽ bổ sung `facets` và hỗ trợ chọn nhiều giá trị trên endpoint này. TV2-03 dùng cùng hợp đồng khi đồng bộ bộ lọc và phân trang với URL. [Router sản phẩm](../backend/app/routers/products.py) · [Model sản phẩm](../backend/app/models/product.py)

## Request

| Query | Kiểu và mặc định | Điều kiện |
| --- | --- | --- |
| `brand_id` | Chuỗi, lặp được | Khớp mã `brand.id`. |
| `socket` | Chuỗi, lặp được | Khớp `specs.socket`. Ví dụ `socket=AM5&socket=LGA%201700`. |
| `ram_type` | Chuỗi, lặp được | Khớp `specs.ram_type`. |
| `capacity_gb` | Số nguyên dương 64 bit, lặp được | Khớp chính xác `specs.capacity_gb` theo GB. |
| `category_id` | Chuỗi | Khớp `category.id`. |
| `q` | Chuỗi tối đa 120 ký tự | Dùng MongoDB `$text` theo index hiện có trên `name`, `brand.name`, `description`, `sku`. Bỏ khoảng trắng đầu/cuối. Chuỗi rỗng sau khi cắt nghĩa là bỏ điều kiện tìm kiếm. |
| `min_price`, `max_price` | Số hữu hạn, từ 0 | Khoảng giá VND bao gồm hai đầu. Có thể truyền riêng từng cận. Khi có cả hai, `min_price <= max_price`. |
| `vram_min`, `capacity_min`, `wattage_min` | Số nguyên từ 0 | Cận dưới bao gồm ngưỡng lần lượt cho `specs.vram_gb` (GB), `specs.capacity_gb` (GB), `specs.wattage` (W). |
| `spec.<key>` | Giá trị scalar, tối đa 100 ký tự trước khi parse kiểu | Giữ cách cũ. Tên key theo `[a-zA-Z][a-zA-Z0-9_]{0,63}`. Parse JSON nếu có thể, nếu thất bại dùng chuỗi gốc. Chấp nhận chuỗi, boolean, số nguyên 64 bit hoặc số thực hữu hạn. Khi key lặp, lấy giá trị cuối. |
| `sort` | `relevance` mặc định, `newest`, `price_asc`, `price_desc`, `name` | `relevance` có `q` dùng điểm text giảm dần, cùng điểm theo SKU tăng dần. `relevance` thiếu `q` và `newest` dùng `_id` giảm dần. Sort giá hoặc tên dùng SKU tăng dần để phân định khi bằng nhau. |
| `limit`, `skip` | Số nguyên, mặc định `50`, `0` | `1 <= limit <= 100`, `skip >= 0`. |

- Dùng một cặp query cho mỗi giá trị, ví dụ `brand_id=CT01&brand_id=CT02`. Giá trị lặp giống nhau được gộp. Dấu phẩy là một phần của giá trị chuỗi. Dùng tên tham số trong bảng, không thêm hậu tố `[]`. Chuỗi lọc rỗng của `brand_id`, `socket`, `ram_type` được bỏ qua như khi gọi theo dạng một giá trị trước đây. Mã và chuỗi thông số so khớp theo giá trị lưu trong MongoDB.
- Các giá trị trong cùng nhóm kết hợp **OR**. Các nhóm khác nhau kết hợp **AND** với nhau và với điều kiện chung gồm danh mục, tìm kiếm, giá, các cận dưới và các `spec.<key>` ngoài nhóm facet.
- Với `spec.socket`, `spec.ram_type`, `spec.capacity_gb`, giá trị legacy có hiệu lực thuộc nhóm facet tương ứng. Tham số nhóm trực tiếp có giá trị ưu tiên hơn alias. Giữ ưu tiên cũ của `capacity_min` so với `spec.capacity_gb` khi có cả hai. Tham số mới `capacity_gb` có thể đi cùng `capacity_min`, khi đó dung lượng phải thỏa cả tập giá trị chính xác và cận dưới. Alias giữ kiểu sau khi parse theo quy tắc `spec.<key>`. Một lựa chọn qua alias chỉ được thêm vào danh sách bucket khi có kiểu và miền giá trị hợp lệ của nhóm.
- Mỗi lần đổi điều kiện lọc, client đặt `skip=0` hoặc bỏ `skip` trước khi gửi request mới. Nếu UI lưu trang, đặt `page=1` với số trang bắt đầu từ 1 hoặc chỉ số `0` với số trang bắt đầu từ 0. API dùng `skip` độc lập trên mỗi request. Với trang bắt đầu từ 1, `skip=(page-1)*limit`. [Client danh mục](../frontend/components/ProductCatalog.tsx)

## Response 200

| Trường | Kiểu | Ý nghĩa |
| --- | --- | --- |
| `items` | `ProductResponse[]` | Giữ cấu trúc sản phẩm hiện có. Áp dụng toàn bộ bộ lọc, sort, rồi `skip` và `limit`. |
| `total` | Số nguyên | Số sản phẩm thỏa toàn bộ bộ lọc trước phân trang. Trang vượt phạm vi vẫn giữ `total`. |
| `categories`, `brands` | Mảng `{ id, name }` | Giữ danh sách tham chiếu toàn danh mục hiện tại. |
| `spec_options` | Object chứa các mảng `socket`, `ram_type`, `vram_gb`, `capacity_gb` | Giữ danh sách distinct hiện tại theo `category_id` nếu có, phục vụ client cũ. |
| `facets` | Object chứa bốn mảng `brand`, `socket`, `ram_type`, `capacity_gb` | Mỗi bucket có `{ value, label, count }`. Bốn khóa luôn có mặt, kể cả khi một hoặc mọi mảng rỗng. |

Client gửi một giá trị như trước vẫn dùng các trường cũ với cùng ý nghĩa. Các endpoint chi tiết SKU, danh sách danh mục/thương hiệu và Build PC tiếp tục dùng giao diện hiện hành. [Client API](../frontend/lib/api.ts)

| Nhóm | `value` | `label` |
| --- | --- | --- |
| `brand` | Mã `brand.id` dạng chuỗi | `brand.name` theo mã. Dùng mã làm nhãn dự phòng khi thiếu tên. Nếu cùng mã có nhiều tên, dùng tên khác rỗng đầu tiên theo thứ tự chuỗi tăng dần từ danh mục thương hiệu để nhãn ổn định. |
| `socket` | Chuỗi `specs.socket` | Giá trị gốc, ví dụ `LGA 1700`. |
| `ram_type` | Chuỗi `specs.ram_type` | Giá trị gốc, ví dụ `DDR5`. |
| `capacity_gb` | Số nguyên dương | Ví dụ `32 GB`. |

### Quy tắc đếm

1. Với từng nhóm `G`, lấy tập sản phẩm thỏa toàn bộ điều kiện chung và mọi nhóm còn lại. Bỏ toàn bộ lựa chọn của nhóm `G`, kể cả alias `spec.*` đang có hiệu lực của nhóm đó. Khi đếm `capacity_gb`, vẫn áp dụng cận chung `capacity_min`.
2. Đếm mỗi sản phẩm một lần cho giá trị hợp lệ của trường nhóm trên tập đó. `count` là số nguyên không âm. Trường thiếu, null, chuỗi rỗng và giá trị sai kiểu không tạo bucket. Áp dụng cùng quy tắc cho toàn tập trước phân trang.
3. Trả các bucket có `count > 0` cùng mọi giá trị hiện đang chọn có kiểu và miền hợp lệ của nhóm. Thêm lựa chọn đang chọn với `count: 0` khi nó không có bucket dương, kể cả mã thương hiệu chưa có trong danh mục. Mảng được sắp theo `value` tăng dần, so theo mã Unicode cho chuỗi và theo trị số cho dung lượng.
4. `total=0` trả `items=[]`. Các nhóm vẫn được tính riêng. Nếu tập ứng viên của một nhóm rỗng, mảng của nhóm đó chỉ chứa lựa chọn đang chọn với count 0, hoặc `[]` nếu nhóm chưa chọn gì.

## Lỗi

| HTTP | Trường hợp | Body JSON mẫu |
| --- | --- | --- |
| `400 Bad Request` | Query sai định dạng ở tầng phân tích request, nếu request bị từ chối ở tầng này | `{"detail":"Yêu cầu không hợp lệ."}` |
| `422 Unprocessable Entity` | Query đọc được nhưng sai kiểu, giá trị ngoài miền, sort sai, hoặc `min_price > max_price` | `{"detail":"Giá tối thiểu phải nhỏ hơn hoặc bằng giá tối đa."}` |
| `500 Internal Server Error` | Lỗi xử lý ngoài dự kiến, ví dụ pipeline lỗi | `{"detail":"Không thể tải danh sách sản phẩm."}` |
| `503 Service Unavailable` | MongoDB chưa sẵn sàng hoặc hết thời gian chờ kết nối | `{"detail":"MongoDB chưa sẵn sàng. Vui lòng thử lại."}` |

Khi FastAPI trả lỗi kiểm tra từng trường, `detail` có thể là mảng đối tượng với `loc`, `msg`, `type`. Chỉ dùng dữ liệu lỗi an toàn trong body. Loại bỏ giá trị đầu vào thô nếu có thể chứa thông tin nhạy cảm. Stack trace, chi tiết nội bộ của driver và URI kết nối chỉ thuộc phạm vi chẩn đoán nội bộ đã che thông tin nhạy cảm. [Xử lý lỗi hiện tại](../backend/app/main.py)

## Ví dụ request và response

Các response dưới đây dùng toàn bộ fixture ở mục tiếp theo.

### Một giá trị trong một nhóm

```http
GET /api/v1/products?category_id=LSP02&sort=price_asc&brand_id=CT01
```

```json
{
  "total": 2,
  "items": [
    {"sku":"TV2-M01","name":"Orbit Atlas Board","category":{"id":"LSP02","name":"Mainboard"},"brand":{"id":"CT01","name":"Aster"},"price":1000000,"stock":10,"min_stock_alert":5,"images":[],"description":"","specs":{"socket":"AM5","ram_type":"DDR5"},"id":null},
    {"sku":"TV2-M02","name":"Orbit Boreal Board","category":{"id":"LSP02","name":"Mainboard"},"brand":{"id":"CT01","name":"Aster"},"price":1500000,"stock":10,"min_stock_alert":5,"images":[],"description":"","specs":{"socket":"LGA 1700","ram_type":"DDR4"},"id":null}
  ],
  "categories": [{"id":"LSP02","name":"Mainboard"}, {"id":"LSP03","name":"RAM"}],
  "brands": [{"id":"CT01","name":"Aster"}, {"id":"CT02","name":"Beryl"}, {"id":"CT03","name":"Cobalt"}],
  "spec_options": {"socket":["AM4","AM5","LGA 1700"],"ram_type":["DDR4","DDR5"],"vram_gb":[],"capacity_gb":[]},
  "facets": {
    "brand": [{"value":"CT01","label":"Aster","count":2}, {"value":"CT02","label":"Beryl","count":2}, {"value":"CT03","label":"Cobalt","count":2}],
    "socket": [{"value":"AM5","label":"AM5","count":1}, {"value":"LGA 1700","label":"LGA 1700","count":1}],
    "ram_type": [{"value":"DDR4","label":"DDR4","count":1}, {"value":"DDR5","label":"DDR5","count":1}],
    "capacity_gb": []
  }
}
```

### Nhiều giá trị cùng nhóm

```http
GET /api/v1/products?category_id=LSP02&sort=price_asc&brand_id=CT01&brand_id=CT02
```

```json
{
  "total": 4,
  "items": [
    {"sku":"TV2-M01","name":"Orbit Atlas Board","category":{"id":"LSP02","name":"Mainboard"},"brand":{"id":"CT01","name":"Aster"},"price":1000000,"stock":10,"min_stock_alert":5,"images":[],"description":"","specs":{"socket":"AM5","ram_type":"DDR5"},"id":null},
    {"sku":"TV2-M02","name":"Orbit Boreal Board","category":{"id":"LSP02","name":"Mainboard"},"brand":{"id":"CT01","name":"Aster"},"price":1500000,"stock":10,"min_stock_alert":5,"images":[],"description":"","specs":{"socket":"LGA 1700","ram_type":"DDR4"},"id":null},
    {"sku":"TV2-M03","name":"Orbit Cirrus Board","category":{"id":"LSP02","name":"Mainboard"},"brand":{"id":"CT02","name":"Beryl"},"price":1500000,"stock":10,"min_stock_alert":5,"images":[],"description":"","specs":{"socket":"AM5","ram_type":"DDR5"},"id":null},
    {"sku":"TV2-M04","name":"Nova Delta Board","category":{"id":"LSP02","name":"Mainboard"},"brand":{"id":"CT02","name":"Beryl"},"price":1600000,"stock":10,"min_stock_alert":5,"images":[],"description":"","specs":{"socket":"AM4","ram_type":"DDR4"},"id":null}
  ],
  "categories": [{"id":"LSP02","name":"Mainboard"}, {"id":"LSP03","name":"RAM"}],
  "brands": [{"id":"CT01","name":"Aster"}, {"id":"CT02","name":"Beryl"}, {"id":"CT03","name":"Cobalt"}],
  "spec_options": {"socket":["AM4","AM5","LGA 1700"],"ram_type":["DDR4","DDR5"],"vram_gb":[],"capacity_gb":[]},
  "facets": {
    "brand": [{"value":"CT01","label":"Aster","count":2}, {"value":"CT02","label":"Beryl","count":2}, {"value":"CT03","label":"Cobalt","count":2}],
    "socket": [{"value":"AM4","label":"AM4","count":1}, {"value":"AM5","label":"AM5","count":2}, {"value":"LGA 1700","label":"LGA 1700","count":1}],
    "ram_type": [{"value":"DDR4","label":"DDR4","count":2}, {"value":"DDR5","label":"DDR5","count":2}],
    "capacity_gb": []
  }
}
```

### Nhiều nhóm và lựa chọn có count bằng 0

```http
GET /api/v1/products?category_id=LSP02&sort=price_asc&brand_id=CT01&brand_id=CT02&socket=AM5&ram_type=DDR4&ram_type=DDR5
```

```json
{
  "total": 2,
  "items": [
    {"sku":"TV2-M01","name":"Orbit Atlas Board","category":{"id":"LSP02","name":"Mainboard"},"brand":{"id":"CT01","name":"Aster"},"price":1000000,"stock":10,"min_stock_alert":5,"images":[],"description":"","specs":{"socket":"AM5","ram_type":"DDR5"},"id":null},
    {"sku":"TV2-M03","name":"Orbit Cirrus Board","category":{"id":"LSP02","name":"Mainboard"},"brand":{"id":"CT02","name":"Beryl"},"price":1500000,"stock":10,"min_stock_alert":5,"images":[],"description":"","specs":{"socket":"AM5","ram_type":"DDR5"},"id":null}
  ],
  "categories": [{"id":"LSP02","name":"Mainboard"}, {"id":"LSP03","name":"RAM"}],
  "brands": [{"id":"CT01","name":"Aster"}, {"id":"CT02","name":"Beryl"}, {"id":"CT03","name":"Cobalt"}],
  "spec_options": {"socket":["AM4","AM5","LGA 1700"],"ram_type":["DDR4","DDR5"],"vram_gb":[],"capacity_gb":[]},
  "facets": {
    "brand": [{"value":"CT01","label":"Aster","count":1}, {"value":"CT02","label":"Beryl","count":1}],
    "socket": [{"value":"AM4","label":"AM4","count":1}, {"value":"AM5","label":"AM5","count":2}, {"value":"LGA 1700","label":"LGA 1700","count":1}],
    "ram_type": [{"value":"DDR4","label":"DDR4","count":0}, {"value":"DDR5","label":"DDR5","count":2}],
    "capacity_gb": []
  }
}
```

### Không có sản phẩm khớp nhưng vẫn có lựa chọn khả dụng

```http
GET /api/v1/products?category_id=LSP02&sort=price_asc&brand_id=CT01&brand_id=CT03&socket=AM5&ram_type=DDR4
```

```json
{
  "total": 0,
  "items": [],
  "categories": [{"id":"LSP02","name":"Mainboard"}, {"id":"LSP03","name":"RAM"}],
  "brands": [{"id":"CT01","name":"Aster"}, {"id":"CT02","name":"Beryl"}, {"id":"CT03","name":"Cobalt"}],
  "spec_options": {"socket":["AM4","AM5","LGA 1700"],"ram_type":["DDR4","DDR5"],"vram_gb":[],"capacity_gb":[]},
  "facets": {
    "brand": [{"value":"CT01","label":"Aster","count":0}, {"value":"CT03","label":"Cobalt","count":0}],
    "socket": [{"value":"AM5","label":"AM5","count":0}, {"value":"LGA 1700","label":"LGA 1700","count":1}],
    "ram_type": [{"value":"DDR4","label":"DDR4","count":0}, {"value":"DDR5","label":"DDR5","count":1}],
    "capacity_gb": []
  }
}
```

## Dataset và đối chiếu

Fixture chứa chín document sản phẩm theo dạng MongoDB và các ca kiểm thử với query, SKU theo thứ tự trang, total và count kỳ vọng. Các mã và tên hãng là dữ liệu giả lập. Dấu gạch ngang trong bảng document nghĩa là thiếu trường. [Fixture JSON](../backend/tests/fixtures/catalog_facets.json)

| SKU | Danh mục | Hãng | Giá (VND) | Socket | RAM | GB | Từ khóa trong tên |
| --- | --- | --- | ---: | --- | --- | ---: | --- |
| `TV2-M01` | `LSP02` | `CT01` | 1.000.000 | AM5 | DDR5 | — | Orbit |
| `TV2-M02` | `LSP02` | `CT01` | 1.500.000 | LGA 1700 | DDR4 | — | Orbit |
| `TV2-M03` | `LSP02` | `CT02` | 1.500.000 | AM5 | DDR5 | — | Orbit |
| `TV2-M04` | `LSP02` | `CT02` | 1.600.000 | AM4 | DDR4 | — | Nova |
| `TV2-M05` | `LSP02` | `CT03` | 2.500.000 | LGA 1700 | DDR5 | — | Orbit |
| `TV2-M06` | `LSP02` | `CT03` | 1.700.000 | AM5 | — | — | Orbit |
| `TV2-R01` | `LSP03` | `CT01` | 1.500.000 | — | DDR4 | 16 | Orbit |
| `TV2-R02` | `LSP03` | `CT02` | 1.800.000 | — | DDR5 | 32 | Orbit |
| `TV2-R03` | `LSP03` | `CT03` | 2.200.000 | — | DDR5 | 16 | Nova |

Trong bảng kết quả, SKU được viết gọn bằng cách lược tiền tố `TV2-`. Dấu gạch ngang biểu thị mảng rỗng. Trong JSON fixture, `expected.facets` biểu diễn bucket dưới dạng map từ giá trị đến count để tiện đối chiếu, vì vậy key dung lượng là chuỗi JSON. Trên API, `value` của dung lượng là số.

| Ca kiểm thử | SKU trong trang | Total | Brand | Socket | RAM | Capacity (GB) |
| --- | --- | ---: | --- | --- | --- | --- |
| `single` | M01, M02 | 2 | CT01 (2), CT02 (2), CT03 (2) | AM5 (1), LGA 1700 (1) | DDR4 (1), DDR5 (1) | — |
| `or` | M01, M02, M03, M04 | 4 | CT01 (2), CT02 (2), CT03 (2) | AM4 (1), AM5 (2), LGA 1700 (1) | DDR4 (2), DDR5 (2) | — |
| `and_selected_zero` | M01, M03 | 2 | CT01 (1), CT02 (1) | AM4 (1), AM5 (2), LGA 1700 (1) | DDR4 (0), DDR5 (2) | — |
| `no_items` | — | 0 | CT01 (0), CT03 (0) | AM5 (0), LGA 1700 (1) | DDR4 (0), DDR5 (1) | — |
| `no_common_matches` | — | 0 | — | — | — | — |
| `text_price_page_one` | M02 | 2 | CT01 (1), CT02 (1), CT03 (1) | AM5 (1), LGA 1700 (1) | DDR4 (1), DDR5 (1) | — |
| `text_price_page_two` | M03 | 2 | CT01 (1), CT02 (1), CT03 (1) | AM5 (1), LGA 1700 (1) | DDR4 (1), DDR5 (1) | — |
| `text_price_past_end` | — | 2 | CT01 (1), CT02 (1), CT03 (1) | AM5 (1), LGA 1700 (1) | DDR4 (1), DDR5 (1) | — |
| `page_reset_after_filter_change` | M02 | 1 | CT01 (1), CT02 (0) | LGA 1700 (1) | DDR4 (1), DDR5 (1) | — |
| `capacity_exact_with_minimum` | R02 | 1 | CT02 (1) | — | DDR5 (1) | 16 (0), 32 (1) |
| `legacy_spec_alias` | M02 | 1 | CT01 (1) | AM4 (1), LGA 1700 (1) | DDR4 (1), DDR5 (1) | — |
| `legacy_capacity_exact` | R01, R03 | 2 | CT01 (1), CT03 (1) | — | DDR4 (1), DDR5 (1) | 16 (2), 32 (1) |
| `legacy_capacity_minimum_overrides_exact` | R02 | 1 | CT02 (1) | — | DDR5 (1) | 32 (1) |
| `duplicate_selection` | M01, M02 | 2 | CT01 (2), CT02 (2), CT03 (2) | AM5 (1), LGA 1700 (1) | DDR4 (1), DDR5 (1) | — |

- Ca `and_selected_zero` giữ hai hãng và socket AM5 khi đếm RAM. M01 và M03 có DDR5. Vì không có DDR4 trong tập này nên DDR4 vẫn hiện với count 0. Khi tính socket, giữ hai hãng và cả hai chuẩn RAM. M04 đóng góp AM4, M01 và M03 đóng góp AM5, M02 đóng góp LGA 1700.
- Ca `no_items` có `total=0`. Bỏ điều kiện socket để đếm nhóm socket cho hai hãng đang chọn với DDR4 thì M02 đóng góp LGA 1700. Bỏ điều kiện RAM thì M01 đóng góp DDR5, còn M06 thiếu trường RAM nên không tạo bucket RAM.
- Hai trang `text_price_page_*` dùng `q=Orbit`, giá từ 1.500.000 đến 1.700.000, CT01 hoặc CT02 và `limit=1`. M04 nằm trong khoảng giá nhưng có tên Nova. M02 và M03 cùng giá nên SKU xác định thứ tự. Khi bỏ điều kiện hãng, M06 nằm đúng cận trên và đóng góp CT03. Đổi thêm `ram_type=DDR4` từ trang có `skip=1` thì request tiếp theo gửi `skip=0` và nhận M02.
- Ca `capacity_exact_with_minimum` chọn 16 GB hoặc 32 GB và DDR5. Ngưỡng 17 GB vẫn giới hạn ứng viên khi tính facet dung lượng. R02 đóng góp 32 GB, lựa chọn 16 GB vẫn có mặt với count 0.

Chạy kiểm tra fixture offline từ thư mục gốc. Test đối chiếu kết quả kỳ vọng bằng các tập SKU trong bộ nhớ và xác nhận query mẫu reset về trang đầu. [Kiểm tra fixture](../backend/tests/test_catalog_facets_fixture.py)

```bash
python -m unittest discover -s backend/tests -p test_catalog_facets_fixture.py
```

Khi làm TV2-06, nạp riêng mảng `products` vào collection `products` của một database test mới, tạo text index sản phẩm cùng cấu hình hiện hành, rồi chạy các query trong fixture qua API test trỏ vào database đó. So sánh SKU theo thứ tự, `total` và bucket theo nhóm. Bộ kiểm tra TV2-01 chạy hoàn toàn offline và không đọc biến môi trường MongoDB. [Cấu hình text index](../backend/database/schema_validation.py)
