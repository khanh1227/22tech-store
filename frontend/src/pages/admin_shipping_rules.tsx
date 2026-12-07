import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Plus, Pencil, Trash2 } from "lucide-react";
import { z } from "zod";
import { useShippingRuleMutations, useShippingRulesQuery } from "../api/admin";
import { Alert, Button, FormField, Modal, PageHeader, useConfirm } from "../components";
import { AdminPagination } from "../components/admin/AdminListControls";
import { useAdminUnsavedChanges } from "../components/admin/AdminUnsavedChanges";
import type { components } from "../lib/api-schema";
import { formatVnd } from "../lib/formatters";
import { useToast } from "../lib/toast";
import { VN_PROVINCES } from "../lib/vnProvinces";
import { Spinner } from "./shared";

type Rule = components["schemas"]["ShippingRuleOut"];
const money = z.number().int().min(0).max(Number.MAX_SAFE_INTEGER);
const schema = z.object({
  name: z.string().trim().min(2, "Nhập tên quy tắc").max(150),
  province_code: z.string().trim().max(32),
  base_fee_vnd: money,
  per_item_fee_vnd: money,
  free_threshold_vnd: money.optional(),
  active: z.boolean(),
  priority: z.number().int().min(-2147483648).max(2147483647),
});
type Values = z.infer<typeof schema>;

const PRESETS: Array<{ label: string; values: Partial<Values> }> = [
  { label: "Nội thành HN (20k)", values: { name: "Nội thành Hà Nội", province_code: "HN", base_fee_vnd: 20000, per_item_fee_vnd: 0, free_threshold_vnd: 500000, priority: 10 } },
  { label: "Nội thành HCM (20k)", values: { name: "Nội thành TP.HCM", province_code: "HCM", base_fee_vnd: 20000, per_item_fee_vnd: 0, free_threshold_vnd: 500000, priority: 10 } },
  { label: "Toàn quốc (30k)", values: { name: "Toàn quốc tiêu chuẩn", province_code: "", base_fee_vnd: 30000, per_item_fee_vnd: 0, free_threshold_vnd: 800000, priority: 0 } },
  { label: "Miễn phí ship", values: { name: "Miễn phí vận chuyển", province_code: "", base_fee_vnd: 0, per_item_fee_vnd: 0, free_threshold_vnd: undefined, priority: 5 } },
];

function RuleEditor({ rule, onClose }: { rule?: Rule; onClose: () => void }) {
  const { save } = useShippingRuleMutations();
  const { push } = useToast();
  const { register, handleSubmit, setValue, formState: { errors, isDirty } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: rule?.name ?? "",
      province_code: rule?.province_code ?? "",
      base_fee_vnd: rule?.base_fee_vnd ?? 30000,
      per_item_fee_vnd: rule?.per_item_fee_vnd ?? 0,
      free_threshold_vnd: rule?.free_threshold_vnd ?? undefined,
      active: rule?.active ?? true,
      priority: rule?.priority ?? 0,
    },
  });
  useAdminUnsavedChanges(isDirty);

  async function submit(values: Values) {
    try {
      await save.mutateAsync({
        rule,
        input: { ...values, province_code: values.province_code || null, free_threshold_vnd: values.free_threshold_vnd ?? null },
      });
      push("success", "Đã lưu quy tắc vận chuyển.");
      onClose();
    } catch {
      // The mutation error appears in the form.
    }
  }

  return (
    <Modal open onClose={() => {
      if (!isDirty || window.confirm("Bỏ quy tắc vận chuyển chưa lưu?")) onClose();
    }} title={rule ? "Sửa quy tắc vận chuyển" : "Thêm quy tắc vận chuyển"}>
      <form onSubmit={handleSubmit(submit)} className="stack">
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", alignItems: "center" }}>
          <span className="muted" style={{ fontSize: "0.8rem" }}>Gợi ý nhanh:</span>
          {PRESETS.map((preset) => (
            <Button
              key={preset.label}
              type="button"
              variant="secondary"
              style={{ padding: "0.25rem 0.6rem", fontSize: "0.8rem" }}
              onClick={() => {
                (Object.entries(preset.values) as [keyof Values, Values[keyof Values]][]).forEach(([k, v]) => {
                  setValue(k, v, { shouldDirty: true, shouldValidate: true });
                });
              }}
            >
              {preset.label}
            </Button>
          ))}
        </div>
        <div className="grid-2" style={{ gap: "var(--sp-3)" }}>
          <FormField label="Tên quy tắc" error={errors.name?.message}><input {...register("name")} /></FormField>
          <FormField label="Tỉnh/thành" hint="Chọn Mặc định để áp dụng toàn quốc." error={errors.province_code?.message}>
            <select {...register("province_code")}>
              <option value="">Mặc định (Tất cả tỉnh/thành)</option>
              {VN_PROVINCES.map((p) => (
                <option key={p.code} value={p.code}>{p.name} ({p.code})</option>
              ))}
            </select>
          </FormField>
          <FormField label="Phí cố định (₫)" error={errors.base_fee_vnd?.message}>
            <input type="number" min="0" {...register("base_fee_vnd", { valueAsNumber: true })} />
          </FormField>
          <FormField label="Phí mỗi sản phẩm (₫)" error={errors.per_item_fee_vnd?.message}>
            <input type="number" min="0" {...register("per_item_fee_vnd", { valueAsNumber: true })} />
          </FormField>
          <FormField label="Ngưỡng miễn phí (₫)" error={errors.free_threshold_vnd?.message}>
            <input type="number" min="0" {...register("free_threshold_vnd", { setValueAs: (value) => value === "" ? undefined : Number(value) })} />
          </FormField>
          <FormField label="Độ ưu tiên" error={errors.priority?.message}>
            <input type="number" {...register("priority", { valueAsNumber: true })} />
          </FormField>
        </div>
        <label style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <input type="checkbox" {...register("active")} /> Đang áp dụng
        </label>
        {save.error && <Alert>{save.error.message}</Alert>}
        <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.5rem" }}>
          <Button type="button" variant="secondary" onClick={onClose}>Hủy</Button>
          <Button type="submit" disabled={save.isPending}>Lưu quy tắc</Button>
        </div>
      </form>
    </Modal>
  );
}

export default function ShippingRulesPage() {
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  const { data, isLoading, error } = useShippingRulesQuery(page);
  const { remove } = useShippingRuleMutations();
  const { push } = useToast();
  const confirm = useConfirm();

  function requestDelete(rule: Rule) {
    confirm.request(`Xóa quy tắc “${rule.name}”?`, () => {
      remove.mutate(rule, {
        onSuccess: () => {
          push("success", "Đã xóa quy tắc.");
          if (page > 1 && data?.items.length === 1) setPage(page - 1);
        },
        onError: (error) => push("error", error.message),
      });
    });
  }

  return (
    <>
      <div className="page" style={{ padding: "var(--sp-5)" }}>
        <PageHeader
          title="Phí vận chuyển"
          crumbs={[{ label: "Admin", to: "/admin" }, { label: "Phí vận chuyển" }]}
          action={<Button onClick={() => setEditing("new")}><Plus size={16} /> Thêm quy tắc</Button>}
        />
        {isLoading && <Spinner />}
        {error && <Alert>{error.message}</Alert>}
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Tên</th><th>Mã tỉnh/thành</th><th>Phí cố định</th><th>Phí mỗi sản phẩm</th><th>Ngưỡng miễn phí</th><th>Ưu tiên</th><th>Trạng thái</th><th>Thao tác</th></tr></thead>
            <tbody>{data?.items.map((rule) => (
              <tr key={rule.id}>
                <td>{rule.name}</td><td>{rule.province_code || "Mặc định"}</td>
                <td>{formatVnd(rule.base_fee_vnd)}</td><td>{formatVnd(rule.per_item_fee_vnd)}</td>
                <td>{rule.free_threshold_vnd == null ? "—" : formatVnd(rule.free_threshold_vnd)}</td>
                <td>{rule.priority}</td><td>{rule.active ? "Đang áp dụng" : "Đã tắt"}</td>
                <td>
                  <Button variant="secondary" aria-label={`Sửa ${rule.name}`} onClick={() => setEditing(rule)}><Pencil size={16} /></Button>
                  <Button variant="danger" aria-label={`Xóa ${rule.name}`} disabled={remove.isPending} onClick={() => requestDelete(rule)}><Trash2 size={16} /></Button>
                </td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        {data?.total === 0 && <p>Chưa có quy tắc vận chuyển.</p>}
        <AdminPagination
          page={page}
          pageSize={data?.page_size ?? 50}
          total={data?.total}
          onPageChange={setPage}
        />
      </div>
      {editing && <RuleEditor rule={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
      {confirm.node}
    </>
  );
}
