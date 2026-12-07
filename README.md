# 22Tech Store (HTTT01)

React 19 + TypeScript + Vite | FastAPI + SQLAlchemy | SQLite / MySQL 8.4

## Yêu cầu
- Python 3.10+
- Node.js 18+
- *(Tùy chọn)* Docker nếu dùng MySQL 8.4

## Tải mã nguồn
```bash
git clone https://github.com/khanh1227/22tech-store.git
cd 22tech-store
```

## Chạy nhanh (Windows)
Chạy file `run_all.bat` để tự động tạo môi trường ảo, cài thư viện, khởi tạo CSDL và bật cả Backend lẫn Frontend.

- Website: http://localhost:5173
- API Docs: http://localhost:8000/docs

## Chạy thủ công

### Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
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

## Hình ảnh sản phẩm
Giải nén gói ảnh sản phẩm vào `frontend/public/images/` (đường dẫn: `frontend/public/images/products/...`).

## Tùy chọn cấu hình (`backend/.env`)
- **MySQL 8.4:** chạy `docker compose up -d`, đổi `DATABASE_URL` sang dòng MySQL trong `backend/.env`, rồi chạy `python -m scripts.bootstrap`.
- **Chatbot (DeepSeek):** đặt `CHATBOT_ENABLED=true` và điền `DEEPSEEK_API_KEY`, sau đó khởi động lại backend.
