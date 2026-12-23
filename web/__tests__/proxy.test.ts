// @vitest-environment node
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { config, proxy } from "@/proxy";

const matcher = new RegExp(`^${config.matcher[0]}$`);

function visit(path: string, cookie?: string) {
  const headers = cookie ? { cookie } : undefined;
  return proxy(new NextRequest(`http://localhost:3000${path}`, { headers }));
}

describe("the proxy's matcher", () => {
  it.each([
    "/_next/static/chunk.js",
    "/favicon.ico",
    "/icon.svg",
    "/apple-icon.png",
    "/icon-192.png",
    "/manifest.webmanifest",
    "/healthz",
    "/api/files",
  ])("skips %s", (path) => expect(matcher.test(path)).toBe(false));

  it.each(["/", "/login", "/runs/1", "/apiary"])("covers %s", (path) =>
    expect(matcher.test(path)).toBe(true),
  );
});

describe("the proxy", () => {
  it("sends a visitor without a session to sign in", () => {
    expect(visit("/runs").headers.get("location")).toBe("http://localhost:3000/login");
  });

  it.each(["/login", "/signup"])("lets a visitor open %s", (path) => {
    expect(visit(path).headers.get("location")).toBeNull();
  });

  it("lets someone with a session through", () => {
    expect(visit("/runs", "fumbo_session=x").headers.get("location")).toBeNull();
  });

  it("allows only the site's own content, with a new nonce each time", () => {
    const [first, second] = [visit("/login"), visit("/login")].map(
      (response) => response.headers.get("content-security-policy") ?? "",
    );
    expect(first).toContain("default-src 'self'");
    expect(first).toContain("img-src 'self' data:");
    expect(first).toContain("connect-src 'self'");
    expect(first).not.toMatch(/script-src[^;]*unsafe-inline/);
    expect(first).toMatch(/'nonce-[^']+'/);
    expect(first).not.toBe(second);
  });
});
