# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng nguồn số liệu.

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Trong `results/quality.json` (khóa `integration`), Q01 có 32/4054 đơn vị lỗi (`HOLD`), Q02 có 8/2000 (`HOLD`), Q03 có 9/4252 (`QUARANTINE`), Q04 có 27/4252 (`QUARANTINE`), Q05 có 162/4090 (`WARN`), còn Q06 có 60/4252 (`PASS` vì đạt 98,59% ≥ 95%, nhưng `late_receipt_notice` vẫn ghi `WARN`). Tổng hợp qua `decide_action` cho `intake_action` là `HOLD`; ở `results/integration.json`, lô ngây thơ bị giữ (`naive_decision: HOLD`), còn sau khi cách ly 107 bản ghi lỗi thì lô phục hồi đạt `silver_decision: PUBLISH` với 1630 đơn Gold (358.429.000 VND, 42 nhóm). Hai rule dùng mức `WARN` là Q05 và Q06; nếu đổi Q05 sang `HOLD` trong `contracts/quality_rules.yaml`, các khóa nguồn nhận lặp at-least-once (162 trường hợp) sẽ chặn luôn lô phục hồi dù Silver đã khử trùng đúng. Gold đối soát theo nhóm `(cutoff_utc, order_date_utc, region, currency)` trong `compare_groups` vì tổng toàn lô có thể che lấp sai lệch bù trừ giữa các nhóm hoặc lệch cutoff. Trong `results/gate.json`, `hold.order_diffs` chỉ ra đơn `O-1042` ở Silver là 240.000 VND nhưng ứng viên ngây thơ cộng lặp thành 480.000 VND, khiến cổng giữ con trỏ tại `gold-prev`.

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

Trong `results/quarantine.jsonl`, dòng có `rule_id: "Q01"` và `ingest_id: "orders:0:816"` trỏ tới `raw_ref: "order_events.jsonl#L817"` với mã lỗi `ACCURACY_MISMATCH`. Đọc dòng 817 của `data/integration/order_events.jsonl`, sự kiện thuộc đơn `O-00141` (`source_seq: 2`) có `amount_vnd: 261500` (số nguyên dương), `status: "paid"` và `customer_id: "C-0141"`, nên hoàn toàn vượt qua các kiểm tra kiểu và miền giá trị của Q04. Tuy nhiên, tra khóa `(O-00141, 2)` trong `data/integration/payments_ledger.csv` lại ghi nhận `amount_vnd: 261000`, lệch 500 VND so với sự kiện đơn hàng. Điều này chứng minh validity (Q04) chỉ xác thực cấu trúc và miền cục bộ trên từng bản ghi, chưa thể bảo đảm tính đúng đắn nghiệp vụ (accuracy); hệ thống thực tế cần nguồn đối chứng độc lập làm chuẩn sự thật (system of record) như sổ cái thanh toán, sao kê đối soát từ cổng thanh toán/ngân hàng và bảng snapshot trạng thái cuối kỳ.

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

Trong `results/ci/results.xml` và `results/ci/summary.json`, `minor_rename` bị `BLOCK` với lý do `BREAKING_REQUIRES_MAJOR` (`SKIPPED` fixture) vì đổi `status` thành `order_status` tạo ra hai thay đổi phá tương thích (`REMOVE` và `ADD` required) nhưng chỉ tăng minor (1.4.0 → 1.5.0); `major_unapproved` bị `BLOCK` với `MISSING_CONSUMER_APPROVAL` do lên 2.0.0 nhưng thiếu phê duyệt gắn đúng `sha256` candidate; còn `major_approved` đạt `PASS` với `MIGRATION_VERIFIED` nhờ đủ phê duyệt, migration khớp và fixture đạt. Khi đổi `status` sang `order_status`, cần tăng phiên bản major lên `2.0.0`, giữ song song cả hai cột trong giai đoạn chuyển tiếp (ví dụ 14–30 ngày theo mô hình expand-and-contract) và yêu cầu phê duyệt từ tất cả consumer bắt buộc (`revenue_dashboard`, `cancel_training_set`, `orders_agent`) cùng `orders_owner`. Theo `contracts/ownership.yaml` (`change_raci`), phân công RACI là `orders_owner: A` (duy nhất một Accountable), `orders_steward: R`, `platform_custodian: R`, `privacy_officer: C` và ba consumer ở vai trò `C`.

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Trong `results/lineage/deck/events.jsonl`, job `normalize_orders` có `run.runId` là `7924f02e-8cad-5692-bb04-7b3993fccb16` (nhận `bronze.order_events` phiên bản `delta:14` và ghi `silver.orders`). Theo `results/lineage/deck/impact.json`, đường dẫn từ gốc tới view là `source.orders/status` → `bronze.order_events/after.status` → `silver.orders/status` → `serving.orders_agent/order_status`. Độ phủ `2/3` ở ca `deck` cho thấy mới ghi nhận được hai cạnh sau (`bronze → silver` và `silver → serving`), nên từ `bronze.order_events/after.status` kết luận được `CONFIRMED_IMPACT`, nhưng từ `source.orders/status` chỉ có thể kết luận `POSSIBLE_IMPACT` vì cạnh ingest đầu còn thiếu. Để xác nhận toàn tuyến thành `CONFIRMED_IMPACT` (đạt độ phủ `3/3` như trong `results/lineage/full/impact.json`), hệ thống cần thu thập thêm cặp RunEvent `START` và `COMPLETE` của job ingest kèm `columnLineage` ánh xạ `source.orders/status` sang `bronze.order_events/after.status`.

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

Trong `results/audit.jsonl` và `results/access.json`, yêu cầu `req-01` (`agent_north`, `read`, `orders_agent`, `NORTH`) được `ALLOW` (`ALLOW_REGION`) và thực thi đúng 1 truy vấn SQL trả về đơn `O-1042` (`masked_email: "n***@orders.invalid"`, `delivery_note` đã che `[PHONE]`); ngược lại `req-03` (`agent_north` xin đọc vùng `SOUTH`) bị `DENY` (`REGION_DENIED`) với 0 lượt gọi SQL và kết quả rỗng. Trên tập `vn_pii_public.jsonl`, `results/pii.json` ghi nhận `tp = 78`, `fp = 0`, `fn = 0` (`precision = 1.0`, `recall = 1.0`, `errors = []`), tức không có ca báo nhầm hay bỏ sót nào được quan sát. Khi detector regex bỏ sót dữ liệu nhạy cảm ngoài mẫu (như họ tên hoặc chuỗi sai định dạng), nhãn phân loại cột trong `contracts/customers.odcs.yaml` (`restricted` cho `full_name`, `email`, `phone`, `national_id`; `internal` cho `customer_id`, `segment`; `public` cho `region`) giúp kiểm soát ngay ở mức schema và projection, ngăn không cho view công bố bảng gốc hay cột `restricted`. Theo Luật 91/2025/QH15 (Điều 2 khoản 1, 11; Điều 3 khoản 2–4; Điều 14 khoản 1, 3) và Nghị định 356/2025/NĐ-CP (Điều 3 khoản 1, 7, 11), `full_name`, `email`, `phone`, `national_id` cùng `customer_id` (liên kết tới cá nhân) cần được bảo vệ; view `serving.orders_agent` đã lọc theo `region`, ẩn các cột định danh trực tiếp và che email/ghi chú, nhưng `masked_email` hay `order_id` vẫn có khả năng liên kết chéo nên không được coi là khử nhận dạng tuyệt đối. Do đó đề xuất lưu `quarantine` tối đa 30 ngày cho mục đích đối soát và phát lại rồi xóa/hủy an toàn khi hết mục đích (riêng hồ sơ sự cố liên quan dữ liệu vị trí hoặc sinh trắc học phải lưu tối thiểu 5 năm theo Nghị định 356/2025/NĐ-CP Điều 29 khoản 1).
