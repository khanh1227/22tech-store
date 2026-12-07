# 22Tech Store (HTTT01)

Ứng dụng quản lý cửa hàng thiết bị công nghệ (**React 19 + TypeScript + Vite** | **FastAPI + SQLAlchemy** | **SQLite / MySQL 8.4**).

## 1. Yêu cầu môi trường
- **Python 3.10+** *(trên Windows nhớ tích chọn **Add python.exe to PATH** khi cài đặt)*
- **Node.js 18+**
- *(Tùy chọn)* **Docker** nếu muốn chạy với MySQL 8.4 thay cho SQLite mặc định.

## 2. Tải mã nguồn
Clone repo vào thư mục **không có dấu tiếng Việt và không nằm trong OneDrive** (tránh lỗi nạp module native trên Windows):

```bash
git clone https://github.com/khanh1227/22tech-store.git D:\22tech-store
```

## 3. Cách chạy nhanh (Windows)
Vào thư mục vừa tải về và nhấp đúp file:

```text
run_all.bat
```

Script sẽ tự động:
1. Tạo môi trường ảo Python (`.venv`) và cài đặt thư viện Backend.
2. Cài đặt thư viện Frontend (`npm install`).
3. Tự tạo `backend/.env` từ `.env.example` (mặc định dùng SQLite), khởi tạo CSDL và nạp dữ liệu mẫu.
4. Khởi chạy đồng thời Backend và Frontend.

Sau khi 2 cửa sổ khởi động xong, mở trình duyệt:
- **Website:** http://localhost:5173
- **API Docs (Swagger):** http://localhost:8000/docs

*(Để tắt ứng dụng, đóng 2 cửa sổ terminal hoặc nhấn `Ctrl + C`.)*

## 4. Chạy thủ công (macOS / Linux / Windows)

### Backend
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp ../.env.example .env
python -m scripts.bootstrap
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## 5. Thêm bộ ảnh sản phẩm (tùy chọn)
Repo chỉ chứa các ảnh giao diện cố định; bộ ảnh sản phẩm được tách riêng để repo gọn nhẹ.
- Không có ảnh sản phẩm, toàn bộ chức năng web vẫn hoạt động bình thường.
- Để hiển thị đầy đủ ảnh sản phẩm: tải gói ảnh gửi riêng (hoặc từ mục **Releases**), giải nén thư mục `images` vào `frontend/public/` sao cho đường dẫn là:
  ```text
  frontend/public/images/products/...
  ```
  Sau đó nhấn **F5** trên trình duyệt (không cần khởi động lại server).

## 6. Tài khoản mẫu có sẵn

| Vai trò | Email | Mật khẩu |
| --- | --- | --- |
| **ADMIN** | `admin@httt01.dev` | `Admin@12345` |
| **STAFF** | `staff@httt01.dev` | `Staff@12345` |
| **CUSTOMER** | `customer@httt01.dev` | `Customer@12345` |

## 7. Cấu hình tùy chọn (`backend/.env`)
- **Thanh toán giả lập:** Đã bật sẵn `PAYMENT_SIMULATOR_ENABLED=true` để thử luồng thanh toán online ngay tại local (không cần tài khoản VNPAY sandbox hay ngrok).
- **Chuyển sang MySQL 8.4:** Chạy `docker compose up -d`, mở `backend/.env` đổi `DATABASE_URL` sang dòng MySQL đã ghi sẵn, rồi chạy lại `python -m scripts.bootstrap`.
- **Bật Chatbot AI (DeepSeek):** Mặc định tắt (`CHATBOT_ENABLED=false`). Để dùng, đặt `CHATBOT_ENABLED=true` và điền `DEEPSEEK_API_KEY=<your_key>` rồi khởi động lại backend.
