import type { ReactNode } from "react";
import { Button, FormField } from "../../components";
import { useQueryParams } from "../../hooks/useQueryParams";

export function useAdminListFilters() {
  const [params, setParams] = useQueryParams();
  const requestedPage = Number(params.page ?? 1);
  const page = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;
  return {
    params,
    page,
    setFilters: (filters: Record<string, string | undefined>) => setParams({ ...filters, page: undefined }),
    setPage: (pageNumber: number) => setParams({ page: pageNumber === 1 ? undefined : String(pageNumber) }),
  };
}

export function AdminListFilters({
  search, placeholder, onSearch, onClear, children,
}: {
  search: string;
  placeholder: string;
  onSearch: (value: string) => void;
  onClear: () => void;
  children: ReactNode;
}) {
  return (
    <form className="admin-list-filters" aria-label="Bộ lọc danh sách" onSubmit={(event) => {
      event.preventDefault();
      const formData = new FormData(event.currentTarget);
      onSearch(String(formData.get("search") ?? "").trim());
    }}>
      <FormField label="Từ khóa">
        <input type="search" key={search} name="search" maxLength={150} placeholder={placeholder} defaultValue={search} />
      </FormField>
      {children}
      <div className="admin-list-filter-actions">
        <Button type="submit" variant="secondary">Tìm kiếm</Button>
        <Button type="button" variant="ghost" onClick={(event) => {
          event.currentTarget.form?.reset();
          onClear();
        }}>Xóa bộ lọc</Button>
      </div>
    </form>
  );
}

export function AdminPagination({
  page, pageSize, total, onPageChange,
}: {
  page: number;
  pageSize: number;
  total: number | undefined;
  onPageChange: (page: number) => void;
}) {
  if (total === undefined || (total <= pageSize && page === 1)) return null;
  const maxPage = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav className="admin-pagination" aria-label="Phân trang danh sách">
      <span className="muted">Trang {page} / {maxPage}</span>
      <Button variant="secondary" disabled={page <= 1} onClick={() => onPageChange(Math.min(page - 1, maxPage))}>Trang trước</Button>
      <Button variant="secondary" disabled={page >= maxPage} onClick={() => onPageChange(page + 1)}>Trang sau</Button>
    </nav>
  );
}
