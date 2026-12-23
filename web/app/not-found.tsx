import Link from "next/link";

export default function NotFound() {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-md p-2xl text-center">
      <h1 className="text-headline-lg">Page not found</h1>
      <p className="text-body-sm text-on-surface-subtle">
        This page doesn’t exist, or you don’t have access to it.
      </p>
      <Link href="/" className="text-body-sm underline underline-offset-4">
        Go to Home
      </Link>
    </main>
  );
}
