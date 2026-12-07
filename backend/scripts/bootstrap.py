"""CLI bootstrap: create_all (SQLite dev) or run Alembic migrations (MySQL/Postgres)."""
from __future__ import annotations

import os


def init_db(db_url: str | None = None) -> None:
    db_url = db_url or os.environ.get("DATABASE_URL")
    from app.core.db import engine
    from app.models import Base

    if db_url and db_url.startswith(("postgres", "mysql")):
        # Use Alembic for MySQL / Postgres.
        from alembic.config import Config
        from alembic import command

        cfg = Config("alembic.ini")
        cfg.set_main_option("script_location", "alembic")
        cfg.attributes["sqlalchemy.url"] = db_url
        command.upgrade(cfg, "head")
    else:
        # Local dev / tests: schema directly.
        Base.metadata.create_all(bind=engine)
    print(f"[init_db] schema ready for {db_url or 'default DATABASE_URL'}")


def seed(db_url: str | None = None) -> None:
    from app.core.db import session_scope
    from app.core.security import hash_password
    from app.domain.search import build_product_search_text, slugify_product_name
    from app.models import (
        Category,
        Inventory,
        Product,
        ProductVariant,
        ShippingRule,
        SpecDefinition,
        SpecValue,
        User,
    )
    from app.repositories.rbac_repo import SqlAlchemyRbacRepository
    from sqlalchemy import select

    with session_scope() as session:
        SqlAlchemyRbacRepository(session).ensure_seeded()

        # Idempotent default shipping rule (demo seed only).
        has_default_rule = session.scalar(
            select(ShippingRule).where(ShippingRule.province_code.is_(None))
        )
        if has_default_rule is None:
            session.add(
                ShippingRule(
                    name="Giao hàng tiêu chuẩn toàn quốc",
                    province_code=None,
                    base_fee_vnd=30_000,
                    free_threshold_vnd=5_000_000,
                    per_item_fee_vnd=0,
                    active=True,
                    priority=0,
                    version=1,
                )
            )
            session.flush()
        # Idempotent users.
        from app.core.config import get_settings
        s = get_settings()

        admin_user = session.scalar(select(User).where(User.email == s.SEED_ADMIN_EMAIL))
        if not admin_user:
            if not s.SEED_ADMIN_PASSWORD:
                raise RuntimeError("SEED_ADMIN_PASSWORD must be configured in env/.env to seed admin user")
            session.add(
                User(
                    full_name=s.SEED_ADMIN_NAME,
                    email=s.SEED_ADMIN_EMAIL,
                    password_hash=hash_password(s.SEED_ADMIN_PASSWORD),
                    role="ADMIN",
                    status="ACTIVE",
                )
            )
        else:
            admin_user.status = "ACTIVE"

        staff_user = session.scalar(select(User).where(User.email == s.SEED_STAFF_EMAIL))
        if not staff_user:
            if not s.SEED_STAFF_PASSWORD:
                raise RuntimeError("SEED_STAFF_PASSWORD must be configured in env/.env to seed staff user")
            session.add(
                User(
                    full_name=s.SEED_STAFF_NAME,
                    email=s.SEED_STAFF_EMAIL,
                    password_hash=hash_password(s.SEED_STAFF_PASSWORD),
                    role="STAFF",
                    status="ACTIVE",
                )
            )
        else:
            staff_user.status = "ACTIVE"

        cust_user = session.scalar(select(User).where(User.email == "customer@httt01.dev"))
        if not cust_user:
            session.add(
                User(
                    full_name="Khách hàng mẫu",
                    email="customer@httt01.dev",
                    password_hash=hash_password("Customer@12345"),
                    role="CUSTOMER",
                    status="ACTIVE",
                )
            )
        else:
            cust_user.status = "ACTIVE"
        session.flush()

        # Idempotent categories.
        cats: dict[str, Category] = {}
        for name, desc in [
            ("Laptop", "Máy tính xách tay"),
            ("Màn hình", "Màn hình và máy tính bàn"),
            ("Linh kiện", "RAM, SSD, linh kiện PC"),
            ("Phụ kiện", "Phụ kiện ngoại vi và thiết bị"),
        ]:
            c = session.scalar(select(Category).where(Category.name == name))
            if c is None:
                c = Category(name=name, description=desc, status="ACTIVE")
                session.add(c)
            cats[name] = c
        session.flush()

        # Spec definitions (Laptop: RAM, SSD).
        sd_ram = session.scalar(
            select(SpecDefinition).where(
                SpecDefinition.category_id == cats["Laptop"].id,
                SpecDefinition.code == "ram_gb",
            )
        )
        if sd_ram is None:
            sd_ram = SpecDefinition(
                category_id=cats["Laptop"].id, code="ram_gb", name="RAM", unit="GB",
                is_filterable=True, sort_order=1,
            )
            session.add(sd_ram)
        sd_ssd = session.scalar(
            select(SpecDefinition).where(
                SpecDefinition.category_id == cats["Laptop"].id,
                SpecDefinition.code == "ssd_gb",
            )
        )
        if sd_ssd is None:
            sd_ssd = SpecDefinition(
                category_id=cats["Laptop"].id, code="ssd_gb", name="SSD", unit="GB",
                is_filterable=True, sort_order=2,
            )
            session.add(sd_ssd)
        session.flush()

        IMG = "/images/products"

        def img(slug: str) -> str:
            return f"{IMG}/{slug}.png"

        # (category, name, brand, image_slug, variants: list of
        #  (sku, variant_name, price_vnd, on_hand_qty, specs: dict code->value))
        SEED_PLAN: list[tuple[str, str, str, str, list[tuple[str, str, int, int, dict[str, str]]]]] = [
            ("Laptop", "AeroBook Gaming 15", "AeroTech", "gaming-laptop", [
                ("DEMO-GAMING-16-512", "RAM 16GB / SSD 512GB", 18_500_000, 8,
                 {"ram_gb": "16", "ssd_gb": "512"}),
                ("DEMO-GAMING-32-1T", "RAM 32GB / SSD 1TB", 24_900_000, 4,
                 {"ram_gb": "32", "ssd_gb": "1024"}),
            ]),
            ("Laptop", "AeroBook Pro 14", "AeroTech", "ultrabook", [
                ("DEMO-ULTRA-16-512", "RAM 16GB / SSD 512GB", 15_200_000, 12,
                 {"ram_gb": "16", "ssd_gb": "512"}),
                ("DEMO-ULTRA-32-1T", "RAM 32GB / SSD 1TB", 19_800_000, 3,
                 {"ram_gb": "32", "ssd_gb": "1024"}),
            ]),
            ("Laptop", "ThinkTech Workstation P16", "ThinkTech", "laptop-workstation", [
                ("DEMO-WS-32-1T", "RAM 32GB / SSD 1TB / RTX A2000", 38_500_000, 5,
                 {"ram_gb": "32", "ssd_gb": "1024"}),
                ("DEMO-WS-64-2T", "RAM 64GB / SSD 2TB / RTX A3000", 49_000_000, 2,
                 {"ram_gb": "64", "ssd_gb": "2048"}),
            ]),
            ("Màn hình", "CurveView 27 QHD", "NovaTech", "monitor-27-curved", [
                ("DEMO-MON-27C", "Màn cong 27 inch QHD 144Hz", 7_900_000, 6, {}),
            ]),
            ("Màn hình", "WideDesk 24 1080p", "NovaTech", "monitor-24-ultrawide", [
                ("DEMO-MON-24U", "Màn ultrawide 24 inch 1080p 75Hz", 4_200_000, 9, {}),
            ]),
            ("Màn hình", "Dell UltraSharp 27 4K U2723QE", "Dell", "monitor-4k-designer", [
                ("DEMO-MON-27-4K", "27 inch 4K IPS Black / Type-C 90W", 13_900_000, 5, {}),
            ]),
            ("Màn hình", "ASUS ZenScreen 15.6 FHD Type-C", "ASUS", "monitor-portable-15", [
                ("DEMO-MON-15-PORT", "15.6 inch IPS 1080p Di động", 4_650_000, 8, {}),
            ]),
            ("Linh kiện", "Kingston DDR4", "Kingston", "ram-ddr4", [
                ("DEMO-RAM-DDR4-8", "8GB", 500_000, 20, {}),
                ("DEMO-RAM-DDR4-16", "16GB", 900_000, 10, {}),
            ]),
            ("Linh kiện", "NVMeSSD Pro 1TB", "NovaTech", "ssd-nvme", [
                ("DEMO-SSD-1T", "SSD NVMe 1TB", 1_850_000, 15, {}),
            ]),
            ("Linh kiện", "GeForce RTX 4070 Gaming Slim", "MSI", "gpu-rtx4070", [
                ("DEMO-GPU-4070-12G", "12GB GDDR6X 3 Fan", 16_800_000, 7, {}),
            ]),
            ("Linh kiện", "Intel Core i7 14700K", "Intel", "cpu-intel-i7", [
                ("DEMO-CPU-I7-14700K", "16 nhân 24 luồng (Up to 5.6GHz)", 9_990_000, 12, {}),
            ]),
            ("Linh kiện", "ROG STRIX B760-F Gaming WiFi", "ASUS", "mainboard-gaming", [
                ("DEMO-MB-B760F", "DDR5 / PCIe 5.0 / WiFi 6E", 5_850_000, 8, {}),
            ]),
            ("Linh kiện", "Corsair RM750e 750W 80 Plus Gold", "Corsair", "psu-750w", [
                ("DEMO-PSU-750W", "Full Modular / ATX 3.0", 2_790_000, 15, {})
            ]),
            ("Linh kiện", "DeepCool LT520 240mm ARGB", "DeepCool", "cooler-aio-240", [
                ("DEMO-CLR-LT520", "Tản nhiệt nước AIO 240mm", 2_150_000, 9, {}),
            ]),
            ("Linh kiện", "NZXT H5 Flow RGB Black", "NZXT", "case-pc-gaming", [
                ("DEMO-CASE-H5F-BK", "Mid-Tower Kính cường lực", 2_450_000, 6, {}),
            ]),
            ("Phụ kiện", "Striker Mechanical Keyboard", "Striker", "mechanical-keyboard", [
                ("DEMO-KB-BROWN", "Bàn phím cơ Switch nâu", 1_250_000, 14, {}),
            ]),
            ("Phụ kiện", "Striker Gaming Mouse", "Striker", "gaming-mouse", [
                ("DEMO-MS-GREY", "Chuột gaming 8 nút RGB", 650_000, 18, {}),
            ]),
            ("Phụ kiện", "BassMax Over-Ear Headphones", "BassMax", "headphones-over-ear", [
                ("DEMO-HPH-STD", "Tai nghe chụp tai", 2_350_000, 7, {}),
            ]),
            ("Phụ kiện", "AirBuds TWS", "AirBuds", "earbuds-tws", [
                ("DEMO-EB-TWS", "Tai nghe bluetooth true wireless", 1_150_000, 25, {}),
            ]),
            ("Phụ kiện", "WebCam Pro HD", "NovaTech", "webcam-usb", [
                ("DEMO-CAM-1080", "Webcam 1080p USB", 890_000, 11, {}),
            ]),
            ("Phụ kiện", "Edifier G2000 RGB Gaming Speakers", "Edifier", "speaker-rgb-desktop", [
                ("DEMO-SPK-G2000", "Loa để bàn 32W Bluetooth/AUX/USB", 1_690_000, 14, {}),
            ]),
            ("Phụ kiện", "HyperX QuadCast S RGB", "HyperX", "microphone-usb", [
                ("DEMO-MIC-QC-S", "Micro thu âm USB Condenser đa hướng", 3_290_000, 9, {}),
            ]),
            ("Phụ kiện", "Sihoo Doro C300 Ergonomic Chair", "Sihoo", "chair-ergonomic", [
                ("DEMO-CHR-C300", "Ghế công thái học lưới toàn phần", 5_490_000, 4, {}),
            ]),
            ("Phụ kiện", "SteelSeries QcK Prism XL RGB", "SteelSeries", "mousepad-extended", [
                ("DEMO-PAD-XL-RGB", "Bàn di chuột 900x300mm LED RGB 2 vùng", 1_190_000, 20, {}),
            ]),
            # --- 50 SẢN PHẨM MỚI ĐƯỢC SINH BẰNG AGNES AI (MODEL agnes-image-2.5-flash) ---
            # 1. Laptops & Máy tính (12)
            ("Laptop", "Apple MacBook Air 13 M2", "Apple", "laptop-macbook-air-m2", [
                ("APPLE-MBA-M2-8-256", "M2 8-Core / 8GB / 256GB Midnight", 24_500_000, 8, {"ram_gb": "8", "ssd_gb": "256"}),
                ("APPLE-MBA-M2-16-512", "M2 8-Core / 16GB / 512GB Midnight", 29_900_000, 5, {"ram_gb": "16", "ssd_gb": "512"}),
            ]),
            ("Laptop", "Apple MacBook Pro 14 M3", "Apple", "laptop-macbook-pro-m3", [
                ("APPLE-MBP-M3-18-512", "M3 Pro 11-Core / 18GB / 512GB Space Black", 48_900_000, 4, {"ram_gb": "18", "ssd_gb": "512"}),
            ]),
            ("Laptop", "Dell XPS 13 Plus 9320", "Dell", "laptop-dell-xps-13", [
                ("DELL-XPS13-16-512", "Core i7 1360P / 16GB / 512GB Platinum Silver", 36_900_000, 6, {"ram_gb": "16", "ssd_gb": "512"}),
            ]),
            ("Laptop", "Lenovo ThinkPad X1 Carbon Gen 11", "Lenovo", "laptop-lenovo-thinkpad-x1", [
                ("LENOVO-X1C-16-512", "Core i7 1355U / 16GB / 512GB Carbon", 38_200_000, 5, {"ram_gb": "16", "ssd_gb": "512"}),
            ]),
            ("Laptop", "HP Spectre x360 14", "HP", "laptop-hp-spectre-x360", [
                ("HP-SPEC-16-1T", "Core i7 13700H / 16GB / 1TB Nightfall Black", 34_500_000, 4, {"ram_gb": "16", "ssd_gb": "1024"}),
            ]),
            ("Laptop", "ASUS Zenbook 14 OLED", "ASUS", "laptop-asus-zenbook-oled", [
                ("ASUS-ZEN-16-512", "Intel Core Ultra 7 / 16GB / 512GB Blue OLED", 26_900_000, 7, {"ram_gb": "16", "ssd_gb": "512"}),
            ]),
            ("Laptop", "Acer Predator Helios 16", "Acer", "laptop-acer-predator-helios", [
                ("ACER-PH16-16-1T", "Core i9 13900HX / RTX 4070 / 16GB / 1TB 240Hz", 42_900_000, 3, {"ram_gb": "16", "ssd_gb": "1024"}),
            ]),
            ("Laptop", "Lenovo Legion Pro 5i", "Lenovo", "laptop-lenovo-legion-pro5", [
                ("LENOVO-LEG5-16-1T", "Core i7 14700HX / RTX 4060 / 16GB / 1TB", 35_900_000, 6, {"ram_gb": "16", "ssd_gb": "1024"}),
            ]),
            ("Laptop", "MSI Katana 15 Gaming", "MSI", "laptop-msi-katana-15", [
                ("MSI-KAT15-16-512", "Core i7 13620H / RTX 4050 / 16GB / 512GB", 23_900_000, 9, {"ram_gb": "16", "ssd_gb": "512"}),
            ]),
            ("Laptop", "Mini PC Intel NUC Studio", "Intel", "pc-mini-intel-nuc", [
                ("INTEL-NUC-16-512", "Core i7 1360P / 16GB / 512GB Mini PC", 15_800_000, 8, {"ram_gb": "16", "ssd_gb": "512"}),
            ]),
            ("Linh kiện", "PC Gaming Prebuilt White Edition", "AeroTech", "pc-gaming-prebuilt", [
                ("PC-GAMING-WHITE-4070", "Core i7 14700F / RTX 4070 / 32GB / 1TB White RGB", 39_500_000, 4, {}),
            ]),
            ("Màn hình", "Apple iMac 24 inch M3", "Apple", "pc-imac-24-blue", [
                ("APPLE-IMAC24-8-256", "M3 8-Core / 8GB / 256GB Pastel Blue 4.5K Retina", 33_900_000, 5, {}),
            ]),

            # 2. Màn hình (10)
            ("Màn hình", "LG UltraGear 27 OLED 240Hz", "LG", "monitor-lg-ultragear-27", [
                ("LG-MON-27-OLED", "27 inch 2K OLED 240Hz 0.03ms G-Sync", 18_900_000, 6, {}),
            ]),
            ("Màn hình", "Samsung Odyssey G7 32 Curved", "Samsung", "monitor-samsung-odyssey-g7", [
                ("SS-MON-32-G7", "32 inch 2K 240Hz 1000R Curved Gaming", 14_500_000, 5, {}),
            ]),
            ("Màn hình", "ViewSonic ColorPro 27 4K", "ViewSonic", "monitor-viewsonic-colorpro", [
                ("VS-MON-27-4K", "27 inch 4K AdobeRGB 100% chuyên đồ họa", 19_500_000, 3, {}),
            ]),
            ("Màn hình", "BenQ Zowie XL2546K Esports", "BenQ", "monitor-benq-zowie-24", [
                ("BENQ-MON-24-240", "24.5 inch FHD 240Hz DyAc+ Esports Pro", 10_900_000, 8, {}),
            ]),
            ("Màn hình", "ASUS ROG Swift 32 4K Mini-LED", "ASUS", "monitor-asus-rog-swift", [
                ("ASUS-MON-32-4K", "32 inch 4K Mini LED 144Hz G-Sync Ultimate", 29_900_000, 2, {}),
            ]),
            ("Màn hình", "Gigabyte M27Q 27 2K KVM", "Gigabyte", "monitor-gigabyte-m27q", [
                ("GIGA-MON-27-2K", "27 inch 2K IPS 170Hz KVM Switch", 6_990_000, 11, {}),
            ]),
            ("Màn hình", "AOC 34 Curved WQHD Ultrawide", "AOC", "monitor-aoc-gaming-curved", [
                ("AOC-MON-34-UW", "34 inch WQHD 144Hz 21:9 Curved", 8_900_000, 7, {}),
            ]),
            ("Màn hình", "Dell Professional P2422H", "Dell", "monitor-dell-p2422h", [
                ("DELL-MON-P2422H", "23.8 inch Full HD IPS chân xoay công thái học", 3_890_000, 15, {}),
            ]),
            ("Màn hình", "LG DualUp 28 16:18 Ergo Arm", "LG", "monitor-lg-dualup", [
                ("LG-MON-28-DUAL", "27.6 inch SDQHD (2560x2880) Ergo Arm", 14_900_000, 4, {}),
            ]),
            ("Màn hình", "Xiaomi Curved Gaming 34", "Xiaomi", "monitor-xiaomi-curved-34", [
                ("MI-MON-34-CURV", "34 inch WQHD 144Hz 1500R Curved", 7_490_000, 8, {}),
            ]),

            # 3. Linh kiện PC (15)
            ("Linh kiện", "ROG Strix GeForce RTX 4090 24GB", "ASUS", "gpu-rtx4090", [
                ("ASUS-GPU-4090-24G", "24GB GDDR6X Flagship OC", 54_900_000, 2, {}),
            ]),
            ("Linh kiện", "ASUS Dual GeForce RTX 4060 Ti 8GB", "ASUS", "gpu-rtx4060ti", [
                ("ASUS-GPU-4060TI-8G", "8GB GDDR6 Dual Fan", 10_900_000, 12, {}),
            ]),
            ("Linh kiện", "Sapphire Radeon RX 7800 XT 16GB", "AMD", "gpu-rx7800xt", [
                ("AMD-GPU-7800XT-16G", "16GB GDDR6 Triple Fan", 14_900_000, 7, {}),
            ]),
            ("Linh kiện", "Intel Core i5 14600K", "Intel", "cpu-intel-i5", [
                ("INTEL-CPU-I5-14600K", "14 nhân 20 luồng (Up to 5.3GHz)", 7_590_000, 16, {}),
            ]),
            ("Linh kiện", "Intel Core i9 14900K", "Intel", "cpu-intel-i9", [
                ("INTEL-CPU-I9-14900K", "24 nhân 32 luồng (Up to 6.0GHz)", 14_990_000, 5, {}),
            ]),
            ("Linh kiện", "AMD Ryzen 7 7800X3D", "AMD", "cpu-amd-ryzen-7", [
                ("AMD-CPU-R7-7800X3D", "8 nhân 16 luồng 3D V-Cache Gaming", 10_890_000, 9, {}),
            ]),
            ("Linh kiện", "AMD Ryzen 9 7950X", "AMD", "cpu-amd-ryzen-9", [
                ("AMD-CPU-R9-7950X", "16 nhân 32 luồng (Up to 5.7GHz)", 13_890_000, 6, {}),
            ]),
            ("Linh kiện", "MSI MPG Z790 Carbon WiFi", "MSI", "mainboard-z790", [
                ("MSI-MB-Z790-CARB", "LGA1700 / DDR5 / PCIe 5.0 / WiFi 6E", 9_890_000, 5, {}),
            ]),
            ("Linh kiện", "GIGABYTE B650 AORUS Elite AX", "Gigabyte", "mainboard-b650-amd", [
                ("GIGA-MB-B650-AX", "AM5 / DDR5 / PCIe 5.0 M.2 / WiFi 6E", 5_290_000, 10, {}),
            ]),
            ("Linh kiện", "Corsair Vengeance RGB DDR5 32GB", "Corsair", "ram-ddr5-rgb", [
                ("CORSAIR-RAM-D5-32", "32GB (2x16GB) DDR5 6000MHz Black", 3_190_000, 14, {}),
            ]),
            ("Linh kiện", "Kingston Fury Beast DDR5 White 32GB", "Kingston", "ram-kingston-fury-white", [
                ("KINGSTON-RAM-D5-W32", "32GB (2x16GB) DDR5 5600MHz White", 2_890_000, 12, {}),
            ]),
            ("Linh kiện", "Samsung 990 PRO NVMe Heatsink 2TB", "Samsung", "ssd-samsung-990pro", [
                ("SS-SSD-990PRO-2T", "2TB PCIe 4.0 7450MB/s Tản nhiệt nhôm", 4_890_000, 8, {}),
            ]),
            ("Linh kiện", "WD_BLACK SN850X NVMe 1TB", "Western Digital", "ssd-wd-black-sn850x", [
                ("WD-SSD-SN850X-1T", "1TB PCIe 4.0 7300MB/s Gaming SSD", 2_590_000, 15, {}),
            ]),
            ("Linh kiện", "Seasonic Prime 1000W Platinum", "Seasonic", "psu-1000w-platinum", [
                ("SEASONIC-PSU-1000W", "1000W 80 Plus Platinum Full Modular", 5_490_000, 4, {}),
            ]),
            ("Linh kiện", "Noctua NH-D15 chromax.black", "Noctua", "cooler-noctua-nh-d15", [
                ("NOCTUA-CLR-D15-BK", "Tản nhiệt khí Dual-Tower 140mm Black", 2_890_000, 7, {}),
            ]),

            # 4. Bàn phím, Chuột & Điều khiển (8)
            ("Phụ kiện", "Keychron Q1 Pro Custom Mechanical", "Keychron", "keyboard-keychron-q1", [
                ("KC-KB-Q1PRO", "75% Nhôm CNC / Bluetooth 5.1 / Gateron Jupiter", 4_390_000, 9, {}),
            ]),
            ("Phụ kiện", "Logitech G PRO X TKL Wireless", "Logitech", "keyboard-logitech-g-pro", [
                ("LOGI-KB-GPRO-TKL", "LIGHTSPEED Wireless / RGB Lightsync White", 3_890_000, 11, {}),
            ]),
            ("Phụ kiện", "Razer BlackWidow V4 Pro", "Razer", "keyboard-razer-blackwidow", [
                ("RAZER-KB-BW-V4PRO", "Green Switch / Command Dial / Wrist Rest RGB", 5_190_000, 6, {}),
            ]),
            ("Phụ kiện", "AKKO 3098B World Tour Tokyo", "AKKO", "keyboard-akko-tokyo", [
                ("AKKO-KB-3098B-TYO", "Multi-modes (Type-C/BT5.0/2.4G) CS Switch", 2_090_000, 16, {}),
            ]),
            ("Phụ kiện", "Logitech G502 X PLUS Wireless", "Logitech", "mouse-logitech-g502x", [
                ("LOGI-MS-G502X-PLS", "LIGHTFORCE Hybrid / HERO 25K / LIGHTSYNC RGB", 3_490_000, 13, {}),
            ]),
            ("Phụ kiện", "Razer DeathAdder V3 Pro White", "Razer", "mouse-razer-deathadder-v3", [
                ("RAZER-MS-DAV3-WHT", "Focus Pro 30K / Siêu nhẹ 63g / HyperSpeed", 3_190_000, 10, {}),
            ]),
            ("Phụ kiện", "Logitech MX Master 3S Ergonomic", "Logitech", "mouse-logitech-mx-master3s", [
                ("LOGI-MS-MX3S-GRY", "Quiet Clicks / 8K DPI Mọi bề mặt / Graphite", 2_390_000, 18, {}),
            ]),
            ("Phụ kiện", "Tay cầm Microsoft Xbox Wireless", "Microsoft", "controller-xbox-wireless", [
                ("MS-CTRL-XBOX-BK", "Carbon Black Bluetooth / Jack 3.5mm", 1_490_000, 14, {}),
            ]),

            # 5. Âm thanh & Thiết bị Stream (5)
            ("Phụ kiện", "Sony WH-1000XM5 Wireless ANC", "Sony", "headphones-sony-wh1000xm5", [
                ("SONY-HPH-1000XM5-S", "Chống ồn chủ động đỉnh cao / LDAC / Silver", 7_990_000, 6, {}),
            ]),
            ("Phụ kiện", "Razer BlackShark V2 Pro White", "Razer", "headphones-razer-blackshark", [
                ("RAZER-HPH-BSV2-WHT", "HyperSpeed Wireless / TriForce Titanium 50mm", 3_790_000, 8, {}),
            ]),
            ("Phụ kiện", "Sony WF-1000XM5 True Wireless", "Sony", "earbuds-sony-wf1000xm5", [
                ("SONY-EB-WF1000XM5", "Chống ồn hàng đầu / Dynamic Driver X / Black", 5_990_000, 10, {}),
            ]),
            ("Phụ kiện", "Elgato Stream Deck MK.2 White", "Elgato", "streamdeck-elgato-mk2", [
                ("ELGATO-SD-MK2-WHT", "15 phím LCD tùy biến linh hoạt", 3_690_000, 7, {}),
            ]),
            ("Phụ kiện", "Elgato Facecam Full HD 60fps", "Elgato", "webcam-elgato-facecam", [
                ("ELGATO-CAM-FC-60", "Ống kính Prime Lens 24mm f/2.4 Sony STARVIS", 3_890_000, 5, {}),
            ]),

            ("Phụ kiện", "PowerHub 7-in-1 USB-C", "PowerHub", "hub-usbc", [
                # on_hand_qty=0 => out of stock for the demo
                ("DEMO-HUB-7IN1", "USB-C Hub 7-in-1 (HDMI, SD, 3x USB)", 950_000, 0, {}),
            ]),
            # The product below is required by the backend test suite
            # (tests/... search for "ASUS" / SKU DEMO-VIVO-8-256, DEMO-VIVO-16-512).
            # Placed near the end of SEED_PLAN so its created_at is fresh and fits within default page_size.
            ("Laptop", "ASUS Vivobook 15", "ASUS", "asus-vivobook-silver", [
                ("DEMO-VIVO-8-256", "RAM 8GB / SSD 256GB", 12_000_000, 10,
                 {"ram_gb": "8", "ssd_gb": "256"}),
                ("DEMO-VIVO-16-512", "RAM 16GB / SSD 512GB", 14_000_000, 5,
                 {"ram_gb": "16", "ssd_gb": "512"}),
            ]),
        ]

        used_slugs: set[str] = {
            str(s) for s in session.scalars(select(Product.slug)).all() if s
        }
        for cat_name, name, brand, image_slug, variants in SEED_PLAN:
            product = session.scalar(select(Product).where(Product.name == name))
            if product is None:
                base_slug = slugify_product_name(name)[:260]
                candidate_slug = base_slug
                suffix = 2
                while candidate_slug in used_slugs:
                    sfx = f"-{suffix}"
                    candidate_slug = f"{base_slug[: 260 - len(sfx)]}{sfx}"
                    suffix += 1
                used_slugs.add(candidate_slug)
                product = Product(
                    category_id=cats[cat_name].id,
                    name=name,
                    slug=candidate_slug,
                    brand=brand,
                    description=f"{name} — sản phẩm mẫu cho HTTT01 demo.",
                    image_url=img(image_slug),
                    status="ACTIVE",
                )
                session.add(product)
                session.flush()
            else:
                # Update image_url if updated in plan
                product.image_url = img(image_slug)
                if not product.slug:
                    base_slug = slugify_product_name(name)[:260]
                    candidate_slug = base_slug
                    suffix = 2
                    while candidate_slug in used_slugs:
                        sfx = f"-{suffix}"
                        candidate_slug = f"{base_slug[: 260 - len(sfx)]}{sfx}"
                        suffix += 1
                    used_slugs.add(candidate_slug)
                    product.slug = candidate_slug
                session.flush()
            for sku, variant_name, price, qty, specs in variants:
                existing_v = session.scalar(
                    select(ProductVariant).where(
                        ProductVariant.product_id == product.id,
                        ProductVariant.sku == sku,
                    )
                )
                if existing_v is not None:
                    continue
                v = ProductVariant(
                    product_id=product.id, sku=sku, variant_name=variant_name,
                    price_vnd=price, status="ACTIVE",
                )
                session.add(v)
                session.flush()
                session.add(Inventory(variant_id=v.id, on_hand_qty=qty, held_qty=0))
                for code, val in specs.items():
                    sd = session.scalar(
                        select(SpecDefinition).where(
                            SpecDefinition.category_id == product.category_id,
                            SpecDefinition.code == code,
                        )
                    )
                    if sd is not None:
                        session.add(SpecValue(variant_id=v.id, definition_id=sd.id, value_text=val))
                session.flush()
            from app.domain.search import build_product_search_text

            product.search_text = build_product_search_text(
                name=product.name,
                brand=product.brand,
                category_name=cat_name,
                variant_skus=[v_item[0] for v_item in variants],
                variant_names=[v_item[1] for v_item in variants],
                variant_attributes=[
                    str(val)
                    for v_item in variants
                    for val in v_item[4].values()
                ],
            )
            session.flush()

    print("[seed] demo data ready")


if __name__ == "__main__":
    init_db()
    seed()
