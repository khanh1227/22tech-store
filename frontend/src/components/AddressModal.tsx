import { useId } from "react";
import { useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { MapPin, UserCheck } from "lucide-react";
import { Button, FormField, Modal } from "../components";
import { useCreateAddressMutation, useUpdateAddressMutation } from "../api/auth";
import { useAuth } from "../lib/auth";
import { applyServerFieldErrors } from "../lib/formErrors";
import { addressFormSchema } from "../lib/schemas";
import { useToast } from "../lib/toast";
import type { Address } from "../lib/types";
import {
  composeFullAddress,
  getProvinceName,
  splitAddressParts,
  VN_PROVINCES,
} from "../lib/vnProvinces";

type AddressValues = z.infer<typeof addressFormSchema>;

export function AddressModal({ address, onClose, onSaved }: {
  address?: Address;
  onClose: () => void;
  onSaved?: (address: Address) => void;
}) {
  const id = useId();
  const { push } = useToast();
  const { user } = useAuth();
  const createAddress = useCreateAddressMutation();
  const updateAddress = useUpdateAddressMutation();
  const pending = createAddress.isPending || updateAddress.isPending;

  const initialParts = splitAddressParts(address?.full_address, address?.province_code);
  const {
    register,
    control,
    setValue,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<AddressValues>({
    resolver: zodResolver(addressFormSchema),
    defaultValues: {
      recipient_name: address?.recipient_name ?? user?.full_name ?? "",
      phone: address?.phone ?? user?.phone ?? "",
      province_code: initialParts.province_code,
      area: initialParts.area,
      street: initialParts.street,
      is_default: address?.is_default ?? false,
    },
  });

  const watched = useWatch({ control });
  const composedPreview = composeFullAddress({
    street: watched.street ?? "",
    area: watched.area,
    provinceCode: watched.province_code,
  });
  const selectedProvinceName = getProvinceName(watched.province_code);

  function fillFromProfile() {
    if (user?.full_name) setValue("recipient_name", user.full_name, { shouldValidate: true });
    if (user?.phone) setValue("phone", user.phone, { shouldValidate: true });
  }

  async function save(values: AddressValues) {
    try {
      const provinceCode = values.province_code.trim().toUpperCase() || null;
      const fullAddress = composeFullAddress({
        street: values.street,
        area: values.area,
        provinceCode: provinceCode ?? undefined,
      });
      const payload = {
        recipient_name: values.recipient_name.trim(),
        phone: values.phone.trim(),
        full_address: fullAddress,
        province_code: provinceCode,
        is_default: values.is_default,
      };
      const saved = address
        ? await updateAddress.mutateAsync({
            id: address.id,
            data: payload,
          })
        : await createAddress.mutateAsync(payload);
      push("success", address ? "Đã cập nhật địa chỉ." : "Đã thêm địa chỉ.");
      onSaved?.(saved);
      onClose();
    } catch (error) {
      push(
        "error",
        applyServerFieldErrors(error, setError, [
          "recipient_name",
          "phone",
          "street",
          "province_code",
        ]),
      );
    }
  }

  return (
    <Modal
      open
      title={address ? "Sửa địa chỉ nhận hàng" : "Thêm địa chỉ nhận hàng"}
      onClose={() => { if (!pending) onClose(); }}
      footer={
        <>
          <Button type="button" variant="secondary" onClick={onClose} disabled={pending}>Hủy</Button>
          <Button type="submit" form={id} variant="primary" disabled={pending}>
            {pending ? "Đang lưu…" : onSaved ? "Lưu & chọn" : "Lưu địa chỉ"}
          </Button>
        </>
      }
    >
      <form id={id} onSubmit={handleSubmit(save)} className="stack" noValidate>
        {!address && (user?.full_name || user?.phone) ? (
          <div style={{ display: "flex", justifyContent: "flex-end" }}>
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              onClick={fillFromProfile}
              style={{ fontSize: "0.78rem" }}
            >
              <UserCheck size={13} /> Điền từ hồ sơ tài khoản
            </button>
          </div>
        ) : null}

        <div className="grid-2">
          <FormField label="Người nhận" error={errors.recipient_name?.message}>
            <input placeholder="Họ và tên người nhận" autoComplete="shipping name" {...register("recipient_name")} />
          </FormField>
          <FormField label="Số điện thoại" error={errors.phone?.message}>
            <input type="tel" placeholder="VD: 0912345678" autoComplete="shipping tel" {...register("phone")} />
          </FormField>
        </div>

        <div className="grid-2">
          <FormField
            label="Tỉnh / Thành phố"
            error={errors.province_code?.message}
          >
            <select {...register("province_code")} autoComplete="shipping address-level1">
              <option value="">— Chọn Tỉnh / Thành phố —</option>
              {VN_PROVINCES.map((p) => (
                <option key={p.code} value={p.code}>
                  {p.name} ({p.code})
                </option>
              ))}
            </select>
          </FormField>
          <FormField
            label="Quận / Huyện, Phường / Xã"
            error={errors.area?.message}
          >
            <input
              placeholder="VD: Quận 1, P. Bến Nghé"
              autoComplete="shipping address-level2"
              {...register("area")}
            />
          </FormField>
        </div>

        <FormField
          label="Số nhà, tên đường, tòa nhà"
          error={errors.street?.message}
        >
          <input
            placeholder="VD: 123 Nguyễn Huệ"
            autoComplete="shipping street-address"
            {...register("street")}
          />
        </FormField>

        {composedPreview ? (
          <div className="address-preview">
            <MapPin size={14} style={{ flex: "none", marginTop: 2 }} />
            <div>
              <div style={{ fontWeight: 600 }}>{composedPreview}</div>
              {selectedProvinceName ? (
                <div className="muted" style={{ fontSize: "0.75rem" }}>
                  Khu vực tính phí vận chuyển: {selectedProvinceName} ({watched.province_code})
                </div>
              ) : null}
            </div>
          </div>
        ) : null}

        <label className="address-default">
          <input type="checkbox" {...register("is_default")} /> Đặt làm địa chỉ mặc định
        </label>
      </form>
    </Modal>
  );
}
