import { NextResponse, type NextRequest } from "next/server";

const SESSION_COOKIE = "fumbo_session";
const PUBLIC_PATHS = new Set(["/login", "/signup"]);

/** Send visitors without a session to sign in, and set the Content-Security-Policy. */
export function proxy(request: NextRequest): NextResponse {
  const isPublic = PUBLIC_PATHS.has(request.nextUrl.pathname);
  if (!isPublic && !request.cookies.has(SESSION_COOKIE)) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  const policy = contentSecurityPolicy(btoa(crypto.randomUUID()));
  const headers = new Headers(request.headers);
  headers.set("Content-Security-Policy", policy); // Next.js reads the nonce from here
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

function contentSecurityPolicy(nonce: string): string {
  const isDevelopment = process.env.NODE_ENV === "development";
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDevelopment ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' ${isDevelopment ? "'unsafe-inline'" : `'nonce-${nonce}'`}`,
    "style-src-attr 'unsafe-inline'", // charts and the dashboard grid place things with styles
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

export const config = {
  // `/api` is left out because uploads that pass through here would be held in memory.
  matcher: [
    "/((?!api/|_next/|favicon.ico|icon.svg|apple-icon.png|manifest.webmanifest|icon-.*\\.png|healthz).*)",
  ],
};
