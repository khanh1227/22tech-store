import { useShippingQuoteQuery } from "../api/cart";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Check, ChevronLeft, ChevronRight, MapPin, Pencil, Plus } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useCart } from "../lib/cart";
import { useAddressesQuery } from "../api/auth";
import { useCartQuery } from "../api/cart";
import { useCheckoutMutation } from "../api/orders";
import { useFeatures } from "../api/features";
import { DisabledFeature } from "../disabledFeature";
import { newIdempotencyKey } from "../lib/api";
import { checkoutSchema } from "../lib/schemas";
import { applyServerFieldErrors } from "../lib/formErrors";
import { useToast } from "../lib/toast";
import {
  Card,
  Button,
  Alert,
  FormField,
  SectionHeader,
  PageHeader,
} from "../components";
import { formatVnd } from "../lib/formatters";
import { getProvinceName } from "../lib/vnProvinces";
import type { Address } from "../lib/types";
import { AddressModal } from "../components/AddressModal";
import { CheckoutSidebar } from "./checkout_parts";
import { EmptyState, Spinner } from "./shared";

type CheckoutValues = z.infer<typeof checkoutSchema>;
const paymentLabels = {
  SANDBOX: "Thanh toán online (VNPAY)",
  COD: "Thanh toán khi giao hàng (COD)",
  STORE: "Thanh toán tại cửa hàng",
};

export function CheckoutPage() {
  const { token } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [step, setStep] = useState(0);
  const [addrEditor, setAddrEditor] = useState<Address | "new" | null>(null);
  const addressesQuery = useAddressesQuery();
  const cartQuery = useCartQuery();
  const { data: cart } = cartQuery;
  const { selectedIds, hasExplicitSelection, removeIdsFromSelection } = useCart();
  const checkoutMutation = useCheckoutMutation();
  const { data: features } = useFeatures();
  const payAtStore = features?.pay_at_store === true;

  const itemsParam = searchParams.get("items");
  const checkoutItems = useMemo(() => {
    const allItems = cart?.items ?? [];
    if (itemsParam !== null) {
      const want = new Set(itemsParam.split(",").map((s) => s.trim()).filter(Boolean));
      return allItems.filter((it) => want.has(it.id));
    }
    if (hasExplicitSelection) {
      const want = new Set(selectedIds);
      return allItems.filter((it) => want.has(it.id));
    }
    return allItems;
  }, [cart?.items, hasExplicitSelection, itemsParam, selectedIds]);

  const cartItemIdsForApi = useMemo(() => {
    if (itemsParam === null && !hasExplicitSelection) return undefined;
    return checkoutItems.map((it) => it.id);
  }, [checkoutItems, hasExplicitSelection, itemsParam]);

  const selectedSubtotal = useMemo(
    () => checkoutItems.reduce((sum, it) => sum + it.line_total_vnd, 0),
    [checkoutItems],
  );

  const idemKeyRef = useRef<string>(newIdempotencyKey());
  const prevCartFingerprintRef = useRef<string | null>(null);

  const cartFingerprint = useMemo(
    () =>
      checkoutItems
        .map((i) => `${i.id}:${i.variant_id}:${i.quantity}`)
        .sort()
        .join("|"),
    [checkoutItems],
  );

  useEffect(() => {
    if (!cart) return;
    if (prevCartFingerprintRef.current === null) {
      prevCartFingerprintRef.current = cartFingerprint;
      return;
    }
    if (prevCartFingerprintRef.current !== cartFingerprint) {
      prevCartFingerprintRef.current = cartFingerprint;
      idemKeyRef.current = newIdempotencyKey();
    }
  }, [cart, cartFingerprint]);

  const {
    register,
    watch,
    setValue,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<CheckoutValues>({
    resolver: zodResolver(checkoutSchema),
    defaultValues: {
      fulfillment: "DELIVERY",
      payment_method: "COD",
      address_id: "",
      agree: false,
    },
  });

  const fulfillment = watch("fulfillment");
  const payment = watch("payment_method");
  const paymentOptions: CheckoutValues["payment_method"][] = fulfillment === "DELIVERY"
    ? ["SANDBOX", "COD"]
    : ["SANDBOX"];
  if (fulfillment === "PICKUP" || !payAtStore) paymentOptions.push("STORE");
  const storePaymentBlocked = payment === "STORE" && !payAtStore;
  const selectedAddressId = watch("address_id");
  const delivery = fulfillment === "DELIVERY";
  const selectedAddress = addressesQuery.data?.find((address) => address.id === selectedAddressId);
  const quote = useShippingQuoteQuery(
    selectedAddress?.id ?? "",
    delivery && checkoutItems.length > 0,
    cartItemIdsForApi,
  );
  const readyQuote = quote.data && !quote.isFetching && !quote.isError ? quote.data : undefined;
  const subtotal = (delivery ? readyQuote?.subtotal_vnd : undefined) ?? selectedSubtotal;
  const shippingFee = delivery ? readyQuote?.fee_vnd : 0;
  const total = delivery ? readyQuote?.total_vnd : selectedSubtotal;
  const quoteReady = !delivery || !!readyQuote;
  const shippingLabel = !delivery ? "Nhận tại cửa hàng"
    : shippingFee == null ? "—"
    : shippingFee === 0 ? "Miễn phí"
    : formatVnd(shippingFee);
  const agree = watch("agree");

  useEffect(() => {
    if (!delivery || selectedAddress || !addressesQuery.data) return;
    const defaultAddress = addressesQuery.data.find((address) => address.is_default) ?? addressesQuery.data[0];
    setValue("address_id", defaultAddress?.id ?? "");
  }, [addressesQuery.data, delivery, selectedAddress, setValue]);

  useEffect(() => {
    if (storePaymentBlocked) setValue("payment_method", "SANDBOX");
  }, [setValue, storePaymentBlocked]);

  async function onSubmit(values: CheckoutValues) {
    if (!token || step !== 2 || !checkoutItems.length || checkoutMutation.isPending || !quoteReady ||
      (values.payment_method === "STORE" && !payAtStore)) return;
    const payload: {
      fulfillment: "DELIVERY" | "PICKUP";
      payment_method: "SANDBOX" | "COD" | "STORE";
      address_id?: string;
      cart_item_ids?: string[];
    } = {
      fulfillment: values.fulfillment,
      payment_method: values.payment_method,
    };
    if (values.fulfillment === "DELIVERY") {
      payload.address_id = values.address_id;
    }
    if (cartItemIdsForApi !== undefined) {
      payload.cart_item_ids = cartItemIdsForApi;
    }

    try {
      const orderedIds = checkoutItems.map((it) => it.id);
      const res = await checkoutMutation.mutateAsync({
        payload,
        idempotencyKey: idemKeyRef.current,
      });
      removeIdsFromSelection(orderedIds);
      idemKeyRef.current = newIdempotencyKey();
      push("success", "Đặt hàng thành công!");
      navigate(
        res.next_action === "PAY_ONLINE" ? `/orders/${res.order.id}?pay=1` : `/orders/${res.order.id}`,
      );
    } catch (e) {
      push(
        "error",
        applyServerFieldErrors(e, setError, ["fulfillment", "payment_method", "address_id"]),
      );
    }
  }

  if (!token)
    return (
      <div className="page">
        <Alert kind="info">
          Vui lòng <Link to="/login">đăng nhập</Link>.
        </Alert>
      </div>
    );

  const crumbs = [{ label: "Giỏ hàng", to: "/cart" }, { label: "Đặt hàng" }];
  if (!cart?.items.length) {
    return (
      <div className="page page-compact">
        <PageHeader title="Đặt hàng" crumbs={crumbs} />
        {cartQuery.isLoading ? <Spinner /> : cartQuery.isError ? (
          <Alert>Không tải được giỏ hàng. <Button onClick={() => void cartQuery.refetch()}>Thử lại</Button></Alert>
        ) : (
          <EmptyState text="Giỏ hàng đang trống.">
            <Link className="btn btn-primary" to="/products">Xem sản phẩm</Link>
          </EmptyState>
        )}
      </div>
    );
  }
  if (!checkoutItems.length) {
    return (
      <div className="page page-compact">
        <PageHeader title="Đặt hàng" crumbs={crumbs} />
        <EmptyState text="Chưa có sản phẩm nào được chọn để đặt hàng.">
          <Link className="btn btn-primary" to="/cart">Chọn sản phẩm trong giỏ</Link>
        </EmptyState>
      </div>
    );
  }

  let shippingStatus;
  if (delivery) {
    if (addressesQuery.isLoading) shippingStatus = "Đang tải địa chỉ nhận hàng…";
    else if (addressesQuery.isError && !selectedAddress) shippingStatus = (
      <Alert>Không tải được địa chỉ. <Button type="button" variant="secondary" onClick={() => void addressesQuery.refetch()}>Thử lại</Button></Alert>
    );
    else if (!selectedAddress) shippingStatus = "Thêm hoặc chọn địa chỉ nhận hàng để xem phí vận chuyển.";
    else if (quote.isFetching) shippingStatus = "Đang tính phí vận chuyển…";
    else if (quote.isError) shippingStatus = (
      <Alert>Chưa tính được phí vận chuyển. <Button type="button" variant="secondary" onClick={() => void quote.refetch()}>Tính lại phí</Button></Alert>
    );
    else shippingStatus = readyQuote?.rule_name;
  }

  const hasStockIssue = checkoutItems.some(
    (it) => it.available_qty != null && it.quantity > it.available_qty,
  );

  const steps = [
    { label: "Xác nhận đơn" },
    { label: "Giao hàng & Thanh toán" },
    { label: "Xác nhận" },
  ];

  return (
    <div className="page page-compact">
      <PageHeader title="Đặt hàng" crumbs={crumbs} />

      <div className="checkout-grid">
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <div className="checkout-steps">
            {steps.map((s, i) => (
              <button
                key={i}
                type="button"
                disabled={i >= step}
                aria-current={i === step ? "step" : undefined}
                className={`checkout-step ${i === step ? "active" : i < step ? "done" : ""}`}
                onClick={() => setStep(i)}
              >
                <span className="step-num">{i + 1}</span>
                {s.label}
              </button>
            ))}
          </div>

          {step === 0 ? (
            <Card>
              <SectionHeader title="Kiểm tra đơn hàng" />
              {hasStockIssue ? (
                <Alert kind="error">
                  Một số sản phẩm trong giỏ vượt quá số lượng khả dụng. Vui lòng{" "}
                  <Link to="/cart">quay lại giỏ hàng</Link> để điều chỉnh trước khi tiếp tục.
                </Alert>
              ) : null}
              {checkoutItems.map((it) => (
                <div key={it.id} className="cart-summary-row" style={{ padding: ".4rem 0" }}>
                  <span>{it.variant_name ?? it.sku} × {it.quantity}</span>
                  <span>{formatVnd(it.line_total_vnd)}</span>
                </div>
              ))}
              <div style={{ display: "flex", justifyContent: "space-between", marginTop: ".75rem", paddingTop: ".75rem", borderTop: "1px solid var(--border)", fontWeight: 700 }}>
                <span>Tạm tính</span>
                <span>{formatVnd(subtotal)}</span>
              </div>
              <div style={{ marginTop: "1rem", display: "flex", gap: ".5rem", justifyContent: "flex-end" }}>
                <Link to="/cart" className="btn btn-secondary">
                  <ChevronLeft size={14} /> Sửa giỏ
                </Link>
                <Button type="button" variant="primary" disabled={hasStockIssue} onClick={() => setStep(1)}>
                  Tiếp tục <ChevronRight size={14} />
                </Button>
              </div>
            </Card>
          ) : null}

          {step === 1 ? (
            <Card>
              <SectionHeader title="Giao hàng & Thanh toán" />
              <div className="stack">
                <FormField label="Hình thức nhận hàng" error={errors.fulfillment?.message}>
                  <select
                    value={fulfillment}
                    onChange={(e) => {
                      const f = e.target.value as "DELIVERY" | "PICKUP";
                      setValue("fulfillment", f);
                      if (f === "PICKUP" && payment === "COD") setValue("payment_method", "SANDBOX");
                      if (f === "DELIVERY" && payment === "STORE") setValue("payment_method", "COD");
                    }}
                  >
                    <option value="DELIVERY">Giao tận nơi</option>
                    <option value="PICKUP">Nhận tại cửa hàng</option>
                  </select>
                </FormField>
                {fulfillment === "DELIVERY" ? (
                  <div className="stack" style={{ gap: ".5rem" }}>
                    <FormField label="Địa chỉ nhận hàng" error={errors.address_id?.message}>
                      {addressesQuery.isLoading ? (
                        <Spinner />
                      ) : (addressesQuery.data ?? []).length === 0 ? (
                        <div className="checkout-address-empty">
                          <span>Bạn chưa có địa chỉ nhận hàng. Hãy thêm địa chỉ mới để tính phí vận chuyển.</span>
                        </div>
                      ) : (
                        <div className="checkout-address-list" role="radiogroup" aria-label="Địa chỉ nhận hàng">
                          {(addressesQuery.data ?? []).map((a) => {
                            const active = selectedAddressId === a.id;
                            const provName = getProvinceName(a.province_code);
                            return (
                              <div
                                key={a.id}
                                className={`checkout-address-card ${active ? "active" : ""}`}
                              >
                                <label className="checkout-address-pick">
                                  <input
                                    type="radio"
                                    name="delivery_address_id"
                                    value={a.id}
                                    checked={active}
                                    onChange={() => setValue("address_id", a.id, { shouldValidate: true })}
                                  />
                                  <div className="checkout-address-body">
                                    <div className="checkout-address-head">
                                      <strong>{a.recipient_name}</strong>
                                      <span className="muted">· {a.phone}</span>
                                      {a.is_default ? <span className="addr-badge-default">Mặc định</span> : null}
                                      {provName ? <span className="addr-badge-prov">{provName}</span> : null}
                                    </div>
                                    <div className="checkout-address-text">
                                      <MapPin size={13} style={{ flex: "none", marginTop: 2 }} />
                                      <span>{a.full_address}</span>
                                    </div>
                                  </div>
                                </label>
                                <button
                                  type="button"
                                  className="btn btn-sm btn-ghost checkout-address-edit"
                                  aria-label={`Sửa địa chỉ ${a.full_address}`}
                                  onClick={() => setAddrEditor(a)}
                                >
                                  <Pencil size={13} /> Sửa
                                </button>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </FormField>
                    <div>
                      <Button type="button" variant="outline" onClick={() => setAddrEditor("new")}>
                        <Plus size={14} /> Thêm địa chỉ mới
                      </Button>
                    </div>
                  </div>
                ) : null}
                <fieldset className="checkout-payments" aria-describedby={errors.payment_method ? "checkout-payment-error" : undefined}>
                  <legend className="form-label">Phương thức thanh toán</legend>
                  {paymentOptions.map((method) => {
                    const disabled = method === "STORE" && !payAtStore;
                    const option = (
                      <label key={method}>
                        <input type="radio" name="payment_method" value={method} disabled={disabled}
                          checked={payment === method} onChange={() => setValue("payment_method", method, { shouldValidate: true })} />
                        {paymentLabels[method]}
                      </label>
                    );
                    return disabled ? <DisabledFeature key={method}>{option}</DisabledFeature> : option;
                  })}
                  {errors.payment_method && <div id="checkout-payment-error" role="alert">{errors.payment_method.message}</div>}
                </fieldset>
              </div>
              <div style={{ marginTop: "1rem", display: "flex", gap: ".5rem", justifyContent: "space-between" }}>
                <Button type="button" variant="secondary" onClick={() => setStep(0)}>
                  <ChevronLeft size={14} /> Quay lại
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  onClick={() => setStep(2)}
                  disabled={!quoteReady}
                >
                  Tiếp tục <ChevronRight size={14} />
                </Button>
              </div>
            </Card>
          ) : null}

          {step === 2 ? (
            <Card>
              <SectionHeader title="Xác nhận đặt hàng" />
              <div className="grid-2" style={{ gap: "var(--sp-4)", marginBottom: "var(--sp-3)" }}>
                <div className="stack" style={{ gap: "0.4rem" }}>
                  <div className="muted" style={{ fontSize: "0.8rem", fontWeight: 600, textTransform: "uppercase" }}>Giao nhận</div>
                  <div><strong>{fulfillment === "DELIVERY" ? "Giao tận nơi" : "Nhận tại cửa hàng"}</strong></div>
                  {delivery && selectedAddress ? (
                    <>
                      <div>{selectedAddress.recipient_name} · {selectedAddress.phone}</div>
                      <div className="muted">{selectedAddress.full_address}</div>
                    </>
                  ) : null}
                </div>
                <div className="stack" style={{ gap: "0.4rem" }}>
                  <div className="muted" style={{ fontSize: "0.8rem", fontWeight: 600, textTransform: "uppercase" }}>Thanh toán &amp; Chi phí</div>
                  <div className="cart-summary-row"><span className="muted">Phương thức</span><span>{paymentLabels[payment]}</span></div>
                  <div className="cart-summary-row"><span className="muted">Tạm tính</span><span>{formatVnd(subtotal)}</span></div>
                  <div className="cart-summary-row"><span className="muted">Vận chuyển</span><span>{shippingLabel}</span></div>
                  <div className="cart-summary-row" style={{ fontWeight: 700, paddingTop: "0.25rem", borderTop: "1px solid var(--border)" }}>
                    <span>Tổng thanh toán</span>
                    <span style={{ color: "var(--accent-dark)" }}>{total == null ? "—" : formatVnd(total)}</span>
                  </div>
                </div>
              </div>
              <div className="stack">
                <FormField error={errors.agree?.message}>
                  <label style={{ display: "flex", alignItems: "center", gap: ".5rem", fontSize: ".9rem", marginTop: ".25rem" }}>
                    <input type="checkbox" {...register("agree")} />
                    Tôi đã kiểm tra thông tin đặt hàng
                  </label>
                </FormField>
              </div>
              <div style={{ marginTop: "1rem", display: "flex", gap: ".5rem", justifyContent: "space-between" }}>
                <Button type="button" variant="secondary" onClick={() => setStep(1)}>
                  <ChevronLeft size={14} /> Quay lại
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={!agree || checkoutMutation.isPending || !quoteReady || storePaymentBlocked}
                >
                  {checkoutMutation.isPending ? "Đang xử lý…" : "Xác nhận đặt hàng"} <Check size={16} />
                </Button>
              </div>
            </Card>
          ) : null}
        </form>

        <div>
          <CheckoutSidebar cart={checkoutItems} subtotal={subtotal} total={total} shipping={shippingLabel} status={shippingStatus} />
        </div>
      </div>

      {addrEditor && (
        <AddressModal
          address={addrEditor === "new" ? undefined : addrEditor}
          onClose={() => setAddrEditor(null)}
          onSaved={(address) => setValue("address_id", address.id, { shouldValidate: true })}
        />
      )}
    </div>
  );
}
