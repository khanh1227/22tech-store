import { z } from "zod";

export const passwordPolicySchema = z
  .string()
  .min(10, "Mật khẩu phải có ít nhất 10 ký tự")
  .refine((val) => /\p{L}/u.test(val), "Mật khẩu phải chứa ít nhất 1 chữ cái")
  .refine((val) => /\d/.test(val), "Mật khẩu phải chứa ít nhất 1 chữ số");

export function checkPasswordNotEmail(
  password: string,
  email: string | undefined | null,
  ctx: z.RefinementCtx,
  path: (string | number)[] = ["password"],
) {
  if (email && password.trim().toLowerCase() === email.trim().toLowerCase()) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      message: "Mật khẩu không được trùng với email",
      path,
    });
  }
}

export const loginSchema = z.object({
  email: z.string().trim().email("Email không hợp lệ"),
  password: z.string().min(1, "Vui lòng nhập mật khẩu"),
});

export const registerSchema = z
  .object({
    full_name: z.string().trim().min(2, "Họ và tên tối thiểu 2 ký tự").max(150),
    email: z.string().trim().email("Email không hợp lệ"),
    password: passwordPolicySchema,
    phone: z.string().trim().max(20, "Số điện thoại tối đa 20 ký tự").optional().or(z.literal("")),
  })
  .superRefine((data, ctx) => {
    checkPasswordNotEmail(data.password, data.email, ctx, ["password"]);
  });

export const forgotPasswordSchema = z.object({
  email: z.string().trim().email("Email không hợp lệ"),
});

export const resetPasswordSchema = z
  .object({
    new_password: passwordPolicySchema,
    confirm_password: z.string().min(1, "Vui lòng xác nhận mật khẩu"),
  })
  .superRefine((data, ctx) => {
    if (data.new_password !== data.confirm_password) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Mật khẩu xác nhận không khớp",
        path: ["confirm_password"],
      });
    }
  });

export function createChangePasswordSchema(userEmail?: string | null) {
  return z
    .object({
      current_password: z.string().min(1, "Vui lòng nhập mật khẩu hiện tại"),
      new_password: passwordPolicySchema,
      confirm_password: z.string().min(1, "Vui lòng xác nhận mật khẩu mới"),
    })
    .superRefine((data, ctx) => {
      checkPasswordNotEmail(data.new_password, userEmail, ctx, ["new_password"]);
      if (data.new_password !== data.confirm_password) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message: "Mật khẩu xác nhận không khớp",
          path: ["confirm_password"],
        });
      }
    });
}

export const profileSchema = z.object({
  full_name: z.string().trim().min(2, "Họ và tên tối thiểu 2 ký tự").max(150),
  phone: z.string().trim().max(20, "Số điện thoại tối đa 20 ký tự").optional().or(z.literal("")),
});

export const addressSchema = z.object({
  recipient_name: z.string().trim().min(2, "Tên người nhận tối thiểu 2 ký tự").max(150),
  phone: z.string().trim().min(5, "Số điện thoại tối thiểu 5 ký tự").max(20),
  full_address: z.string().trim().min(5, "Địa chỉ tối thiểu 5 ký tự"),
  province_code: z.string().trim().max(32, "Mã tỉnh/thành tối đa 32 ký tự").optional().or(z.literal("")),
  is_default: z.boolean(),
});

export const addressFormSchema = z.object({
  recipient_name: z.string().trim().min(2, "Tên người nhận tối thiểu 2 ký tự").max(150),
  phone: z
    .string()
    .trim()
    .min(8, "Số điện thoại tối thiểu 8 ký tự")
    .max(20, "Số điện thoại tối đa 20 ký tự")
    .regex(/^[0-9+\s().-]{8,20}$/, "Số điện thoại không hợp lệ"),
  province_code: z.string().trim().min(1, "Vui lòng chọn Tỉnh/Thành phố"),
  area: z.string().trim().max(120, "Quận/Huyện tối đa 120 ký tự").optional().or(z.literal("")),
  street: z.string().trim().min(4, "Vui lòng nhập số nhà, tên đường (tối thiểu 4 ký tự)").max(300),
  is_default: z.boolean(),
});

export const checkoutSchema = z
  .object({
    fulfillment: z.enum(["DELIVERY", "PICKUP"]),
    payment_method: z.enum(["SANDBOX", "COD", "STORE"]),
    address_id: z.string(),
    agree: z.boolean().refine((v) => v === true, "Vui lòng xác nhận đã kiểm tra thông tin đặt hàng"),
  })
  .superRefine((data, ctx) => {
    if (data.fulfillment === "DELIVERY" && !data.address_id) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Vui lòng chọn địa chỉ nhận hàng",
        path: ["address_id"],
      });
    }
    if (data.fulfillment === "DELIVERY" && data.payment_method === "STORE") {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Giao tận nơi không hỗ trợ trả tại cửa hàng",
        path: ["payment_method"],
      });
    }
    if (data.fulfillment === "PICKUP" && data.payment_method === "COD") {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Nhận tại cửa hàng không hỗ trợ COD",
        path: ["payment_method"],
      });
    }
  });

export const adminProductSchema = z.object({
  name: z.string().trim().min(2, "Tên sản phẩm tối thiểu 2 ký tự").max(255),
  brand: z.string().trim().max(150).optional().or(z.literal("")),
  description: z.string().optional().or(z.literal("")),
  image_url: z.string().trim().optional().or(z.literal("")),
  category_id: z.string().min(1, "Vui lòng chọn danh mục"),
  status: z.enum(["ACTIVE", "INACTIVE"]),
  version: z.number().int().min(1).optional(),
});

export const adminVariantSchema = z.object({
  sku: z.string().trim().min(2, "SKU tối thiểu 2 ký tự").max(80),
  barcode: z.string().trim().max(80).optional().or(z.literal("")),
  variant_name: z.string().trim().min(2, "Tên cấu hình tối thiểu 2 ký tự").max(255),
  price_vnd: z.number({ error: "Giá bán phải là số" }).int().min(0, "Giá bán phải >= 0"),
  low_stock_threshold: z
    .number({ error: "Ngưỡng tồn thấp phải là số" })
    .int()
    .min(0, "Ngưỡng tồn thấp phải >= 0")
    .nullable()
    .optional(),
  status: z.enum(["ACTIVE", "INACTIVE"]),
  version: z.number().int().min(1).optional(),
});

export const adminUserCreateSchema = z
  .object({
    full_name: z.string().trim().min(2, "Họ và tên tối thiểu 2 ký tự").max(150),
    email: z.string().trim().email("Email không hợp lệ"),
    password: passwordPolicySchema,
    role: z.enum(["CUSTOMER", "STAFF"]),
    phone: z.string().trim().max(20).optional().or(z.literal("")),
  })
  .superRefine((data, ctx) => {
    checkPasswordNotEmail(data.password, data.email, ctx, ["password"]);
  });

export const adminUserUpdateSchema = z.object({
  full_name: z.string().trim().min(2, "Họ và tên tối thiểu 2 ký tự").max(150),
  phone: z.string().trim().max(20, "Số điện thoại tối đa 20 ký tự").optional().or(z.literal("")),
  staff_role_id: z
    .string()
    .refine((value) => value === "" || z.uuid().safeParse(value).success, "Vai trò không hợp lệ")
    .optional(),
});

export const adminCategorySchema = z.object({
  name: z.string().trim().min(2, "Tên danh mục tối thiểu 2 ký tự").max(150),
  description: z.string().trim().max(500).optional().or(z.literal("")),
  status: z.enum(["ACTIVE", "INACTIVE"]),
});

export const adminSpecDefinitionSchema = z.object({
  code: z
    .string()
    .trim()
    .min(1, "Vui lòng nhập mã thuộc tính")
    .max(64)
    .regex(/^[a-z0-9_]+$/i, "Mã chỉ gồm chữ cái, số và dấu gạch dưới (_)"),
  name: z.string().trim().min(1, "Vui lòng nhập tên thuộc tính").max(120),
  unit: z.string().trim().max(32).optional().or(z.literal("")),
  is_filterable: z.boolean(),
});

export const stockReceiptSchema = z.object({
  items: z
    .array(
      z.object({
        variant_id: z.string().min(1, "Vui lòng chọn biến thể"),
        quantity: z.number({ error: "Số lượng phải là số" }).int().min(1, "Số lượng tối thiểu là 1"),
      }),
    )
    .min(1, "Phiếu nhập cần ít nhất 1 sản phẩm"),
});

export const stockAdjustmentSchema = z.object({
  variant_id: z.string().min(1, "Vui lòng chọn biến thể"),
  quantity_delta: z
    .number({ error: "Độ lệch phải là số" })
    .int("Độ lệch phải là số nguyên")
    .refine((v) => v !== 0, "Độ lệch phải khác 0"),
  reason: z.string().trim().min(3, "Lý do tối thiểu 3 ký tự"),
});
