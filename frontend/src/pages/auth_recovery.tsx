import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useAuth } from "../lib/auth";
import {
  useConfirmVerifyEmailMutation,
  useForgotPasswordMutation,
  useResetPasswordMutation,
} from "../api/auth";
import { useToast } from "../lib/toast";
import { forgotPasswordSchema, resetPasswordSchema } from "../lib/schemas";
import { applyServerFieldErrors } from "../lib/formErrors";
import { Alert, Button, FormField } from "../components";
import { TorusMark } from "../components/common/TorusMark";
import { Spinner } from "./shared";

type ForgotValues = z.infer<typeof forgotPasswordSchema>;
type ResetValues = z.infer<typeof resetPasswordSchema>;

export function ForgotPasswordPage() {
  const { push } = useToast();
  const [sent, setSent] = useState(false);
  const [serverError, setServerError] = useState("");
  const forgotMutation = useForgotPasswordMutation();

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<ForgotValues>({
    resolver: zodResolver(forgotPasswordSchema),
    defaultValues: { email: "" },
  });

  async function onSubmit(values: ForgotValues) {
    setServerError("");
    try {
      await forgotMutation.mutateAsync(values.email);
      setSent(true);
      push("success", "Nếu email tồn tại, hướng dẫn đặt lại mật khẩu đã được gửi.");
    } catch (err) {
      setServerError(applyServerFieldErrors(err, setError, ["email"]));
    }
  }

  return (
    <div className="page auth-page">
      <div className="auth-card">
        <div className="auth-card-header">
          <Link to="/" className="auth-logo brand-interactive">
            <TorusMark size={42} /> 22Tech
          </Link>
          <div className="auth-sub">Khôi phục mật khẩu</div>
        </div>
        <div className="auth-card-body">
          <h1 style={{ margin: 0, fontSize: "1.3rem" }}>Quên mật khẩu</h1>
          <Alert kind="error">{serverError}</Alert>
          {sent ? (
            <Alert kind="success">
              Nếu địa chỉ email hợp lệ trong hệ thống, chúng tôi đã gửi liên kết đặt lại mật khẩu (hiệu lực 30 phút).
            </Alert>
          ) : (
            <form onSubmit={handleSubmit(onSubmit)} className="stack" noValidate>
              <FormField label="Email tài khoản" error={errors.email?.message}>
                <input type="email" placeholder="you@example.com" {...register("email")} />
              </FormField>
              <Button variant="primary" type="submit" disabled={forgotMutation.isPending}>
                {forgotMutation.isPending ? "Đang gửi…" : "Gửi hướng dẫn"}
              </Button>
            </form>
          )}
          <div className="auth-switch">
            <Link to="/login">Quay lại đăng nhập</Link>
          </div>
        </div>
      </div>
    </div>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const { push } = useToast();
  const tokenParam = params.get("token") ?? "";
  const [done, setDone] = useState(false);
  const [serverError, setServerError] = useState("");
  const resetMutation = useResetPasswordMutation();

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<ResetValues>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: { new_password: "", confirm_password: "" },
  });

  async function onSubmit(values: ResetValues) {
    setServerError("");
    try {
      await resetMutation.mutateAsync({
        token: tokenParam,
        new_password: values.new_password,
      });
      setDone(true);
      push("success", "Đặt lại mật khẩu thành công!");
    } catch (err) {
      setServerError(applyServerFieldErrors(err, setError, ["new_password"]));
    }
  }

  return (
    <div className="page auth-page">
      <div className="auth-card">
        <div className="auth-card-header">
          <Link to="/" className="auth-logo brand-interactive">
            <TorusMark size={42} /> 22Tech
          </Link>
          <div className="auth-sub">Đặt lại mật khẩu mới</div>
        </div>
        <div className="auth-card-body">
          <h1 style={{ margin: 0, fontSize: "1.3rem" }}>Đặt lại mật khẩu</h1>
          <Alert kind="error">{serverError}</Alert>
          {!tokenParam ? (
            <Alert kind="error">Thiếu mã xác thực đặt lại mật khẩu.</Alert>
          ) : done ? (
            <>
              <Alert kind="success">Mật khẩu đã được cập nhật. Bạn có thể đăng nhập lại.</Alert>
              <Link to="/login" className="btn btn-primary">
                Đăng nhập
              </Link>
            </>
          ) : (
            <form onSubmit={handleSubmit(onSubmit)} className="stack" noValidate>
              <FormField
                label="Mật khẩu mới"
                hint="Tối thiểu 10 ký tự, gồm chữ cái và chữ số"
                error={errors.new_password?.message}
              >
                <input type="password" {...register("new_password")} />
              </FormField>
              <FormField label="Xác nhận mật khẩu" error={errors.confirm_password?.message}>
                <input type="password" {...register("confirm_password")} />
              </FormField>
              <Button variant="primary" type="submit" disabled={resetMutation.isPending}>
                {resetMutation.isPending ? "Đang cập nhật…" : "Cập nhật mật khẩu"}
              </Button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}

export function VerifyEmailPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const tokenParam = params.get("token") ?? "";
  const confirmMutation = useConfirmVerifyEmailMutation();
  const startedRef = useRef<string | null>(null);
  const [status, setStatus] = useState<"loading" | "ok" | "err">(
    tokenParam ? "loading" : "err",
  );
  const [message, setMessage] = useState(
    tokenParam ? "" : "Thiếu mã xác minh email.",
  );

  useEffect(() => {
    if (!tokenParam || startedRef.current === tokenParam) return;
    startedRef.current = tokenParam;
    confirmMutation
      .mutateAsync(tokenParam)
      .then(() => {
        setStatus("ok");
        setMessage("Xác minh địa chỉ email thành công!");
      })
      .catch((err) => {
        setStatus("err");
        setMessage((err as Error).message);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tokenParam]);

  return (
    <div className="page auth-page">
      <div className="auth-card">
        <div className="auth-card-header">
          <Link to="/" className="auth-logo brand-interactive">
            <TorusMark size={42} /> 22Tech
          </Link>
          <div className="auth-sub">Xác minh email</div>
        </div>
        <div className="auth-card-body">
          <h1 style={{ margin: 0, fontSize: "1.3rem" }}>Xác minh địa chỉ email</h1>
          {status === "loading" ? <Spinner /> : null}
          {status === "ok" ? <Alert kind="success">{message}</Alert> : null}
          {status === "err" ? <Alert kind="error">{message}</Alert> : null}
          <div style={{ marginTop: "1rem", display: "flex", gap: "0.5rem" }}>
            {user ? (
              <Link to="/account" className="btn btn-primary">
                Về tài khoản
              </Link>
            ) : (
              <>
                <Link to="/" className="btn btn-primary">
                  Về trang chủ
                </Link>
                <Link to="/login" className="btn btn-secondary">
                  Đăng nhập
                </Link>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
