export interface VnProvince {
  code: string;
  name: string;
}

/** Major cities listed first for quick selection, followed by the remaining provinces alphabetically. */
export const VN_PROVINCES: readonly VnProvince[] = [
  { code: "HCM", name: "TP. Hồ Chí Minh" },
  { code: "HN", name: "Hà Nội" },
  { code: "DN", name: "Đà Nẵng" },
  { code: "HP", name: "Hải Phòng" },
  { code: "CT", name: "Cần Thơ" },
  { code: "AG", name: "An Giang" },
  { code: "BRVT", name: "Bà Rịa - Vũng Tàu" },
  { code: "BG", name: "Bắc Giang" },
  { code: "BK", name: "Bắc Kạn" },
  { code: "BL", name: "Bạc Liêu" },
  { code: "BN", name: "Bắc Ninh" },
  { code: "BTR", name: "Bến Tre" },
  { code: "BDH", name: "Bình Định" },
  { code: "BD", name: "Bình Dương" },
  { code: "BP", name: "Bình Phước" },
  { code: "BTH", name: "Bình Thuận" },
  { code: "CM", name: "Cà Mau" },
  { code: "CB", name: "Cao Bằng" },
  { code: "DL", name: "Đắk Lắk" },
  { code: "DNO", name: "Đắk Nông" },
  { code: "DB", name: "Điện Biên" },
  { code: "DNI", name: "Đồng Nai" },
  { code: "DT", name: "Đồng Tháp" },
  { code: "GL", name: "Gia Lai" },
  { code: "HG", name: "Hà Giang" },
  { code: "HNA", name: "Hà Nam" },
  { code: "HT", name: "Hà Tĩnh" },
  { code: "HD", name: "Hải Dương" },
  { code: "HGI", name: "Hậu Giang" },
  { code: "HB", name: "Hòa Bình" },
  { code: "HY", name: "Hưng Yên" },
  { code: "KH", name: "Khánh Hòa" },
  { code: "KG", name: "Kiên Giang" },
  { code: "KT", name: "Kon Tum" },
  { code: "LC", name: "Lai Châu" },
  { code: "LD", name: "Lâm Đồng" },
  { code: "LS", name: "Lạng Sơn" },
  { code: "LCA", name: "Lào Cai" },
  { code: "LA", name: "Long An" },
  { code: "ND", name: "Nam Định" },
  { code: "NA", name: "Nghệ An" },
  { code: "NB", name: "Ninh Bình" },
  { code: "NT", name: "Ninh Thuận" },
  { code: "PT", name: "Phú Thọ" },
  { code: "PY", name: "Phú Yên" },
  { code: "QB", name: "Quảng Bình" },
  { code: "QNM", name: "Quảng Nam" },
  { code: "QNG", name: "Quảng Ngãi" },
  { code: "QN", name: "Quảng Ninh" },
  { code: "QT", name: "Quảng Trị" },
  { code: "ST", name: "Sóc Trăng" },
  { code: "SL", name: "Sơn La" },
  { code: "TN", name: "Tây Ninh" },
  { code: "TB", name: "Thái Bình" },
  { code: "TNG", name: "Thái Nguyên" },
  { code: "TH", name: "Thanh Hóa" },
  { code: "HUE", name: "Thừa Thiên Huế" },
  { code: "TG", name: "Tiền Giang" },
  { code: "TV", name: "Trà Vinh" },
  { code: "TQ", name: "Tuyên Quang" },
  { code: "VL", name: "Vĩnh Long" },
  { code: "VP", name: "Vĩnh Phúc" },
  { code: "YB", name: "Yên Bái" },
] as const;

const BY_CODE = new Map(VN_PROVINCES.map((p) => [p.code, p.name]));

function foldText(s: string): string {
  return s
    .replace(/đ/g, "d")
    .replace(/Đ/g, "d")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

const FOLDED_TO_CODE = new Map<string, string>(
  VN_PROVINCES.map((p) => [foldText(p.name), p.code]),
);
FOLDED_TO_CODE.set("tphcm", "HCM");
FOLDED_TO_CODE.set("ho chi minh", "HCM");
FOLDED_TO_CODE.set("tp ho chi minh", "HCM");
FOLDED_TO_CODE.set("ha noi", "HN");
FOLDED_TO_CODE.set("da nang", "DN");

export function getProvinceName(code?: string | null): string | null {
  if (!code) return null;
  const clean = code.trim().toUpperCase();
  return BY_CODE.get(clean) ?? clean;
}

export function composeFullAddress({
  street,
  area,
  provinceCode,
}: {
  street: string;
  area?: string;
  provinceCode?: string;
}): string {
  const parts: string[] = [];
  const s = street.trim();
  const a = (area ?? "").trim();
  const pName = provinceCode ? BY_CODE.get(provinceCode.trim().toUpperCase()) : undefined;
  if (s) parts.push(s);
  if (a) parts.push(a);
  if (pName) {
    const lastSeg = parts[parts.length - 1] ?? "";
    if (foldText(lastSeg) !== foldText(pName)) {
      parts.push(pName);
    }
  }
  return parts.join(", ");
}

export function splitAddressParts(
  fullAddress?: string | null,
  provinceCode?: string | null,
): { street: string; area: string; province_code: string } {
  const raw = (fullAddress ?? "").trim();
  let detectedCode = (provinceCode ?? "").trim().toUpperCase();
  const segments = raw
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);

  if (segments.length >= 2) {
    const lastFolded = foldText(segments[segments.length - 1]);
    const matchedCode = FOLDED_TO_CODE.get(lastFolded);
    if (matchedCode) {
      if (!detectedCode) detectedCode = matchedCode;
      segments.pop();
    }
  }

  if (segments.length >= 2) {
    const area = segments.pop() ?? "";
    return {
      street: segments.join(", "),
      area,
      province_code: detectedCode,
    };
  }
  return {
    street: segments[0] ?? raw,
    area: "",
    province_code: detectedCode,
  };
}
