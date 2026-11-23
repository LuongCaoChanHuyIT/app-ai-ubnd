import type { ShouldRevalidateFunctionArgs } from "react-router";

export function shouldRevalidateWorkspaceLayout({
  currentUrl,
  nextUrl,
  formMethod,
  defaultShouldRevalidate,
}: ShouldRevalidateFunctionArgs): boolean {
  if (formMethod) return defaultShouldRevalidate;
  if (currentUrl.href === nextUrl.href) return true;
  if (
    currentUrl.pathname === nextUrl.pathname &&
    (currentUrl.searchParams.get("dept") ?? "") ===
      (nextUrl.searchParams.get("dept") ?? "")
  ) {
    return false;
  }
  return defaultShouldRevalidate;
}

export function shouldRevalidateM04({
  currentUrl,
  nextUrl,
  formMethod,
  defaultShouldRevalidate,
}: ShouldRevalidateFunctionArgs): boolean {
  if (formMethod) return defaultShouldRevalidate;
  if (currentUrl.href === nextUrl.href) return true;
  if (
    currentUrl.pathname === nextUrl.pathname &&
    (currentUrl.searchParams.get("dept") ?? "") ===
      (nextUrl.searchParams.get("dept") ?? "") &&
    (currentUrl.searchParams.get("q") ?? "") ===
      (nextUrl.searchParams.get("q") ?? "") &&
    (currentUrl.searchParams.get("tier") ?? "") ===
      (nextUrl.searchParams.get("tier") ?? "")
  ) {
    return false;
  }
  return defaultShouldRevalidate;
}

export function shouldRevalidateM07({
  currentUrl,
  nextUrl,
  formMethod,
  defaultShouldRevalidate,
}: ShouldRevalidateFunctionArgs): boolean {
  if (formMethod) return defaultShouldRevalidate;
  if (currentUrl.href === nextUrl.href) return true;
  if (
    currentUrl.pathname === nextUrl.pathname &&
    (currentUrl.searchParams.get("dept") ?? "") ===
      (nextUrl.searchParams.get("dept") ?? "")
  ) {
    return false;
  }
  return defaultShouldRevalidate;
}
