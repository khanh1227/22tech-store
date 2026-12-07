import { useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useAuth } from "../lib/auth";
import { api } from "../lib/api";
import { useToast } from "../lib/toast";
import { loginSchema, registerSchema } from "../lib/schemas";
import { applyServerFieldErrors } from "../lib/formErrors";
import { Button, Alert, FormField } from "../components";
import { TorusMark } from "../components/common/TorusMark";

type LoginValues = z.infer<typeof loginSchema>;
type RegisterValues = z.infer<typeof registerSchema>;

function resolveReturnUrl(
  searchParams: URLSearchParams,
  state: unknown,
): string {
  const fromQuery = searchParams.get("next");
  const fromState = (state as { from?: string } | null)?.from;
  const candidate = fromQuery || fromState || "/account";
  return candidate.startsWith("/") && !candidate.startsWith("//") ? candidate : "/account";
}

export function LoginPage() {
  const { login } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const [serverError, setServerError] = useState("");

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  async function onSubmit(values: LoginValues) {
    setServerError("");
    try {
      await login(values.email, values.password);
      push("success", "Đăng nhập thành công!");
      navigate(resolveReturnUrl(searchParams, location.state), { replace: true });
    } catch (err) {
      setServerError(applyServerFieldErrors(err, setError, ["email", "password"]));
    }
  }

  return (
    <div className="page auth-page">
      <div className="auth-card">
        <div className="auth-card-header">
          <Link to="/" className="auth-logo brand-interactive">
            <TorusMark size={42} /> 22Tech
          </Link>
          <div className="auth-sub">Cửa hàng thiết bị công nghệ</div>
        </div>
        <div className="auth-card-body">
          <h1 style={{ margin: 0, fontSize: "1.3rem" }}>Đăng nhập</h1>
          <Alert kind="error">{serverError}</Alert>
          <form onSubmit={handleSubmit(onSubmit)} className="stack" noValidate>
            <FormField label="Email" error={errors.email?.message}>
              <input
                type="email"
                placeholder="you@example.com"
                {...register("email")}
              />
            </FormField>
            <FormField label="Mật khẩu" error={errors.password?.message}>
              <input
                type="password"
                placeholder="••••••••"
                {...register("password")}
              />
            </FormField>
            <Button variant="primary" type="submit" disabled={isSubmitting}>
              {isSubmitting ? "Đang đăng nhập…" : "Đăng nhập"}
            </Button>
          </form>
          <div className="auth-switch">
            <Link to="/forgot-password">Quên mật khẩu?</Link> · Chưa có tài khoản?{" "}
            <Link to="/register">Đăng ký</Link>
          </div>
          <div className="dev-note">
            <strong>Tài khoản demo:</strong><br />
            Admin: <code>admin@httt01.dev</code> / <code>Admin@12345</code><br />
            Staff: <code>staff@httt01.dev</code> / <code>Staff@12345</code><br />
            Customer: <code>customer@httt01.dev</code> / <code>Customer@12345</code>
          </div>
        </div>
      </div>
    </div>
  );
}

export function RegisterPage() {
  const { login } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const [serverError, setServerError] = useState("");

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { full_name: "", email: "", password: "", phone: "" },
  });

  async function onSubmit(values: RegisterValues) {
    setServerError("");
    try {
      await api.register({
        full_name: values.full_name,
        email: values.email,
        password: values.password,
        phone: values.phone ? values.phone : undefined,
      });
      await login(values.email, values.password);
      push("success", "Đăng ký thành công!");
      navigate(resolveReturnUrl(searchParams, location.state), { replace: true });
    } catch (err) {
      setServerError(
        applyServerFieldErrors(err, setError, ["full_name", "email", "password", "phone"]),
      );
    }
  }

  return (
    <div className="page auth-page">
      <div className="auth-card">
        <div className="auth-card-header">
          <Link to="/" className="auth-logo brand-interactive">
            <TorusMark size={42} /> 22Tech
          </Link>
          <div className="auth-sub">Tạo tài khoản</div>
        </div>
        <div className="auth-card-body">
          <h1 style={{ margin: 0, fontSize: "1.3rem" }}>Đăng ký</h1>
          <Alert kind="error">{serverError}</Alert>
          <form onSubmit={handleSubmit(onSubmit)} className="stack" noValidate>
            <FormField label="Họ và tên" error={errors.full_name?.message}>
              <input placeholder="Nguyễn Văn A" {...register("full_name")} />
            </FormField>
            <FormField label="Email" error={errors.email?.message}>
              <input type="email" placeholder="you@example.com" {...register("email")} />
            </FormField>
            <FormField
              label="Mật khẩu"
              hint="Tối thiểu 10 ký tự, gồm chữ cái và chữ số"
              error={errors.password?.message}
            >
              <input type="password" {...register("password")} />
            </FormField>
            <FormField label="Điện thoại (tuỳ chọn)" error={errors.phone?.message}>
              <input placeholder="0912345678" {...register("phone")} />
            </FormField>
            <Button variant="primary" type="submit" disabled={isSubmitting}>
              {isSubmitting ? "Đang đăng ký…" : "Đăng ký"}
            </Button>
          </form>
          <div className="auth-switch">
            Đã có tài khoản? <Link to="/login">Đăng nhập</Link>
          </div>
        </div>
      </div>
    </div>
  );
}
